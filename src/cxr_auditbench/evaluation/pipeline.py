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
from .benchmark import _image_source_identity
from .comparisons import summarize_external_gap, summarize_paired_shift, summarize_subgroups
from .diagnostics import summarize_logistic_calibration, summarize_uncertainty_error
from .external_uncertainty import bootstrap_external_auroc_gap
from .integrated import load_supplement, macro_auc, supplemental_suites, verify_registered_run, whole_patient_interval
from .readiness import (
    aggregate_domain_intervals, joint_multilabel_support, missing_reference_auc_bounds,
    patient_weighted_auc, selective_cluster_intervals,
)
from .replay_cache import verify_prediction_replay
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
    if "integration" in protocol:
        integration = protocol["integration"]
        _require(isinstance(integration, dict), "Integrated evaluation requires a frozen evidence contract.")
        required = {"registry_root", "registry_sha256", "manifest_sha256_by_role"}
        optional = {"supplement", "external_design", "replay_tolerance"}
        _require(required <= integration.keys() <= required | optional, "Unsupported integrated evaluation fields.")
        declared_name(integration["registry_root"], "registry root")
        digests = integration["manifest_sha256_by_role"]
        _require(isinstance(digests, dict) and "primary" in digests, "An independently obtained run digest is required.")
        roles = {"primary"}
        if external and protocol.get("reference_run") is not None and protocol.get("label_maps_reviewed") is True:
            roles.update({"reference", *("external:" + name for name in external)})
        roles.update("paired:" + name for name in transforms)
        roles.update("repeat:" + str(i) for i in range(len(repeats)))
        if "subgroup_metadata" in protocol:
            roles.add("subgroup_metadata")
        _require(set(digests) == roles and all(isinstance(v, str) and re.fullmatch("[a-f0-9]{64}", v)
                   for v in [integration["registry_sha256"], *digests.values()]), "Invalid independent artifact identities.")
        if "supplement" in integration:
            supplement = integration["supplement"]
            _require(isinstance(supplement, dict) and set(supplement) == {"path", "sha256"}
                     and isinstance(supplement["sha256"], str) and re.fullmatch("[a-f0-9]{64}", supplement["sha256"]),
                     "A supplemental file and its approved digest are required.")
            declared_name(supplement["path"], "supplemental path")
        if "external_design" in integration:
            design = integration["external_design"]
            _require(isinstance(design, dict) and set(design) == set(external)
                     and all(x in ("paired_clusters", "independent_clusters") for x in design.values())
                     and bootstrap["iterations"] >= 2000, "Require an explicit resampling design per site and at least 2,000 draws.")
        if "replay_tolerance" in integration:
            _require(len(repeats) >= 4 and finite_number(integration["replay_tolerance"], "replay tolerance") >= 0,
                     "Replay requires a reference and three repetitions with a nonnegative tolerance.")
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


def _load_run(directory, protocol, *, expected_sha256=None):
    directory = Path(directory)
    path = directory / "run-manifest.json"
    _require(path.is_file() and not path.is_symlink(), "A required completed engineering run is unavailable.")
    with path.open("rb") as stream:
        snapshot = stream.read(MAX_MANIFEST_BYTES + 1)
    _require(len(snapshot) <= MAX_MANIFEST_BYTES, "A run manifest exceeds its supported size.")
    digest = hashlib.sha256(snapshot).hexdigest()
    _require(expected_sha256 is None or digest == expected_sha256,
             "Run manifest differs from the independently approved snapshot.")
    manifest = _json(snapshot)
    _require(isinstance(manifest, dict), "Invalid engineering run manifest.")
    _identity(manifest)
    _require(manifest["task"]["primary_native_labels"] == protocol["labels"], "The run labels differ from the frozen analysis protocol.")
    probability_contract = manifest["model"].get("probabilities")
    if "probabilities" not in manifest["model"] and manifest["model"].get("registry_id") == "chexzero":
        probability_contract = True
    _require(type(probability_contract) is bool and probability_contract == protocol["probabilities"], "The run and analysis probability contracts differ.")
    images = _artifact(directory, manifest, "image-predictions.jsonl")
    study = _artifact(directory, manifest, "study-predictions.jsonl")
    predictions, metadata = _studies(study, manifest)
    source_identity = _image_source_identity(images, manifest, metadata, predictions) if expected_sha256 else None
    cases = sorted(predictions)
    return {
        "manifest": manifest, "manifest_sha256": digest,
        "predictions": predictions, "metadata": metadata, "cases": cases, "source_identity": source_identity,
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


def analyze_run(run_dir: Path, protocol_path: Path, output_dir: Path, *, approved_protocol_sha256=None) -> dict:
    """Manually analyze supplied completed runs; never invoke a model or image reader."""
    try:
        from ..reporting.audit_card import build_audit_card, write_audit_card

        protocol, snapshot = _read_protocol(protocol_path)
        _require(not Path(output_dir).exists() and not Path(output_dir).is_symlink(), "Analysis output already exists; choose a new directory.")
        base = Path(protocol_path).parent
        integration = protocol.get("integration")
        protocol_digest = hashlib.sha256(snapshot).hexdigest()
        if integration is not None or approved_protocol_sha256 is not None:
            _require(protocol_digest == approved_protocol_sha256,
                     "The analysis protocol differs from its independently approved SHA-256.")
        anchors = integration["manifest_sha256_by_role"] if integration else {}

        def load_role(directory, role):
            if not integration:
                return _load_run(directory, protocol)
            selected = _load_run(directory, protocol, expected_sha256=anchors[role])
            try:
                selected["eligibility"] = verify_registered_run(
                    _location(base, integration["registry_root"]), integration["registry_sha256"], selected,
                )
            except ValueError as exc:
                raise AnalysisError("The selected run failed approved registry validation.") from exc
            return selected

        run = load_role(run_dir, "primary")
        baseline = _baseline(run, protocol)
        metrics = {"schema_version": "offline-analysis-0.1.0", "status": "complete", "baseline": baseline, "uncertainty": {}, "selective_prediction": {}, "external_generalization": {}, "subgroup": {}, "paired": {}}
        evidence = []
        provenance = {"schema_version": "analysis-provenance-0.1.0", "protocol_sha256": hashlib.sha256(snapshot).hexdigest(), "input_manifests": [{"role": "primary", "sha256": run["manifest_sha256"]}], "metadata_sha256": None}
        if integration:
            provenance["integrated_evidence"] = {
                "registry_sha256": integration["registry_sha256"], "run_manifest_bindings": anchors,
                "primary_eligibility": run["eligibility"],
                "authentication_scope": "Digest assertions depend on independent acquisition and custody.",
            }
            metrics["macro_discrimination"] = macro_auc(run, protocol["bootstrap"])
            metrics["joint_reference_support"] = joint_multilabel_support(run["labels"], run["groups"])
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
            if integration:
                for metric in ("auroc", "average_precision"):
                    interval = uncertainty["intervals"][metric]
                    evidence.append(_entry(protocol, "discrimination", metric, label,
                                           interval["estimate"] if interval["status"] == "estimated" else None,
                                           len(labels), interval=interval))
                baseline[label]["patient_weighted_auroc_sensitivity"] = patient_weighted_auc(labels, scores, run["groups"])
                if "max_risk" in selective_policy or "min_coverage" in selective_policy:
                    bootstrap = protocol["bootstrap"]
                    selective["operating_point_intervals"] = selective_cluster_intervals(
                        labels, scores, distances, run["groups"], threshold=threshold,
                        max_risk=selective_policy.get("max_risk", {}).get(label),
                        min_coverage=selective_policy.get("min_coverage", {}).get(label),
                        min_studies=selective_policy["min_samples"], min_class_studies=selective_policy["min_class_count"],
                        iterations=bootstrap["iterations"], seed=bootstrap["seed"],
                        min_class_patients=bootstrap["min_class_groups"], min_usable_fraction=bootstrap["min_usable_fraction"],
                    )
                distance = distances
                def selective_draw(indices):
                    sample = summarize_selective_binary(
                        [labels[i] for i in indices], [scores[i] for i in indices],
                        [distance[i] for i in indices], decision_threshold=threshold,
                        min_samples=selective_policy["min_samples"], min_class_count=selective_policy["min_class_count"],
                    )
                    return sample["aurc"]
                selective["aurc_cluster_interval"] = whole_patient_interval(
                    run["groups"], selective_draw, labels=labels, **protocol["bootstrap"])
                if "uncertainty_error_discrimination" in selective:
                    item = selective["uncertainty_error_discrimination"]
                    evidence.append(_entry(protocol, "predictive_uncertainty", "error_auroc", label,
                                           item["auroc"], item["n"],
                                           rationale="Descriptive error ranking by distance to the declared decision threshold."))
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
            reference = load_role(_location(base, protocol["reference_run"]), "reference")
            _same_model(run, reference)
            reference_metrics = _baseline(reference, protocol)
            sites, external_inputs = {}, {}
            provenance["input_manifests"].append({"role": "reference", "sha256": reference["manifest_sha256"]})
            for name, directory in external_paths.items():
                site = load_role(_location(base, directory), "external:" + name)
                external_inputs[name] = site
                _same_model(reference, site)
                sites[name] = _baseline(site, protocol)
                provenance["input_manifests"].append({"role": "external:" + name, "sha256": site["manifest_sha256"]})
            for label in protocol["labels"]:
                result = summarize_external_gap(reference_metrics[label], {name: value[label] for name, value in sites.items()}, metric="auroc", higher_is_better=True, **protocol["support"])
                if integration and "external_design" in integration:
                    result["cluster_intervals"] = {}
                    for name, design in integration["external_design"].items():
                        external_run = external_inputs[name]
                        policy = protocol["bootstrap"]
                        def cohort(item):
                            return item["labels"][label], item["scores"][label], item["groups"]
                        result["cluster_intervals"][name] = bootstrap_external_auroc_gap(
                            cohort(reference), cohort(external_run), design=design, seed=policy["seed"],
                            iterations=policy["iterations"], min_class_patients=policy["min_class_groups"],
                            min_usable_fraction=policy["min_usable_fraction"],
                        )
                    design_values = set(integration["external_design"].values())
                    if len(design_values) == 1:
                        aggregate_inputs = {"@reference": cohort(reference)}
                        aggregate_inputs.update({name: cohort(site) for name, site in external_inputs.items()})
                        result["domain_aggregate_intervals"] = {
                            weighting: aggregate_domain_intervals(
                                aggregate_inputs, reference="@reference",
                                design="matched" if "paired_clusters" in design_values else "independent",
                                weighting=weighting, iterations=policy["iterations"], seed=policy["seed"],
                                min_class_patients=policy["min_class_groups"],
                                min_usable_fraction=policy["min_usable_fraction"],
                            ) for weighting in ("study","patient")
                        }
                    else:
                        result["domain_aggregate_intervals"] = {"status":"insufficient_evidence",
                            "reason":"mixed_dependence_requires_a_frozen_joint_sampling_design"}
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
            _require(not integration or metadata_hash == anchors["subgroup_metadata"],
                     "Subgroup metadata differs from its independently approved snapshot.")
            provenance["metadata_sha256"] = metadata_hash
            for label in protocol["labels"]:
                result = summarize_subgroups(run["labels"][label], run["scores"][label], masks, metric="auroc", higher_is_better=True, min_group_size=protocol["support"]["min_samples"], min_class_count=protocol["support"]["min_class_count"])
                if integration:
                    labels, scores = run["labels"][label], run["scores"][label]
                    cluster_policy = protocol["bootstrap"]
                    subgroup_policy = protocol["support"]
                    def subgroup_draw(indices, metric):
                        sample = summarize_subgroups(
                            [labels[i] for i in indices], [scores[i] for i in indices],
                            {name: [mask[i] for i in indices] for name, mask in masks.items()},
                            metric="auroc", higher_is_better=True, min_group_size=subgroup_policy["min_samples"],
                            min_class_count=subgroup_policy["min_class_count"],
                        )
                        return (sample["spr"] if metric == "spr" else min(group["q"] for group in sample["groups"].values())) if sample["status"] == "descriptive" else None
                    result["cluster_intervals"] = {
                        metric: whole_patient_interval(
                            run["groups"], lambda indices: subgroup_draw(indices, metric),
                            labels=labels, **cluster_policy,
                        ) for metric in ("spr", "worst_group_auroc")
                    }
                    result["worst_group_auroc"] = min(group["q"] for group in result["groups"].values()) if result["status"] == "descriptive" else None
                metrics["subgroup"][label] = result
                evidence.append(_entry(protocol, "subgroup", "spr", label, result["spr"], len(run["cases"])))
        else:
            metrics["subgroup"] = {"status": "insufficient_evidence", "reason": "prespecified_subgroup_metadata_not_supplied"}
            for label in protocol["labels"]:
                evidence.append(_entry(protocol, "subgroup", "spr", label, None, len(run["cases"]), rationale="Prespecified subgroup metadata was not supplied."))

        covered = set()
        intervention_predictions = {}
        for name, item in protocol.get("paired_runs", {}).items():
            dimension = "shortcuts_counterfactuals" if item["kind"] == "shortcuts" else "acquisition_robustness"
            covered.add(dimension)
            transformed = load_role(_location(base, item["run_dir"]), "paired:" + name)
            _same_model(run, transformed)
            _require(set(run["metadata"]) == set(transformed["metadata"]) and all(run["metadata"][case][0] == transformed["metadata"][case][0] and run["metadata"][case][2] == transformed["metadata"][case][2] for case in run["cases"]), "Paired runs must have identical case sets, grouping and references.")
            provenance["input_manifests"].append({"role": "paired:" + name, "sha256": transformed["manifest_sha256"]})
            if integration:
                _require(run["source_identity"] == transformed["source_identity"],
                         "Paired runs differ in original image identity, projection or reference.")
            if item["validated"]:
                intervention_predictions[name] = transformed["predictions"]
            metrics["paired"][name] = {}
            for label in protocol["labels"]:
                result = summarize_paired_shift(run["labels"][label], run["scores"][label], transformed["scores"][label], decision_threshold=protocol["selective"]["decision_thresholds"][label], metric=protocol["paired"]["metric"], higher_is_better=True, epsilon=protocol["paired"]["epsilon"], transformation_id=name, transformation_validated=item["validated"], preserves_target=item["preserves_target"], **protocol["support"])
                if integration and item["validated"] and item["preserves_target"]:
                    labels, before, after = run["labels"][label], run["scores"][label], transformed["scores"][label]
                    def shifted(indices):
                        y = [labels[i] for i in indices]
                        a = summarize_binary(y, [before[i] for i in indices])["auroc"]
                        b = summarize_binary(y, [after[i] for i in indices])["auroc"]
                        return a - b if a is not None and b is not None else None
                    result["paired_auroc_gap_interval"] = whole_patient_interval(
                        run["groups"], shifted, labels=labels, **protocol["bootstrap"])
                metrics["paired"][name][label] = result
                for metric in ("sri", "ccr"):
                    evidence.append(_entry(protocol, dimension, metric + "@" + name, label, result[metric], len(run["cases"]), rationale="Caller-declared paired intervention validity and target preservation; no causal shortcut claim."))
        for dimension in ("shortcuts_counterfactuals", "acquisition_robustness"):
            if dimension not in covered:
                for label in protocol["labels"]:
                    evidence.append(_entry(protocol, dimension, "paired_comparison", label, None, len(run["cases"]), rationale="No paired, target-preserving transformation run was supplied for this dimension."))

        repeats = [_location(base, directory) for directory in protocol.get("repeat_runs", [])]
        if repeats:
            first_repeat = load_role(repeats[0], "repeat:0")
            if integration:
                for ordinal, directory in enumerate(repeats[1:], 1):
                    load_role(directory, "repeat:" + str(ordinal))
            if integration and "replay_tolerance" in integration:
                repeated = verify_prediction_replay(repeats, expected_reference_sha256=anchors["repeat:0"],
                                                    tolerable_absolute_drift=integration["replay_tolerance"])
            else:
                repeated = compare_engineering_runs(repeats)
            if integration:
                _require(all(anchors["repeat:" + str(m["run_index"])] == m["manifest_sha256"]
                             for m in repeated["runtime_manifest"]), "Replay manifest changed during verification.")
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

        if integration:
            supplemental = integration.get("supplement")
            if supplemental:
                data = load_supplement(_location(base, supplemental["path"]), supplemental["sha256"])
                metrics["task_specific"] = supplemental_suites(run, data, intervention_predictions)
                provenance["integrated_evidence"]["supplement_sha256"] = supplemental["sha256"]
                if "reference_label_quality" in metrics["task_specific"]:
                    exclusions = metrics["task_specific"]["reference_label_quality"]["excluded_cases"]
                    metrics["missing_reference_sensitivity"] = {
                        label: missing_reference_auc_bounds(run["labels"][label], run["scores"][label],
                                                           unscored_studies=exclusions)
                        for label in protocol["labels"]
                    }
            else:
                metrics["task_specific"] = {}
            for dimension, names in {
                "ood": ("auroc_ood", "auprc_ood_ap", "fpr_at_95_tpr"),
                "reference_label_quality": ("excluded_cases",),
                "spatial": ("box_iou", "dice", "iou", "hd95"),
                "attribution": ("mass_in_roi", "repeat_cosine", "randomization_cosine"),
                "otri": ("otri",),
            }.items():
                record = metrics["task_specific"].get(dimension, {"status": "insufficient_evidence"})
                for metric in names:
                    row = record.get("metrics", {}).get(metric, {})
                    estimate = row.get("estimate", record.get(metric))
                    if dimension == "otri" and record.get("status") != "insufficient_evidence":
                        for intervention, value in record.items():
                            evidence.append(_entry(protocol, dimension, metric + "@" + intervention, "all",
                                                   value["otri"], value["n_valid"]))
                        continue
                    item = _entry(protocol, dimension, metric, "all", estimate,
                                  row.get("n_available", len(run["cases"])))
                    item["applicable"] = record.get("status") != "not_applicable"
                    evidence.append(item)
            evidence.append(_entry(protocol, "computational_efficiency", "runtime_seconds", "all",
                                   run["manifest"]["runtime_seconds"], len(run["cases"])))
            metrics["computational_efficiency"] = {
                "runtime_seconds": run["manifest"]["runtime_seconds"],
                "telemetry": run["manifest"].get("resource_usage"),
                "semantics": "wall-clock inference runner and available process telemetry",
            }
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
