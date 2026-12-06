"""Descriptive metrics for explicitly declared synthetic or eligible task contracts."""

from collections.abc import Mapping
from math import exp, fsum, hypot, log, log1p
from statistics import median

from ._validation import binary_inputs, finite_number, finite_values
from .classification import _ordered_values, summarize_binary


def summarize_ood(id_scores, ood_scores, *, score_direction, min_per_domain):
    """One ID and one OOD cohort. Higher transformed scores indicate OOD."""
    if score_direction not in ("higher_is_ood", "higher_is_id"):
        raise ValueError("Declare which direction indicates OOD.")
    if type(min_per_domain) is not int or min_per_domain < 1:
        raise ValueError("A positive minimum support per domain is required.")
    inside = tuple(finite_number(value, "id score") for value in _ordered_values(id_scores, "id_scores"))
    outside = tuple(finite_number(value, "ood score") for value in _ordered_values(ood_scores, "ood_scores"))
    result = {
        "n_id": len(inside), "n_ood": len(outside), "score_direction": score_direction,
        "min_per_domain": min_per_domain, "auroc_ood": None, "auprc_ood_ap": None,
        "fpr_at_95_tpr": None, "achieved_tpr": None, "threshold_ood_oriented": None,
        "score_distribution": {"id": sorted(inside), "ood": sorted(outside)},
    }
    if min(len(inside), len(outside)) < min_per_domain:
        return dict(result, status="insufficient_evidence")
    sign = 1 if score_direction == "higher_is_ood" else -1
    inside, outside = [sign * value for value in inside], [sign * value for value in outside]
    ranked = summarize_binary([0] * len(inside) + [1] * len(outside), inside + outside)
    # First achievable 95% TPR with inclusive ties, using integer arithmetic.
    required = (95 * len(outside) + 99) // 100
    threshold = sorted(outside, reverse=True)[required - 1]
    return dict(
        result, status="descriptive", auroc_ood=ranked["auroc"],
        auprc_ood_ap=ranked["average_precision"],
        fpr_at_95_tpr=sum(value >= threshold for value in inside) / len(inside),
        achieved_tpr=sum(value >= threshold for value in outside) / len(outside),
        threshold_ood_oriented=threshold,
    )


def summarize_uncertainty_error(y_true, scores, uncertainties, *, decision_threshold):
    """Rank classification errors by a caller-supplied uncertainty score."""
    labels, values = binary_inputs(y_true, scores)
    confidence = finite_values(uncertainties, "uncertainties", len(labels))
    threshold = finite_number(decision_threshold, "decision_threshold")
    errors = [int((score >= threshold) != bool(label)) for label, score in zip(labels, values)]
    return summarize_binary(errors, confidence)


def summarize_pathology_intervention(
    original, edited, *, target, direction, validity, min_pairs,
):
    """Apply the approved OTRI reduction to a validated keyed intervention.

    The caller supplies independent evidence of anatomy and unrelated-label
    preservation. A structural pass or small OTRI cannot establish validity.
    """
    if type(min_pairs) is not int or min_pairs < 1 or direction not in ("add", "remove"):
        raise ValueError("Declare a direction and positive pair support minimum.")
    if not all(isinstance(item, Mapping) for item in (original, edited, validity)):
        raise ValueError("Expected paired scores and validity keyed by case.")
    if set(original) != set(edited) or set(original) != set(validity):
        raise ValueError("Pair and review keys must match.")
    if any(type(reviewed) is not bool for reviewed in validity.values()):
        raise ValueError("Pair review outcomes must be boolean.")
    case_ids = [case for case, reviewed in validity.items() if reviewed]
    result = {"target": target, "direction": direction, "n_valid": len(case_ids),
              "n_excluded": len(validity) - len(case_ids), "min_pairs": min_pairs,
              "otri": None, "signed_target_median": None, "off_target_median_by_label": {}}
    if len(case_ids) < min_pairs:
        return dict(result, status="insufficient_evidence")
    first = original[case_ids[0]]
    if not isinstance(first, Mapping) or target not in first or len(first) < 2:
        raise ValueError("Target and at least one off-target output are required.")
    labels = set(first)
    shifts = {label: [] for label in first}
    for case in case_ids:
        before, after = original[case], edited[case]
        if any(not isinstance(row, Mapping) or set(row) != labels for row in (before, after)):
            raise ValueError("Each valid pair requires the same declared label inventory.")
        for label in shifts:
            delta = finite_number(
                finite_number(after[label], "edited score") - finite_number(before[label], "original score"),
                "score difference",
            )
            shifts[label].append(delta)
    off_target = {label: median(map(abs, values)) for label, values in shifts.items() if label != target}
    sign = 1 if direction == "add" else -1
    return dict(result, status="descriptive", otri=fsum(v / len(off_target) for v in off_target.values()),
                signed_target_median=sign * median(shifts[target]), off_target_median_by_label=off_target)


def box_iou(reference, predicted):
    """Equal-frame half-open boxes as (x_min, y_min, x_max, y_max)."""
    boxes = [finite_values(box, "box", 4) for box in (reference, predicted)]
    for x1, y1, x2, y2 in boxes:
        if x1 >= x2 or y1 >= y2:
            raise ValueError("Boxes must have positive width and height.")
    a, b = boxes
    intersection = max(0, min(a[2], b[2]) - max(a[0], b[0])) * max(0, min(a[3], b[3]) - max(a[1], b[1]))
    union = sum((x2 - x1) * (y2 - y1) for x1, y1, x2, y2 in boxes) - intersection
    return intersection / finite_number(union, "box union")


def _pixels(region, shape):
    rows, columns = shape
    result = set()
    for pixel in region:
        if (not isinstance(pixel, (tuple, list)) or len(pixel) != 2
                or any(type(index) is not int for index in pixel)
                or not 0 <= pixel[0] < rows or not 0 <= pixel[1] < columns):
            raise ValueError("Pixel outside the declared coordinate frame.")
        result.add(tuple(pixel))
    return result


def _boundary(region):
    return {(row, col) for row, col in region
            if any(neighbor not in region for neighbor in
                   ((row-1, col), (row+1, col), (row, col-1), (row, col+1)))}


def _shape(frame_shape):
    if (not isinstance(frame_shape, (tuple, list)) or len(frame_shape) != 2
            or any(type(size) is not int or size < 1 for size in frame_shape)):
        raise ValueError("A positive integer height and width are required.")
    return tuple(frame_shape)


def summarize_mask_pair(reference, predicted, *, frame_shape, pixel_spacing):
    """Sparse 2D binary masks in one frame; HD95 is maximum directed p95."""
    shape = _shape(frame_shape)
    row_spacing, col_spacing = finite_values(pixel_spacing, "pixel_spacing", 2)
    if min(row_spacing, col_spacing) <= 0:
        raise ValueError("Pixel spacing must be positive.")
    a, b = _pixels(reference, shape), _pixels(predicted, shape)
    support = {"reference_pixels": len(a), "predicted_pixels": len(b)}
    if not (a or b):
        return dict(support, status="insufficient_evidence", dice=None, iou=None, hd95=None)
    observed = len(a & b)
    support.update(dice=2 * observed / (len(a) + len(b)), iou=observed / len(a | b), hd95=None)
    if not (a and b):
        return dict(support, status="partial_empty_surface")
    surface_a, surface_b = _boundary(a), _boundary(b)

    def directed(source, target):
        distances = sorted(min(hypot((row - other_row) * row_spacing, (col - other_col) * col_spacing)
                               for other_row, other_col in target) for row, col in source)
        rank = .95 * (len(distances) - 1)
        lower = int(rank)
        return distances[lower] + (rank - lower) * (distances[min(lower+1, len(distances)-1)] - distances[lower])

    return dict(support, status="descriptive", hd95=max(directed(surface_a, surface_b), directed(surface_b, surface_a)))


def summarize_attribution_roi(attribution, roi, *, frame_shape):
    """Absolute attribution mass and top-magnitude localization in a reviewed ROI."""
    shape = _shape(frame_shape)
    if not isinstance(attribution, Mapping):
        raise ValueError("Attribution requires a sparse pixel-to-value mapping.")
    _pixels(attribution, shape)
    region = _pixels(roi, shape)
    values = {key: abs(finite_number(value, "attribution")) for key, value in attribution.items()}
    maximum = max(values.values(), default=0)
    if not maximum or not region:
        return {"status": "insufficient_evidence", "mass_in_roi": None, "top_pixel_fraction_in_roi": None}
    fraction = fsum(value / maximum for key, value in values.items() if key in region)
    total = fsum(value / maximum for value in values.values())
    top = {key for key, value in values.items() if value == maximum}
    return {"status": "descriptive", "mass_in_roi": fraction / total,
            "top_pixel_fraction_in_roi": len(top & region) / len(top), "roi_pixels": len(region)}


def summarize_logistic_calibration(y_true, probabilities, *, min_class_count):
    """Unpenalized descriptive calibration intercept/slope on supplied probabilities."""
    labels, values = binary_inputs(y_true, probabilities, probabilities=True)
    if type(min_class_count) is not int or min_class_count < 1:
        raise ValueError("Declare a positive minimum support per class.")
    n_positive = sum(labels)
    result = {"n": len(labels), "positives": n_positive, "min_class_count": min_class_count,
              "intercept": None, "slope": None, "uncertainty": "not_estimated"}
    if min(n_positive, len(labels)-n_positive) < min_class_count or len(set(values)) < 2:
        return dict(result, status="insufficient_evidence", reason="class_or_score_support")
    if 0 in values or 1 in values:
        return dict(result, status="insufficient_evidence", reason="infinite_score_logit")
    x = [log(value) - log1p(-value) for value in values]
    positive_x = [value for label, value in zip(labels, x) if label]
    negative_x = [value for label, value in zip(labels, x) if not label]
    if min(positive_x) >= max(negative_x) or min(negative_x) >= max(positive_x):
        return dict(result, status="insufficient_evidence", reason="complete_or_quasi_separation")
    a, b = 0.0, 0.0
    for _ in range(80):
        z = [a+b*value for value in x]
        fitted = [1/(1+exp(-v)) if v >= 0 else exp(v)/(1+exp(v)) for v in z]
        residual = [label - fitted_value for label, fitted_value in zip(labels, fitted)]
        weight = [v*(1-v) for v in fitted]
        g0, g1 = fsum(residual), fsum(v*r for v, r in zip(x, residual))
        if max(abs(g0), abs(g1)) < 1e-9:
            return dict(result, status="descriptive", intercept=a, slope=b)
        h00, h01, h11 = fsum(weight), fsum(v*w for v, w in zip(x, weight)), fsum(v*v*w for v, w in zip(x, weight))
        det = h00*h11-h01*h01
        if det <= 0:
            break
        da, db = (h11*g0-h01*g1)/det, (h00*g1-h01*g0)/det
        scale = max(1., max(abs(da + db*v) for v in x) / 2.)
        a += da/scale
        b += db/scale
    return dict(result, status="insufficient_evidence", reason="numerical_nonconvergence")


def summarize_attribution_controls(reference, repeated, randomized, *, frame_shape, provenance):
    """Compare precomputed repeat/randomization maps with explicit provenance.

    Map generation and proof of model parameter randomization belong to the
    experiment that supplies these artifacts. Cosine uses signed values.
    """
    if not isinstance(provenance, Mapping) or set(provenance) != {
        "attribution_method", "reference_run", "repeat_run", "parameter_randomization_run",
    } or not all(isinstance(v, str) and v.strip() for v in provenance.values()):
        raise ValueError("Declare attribution method and distinct run provenance.")
    ids = [provenance[key] for key in ("reference_run", "repeat_run", "parameter_randomization_run")]
    if len(set(ids)) != 3:
        raise ValueError("Attribution controls require three distinct run identities.")
    shape = _shape(frame_shape)
    if not all(isinstance(item, Mapping) for item in (reference, repeated, randomized)):
        raise ValueError("Expected sparse pixel-to-attribution maps.")
    vectors = []
    for item in (reference, repeated, randomized):
        _pixels(item, shape)
        values = {key: finite_number(value, "attribution") for key, value in item.items()}
        scale = max(map(abs, values.values()), default=0)
        if not scale:
            return dict(status="insufficient_evidence", provenance=dict(provenance),
                        repeat_cosine=None, randomization_cosine=None)
        scaled = {key: value / scale for key, value in values.items()}
        norm = fsum(value * value for value in scaled.values()) ** .5
        vectors.append({key: value / norm for key, value in scaled.items()})
    first, repeat, control = vectors
    return dict(status="descriptive", provenance=dict(provenance),
                repeat_cosine=fsum(value * repeat.get(key, 0) for key, value in first.items()),
                randomization_cosine=fsum(value * control.get(key, 0) for key, value in first.items()))
