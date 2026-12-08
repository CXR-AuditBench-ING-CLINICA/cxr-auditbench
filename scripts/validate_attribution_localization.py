"""Localization of signed attribution magnitude against exact area-matched translations."""
import json
from pathlib import Path
import sys
import numpy as np
from cxr_auditbench.evaluation.image_research import draw_patients, interval
from expand_original_nih_partition import digest

scale,cohort,out=map(Path,sys.argv[1:])
p=scale/"MULTIDIMENSIONAL_RESULTS.json"
source=json.loads(p.read_bytes())
patients={r["source_image_sha256"]:r["patient_group_id"] for line in cohort.read_bytes().splitlines() if (r:=json.loads(line))}
def all_rectangles(a,h,w):
    pad=np.pad(a,((1,0),(1,0))).cumsum(axis=0).cumsum(axis=1)
    return pad[h:,w:]-pad[:-h,w:]-pad[h:,:-w]+pad[:-h,:-w]

result={}
for model,entry in source["models"].items():
    path=scale/(model+"-scale-attribution-maps.npz")
    assert digest(path)==entry["spatial_maps_sha256"]
    by={}
    with np.load(path,allow_pickle=False) as arrays:
        for label,rec in entry["attributions"].items():
            comparisons=[]; groups=[]
            for row in rec["records"]:
                key=row["source_sha256"]
                h,w=row["experiment"]["model_shape"]
                y0,x0,y1,x1=row["experiment"]["crop"]
                xlo,ylo,xhi,yhi=row["bounding_box"]
                y=y0+(np.arange(h)+.5)*(y1-y0)/h
                x=x0+(np.arange(w)+.5)*(x1-x0)/w
                yy=np.flatnonzero((y>=ylo)&(y<yhi)); xx=np.flatnonzero((x>=xlo)&(x<xhi))
                assert len(yy)*len(xx)==row["roi"]["roi_pixels"]
                emissions=[]
                for condition in ("reference","randomized"):
                    a=np.abs(arrays[f"{key}_{label.replace(' ','_')}_{condition}"].astype(float))
                    mass=a[np.ix_(yy,xx)].sum()/a.sum()
                    spatial_expected=all_rectangles(a,len(yy),len(xx)).mean()/a.sum()
                    peaks=(a==a.max()).astype(float); peaks/=peaks.sum()
                    pointing=peaks[np.ix_(yy,xx)].sum()
                    expected_pointing=all_rectangles(peaks,len(yy),len(xx)).mean()
                    emissions.append([mass,spatial_expected,pointing,expected_pointing])
                a,b=emissions
                np.testing.assert_allclose(a[0],row["roi"]["mass_in_roi"],rtol=0,atol=1e-7)
                comparisons.append([a[0]-a[1],a[2]-a[3],(a[0]-a[1])-(b[0]-b[1])])
                groups.append(patients[key])
            draws,ids=draw_patients(np.array(groups),2000,260509)
            x=np.asarray(comparisons)
            weights=draws[:,ids]
            sims=weights@x/weights.sum(1)[:,None]
            by[label]=dict(images=len(x),patients=len(set(groups)),metrics={
                name:dict(point=float(x[:,i].mean()),**interval(sims[:,i],len(set(groups))>=8,.95,.95))
                for i,name in enumerate(("mass_minus_area_matched_translation","pointing_minus_area_matched_translation",
                                         "trained_minus_reset_mass_enrichment"))})
    result[model]=by
out.write_text(json.dumps(dict(source_sha256=digest(p),cohort_sha256=digest(cohort),models=result,replicates=2000,seed=260509,
    scope="Archive001 annotated boxes on real NIH radiographs. Exact same-size in-frame translations on the model pixel grid; reset classifier is a distinct control. Measures gradient localization, not segmentation or clinical explanation."),
    allow_nan=False,indent=2)+"\n",encoding="utf-8")
