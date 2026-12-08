"""Prespecified real-image intensity sensitivity and box-based attribution controls."""
import csv
from hashlib import sha256
from itertools import combinations
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

import numpy as np
from PIL import Image
import torch

from cxr_auditbench.adapters.torchxrayvision import TorchXRayVisionModel, output_mapping_sha256, preprocess_xrv_png8
from cxr_auditbench.evaluation.classification import summarize_binary
from cxr_auditbench.evaluation.spatial_generation import gradient_attribution_experiment
from cxr_auditbench.inference import PRIMARY_LABELS, XRV_NATIVE_LABELS


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def run(nih,weights,source,protocol,destination):
    rules=json.loads(protocol.read_bytes())
    rows=json.loads((nih/"prepared/research-private-index.json").read_bytes())
    imgroot=nih/"prepared/images"
    known={r["image"]:r for r in rows}
    sample=[]
    def rank(row):
        return sha256((row["encoded_sha256"]+str(rules["seed"])).encode()).hexdigest()
    for view in ("AP","PA"):
        sample.extend(sorted((r for r in rows if r["view"]==view),key=rank)[:48])
    bboxfile=nih/"BBox_List_2017.csv"
    known_labels={v:k for k,v in XRV_NATIVE_LABELS.items()}
    records=[]
    with bboxfile.open(newline="") as stream:
        reader=csv.reader(stream)
        next(reader)
        for name,label,x,y,w,h in reader:
            if name in known and label in known_labels:
                raw=known[name]
                x,y,w,h=map(float,(x,y,w,h))
                if 0<=x<x+w<=raw["width"] and 0<=y<y+h<=raw["height"]:
                    records.append((raw,known_labels[label],(x,y,x+w,y+h)))
    selections=[]
    for label in PRIMARY_LABELS:
        seen=set()
        for r,_,box in sorted((x for x in records if x[1]==label),key=lambda row:(rank(row[0]),row[2])):
            if r["patient"] in seen:
                continue
            if len(seen)==12:
                break
            seen.add(r["patient"])
            selections.append((r,label,box))
    class Raw(torch.nn.Module):
        def __init__(self,trunk):
            super().__init__()
            self.trunk=trunk
        def forward(self,x):
            return self.trunk.classifier(self.trunk.features2(x))
    def metrics(truth,scores):
        out=summarize_binary(truth.tolist(),scores.tolist(),probabilities=False)
        return [out["auroc"],out["average_precision"]]
    def difference(original,changed):
        return [b-a if a is not None and b is not None else None for a,b in zip(original,changed)]
    def predict(model,paths,hashes):
        return np.asarray([r for begin in range(0,len(paths),8) for r in model.predict_images(
            paths[begin:begin+8],expected_sha256=hashes[begin:begin+8],image_format="png8_grayscale")])
    torch.use_deterministic_algorithms(True)
    torch.set_num_threads(4)
    results={}
    with TemporaryDirectory(prefix="nih-perturb-") as temp:
        temp=Path(temp)
        paths=[imgroot/r["image"] for r in sample]
        hashes=[r["encoded_sha256"] for r in sample]
        truth=np.array([[r["references"][label] for label in PRIMARY_LABELS] for r in sample])
        perturbed={}
        for severity in rules["severity"]:
            modified=[]
            for idx,path in enumerate(paths):
                if digest(path)!=hashes[idx]:
                    raise ValueError("Original frozen image differs.")
                with Image.open(path,formats=("PNG",)) as image:
                    x=np.array(image).astype(np.float64)
                output=temp/f"{severity}-{idx}.png"
                Image.fromarray(np.rint(x*severity).astype(np.uint8)).save(output)
                modified.append(output)
            perturbed[severity]=(modified,[digest(p) for p in modified])
        for variant in ("mimic_ch","mimic_nb"):
            proof=json.loads((source/f"{variant}-tensor-spans.json").read_bytes())
            model=TorchXRayVisionModel(weights/f"{variant}.safetensors",proof["output_sha256"],variant=variant,
              labels=PRIMARY_LABELS,native_label_by_output=XRV_NATIVE_LABELS,source_dir=source,threads=4,
              label_map_reviewed=True,label_map_sha256=output_mapping_sha256(PRIMARY_LABELS,XRV_NATIVE_LABELS))
            clean=predict(model,paths,hashes)
            transformations={}
            for severity,(new_paths,new_hashes) in perturbed.items():
                changed=predict(model,new_paths,new_hashes)
                by_label={}
                for i,label in enumerate(PRIMARY_LABELS):
                    a,b=clean[:,i],changed[:,i]
                    direct=np.abs(b-a)
                    reversals=sum((a[j]-a[k])*(b[j]-b[k])<0 for j,k in combinations(range(len(a)),2))
                    delta=difference(metrics(truth[:,i],a),metrics(truth[:,i],b))
                    by_label[label]=dict(median_absolute_score_change=float(np.median(direct)),
                        maximum_absolute_score_change=float(np.max(direct)),strict_ranking_inversions=int(reversals),
                        metric_change=dict(auroc=delta[0],ap=delta[1]),
                        positive_patients=len({r["patient"] for r,y in zip(sample,truth[:,i]) if y==1}),
                        negative_patients=len({r["patient"] for r,y in zip(sample,truth[:,i]) if y==0}))
                transformations[str(severity)]=dict(derived_hashes=new_hashes,labels=by_label)
            attribution={}
            maps={}
            for r,label,box in selections:
                height,width=r["height"],r["width"]
                side=min(height,width)
                y0,x0=height//2-side//2,width//2-side//2
                left,top,right,bottom=box
                area={(y,x) for y in range(224) for x in range(224)
                    if left<=x0+(x+.5)*side/224<right and top<=y0+(y+.5)*side/224<bottom}
                if not area:
                    continue
                rec=gradient_attribution_experiment(Raw(model.model),preprocess_xrv_png8(
                  imgroot/r["image"],expected_sha256=r["encoded_sha256"])[None],
                  label_index=model.output_indexes[PRIMARY_LABELS.index(label)],randomize_submodule="trunk.classifier",
                  seed=rules["seed"],model_id="torchxrayvision_"+variant,checkpoint_sha256=proof["output_sha256"],
                  image_sha256=r["encoded_sha256"],reference_sha256=digest(bboxfile),reference_roi=area,
                  source_shape=(height,width),model_shape=(224,224),crop=(y0,x0,y0+side,x0+side))
                for condition,gradient in rec.pop("maps").items():
                    maps[r["encoded_sha256"]+"_"+label.replace(" ","_")+"_"+condition]=np.asarray(gradient,dtype=np.float32)
                attribution.setdefault(label,[]).append(dict(source_sha256=r["encoded_sha256"],bounding_box=box,
                        uniform_spatial_baseline=len(area)/(224**2),**rec))
            summary={}
            for label,values in attribution.items():
                diff=np.array([a["roi"]["mass_in_roi"]-a["uniform_spatial_baseline"] for a in values
                               if a["roi"]["mass_in_roi"] is not None])
                sampled=None
                if len(diff)>=8:
                    rng=np.random.default_rng(rules["seed"])
                    sampled=np.quantile(rng.choice(diff,size=(rules["replicates"],len(diff))).mean(axis=1),[.025,.975]).tolist()
                summary[label]=dict(patient_support=len(values),mean_mass_above_uniform=float(diff.mean()) if len(diff) else None,
                    confidence_interval=sampled,status="ESTIMATED" if sampled else "INSUFFICIENT_EVIDENCE",records=values)
            maps_file=destination.parent/(variant+"-scale-attribution-maps.npz")
            np.savez_compressed(maps_file,**maps)
            results[variant]=dict(attributions=summary,spatial_maps_sha256=digest(maps_file),intensity=transformations)
    payload=dict(status="MEASURED",scope="Separate archive001 feasibility; pixel transforms and classification attribution",
        sources=hashes,patient_support=len({r["patient"] for r in sample}),bbox_sha256=digest(bboxfile),
        protocol_sha256=digest(protocol),models=results)
    destination.write_text(json.dumps(payload,indent=2,allow_nan=False),encoding="utf-8")
    print(json.dumps({"images":len(sample),"attributions":len(selections)}))


if __name__=="__main__":
    run(*map(Path,sys.argv[1:]))
