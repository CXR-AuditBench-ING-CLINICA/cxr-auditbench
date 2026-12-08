"""Synthetic clustered multilabel interval calibration with a prespecified staged design."""
import json
from math import sqrt
from time import perf_counter

import numpy as np


# p, patients, cohorts, informative cluster size, missingness, model correlation, effect, ties
DESIGN = [
    (.005, 280, 1000, True, "MNAR", .90, .14, True),
    (.01, 80, 1000, False, "none", .95, .14, False),
    (.02, 160, 120, True, "MAR", .80, 0, True),
    (.05, 140, 120, True, "MCAR", .65, .14, True),
    (.10, 180, 120, False, "MNAR", .50, 0, False),
    (.20, 120, 120, True, "MAR", .95, .14, False),
    (.50, 72, 120, False, "none", .40, 0, True),
]
DRAWS = 2000
POPULATION = 120000
MIN_CLASS_PATIENTS = 2
MIN_USABLE = .9


def synthesize(rng, patients, scenario):
    p, _, _, informative, missing, corr, effect, ties = scenario
    common = rng.random(patients)
    second = np.where(rng.random(patients) < .55, common, rng.random(patients))
    y = np.column_stack([common < p, second < p])
    acuity = rng.normal(size=patients)
    sizes = rng.integers(1, 4, size=patients)
    if informative:
        sizes += 2 * (acuity > 0) + 2 * y.any(axis=1)
    cluster = np.repeat(np.arange(patients), sizes)
    study_y = y[cluster]
    shared = .45 * acuity[cluster, None]
    residual = rng.normal(size=study_y.shape)
    a = .56 * study_y + shared + residual
    b = (.56 - effect) * study_y + shared + corr * residual + sqrt(1-corr**2) * rng.normal(size=study_y.shape)
    if ties:
        a, b = np.round(a, 1), np.round(b, 1)
    if missing == "none":
        keep = np.ones(study_y.shape, dtype=bool)
    else:
        cov = (acuity[cluster, None] > 0)
        rate = {"MCAR": .18, "MAR": .06 + .25 * cov, "MNAR": .04 + .42 * study_y + .14 * cov}[missing]
        keep = rng.random(study_y.shape) >= rate
    return cluster, study_y, a, b, keep


def weighted_auc(y, score, weights):
    order = np.argsort(score, kind="stable")
    sorted_score = score[order]
    if not order.size:
        return np.full(weights.shape[0], np.nan)
    starts = np.r_[0, 1 + np.flatnonzero(np.diff(sorted_score))]
    reference = y[order]
    ordered_weights = weights[:, order]
    pos = np.add.reduceat(ordered_weights * reference, starts, axis=1)
    neg = np.add.reduceat(ordered_weights * ~reference, starts, axis=1)
    denominator = pos.sum(axis=1) * neg.sum(axis=1)
    numerator = (pos * (np.cumsum(neg, axis=1) - .5 * neg)).sum(axis=1)
    return np.divide(numerator, denominator, out=np.full(denominator.shape, np.nan), where=denominator > 0)


def contrasts(data, cluster_weights, policy):
    cluster, refs, a, b, keep = data
    differences = []
    for label in range(refs.shape[1]):
        chosen = keep[:, label]
        groups, labels = cluster[chosen], refs[chosen, label]
        weights = cluster_weights[:, groups]
        if policy == "patient_weighted":
            sizes = np.bincount(groups, minlength=cluster_weights.shape[1])
            weights = weights / sizes[groups]
        differences.append(weighted_auc(labels, a[chosen, label], weights)
                           - weighted_auc(labels, b[chosen, label], weights))
    return np.mean(differences, axis=0)


def support(data):
    cluster, refs, _, _, keep = data
    return all(len(np.unique(cluster[keep[:, label] & (refs[:, label] == value)])) >= MIN_CLASS_PATIENTS
               for label in range(refs.shape[1]) for value in (True, False))


def wilson(success, n):
    if not n:
        return None
    z = 1.959963984540054
    p = success / n
    center = (p + z*z/(2*n))/(1+z*z/n)
    half = z * sqrt(p*(1-p)/n + z*z/(4*n*n))/(1+z*z/n)
    return [max(0, center-half), min(1, center+half)]


def evaluate(index, scenario):
    p, patients, n, informative, missing, corr, effect, ties = scenario
    rng = np.random.default_rng(610000 + index)
    oracle_rng = np.random.default_rng(620000 + index)
    policies = ["study_weighted", "patient_weighted"]
    # A large independently generated observed-data population approximates the
    # weighted estimand for each policy. Null models are exchangeable in expectation.
    population = synthesize(oracle_rng, POPULATION, scenario)
    oracle = {policy: 0.0 if effect == 0 else float(contrasts(population, np.ones((1, POPULATION)), policy)[0])
              for policy in policies}
    state = {(method, policy): {"errors": [], "widths": [], "covered": 0, "draws": 0, "degenerate": 0}
             for method in ("percentile_cluster", "bayesian_cluster_sensitivity") for policy in policies}
    rejected = 0
    started = perf_counter()
    for _ in range(n):
        data = synthesize(rng, patients, scenario)
        supported = support(data)
        rejected += not supported
        if supported:
            draw_weights = {
                "percentile_cluster": rng.multinomial(patients, np.full(patients, 1/patients), size=DRAWS),
                "bayesian_cluster_sensitivity": rng.exponential(size=(DRAWS, patients)),
            }
        for policy in policies:
            point = float(contrasts(data, np.ones((1, patients)), policy)[0])
            for method in ("percentile_cluster", "bayesian_cluster_sensitivity"):
                summary = state[method, policy]
                if np.isfinite(point):
                    summary["errors"].append(point - oracle[policy])
                if not supported:
                    continue
                estimates = contrasts(data, draw_weights[method], policy)
                usable = estimates[np.isfinite(estimates)]
                summary["draws"] += DRAWS
                summary["degenerate"] += DRAWS - len(usable)
                if len(usable) < MIN_USABLE * DRAWS:
                    continue
                low, high = np.quantile(usable, [.025, .975])
                summary["widths"].append(float(high - low))
                summary["covered"] += bool(low <= oracle[policy] <= high)
    rows = []
    for (method, policy), item in state.items():
        e, width, covered = item["errors"], item["widths"], item["covered"]
        total = len(width)
        rows.append(dict(method=method, estimand=policy, truth=oracle[policy], intervals=total,
                         estimability=total/n, estimability_wilson=wilson(total, n),
                         conditional_coverage=covered/total if total else None,
                         conditional_coverage_wilson=wilson(covered, total),
                         unconditional_success=covered/n, unconditional_wilson=wilson(covered, n),
                         point_estimates=len(e), bias=float(np.mean(e)) if e else None,
                         rmse=float(np.sqrt(np.mean(np.square(e)))) if e else None,
                         mean_width=float(np.mean(width)) if width else None, draws=item["draws"],
                         degenerate_draws=item["degenerate"],
                         degeneracy=item["degenerate"]/item["draws"] if item["draws"] else None))
    return dict(prevalence=p, patients=patients, cohorts=n, informative_clusters=informative,
                missingness=missing, score_correlation=corr, signal_difference=effect, tied_scores=ties,
                rejected_for_support=rejected, simulation_wall_seconds=perf_counter()-started, results=rows)


if __name__ == "__main__":
    print(json.dumps({
        "scope": "synthetic observed-data two-label complete-case estimands; finite-population truth approximation for alternatives",
        "oracle_patients": POPULATION, "bootstrap_draws": DRAWS,
        "required_patient_support_per_class_and_label": MIN_CLASS_PATIENTS,
        "minimum_usable_draw_fraction": MIN_USABLE,
        "scenarios": [evaluate(index, scenario) for index, scenario in enumerate(DESIGN)],
    }, indent=2, allow_nan=False))
