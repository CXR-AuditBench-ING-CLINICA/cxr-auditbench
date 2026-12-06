"""Prospective synthetic assurance for the study-weighted patient bootstrap."""

import argparse
import json
from math import erf, sqrt
from random import Random
from statistics import mean
from time import perf_counter

from cxr_auditbench.evaluation.uncertainty import bootstrap_paired_macro_auroc


SCENARIOS = (
    ("small_balanced", 32, 0.50, 0.30, 0.00, (2,)),
    ("rare_high_correlation", 80, 0.01, 0.95, 0.00, (1, 1, 2, 4)),
    ("rare_mcar_variable_clusters", 100, 0.05, 0.70, 0.20, (1, 1, 3, 6)),
    ("larger_mcar", 160, 0.20, 0.95, 0.15, (1, 2, 3, 5)),
)
# Between-patient SD .5, residual SD 1. AUC = Phi(signal / sqrt(2 * 1.25)).
TRUE_DELTA = (erf(0.8 / (2 * sqrt(1.25))) - erf(0.6 / (2 * sqrt(1.25)))) / 2


def wilson(hits, n):
    if not n:
        return None
    p, z = hits / n, 1.959963984540054
    denominator = 1 + z * z / n
    center = (p + z * z / (2 * n)) / denominator
    radius = z * sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / denominator
    return [max(0, center - radius), min(1, center + radius)]


def simulate(scenario, cohorts, seed):
    name, patients, prevalence, rho, missing, sizes = scenario
    start = perf_counter()
    rng = Random(seed)
    estimates, widths, degenerate, excluded, attempted = [], [], 0, 0, 0
    covered = precheck_insufficient = 0
    for index in range(cohorts):
        labels, scores_a, scores_b, keys, clusters = [], [], [], [], []
        for patient in range(patients):
            intercept = rng.gauss(0, 0.5)
            for study in range(rng.choice(sizes)):
                label = int(rng.random() < prevalence)
                e_a = rng.gauss(0, 1)
                e_b = rho * e_a + sqrt(1 - rho * rho) * rng.gauss(0, 1)
                if rng.random() < missing:
                    excluded += 1
                    continue
                labels.append(label)
                scores_a.append(0.8 * label + intercept + e_a)
                scores_b.append(0.6 * label + intercept + e_b)
                keys.append(f"{patient}:{study}")
                clusters.append(patient)
        if not labels:
            precheck_insufficient += 1
            continue
        result = bootstrap_paired_macro_auroc(
            {"label": labels}, {"label": scores_a}, {"label": scores_b},
            keys, keys, keys, clusters, label_names=["label"], model_a_id="a", model_b_id="b",
            iterations=2000, seed=seed + index, min_groups=20,
            min_class_groups=2, min_usable_fraction=0.90,
        )
        ci = result["interval"]
        degenerate += ci["unusable_draws"]
        attempted += result["iterations_attempted"]
        precheck_insufficient += result["iterations_attempted"] == 0
        delta = result["point_estimate"]["difference_model_a_minus_model_b"]
        if delta is not None:
            estimates.append(delta - TRUE_DELTA)
        if ci["status"] == "estimated":
            covered += ci["lower"] <= TRUE_DELTA <= ci["upper"]
            widths.append(ci["upper"] - ci["lower"])
    return {
        "scenario": name, "seed": seed, "cohorts": cohorts, "patients": patients,
        "prevalence": prevalence, "residual_correlation": rho, "cluster_size_options": sizes,
        "missing_mcar_rate": missing, "complete_case_excluded_studies": excluded,
        "intervals": len(widths), "estimability": len(widths) / cohorts,
        "estimability_mc_wilson": wilson(len(widths), cohorts),
        "precheck_insufficient_cohorts": precheck_insufficient, "covered": covered,
        "conditional_coverage": covered / len(widths) if widths else None,
        "conditional_coverage_mc_wilson": wilson(covered, len(widths)),
        "point_estimates": len(estimates), "bias_given_point": mean(estimates) if estimates else None,
        "rmse_given_point": sqrt(mean(x * x for x in estimates)) if estimates else None,
        "mean_interval_width": mean(widths) if widths else None,
        "degenerate_draws": degenerate, "attempted_draws": attempted,
        "elapsed_seconds": perf_counter() - start, "true_delta": TRUE_DELTA,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cohorts", type=int, default=80)
    args = parser.parse_args()
    if args.cohorts < 1:
        parser.error("--cohorts must be positive")
    print(json.dumps({
        "scope": "synthetic only; one-label study-weighted estimand; complete-case MCAR",
        "scenarios": [simulate(scenario, args.cohorts, 2026120500 + i * 10000)
                      for i, scenario in enumerate(SCENARIOS)],
    }, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
