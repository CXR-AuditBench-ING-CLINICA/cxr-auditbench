"""Seeded, nonparametric whole-cluster percentile bootstrap for one label."""

from __future__ import annotations

from math import ceil, floor
import random

from ._validation import binary_inputs, finite_number, positive_integer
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
