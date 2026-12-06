"""Compare exact MedCLIP adapter logits with upstream modules offline on CPU."""
from argparse import ArgumentParser
from hashlib import sha256
import importlib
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

from cxr_auditbench.adapters import medclip
from cxr_auditbench.adapters.model_contract import preserve_legacy_bert_position_ids
from cxr_auditbench.inference import PRIMARY_LABELS
from expand_original_nih_partition import digest

def main(args):
    config=json.loads(args.config.read_bytes())
    root=Path(config["source_dir"])
    for name,expected in medclip.SOURCE_HASHES.items():
        if digest(root/name)!=expected:
            raise ValueError("Upstream source SHA256 differs.")
    if digest(args.weights)!=args.checkpoint:
        raise ValueError("Checkpoint SHA256 differs.")
    sys.path.insert(0,str(root))
    upstream=importlib.import_module("medclip.modeling_medclip")
    text_assets=Path(config["asset_root"])/config["text_encoder_dir"]
    tokenizer=AutoTokenizer.from_pretrained(text_assets,local_files_only=True,trust_remote_code=False,use_fast=False)
    tokenizer.model_max_length=77
    torch.set_num_threads(4)
    torch.use_deterministic_algorithms(True)
    resnet=torchvision.models.resnet50
    def bert(*args,**kwargs):
        cfg=BertConfig.from_pretrained(text_assets,local_files_only=True)
        cfg.output_hidden_states=kwargs.get("output_hidden_states",False)
        return BertModel(cfg)
    with patch.object(upstream.AutoModel,"from_pretrained",side_effect=bert), \
         patch.object(upstream.AutoTokenizer,"from_pretrained",return_value=tokenizer), \
         patch.object(upstream.torchvision.models,"resnet50",side_effect=lambda **_:resnet(weights=None)):
        native=upstream.MedCLIPModel().eval()
    weights=torch.load(args.weights,map_location="cpu",weights_only=True)
    preserve_legacy_bert_position_ids(native.text_model.model,weights,"text_model.model.embeddings.position_ids")
    native.load_state_dict(weights,strict=True)
    del weights
    adapter=medclip.MedCLIPModel(args.weights,args.checkpoint,args.config,threads=4)
    rows=json.loads((args.nih/"prepared/research-private-index.json").read_bytes())
    rows=sorted(rows,key=lambda r:sha256(("medclip-native-diagnostic-v1:"+r["image"]).encode()).digest())[:32]
    variants={
        "frozen_single":{label:[label] for label in PRIMARY_LABELS},
        "prospective_template":{label:["Chest radiograph showing "+label+"."] for label in PRIMARY_LABELS},
        "prospective_polarity":{label:[label,"No "+label] for label in PRIMARY_LABELS},
    }
    results={}
    tensor_delta=0.0
    with TemporaryDirectory() as folder, torch.inference_mode():
        paths, hashes, originals=[],[],[]
        for i,row in enumerate(rows):
            source=args.nih/"prepared/images"/row["image"]
            target=Path(folder)/f"{i}.jpg"
            with Image.open(source,formats=["PNG"]) as im:
                im.convert("L").save(target,quality=95,subsampling=0,optimize=False,progressive=False)
            hashes.append(digest(target))
            originals.append(digest(source))
            paths.append(target)
        wrapped=np.array(adapter.predict_images(paths,expected_sha256=hashes))
        # Re-express the pinned feature-extractor geometry independently using torchvision.
        from torchvision.transforms import functional as F
        features=[]
        for path in paths:
            with Image.open(path) as original:
                image=original.convert("L")
                w,h=image.size
                side=max(224,w,h)
                left,top=(side-w)//2,(side-h)//2
                padded=F.pad(image,[left,top,side-w-left,side-h-top])
                scaled=F.resize(padded,[224,224],interpolation=F.InterpolationMode.BICUBIC)
                pixel=F.pil_to_tensor(scaled).float()/255
                pixel=F.normalize(pixel,[upstream.constants.IMG_MEAN],[upstream.constants.IMG_STD])
                tensor_delta=max(tensor_delta,float((medclip.preprocess_jpeg(path)-pixel.repeat(3,1,1)).abs().max()))
                features.append(pixel)
        image_embeddings=native.encode_image(torch.stack(features))
        for key, prompts in variants.items():
            by_label=[]
            for label in PRIMARY_LABELS:
                tokens=tokenizer(prompts[label],padding=True,truncation=True,max_length=77,return_tensors="pt")
                embedding=native.text_model(tokens["input_ids"],tokens["attention_mask"])
                embedding=embedding/embedding.norm(dim=-1,keepdim=True)
                logits=native.compute_logits(image_embeddings,embedding)
                by_label.append(logits[:,0]-logits[:,1] if key=="prospective_polarity" else logits.mean(dim=1))
            scores=torch.stack(by_label,dim=1).numpy()
            results[key]=(scores,dict(prompts=prompts,score_range=[float(scores.min()),float(scores.max())]))
    native_scores=results["frozen_single"][0]
    limit=2e-5
    delta=float(np.max(np.abs(native_scores-wrapped)))
    if delta>limit or tensor_delta>1e-7 or not np.isfinite(native_scores).all():
        raise ValueError(f"CPU parity boundary exceeded: tensor {tensor_delta}, logits {delta}.")
    payload=dict(status="PASS_EXACT_SOURCE_NATIVE_COMPONENT_PARITY",images=32,
                 selection="Hash-selected archive001 images; fixed before diagnostic inference",
                 exact_upstream_revision=medclip.SOURCE_COMMIT, checkpoint_sha256=args.checkpoint,
                 configuration_sha256=digest(args.config), implementation_sha256=digest(Path(__file__)),
                 frozen_legacy_logits_max_abs_difference=delta, preprocessing_tensor_max_abs_difference=tensor_delta,
                 logits_atol=limit, label_order=list(PRIMARY_LABELS), normalization="Grayscale with upstream mean and SD",
                 variants={name:dict(info,median_absolute_change_vs_frozen=float(np.median(abs(values-native_scores))))
                           for name,(values,info) in results.items()},
                 scope="Technical component parity. Templates were evaluated for score sensitivity without using reference labels or changing the original result.")
    args.output.write_text(json.dumps(payload,indent=2)+"\n",encoding="utf-8")
    print(json.dumps(payload))

if __name__=="__main__":
    parser=ArgumentParser(description=__doc__)
    for name in ("nih","config","weights","output"):
        parser.add_argument(name,type=Path)
    parser.add_argument("checkpoint")
    main(parser.parse_args())
