"""Explicit offline analysis orchestration; preparation never reads predictions."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import re

import yaml

from ..registry import StrictSafeLoader
from ._validation import declared_name, explicit_boolean, finite_number, positive_integer
from .classification import MAX_CALIBRATION_BINS, summarize_binary
from .comparisons import summarize_external_gap, summarize_paired_shift, summarize_subgroups
from .diagnostics import summarize_logistic_calibration, summarize_uncertainty_error
from .reproducibility import MAX_MANIFEST_BYTES, _artifact, _identity, _json, _studies, compare_engineering_runs
from .selective_prediction import summarize_selective_binary
from .uncertainty import bootstrap_binary


MAX_PROTOCOL_BYTES = 256 * 1024
MAX_METADATA_BYTES = 64 * 1024 * 1024
PUBLIC_NAME = re.compile(r"^[A-Za-z][A-Za-z0-9_-]*$")
DIMENSIONS = (
    "external_generalization", "calibration", "selective_prediction",
    "shortcuts_counterfactuals", "subgroup", "acquisition_robustness",
    "reproducibility",
)


class AnalysisError(ValueError):
    """Sanitized offline analysis failure without input observation identifiers."""


def _require(condition, message):
    if not condition:
        raise AnalysisError(message)


def _public(value):
    return isinstance(value, str) and PUBLIC_NAME.fullmatch(value) is not None


def _read_protocol(path):
    try:
        with Path(path).open("rb") as stream:
            snapshot = stream.read(MAX_PROTOCOL_BYTES + 1)
        _require(len(snapshot) <= MAX_PROTOCOL_BYTES, "The analysis protocol exceeds its supported size.")
        protocol = yaml.load(snapshot.decode("utf-8"), Loader=StrictSafeLoader)
        _validate_protocol(protocol)
        return protocol, snapshot
    except AnalysisError:
        raise
    except (OSError, ValueError, TypeError, RuntimeError, RecursionError, yaml.YAMLError):
        raise AnalysisError("Unable to read a valid frozen analysis protocol.") from None


def _validate_protocol(protocol):
    _require(isinstance(protocol, dict), "An analysis protocol must contain an object.")
    _require(
        protocol.get("schema_version") == "analysis-protocol-0.1.0"
        and protocol.get("status") == "frozen" and protocol.get("purpose") == "development_engineering"
        and protocol.get("independent_external_claim") is False,
        "Only a frozen development-engineering analysis protocol is accepted.",
    )
    declared_name(protocol.get("benchmark_version"), "benchmark_version")
    labels = protocol.get("labels")
    _require(isinstance(labels, list) and labels and all(isinstance(label, str) and label.strip() and "." not in label for label in labels) and len(set(labels)) == len(labels), "Explicit unique native labels are required.")
    explicit_boolean(protocol.get("probabilities"), "probabilities")
    for section in ("calibration", "bootstrap", "selective", "support", "paired", "decision_rules"):
        _require(isinstance(protocol.get(section), dict), "A required analysis contract is missing.")
    bins = protocol["calibration"].get("bins")
    _require(type(bins) is int and 1 <= bins <= MAX_CALIBRATION_BINS, "Explicit supported calibration bins are required.")
    bootstrap = protocol["bootstrap"]
    required_bootstrap = {"iterations", "seed", "confidence_level", "min_groups", "min_class_groups", "min_usable_fraction"}
    _require(set(bootstrap) == required_bootstrap, "The bootstrap contract must declare all supported settings exactly.")
    positive_integer(bootstrap["iterations"], "iterations", minimum=2)
    _require(bootstrap["iterations"] <= 100_000, "The bootstrap iteration count exceeds the software bound.")
    _require(type(bootstrap["seed"]) is int and 0 <= bootstrap["seed"] < 2**64, "An explicit supported bootstrap seed is required.")
    _require(finite_number(bootstrap["confidence_level"], "confidence_level") == 0.95, "This evidence interface requires 95 percent confidence intervals.")
    positive_integer(bootstrap["min_groups"], "min_groups", minimum=2)
    positive_integer(bootstrap["min_class_groups"], "min_class_groups")
    _require(0 < finite_number(bootstrap["min_usable_fraction"], "min_usable_fraction") <= 1, "Invalid usable-bootstrap fraction.")
    selective = protocol["selective"]
    _require(selective.get("confidence") == "distance_from_decision_threshold", "An explicit supported confidence construction is required.")
    thresholds = selective.get("decision_thresholds")
    _require(isinstance(thresholds, dict) and set(thresholds) == set(labels), "One decision threshold per native label is required.")
    for value in thresholds.values():
        finite_number(value, "decision threshold")
    for field in ("max_risk", "min_coverage"):
        if field in selective:
            values = selective[field]
            _require(isinstance(values, dict) and set(values) == set(labels), "One operating point per label is required.")
            for value in values.values():
                number = finite_number(value, field)
                _require(0 <= number <= 1 and (field != "min_coverage" or number > 0), "Operating point outside the supported range.")
    for section in (selective, protocol["support"]):
        positive_integer(section.get("min_samples"), "min_samples", minimum=2)
        positive_integer(section.get("min_class_count"), "min_class_count")
    paired = protocol["paired"]
    _require(paired.get("metric") in ("auroc", "average_precision"), "The paired quality metric must be AUROC or AP.")
    _require(finite_number(paired.get("epsilon"), "epsilon") > 0, "A positive paired-comparison epsilon is required.")
    metadata = protocol.get("subgroup_metadata")
    if metadata is not None:
        _require(isinstance(metadata, dict), "Invalid subgroup metadata contract.")
        declared_name(metadata.get("path"), "subgroup metadata path")
        allowed = metadata.get("allowed_values")
        _require(isinstance(allowed, dict) and bool(allowed), "Subgroup allowed values must be prespecified.")
        for field, values in allowed.items():
            _require(_public(field) and isinstance(values, list) and values, "Invalid public subgroup field or allowed values.")
            _require(all(type(value) in (str, int, bool) and (not isinstance(value, str) or value.strip()) for value in values), "Subgroup allowed values must be explicit public scalars.")
            tokens = [json.dumps(value, sort_keys=True) for value in values]
            _require(len(set(tokens)) == len(tokens), "Subgroup allowed values must be unique.")
    external = protocol.get("external_runs", {})
    _require(isinstance(external, dict), "external_runs must map public site names to run directories.")
    for name, directory in external.items():
        _require(_public(name), "Invalid public external site name.")
        declared_name(directory, "external run directory")
    if protocol.get("reference_run") is not None:
        declared_name(protocol["reference_run"], "reference run directory")
    if "label_maps_reviewed" in protocol:
        explicit_boolean(protocol["label_maps_reviewed"], "label_maps_reviewed")
    transforms = protocol.get("paired_runs", {})
    _require(isinstance(transforms, dict), "paired_runs must map public transformation names to contracts.")
    for name, item in transforms.items():
        _require(_public(name) and isinstance(item, dict), "Invalid public transformation contract.")
        declared_name(item.get("run_dir"), "paired run directory")
        _require(item.get("kind") in ("acquisition_robustness", "shortcuts"), "Unsupported transformation kind.")
        explicit_boolean(item.get("validated"), "validated")
        explicit_boolean(item.get("preserves_target"), "preserves_target")
    repeats = protocol.get("repeat_runs", [])
    _require(isinstance(repeats, list) and (not repeats or len(repeats) >= 2), "repeat_runs must be empty or declare at least two run directories.")
    for directory in repeats:
        declared_name(directory, "repeat run directory")
    _require(len(set(repeats)) == len(repeats), "Repeat run declarations must be distinct.")
    for key, rule in protocol["decision_rules"].items():
        _require(isinstance(key, str) and len(key.split(".")) == 3, "Decision-rule keys must be dimension.metric.label.")
        dimension, metric, label = key.split(".")
        _require(dimension in DIMENSIONS and metric and (label in labels or (dimension == "reproducibility" and label == "all")) and isinstance(rule, dict), "A decision rule targets an unsupported evidence entry.")
        supported = {
            "external_generalization": {"egg", "wsp"},
            "calibration": {"brier", "ece"}, "selective_prediction": {"aurc"}, "subgroup": {"spr"},
            "shortcuts_counterfactuals": {"paired_comparison"}, "acquisition_robustness": {"paired_comparison"},
            "reproducibility": {"rpd_median_absolute_drift", "p95_absolute_drift", "max_absolute_drift"},
        }
        for transform, item in transforms.items():
            target = "shortcuts_counterfactuals" if item["kind"] == "shortcuts" else "acquisition_robustness"
            supported[target].update({"sri@" + transform, "ccr@" + transform})
        _require(metric in supported[dimension], "A decision rule targets an unknown metric or transformation.")
        _require(set(rule) == {"direction", "pass", "warn", "use_confidence_bound"}, "Decision rules require direction, pass, warn and confidence-bound declaration.")
        _require(rule["direction"] in ("higher_is_better", "lower_is_better"), "Invalid decision-rule direction.")
        passing, warning = finite_number(rule["pass"], "pass threshold"), finite_number(rule["warn"], "warn threshold")
        explicit_boolean(rule["use_confidence_bound"], "use_confidence_bound")
        _require(passing >= warning if rule["direction"] == "higher_is_better" else passing <= warning, "Decision-rule thresholds have inconsistent ordering.")
    # Reject unsupported YAML objects, nonfinite nested metadata and aliases with cycles.
    json.dumps(protocol, allow_nan=False)


def _write(path, value):
    with path.open("xb") as stream:
        stream.write((json.dumps(value, ensure_ascii=True, allow_nan=False, indent=2) + "\n").encode())


def _new_directory(path):
    destination = Path(path)
    _require(not destination.exists() and not destination.is_symlink(), "Analysis output already exists; choose a new directory.")
    destination.mkdir(parents=True, exist_ok=False)
    return destination


def prepare_analysis(protocol_path: Path, destination: Path) -> dict:
    """Validate/copy only protocol metadata; never inspect optional input paths."""
    try:
        protocol, snapshot = _read_protocol(protocol_path)
        plan = {
            "schema_version": "analysis-plan-0.1.0", "status": "prepared_not_executed",
            "protocol_sha256": hashlib.sha256(snapshot).hexdigest(), "labels": protocol["labels"],
            "dimensions": list(DIMENSIONS), "prediction_files_read": False,
            "optional_inputs_declared": {
                "subgroup_metadata": protocol.get("subgroup_metadata") is not None,
                "external_runs": bool(protocol.get("external_runs")), "paired_runs": bool(protocol.get("paired_runs")),
                "repeat_runs": bool(protocol.get("repeat_runs")),
            },
            "claim_scope": "Prepared software analysis plan only; no model, dataset or prediction analysis was executed.",
        }
        output = _new_directory(destination)
        with (output / "protocol.yaml").open("xb") as stream:
            stream.write(snapshot)
        _write(output / "analysis-plan.json", plan)
        return plan
    except AnalysisError:
        raise
    except (OSError, ValueError, TypeError, RuntimeError, RecursionError):
        raise AnalysisError("Unable to prepare a new metadata-only analysis plan.") from None


def _location(base, value):
    path = Path(value)
    return path if path.is_absolute() else base / path


def _load_run(directory, protocol):
    directory = Path(directory)
    path = directory / "run-manifest.json"
    _require(path.is_file() and not path.is_symlink(), "A required completed engineering run is unavailable.")
    with path.open("rb") as stream:
        snapshot = stream.read(MAX_MANIFEST_BYTES + 1)
    _require(len(snapshot) <= MAX_MANIFEST_BYTES, "A run manifest exceeds its supported size.")
    manifest = _json(snapshot)
    _require(isinstance(manifest, dict), "Invalid engineering run manifest.")
    _identity(manifest)
    _require(manifest["task"]["primary_native_labels"] == protocol["labels"], "The run labels differ from the frozen analysis protocol.")
    probability_contract = manifest["model"].get("probabilities")
    if "probabilities" not in manifest["model"] and manifest["model"].get("registry_id") == "chexzero":
        probability_contract = True
    _require(type(probability_contract) is bool and probability_contract == protocol["probabilities"], "The run and analysis probability contracts differ.")
    _artifact(directory, manifest, "image-predictions.jsonl")
    study = _artifact(directory, manifest, "study-predictions.jsonl")
    predictions, metadata = _studies(study, manifest)
    cases = sorted(predictions)
    return {
        "manifest": manifest, "manifest_sha256": hashlib.sha256(snapshot).hexdigest(),
        "predictions": predictions, "metadata": metadata, "cases": cases,
        "groups": [metadata[case][0] for case in cases],
        "labels": {label: [metadata[case][2][label] for case in cases] for label in protocol["labels"]},
        "scores": {label: [predictions[case][label] for case in cases] for label in protocol["labels"]},
    }


def _same_model(first, second):
    for name in ("registry_id", "checkpoint_sha256", "source_commit", "source_hashes"):
        _require(first["manifest"]["model"].get(name) == second["manifest"]["model"].get(name), "Comparison runs have different model identities.")
    _require(first["manifest"]["preprocessing"] == second["manifest"]["preprocessing"], "Comparison runs have different preprocessing.")


def _baseline(run, protocol):
    return {label: summarize_binary(run["labels"][label], run["scores"][label], probabilities=protocol["probabilities"], bins=protocol["calibration"]["bins"]) for label in protocol["labels"]}


def _metadata(path, allowed, cases):
    _require(path.is_file() and not path.is_symlink(), "Declared subgroup metadata is unavailable.")
    with path.open("rb") as stream:
        snapshot = stream.read(MAX_METADATA_BYTES + 1)
    _require(len(snapshot) <= MAX_METADATA_BYTES, "Subgroup metadata exceeds its supported size.")
    rows = {}
    for line in snapshot.splitlines():
        row = _json(line)
        _require(isinstance(row, dict) and isinstance(row.get("case_id"), str) and row["case_id"] and row["case_id"] not in rows and isinstance(row.get("groups"), dict), "Subgroup metadata contains missing or duplicate observation keys.")
        rows[row["case_id"]] = row["groups"]
    _require(set(rows) == set(cases), "Subgroup metadata does not match the study cohort.")
    masks = {}
    for field, permitted in allowed.items():
        tokens = [json.dumps(value, sort_keys=True) for value in permitted]
        observed = []
        for case in cases:
            value = rows[case].get(field)
            _require(type(value) in (str, int, bool), "Subgroup metadata includes an unauthorized or missing category.")
            token = json.dumps(value, sort_keys=True)
            _require(token in tokens, "Subgroup metadata includes an unauthorized or missing category.")
            observed.append(token)
        for value, token in zip(permitted, tokens):
            masks[field + "=" + json.dumps(value, ensure_ascii=True)] = [item == token for item in observed]
    return masks, hashlib.sha256(snapshot).hexdigest()


def _entry(protocol, dimension, metric, label, estimate, n, *, interval=None, rationale=None):
    interval = interval or {}
    return {
        "dimension": dimension, "metric": metric, "label": label, "estimate": estimate,
        "lower_95_ci": interval.get("lower"), "upper_95_ci": interval.get("upper"), "n": n,
        "artifacts": ["metrics.json", "protocol.yaml", "provenance.json"],
        "rule": protocol["decision_rules"].get(".".join((dimension, metric, label))),
        "applicable": True,
        "rationale": rationale or "Descriptive development-engineering evidence; a prespecified rule and sufficient support are required for an audit state.",
    }


def analyze_run(run_dir: Path, protocol_path: Path, output_dir: Path) -> dict:
    """Manually analyze supplied completed runs; never invoke a model or image reader."""
    try:
        from ..reporting.audit_card import build_audit_card, write_audit_card

        protocol, snapshot = _read_protocol(protocol_path)
        _require(not Path(output_dir).exists() and not Path(output_dir).is_symlink(), "Analysis output already exists; choose a new directory.")
        base = Path(protocol_path).parent
        run = _load_run(run_dir, protocol)
        baseline = _baseline(run, protocol)
        metrics = {"schema_version": "offline-analysis-0.1.0", "status": "complete", "baseline": baseline, "uncertainty": {}, "selective_prediction": {}, "external_generalization": {}, "subgroup": {}, "paired": {}}
        evidence = []
        provenance = {"schema_version": "analysis-provenance-0.1.0", "protocol_sha256": hashlib.sha256(snapshot).hexdigest(), "input_manifests": [{"role": "primary", "sha256": run["manifest_sha256"]}], "metadata_sha256": None}
        for label in protocol["labels"]:
            labels, scores = run["labels"][label], run["scores"][label]
            uncertainty = bootstrap_binary(labels, scores, run["groups"], probabilities=protocol["probabilities"], bins=protocol["calibration"]["bins"], **protocol["bootstrap"])
            metrics["uncertainty"][label] = uncertainty
            threshold = protocol["selective"]["decision_thresholds"][label]
            selective_policy = protocol["selective"]
            distances = [abs(score - threshold) for score in scores]
            selective = summarize_selective_binary(
                labels, scores, distances, decision_threshold=threshold,
                min_samples=selective_policy["min_samples"], min_class_count=selective_policy["min_class_count"],
                max_risk=selective_policy.get("max_risk", {}).get(label),
                min_coverage=selective_policy.get("min_coverage", {}).get(label),
            )
            if labels:
                selective["uncertainty_error_discrimination"] = summarize_uncertainty_error(
                    labels, scores, [-distance for distance in distances], decision_threshold=threshold,
                )
            if protocol["probabilities"]:
                baseline[label]["logistic_calibration"] = summarize_logistic_calibration(
                    labels, scores, min_class_count=protocol["support"]["min_class_count"],
                )
            metrics["selective_prediction"][label] = selective
            for metric in ("brier", "ece"):
                dimension = "calibration" if metric in ("brier", "ece") else "external_generalization"
                interval = uncertainty["intervals"][metric]
                support = protocol["support"]
                supported = len(labels) >= support["min_samples"] and min(sum(labels), len(labels) - sum(labels)) >= support["min_class_count"]
                supported_estimate = baseline[label][metric] if interval["status"] == "estimated" and supported else None
                evidence.append(_entry(protocol, dimension, metric, label, supported_estimate, len(labels), interval=interval, rationale="Baseline on the supplied development cohort; this does not establish external eligibility. Insufficient declared bootstrap support suppresses an audit estimate."))
            evidence.append(_entry(protocol, "selective_prediction", "aurc", label, selective["aurc"], len(labels)))

        external_paths = protocol.get("external_runs", {})
        external_ready = bool(external_paths) and protocol.get("reference_run") is not None and protocol.get("label_maps_reviewed") is True
        if external_ready:
            reference = _load_run(_location(base, protocol["reference_run"]), protocol)
            _same_model(run, reference)
            reference_metrics = _baseline(reference, protocol)
            sites = {}
            provenance["input_manifests"].append({"role": "reference", "sha256": reference["manifest_sha256"]})
            for name, directory in external_paths.items():
                site = _load_run(_location(base, directory), protocol)
                _same_model(reference, site)
                sites[name] = _baseline(site, protocol)
                provenance["input_manifests"].append({"role": "external:" + name, "sha256": site["manifest_sha256"]})
            for label in protocol["labels"]:
                result = summarize_external_gap(reference_metrics[label], {name: value[label] for name, value in sites.items()}, metric="auroc", higher_is_better=True, **protocol["support"])
                metrics["external_generalization"][label] = result
                gaps = [item["egg"] for item in result["sites"].values() if item["egg"] is not None]
                complete = result["status"] == "descriptive"
                for metric, value in (("egg", max(gaps) if complete else None), ("wsp", result["wsp"])):
                    evidence.append(_entry(protocol, "external_generalization", metric, label, value, reference_metrics[label]["n"], rationale="EGG reports the largest declared site gap; WSP reports the lowest site quality. Label-map review is declared; independent external validity is not established."))
        else:
            metrics["external_generalization"] = {"status": "insufficient_evidence", "reason": "reference_external_runs_and_reviewed_label_maps_required"}
            for label in protocol["labels"]:
                for metric in ("egg", "wsp"):
                    evidence.append(_entry(protocol, "external_generalization", metric, label, None, len(run["cases"]), rationale="Optional reference/external inputs or label-map review were not supplied."))

        metadata = protocol.get("subgroup_metadata")
        if metadata is not None:
            masks, metadata_hash = _metadata(_location(base, metadata["path"]), metadata["allowed_values"], run["cases"])
            provenance["metadata_sha256"] = metadata_hash
            for label in protocol["labels"]:
                result = summarize_subgroups(run["labels"][label], run["scores"][label], masks, metric="auroc", higher_is_better=True, min_group_size=protocol["support"]["min_samples"], min_class_count=protocol["support"]["min_class_count"])
                metrics["subgroup"][label] = result
                evidence.append(_entry(protocol, "subgroup", "spr", label, result["spr"], len(run["cases"])))
        else:
            metrics["subgroup"] = {"status": "insufficient_evidence", "reason": "prespecified_subgroup_metadata_not_supplied"}
            for label in protocol["labels"]:
                evidence.append(_entry(protocol, "subgroup", "spr", label, None, len(run["cases"]), rationale="Prespecified subgroup metadata was not supplied."))

        covered = set()
        for name, item in protocol.get("paired_runs", {}).items():
            dimension = "shortcuts_counterfactuals" if item["kind"] == "shortcuts" else "acquisition_robustness"
            covered.add(dimension)
            transformed = _load_run(_location(base, item["run_dir"]), protocol)
            _same_model(run, transformed)
            _require(set(run["metadata"]) == set(transformed["metadata"]) and all(run["metadata"][case][0] == transformed["metadata"][case][0] and run["metadata"][case][2] == transformed["metadata"][case][2] for case in run["cases"]), "Paired runs must have identical case sets, grouping and references.")
            provenance["input_manifests"].append({"role": "paired:" + name, "sha256": transformed["manifest_sha256"]})
            metrics["paired"][name] = {}
            for label in protocol["labels"]:
                result = summarize_paired_shift(run["labels"][label], run["scores"][label], transformed["scores"][label], decision_threshold=protocol["selective"]["decision_thresholds"][label], metric=protocol["paired"]["metric"], higher_is_better=True, epsilon=protocol["paired"]["epsilon"], transformation_id=name, transformation_validated=item["validated"], preserves_target=item["preserves_target"], **protocol["support"])
                metrics["paired"][name][label] = result
                for metric in ("sri", "ccr"):
                    evidence.append(_entry(protocol, dimension, metric + "@" + name, label, result[metric], len(run["cases"]), rationale="Caller-declared paired intervention validity and target preservation; no causal shortcut claim."))
        for dimension in ("shortcuts_counterfactuals", "acquisition_robustness"):
            if dimension not in covered:
                for label in protocol["labels"]:
                    evidence.append(_entry(protocol, dimension, "paired_comparison", label, None, len(run["cases"]), rationale="No paired, target-preserving transformation run was supplied for this dimension."))

        repeats = [_location(base, directory) for directory in protocol.get("repeat_runs", [])]
        if repeats:
            repeated = compare_engineering_runs(repeats)
            first_repeat = _load_run(repeats[0], protocol)
            _same_model(run, first_repeat)
            _require(repeated["runtime_manifest"][0]["manifest_sha256"] == first_repeat["manifest_sha256"], "A repeat manifest changed during analysis.")
            metrics["reproducibility"] = repeated
            for manifest in repeated["runtime_manifest"]:
                provenance["input_manifests"].append({"role": "repeat:" + str(manifest["run_index"]), "sha256": manifest["manifest_sha256"]})
            for metric in ("rpd_median_absolute_drift", "p95_absolute_drift", "max_absolute_drift"):
                value = repeated["aggregate"][metric]
                rationale = (
                    "Median absolute score drift pooled across study-label pairs and all declared repeats against the first run."
                    if metric == "rpd_median_absolute_drift"
                    else ("95th percentile" if metric == "p95_absolute_drift" else "Maximum")
                    + " absolute score drift across study-label pairs and all declared repeats against the first run."
                )
                evidence.append(_entry(protocol, "reproducibility", metric, "all", value, repeated["n_studies"], rationale=rationale + " No uncertainty interval was estimated."))
        else:
            metrics["reproducibility"] = {"status": "insufficient_evidence", "reason": "completed_repeat_runs_not_supplied_or_unavailable"}
            for metric in ("rpd_median_absolute_drift", "p95_absolute_drift", "max_absolute_drift"):
                evidence.append(_entry(protocol, "reproducibility", metric, "all", None, len(run["cases"]), rationale="At least two available completed controlled-repeat runs were not supplied."))

        meta = {"model_id": run["manifest"]["model"]["registry_id"], "dataset_id": run["manifest"]["dataset"]["registry_id"], "benchmark_version": protocol["benchmark_version"], "protocol_sha256": provenance["protocol_sha256"], "claim_scope": "Development-engineering analysis of supplied prediction artifacts; no clinical safety, fairness or independent external-validity conclusion."}
        card = build_audit_card(meta, evidence)
        output = _new_directory(output_dir)
        with (output / "protocol.yaml").open("xb") as stream:
            stream.write(snapshot)
        _write(output / "metrics.json", metrics)
        _write(output / "evidence.json", evidence)
        _write(output / "provenance.json", provenance)
        write_audit_card(card, output / "card", artifact_sources={name: output / name for name in ("metrics.json", "protocol.yaml", "provenance.json")})
        summary = {"schema_version": "offline-analysis-result-0.1.0", "status": "complete", "protocol_sha256": provenance["protocol_sha256"], "n_studies": len(run["cases"]), "n_labels": len(protocol["labels"]), "evidence_entries": len(evidence), "artifacts": ["metrics.json", "evidence.json", "provenance.json", "protocol.yaml", "card"], "claim_scope": meta["claim_scope"]}
        _write(output / "analysis-result.json", summary)
        return summary
    except AnalysisError:
        raise
    except ImportError:
        raise AnalysisError("The required audit-card implementation is unavailable; no completed analysis can be produced.") from None
    except (OSError, ValueError, TypeError, RuntimeError, KeyError, RecursionError, OverflowError):
        raise AnalysisError("Offline analysis failed; no completed analysis result is available.") from None
