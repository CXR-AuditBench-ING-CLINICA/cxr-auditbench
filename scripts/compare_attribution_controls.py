"""Compare replayed attribution mass with seeded classifier-reset and uniform spatial controls."""
import json
from pathlib import Path
import sys
import numpy as np
from cxr_auditbench.evaluation.image_research import draw_patients, interval
from expand_original_nih_partition import digest
scale,cohort,protocol,out=map(Path,sys.argv[1:])
policy=json.loads(protocol.read_bytes())
f=scale/"MULTIDIMENSIONAL_RESULTS.json"
data=json.loads(f.read_bytes())
patients={r["source_image_sha256"]:r["patient_group_id"] for line in cohort.read_bytes().splitlines() if (r:=json.loads(line))}
models={}
for model,entry in data["models"].items():
    path=scale/(model+"-scale-attribution-maps.npz")
    if digest(path)!=entry["spatial_maps_sha256"]:
        raise ValueError("Attribution map archive differs.")
    groups={}
    with np.load(path,allow_pickle=False) as tensors:
        for label,info in entry["attributions"].items():
            values,g=[],[]
            for item in info["records"]:
                key=item["source_sha256"]
                experiment=item["experiment"]
                h,w=experiment["model_shape"]
                y0,x0,y1,x1=experiment["crop"]
                bx0,by0,bx1,by1=item["bounding_box"]
                y=y0+(np.arange(h)+.5)*(y1-y0)/h
                x=x0+(np.arange(w)+.5)*(x1-x0)/w
                mask=(y[:,None]>=by0)&(y[:,None]<by1)&(x[None,:]>=bx0)&(x[None,:]<bx1)
                if mask.sum()!=item["roi"]["roi_pixels"]:
                    raise ValueError("Model-space geometry differs.")
                map_label=label.replace(" ","_")
                ref,rep,random=(tensors[f"{key}_{map_label}_{mode}"] for mode in ("reference","repeat","randomized"))
                if not np.array_equal(ref,rep) or np.array_equal(ref,random):
                    raise ValueError("Repeat or seeded reset evidence differs.")
                def mass(array):
                    absolute=np.abs(array.astype(np.float64))
                    return float(absolute[mask].sum()/absolute.sum())
                actual=mass(ref)
                if abs(actual-item["roi"]["mass_in_roi"])>1e-7:
                    raise ValueError("Reference attribution ROI mass differs.")
                values.append([actual-mass(random),actual-float(mask.mean())])
                g.append(patients[key])
            x=np.array(values)
            draws,index=draw_patients(np.array(g),policy["replicates"],policy["seed"])
            weights=draws[:,index]
            actual=x.mean(0)
            delta=(weights@x)/weights.sum(1)[:,None]
            groups[label]=dict(images=len(x),patients=len(set(g)),views=["reference","seeded classifier reset","uniform spatial"],
                              metrics={name:dict(point=float(actual[i]),**interval(delta[:,i],
                                           len(set(g))>=policy["minimum_patient_support"],.95,.95))
                                       for i,name in enumerate(("trained_minus_classifier_reset","trained_minus_uniform"))})
    models[model]=groups
out.write_text(json.dumps(dict(protocol_sha256=digest(protocol),source_artifact_sha256=digest(f),models=models,
    scope="Exploratory signed input-gradient absolute mass within verified boxes. Localization attribution only; neither segmentation nor clinical explanation."),
    allow_nan=False,indent=2)+"\n",encoding="utf-8")
