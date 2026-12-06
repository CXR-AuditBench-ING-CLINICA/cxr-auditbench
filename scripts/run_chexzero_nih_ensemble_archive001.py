"""Evaluate the ten-member CheXzero ensemble on the existing frozen NIH archive001 cohort."""
from hashlib import file_digest
import json
import math
from pathlib import Path
import sys
from time import perf_counter

from PIL import Image
import torch
from cxr_auditbench.adapters.chexzero import CheXzeroEnsembleModel, CheXzeroModel, PRIMARY_LABELS
from cxr_auditbench.evaluation.classification import summarize_binary

source,weights,nih,qualification,single,output,work = map(Path,sys.argv[1:])
def digest(path):
    with path.open("rb") as stream:
        return file_digest(stream,"sha256").hexdigest()
def write(path,data):
    partial=path.with_suffix(".partial")
    partial.write_text(json.dumps(data,indent=2,allow_nan=False)+"\n",encoding="utf-8")
    partial.replace(path)
def require(ok,msg):
    if not ok:
        raise ValueError(msg)
accepted=json.loads(qualification.read_bytes())
members=weights/"frozen-member-manifest.json"
require(accepted["status"]=="PASS" and digest(members)==accepted["manifest_sha256"],"Ensemble technical acceptance differs.")
ensemble=CheXzeroEnsembleModel(source,members,digest(members),threads=4)
cohort=nih/"prepared/research-private-index.json"
s=json.loads(single.read_bytes())
rows=json.loads(cohort.read_bytes())
indexed={r["source_sha256"]:r for r in s["keyed_predictions"]}
require(len(rows)==963 and {row["encoded_sha256"] for row in rows}==indexed.keys(),"Frozen NIH cases differ.")
work.mkdir(parents=True,exist_ok=True)
registry=[];ages=[]
for idx,row in enumerate(rows):
    path=nih/"prepared/images"/row["image"]
    expected=indexed[row["encoded_sha256"]]
    require(digest(path)==row["encoded_sha256"] and expected["references"]==row["references"],"Frozen source or references differ.")
    jpeg=work/(str(idx)+".jpg")
    if not jpeg.exists():
        with Image.open(path,formats=("PNG",)) as im:
            require(im.mode=="L","Source is not a canonical grayscale 8-bit PNG.")
            im.save(jpeg,format="JPEG",quality=95,optimize=False,progressive=False,subsampling=0)
    sha=digest(jpeg)
    require(sha==expected["derived_jpeg_sha256"],"JPEG derivation differs from the validated member run.")
    registry.append((jpeg,sha))
torch.use_deterministic_algorithms(True)
matrix=[];timing=[]
for checkpoint,sha in ensemble.checkpoint_paths:
    stamp=work/(sha+".json")
    if sha==s["checkpoint_sha256"]:
        values=[[indexed[row["encoded_sha256"]]["scores"][key] for key in PRIMARY_LABELS] for row in rows]
        timing.append(dict(checkpoint=sha,reused_qualified_run_sha256=digest(single),computed=False))
    elif stamp.exists():
        raw=json.loads(stamp.read_bytes())
        require(raw["checkpoint"]==sha and raw["cohort_sha256"]==digest(cohort),"Resumed member record differs.")
        values=raw["values"]
        timing.append(dict(checkpoint=sha,reused_member_sha256=digest(stamp),computed=False))
    else:
        start=perf_counter()
        model=CheXzeroModel(source,checkpoint,sha,threads=4)
        values=[]
        for i in range(0,len(registry),16):
            current=registry[i:i+16]
            values.extend(model.predict_images([part[0] for part in current],expected_sha256=[part[1] for part in current]))
        del model
        duration=perf_counter()-start
        write(stamp,dict(checkpoint=sha,cohort_sha256=digest(cohort),values=values,seconds=duration))
        timing.append(dict(checkpoint=sha,member_record_sha256=digest(stamp),seconds=duration,computed=True))
    require(len(values)==len(rows) and all(len(v)==5 and all(0<=x<=1 and math.isfinite(x) for x in v) for v in values),
            "An ensemble member has invalid image coverage or score semantics.")
    print(checkpoint.name,len(values),flush=True)
    matrix.append(values)
predictions=[dict(source_sha256=row["encoded_sha256"],reference_labels=row["references"],
    scores={label:math.fsum(value[i][j] for value in matrix)/len(matrix) for j,label in enumerate(PRIMARY_LABELS)})
    for i,row in enumerate(rows)]
metric={label:summarize_binary([r["reference_labels"][label] for r in predictions],[r["scores"][label] for r in predictions],
                    probabilities=False) for label in PRIMARY_LABELS}
write(output,dict(status="COMPLETE_ARCHIVE001_ENSEMBLE_FEASIBILITY",ensemble_artifact_sha256=digest(members),
    admitted_member_count=len(matrix),images=len(rows),patients=len({r["patient"] for r in rows}),
    cohort_index_sha256=digest(cohort),technical_qualification_sha256=digest(qualification),
    execution=timing,keyed_predictions=predictions,metrics=metric,
    claim_scope="Official-ten architecture and weak NIH references, under a fixed JPEG derivation."))
print("Complete official ten-member archive001 evaluation.")
