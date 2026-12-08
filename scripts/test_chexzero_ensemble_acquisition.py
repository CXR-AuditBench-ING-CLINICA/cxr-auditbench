"""Audit the exact single and ten-member CheXzero with frozen prompts and PNG/JPEG."""
from hashlib import sha256
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

import cv2
import numpy as np
from PIL import Image
import torch

from cxr_auditbench.adapters import chexzero as cz
from cxr_auditbench.evaluation.image_research import draw_patients, interval, rank_metrics
from expand_original_nih_partition import digest

nih,root,prior,cohort_receipt,protocol,out=map(Path,sys.argv[1:])
source=nih/"expanded-analysis-inputs/cohort.jsonl"
pins=json.loads(protocol.read_bytes())
frozen=json.loads(prior.read_bytes())["policy"]
receipt=json.loads(cohort_receipt.read_bytes())
if digest(source)!=frozen["source_cohort_sha256"]:
    raise ValueError("Unexpected NIH frame.")
rows=[json.loads(line) for line in source.read_bytes().splitlines()]
exclude={r["patient_group_id"] for r in rows if r["relative_path"].startswith(("archive-001/","archive-002/"))}
rows=sorted((r for r in rows if r["relative_path"].startswith("archive-003/") and r["patient_group_id"] not in exclude),
            key=lambda r:sha256((frozen["hash_namespace"]+r["source_image_sha256"]).encode()).digest())[:frozen["sample_limit"]]
if sha256(json.dumps(rows,sort_keys=True,separators=(",",":")).encode()).hexdigest()!=receipt["cohort_sha256"]:
    raise ValueError("Prompt holdout coverage differs.")
members_path=root/"weights/frozen-member-manifest.json"
members=json.loads(members_path.read_bytes())["members"]
if digest(members_path)!="092f0dfacbbac113103b987356ff1d6b87d46dacd72fc4adbb7b509bef1b5738":
    raise ValueError("Ensemble identity differs.")
single="8f5f2679d205476b2e8f8c5112d010008b85ee3d17286cf4d301e50857282006"

def transform(bytes_):
    bgr=cv2.imdecode(np.frombuffer(bytes_,np.uint8),cv2.IMREAD_COLOR)
    rgb=Image.fromarray(cv2.cvtColor(bgr,cv2.COLOR_BGR2RGB))
    scale=320/max(rgb.size)
    scaled=rgb.resize(tuple(int(length*scale) for length in rgb.size),Image.Resampling.LANCZOS)
    patch=Image.new("L",(320,320))
    patch.paste(scaled,((320-scaled.width)//2,(320-scaled.height)//2))
    tensor=torch.from_numpy(np.asarray(patch,np.float32).copy())
    tensor=(tensor-101.48761)/83.43944
    return torch.nn.functional.interpolate(tensor[None,None],size=(224,224),mode="bicubic",
                                           align_corners=False,antialias=False)[0].repeat(3,1,1)

torch.set_num_threads(4)
torch.use_deterministic_algorithms(True)
with TemporaryDirectory() as d,torch.inference_mode():
    png,jpeg=[],[]
    for i,row in enumerate(rows):
        file=nih/"expanded"/row["relative_path"]
        if digest(file)!=row["source_image_sha256"]:
            raise ValueError("Wrong archived image.")
        derived=Path(d)/f"{i}.jpg"
        with Image.open(file,formats=["PNG"]) as im:
            if im.mode!="L":
                raise ValueError("Expected PNG grayscale.")
            im.save(derived,quality=95,subsampling=0,optimize=False,progressive=False)
        png.append(transform(file.read_bytes()))
        jpeg.append(transform(derived.read_bytes()))
        if not torch.equal(jpeg[-1],cz.preprocess_jpeg(derived,expected_sha256=digest(derived))):
            raise ValueError("Independent transform does not reproduce production JPEG tensor.")
    png,jpeg=map(torch.stack,(png,jpeg))
    token_path=root/"source/simple_tokenizer.py"
    module=cz._source_module("_mvp_chexzero_tok",cz._verified_bytes(token_path,cz.SOURCE_HASHES["simple_tokenizer.py"]),token_path)
    tok=module.SimpleTokenizer(bpe_path=str(root/"source/bpe_simple_vocab_16e6.txt.gz"))
    phrases=["Chest radiograph demonstrates "+k+"." for k in cz.PRIMARY_LABELS]+["No radiographic evidence of "+k+"." for k in cz.PRIMARY_LABELS]
    tokens=torch.zeros((10,77),dtype=torch.long)
    for i,text in enumerate(phrases):
        seq=[tok.encoder["<|startoftext|>"],*tok.encode(text),tok.encoder["<|endoftext|>"]]
        tokens[i,:len(seq)]=torch.tensor(seq)
    def normalized(v):
        return v/v.norm(dim=-1,keepdim=True)
    scores={}
    for member in members:
        model=cz.CheXzeroModel(root/"source",root/"weights"/member["filename"],member["sha256"],threads=4)
        e_jpeg=torch.cat([normalized(model.model.encode_image(jpeg[i:i+16])) for i in range(0,len(rows),16)])
        e_png=torch.cat([normalized(model.model.encode_image(png[i:i+16])) for i in range(0,len(rows),16)])
        frozen_text=model.text_features
        alternative=normalized(model.model.encode_text(tokens))
        def compare(e,t):
            z=e@t.T
            return torch.sigmoid(z[:,:5]-z[:,5:]).numpy().astype(np.float64)
        scores[member["sha256"]]=dict(base=compare(e_jpeg,frozen_text),
            sentence_contrast=compare(e_jpeg,alternative),native_png=compare(e_png,frozen_text))
        print(member["filename"],len(rows),flush=True)
        del model
variants={key:np.mean(np.stack([result[key] for result in scores.values()]),axis=0) for key in scores[single]}
statuses={}
g=np.asarray([r["patient_group_id"] for r in rows])
draws,idx=draw_patients(g,pins["replicates"],pins["seed"])
for name,conditions in (("chexzero_single",scores[single]),("chexzero_published_ensemble_10",variants)):
    statuses[name]={}
    for condition,v in conditions.items():
        labels={}
        for i,label in enumerate(cz.PRIMARY_LABELS):
            target=np.asarray([r["reference_labels"][label] for r in rows])
            pos,neg=len(set(g[target==1])),len(set(g[target==0]))
            def auc(s,d):
                return rank_metrics(target,s,d,idx,np.ones(len(rows)))[:,0]
            actual=auc(v[:,i],np.ones((1,draws.shape[1])))[0]
            baseline=auc(conditions["base"][:,i],np.ones((1,draws.shape[1])))[0]
            d=auc(v[:,i],draws)-auc(conditions["base"][:,i],draws)
            labels[label]=dict(auroc=float(actual),paired_auroc_difference=float(actual-baseline),
                auroc_interval=interval(d,pos>=15 and neg>=15,.95,.99),positive_patients=pos,negative_patients=neg,
                median_abs_score_difference=float(np.median(np.abs(v[:,i]-conditions["base"][:,i]))))
        statuses[name][condition]=labels
out.write_text(json.dumps(dict(protocol_sha256=digest(protocol),cohort_sha256=receipt["cohort_sha256"],
                images=len(rows),patients=len(set(g)),models=statuses,member_manifest_sha256=digest(members_path),
                scope="Same-patient-excluded NIH weak-reference holdout. No calibration or external independence claim."),
                indent=2,allow_nan=False)+"\n",encoding="utf-8")
