"""Extend frozen NIH grounding using verified local PNG and derived JPEG cohorts."""
from argparse import ArgumentParser
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter

from PIL import Image

from cxr_auditbench.adapters import cxr_clip, medclip
from cxr_auditbench.inference import PRIMARY_LABELS

def digest(path):
    return sha256(path.read_bytes()).hexdigest()

def run(args):
    import torch
    from cxr_auditbench.evaluation.image_research import summarize_binary

    manifest = args.nih / "expanded-analysis-inputs/cohort.jsonl"
    if digest(manifest) != args.manifest_sha256:
        raise ValueError("Frozen NIH source cohort differs.")
    rows = [json.loads(line) for line in manifest.read_bytes().splitlines()]
    rows = [row for row in rows if Path(row["relative_path"]).parts[0] == args.archive]
    if not rows:
        raise ValueError("The frozen manifest has no rows for this partition.")
    torch.use_deterministic_algorithms(True)
    classes = {"medclip": (medclip.MedCLIPModel, "medclip-pytorch_model.bin"),
               "cxr_clip": (cxr_clip.CXRClipModel, "r50_m-tensors.pt")}
    for name in args.models:
        cls, weight = classes[name]
        cfg = args.evidence / f"{name}-exact-asset-contract.json"
        prior = args.evidence / ("medclip-nih-archive001-results.json" if name == "medclip"
                                 else "cxrclip-nih-archive001-results.json")
        state = json.loads(prior.read_bytes())["checkpoint_sha256"]
        destination = args.output / f"{args.archive}-{name}.json"
        if destination.exists():
            raise FileExistsError(destination.name)
        started = perf_counter()
        model = cls(args.assets / weight, state, cfg, threads=4)
        pred, inputs = [], []
        with TemporaryDirectory(prefix="cxr-nih-jpeg-") as tmp:
            for start in range(0, len(rows), 16):
                paths, hashes = [], []
                for i, row in enumerate(rows[start:start + 16]):
                    relative = Path(row["relative_path"])
                    if relative.parts[:2] != (args.archive, "images") or len(relative.parts) != 3:
                        raise ValueError("Unexpected frozen image path.")
                    source = args.nih / "expanded" / relative
                    if digest(source) != row["source_image_sha256"]:
                        raise ValueError("Frozen source-image SHA256 differs.")
                    target = Path(tmp) / f"{i}.jpg"
                    with Image.open(source, formats=["PNG"]) as image:
                        if image.mode != "L":
                            raise ValueError("Expected qualified grayscale PNG8.")
                        image.save(target, quality=95, subsampling=0, optimize=False, progressive=False)
                    paths.append(target)
                    hashes.append(digest(target))
                inputs.extend(hashes)
                pred.extend(model.predict_images(paths, expected_sha256=hashes))
                if start % 256 == 0:
                    print(name, args.archive, len(pred), len(rows), flush=True)
        metrics = {label: summarize_binary([row["reference_labels"][label] for row in rows],
                    [score[i] for score in pred], probabilities=False) for i,label in enumerate(PRIMARY_LABELS)}
        payload = dict(status="COMPLETE_FROZEN_PARTITION", archive=args.archive, model=name,
                       cohort_sha256=args.manifest_sha256, checkpoint_sha256=state,
                       configuration_sha256=digest(cfg), implementation_sha256=digest(Path(__file__)),
                       images=len(rows), patients=len({row["patient_group_id"] for row in rows}),
                       runtime_seconds=perf_counter()-started, metrics=metrics,
                       score_semantics=model.score_semantics,
                       records=[dict(source_image_sha256=row["source_image_sha256"], derivative_sha256=d,
                                     scores=s) for row,d,s in zip(rows, inputs, pred)])
        with destination.open("x", encoding="utf-8") as stream:
            json.dump(payload, stream, indent=2, allow_nan=False)
        print(name, args.archive, "complete", len(rows), flush=True)
        del model

if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    for arg in ("nih", "evidence", "assets", "output"):
        cli.add_argument(arg, type=Path)
    cli.add_argument("manifest_sha256")
    cli.add_argument("archive")
    cli.add_argument("models", nargs="+", choices=("medclip", "cxr_clip"))
    run(cli.parse_args())
