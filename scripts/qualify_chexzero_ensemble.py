"""Check CheXzero's exact ten-member ensemble with an independent mean on frozen inputs."""
import hashlib
import json
import math
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from time import perf_counter

import numpy as np
from PIL import Image
import torch
from cxr_auditbench.adapters.chexzero import CheXzeroEnsembleModel, CheXzeroModel, PRIMARY_LABELS

source, weights, nih, generated, policy_path, result_file=map(Path,sys.argv[1:])
def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream,"sha256").hexdigest()
policy=json.loads(policy_path.read_bytes())
inventory=json.loads((weights/"acquired-source-inventory.json").read_bytes())
members=sorted([dict(filename=row["name"],sha256=row["sha256"]) for row in inventory],key=lambda r:r["filename"])
manifest=weights/"frozen-member-manifest.json"
manifest.write_text(json.dumps(dict(schema_version="chexzero-ensemble-manifest-0.1.0",
    aggregation="arithmetic_mean_of_member_prompt_softmax_scores",members=members),indent=2),encoding="utf-8")
ensemble=CheXzeroEnsembleModel(source,manifest,sha(manifest),threads=4)
torch.use_deterministic_algorithms(True)
nih_rows=json.loads((nih/"prepared/smoke-private-index.json").read_bytes())
examples=[("generated",p) for p in sorted(generated.glob("*.png"))[:8]]
examples.extend(("nih_operational",nih/"prepared/images"/r["image"]) for r in nih_rows)
report=[]
start=perf_counter()
with TemporaryDirectory(prefix="nih-chexzero-ensemble-") as temp:
    paths,hashes,source_rows=[],[],[]
    for i,(scope,path) in enumerate(examples):
        with Image.open(path,formats=("PNG",)) as source_im:
            raw=np.array(source_im)
        if raw.dtype==np.uint16:
            raw=np.rint(raw.astype(np.float64)/257).astype(np.uint8)
        if raw.ndim!=2 or raw.dtype!=np.uint8:
            raise ValueError("Unsupported source for frozen JPEG transform")
        dest=Path(temp)/(str(i)+".jpg")
        Image.fromarray(raw).save(dest,format="JPEG",quality=95,subsampling=0,progressive=False,optimize=False)
        paths.append(dest)
        hashes.append(sha(dest))
        source_rows.append(dict(scope=scope,source_sha256=sha(path),jpeg_sha256=hashes[-1]))
    for row in members:
        model=CheXzeroModel(source,weights/row["filename"],row["sha256"],threads=4)
        values=model.predict_images(paths,expected_sha256=hashes)
        report.append(dict(member=row,values=values))
        print(row["filename"],len(values),flush=True)
        del model
    independent=np.array([[math.fsum(row["values"][i][j] for row in report)/10
        for j in range(len(PRIMARY_LABELS))] for i in range(len(paths))])
    actual=np.array(ensemble.predict_images(paths,expected_sha256=hashes))
    error=float(abs(independent-actual).max())
    if error>policy["atol"] or not np.isfinite(actual).all():
        raise ValueError("Per-member aggregation was not reproduced.")
result_file.write_text(json.dumps(dict(status="PASS",scope="Ten exact official members. Local engineering qualification",
    manifest_sha256=sha(manifest),protocol_sha256=sha(policy_path),models=report,maximum_absolute_error=error,
    source=source_rows,ensemble_keyed_scores=actual.tolist(),source_hashes=ensemble.source_hashes,
    wall_seconds=perf_counter()-start),indent=2,allow_nan=False),encoding="utf-8")
print(json.dumps(dict(members=len(report),images=len(actual),maximum_absolute_error=error)))
