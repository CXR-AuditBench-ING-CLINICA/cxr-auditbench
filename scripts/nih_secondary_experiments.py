import csv
import hashlib
import json
from pathlib import Path
import sys
import numpy as np
from PIL import Image
import torch

from cxr_auditbench.adapters.torchxrayvision import TorchXRayVisionModel, preprocess_xrv_png8, output_mapping_sha256
from cxr_auditbench.evaluation.spatial_generation import gradient_attribution_experiment
from cxr_auditbench.inference import PRIMARY_LABELS, XRV_NATIVE_LABELS

root,weights,previous,evidence,protocol=map(Path,sys.argv[1:])
spec=json.loads(protocol.read_text())
def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()
def require(ok,message):
    if not ok:
        raise ValueError(message)
def write(path,payload):
    path.write_text(json.dumps(payload,indent=2,allow_nan=False)+"\n",encoding="utf-8")
prepared=root/"prepared"
research={row["image"]:row for row in json.loads((prepared/"research-private-index.json").read_text())}
smoke=json.loads((prepared/"smoke-private-index.json").read_text())
labels={native:canonical for canonical,native in XRV_NATIVE_LABELS.items()}
bbox=root/"BBox_List_2017.csv"
candidates=[]
with bbox.open(newline="",encoding="utf-8-sig") as handle:
    reader=csv.reader(handle)
    next(reader)
    for name,native,x,y,w,h in reader:
        if name not in research or native not in labels:
            continue
        row=research[name]
        x,y,w,h=map(float,(x,y,w,h))
        if not (0<=x<x+w<=row["width"] and 0<=y<y+h<=row["height"]):
            continue
        rank=hashlib.sha256(name.encode()).hexdigest()
        candidates.append((rank,native,row,(x,y,x+w,y+h)))
selected=[]
for item in sorted(candidates,key=lambda row:(row[0],row[1],row[3])):
    if item[1] not in {other[1] for other in selected} and item[2]["image"] not in {other[2]["image"] for other in selected}:
        selected.append(item)
    if len(selected)==2:
        break
derivatives=(root/"attenuated")
derivatives.mkdir(exist_ok=True)
out=[]
for row in smoke:
    path=prepared/"images"/row["image"]
    require(sha(path)==row["encoded_sha256"],"Original image has changed")
    derived=derivatives/row["image"]
    with Image.open(path,formats=("PNG",)) as image:
        pixels=np.array(image)
        require(pixels.dtype==np.uint8 and pixels.ndim==2,"Unexpected original acquisition")
        Image.fromarray(np.rint(pixels.astype(np.float64)*0.85).astype(np.uint8)).save(derived)
    out.append((path,derived,sha(derived)))
class Logits(torch.nn.Module):
    def __init__(self,net):
        super().__init__()
        self.trunk=net
    def forward(self,image):
        return self.trunk.classifier(self.trunk.features2(image))
torch.use_deterministic_algorithms(True)
torch.set_num_threads(2)
models={}
for variant in ("mimic_ch","mimic_nb"):
    proof=json.loads((previous/f"{variant}-tensor-spans.json").read_text())
    model=TorchXRayVisionModel(weights/f"{variant}.safetensors",proof["output_sha256"],variant=variant,
        labels=PRIMARY_LABELS,native_label_by_output=XRV_NATIVE_LABELS,label_map_reviewed=True,
        label_map_sha256=output_mapping_sha256(PRIMARY_LABELS,XRV_NATIVE_LABELS),source_dir=previous,threads=2)
    maps={}
    attrib=[]
    for _,native,row,box in selected:
        image=prepared/"images"/row["image"]
        h,w=row["height"],row["width"]
        side=min(h,w)
        start_y,start_x=h//2-side//2,w//2-side//2
        x0,y0,x1,y1=box
        roi={(y,x) for y in range(224) for x in range(224)
            if x0<=start_x+(x+.5)*side/224<x1 and y0<=start_y+(y+.5)*side/224<y1}
        require(bool(roi),"No model pixel centers in the annotated box")
        yh,xh=next(iter(roi))
        require(x0<=start_x+(xh+.5)*side/224<x1 and y0<=start_y+(yh+.5)*side/224<y1,
                "Coordinate check differs")
        report=gradient_attribution_experiment(Logits(model.model),
            preprocess_xrv_png8(image,expected_sha256=row["encoded_sha256"])[None],
            label_index=model.output_indexes[PRIMARY_LABELS.index(labels[native])],
            randomize_submodule="trunk.classifier",seed=spec["seed"],model_id="torchxrayvision_"+variant,
            checkpoint_sha256=proof["output_sha256"],image_sha256=row["encoded_sha256"],reference_sha256=sha(bbox),
            reference_roi=roi,source_shape=(h,w),model_shape=(224,224),
            crop=(start_y,start_x,start_y+side,start_x+side))
        for condition, gradient in report.pop("maps").items():
            maps[row["encoded_sha256"]+"_"+condition]=np.asarray(gradient,dtype=np.float32)
        attrib.append(dict(label=native,source_box_xyxy=box,roi_pixels=len(roi),**report))
    if maps:
        np.savez_compressed(evidence/f"{variant}-real-attribution-maps.npz",**maps)
    original,derived,derived_hashes=zip(*out)
    a=np.array(model.predict_images(original,expected_sha256=[sha(f) for f in original],image_format="png8_grayscale"))
    b=np.array(model.predict_images(derived,expected_sha256=derived_hashes,image_format="png8_grayscale"))
    drift=np.abs(a-b)
    models[variant]=dict(attribution=attrib,
        attribution_maps_sha256=sha(evidence/f"{variant}-real-attribution-maps.npz") if maps else None,
        perturbation=dict(images=len(a),labels=list(PRIMARY_LABELS),source_sha256=[sha(f) for f in original],
            derived_sha256=list(derived_hashes),absolute_max=float(drift.max()),absolute_median=float(np.median(drift))))
write(evidence/"nih-secondary-real-image-experiments.json",dict(protocol_sha256=sha(protocol),bbox_sha256=sha(bbox),
    selected_boxes=len(selected),models=models,scope="Separate exploratory image stress and input-gradient result"))
print("Attribution images",len(selected),"attenuation images",len(out))
