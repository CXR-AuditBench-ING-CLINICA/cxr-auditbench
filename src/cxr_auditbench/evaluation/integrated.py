"""Evidence contracts and additional suites used by offline scientific analysis."""
from hashlib import sha256
from random import Random
from pathlib import Path

from ..registry import external_eligibility, load_registry
from .classification import summarize_binary
from .diagnostics import (
    box_iou, summarize_attribution_controls, summarize_attribution_roi, summarize_mask_pair,
    summarize_ood, summarize_pathology_intervention,
)
from .reproducibility import _json
from .uncertainty import _clusters, _percentile


def _need(condition, message):
    if not condition:
        raise ValueError(message)


def registry_fingerprint(root):
    """Fingerprint the registry snapshot inspected by the eligibility resolver."""
    registry = Path(root) / "registry"
    digest = sha256()
    for name in ("models.yaml", "datasets.yaml", "lineage.csv"):
        digest.update(name.encode("ascii"))
        digest.update(sha256((registry / name).read_bytes()).digest())
    return digest.hexdigest()


def verify_registered_run(root, expected_registry, run):
    _need(registry_fingerprint(root) == expected_registry, "Registry snapshot differs from the approved protocol.")
    registry = load_registry(root)
    manifest = run["manifest"]
    model, dataset = manifest["model"]["registry_id"], manifest["dataset"]["registry_id"]
    _need(registry.valid and model in registry.models and dataset in registry.datasets,
          "Model or dataset is not valid in the approved registry.")
    decision = external_eligibility(registry, model, dataset)
    return {"model": model, "dataset": dataset, "external_eligibility": decision,
            "claim_scope": "development_engineering",
            "qualification": "registry identity checked; engineering fixtures do not establish real checkpoint lineage"}


def load_supplement(path, expected_sha256):
    _need(not path.is_symlink() and path.is_file(), "Supplemental evidence is unavailable.")
    with path.open("rb") as stream:
        snapshot = stream.read(64 * 1024 * 1024 + 1)
    _need(len(snapshot) <= 64 * 1024 * 1024 and sha256(snapshot).hexdigest() == expected_sha256,
          "Supplemental evidence differs from its approved digest.")
    data = _json(snapshot)
    _need(isinstance(data, dict) and set(data) <= {"ood", "label_quality", "spatial", "attribution", "interventions"},
          "Supplemental evidence has unsupported suites.")
    return data


def whole_patient_interval(groups, validate_draw, *, iterations, seed, min_groups,
                           min_class_groups, min_usable_fraction, confidence_level, labels):
    """Common independent-draw accounting for one statistic over matched observations."""
    clusters = _clusters(groups, labels)
    reasons = []
    if len(clusters) < min_groups:
        reasons.append("patient_support")
    if any(sum(any(labels[i] == cls for i in cluster) for cluster in clusters) < min_class_groups
           for cls in (0, 1)):
        reasons.append("class_patient_support")
    values = []
    if not reasons:
        rng = Random(seed)
        for _ in range(iterations):
            rows = [i for _ in clusters for i in clusters[rng.randrange(len(clusters))]]
            value = validate_draw(rows)
            if value is not None:
                values.append(value)
        if len(values) < max(2, iterations * min_usable_fraction):
            reasons.append("usable_draws")
    alpha = (1 - confidence_level) / 2
    return {
        "status": "insufficient_evidence" if reasons else "estimated", "reasons": reasons,
        "lower": None if reasons else _percentile(values, alpha),
        "upper": None if reasons else _percentile(values, 1-alpha),
        "usable_draws": len(values), "attempted_draws": 0 if "patient_support" in reasons or "class_patient_support" in reasons else iterations,
        "patients": len(clusters), "confidence_level": confidence_level,
    }


def macro_auc(run, policy):
    """Average AUROC across the full frozen label inventory, resampling groups jointly."""
    labels, scores = run["labels"], run["scores"]
    def statistic(rows):
        values = [summarize_binary([y[i] for i in rows], [scores[name][i] for i in rows])["auroc"]
                  for name, y in labels.items()]
        return sum(values) / len(values) if all(v is not None for v in values) else None

    # All labels must meet patient-level support using the same grouped rows.
    groups = run["groups"]
    eligible = all(all(sum(any(values[i] == state for i in patient) for patient in _clusters(groups, values))
                       >= policy["min_class_groups"] for state in (0, 1)) for values in labels.values())
    point = statistic(range(len(groups)))
    return dict(estimate=point, weighting="study_equal_within_label_label_equal",
                **(whole_patient_interval(groups, statistic, labels=next(iter(labels.values())), **policy)
                   if eligible else {"status": "insufficient_evidence", "reasons": ["class_patient_support"],
                                      "lower": None, "upper": None, "usable_draws": 0, "attempted_draws": 0}))


def supplemental_suites(run, supplement, transforms):
    """Return public aggregate rows without case keys or raw source paths."""
    cases = set(run["cases"])
    output = {}
    if "ood" in supplement:
        item = supplement["ood"]
        partition = item["partition"]
        _need(set(partition) == cases and set(partition.values()) <= {"id", "ood"},
              "OOD domain keys do not match frozen prediction cases.")
        label = item["label"]
        scores = run["predictions"]
        measured = summarize_ood(
            [scores[k][label] for k in run["cases"] if partition[k] == "id"],
            [scores[k][label] for k in run["cases"] if partition[k] == "ood"],
            score_direction=item["score_direction"], min_per_domain=item["min_per_domain"],
        )
        for domain, raw in measured.pop("score_distribution").items():
            measured[f"{domain}_score_quantiles"] = [_percentile(raw, q) for q in (0, .25, .5, .75, 1)] if raw else None
        output["ood"] = measured
    if "label_quality" in supplement:
        counts = {label: {"included": 0, "missing": 0, "uncertain": 0} for label in run["labels"]}
        quality = supplement["label_quality"]
        _need(set(quality) >= cases, "Reference review must account for all included cases.")
        for key, review in quality.items():
            _need(set(review) == set(counts), "Reference review label definitions differ from the protocol.")
            for label, state in review.items():
                if key in cases:
                    _need(state in ("negative", "positive") and int(state == "positive") == run["metadata"][key][2][label],
                          "Reference review does not match accepted immutable references.")
                    counts[label]["included"] += 1
                else:
                    _need(state in ("negative", "positive", "missing", "uncertain"),
                          "Unsupported reference quality state.")
                    exclusion = "unusable" if state in ("missing", "uncertain") else "known_in_excluded_case"
                    counts[label][state if exclusion == "unusable" else exclusion] = (
                        counts[label].get(state if exclusion == "unusable" else exclusion, 0) + 1
                    )
            if key not in cases:
                _need(any(v in ("missing", "uncertain") for v in review.values()),
                      "Excluded reference case has no supported reason.")
        output["reference_label_quality"] = {"status": "descriptive", "labels": counts,
            "excluded_cases": len(set(quality) - cases), "policy": "complete_binary_case; no imputation"}
    for dimension in ("spatial", "attribution"):
        if dimension not in supplement:
            continue
        adapter = supplement[dimension]
        if adapter is None:
            output[dimension] = {"status": "not_applicable"}
            continue
        _need(bool(adapter) and set(adapter) <= cases, "Spatial or attribution keys were not present in the frozen run.")
        measurements = []
        attribution_methods = set()
        for row in adapter.values():
            if dimension == "spatial":
                record = {}
                if "box_reference" in row or "box_prediction" in row:
                    record["box_iou"] = box_iou(row["box_reference"], row["box_prediction"])
                if "mask_reference" in row or "mask_prediction" in row:
                    record.update(summarize_mask_pair(row["mask_reference"], row["mask_prediction"],
                                                     frame_shape=row["frame_shape"], pixel_spacing=row["spacing"]))
                _need(bool(record), "Spatial row supplies neither boxes nor masks.")
            else:
                maps = [{tuple(record[:2]): record[2] for record in row[name]}
                        for name in ("reference", "repeat", "randomized")]
                _need(all(len(value) == len(row[name]) for name, value in zip(("reference", "repeat", "randomized"), maps)),
                      "Attribution contains duplicate pixel coordinates.")
                controls = summarize_attribution_controls(*maps, frame_shape=row["frame_shape"], provenance=row["provenance"])
                attribution_methods.add(controls["provenance"]["attribution_method"])
                record = summarize_attribution_roi(maps[0], row["roi"], frame_shape=row["frame_shape"])
                record.update({metric: controls[metric] for metric in ("repeat_cosine", "randomization_cosine")})
            measurements.append({k: v for k, v in record.items() if k != "status"})
        aggregate = {}
        names = ("box_iou", "dice", "iou", "hd95") if dimension == "spatial" else (
            "mass_in_roi", "top_pixel_fraction_in_roi", "repeat_cosine", "randomization_cosine")
        for name in names:
            values = [row[name] for row in measurements if row.get(name) is not None]
            aggregate[name] = {"estimate": sum(values) / len(values) if values else None,
                               "n_available": len(values), "n_supplied": len(measurements),
                               "status": "descriptive" if values else "insufficient_evidence"}
        output[dimension] = {"status": "descriptive", "metrics": aggregate,
                             **({"methods": sorted(attribution_methods)} if attribution_methods else {})}
    if "interventions" in supplement:
        output["otri"] = {}
        for transform, item in supplement["interventions"].items():
            _need(transform in transforms, "OTRI requires verified, keyed intervention predictions.")
            after = transforms[transform]
            output["otri"][transform] = summarize_pathology_intervention(
                run["predictions"], after, target=item["target"], direction=item["direction"],
                validity=item["validity"], min_pairs=item["min_pairs"],
            )
    return output
