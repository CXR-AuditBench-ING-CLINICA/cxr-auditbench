"""Per-label empirical binary risk-coverage with declared decisions and ties."""

from __future__ import annotations

from math import fsum

from ._validation import binary_inputs, evidence_reasons, finite_number, finite_values


def summarize_selective_binary(
    y_true, scores, confidence, *, decision_threshold, min_samples=2, min_class_count=1,
    max_risk=None, min_coverage=None,
) -> dict:
    """Accept larger supplied confidence first; never derive confidence or fit a threshold.

    Binary decisions are ``score >= decision_threshold``. Each distinct
    confidence level is accepted as a whole. AURC uses right-endpoint steps
    ``sum((coverage_k-coverage_previous)*risk_k)`` over achievable coverages.
    """
    labels, values = binary_inputs(y_true, scores)
    confidences = finite_values(confidence, "confidence", len(labels))
    threshold = finite_number(decision_threshold, "decision_threshold")
    reasons = evidence_reasons(labels, min_samples=min_samples, min_class_count=min_class_count)
    errors = [int((score >= threshold) != bool(label)) for label, score in zip(labels, values)]
    ordered = sorted(zip(confidences, errors), reverse=True)
    curve = []
    accepted = cumulative_errors = offset = 0
    terms = []
    while offset < len(ordered):
        end = offset + 1
        while end < len(ordered) and ordered[end][0] == ordered[offset][0]:
            end += 1
        group_errors = sum(error for _, error in ordered[offset:end])
        cumulative_errors += group_errors
        accepted += end - offset
        risk = cumulative_errors / accepted
        terms.append(((end - offset) / len(labels)) * risk)
        curve.append({
            "confidence_threshold": ordered[offset][0], "acceptance_rule": "confidence_greater_than_or_equal",
            "accepted": accepted, "errors": cumulative_errors, "coverage": accepted / len(labels), "risk": risk,
        })
        offset = end
    if max_risk is not None:
        max_risk = finite_number(max_risk, "max_risk")
        if not 0 <= max_risk <= 1:
            raise ValueError("max_risk must be between 0 and 1.")
    if min_coverage is not None:
        min_coverage = finite_number(min_coverage, "min_coverage")
        if not 0 < min_coverage <= 1:
            raise ValueError("min_coverage must be greater than 0 and at most 1.")
    coverage_at_risk = next(
        (row for row in reversed(curve) if row["risk"] <= max_risk), None,
    ) if not reasons and max_risk is not None else None
    risk_at_coverage = next(
        (row for row in curve if row["coverage"] >= min_coverage), None,
    ) if not reasons and min_coverage is not None else None
    return {
        "prespecified_max_risk": max_risk, "prespecified_min_coverage": min_coverage,
        "coverage_at_risk": coverage_at_risk, "risk_at_coverage": risk_at_coverage,
        "schema_version": "selective-binary-0.1.0",
        "metric_family": "ESTABLISHED_METRIC_WITH_DECLARED_DISCRETIZATION",
        "status": "descriptive" if not reasons else "insufficient_evidence", "reasons": reasons,
        "n": len(labels), "positives": sum(labels), "negatives": len(labels) - sum(labels),
        "decision_threshold": threshold, "decision_rule": "score_greater_than_or_equal",
        "loss": "binary_zero_one", "confidence_order": "higher_accepted_first",
        "ties": "accept_whole_equal_confidence_group",
        "integration": "right_endpoint_steps_at_achievable_coverage",
        "coverage_zero_risk": None,
        "full_coverage_risk": sum(errors) / len(labels) if labels else None,
        "aurc": fsum(terms) if not reasons else None, "curve": curve,
        "support_rule": {"min_samples": min_samples, "min_class_count": min_class_count},
        "uncertainty": {"status": "not_estimated"},
        "claim_scope": "Descriptive per-label selective errors under a supplied decision and confidence rule; no clinical operating point.",
    }
