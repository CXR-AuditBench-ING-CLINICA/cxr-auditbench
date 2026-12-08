"""Synthetic coverage and independent-reference validation for paired macro-AUROC.

This script uses only synthetic scores. It never reads datasets, images or
checkpoints. The reference AUROC is calculated from the pairwise definition
with NumPy, independently of the package's grouped-rank implementation.
"""

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
import random
import sys

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from cxr_auditbench.evaluation.uncertainty import bootstrap_paired_macro_auroc  # noqa: E402


LABEL_NAMES = ("finding_a", "finding_b", "finding_c", "finding_d")
MU_A = (0.90, 0.82, 0.75, 0.68)
MU_B = (0.70, 0.67, 0.58, 0.54)
PATIENT_SD = 0.45
STUDY_NOISE_SD = 1.0
PATIENTS = 50
STUDIES_PER_PATIENT = 2


def _normal_cdf(value: float) -> float:
    return 0.5 * (1.0 + math.erf(value / math.sqrt(2.0)))


def _true_macro_delta() -> float:
    variance = PATIENT_SD**2 + STUDY_NOISE_SD**2
    scale = math.sqrt(2.0 * variance)
    differences = [
        _normal_cdf(mu_a / scale) - _normal_cdf(mu_b / scale)
        for mu_a, mu_b in zip(MU_A, MU_B)
    ]
    return math.fsum(differences) / len(differences)


def _auc_numpy(labels: np.ndarray, scores: np.ndarray) -> float | None:
    """Direct pairwise AUROC: P(score+ > score-) + half the tie probability."""
    positives = scores[labels == 1]
    negatives = scores[labels == 0]
    if not len(positives) or not len(negatives):
        return None
    comparisons = positives[:, None] - negatives[None, :]
    return float(np.mean((comparisons > 0) + 0.5 * (comparisons == 0)))


def _generate_dataset(rng: np.random.Generator) -> tuple[dict, dict, dict, list, list]:
    labels_by_name = {name: [] for name in LABEL_NAMES}
    scores_a_by_name = {name: [] for name in LABEL_NAMES}
    scores_b_by_name = {name: [] for name in LABEL_NAMES}
    study_ids, group_ids = [], []

    for patient in range(PATIENTS):
        patient_effects = rng.normal(0.0, PATIENT_SD, size=len(LABEL_NAMES))
        for study in range(STUDIES_PER_PATIENT):
            study_index = patient * STUDIES_PER_PATIENT + study
            study_ids.append(f"synthetic-study-{study_index}")
            group_ids.append(patient)
            labels = rng.binomial(1, 0.5, size=len(LABEL_NAMES))
            noise_a = rng.normal(0.0, STUDY_NOISE_SD, size=len(LABEL_NAMES))
            noise_b = rng.normal(0.0, STUDY_NOISE_SD, size=len(LABEL_NAMES))
            for index, name in enumerate(LABEL_NAMES):
                label = int(labels[index])
                labels_by_name[name].append(label)
                scores_a_by_name[name].append(
                    MU_A[index] * label + patient_effects[index] + noise_a[index]
                )
                scores_b_by_name[name].append(
                    MU_B[index] * label + patient_effects[index] + noise_b[index]
                )

    return labels_by_name, scores_a_by_name, scores_b_by_name, study_ids, group_ids


def _reference_interval(
    labels_by_name: dict,
    scores_a_by_name: dict,
    scores_b_by_name: dict,
    group_ids: list,
    *,
    iterations: int,
    seed: int,
) -> dict:
    """Independent cluster bootstrap using expanded rows and pairwise AUROC."""
    clusters = sorted(set(group_ids))
    rows_by_cluster = {
        cluster: [index for index, group in enumerate(group_ids) if group == cluster]
        for cluster in clusters
    }
    ordered_labels = {
        name: np.asarray(labels_by_name[name], dtype=np.int8) for name in LABEL_NAMES
    }
    ordered_a = {
        name: np.asarray(scores_a_by_name[name], dtype=np.float64) for name in LABEL_NAMES
    }
    ordered_b = {
        name: np.asarray(scores_b_by_name[name], dtype=np.float64) for name in LABEL_NAMES
    }
    point_a = [
        _auc_numpy(ordered_labels[name], ordered_a[name]) for name in LABEL_NAMES
    ]
    point_b = [
        _auc_numpy(ordered_labels[name], ordered_b[name]) for name in LABEL_NAMES
    ]
    if any(value is None for value in point_a + point_b):
        raise RuntimeError("Synthetic reference data unexpectedly lacks a class.")

    generator = random.Random(seed)
    deltas = []
    for _ in range(iterations):
        selected_clusters = [
            clusters[generator.randrange(len(clusters))] for _ in clusters
        ]
        rows = [
            row
            for cluster in selected_clusters
            for row in rows_by_cluster[cluster]
        ]
        aucs_a, aucs_b = [], []
        for name in LABEL_NAMES:
            auc_a = _auc_numpy(ordered_labels[name][rows], ordered_a[name][rows])
            auc_b = _auc_numpy(ordered_labels[name][rows], ordered_b[name][rows])
            if auc_a is None or auc_b is None:
                break
            aucs_a.append(auc_a)
            aucs_b.append(auc_b)
        if len(aucs_a) == len(LABEL_NAMES):
            deltas.append(float(np.mean(aucs_a) - np.mean(aucs_b)))

    alpha = 0.025
    return {
        "estimate": float(np.mean(point_a) - np.mean(point_b)),
        "lower": float(np.quantile(deltas, alpha, method="linear")),
        "upper": float(np.quantile(deltas, 1.0 - alpha, method="linear")),
        "usable_draws": len(deltas),
    }


def _wilson_interval(successes: int, trials: int) -> tuple[float, float]:
    z = 1.959963984540054
    rate = successes / trials
    denominator = 1.0 + z * z / trials
    center = (rate + z * z / (2.0 * trials)) / denominator
    half_width = z * math.sqrt(
        rate * (1.0 - rate) / trials + z * z / (4.0 * trials * trials)
    ) / denominator
    return max(0.0, center - half_width), min(1.0, center + half_width)


def validate_reference(seed: int, iterations: int) -> dict:
    rng = np.random.default_rng(seed + 1)
    labels, scores_a, scores_b, study_ids, group_ids = _generate_dataset(rng)
    kwargs = {
        "label_names": LABEL_NAMES,
        "model_a_id": "synthetic_a",
        "model_b_id": "synthetic_b",
        "iterations": iterations,
        "seed": seed,
        "min_groups": 20,
        "min_class_groups": 10,
        "min_usable_fraction": 0.90,
    }
    actual = bootstrap_paired_macro_auroc(
        labels, scores_a, scores_b, study_ids, group_ids, **kwargs
    )
    expected = _reference_interval(
        labels,
        scores_a,
        scores_b,
        group_ids,
        iterations=iterations,
        seed=seed,
    )
    observed = actual["interval"]
    for key in ("estimate", "lower", "upper"):
        if not math.isclose(observed[key], expected[key], rel_tol=0.0, abs_tol=1e-12):
            raise AssertionError(
                f"Independent NumPy reference differs for {key}: "
                f"package={observed[key]!r}, reference={expected[key]!r}"
            )
    if actual["interval"]["usable_draws"] != expected["usable_draws"]:
        raise AssertionError("Package and independent reference usable-draw counts differ.")
    return {
        "estimate": observed["estimate"],
        "lower": observed["lower"],
        "upper": observed["upper"],
        "usable_draws": observed["usable_draws"],
        "independent_reference": "numpy_pairwise_auc_with_expanded_patient_bootstrap",
        "max_abs_difference": max(
            abs(observed[key] - expected[key]) for key in ("estimate", "lower", "upper")
        ),
    }


def validate_coverage(simulations: int, iterations: int, seed: int) -> dict:
    generation_rng = np.random.default_rng(seed)
    true_delta = _true_macro_delta()
    covered = 0
    unusable = 0

    for simulation in range(simulations):
        labels, scores_a, scores_b, study_ids, group_ids = _generate_dataset(
            generation_rng
        )
        result = bootstrap_paired_macro_auroc(
            labels,
            scores_a,
            scores_b,
            study_ids,
            group_ids,
            label_names=LABEL_NAMES,
            model_a_id="synthetic_a",
            model_b_id="synthetic_b",
            iterations=iterations,
            seed=seed + simulation + 1000,
            min_groups=20,
            min_class_groups=10,
            min_usable_fraction=0.90,
        )
        interval = result["interval"]
        if interval["status"] != "estimated":
            unusable += 1
            continue
        if interval["lower"] <= true_delta <= interval["upper"]:
            covered += 1

    usable_simulations = simulations - unusable
    rate = covered / usable_simulations if usable_simulations else 0.0
    mc_interval = _wilson_interval(covered, usable_simulations) if usable_simulations else (0.0, 0.0)
    return {
        "true_macro_delta": true_delta,
        "coverage_target": 0.95,
        "coverage_rate": rate,
        "coverage_wilson_95_mc_interval": list(mc_interval),
        "simulations_requested": simulations,
        "simulations_usable": usable_simulations,
        "simulations_insufficient": unusable,
        "bootstrap_iterations_per_simulation": iterations,
        "patients_per_simulation": PATIENTS,
        "studies_per_patient": STUDIES_PER_PATIENT,
        "labels": list(LABEL_NAMES),
        "data_generating_process": {
            "label_prevalence": 0.5,
            "shared_patient_random_effect_sd": PATIENT_SD,
            "study_noise_sd": STUDY_NOISE_SD,
            "model_a_signal_means": list(MU_A),
            "model_b_signal_means": list(MU_B),
        },
        "seed": seed,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--simulations", type=int, default=250)
    parser.add_argument("--iterations", type=int, default=2000)
    parser.add_argument("--seed", type=int, default=20261116)
    args = parser.parse_args()
    if args.simulations < 100 or args.iterations < 2000:
        parser.error("Use at least 100 coverage simulations and 2,000 bootstrap draws.")

    reference = validate_reference(args.seed, args.iterations)
    coverage = validate_coverage(args.simulations, args.iterations, args.seed)
    coverage["reference_check"] = reference
    low, high = coverage["coverage_wilson_95_mc_interval"]
    coverage["monte_carlo_compatible_with_95_percent"] = low <= 0.95 <= high
    print(json.dumps(coverage, indent=2, sort_keys=True, allow_nan=False))
    return 0 if coverage["monte_carlo_compatible_with_95_percent"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
