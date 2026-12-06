"""Prospectively hash-select a 128-image CheXzero expansion execution shard."""
from argparse import ArgumentParser
from hashlib import sha256
import json
from math import fsum
from pathlib import Path
from tempfile import TemporaryDirectory

from PIL import Image
import torch
from cxr_auditbench.adapters.chexzero import CheXzeroModel, PRIMARY_LABELS
from cxr_auditbench.evaluation.image_research import summarize_binary
from expand_original_nih_partition import digest

def main(args):
    manifest=args.nih/"expanded-analysis-inputs/cohort.jsonl"
    if digest(manifest)!=args.cohort_sha256:
        raise ValueError("Cohort manifest hash differs.")
    members=json.loads((args.chex/"weights/frozen-member-manifest.json").read_bytes())["members"]
    if len(members)!=10 or len({m["sha256"] for m in members})!=10:
        raise ValueError("Expected the admitted ten distinct members.")
    rows=[json.loads(line) for line in manifest.read_bytes().splitlines()]
    rows=sorted((r for r in rows if r["relative_path"].startswith("archive-002/images/")),
                key=lambda r:sha256(("chexzero-archive002-shard-v1:"+r["source_image_sha256"]).encode()).digest())[:128]
    torch.use_deterministic_algorithms(True)
    with TemporaryDirectory() as directory:
        paths, hashes, scores = [],[],{}
        for i,row in enumerate(rows):
            src=args.nih/"expanded"/row["relative_path"]
            if digest(src)!=row["source_image_sha256"]:
                raise ValueError("Source image digest differs.")
            path=Path(directory)/f"{i}.jpg"
            with Image.open(src,formats=["PNG"]) as image:
                if image.mode!="L":
                    raise ValueError("Expected a grayscale PNG8.")
                image.save(path,quality=95,subsampling=0,optimize=False,progressive=False)
            paths.append(path)
            hashes.append(digest(path))
        for member in members:
            model=CheXzeroModel(args.chex/"source", args.chex/"weights"/member["filename"],member["sha256"],threads=4)
            scores[member["sha256"]]=[row for j in range(0,len(paths),16)
                                      for row in model.predict_images(paths[j:j+16],expected_sha256=hashes[j:j+16])]
            print(member["filename"],len(scores[member["sha256"]]),flush=True)
            del model
        single="8f5f2679d205476b2e8f8c5112d010008b85ee3d17286cf4d301e50857282006"
        ensemble=[[fsum(s[i][j] for s in scores.values())/10 for j in range(5)] for i in range(len(paths))]
        def metrics(pred):
            return {label:summarize_binary([r["reference_labels"][label] for r in rows],
                    [s[i] for s in pred],probabilities=False) for i,label in enumerate(PRIMARY_LABELS)}
        with args.output.open("x",encoding="utf-8") as stream:
            json.dump(dict(images=len(rows),patients=len({r["patient_group_id"] for r in rows}),
                cohort_sha256=args.cohort_sha256,implementation_sha256=digest(Path(__file__)),
                single_checkpoint_sha256=single,members=members,selection="hash-ordered prefix of archive002, scores unused",
                single=metrics(scores[single]),ensemble=metrics(ensemble),
                records=[dict(source_image_sha256=row["source_image_sha256"],derivative_sha256=jpeg,
                              single_scores=a,ensemble_scores=b) for row,jpeg,a,b in zip(rows,hashes,scores[single],ensemble)]),stream,indent=2)
if __name__=="__main__":
    p=ArgumentParser(description=__doc__)
    for item in ("nih","chex","output"):
        p.add_argument(item,type=Path)
    p.add_argument("cohort_sha256")
    main(p.parse_args())
