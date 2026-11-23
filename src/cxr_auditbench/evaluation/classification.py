"""Per-label binary metrics with explicit score semantics and missing classes.

This module does not infer a unit of analysis, calibrate scores, choose operating
thresholds, estimate uncertainty, or assign a clinical safety state.
"""

from __future__ import annotations

from bisect import bisect_right
from collections.abc import Mapping, Sequence, Set
from math import fsum, isfinite
from numbers import Integral, Real
from typing import Any


METRIC_VERSION = "0.1.0"
MAX_CALIBRATION_BINS = 10_000


def _ordered_values(values: Any, name: str) -> tuple:
    if (
        isinstance(values, (str, bytes, bytearray, Mapping, Set))
        or not hasattr(values, "__len__")
        or not hasattr(values, "__getitem__")
    ):
        raise ValueError(f"{name} must be an ordered one-dimensional sequence.")
    try:
        return tuple(values)
    except (TypeError, ValueError):
        raise ValueError(f"{name} must be an ordered one-dimensional sequence.") from None


def _validated_inputs(
    y_true: Sequence[int], scores: Sequence[float], probabilities: bool, bins: int
) -> tuple[tuple[int, ...], tuple[float, ...]]:
    if type(probabilities) is not bool:
        raise ValueError("probabilities must be an explicit boolean declaration.")
    if type(bins) is not int or not 1 <= bins <= MAX_CALIBRATION_BINS:
        raise ValueError(f"bins must be an integer from 1 to {MAX_CALIBRATION_BINS}.")
    labels = _ordered_values(y_true, "y_true")
    raw_scores = _ordered_values(scores, "scores")
    if not labels or len(labels) != len(raw_scores):
        raise ValueError("y_true and scores must have equal, nonzero length.")
    if any(isinstance(label, bool) or not isinstance(label, Integral) or label not in (0, 1) for label in labels):
        raise ValueError("y_true must contain only integer binary labels 0 or 1.")
    converted = []
    for score in raw_scores:
        if isinstance(score, bool) or not isinstance(score, Real):
            raise ValueError("scores must contain finite real numbers.")
        try:
            value = float(score)
        except (TypeError, ValueError, OverflowError):
            raise ValueError("scores must contain finite real numbers.") from None
        if not isfinite(value):
            raise ValueError("scores must contain finite real numbers.")
        if probabilities and not 0 <= value <= 1:
            raise ValueError("Declared positive-class probabilities must lie in [0, 1].")
        converted.append(value)
    return tuple(int(label) for label in labels), tuple(converted)


def _score_groups(labels: tuple[int, ...], scores: tuple[float, ...]) -> list[tuple[int, int]]:
    """Return ascending-score groups as (positive count, negative count)."""
    ordered = sorted(zip(scores, labels))
    groups = []
    start = 0
    while start < len(ordered):
        end = start + 1
        while end < len(ordered) and ordered[end][0] == ordered[start][0]:
            end += 1
        positive = sum(label for _, label in ordered[start:end])
        groups.append((positive, end - start - positive))
        start = end
    return groups


def _auroc(groups: list[tuple[int, int]], positives: int, negatives: int) -> float:
    # Each positive receives credit for negatives at smaller scores and half
    # credit for negatives tied at its score: the Mann-Whitney interpretation.
    negative_before = 0
    terms = []
    for group_positive, group_negative in groups:
        terms.append(group_positive * (negative_before + 0.5 * group_negative))
        negative_before += group_negative
    return fsum(terms) / (positives * negatives)


def _average_precision(groups: list[tuple[int, int]], positives: int) -> float:
    true_positive = 0
    predicted_positive = 0
    terms = []
    for group_positive, group_negative in reversed(groups):
        true_positive += group_positive
        predicted_positive += group_positive + group_negative
        # A threshold includes every example tied at this score. Grouping before
        # computing precision prevents accidental dependence on input order.
        terms.append((group_positive / positives) * (true_positive / predicted_positive))
    return fsum(terms)


def _calibration(
    labels: tuple[int, ...], probabilities: tuple[float, ...], bins: int
) -> tuple[float, list[dict]]:
    edges = [index / bins for index in range(bins + 1)]
    occupied: dict[int, list[tuple[int, float]]] = {}
    for label, probability in zip(labels, probabilities):
        # Right insertion puts exact interior edges in the bin beginning there.
        # probability=1 is explicitly clamped to the final, right-closed bin.
        index = min(bisect_right(edges, probability) - 1, bins - 1)
        occupied.setdefault(index, []).append((label, probability))
    table = []
    errors = []
    for index, rows in sorted(occupied.items()):
        count = len(rows)
        observed = sum(label for label, _ in rows) / count
        predicted = fsum(probability for _, probability in rows) / count
        absolute_gap = abs(observed - predicted)
        errors.append((count / len(labels)) * absolute_gap)
        table.append({
            "index": index,
            "lower_bound": edges[index],
            "upper_bound": edges[index + 1],
            "upper_bound_inclusive": index == bins - 1,
            "count": count,
            "fraction_positive": observed,
            "mean_probability": predicted,
            "absolute_gap": absolute_gap,
        })
    return fsum(errors), table


def summarize_binary(
    y_true: Sequence[int],
    scores: Sequence[float],
    *,
    probabilities: bool = False,
    bins: int = 10,
) -> dict:
    """Summarize one binary label without converting scores to probabilities.

    Higher scores must rank the positive outcome higher. Labels must already
    follow a prespecified uncertainty policy and unit-of-analysis aggregation.
    Missing/nonbinary labels and nonfinite values are rejected, not discarded.

    AUROC requires both classes. Average precision requires positives; with all
    positives it is 1, and with none it is reported as None with a rationale.
    Brier/ECE are calculated only when probabilities=True and values lie in [0,1].
    ECE compares the positive fraction to mean positive-class probability within
    equal-width, left-closed/right-open bins; the final bin also includes 1.
    """
    labels, values = _validated_inputs(y_true, scores, probabilities, bins)
    n = len(labels)
    positives = sum(labels)
    negatives = n - positives
    groups = _score_groups(labels, values)
    notes = {}
    if positives and negatives:
        auc = _auroc(groups, positives, negatives)
    else:
        auc = None
        notes["auroc"] = "Requires at least one positive and one negative reference outcome."
    if positives:
        average_precision = _average_precision(groups, positives)
    else:
        average_precision = None
        notes["average_precision"] = "Undefined here because no positive reference outcome is present."
    brier = None
    ece = None
    calibration_bins = None
    if probabilities:
        brier = fsum((score - label) ** 2 for label, score in zip(labels, values)) / n
        ece, calibration_bins = _calibration(labels, values, bins)
    else:
        notes["probability_metrics"] = "Not computed: scores were not declared positive-class probabilities."
    return {
        "metric_version": METRIC_VERSION,
        "n": n,
        "positives": positives,
        "negatives": negatives,
        "prevalence": positives / n,
        "score_semantics": "declared_positive_class_probability" if probabilities else "ranking_score",
        "auroc": auc,
        "average_precision": average_precision,
        "brier": brier,
        "ece": ece,
        "calibration_bin_count": bins if probabilities else None,
        "calibration_bin_strategy": "equal_width_left_closed_final_inclusive" if probabilities else None,
        "calibration_bins": calibration_bins,
        "metric_notes": notes,
        "uncertainty": {
            "status": "not_estimated",
            "reason": "No confidence intervals or resampling are implemented in this summary.",
        },
        "claim_scope": "Descriptive per-label metrics for the supplied observations; no clinical or external-validity state.",
    }
