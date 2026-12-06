"""Project the exact official CXR-CLIP checkpoint to its inert tensor prefix."""
from collections import Counter
from hashlib import file_digest,sha256
import json
from pathlib import Path
import pickletools
import shutil
import sys
import zipfile

import torch

source,out,witness=map(Path,sys.argv[1:])
EXPECTED="55eb5e584106beaa0c61f73e33a16bb90800928027fa56f96f39e4e40b8df7d5"
def digest(path):
    with path.open("rb") as handle:
        return file_digest(handle,"sha256").hexdigest()
def need(condition,message):
    if not condition:
        raise ValueError(message)
need(digest(source)==EXPECTED,"Only the exact recorded official artifact is supported.")
with zipfile.ZipFile(source) as archive:
    original=archive.read("archive/data.pkl")
    ops=list(pickletools.genops(original))
    by_position={pos:(op.name,arg) for op,arg,pos in ops}
    need(by_position[6]==("BINUNICODE","model") and by_position[106620][0]=="BUILD"
         and by_position[106621]==("BINUNICODE","optimizer"),"Exact tensor extent differs.")
    # Close the root dictionary's existing MARK and stop before training state/config.
    tensor_pickle=original[:106621]+b"u."
    operations=list(pickletools.genops(tensor_pickle))
    globals_seen={arg for operation,arg,_ in operations if operation.name=="GLOBAL"}
    need(globals_seen=={"collections OrderedDict","torch._utils _rebuild_tensor_v2","torch FloatStorage","torch LongStorage"},
         "Non-tensor global appeared in the isolated prefix.")
    storages={int(arg) for operation,arg,_ in operations if operation.name=="BINUNICODE" and isinstance(arg,str) and arg.isdigit()}
    need(storages==set(range(525)),"Unexpected original model storage index.")
    # Read the exact selected scalar values from offset-bound primitives without decoding any config object.
    expected_meta={
        206370:("BININT2",256),217029:("BINUNICODE","clip_custom"),217209:("BINFLOAT",.07),
        217562:("BINUNICODE","torchvision"),217735:("BINUNICODE","resnet"),217909:("NEWTRUE",None),218077:("BININT2",512),
        218426:("BINUNICODE","huggingface"),218599:("BINUNICODE","emilyalsentzer/Bio_ClinicalBERT"),
        218798:("NEWTRUE",None),218969:("NEWFALSE",None),219125:("BINUNICODE","eos"),
        219295:("BINUNICODE","/data/project/rw/storage/huggingface"),219506:("NEWTRUE",None),
        219663:("NEWTRUE",None),220011:("BINUNICODE","linear"),220182:("BINFLOAT",.1),220347:("BININT2",512)
    }
    need(all(by_position[x]==v for x,v in expected_meta.items()),"Frozen scalar config witness differs.")
    storage_hashes={}
    with zipfile.ZipFile(out,"x",compression=zipfile.ZIP_STORED,allowZip64=True) as destination:
        destination.writestr("archive/data.pkl",tensor_pickle)
        destination.writestr("archive/byteorder",b"little")
        destination.writestr("archive/version",archive.read("archive/version"))
        for key in sorted(storages):
            name=f"archive/data/{key}"
            with archive.open(name) as payload,destination.open(name,"w",force_zip64=True) as target:
                verification=sha256()
                while block:=payload.read(1024*1024):
                    verification.update(block)
                    target.write(block)
                storage_hashes[str(key)]=verification.hexdigest()
with zipfile.ZipFile(out) as derived:
    for key,expected in storage_hashes.items():
        with derived.open("archive/data/"+key) as stream:
            need(file_digest(stream,"sha256").hexdigest()==expected,"Projected storage bytes changed.")
loaded=torch.load(out,map_location="cpu",weights_only=True)
need(set(loaded)=={"model"} and len(loaded["model"])==525 and
     all(isinstance(v,torch.Tensor) for v in loaded["model"].values()),"Restricted tensor load differs.")
snapshot=dict(status="PASS",original_sha256=EXPECTED,tensor_only_sha256=digest(out),tensors=len(loaded["model"]),
            storage_sha256=storage_hashes,data_pickle_prefix_bytes=106621,
            configuration_scalar_offsets=expected_meta,
            config={"text_max_length":256,"model_config":{"name":"clip_custom","temperature":.07,
            "image_encoder":{"source":"torchvision","name":"resnet","pretrained":True,"simsiam_predict_dim":512},
            "text_encoder":{"source":"huggingface","name":"emilyalsentzer/Bio_ClinicalBERT","pretrained":True,
                 "gradient_checkpointing":False,"pooling":"eos","cache_dir":"/data/project/rw/storage/huggingface",
                 "trust_remote_code":True,"mlm_head":True},
            "projection_head":{"name":"linear","dropout":.1,"proj_dim":512}}},
            restricted_load=True,operation_counts=dict(Counter(op.name for op,_,_ in operations)),
            scope="Unexecuted author configuration scalars and exact original tensor storage bytes; optimizer omitted.")
witness.write_text(json.dumps(snapshot,indent=2,allow_nan=False),encoding="utf-8")
print(json.dumps({"tensors":snapshot["tensors"],"sha256":snapshot["tensor_only_sha256"]}))
