"""Seeded, nonparametric whole-cluster percentile bootstrap procedures."""

from __future__ import annotations

from collections.abc import Mapping
from math import ceil, floor, fsum
import random

from ._validation import binary_inputs, declared_name, finite_number, positive_integer
from .classification import _ordered_values, summarize_binary


METRICS = ("auroc", "average_precision", "brier", "ece")


def _percentile(values, probability):
    """Linear quantile: h=(m-1)*p, interpolate adjacent ordered values."""
    ordered = sorted(values)
    position = (len(ordered) - 1) * probability
    lower = floor(position)
    fraction = position - lower
    upper = min(lower + 1, len(ordered) - 1)
    return (1 - fraction) * ordered[lower] + fraction * ordered[upper]


def _clusters(group_ids, labels):
    identifiers = _ordered_values(group_ids, "group_ids")
    if len(identifiers) != len(labels):
        raise ValueError("Labels, scores and group identifiers must have equal length.")
    groups = {}
    for index, identifier in enumerate(identifiers):
        if not (
            (isinstance(identifier, str) and identifier.strip())
            or (type(identifier) is int)
        ):
            raise ValueError("Group identifiers must be nonempty strings or integers.")
        # Type tags prevent integer/string identifiers from being merged.
        groups.setdefault((type(identifier).__name__, identifier), []).append(index)
    return [groups[key] for key in sorted(groups)]


def _study_order(study_ids, name):
    """Validate an ordered, unique study-key sequence without exposing its values."""
    identifiers = _ordered_values(study_ids, name)
    keys = []
    seen = set()
    for identifier in identifiers:
        if not (
            (isinstance(identifier, str) and identifier.strip())
            or type(identifier) is int
        ):
            raise ValueError("Study identifiers must be nonempty strings or integers.")
        key = (type(identifier).__name__, identifier)
        if key in seen:
            raise ValueError("Study identifiers must identify unique rows.")
        seen.add(key)
        keys.append(key)
    return identifiers, tuple(keys)


def _score_order(reference_keys, model_keys):
    if len(reference_keys) != len(model_keys) or set(reference_keys) != set(model_keys):
        raise ValueError("Each model must provide exactly one score for every reference study.")
    model_index = {key: index for index, key in enumerate(model_keys)}
    return tuple(model_index[key] for key in reference_keys)


def _score_index_groups(scores):
    """Pre-sort row indices into tied score groups for weighted AUC draws."""
    ordered = sorted(range(len(scores)), key=scores.__getitem__)
    groups = []
    start = 0
    while start < len(ordered):
        end = start + 1
        while end < len(ordered) and scores[ordered[end]] == scores[ordered[start]]:
            end += 1
        groups.append(ordered[start:end])
        start = end
    return groups


def _weighted_auroc(labels, row_weights, score_groups):
    """AUC for integer row multiplicities, equivalent to expanded bootstrap rows."""
    total_positive = total_negative = negative_before = 0
    numerator = 0.0
    for indices in score_groups:
        group_positive = group_negative = 0
        for index in indices:
            weight = row_weights[index]
            if labels[index]:
                group_positive += weight
            else:
                group_negative += weight
        numerator += group_positive * (negative_before + 0.5 * group_negative)
        total_positive += group_positive
        total_negative += group_negative
        negative_before += group_negative
    if not total_positive or not total_negative:
        return None
    return numerator / (total_positive * total_negative)


def bootstrap_binary(
    y_true, scores, group_ids, *, probabilities=False, bins=10,
    iterations=1000, seed=0, confidence_level=0.95,
    min_groups=5, min_class_groups=2, min_usable_fraction=0.8,
) -> dict:
    """Estimate per-label intervals, retaining every row of each sampled group.

    Group identifiers are used only internally. Groups are sampled uniformly
    with replacement; row-weighted metrics are recomputed on the concatenated
    group occurrences. No stratification, group-size balancing or BCa is used.
    """
    labels, values = binary_inputs(y_true, scores, probabilities=probabilities, bins=bins)
    clusters = _clusters(group_ids, labels)
    positive_integer(iterations, "iterations", minimum=2)
    if iterations > 100_000:
        raise ValueError("iterations exceeds the supported software bound.")
    if type(seed) is not int or not 0 <= seed < 2**64:
        raise ValueError("seed must be an integer in the supported unsigned range.")
    positive_integer(min_groups, "min_groups", minimum=2)
    positive_integer(min_class_groups, "min_class_groups")
    level = finite_number(confidence_level, "confidence_level")
    fraction = finite_number(min_usable_fraction, "min_usable_fraction")
    if not 0 < level < 1 or not 0 < fraction <= 1:
        raise ValueError("Confidence level and usable-draw fraction must be within their declared ranges.")
    n_positive_groups = sum(any(labels[index] == 1 for index in group) for group in clusters)
    n_negative_groups = sum(any(labels[index] == 0 for index in group) for group in clusters)
    point = summarize_binary(labels, values, probabilities=probabilities, bins=bins) if labels else None
    reasons = []
    if len(clusters) < min_groups:
        reasons.append("group_support_below_declared_minimum")
    if n_positive_groups < min_class_groups:
        reasons.append("positive_group_support_below_declared_minimum")
    if n_negative_groups < min_class_groups:
        reasons.append("negative_group_support_below_declared_minimum")
    distributions = {name: [] for name in METRICS}
    single_class_draws = 0
    if not reasons:
        generator = random.Random(seed)
        for _ in range(iterations):
            selected = [index for _ in clusters for index in clusters[generator.randrange(len(clusters))]]
            sampled_labels = [labels[index] for index in selected]
            sampled_values = [values[index] for index in selected]
            if not 0 < sum(sampled_labels) < len(sampled_labels):
                single_class_draws += 1
            summary = summarize_binary(sampled_labels, sampled_values, probabilities=probabilities, bins=bins)
            for name in METRICS:
                if summary[name] is not None:
                    distributions[name].append(summary[name])
    required = max(2, ceil(iterations * fraction))
    intervals = {}
    attempted = 0 if reasons else iterations
    for name in METRICS:
        available = name in ("auroc", "average_precision") or probabilities
        usable = len(distributions[name])
        metric_reasons = list(reasons)
        if not available:
            metric_reasons.append("positive_class_probabilities_not_declared")
        elif attempted and usable < required:
            metric_reasons.append("usable_bootstrap_draws_below_declared_minimum")
        computed = available and not metric_reasons
        alpha = (1 - level) / 2
        intervals[name] = {
            "estimate": point[name] if point else None,
            "lower": _percentile(distributions[name], alpha) if computed else None,
            "upper": _percentile(distributions[name], 1 - alpha) if computed else None,
            "status": "estimated" if computed else "insufficient_evidence",
            "reasons": metric_reasons,
            "usable_draws": usable, "unusable_draws": attempted - usable,
        }
    eligible_names = METRICS if probabilities else METRICS[:2]
    all_estimated = all(intervals[name]["status"] == "estimated" for name in eligible_names)
    return {
        "schema_version": "cluster-bootstrap-0.1.0",
        "metric_family": "ESTABLISHED_METHOD",
        "status": "estimated" if all_estimated else "insufficient_evidence",
        "n": len(labels), "positives": sum(labels), "negatives": len(labels) - sum(labels),
        "n_groups": len(clusters), "positive_groups": n_positive_groups, "negative_groups": n_negative_groups,
        "method": "whole_cluster_percentile", "confidence_level": level,
        "quantile_method": "linear_h_equals_m_minus_1_times_p",
        "resampling_unit": "provided_group", "statistic_weighting": "observation",
        "group_order": "identifier_type_then_value", "rng": "python_random_Random_randrange",
        "iterations_requested": iterations, "iterations_attempted": attempted, "seed": seed,
        "single_class_draws": single_class_draws,
        "support_rule": {"min_groups": min_groups, "min_class_groups": min_class_groups, "min_usable_fraction": fraction, "min_usable_draws": required},
        "point_estimate": point, "intervals": intervals,
        "claim_scope": "Descriptive cluster-resampling uncertainty conditional on supplied observations and grouping; no clinical conclusion.",
    }


def bootstrap_paired_macro_auroc(
    y_true_by_label, scores_a_by_label, scores_b_by_label,
    study_ids, model_a_study_ids, model_b_study_ids, group_ids, *,
    label_names, model_a_id, model_b_id, iterations=2000, seed=0,
    confidence_level=0.95, min_groups, min_class_groups, min_usable_fraction,
) -> dict:
    """Estimate a paired macro-AUROC difference with a patient-cluster bootstrap.

    Each reference-label vector is ordered by study_ids. Each model score
    vector is ordered by that model's corresponding study-ID vector; this
    function validates a one-to-one key match and reorders the scores to the
    reference order before calculating the paired contrast. The same patient
    clusters and sampled study rows are used for both models. Labels are
    equally weighted in the macro average; studies are equally weighted within
    a label. Study and patient identifiers are never returned.

    Support thresholds are required arguments so a study cannot silently rely
    on generic software defaults for its confirmatory evidence rule. At least
    2,000 attempted bootstrap draws are required; draws without both classes
    for every primary label are unusable for the macro contrast.
    """
    names = _ordered_values(label_names, "label_names")
    if not names or any(not isinstance(name, str) or not name.strip() for name in names):
        raise ValueError("label_names must contain one or more nonempty public label names.")
    if len(set(names)) != len(names):
        raise ValueError("label_names must not contain duplicates.")
    model_a = declared_name(model_a_id, "model_a_id")
    model_b = declared_name(model_b_id, "model_b_id")
    if model_a == model_b:
        raise ValueError("The paired comparison requires two distinct model identifiers.")

    mappings = (
        (y_true_by_label, "y_true_by_label"),
        (scores_a_by_label, "scores_a_by_label"),
        (scores_b_by_label, "scores_b_by_label"),
    )
    for values, argument in mappings:
        if not isinstance(values, Mapping) or set(values) != set(names):
            raise ValueError(f"{argument} must contain exactly the declared label names.")

    ordered_study_ids, reference_keys = _study_order(study_ids, "study_ids")
    _, model_a_keys = _study_order(model_a_study_ids, "model_a_study_ids")
    _, model_b_keys = _study_order(model_b_study_ids, "model_b_study_ids")
    order_a = _score_order(reference_keys, model_a_keys)
    order_b = _score_order(reference_keys, model_b_keys)

    labels_by_name, scores_a, scores_b = {}, {}, {}
    score_groups_a, score_groups_b = {}, {}
    expected_n = None
    for name in names:
        labels_a, values_a = binary_inputs(y_true_by_label[name], scores_a_by_label[name])
        labels_b, values_b = binary_inputs(y_true_by_label[name], scores_b_by_label[name])
        if labels_a != labels_b:
            raise ValueError("Both models must use the same reference labels for every study.")
        if (
            len(labels_a) != len(ordered_study_ids)
            or len(values_a) != len(model_a_keys)
            or len(values_b) != len(model_b_keys)
        ):
            raise ValueError("Reference labels and model score keys must identify the same study cohort.")
        if expected_n is None:
            expected_n = len(labels_a)
        elif len(labels_a) != expected_n:
            raise ValueError("Every declared label must use the same reference study cohort.")
        labels_by_name[name] = labels_a
        scores_a[name] = tuple(values_a[index] for index in order_a)
        scores_b[name] = tuple(values_b[index] for index in order_b)
        score_groups_a[name] = _score_index_groups(scores_a[name])
        score_groups_b[name] = _score_index_groups(scores_b[name])
    if not expected_n:
        raise ValueError("At least one paired study is required.")
    if len(ordered_study_ids) != expected_n:
        raise ValueError("study_ids must contain one identifier per reference study.")

    clusters = _clusters(group_ids, labels_by_name[names[0]])
    positive_integer(iterations, "iterations", minimum=2000)
    if iterations > 100_000:
        raise ValueError("iterations exceeds the supported software bound.")
    if type(seed) is not int or not 0 <= seed < 2**64:
        raise ValueError("seed must be an integer in the supported unsigned range.")
    positive_integer(min_groups, "min_groups", minimum=2)
    positive_integer(min_class_groups, "min_class_groups")
    level = finite_number(confidence_level, "confidence_level")
    fraction = finite_number(min_usable_fraction, "min_usable_fraction")
    if not 0 < level < 1 or not 0 < fraction <= 1:
        raise ValueError("Confidence level and usable-draw fraction must be within their declared ranges.")

    support = {}
    point_a, point_b, label_points = [], [], {}
    reasons = []
    if len(clusters) < min_groups:
        reasons.append("patient_cluster_support_below_declared_minimum")
    for name in names:
        labels = labels_by_name[name]
        positive_groups = sum(any(labels[index] == 1 for index in cluster) for cluster in clusters)
        negative_groups = sum(any(labels[index] == 0 for index in cluster) for cluster in clusters)
        support[name] = {
            "n_studies": len(labels),
            "positives": sum(labels),
            "negatives": len(labels) - sum(labels),
            "positive_patient_clusters": positive_groups,
            "negative_patient_clusters": negative_groups,
        }
        if positive_groups < min_class_groups:
            reasons.append(f"positive_patient_cluster_support_below_minimum:{name}")
        if negative_groups < min_class_groups:
            reasons.append(f"negative_patient_cluster_support_below_minimum:{name}")
        unit_weights = [1] * len(labels)
        auc_a = _weighted_auroc(labels, unit_weights, score_groups_a[name])
        auc_b = _weighted_auroc(labels, unit_weights, score_groups_b[name])
        label_points[name] = {
            "model_a_auroc": auc_a,
            "model_b_auroc": auc_b,
            "difference_model_a_minus_model_b": auc_a - auc_b if auc_a is not None and auc_b is not None else None,
        }
        if auc_a is None or auc_b is None:
            reasons.append(f"primary_label_lacks_both_classes:{name}")
        else:
            point_a.append(auc_a)
            point_b.append(auc_b)

    macro_a = fsum(point_a) / len(names) if len(point_a) == len(names) else None
    macro_b = fsum(point_b) / len(names) if len(point_b) == len(names) else None
    point_difference = macro_a - macro_b if macro_a is not None and macro_b is not None else None
    required = max(2, ceil(iterations * fraction))
    distribution = []
    attempted = 0
    unusable_draws = 0
    if not reasons:
        generator = random.Random(seed)
        attempted = iterations
        row_cluster = [0] * expected_n
        for cluster_index, cluster in enumerate(clusters):
            for row_index in cluster:
                row_cluster[row_index] = cluster_index
        for _ in range(iterations):
            cluster_weights = [0] * len(clusters)
            for _ in clusters:
                cluster_weights[generator.randrange(len(clusters))] += 1
            row_weights = [cluster_weights[cluster_index] for cluster_index in row_cluster]
            aucs_a, aucs_b = [], []
            for name in names:
                auc_a = _weighted_auroc(labels_by_name[name], row_weights, score_groups_a[name])
                auc_b = _weighted_auroc(labels_by_name[name], row_weights, score_groups_b[name])
                if auc_a is None or auc_b is None:
                    break
                aucs_a.append(auc_a)
                aucs_b.append(auc_b)
            if len(aucs_a) != len(names):
                unusable_draws += 1
                continue
            distribution.append(fsum(aucs_a) / len(names) - fsum(aucs_b) / len(names))

    interval_reasons = list(reasons)
    if attempted and len(distribution) < required:
        interval_reasons.append("usable_bootstrap_draws_below_declared_minimum")
    estimated = point_difference is not None and not interval_reasons
    alpha = (1 - level) / 2
    return {
        "schema_version": "paired-macro-auroc-bootstrap-0.1.0",
        "metric_family": "ESTABLISHED_METHOD",
        "status": "estimated" if estimated else "insufficient_evidence",
        "estimand": "macro_AUROC_model_a_minus_model_b_on_same_studies",
        "model_a_id": model_a,
        "model_b_id": model_b,
        "label_names": list(names),
        "n_studies": expected_n,
        "n_patient_clusters": len(clusters),
        "support_by_label": support,
        "point_estimate": {
            "model_a_macro_auroc": macro_a,
            "model_b_macro_auroc": macro_b,
            "difference_model_a_minus_model_b": point_difference,
            "per_label": label_points,
        },
        "interval": {
            "estimate": point_difference,
            "lower": _percentile(distribution, alpha) if estimated else None,
            "upper": _percentile(distribution, 1 - alpha) if estimated else None,
            "status": "estimated" if estimated else "insufficient_evidence",
            "reasons": interval_reasons,
            "usable_draws": len(distribution),
            "unusable_draws": unusable_draws,
        },
        "method": "paired_whole_patient_cluster_percentile_bootstrap",
        "confidence_level": level,
        "quantile_method": "linear_h_equals_m_minus_1_times_p",
        "resampling_unit": "patient",
        "cluster_sampling": "uniform_with_replacement_unstratified",
        "statistic_weighting": "study_within_label_equal_label_macro",
        "pairing": "study_id_keyed_one_to_one; same_patient_draws_and_reference_rows_for_both_models",
        "iterations_requested": iterations,
        "iterations_attempted": attempted,
        "seed": seed,
        "support_rule": {
            "min_groups": min_groups,
            "min_class_groups_per_label": min_class_groups,
            "min_usable_fraction": fraction,
            "min_usable_draws": required,
        },
        "claim_scope": "Paired uncertainty conditional on the supplied study cohort, label mapping, model scores and patient grouping; no causal or clinical conclusion.",
    }
