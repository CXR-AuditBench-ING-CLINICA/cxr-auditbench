"""Patient-cluster uncertainty for an AUROC external gap."""
from random import Random

from ._validation import binary_inputs, finite_number, positive_integer
from .classification import summarize_binary


def _cohort(fragment):
    try:
        labels, scores, groups = fragment
    except (ValueError, TypeError):
        raise ValueError("Provide each cohort as labels, scores and patient cluster IDs.") from None
    labels, scores = binary_inputs(labels, scores)
    groups = tuple(groups)
    if len(groups) != len(labels) or any(not isinstance(key, str) or not key.strip() for key in groups):
        raise ValueError("Every observation must have a nonempty patient cluster ID.")
    clusters = {}
    for label, score, key in zip(labels, scores, groups):
        clusters.setdefault(key, []).append((label, score))
    return {key: sorted(rows) for key, rows in clusters.items()}


def _auc(rows):
    labels, scores = zip(*rows)
    return summarize_binary(labels, scores)["auroc"]


def _class_support(clusters, minimum):
    return all(sum(any(label == outcome for label, _ in rows) for rows in clusters.values()) >= minimum
               for outcome in (0, 1))


def _percentile(ordered, q):
    rank = (len(ordered)-1)*q
    lower = int(rank)
    return ordered[lower] + (rank-lower)*(ordered[min(lower+1, len(ordered)-1)]-ordered[lower])


def bootstrap_external_auroc_gap(reference, external, *, design, seed, iterations,
                                 min_class_patients, min_usable_fraction):
    """Study-weighted EGG from whole independently sampled or matched patients."""
    if design not in ("independent_clusters", "paired_clusters"):
        raise ValueError("Declare independent or paired patient sampling.")
    positive_integer(iterations, "iterations", minimum=2000)
    if iterations > 100_000 or type(seed) is not int:
        raise ValueError("Unsupported bootstrap size or seed.")
    positive_integer(min_class_patients, "min_class_patients")
    fraction = finite_number(min_usable_fraction, "min_usable_fraction")
    if not 0 < fraction <= 1:
        raise ValueError("The minimum usable fraction must be in (0,1].")
    left, right = _cohort(reference), _cohort(external)
    matched = design == "paired_clusters"
    if (matched and left.keys() != right.keys()) or (not matched and left.keys() & right.keys()):
        raise ValueError("Patient membership contradicts the declared sampling design.")
    metadata = dict(design=design, seed=seed, iterations=iterations, min_class_patients=min_class_patients,
                    min_usable_fraction=fraction, reference_patients=len(left), external_patients=len(right),
                    egg=None, lower=None, upper=None, usable_draws=0)
    if not (_class_support(left, min_class_patients) and _class_support(right, min_class_patients)):
        return dict(metadata, status="insufficient_evidence", reason="class_patient_support")
    left_keys, right_keys = sorted(left), sorted(right)
    point = _auc([row for key in left_keys for row in left[key]]) - _auc(
        [row for key in right_keys for row in right[key]])
    rng = Random(seed)
    draws = []
    for _ in range(iterations):
        left_sample = rng.choices(left_keys, k=len(left_keys))
        right_sample = left_sample if matched else rng.choices(right_keys, k=len(right_keys))
        a = _auc([row for key in left_sample for row in left[key]])
        b = _auc([row for key in right_sample for row in right[key]])
        if a is not None and b is not None:
            draws.append(a - b)
    metadata.update(egg=point, usable_draws=len(draws))
    if len(draws) < fraction * iterations:
        return dict(metadata, status="insufficient_evidence", reason="usable_fraction")
    draws.sort()
    return dict(metadata, status="estimated", lower=_percentile(draws, .025), upper=_percentile(draws, .975))
