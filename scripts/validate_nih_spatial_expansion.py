"""Run XRV gradient and classifier-reset controls on held-out NIH box strata."""
import csv
import hashlib
import json
from pathlib import Path
import sys

import numpy as np
from PIL import Image
import torch

from cxr_auditbench.adapters.torchxrayvision import TorchXRayVisionModel, output_mapping_sha256, preprocess_xrv_png8
from cxr_auditbench.evaluation.image_research import draw_patients, interval
from cxr_auditbench.evaluation.spatial_generation import gradient_attribution_experiment
from cxr_auditbench.inference import PRIMARY_LABELS, XRV_NATIVE_LABELS


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def enrichment(a, yy, xx):
    integral = np.pad(a, ((1, 0), (1, 0))).cumsum(0).cumsum(1)
    h, w = len(yy), len(xx)
    windows = integral[h:, w:] - integral[:-h, w:] - integral[h:, :-w] + integral[:-h, :-w]
    return float((a[np.ix_(yy, xx)].sum() - windows.mean()) / a.sum())


class Raw(torch.nn.Module):
    def __init__(self, trunk):
        super().__init__()
        self.trunk = trunk

    def forward(self, x):
        return self.trunk.classifier(self.trunk.features2(x))


nih, assets, output = map(Path, sys.argv[1:])
cohort = nih / "expanded-analysis-inputs/cohort.jsonl"
if digest(cohort) != "35157ed38ac7f77d9a720773337515a1557c30d71bd2864448e003c0be5056b8":
    raise ValueError("Unexpected official-test cohort.")
boxes = nih / "BBox_List_2017.csv"
rows = [json.loads(line) for line in cohort.read_bytes().splitlines()]
earlier = {r["patient_group_id"] for r in rows if r["relative_path"].startswith("archive-001/")}
eligible = {Path(r["relative_path"]).name: r for r in rows if r["patient_group_id"] not in earlier}
labels = {value: key for key, value in XRV_NATIVE_LABELS.items()}
selected, counts = {}, {}
with boxes.open(newline="") as stream:
    reader = csv.reader(stream)
    next(reader)
    candidates = [(eligible[name], labels[label], tuple(map(float, box))) for name, label, *box in reader
                  if name in eligible and label in labels and labels[label] in PRIMARY_LABELS]
for label in PRIMARY_LABELS:
    sample = []
    patients = set()
    pool = sorted((r for r in candidates if r[1] == label),
                  key=lambda r: (hashlib.sha256(("nih-spatial-validation-v1:" + r[0]["source_image_sha256"]).encode()).digest(), r[2]))
    for row, _, box in pool:
        patient = row["patient_group_id"]
        if patient in patients:
            continue
        path = nih / "expanded" / row["relative_path"]
        if not path.exists():
            continue
        with Image.open(path, formats=["PNG"]) as image:
            width, height = image.size
        side = min(width, height)
        y0, x0 = height//2-side//2, width//2-side//2
        y, x = y0+(np.arange(224)+.5)*side/224, x0+(np.arange(224)+.5)*side/224
        left, top, w, h = box
        if not (0 <= left < left+w <= width and 0 <= top < top+h <= height):
            continue
        yy, xx = np.flatnonzero((y>=top)&(y<top+h)), np.flatnonzero((x>=left)&(x<left+w))
        if not len(yy) or not len(xx):
            continue
        sample.append((row, path, yy, xx, (height, width), (y0, x0, y0+side, x0+side), box))
        patients.add(patient)
        if len(sample) == 18:
            break
    selected[label] = sample
    counts[label] = dict(eligible_boxes=len(pool), selected_patients=len(sample))
torch.use_deterministic_algorithms(True)
torch.set_num_threads(4)
result = {}
for variant in ("mimic_ch", "mimic_nb"):
    proof = json.loads((assets / f"{variant}-tensor-spans.json").read_bytes())
    model = TorchXRayVisionModel(assets / f"{variant}.safetensors", proof["output_sha256"],
        variant=variant, labels=PRIMARY_LABELS, native_label_by_output=XRV_NATIVE_LABELS, source_dir=assets,
        threads=4, label_map_reviewed=True, label_map_sha256=output_mapping_sha256(PRIMARY_LABELS, XRV_NATIVE_LABELS))
    trained = Raw(model.model)
    result[variant] = {}
    for label, sample in selected.items():
        if not sample:
            continue
        metrics, groups = [], []
        for row, path, yy, xx, shape, crop, _ in sample:
            key = row["source_image_sha256"]
            grad = gradient_attribution_experiment(trained, preprocess_xrv_png8(path, expected_sha256=key)[None],
                label_index=model.output_indexes[PRIMARY_LABELS.index(label)], randomize_submodule="trunk.classifier",
                seed=260607, model_id="torchxrayvision_"+variant, checkpoint_sha256=proof["output_sha256"],
                image_sha256=key, reference_sha256=digest(boxes), reference_roi={(int(y),int(x)) for y in yy for x in xx},
                source_shape=shape, model_shape=(224,224), crop=crop)
            ref, reset = [np.abs(np.asarray(grad["maps"][condition], dtype=float))
                          for condition in ("reference", "randomized")]
            peaks = (ref == ref.max()).astype(float)
            a, b = enrichment(ref, yy, xx), enrichment(reset, yy, xx)
            metrics.append((a, enrichment(peaks, yy, xx), a-b))
            groups.append(row["patient_group_id"])
        data = np.asarray(metrics)
        draws, ids = draw_patients(np.asarray(groups), 2000, 260611)
        weighted = draws[:, ids]
        boot = weighted @ data / weighted.sum(1)[:, None]
        result[variant][label] = dict(images=len(groups), patients=len(set(groups)), metrics={
            key: dict(point=float(data[:, i].mean()), **interval(boot[:, i],len(set(groups))>=8,.95,.95))
            for i, key in enumerate(("mass_minus_area_matched_translation","pointing_minus_area_matched_translation",
                                      "trained_minus_reset_mass_enrichment"))})
        print(variant, label, len(groups), flush=True)
inventory = [(label, row[0]["source_image_sha256"], row[-1]) for label, sample in selected.items() for row in sample]
output.write_text(json.dumps(dict(scope="NIH official-test boxes, patient-disjoint from archive001. Classification attribution only.",
    cohort_sha256=hashlib.sha256(json.dumps(inventory,separators=(",",":")).encode()).hexdigest(),
    source_manifest_sha256=digest(cohort), reference_sha256=digest(boxes), procedure_sha256=digest(Path(__file__)),
    images=len({row[1] for row in inventory}), patients=len({row[0]["patient_group_id"] for sample in selected.values() for row in sample}),
    support=counts, models=result, replicates=2000, seed=260611),indent=2,allow_nan=False)+"\n",encoding="utf-8")
