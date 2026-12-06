import hashlib
import json
from pathlib import Path
import sys
import tempfile
from time import perf_counter

import numpy as np
from PIL import Image
import torch

from cxr_auditbench.adapters.chexzero import CheXzeroModel, preprocess_jpeg

source, weight, evidence, nih, fixtures, protocol = map(Path,sys.argv[1:])
def digest(path):
    with path.open("rb") as file:
        return hashlib.file_digest(file,"sha256").hexdigest()
choice=json.loads(protocol.read_bytes())
def checked_image(src,dst):
    with Image.open(src,formats=("PNG",)) as image:
        pixels=np.array(image)
    if pixels.dtype==np.uint16:
        pixels=np.rint(pixels.astype(np.float64)/257).astype(np.uint8)
    if pixels.ndim!=2 or pixels.dtype!=np.uint8:
        raise ValueError("Unexpected source format for fixed JPEG derivation")
    Image.fromarray(pixels).save(dst,format="JPEG",quality=95,subsampling=0,optimize=False,progressive=False)
    return dict(source_sha256=digest(src),derived_sha256=digest(dst),format="gray JPEG Q95 view-preserving derivative")

torch.use_deterministic_algorithms(True)
start=perf_counter()
model=CheXzeroModel(source,weight,choice["checkpoint_sha256"],threads=4)
loaded=perf_counter()-start
previous=json.loads((nih/"prepared/smoke-private-index.json").read_bytes())
with tempfile.TemporaryDirectory(prefix="cz-qualification-") as directory:
    converted=[]
    for name,path in [
        *[("generated",p) for p in sorted(fixtures.glob("*.png"))[:8]],
        *[("nih_operational",nih/"prepared/images"/r["image"]) for r in previous]
    ]:
        dst=Path(directory)/(str(len(converted))+".jpg")
        converted.append((name,dst,checked_image(path,dst)))
    outputs=[]
    for scope in ("generated","nih_operational"):
        subset=[item for item in converted if item[0]==scope]
        paths=[row[1] for row in subset]
        ids=[row[2]["derived_sha256"] for row in subset]
        begin=perf_counter()
        scores=np.array(model.predict_images(paths,expected_sha256=ids))
        runtime=perf_counter()-begin
        repeated=np.array(model.predict_images(paths,expected_sha256=ids))
        pixels=torch.stack([preprocess_jpeg(path,expected_sha256=fp) for path,fp in zip(paths,ids)])
        with torch.inference_mode():
            embedding=model.model.encode_image(pixels).numpy().astype(np.float64)
        embedding/=np.linalg.norm(embedding,axis=1,keepdims=True)
        similarity=embedding @ model.text_features.numpy().astype(np.float64).T
        independent=1.0/(1.0+np.exp(similarity[:,5:]-similarity[:,:5]))
        difference=float(abs(independent-scores).max())
        if not np.array_equal(scores,repeated) or difference>choice["max_abs_probability_tolerance"] or not np.isfinite(scores).all():
            raise ValueError("Checkpoint repeat or independent probability calculation differs")
        outputs.append(dict(scope=scope,images=len(scores),labels=list(model.labels),maximum_abs_vs_numpy=difference,
                            repeat_bitwise_equal=True,elapsed_seconds=runtime,
                            keyed_scores=[dict(**r[2],scores=row.tolist()) for r,row in zip(subset,scores)]))
target=evidence/"chexzero-single-qualification.json"
target.write_text(json.dumps(dict(status="PASS",checkpoint_sha256=digest(weight),source_hashes=model.source_hashes,
    protocol_sha256=digest(protocol),model_load_seconds=loaded,torch=torch.__version__,results=outputs,
    claim_scope="One official checkpoint, local private inference only. Numerical postprocessing reconstruction, not clinical or full ensemble."),indent=2),encoding="utf-8")
print(json.dumps({"checkpoint":digest(weight),"images_per_scope":[row["images"] for row in outputs],
                  "max_abs":[row["maximum_abs_vs_numpy"] for row in outputs]}))
