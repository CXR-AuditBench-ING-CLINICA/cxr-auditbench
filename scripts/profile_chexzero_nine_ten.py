"""Run paired nine/ten-member timing and clean score replay on NIH."""
import hashlib
import io
import json
import os
from pathlib import Path
import sys
import tarfile
from time import perf_counter

import numpy as np
from PIL import Image
import torch

from cxr_auditbench.adapters.chexzero import CheXzeroModel


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


root, previous, scratch, output = map(Path, sys.argv[1:5])
mode = sys.argv[5] if len(sys.argv) == 6 else 'profile'
if mode not in ('profile', 'historical_runtime'):
    raise ValueError('Unknown profile mode.')
cohort = previous / "frozen-official-test/cohort.jsonl"
manifest = root / "chex/weights/frozen-member-manifest.json"
cohort_hash = "35157ed38ac7f77d9a720773337515a1557c30d71bd2864448e003c0be5056b8"
prior = json.loads((root / "prior/chexzero-ensemble-nih-archive001-results.json").read_bytes())
if digest(cohort) != cohort_hash or digest(manifest) != prior["ensemble_artifact_sha256"]:
    raise ValueError("Historical cohort or member manifest differs.")
members = sorted(json.loads(manifest.read_bytes())["members"], key=lambda row: row["sha256"])
if len(members) != 10 or len({row["sha256"] for row in members}) != 10:
    raise ValueError("Expected ten distinct checkpoints.")
rows = [json.loads(line) for line in cohort.read_bytes().splitlines()]
earlier = {row["patient_group_id"] for row in rows
           if row["relative_path"].startswith(tuple(f"archive-{i:03}/" for i in range(1, 5)))}
selected = sorted(((i, row) for i, row in enumerate(rows) if row["relative_path"].startswith("archive-005/")
                   and row["patient_group_id"] not in earlier),
                  key=lambda item: hashlib.sha256(("chex-profile-v1:" + item[1]["source_image_sha256"]).encode()).digest())[:128]
if len(selected) != 128:
    raise ValueError("Missing frozen profile support.")
paths, hashes = [], []
started = perf_counter()
with tarfile.open(previous / "acquisition/local-stage/archive-005.tar") as source:
    for step, (_, row) in enumerate(selected):
        entry = source.getmember(row["relative_path"])
        if not entry.isfile():
            raise ValueError("Selected input is not a regular file.")
        with source.extractfile(entry) as stream:
            raw = stream.read()
        if hashlib.sha256(raw).hexdigest() != row["source_image_sha256"]:
            raise ValueError("Source PNG differs.")
        path = scratch / f"{step:03}.jpg"
        with Image.open(io.BytesIO(raw), formats=["PNG"]) as image:
            if image.mode != "L":
                raise ValueError("Expected PNG8 grayscale.")
            image.save(path, quality=95, subsampling=0, optimize=False, progressive=False)
        paths.append(path)
        hashes.append(digest(path))
preprocessing = perf_counter() - started
torch.use_deterministic_algorithms(True)
if mode == "profile":
    torch.backends.cuda.matmul.allow_tf32 = False
    torch.backends.cudnn.allow_tf32 = False
history = {}
historical_batch_sizes = {}
historical_torch = {}
for row in members:
    key = row["sha256"]
    old = json.loads((root / "results" / f"chex_{key}.json").read_bytes())
    if old["identity"]["cohort_sha256"] != cohort_hash or old["identity"]["checkpoint_sha256"] != key:
        raise ValueError("Historical prediction identity differs.")
    historical_batch_sizes[key] = old["identity"]["batch"]
    historical_torch[key] = old["identity"]["torch"]
    history[key] = np.asarray([old["scores"][i] for i, _ in selected])
trials = []
for order in (((9, 10), (10, 9), (9, 10)) if mode == "profile" else ((10,),)):
    pair = {}
    for size in order:
        torch.cuda.synchronize()
        torch.cuda.reset_peak_memory_stats()
        start = perf_counter()
        results, errors = [], []
        for row in members[:size]:
            key = row["sha256"]
            model = CheXzeroModel(root / "chex/source", root / "chex/weights" / row["filename"],
                                 key, device="cuda", threads=4)
            batch = 32 if mode == "profile" else historical_batch_sizes[key]
            current = np.asarray([v for i in range(0, len(paths), batch)
                                  for v in model.predict_images(paths[i:i+batch], expected_sha256=hashes[i:i+batch])])
            results.append(current)
            errors.append(float(np.max(np.abs(current - history[key]))))
            del model
            torch.cuda.empty_cache()
        aggregate = np.mean(results, axis=0)
        old = np.mean([history[row["sha256"]] for row in members[:size]], axis=0)
        torch.cuda.synchronize()
        pair[str(size)] = dict(per_member_max_absolute_delta={row["sha256"]: error for row, error in zip(members[:size],errors,strict=True)}, seconds=perf_counter()-start, peak_cuda_allocated_bytes=torch.cuda.max_memory_allocated(),
                               image_to_member_max_absolute_delta=max(errors),
                               ensemble_max_absolute_delta=float(np.max(np.abs(aggregate-old))))
    trials.append(dict(order=order, profiles=pair))
    print(json.dumps(trials[-1]), flush=True)
result = dict(scope="Fresh within-NIH image-to-score engineering replay. No diagnostic performance estimate.",
              cohort_sha256=cohort_hash, source_code_sha256=digest(Path(__file__)),
              subset_sha256=hashlib.sha256("".join(row["source_image_sha256"] for _, row in selected).encode()).hexdigest(),
              derivative_inventory_sha256=hashlib.sha256("".join(hashes).encode()).hexdigest(),
              member_manifest_sha256=digest(manifest), omitted_checkpoint=members[-1]["sha256"],
              omission_rule="Lexicographically largest checkpoint SHA256, independent of outcomes.",
              images=len(paths), patients=len({row["patient_group_id"] for _, row in selected}),
              preprocessing_seconds=preprocessing, trials=trials, atol=1e-5,
              comparison_scope="Same GPU and code. Includes weight validation/loading, JPEG decode, forward and aggregation. Shared archive and PNG preparation measured separately.",
              torch=torch.__version__, cuda=torch.version.cuda, gpu=torch.cuda.get_device_name(),
              mode=mode, historical_batch_sizes=historical_batch_sizes, historical_torch=historical_torch,
              matmul_tf32=torch.backends.cuda.matmul.allow_tf32, cudnn_tf32=torch.backends.cudnn.allow_tf32,
              libjpeg=Image.core.jpeglib_version, slurm_job_id=os.environ["SLURM_JOB_ID"])
result["replay_pass"] = all(p["image_to_member_max_absolute_delta"] <= result["atol"]
                            for trial in trials for p in trial["profiles"].values())
output.write_text(json.dumps(result, indent=2, allow_nan=False) + "\n", encoding="utf-8")
if not result["replay_pass"]:
    raise ValueError("Replay exceeded the predeclared tolerance.")
