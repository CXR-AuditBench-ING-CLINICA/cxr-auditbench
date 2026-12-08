"""Controlled real-image border signal with exact zero-field and matched-location checks."""
from hashlib import sha256
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

import numpy as np
from PIL import Image
import torch

from cxr_auditbench.adapters import cxr_clip, medclip
from cxr_auditbench.inference import PRIMARY_LABELS
from cxr_auditbench.evaluation.image_research import draw_patients, interval
from expand_original_nih_partition import digest

nih,asset,source,protocol,output=map(Path,sys.argv[1:])
spec=json.loads(protocol.read_bytes())
cohort=nih/"expanded-analysis-inputs/cohort.jsonl"
if digest(cohort)!="35157ed38ac7f77d9a720773337515a1557c30d71bd2864448e003c0be5056b8":
    raise ValueError("Frozen NIH cohort differs.")
all_rows=[json.loads(line) for line in cohort.read_bytes().splitlines()]
exclusions=tuple(a+"/" for a in spec.get("excluded_archives",("archive-001","archive-002","archive-003")))
archives=tuple(a+"/" for a in spec.get("evaluation_archives",("archive-004",)))
namespace=spec.get("namespace","mvp-border-control-v1:")
earlier={r["patient_group_id"] for r in all_rows if r["relative_path"].startswith(exclusions)}
pool=sorted((r for r in all_rows if r["relative_path"].startswith(archives) and r["patient_group_id"] not in earlier),
            key=lambda r:sha256((namespace+r["source_image_sha256"]).encode()).digest())
torch.use_deterministic_algorithms(True)
selected,hashed=[],[]
outputs={}
with TemporaryDirectory() as temp:
    jpeg={key:([],[]) for key in ("base","marker_top_left","marker_bottom_right")}
    for row in pool:
        p=nih/"expanded"/row["relative_path"]
        if digest(p)!=row["source_image_sha256"]:
            raise ValueError("Source digest differs.")
        with Image.open(p,formats=["PNG"]) as im:
            if im.mode!="L":
                raise ValueError("Expected a PNG8 grayscale source.")
            n=np.array(im)
        if n[:32,:32].any() or n[-32:,-32:].any():
            continue
        top,bottom=n.copy(),n.copy()
        top[4:28,4:28]=96
        bottom[-28:-4,-28:-4]=96
        if (np.count_nonzero(top!=n),np.count_nonzero(bottom!=n))!=(576,576):
            raise ValueError("Unexpected intervention footprint.")
        for key,arr in zip(jpeg,(n,top,bottom)):
            path=Path(temp)/f"{len(selected)}-{key}.jpg"
            Image.fromarray(arr).save(path,quality=95,subsampling=0,optimize=False,progressive=False)
            jpeg[key][0].append(path)
            jpeg[key][1].append(digest(path))
        selected.append(row)
        if len(selected)==spec.get("sample_limit",96):
            break
    if not selected:
        raise ValueError("No images meet the strict zero-field inclusion rule.")
    for name,cls,weight,result in (("medclip",medclip.MedCLIPModel,"medclip-pytorch_model.bin","medclip"),
                                  ("cxr_clip",cxr_clip.CXRClipModel,"r50_m-tensors.pt","cxrclip")):
        checkpoint=json.loads((source/f"{result}-nih-archive001-results.json").read_bytes())["checkpoint_sha256"]
        model=cls(asset/weight,checkpoint,source/f"{name}-exact-asset-contract.json",threads=4)
        outputs[name]={key:np.asarray([x for i in range(0,len(paths),16)
                         for x in model.predict_images(paths[i:i+16],expected_sha256=ids[i:i+16])])
                       for key,(paths,ids) in jpeg.items()}
        del model
    patients=np.array([x["patient_group_id"] for x in selected])
    draws,membership=draw_patients(patients,spec["replicates"],spec["seed"])
    weights=draws[:,membership]
    counts=np.sum(weights,axis=1)
    admit=len(set(patients))>=spec["min_patients"]
    result={}
    for model,values in outputs.items():
        result[model]={}
        for a,b,label in (("marker_top_left","base","top_left_minus_base"),
                          ("marker_bottom_right","base","bottom_right_minus_base"),
                          ("marker_top_left","marker_bottom_right","location_contrast")):
            x=values[a]-values[b]
            try:
                reps=weights@x/counts[:,None]
            except FloatingPointError:
                raise ValueError("Degenerate patient bootstrap.") from None
            result[model][label]={key:dict(signed_mean=float(x[:,i].mean()),median_abs_shift=float(np.median(abs(x[:,i]))),
                interval=interval(reps[:,i],admit,.95,.95)) for i,key in enumerate(PRIMARY_LABELS)}
    inventory=sha256(json.dumps([x["source_image_sha256"] for x in selected],separators=(",",":")).encode()).hexdigest()
    derivative_hash={key:sha256("".join(value[1]).encode()).hexdigest() for key,value in jpeg.items()}
output.write_text(json.dumps(dict(protocol_sha256=digest(protocol),cohort_sha256=inventory,source_cohort_sha256=digest(cohort),
    derivative_inventory_sha256=derivative_hash,models=result,images=len(selected),patients=len(set(patients)),
    eligible_patient_disjoint_candidates=len(pool),scope="Synthetic matched-location marker on otherwise unmodified real NIH images, away from nonzero source pixels. JPEG encoding may propagate effects beyond the source intervention. Measures sensitivity to this intervention; does not identify real-world causal shortcut reliance."),
    indent=2,allow_nan=False)+"\n",encoding="utf-8")
