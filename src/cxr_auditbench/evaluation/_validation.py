"""Shared in-memory input checks; errors do not include supplied identifiers."""

from __future__ import annotations

from math import isfinite
from numbers import Real

from .classification import MAX_CALIBRATION_BINS, _ordered_values, _validated_inputs


def binary_inputs(y_true, scores, *, probabilities=False, bins=10):
    labels, values = _ordered_values(y_true, "y_true"), _ordered_values(scores, "scores")
    if len(labels) != len(values):
        raise ValueError("Labels and scores must have equal length.")
    if labels:
        return _validated_inputs(labels, values, probabilities, bins)
    if type(probabilities) is not bool:
        raise ValueError("probabilities must be an explicit boolean declaration.")
    if type(bins) is not int or not 1 <= bins <= MAX_CALIBRATION_BINS:
        raise ValueError("bins is outside the supported integer range.")
    return (), ()


def finite_number(value, name):
    if isinstance(value, bool) or not isinstance(value, Real):
        raise ValueError(f"{name} must be a finite real number.")
    try:
        number = float(value)
    except (TypeError, ValueError, OverflowError):
        raise ValueError(f"{name} must be a finite real number.") from None
    if not isfinite(number):
        raise ValueError(f"{name} must be a finite real number.")
    return number


def finite_values(values, name, length):
    items = _ordered_values(values, name)
    if len(items) != length:
        raise ValueError("All observation inputs must have equal length.")
    return tuple(finite_number(item, name) for item in items)


def positive_integer(value, name, *, minimum=1):
    if type(value) is not int or value < minimum:
        raise ValueError(f"{name} must be an integer at or above its declared minimum.")
    return value


def explicit_boolean(value, name):
    if type(value) is not bool:
        raise ValueError(f"{name} must be an explicit boolean.")
    return value


def declared_name(value, name):
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{name} must be a nonempty declaration.")
    return value


def evidence_reasons(labels, *, min_samples, min_class_count=1):
    positive_integer(min_samples, "min_samples", minimum=2)
    positive_integer(min_class_count, "min_class_count")
    positives = sum(labels)
    reasons = []
    if len(labels) < min_samples:
        reasons.append("sample_support_below_declared_minimum")
    if positives < min_class_count:
        reasons.append("positive_support_below_declared_minimum")
    if len(labels) - positives < min_class_count:
        reasons.append("negative_support_below_declared_minimum")
    return reasons
