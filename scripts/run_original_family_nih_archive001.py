"""Run a locally qualified original ResNet family on the frozen archive001 test set."""
import hashlib
import hmac
import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from time import perf_counter

from PIL import Image
import torch
from cxr_auditbench.adapters.cxr_clip import CXRClipModel
from cxr_auditbench.adapters.medclip import MedCLIPModel
from cxr_auditbench.evaluation.classification import summarize_binary

asset_config,weights,metadata,input_protocol,destination=map(Path,sys.argv[1:])
policy=json.loads(input_protocol.read_bytes())
fingerprint=hashlib.sha256(input_protocol.read_bytes()).hexdigest()
private_index=metadata/"prepared/research-private-index.json"
private_payload=private_index.read_bytes()
if hashlib.sha256(private_payload).hexdigest()!=policy["private_index_sha256"]:
    raise ValueError("Frozen NIH archive001 image inventory differs")
cohort=json.loads(private_payload)
classes={"cxr_clip":CXRClipModel,"medclip":MedCLIPModel}
model=classes[policy["family"]](weights,policy["checkpoint_sha256"],asset_config,threads=4)
torch.use_deterministic_algorithms(True)
start=perf_counter()
outputs=[]
with TemporaryDirectory(prefix="nih-chexzero-single-") as temp:
    for offset in range(0,len(cohort),policy["batch_size"]):
        records=cohort[offset:offset+policy["batch_size"]]
        paths,check=[],[]
        for index,row in enumerate(records):
            filename=metadata/"prepared/images"/row["image"]
            if hashlib.sha256(filename.read_bytes()).hexdigest()!=row["encoded_sha256"]:
                raise ValueError("NIH original PNG difference")
            with Image.open(filename,formats=("PNG",)) as image:
                if image.mode!="L":
                    raise ValueError("Frozen PNG must be original grayscale 8-bit")
                output=Path(temp)/(str(index)+".jpg")
                image.save(output,format="JPEG",quality=95,optimize=False,progressive=False,subsampling=0)
            paths.append(output)
            check.append(hashlib.sha256(output.read_bytes()).hexdigest())
        values=model.predict_images(paths,expected_sha256=check)
        for row,digest,prediction in zip(records,check,values,strict=True):
            outputs.append(dict(source_sha256=row["encoded_sha256"],derived_jpeg_sha256=digest,
                references=row["references"],scores=dict(zip(model.labels,prediction,strict=True))))
        if offset % 128==0:
            print(f"processed {len(outputs)}/{len(cohort)}",flush=True)
if len(outputs)!=len(cohort) or len({r["source_sha256"] for r in outputs})!=len(cohort):
    raise ValueError("Prediction coverage differs")
metrics={label: summarize_binary([r["references"][label] for r in outputs],
                  [r["scores"][label] for r in outputs],probabilities=False) for label in model.labels}
payload=dict(status="COMPLETE_ARCHIVE001_FEASIBILITY",images=len(outputs),
    patients=len({r["patient"] for r in cohort}),protocol_sha256=fingerprint,checkpoint_sha256=policy["checkpoint_sha256"],
    model_source_hashes=model.source_hashes, runtime_seconds=perf_counter()-start,metrics=metrics,keyed_predictions=outputs,
    scope="Official ResNet checkpoint; NIH weak image references and fixed JPEG derivation. No external or clinical interpretation.")
partial=destination.with_suffix(".partial")
partial.write_text(json.dumps(payload,indent=2,allow_nan=False),encoding="utf-8")
os.replace(partial,destination)
print(json.dumps(dict(images=len(outputs),seconds=payload["runtime_seconds"])))
