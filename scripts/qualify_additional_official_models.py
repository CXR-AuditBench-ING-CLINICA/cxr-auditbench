"""Perform an offline deterministic CPU qualification on staged exact author artifacts."""
from hashlib import file_digest
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from time import perf_counter

import numpy as np
from PIL import Image
import torch
from transformers import AutoTokenizer
from cxr_auditbench.adapters import cxr_clip,medclip
from cxr_auditbench.inference import PRIMARY_LABELS

asset, evidence, nih, generated, raw_protocol=map(Path,sys.argv[1:6])
requested=sys.argv[6]
protocol=json.loads(raw_protocol.read_bytes())
def digest(path):
    with path.open("rb") as stream:
        return file_digest(stream,"sha256").hexdigest()
def require(x,text):
    if not x:
        raise ValueError(text)
def write(path,value):
    path.write_text(json.dumps(value,indent=2,allow_nan=False)+"\n",encoding="utf-8")
bert=asset/"bert"
examples=[label for label in PRIMARY_LABELS]+["No "+label for label in PRIMARY_LABELS]
# The immutable publisher snapshot has config and vocabulary, with no tokenizer_config.json.
# Capture the default on a temporary unmodified source directory and compare to the manifest sidecar.
with TemporaryDirectory(prefix="official-bert-tokenizer-") as scratch:
    import shutil
    for name in ("config.json","vocab.txt"):
        shutil.copyfile(bert/name,Path(scratch)/name)
    vendor=AutoTokenizer.from_pretrained(scratch,local_files_only=True,trust_remote_code=False,use_fast=False)
    defaults=dict(tokenizer_class="BertTokenizer",do_lower_case=bool(vendor.do_lower_case))
    write(bert/"tokenizer_config.json",defaults)
    derived=AutoTokenizer.from_pretrained(bert,local_files_only=True,trust_remote_code=False,use_fast=False)
    require(vendor(examples)["input_ids"]==derived(examples)["input_ids"],"Materialized tokenizer defaults changed official ids.")
write(evidence/"bioclinicalbert-tokenizer-defaults.json",dict(revision=protocol["source_text_revision"],
    derived_config=defaults,matched_prompt_count=len(examples),
    files={path.name:digest(path) for path in bert.iterdir() if path.is_file()}))
torch.use_deterministic_algorithms(True)
if requested=="cxr_clip":
    mod,cls,folder=cxr_clip,cxr_clip.CXRClipModel,"cxrclip-source"
    proof=json.loads((evidence/"cxrclip-tensor-extraction.json").read_bytes())
    artifact=asset/"r50_m-tensors.pt"
    sha=proof["tensor_only_sha256"]
    extra=dict(**proof["config"],checkpoint_config_verified=True,probability_method="binary_prompt_softmax")
    prompts={label:["No "+label,label] for label in PRIMARY_LABELS}
else:
    mod,cls,folder=medclip,medclip.MedCLIPModel,"medclip-source"
    recorded=json.loads((evidence/"original-model-restricted-artifact-inspection.json").read_bytes())["MedCLIP"]["checkpoint"]
    require(recorded["status"]=="RESTRICTED_TENSOR_LOAD_PASS","Official MedCLIP tensor inventory is unavailable")
    artifact=asset/"medclip-pytorch_model.bin"
    sha=recorded["sha256"]
    extra=dict(text_max_length=77,probability_method="scaled_similarity_logits",prompt_pooling="mean")
    prompts={label:[label] for label in PRIMARY_LABELS}
cfg=dict(schema_version="model-assets-0.1.0",status="frozen",family=requested,source_commit=mod.SOURCE_COMMIT,
    official_source_sha256=mod.SOURCE_HASHES,variant="resnet50",preprocessing_profile=mod.PREPROCESSING_PROFILE,
    labels=list(PRIMARY_LABELS),text_encoder_id="emilyalsentzer/Bio_ClinicalBERT",
    text_encoder_revision=protocol["source_text_revision"],asset_root=str(asset),source_dir=str(asset/folder),
    text_encoder_dir="bert",files={"bert/"+a.name:digest(a) for a in bert.iterdir() if a.is_file()},prompts=prompts,**extra)
cfg_path=evidence/(requested+"-exact-asset-contract.json")
write(cfg_path,cfg)
start=perf_counter()
model=cls(artifact,sha,cfg_path,threads=4)
loading=perf_counter()-start
previous=json.loads((nih/"prepared/smoke-private-index.json").read_bytes())
inputs=[("generated",p) for p in sorted(generated.glob("*.png"))[:8]]
inputs.extend(("nih_operational",nih/"prepared/images"/r["image"]) for r in previous)
out={}
with TemporaryDirectory(prefix="original-medical-model-") as scratch:
    jpeg=[]
    for i,(scope,path) in enumerate(inputs):
        with Image.open(path,formats=("PNG",)) as image:
            pixels=np.array(image)
        if pixels.dtype==np.uint16:
            pixels=np.rint(pixels.astype(np.float64)/257).astype(np.uint8)
        require(pixels.ndim==2 and pixels.dtype==np.uint8,"Unexpected frozen source format.")
        output=Path(scratch)/(str(i)+".jpg")
        Image.fromarray(pixels).save(output,format="JPEG",quality=95,subsampling=0,optimize=False,progressive=False)
        jpeg.append((scope,path,output,digest(output)))
    for scope in ("generated","nih_operational"):
        subset=[row for row in jpeg if row[0]==scope]
        files=[row[2] for row in subset]
        hashes=[row[3] for row in subset]
        start=perf_counter()
        first=np.array(model.predict_images(files,expected_sha256=hashes))
        runtime=perf_counter()-start
        second=np.array(model.predict_images(files,expected_sha256=hashes))
        require(first.shape==(8,5) and np.isfinite(first).all() and np.array_equal(first,second),
                "Deterministic finite score acceptance failed.")
        out[scope]=dict(elapsed=runtime,images=8,repeat_bitwise_equal=True,
            rows=[dict(png_sha256=digest(entry[1]),jpeg_sha256=entry[3],scores=score.tolist())
                for entry,score in zip(subset,first)])
write(evidence/(requested+"-official-qualification.json"),dict(status="PASS",
    scope="Local technical qualification of the exact official weight derivatives.",protocol_sha256=digest(raw_protocol),
    source_hashes=model.source_hashes,checkpoint_sha256=model.checkpoint_sha256,torch=torch.__version__,
    score_semantics=model.score_semantics,load_seconds=loading,results=out))
print(requested,"PASS",sha)
