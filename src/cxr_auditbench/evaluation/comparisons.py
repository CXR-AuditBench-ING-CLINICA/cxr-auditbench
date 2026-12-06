"""Explicit project-proposed gaps and paired shift summaries from supplied inputs."""

from __future__ import annotations

from collections.abc import Mapping
from math import fsum, isfinite

from ._validation import (
    binary_inputs, declared_name, evidence_reasons, explicit_boolean,
    finite_number, positive_integer,
)
from .classification import _ordered_values, summarize_binary


METRIC_DIRECTIONS = {"auroc": True, "average_precision": True, "brier": False, "ece": False}


def _direction(metric, higher_is_better, *, known_only=False):
    declared_name(metric, "metric")
    explicit_boolean(higher_is_better, "higher_is_better")
    if known_only and metric not in METRIC_DIRECTIONS:
        raise ValueError("The selected per-label metric is unsupported.")
    if metric in METRIC_DIRECTIONS and higher_is_better != METRIC_DIRECTIONS[metric]:
        raise ValueError("The declared quality direction contradicts the selected metric.")


def _quality(summary, metric, higher_is_better, min_samples, min_class_count):
    if not isinstance(summary, Mapping):
        raise ValueError("Each supplied summary must contain metric and support fields.")
    counts = [summary.get(name) for name in ("n", "positives", "negatives")]
    if any(type(count) is not int or count < 0 for count in counts) or counts[0] != counts[1] + counts[2]:
        raise ValueError("Summary support must contain consistent nonnegative integer counts.")
    n, positives, negatives = counts
    raw = summary.get(metric)
    value = finite_number(raw, "metric value") if raw is not None else None
    if metric in METRIC_DIRECTIONS and value is not None and not 0 <= value <= 1:
        raise ValueError("The selected bounded metric must lie in [0, 1].")
    reasons = []
    if n < min_samples:
        reasons.append("sample_support_below_declared_minimum")
    if positives < min_class_count:
        reasons.append("positive_support_below_declared_minimum")
    if negatives < min_class_count:
        reasons.append("negative_support_below_declared_minimum")
    if value is None:
        reasons.append("metric_undefined_or_missing")
    if summary.get("status") == "insufficient_evidence":
        reasons.append("supplied_summary_has_insufficient_evidence")
    return {
        "n": n, "positives": positives, "negatives": negatives, "value": value,
        "q": (value if higher_is_better else -value) if value is not None else None,
        "status": "descriptive" if not reasons else "insufficient_evidence", "reasons": reasons,
    }


def _rules(min_samples, min_class_count):
    positive_integer(min_samples, "min_samples", minimum=2)
    positive_integer(min_class_count, "min_class_count")
    return {"min_samples": min_samples, "min_class_count": min_class_count}


def _difference(first, second):
    value = first - second
    if not isfinite(value):
        raise ValueError("The declared comparison exceeds finite numeric support.")
    return value


def summarize_external_gap(
    reference, external_sites, *, metric, higher_is_better, min_samples,
    min_class_count, ratio_meaningful=False, ratio_basis=None,
) -> dict:
    """Report EGG=q_reference-q_external and WSP=min(q_site), without externality claims.

    Inputs are precomputed per-label summaries with n/positives/negatives and
    the named metric. The caller must align label definitions and establish
    external eligibility. PRR is opt-in for an explicitly justified ratio scale.
    """
    _direction(metric, higher_is_better)
    rule = _rules(min_samples, min_class_count)
    explicit_boolean(ratio_meaningful, "ratio_meaningful")
    if ratio_meaningful:
        declared_name(ratio_basis, "ratio_basis")
        if metric in ("auroc", "average_precision") or not higher_is_better:
            raise ValueError("PRR requires a meaningful positive quality ratio scale; this metric is unsupported.")
    elif ratio_basis is not None:
        raise ValueError("A ratio basis requires an explicit meaningful-ratio declaration.")
    if not isinstance(external_sites, Mapping):
        raise ValueError("external_sites must map declared site labels to metric summaries.")
    ref = _quality(reference, metric, higher_is_better, **rule)
    sites, eligible = {}, []
    for name, summary in external_sites.items():
        declared_name(name, "site name")
        item = _quality(summary, metric, higher_is_better, **rule)
        usable = ref["status"] == item["status"] == "descriptive"
        if ratio_meaningful and any(q is not None and q < 0 for q in (ref["q"], item["q"])):
            raise ValueError("PRR requires nonnegative ratio-scale quality inputs.")
        item["egg"] = _difference(ref["q"], item["q"]) if usable else None
        item["absolute_gap"] = abs(item["egg"]) if item["egg"] is not None else None
        item["prr"] = item["q"] / ref["q"] if ratio_meaningful and usable and ref["q"] > 0 else None
        if item["prr"] is not None and not isfinite(item["prr"]):
            raise ValueError("PRR exceeds finite numeric support.")
        item["prr_reason"] = (
            None if item["prr"] is not None else
            "not_requested_or_not_ratio_scale" if not ratio_meaningful else
            "reference_quality_not_positive" if usable and ref["q"] <= 0 else "insufficient_evidence"
        )
        sites[name] = item
        if item["status"] == "descriptive":
            eligible.append(item["q"])
    complete = bool(sites) and ref["status"] == "descriptive" and len(eligible) == len(sites)
    return {
        "schema_version": "external-gap-0.1.0", "metric_family": "PROJECT_PROPOSED",
        "metric": metric, "higher_is_better": higher_is_better,
        "q_orientation": "identity" if higher_is_better else "negative_metric",
        "status": "descriptive" if complete else "insufficient_evidence",
        "reference": ref, "sites": sites, "n_sites": len(sites), "eligible_sites": len(eligible),
        "wsp": min(eligible) if complete else None,
        "wsp_among_eligible_sites": min(eligible) if eligible else None,
        "support_rule": rule, "prr_ratio_basis": ratio_basis,
        "uncertainty": {"status": "not_estimated"},
        "claim_scope": "Descriptive supplied-cohort gaps; external eligibility and label comparability are not established by this function.",
    }


def summarize_subgroups(
    y_true, scores, subgroups, *, metric, higher_is_better, min_group_size,
    min_class_count, probabilities=False, bins=10,
) -> dict:
    """Report support and SPR=max(q_group)-min(q_group) for declared boolean masks.

    Masks may overlap or leave rows unassigned. Group labels should be public
    category names; observation memberships and identifiers are never returned.
    """
    _direction(metric, higher_is_better, known_only=True)
    rule = _rules(min_group_size, min_class_count)
    labels, values = binary_inputs(y_true, scores, probabilities=probabilities, bins=bins)
    if metric in ("brier", "ece") and not probabilities:
        raise ValueError("This metric requires explicitly declared positive-class probabilities.")
    if not isinstance(subgroups, Mapping):
        raise ValueError("subgroups must map category labels to boolean observation masks.")
    groups, eligible = {}, []
    memberships = [0] * len(labels)
    for name, mask in subgroups.items():
        declared_name(name, "subgroup name")
        selected = _ordered_values(mask, "subgroup mask")
        if len(selected) != len(labels) or any(type(item) is not bool for item in selected):
            raise ValueError("Each subgroup mask must contain one boolean per observation.")
        indices = [index for index, included in enumerate(selected) if included]
        for index in indices:
            memberships[index] += 1
        group_labels = [labels[index] for index in indices]
        summary = summarize_binary(group_labels, [values[index] for index in indices], probabilities=probabilities, bins=bins) if indices else {"n": 0, "positives": 0, "negatives": 0, metric: None}
        item = _quality(summary, metric, higher_is_better, **rule)
        groups[name] = item
        if item["status"] == "descriptive":
            eligible.append(item["q"])
    # A range needs at least two predeclared, supported groups.
    complete = len(groups) >= 2 and len(eligible) == len(groups)
    eligible_range = _difference(max(eligible), min(eligible)) if len(eligible) >= 2 else None
    return {
        "schema_version": "subgroup-gap-0.1.0", "metric_family": "PROJECT_PROPOSED",
        "metric": metric, "higher_is_better": higher_is_better,
        "q_orientation": "identity" if higher_is_better else "negative_metric",
        "status": "descriptive" if complete else "insufficient_evidence", "n": len(labels),
        "groups": groups, "n_groups": len(groups), "eligible_groups": len(eligible),
        "n_unassigned": memberships.count(0), "n_multiple_memberships": sum(count > 1 for count in memberships),
        "spr": eligible_range if complete else None, "spr_among_eligible_groups": eligible_range,
        "support_rule": {"min_group_size": min_group_size, "min_class_count": min_class_count},
        "uncertainty": {"status": "not_estimated"},
        "claim_scope": "Descriptive prespecified subgroup range; no causal, fairness or clinical conclusion.",
    }


def summarize_paired_shift(
    y_true, clean_scores, transformed_scores, *, decision_threshold, metric,
    higher_is_better, epsilon, min_samples, min_class_count,
    transformation_id, transformation_validated, preserves_target,
    probabilities=False, bins=10,
) -> dict:
    """Compute proposed SRI/CCR on index-paired observations from a validated intervention.

    SRI=abs(q_clean-q_transformed)/max(abs(q_clean),epsilon); CCR is the
    fraction of unchanged thresholded decisions. This function cannot validate
    image edits or their preservation of the clinical target.
    """
    _direction(metric, higher_is_better, known_only=True)
    rule = _rules(min_samples, min_class_count)
    declared_name(transformation_id, "transformation_id")
    explicit_boolean(transformation_validated, "transformation_validated")
    explicit_boolean(preserves_target, "preserves_target")
    floor = finite_number(epsilon, "epsilon")
    threshold = finite_number(decision_threshold, "decision_threshold")
    if floor <= 0:
        raise ValueError("epsilon must be strictly positive and prespecified.")
    labels, clean = binary_inputs(y_true, clean_scores, probabilities=probabilities, bins=bins)
    paired_labels, transformed = binary_inputs(y_true, transformed_scores, probabilities=probabilities, bins=bins)
    if labels != paired_labels or len(clean) != len(transformed):
        raise ValueError("All paired prediction inputs must have equal length.")
    if metric in ("brier", "ece") and not probabilities:
        raise ValueError("This metric requires explicitly declared positive-class probabilities.")
    reasons = evidence_reasons(labels, **rule)
    if not transformation_validated:
        reasons.append("transformation_not_validated")
    if not preserves_target:
        reasons.append("clinical_target_preservation_not_established")
    summaries = [summarize_binary(labels, values, probabilities=probabilities, bins=bins) if labels else {"n": 0, "positives": 0, "negatives": 0, metric: None} for values in (clean, transformed)]
    qualities = [_quality(summary, metric, higher_is_better, **rule) for summary in summaries]
    if any(item["status"] != "descriptive" for item in qualities):
        reasons.append("quality_metric_has_insufficient_evidence")
    differences = [abs(_difference(first, second)) for first, second in zip(clean, transformed)]
    clean_decisions = [score >= threshold for score in clean]
    transformed_decisions = [score >= threshold for score in transformed]
    clean_error = sum(decision != bool(label) for decision, label in zip(clean_decisions, labels))
    transformed_error = sum(decision != bool(label) for decision, label in zip(transformed_decisions, labels))
    sri = abs(_difference(qualities[0]["q"], qualities[1]["q"])) / max(abs(qualities[0]["q"]), floor) if not reasons else None
    if sri is not None and not isfinite(sri):
        raise ValueError("SRI exceeds finite numeric support.")
    return {
        "schema_version": "paired-shift-0.1.0", "metric_family": "PROJECT_PROPOSED",
        "status": "descriptive" if not reasons else "insufficient_evidence", "reasons": reasons,
        "n_pairs": len(labels), "positives": sum(labels), "negatives": len(labels) - sum(labels),
        "pairing": "aligned_input_position_caller_verified", "transformation_id": transformation_id,
        "transformation_validated": transformation_validated, "preserves_target": preserves_target,
        "metric": metric, "higher_is_better": higher_is_better, "epsilon": floor,
        "q_orientation": "identity" if higher_is_better else "negative_metric",
        "clean_quality": qualities[0], "transformed_quality": qualities[1],
        "sri": sri,
        "ccr": sum(first == second for first, second in zip(clean_decisions, transformed_decisions)) / len(labels) if not reasons else None,
        "decision_threshold": threshold, "decision_rule": "score_greater_than_or_equal",
        "mean_absolute_score_drift": fsum(value / len(labels) for value in differences) if labels else None,
        "max_absolute_score_drift": max(differences) if differences else None,
        "error_rate_change": (transformed_error - clean_error) / len(labels) if labels else None,
        "support_rule": rule, "uncertainty": {"status": "not_estimated"},
        "claim_scope": "Descriptive paired sensitivity to a caller-validated, target-preserving transformation; neither shortcut causality nor clinical safety is established.",
    }
