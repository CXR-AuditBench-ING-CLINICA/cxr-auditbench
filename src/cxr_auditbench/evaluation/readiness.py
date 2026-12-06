"""Prospectively declared sensitivity summaries for research evaluation."""
from collections import Counter
from math import ceil
from random import Random

from ._validation import binary_inputs, finite_number
from .selective_prediction import summarize_selective_binary
from .uncertainty import _clusters, _percentile, _score_index_groups, _weighted_auroc


def _interval(values, requested, min_usable_fraction):
    valid = [value for value in values if value is not None]
    adequate = len(valid) >= max(2, ceil(requested * min_usable_fraction))
    return dict(status="estimated" if adequate else "insufficient_evidence",
                lower=_percentile(valid, .025) if adequate else None,
                upper=_percentile(valid, .975) if adequate else None,
                attempted_draws=requested, usable_draws=len(valid))


def _sampling_options(iterations, minimum, fraction, seed):
    if type(iterations) is not int or not 2 <= iterations <= 100000:
        raise ValueError("Declare between 2 and 100,000 draws.")
    if type(minimum) is not int or minimum < 1 or type(seed) is not int:
        raise ValueError("Require a positive patient-support threshold and integer seed.")
    if not 0 < finite_number(fraction, "usable fraction") <= 1:
        raise ValueError("The usable fraction must be in (0,1].")


def selective_cluster_intervals(labels, scores, confidence, patients, *, threshold,
                                max_risk, min_coverage, min_studies, min_class_studies,
                                iterations, min_class_patients, min_usable_fraction, seed):
    """Re-select each empirical operating point within each whole-patient draw."""
    labels, scores = binary_inputs(labels, scores)
    confidence = tuple(confidence)
    _sampling_options(iterations, min_class_patients, min_usable_fraction, seed)
    clusters = _clusters(patients, labels)
    if len(confidence) != len(labels):
        raise ValueError("Confidence length does not match the cohort.")
    policy = dict(decision_threshold=threshold, max_risk=max_risk, min_coverage=min_coverage,
                  min_samples=min_studies, min_class_count=min_class_studies)
    point = summarize_selective_binary(labels, scores, confidence, **policy)
    rng = Random(seed)
    keys = {"coverage_at_risk":"coverage", "risk_at_coverage":"risk"}
    requested = {"coverage_at_risk": max_risk is not None, "risk_at_coverage": min_coverage is not None}
    draws = {name: [] for name, declared in requested.items() if declared}
    support = min(sum(any(labels[i] == y for i in c) for c in clusters) for y in (0, 1))
    attempted = iterations if support >= min_class_patients and draws else 0
    for _ in range(attempted):
        rows = [i for group in rng.choices(clusters, k=len(clusters)) for i in group]
        sampled = summarize_selective_binary([labels[i] for i in rows], [scores[i] for i in rows],
                                             [confidence[i] for i in rows], **policy)
        for k in draws:
            draws[k].append(sampled[k][keys[k]] if sampled[k] else None)
    result = {}
    for name in keys:
        recorded = draws.get(name, [])
        interval = _interval(recorded, attempted if requested[name] else 0, min_usable_fraction)
        if point[name] is None:
            interval.update(status="insufficient_evidence", lower=None, upper=None)
        result[name] = {"point":point[name], **interval}
    return result


def patient_weighted_auc(labels, scores, groups):
    labels, scores = binary_inputs(labels, scores)
    groups = tuple(groups)
    _clusters(groups, labels)
    if len(labels) != len(groups):
        raise ValueError("Each visible reference needs a patient identity.")
    counts = Counter(groups)
    return _weighted_auroc(labels, [1/counts[g] for g in groups], _score_index_groups(scores))


def aggregate_domain_intervals(domains, *, reference, design, weighting, iterations,
                               min_class_patients, min_usable_fraction, seed):
    """Joint bootstrap for worst external AUROC and largest reference-to-site gap.

    Independent domains must have disjoint patients. Matched domains must have
    the same patients; visit membership may differ by domain. Mixed designs
    require a separate prespecified joint sampling plan.
    """
    _sampling_options(iterations, min_class_patients, min_usable_fraction, seed)
    if reference not in domains or len(domains) < 2 or weighting not in ("study", "patient"):
        raise ValueError("Require a reference, at least one site and explicit weighting.")
    if design not in ("independent", "matched"):
        raise ValueError("Declare a homogeneous independent or matched sampling design.")
    cohorts = {}
    for name, (labels, scores, patients) in domains.items():
        labels, scores = binary_inputs(labels, scores)
        patients = tuple(patients)
        _clusters(patients, labels)
        rows = {}
        for i, key in enumerate(patients):
            rows.setdefault(key, []).append(i)
        keys = sorted(rows, key=lambda key: (type(key).__name__, key))
        weights = [1 / len(rows[key]) if weighting == "patient" else 1 for key in patients]
        cohorts[name] = (labels, rows, keys, weights, _score_index_groups(scores))
    memberships = [set(item[2]) for item in cohorts.values()]
    if design == "matched":
        if any(keys != memberships[0] for keys in memberships[1:]):
            raise ValueError("Matched domains must have the same patients.")
    elif sum(map(len, memberships)) != len(set().union(*memberships)):
        raise ValueError("Independent domains must have disjoint patients.")
    adequate = all(all(sum(any(labels[i] == y for i in rows[key]) for key in keys) >= min_class_patients
                       for y in (0, 1)) for labels, rows, keys, _, _ in cohorts.values())
    reference_keys = cohorts[reference][2]
    rng = Random(seed)
    metrics = ("worst_external_auroc", "largest_external_gap")
    values = {metric: [] for metric in metrics}

    def evaluate(samples):
        aucs = {}
        for name, (labels, rows, keys, weights, score_groups) in cohorts.items():
            sample = Counter(samples[name])
            row_weights = [0] * len(labels)
            for key in keys:
                for i in rows[key]:
                    row_weights[i] = weights[i] * sample[key]
            aucs[name] = _weighted_auroc(labels, row_weights, score_groups)
        if any(v is None for v in aucs.values()):
            return (None, None)
        worst = min(v for name, v in aucs.items() if name != reference)
        return (worst, aucs[reference] - worst)

    point = evaluate({name: item[2] for name, item in cohorts.items()})
    attempted = iterations if adequate else 0
    for _ in range(attempted):
        if design == "matched":
            match = rng.choices(reference_keys, k=len(reference_keys))
            samples = dict.fromkeys(cohorts, match)
        else:
            samples = {name: rng.choices(item[2], k=len(item[2])) for name, item in cohorts.items()}
        for name, observed in zip(metrics, evaluate(samples)):
            values[name].append(observed)
    return dict(design=design, weighting=weighting, domains=list(cohorts),
                metrics={name: dict(point=estimate, **_interval(values[name], attempted, min_usable_fraction))
                         for name, estimate in zip(metrics, point)})


def joint_multilabel_support(labels_by_name, patients):
    """Report study and distinct-patient support before any complete-case reduction."""
    groups = tuple(patients)
    if not labels_by_name:
        raise ValueError("A frozen nonempty label inventory is required.")
    _clusters(groups, [0]*len(groups))
    support = {}
    all_observed = [True]*len(groups)
    for name, values in labels_by_name.items():
        values = tuple(values)
        if len(values) != len(groups) or any(v is not None and (type(v) is not int or v not in (0, 1)) for v in values):
            raise ValueError("References must be binary or explicitly absent.")
        for i, value in enumerate(values):
            all_observed[i] &= value is not None
        support[name] = {key: {"studies": sum(value == state for value in values),
                               "patients": len({g for g,value in zip(groups,values) if value == state})}
                         for key,state in (("positive",1),("negative",0),("absent",None))}
    return dict(studies=len(groups), patients=len(set(groups)), complete_studies=sum(all_observed),
                complete_patients=len({g for g,complete in zip(groups,all_observed) if complete}), labels=support)


def missing_reference_auc_bounds(labels, scores, *, unscored_studies):
    """Worst-case AUC envelope if omitted studies have unrestricted scores and labels."""
    labels, scores = binary_inputs(labels, scores)
    if type(unscored_studies) is not int or unscored_studies < 0:
        raise ValueError("Declare the number of omitted studies.")
    pos, neg = sum(labels), len(labels)-sum(labels)
    pairs = pos*neg
    wins = (_weighted_auroc(labels, [1]*len(labels), _score_index_groups(scores)) or 0) * pairs
    # The valid-pair count is a concave quadratic in the omitted positive count.
    vertex = (neg+unscored_studies-pos)/2
    candidates = (0, unscored_studies, max(0,min(unscored_studies,int(vertex))),
                  max(0,min(unscored_studies,ceil(vertex))))
    max_pairs = max((pos+k)*(neg+unscored_studies-k) for k in candidates)
    return dict(observed_studies=len(labels), omitted_studies=unscored_studies, observed_pairs=pairs,
                lower=wins/max_pairs if max_pairs else None,
                upper=1-(pairs-wins)/max_pairs if max_pairs else None,
                interpretation="Worst-case unscored/unknown added studies; no imputation or patient weighting")


def holm_adjust(p_values):
    """Holm adjustment on the complete prespecified family of available p-values."""
    if not p_values:
        raise ValueError("A nonempty frozen family is required.")
    entries = [(name, finite_number(value, "p-value")) for name, value in p_values.items()]
    if any(not 0 <= p <= 1 for _,p in entries):
        raise ValueError("Each family member needs a p-value in [0,1].")
    adjusted, last = {}, 0
    for i,(name,p) in enumerate(sorted(entries,key=lambda row: (row[1],row[0]))):
        last = min(1,max(last,(len(entries)-i)*p))
        adjusted[name] = last
    return adjusted


def cohort_precision(margins):
    """Wilson half-width feasibility scenarios, assuming independent patients."""
    result = []
    for target in margins:
        half_width = finite_number(target, "target half-width")
        if not 0 < half_width < .5:
            raise ValueError("Target half-width must be between 0 and 0.5.")
        z = 1.959963984540054
        n = ceil(z*z/(4*half_width**2) - z*z)
        result.append({"target_wilson_half_width":half_width,"worst_case_min_independent_patients":n})
    return result
