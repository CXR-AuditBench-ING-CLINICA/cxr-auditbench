"""Compare frozen prompt and acquisition conditions on patient-disjoint NIH archive003."""
from hashlib import sha256
import importlib
import importlib.util
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch

import numpy as np
from PIL import Image
import torch
import torchvision
from transformers import AutoTokenizer, BertConfig, BertModel

from cxr_auditbench.adapters import chexzero, cxr_clip, medclip
from cxr_auditbench.adapters.model_contract import PRIMARY_LABELS, preserve_legacy_bert_position_ids
from cxr_auditbench.evaluation.image_research import draw_patients, interval, rank_metrics
from expand_original_nih_partition import digest

nih,assets,chex,evidence,publisher,pfile,output=map(Path,sys.argv[1:])
policy=json.loads(pfile.read_bytes())
manifest=nih/"expanded-analysis-inputs/cohort.jsonl"
if digest(manifest)!=policy["source_cohort_sha256"] or digest(publisher)!=policy["medclip_official_prompts_sha256"]:
    raise ValueError("Cohort or official prompt generator differs.")
rows=[json.loads(line) for line in manifest.read_bytes().splitlines()]
excluded={r["patient_group_id"] for r in rows if r["relative_path"].startswith(("archive-001/","archive-002/"))}
rows=sorted((r for r in rows if r["relative_path"].startswith("archive-003/") and r["patient_group_id"] not in excluded),
            key=lambda r:sha256((policy["hash_namespace"]+r["source_image_sha256"]).encode()).digest())[:policy["sample_limit"]]
torch.set_num_threads(4)
torch.use_deterministic_algorithms(True)
with TemporaryDirectory() as td, torch.inference_mode():
    png,jpeg,png_id,jpeg_id=[],[],[],[]
    for i,r in enumerate(rows):
        src=nih/"expanded"/r["relative_path"]
        if digest(src)!=r["source_image_sha256"]:
            raise ValueError("Source-image SHA256 differs.")
        dst=Path(td)/f"{i}.jpg"
        with Image.open(src,formats=["PNG"]) as im:
            if im.mode!="L":
                raise ValueError("Expected frozen PNG8.")
            im.save(dst,quality=95,subsampling=0,optimize=False,progressive=False)
        png.append(src); jpeg.append(dst); png_id.append(r["source_image_sha256"]); jpeg_id.append(digest(dst))

    cfg_path=evidence/"medclip-exact-asset-contract.json"
    cfg=json.loads(cfg_path.read_bytes())
    source=assets/"medclip-source"
    for n,value in medclip.SOURCE_HASHES.items():
        if digest(source/n)!=value:
            raise ValueError("Native MedCLIP source differs.")
    sys.path.insert(0,str(source))
    native=importlib.import_module("medclip.modeling_medclip")
    spec=importlib.util.spec_from_file_location("medclip.frozen_publisher_prompt_generator",publisher)
    official=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(official)
    ensemble=official.generate_chexpert_class_prompts()
    root=assets/"bert"
    tok=AutoTokenizer.from_pretrained(root,local_files_only=True,trust_remote_code=False,use_fast=False)
    tok.model_max_length=77
    resnet=torchvision.models.resnet50
    def bert(*args,**kwargs):
        cfg=BertConfig.from_pretrained(root,local_files_only=True)
        cfg.output_hidden_states=True
        return BertModel(cfg)
    with patch.object(native.AutoModel,"from_pretrained",side_effect=bert),patch.object(native.AutoTokenizer,"from_pretrained",return_value=tok),patch.object(native.torchvision.models,"resnet50",side_effect=lambda **_:resnet(weights=None)):
        model=native.MedCLIPModel().eval()
    weight=assets/"medclip-pytorch_model.bin"
    if digest(weight)!=json.loads((evidence/"medclip-nih-archive001-results.json").read_bytes())["checkpoint_sha256"]:
        raise ValueError("MedCLIP weights differ.")
    st=torch.load(weight,map_location="cpu",weights_only=True)
    preserve_legacy_bert_position_ids(model.text_model.model,st,"text_model.model.embeddings.position_ids")
    model.load_state_dict(st,strict=True); del st
    def load_png(path,expected):
        b=Path(path).read_bytes()
        if sha256(b).hexdigest()!=expected or not b.startswith(b"\x89PNG\r\n\x1a\n"):
            raise ValueError("PNG evidence failed.")
        return b
    def encode(paths,hashes):
        output=[]
        for i in range(0,len(paths),16):
            pix=torch.stack([medclip.preprocess_jpeg(p,expected_sha256=d) for p,d in zip(paths[i:i+16],hashes[i:i+16])])
            output.append(model.encode_image(pix))
        return torch.cat(output)
    e=encode(jpeg,jpeg_id)
    with patch.object(medclip,"image_bytes",side_effect=load_png):
        ep=encode(png,png_id)
    def text_score(encoding,prompts,pool):
        out=[]
        for label in PRIMARY_LABELS:
            tokens=tok(prompts[label],padding=True,truncation=True,max_length=77,return_tensors="pt")
            pieces=[model.text_model(tokens["input_ids"][i:i+24],tokens["attention_mask"][i:i+24])
                    for i in range(0,len(tokens["input_ids"]),24)]
            text=torch.cat(pieces)
            logits=model.compute_logits(encoding,text/text.norm(dim=-1,keepdim=True))
            out.append(logits[:,0]-logits[:,1] if pool=="contrast" else logits.mean(1))
        return torch.stack(out,1)
    single={k:[k] for k in PRIMARY_LABELS}
    contrast={k:[k,"No "+k] for k in PRIMARY_LABELS}
    base=text_score(e,single,"mean")
    ensemble_scores=text_score(e,ensemble,"mean")
    values={"medclip":dict(base=base.numpy(),publisher_ensemble=ensemble_scores.numpy(),
               publisher_five_class_softmax=ensemble_scores.softmax(1).numpy(),
               positive_minus_negative=text_score(e,contrast,"contrast").numpy(),
               native_png=text_score(ep,single,"mean").numpy())}
    del model
    for model_id,config_file,weight_file in (("cxr_clip","cxr_clip-exact-asset-contract.json","r50_m-tensors.pt"),):
        path=evidence/config_file
        conf=json.loads(path.read_bytes())
        digest_weight=json.loads((evidence/"cxrclip-nih-archive001-results.json").read_bytes())["checkpoint_sha256"]
        model=cxr_clip.CXRClipModel(assets/weight_file,digest_weight,conf,threads=4)
        def score(m,paths,hashes): return np.asarray([s for i in range(0,len(paths),16) for s in m.predict_images(paths[i:i+16],expected_sha256=hashes[i:i+16])])
        orig=score(model,jpeg,jpeg_id)
        with patch.object(cxr_clip,"image_bytes",side_effect=load_png):
            native_png=score(model,png,png_id)
        del model
        conf["prompts"]={k:["No radiographic evidence of "+k+".","Chest radiograph demonstrates "+k+"."] for k in PRIMARY_LABELS}
        alternative_assets=cxr_clip.load_assets(conf,family="cxr_clip",source_commit=cxr_clip.SOURCE_COMMIT,
                       source_hashes=cxr_clip.SOURCE_HASHES,preprocessing_profile=cxr_clip.PREPROCESSING_PROFILE,
                       adapter_file=cxr_clip.__file__)
        # Experimental contrast only. The production adapter still requires its original [No label, label] pair.
        alternate=cxr_clip._build_runtime(alternative_assets,cxr_clip.verified_bytes(assets/weight_file,digest_weight),
                                         Path(weight_file).suffix,"cpu",4)
        values[model_id]=dict(base=orig,native_png=native_png,sentence_contrast=score(alternate,jpeg,jpeg_id))
        del alternate
    member=json.loads((evidence/"chexzero-nih-archive001-results.json").read_bytes())["checkpoint_sha256"]
    weights=json.loads((chex/"weights/frozen-member-manifest.json").read_bytes())["members"]
    exact=next(row["filename"] for row in weights if row["sha256"]==member)
    adapter=chexzero.CheXzeroModel(chex/"source",chex/"weights"/exact,member,threads=4)
    def cscore(): return np.asarray([s for i in range(0,len(jpeg),16) for s in adapter.predict_images(jpeg[i:i+16],expected_sha256=jpeg_id[i:i+16])])
    c_orig=cscore()
    pin=chex/"source/simple_tokenizer.py"
    token=chexzero._source_module("_mvp_chex_token",chexzero._verified_bytes(pin,chexzero.SOURCE_HASHES["simple_tokenizer.py"]),pin)
    tokenizer=token.SimpleTokenizer(bpe_path=str(chex/"source/bpe_simple_vocab_16e6.txt.gz"))
    phrases=["Chest radiograph demonstrates "+k+"." for k in PRIMARY_LABELS]+["No radiographic evidence of "+k+"." for k in PRIMARY_LABELS]
    ts=torch.zeros((len(phrases),77),dtype=torch.long)
    for i,p in enumerate(phrases):
        seq=[tokenizer.encoder["<|startoftext|>"],*tokenizer.encode(p),tokenizer.encoder["<|endoftext|>"]]
        ts[i,:len(seq)]=torch.tensor(seq)
    feat=adapter.model.encode_text(ts)
    adapter.text_features=feat/feat.norm(dim=-1,keepdim=True)
    values["chexzero_single"]=dict(base=c_orig,sentence_contrast=cscore())

groups=np.array([r["patient_group_id"] for r in rows])
draw,idx=draw_patients(groups,policy["replicates"],policy["seed"])
out={}
for model,conditions in values.items():
    out[model]={}
    for condition,scores in conditions.items():
        result={}
        for i,label in enumerate(PRIMARY_LABELS):
            target=np.asarray([r["reference_labels"][label] for r in rows])
            pos,neg=len(set(groups[target==1])),len(set(groups[target==0]))
            weights=np.ones(len(rows))
            base=conditions["base"][:,i]
            delta=rank_metrics(target,scores[:,i],draw,idx,weights)-rank_metrics(target,base,draw,idx,weights)
            actual=rank_metrics(target,scores[:,i],np.ones((1,draw.shape[1])),idx,weights)[0]
            ref=rank_metrics(target,base,np.ones((1,draw.shape[1])),idx,weights)[0]
            result[label]=dict(auroc=float(actual[0]) if np.isfinite(actual[0]) else None,
                paired_auroc_difference=float(actual[0]-ref[0]) if np.isfinite(actual[0]-ref[0]) else None,
                auroc_interval=interval(delta[:,0],pos>=15 and neg>=15,.95,.99),positive_patients=pos,negative_patients=neg,
                median_abs_score_difference=float(np.median(abs(scores[:,i]-base))))
        out[model][condition]=result
output.write_text(json.dumps(dict(policy=policy,protocol_sha256=digest(pfile),images=len(rows),patients=len(set(groups)),
                patient_overlap_with_archive001_archive002=0,publisher_prompt_counts={key:len(ensemble[key]) for key in PRIMARY_LABELS},
                models=out,scope="Held-out NIH weak reference. Publisher prompt/scoring mechanics on target labels and admitted weights, not the publisher's official CheXpert evaluation cohort."),
                allow_nan=False,indent=2)+"\n",encoding="utf-8")
