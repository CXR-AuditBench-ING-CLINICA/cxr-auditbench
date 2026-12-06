"""Identify official checkpoint archives and test restricted tensor inventory loading."""
import hashlib
import json
from pathlib import Path
import pickle
import sys
import zipfile

import torch

root,output=map(Path,sys.argv[1:])
def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream,"sha256").hexdigest()
def inspect(path, key=None):
    result=dict(file=path.name,bytes=path.stat().st_size,sha256=digest(path),pytorch=torch.__version__)
    if zipfile.is_zipfile(path):
        result["unsafe_globals_detected"]=torch.serialization.get_unsafe_globals_in_checkpoint(path)
    try:
        state=torch.load(path,map_location="cpu",weights_only=True)
    except (pickle.UnpicklingError,TypeError,RuntimeError) as error:
        return dict(**result,status="RESTRICTED_LOAD_REJECTED",reason=str(error).splitlines()[:6])
    if key:
        result["outer_keys"]=list(state.keys())
        config=state.get("config")
        if config is not None:
            result["primitive_config"]=json.loads(json.dumps(config,allow_nan=False))
        state=state[key]
    if not isinstance(state,dict) or not state or any(not isinstance(k,str) or not isinstance(v,torch.Tensor)
                                                     for k,v in state.items()):
        return dict(**result,status="INCOMPLETE_TENSOR_ARTIFACT")
    return dict(**result,status="RESTRICTED_TENSOR_LOAD_PASS",tensor_count=len(state),
                tensor_inventory_sha256=hashlib.sha256(json.dumps(
                {k:dict(dtype=str(v.dtype),shape=list(v.shape)) for k,v in sorted(state.items())}).encode()).hexdigest())

results={}
med=root/"medclip-pretrained.zip"
if med.exists():
    with zipfile.ZipFile(med) as archive:
        candidates=[member for member in archive.infolist() if member.filename.rsplit("/",1)[-1]=="pytorch_model.bin"]
        if len(candidates)!=1 or not 0<candidates[0].file_size<=1500_000_000:
            raise ValueError("Official MedCLIP ZIP failed the declared asset contract")
        import shutil
        checkpoint=root/"medclip-pytorch_model.bin"
        with archive.open(candidates[0]) as source, checkpoint.open("wb") as target:
            shutil.copyfileobj(source,target)
    results["MedCLIP"]=dict(official_archive_sha256=digest(med),checkpoint=inspect(checkpoint))
cxr=root/"r50_m.tar"
if cxr.exists():
    results["CXR-CLIP"]=inspect(cxr,key="model")
if not results:
    raise ValueError("No complete official archive is available")
output.write_text(json.dumps(results,indent=2,allow_nan=False),encoding="utf-8")
print(json.dumps({model:info.get("status",info.get("checkpoint",{}).get("status")) for model,info in results.items()}))
