"""Compare first two A100 nodes on 64 frozen images for reuse qualification."""
from hashlib import file_digest
import json
from pathlib import Path
import sys
import numpy as np
from PIL import Image
import torch
from cxr_auditbench.adapters.medclip import MedCLIPModel
from cxr_auditbench.adapters.cxr_clip import CXRClipModel
from cxr_auditbench.adapters.chexzero import CheXzeroModel
root,manifest,source,output=map(Path,sys.argv[1:])
rows=[json.loads(line) for line in manifest.read_bytes().splitlines()][:64]
def sha(path):
    with path.open("rb") as f:
        return file_digest(f,"sha256").hexdigest()
paths, hashes = [], []
for i,row in enumerate(rows):
    file=source/row["relative_path"]
    if sha(file)!=row["source_image_sha256"]:
        raise ValueError("Reused sample image differs.")
    target=source/f"reference-{i}.jpg"
    with Image.open(file,formats=["PNG"]) as image:
        if image.mode!="L":
            raise ValueError("Expected frozen grayscale input.")
        image.save(target,quality=95,subsampling=0,optimize=False,progressive=False)
    paths.append(target)
    hashes.append(sha(target))
keyed=json.loads((root/"results/medclip-keyed.json").read_bytes())["records"][:64]
if [r["source_image_sha256"] for r in keyed]!=[r["source_image_sha256"] for r in rows] or [r["derivative_sha256"] for r in keyed]!=hashes:
    raise ValueError("Cross-node JPEG derivative differs from the accepted run.")
torch.use_deterministic_algorithms(True)
cases=[]
for name,cls,weight in (("medclip",MedCLIPModel,"medclip-pytorch_model.bin"),("cxr_clip",CXRClipModel,"r50_m-tensors.pt")):
    saved=json.loads((root/"results"/(name+".json")).read_bytes())
    expected=saved["identity"]["configuration_sha256"]
    asset=root/"assets"
    config_path=asset/(name+"-exact-asset-contract.json")
    if sha(config_path)!=expected:
        raise ValueError("Configuration differs from the original prediction receipt.")
    c=json.loads(config_path.read_bytes())
    c.update(asset_root=str(asset),source_dir=str(asset/("medclip-source" if name=="medclip" else "cxrclip-source")))
    cases.append((name,saved,lambda cls=cls,weight=weight,c=c,saved=saved:cls(
        asset/weight,saved["identity"]["checkpoint_sha256"],c,device="cuda:0",threads=8)))
name="chex_620ee11d836f65104cd77c3764fd11ee787d709b0873ea58ca1acbf89c40c50c"
saved=json.loads((root/"results"/(name+".json")).read_bytes())
member=json.loads((root/"chex/weights/frozen-member-manifest.json").read_bytes())["members"][0]
if member["sha256"]!=saved["identity"]["checkpoint_sha256"]:
    raise ValueError("CheXzero member identity changed.")
cases.append((name,saved,lambda:CheXzeroModel(root/"chex/source",root/"chex/weights"/member["filename"],
                                             member["sha256"],device="cuda:0",threads=8)))
out={}
for name,saved,make in cases:
    model=make()
    current=np.array(model.predict_images(paths,expected_sha256=hashes))
    previous=np.array(saved["scores"][:64])
    maximum=float(np.abs(previous-current).max())
    tolerance=1e-4 if name=="medclip" else 1e-5
    if maximum>tolerance:
        raise ValueError(f"Cross-node tolerance exceeded for {name}: {maximum}")
    out[name]=dict(max_abs=maximum,atol=tolerance,exact_score_matrix=bool(np.array_equal(previous,current)),
                   first_source_sha256=rows[0]["source_image_sha256"])
    del model
    torch.cuda.empty_cache()
output.write_text(json.dumps(dict(status="PASS",images=64,models=out,torch=torch.__version__,
    scope="Project A100 cross-node audit under the pinned CUDA module; sample preselected before comparisons."),indent=2)+"\n")
