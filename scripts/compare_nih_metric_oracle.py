"""Compare common-cohort metrics against scikit-learn on the verified fixed scores."""
import hashlib
import json
from pathlib import Path
import sys
from time import perf_counter

import numpy as np
import sklearn
from sklearn.metrics import average_precision_score, roc_auc_score

cohort, raw, reference, output = map(Path, sys.argv[1:])
def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

reference_data = json.loads(reference.read_bytes())
assert digest(cohort) == reference_data["cohort_sha256"]
rows = [json.loads(line) for line in cohort.read_bytes().splitlines()]
keys = [row["source_image_sha256"] for row in rows]
assert len(keys) == len(set(keys))
labels = reference_data["policy"]["labels"]
y = np.array([[row["reference_labels"][label] for label in labels] for row in rows])
result = {}
start = perf_counter()
for model, spec in reference_data["models"].items():
    path = raw / (model + "-keyed.json")
    assert digest(path) == spec["source_result_sha256"]
    scored = json.loads(path.read_bytes())["records"]
    assert [row["source_image_sha256"] for row in scored] == keys
    s = np.array([row["scores"] for row in scored])
    result[model] = {}
    for i, label in enumerate(labels):
        estimate = {"AUROC": roc_auc_score(y[:, i], s[:, i]),
                    "AP": average_precision_score(y[:, i], s[:, i])}
        delta = {key: float(value-spec["labels"][label][key]) for key,value in estimate.items()}
        if max(map(abs, delta.values())) > 2e-12:
            raise ValueError(f"Metric parity failed for {model}, {label}")
        result[model][label] = {"oracle_estimate": estimate, "delta": delta}
output.write_text(json.dumps(dict(scope="Same inputs and estimand. Metric implementation comparison with scikit-learn.",
    scikit_learn=sklearn.__version__, images=len(keys), patients=len({row["patient_group_id"] for row in rows}),
    until_verified_metrics_seconds=perf_counter()-start, reference_sha256=digest(reference),
    cohorts_sha256=digest(cohort), tolerance=2e-12, models=result),
    indent=2,allow_nan=False)+"\n",encoding="utf-8")
