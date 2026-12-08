"""Keyed, offline primary comparisons between two completed model runs."""

from __future__ import annotations

import hashlib
import json
from math import fsum, isfinite
import os
from pathlib import Path
import re
import tempfile

import yaml

from .reproducibility import (
    MAX_MANIFEST_BYTES,
    ReproducibilityError,
    _artifact,
    _identity,
    _json,
    _required,
    _studies,
    _text,
)
from .uncertainty import bootstrap_paired_macro_auroc
from ..registry import StrictSafeLoader


class BenchmarkComparisonError(ValueError):
    """Invalid paired evidence, with observation keys omitted from messages."""


SHA256 = re.compile(r"^[a-f0-9]{64}$")
MODEL_FIELDS = {"registry_id", "checkpoint_sha256"}
DATASET_FIELDS = {"registry_id", "variant", "split", "source", "label_map_sha256", "selection_rule_sha256"}
BOOTSTRAP_FIELDS = {
    "iterations", "seed", "confidence_level", "min_groups",
    "min_class_groups", "min_usable_fraction",
}


def _read_protocol(path: Path, approved_sha256: str) -> tuple[dict, bytes]:
    _required(isinstance(approved_sha256, str) and SHA256.fullmatch(approved_sha256), "An approved protocol SHA-256 is required.")
    try:
        snapshot = Path(path).read_bytes()
        _required(hashlib.sha256(snapshot).hexdigest() == approved_sha256.lower(), "The frozen comparison protocol differs from its approved SHA-256.")
        protocol = yaml.load(snapshot.decode("utf-8"), Loader=StrictSafeLoader)
    except ReproducibilityError:
        raise
    except (OSError, UnicodeError, ValueError, TypeError, yaml.YAMLError):
        raise BenchmarkComparisonError("Unable to read the frozen comparison protocol.") from None
    _required(isinstance(protocol, dict), "The comparison protocol must contain a mapping.")
    required_fields = {
        "schema_version", "status", "purpose", "independent_external_claim",
        "models", "dataset", "labels", "bootstrap", "equivalence_margin",
        "equivalence_margin_justification",
    }
    _required(
        required_fields.issubset(protocol)
        and set(protocol).issubset(required_fields | {"preparation_notes"}),
        "The comparison protocol fields do not match the frozen schema.",
    )
    _required(
        protocol.get("schema_version") == "benchmark-comparison-protocol-0.1.0"
        and protocol.get("status") == "frozen"
        and protocol.get("purpose") == "development_engineering"
        and protocol.get("independent_external_claim") is False,
        "Only a frozen development-engineering comparison protocol is accepted.",
    )
    models = protocol.get("models")
    _required(isinstance(models, dict) and set(models) == {"a", "b"}, "Declare exactly two model artifacts.")
    for model in models.values():
        _required(
            isinstance(model, dict) and set(model) == MODEL_FIELDS
            and isinstance(model.get("registry_id"), str) and model["registry_id"]
            and isinstance(model.get("checkpoint_sha256"), str) and SHA256.fullmatch(model["checkpoint_sha256"]),
            "Each model needs a fixed registry ID and checkpoint SHA-256.",
        )
    _required(models["a"]["registry_id"] != models["b"]["registry_id"], "The paired comparison requires two distinct model IDs.")
    dataset = protocol.get("dataset")
    _required(
        isinstance(dataset, dict) and set(dataset) == DATASET_FIELDS
        and all(isinstance(dataset.get(field), str) and dataset[field].strip() for field in DATASET_FIELDS),
        "Freeze the shared dataset release, split, source and reviewed label-map fingerprint.",
    )
    _required(
        SHA256.fullmatch(dataset["label_map_sha256"])
        and SHA256.fullmatch(dataset["selection_rule_sha256"]),
        "The reviewed label map and frozen cohort-selection rule require SHA-256 fingerprints.",
    )
    labels = protocol.get("labels")
    _required(
        isinstance(labels, list) and bool(labels)
        and all(isinstance(label, str) and label.strip() for label in labels)
        and len(set(labels)) == len(labels),
        "Declare a unique ordered primary label set.",
    )
    bootstrap = protocol.get("bootstrap")
    _required(isinstance(bootstrap, dict) and set(bootstrap) == BOOTSTRAP_FIELDS, "Freeze every paired-bootstrap setting.")
    _required(type(bootstrap["iterations"]) is int and 2000 <= bootstrap["iterations"] <= 100000, "Primary analysis requires at least 2,000 bootstrap draws.")
    _required(type(bootstrap["seed"]) is int and 0 <= bootstrap["seed"] < 2**64, "Freeze a supported bootstrap seed.")
    _required(bootstrap["confidence_level"] == 0.95, "The primary comparison requires 95 percent confidence intervals.")
    _required(type(bootstrap["min_groups"]) is int and bootstrap["min_groups"] >= 2, "Declare a minimum patient-cluster count.")
    _required(type(bootstrap["min_class_groups"]) is int and bootstrap["min_class_groups"] >= 1, "Declare a minimum class-support count.")
    _required(
        type(bootstrap["min_usable_fraction"]) in (int, float)
        and isfinite(bootstrap["min_usable_fraction"])
        and 0 < bootstrap["min_usable_fraction"] <= 1,
        "Declare a finite usable-bootstrap fraction.",
    )
    margin = protocol.get("equivalence_margin")
    justification = protocol.get("equivalence_margin_justification")
    _required(
        margin is None or (
            type(margin) in (int, float) and isfinite(margin) and margin > 0
            and isinstance(justification, str) and bool(justification.strip())
        ),
        "An equivalence margin requires a finite positive value and scientific justification.",
    )
    _required(
        margin is not None or justification is None,
        "Do not provide a margin justification when no equivalence margin is declared.",
    )
    return protocol, snapshot


def validate_benchmark_protocol(path: Path) -> dict:
    """Validate a frozen comparison contract and report its exact byte digest."""
    try:
        snapshot = Path(path).read_bytes()
        digest = hashlib.sha256(snapshot).hexdigest()
        protocol, _ = _read_protocol(path, digest)
        return {
            "ok": True,
            "status": protocol["status"],
            "protocol_sha256": digest,
            "model_ids": [protocol["models"][key]["registry_id"] for key in ("a", "b")],
            "dataset": protocol["dataset"]["registry_id"],
            "primary_labels": protocol["labels"],
            "bootstrap": protocol["bootstrap"],
            "claim_scope": "Protocol metadata only; no cohort, image, checkpoint or prediction artifact was read.",
        }
    except BenchmarkComparisonError:
        raise
    except ReproducibilityError as error:
        raise BenchmarkComparisonError(str(error)) from None
    except (OSError, TypeError, ValueError, RuntimeError):
        raise BenchmarkComparisonError("Unable to validate the frozen comparison protocol.") from None


def _image_source_identity(snapshot: bytes, manifest: dict, study_metadata: dict, study_scores: dict) -> dict:
    """Verify each run's image-to-study mapping and return private pairing keys."""
    expected_labels = set(manifest["task"]["primary_native_labels"])
    model_id = manifest["model"]["registry_id"]
    dataset_id = manifest["dataset"]["registry_id"]
    probabilities = manifest["model"].get("probabilities")
    _required(type(probabilities) is bool, "The model probability semantics are missing.")
    per_study_scores = {}
    cases, source_keys, source_hashes, by_study, view_by_source, cohort_projection = set(), set(), set(), {}, {}, []
    for line in snapshot.splitlines():
        record = _json(line)
        _required(
            isinstance(record, dict)
            and record.get("schema_version") == "engineering-prediction-0.1.0"
            and record.get("unit") == "image"
            and record.get("run_id") == manifest["run_id"]
            and record.get("model_id") == model_id
            and record.get("dataset_id") == dataset_id,
            "An image prediction has an inconsistent execution identity.",
        )
        case, patient, study = (record.get(name) for name in ("case_id", "patient_group_id", "study_id"))
        source_sha256 = record.get("source_image_sha256")
        image_sha256 = record.get("image_sha256")
        view, view_detail = record.get("view"), record.get("view_detail")
        _required(
            _text(case) and case not in cases and _text(patient) and _text(study)
            and isinstance(source_sha256, str) and SHA256.fullmatch(source_sha256)
            and isinstance(image_sha256, str) and SHA256.fullmatch(image_sha256)
            and view == "frontal"
            and (view_detail is None or (
                isinstance(view_detail, str) and view_detail.strip() and len(view_detail) <= 100
                and not any(ord(char) < 32 or ord(char) == 127 for char in view_detail)
            )),
            "Image identity metadata is missing, duplicated or invalid.",
        )
        cases.add(case)
        source_key = (study, source_sha256)
        _required(
            source_key not in source_keys and source_sha256 not in source_hashes,
            "An original source image appears more than once in a run.",
        )
        source_keys.add(source_key)
        source_hashes.add(source_sha256)
        view_by_source[source_key] = view_detail
        outputs = record.get("outputs")
        _required(isinstance(outputs, list) and bool(outputs), "Image outputs are missing or invalid.")
        references, image_scores = {}, {}
        for output in outputs:
            _required(isinstance(output, dict), "An image output is invalid.")
            label = output.get("label_id")
            score, reference = output.get("score"), output.get("reference_label")
            _required(
                _text(label) and label not in references
                and type(score) in (int, float) and isfinite(score)
                and type(reference) is int and reference in (0, 1),
                "Image score or reference metadata is invalid.",
            )
            probability = output.get("probability")
            _required(
                "probability" in output and (
                    type(probability) in (int, float) and 0 <= probability <= 1 and probability == score
                    if probabilities else probability is None
                ),
                "Image probability semantics conflict with the frozen model contract.",
            )
            references[label] = reference
            image_scores[label] = score
        _required(set(references) == expected_labels, "Image outputs have a different or incomplete label set.")
        study_row = study_metadata.get(study)
        _required(
            study_row is not None and study_row[0] == patient and study_row[2] == references
            and case in study_row[1],
            "Image and study predictions disagree on patient, image membership or reference labels.",
        )
        by_study.setdefault(study, set()).add(case)
        per_study_scores.setdefault(study, []).append(image_scores)
        cohort_projection.append({
            "source_image_sha256": source_sha256,
            "patient_group_id": patient,
            "study_id": study,
            "view": view,
            "view_detail": view_detail,
            "references": [references[label] for label in manifest["task"]["primary_native_labels"]],
        })
    _required(len(cases) == manifest["counts"]["selected_images"], "Image predictions do not match the run's selected-image count.")
    _required(set(by_study) == set(study_metadata), "Image and study predictions contain different study sets.")
    for study, study_row in study_metadata.items():
        _required(by_study[study] == set(study_row[1]), "Study image membership does not match image-level evidence.")
        images = per_study_scores[study]
        _required(
            all(fsum(image[label] for image in images) / len(images) == study_scores[study][label]
                for label in expected_labels),
            "Study scores do not match the mean of their image scores.",
        )
    cohort_projection.sort(key=lambda item: (item["source_image_sha256"], item["study_id"]))
    cohort_digest = hashlib.sha256((
        json.dumps(cohort_projection, indent=2, ensure_ascii=True, allow_nan=False) + "\n"
    ).encode()).hexdigest()
    _required(cohort_digest == manifest.get("cohort_sha256"), "The run cohort fingerprint does not match its image predictions.")
    return {
        (study, source_sha256): (
            study_metadata[study][0],
            tuple(study_metadata[study][2][label] for label in manifest["task"]["primary_native_labels"]),
            view_by_source[(study, source_sha256)],
        )
        for study, source_sha256 in source_keys
    }


def _load_run(directory: Path) -> dict:
    directory = Path(directory)
    _required(not directory.is_symlink(), "Run directories cannot be symlinks.")
    manifest_path = directory / "run-manifest.json"
    _required(not manifest_path.is_symlink() and manifest_path.is_file(), "A completed run manifest is unavailable.")
    try:
        snapshot = manifest_path.read_bytes()
    except OSError:
        raise BenchmarkComparisonError("Unable to read a completed run manifest.") from None
    _required(len(snapshot) <= MAX_MANIFEST_BYTES, "A run manifest exceeds the supported size.")
    manifest = _json(snapshot)
    _required(isinstance(manifest, dict), "A run manifest is invalid.")
    identity = _identity(manifest)
    image_predictions = _artifact(directory, manifest, "image-predictions.jsonl")
    study_predictions = _artifact(directory, manifest, "study-predictions.jsonl")
    predictions, metadata = _studies(study_predictions, manifest)
    source_identity = _image_source_identity(image_predictions, manifest, metadata, predictions)
    return {
        "directory": directory,
        "manifest": manifest,
        "manifest_sha256": hashlib.sha256(snapshot).hexdigest(),
        "identity": identity,
        "predictions": predictions,
        "metadata": metadata,
        "source_identity": source_identity,
        "image_predictions_sha256": hashlib.sha256(image_predictions).hexdigest(),
        "study_predictions_sha256": hashlib.sha256(study_predictions).hexdigest(),
    }


def compare_benchmark_runs(
    model_a_run: Path,
    model_b_run: Path,
    protocol_path: Path,
    output_dir: Path,
    *,
    approved_protocol_sha256: str,
) -> dict:
    """Compare two saved runs by study key and calculate the paired primary Î”.

    This function reads only completed prediction artifacts. It never invokes
    an image decoder or model. The approved protocol digest is checked before
    run manifests or prediction artifacts are opened.
    """
    try:
        protocol, protocol_bytes = _read_protocol(protocol_path, approved_protocol_sha256)
        output_dir = Path(output_dir)
        _required(not output_dir.exists() and not output_dir.is_symlink(), "Comparison output already exists; choose a new directory.")
        runs = (_load_run(model_a_run), _load_run(model_b_run))
        expected_labels = protocol["labels"]
        for position, run in enumerate(runs):
            manifest = run["manifest"]
            expected_model = protocol["models"]["a" if position == 0 else "b"]
            model = manifest["model"]
            dataset = manifest["dataset"]
            _required(
                model.get("registry_id") == expected_model["registry_id"]
                and model.get("checkpoint_sha256") == expected_model["checkpoint_sha256"].lower(),
                "A run does not match the model artifact fixed in the protocol.",
            )
            _required(
                dataset.get("registry_id") == protocol["dataset"]["registry_id"]
                and dataset.get("variant") == protocol["dataset"]["variant"]
                and dataset.get("split") == protocol["dataset"]["split"]
                and dataset.get("source") == protocol["dataset"]["source"]
                and dataset.get("label_map_sha256") == protocol["dataset"]["label_map_sha256"].lower()
                and dataset.get("selection_rule_sha256") == protocol["dataset"]["selection_rule_sha256"].lower(),
                "A run does not match the frozen dataset, label map and cohort-selection rule.",
            )
            _required(manifest["task"]["primary_native_labels"] == expected_labels, "A run has a different ordered label set.")

        first, second = runs
        first_manifest, second_manifest = first["manifest"], second["manifest"]
        _required(first_manifest["pseudonym_key_sha256"] == second_manifest["pseudonym_key_sha256"], "Both runs must use the same pseudonym key.")
        _required(first_manifest["cohort_sha256"] == second_manifest["cohort_sha256"], "The two runs do not identify the same source-image cohort.")
        _required(first_manifest["counts"] == second_manifest["counts"], "The paired runs have different cohort counts.")
        _required(first_manifest["task"] == second_manifest["task"], "The paired runs have different study-selection or reference contracts.")
        _required(
            first_manifest["dataset"].get("source_image_inventory_sha256")
            == second_manifest["dataset"].get("source_image_inventory_sha256")
            and SHA256.fullmatch(first_manifest["dataset"].get("source_image_inventory_sha256", "")),
            "The two runs do not share the declared original-image inventory.",
        )
        metadata_a = {
            study: (row[0], row[2]) for study, row in first["metadata"].items()
        }
        metadata_b = {
            study: (row[0], row[2]) for study, row in second["metadata"].items()
        }
        _required(metadata_a == metadata_b, "The paired runs have different study keys, patient groups or references.")
        _required(
            first["source_identity"] == second["source_identity"],
            "The paired runs do not contain the same original images within each study.",
        )
        study_ids = sorted(first["predictions"])
        _required(bool(study_ids), "The paired runs contain no study predictions.")
        labels_by_name = {
            label: [first["metadata"][case][2][label] for case in study_ids]
            for label in expected_labels
        }
        scores_a = {
            label: [first["predictions"][case][label] for case in study_ids]
            for label in expected_labels
        }
        scores_b = {
            label: [second["predictions"][case][label] for case in study_ids]
            for label in expected_labels
        }
        patients = [first["metadata"][case][0] for case in study_ids]
        estimate = bootstrap_paired_macro_auroc(
            labels_by_name, scores_a, scores_b,
            study_ids, sorted(first["predictions"]), sorted(second["predictions"]), patients,
            label_names=expected_labels,
            model_a_id=protocol["models"]["a"]["registry_id"],
            model_b_id=protocol["models"]["b"]["registry_id"],
            **protocol["bootstrap"],
        )
        margin = protocol["equivalence_margin"]
        margin_assessment = "not_declared"
        if margin is not None:
            if estimate["interval"]["status"] != "estimated":
                margin_assessment = "not_assessed_insufficient_evidence"
            elif estimate["interval"]["lower"] >= -margin and estimate["interval"]["upper"] <= margin:
                margin_assessment = "95_percent_interval_within_declared_margin"
            else:
                margin_assessment = "95_percent_interval_not_within_declared_margin"
        estimate["equivalence_margin_assessment"] = {
            "status": margin_assessment,
            "margin": margin,
            "justification": protocol.get("equivalence_margin_justification"),
            "formal_equivalence_test_performed": False,
        }
        protocol_sha256 = hashlib.sha256(protocol_bytes).hexdigest()
        provenance = {
            "schema_version": "benchmark-comparison-provenance-0.1.0",
            "status": "complete" if estimate["status"] == "estimated" else "insufficient_evidence",
            "protocol_sha256": protocol_sha256,
            "input_runs": [
                {
                    "role": "model_a" if index == 0 else "model_b",
                    "run_manifest_sha256": run["manifest_sha256"],
                    "image_predictions_sha256": run["image_predictions_sha256"],
                    "study_predictions_sha256": run["study_predictions_sha256"],
                    "model": run["manifest"]["model"],
                    "dataset": run["manifest"]["dataset"],
                    "lineage_evidence_granularity": run["manifest"]["model"].get("lineage_evidence_granularity", "unknown"),
                    "lineage_state": run["manifest"]["dataset"].get("lineage_state", "UNKNOWN"),
                }
                for index, run in enumerate(runs)
            ],
            "claim_scope": "Paired AUROC difference on the source-image cohort declared by the frozen cohort manifests; the analysis cannot authenticate those source hashes against separate source files, and it does not infer external eligibility, clinical validity or equivalence.",
        }
        report = [
            "# Paired benchmark comparison", "",
            f"Dataset: {protocol['dataset']['registry_id']} / {protocol['dataset']['variant']} / {protocol['dataset']['split']}.",
            f"Models: {protocol['models']['a']['registry_id']} minus {protocol['models']['b']['registry_id']}.",
            f"Studies: {len(study_ids)}. Primary metric: paired macro-AUROC difference.",
            f"Status: {estimate['status']}. No externality or formal equivalence claim is made.", "",
            "| Model A macro-AUROC | Model B macro-AUROC | Î” (A âˆ’ B) | 95% CI | Usable draws |",
            "| ---: | ---: | ---: | --- | ---: |",
        ]
        point = estimate["point_estimate"]
        interval = estimate["interval"]
        def display(value):
            return "not estimable" if value is None else f"{value:.6f}"
        report.append(
            f"| {display(point['model_a_macro_auroc'])} | {display(point['model_b_macro_auroc'])} | "
            f"{display(point['difference_model_a_minus_model_b'])} | "
            f"[{display(interval['lower'])}, {display(interval['upper'])}] | {interval['usable_draws']} |"
        )
        report.extend([
            "", "A confidence interval crossing zero is not evidence of equivalence. The margin field, when present, only reports whether this 95% interval lies inside that declared bound; no formal equivalence procedure is implemented.",
            "", provenance["claim_scope"], "",
        ])
        summary = {
            "schema_version": "benchmark-comparison-result-0.1.0",
            "status": provenance["status"],
            "protocol_sha256": protocol_sha256,
            "n_studies": len(study_ids),
            "model_a": protocol["models"]["a"]["registry_id"],
            "model_b": protocol["models"]["b"]["registry_id"],
            "artifacts": ["protocol.yaml", "primary-comparison.json", "provenance.json", "report.md", "comparison-result.json"],
            "claim_scope": provenance["claim_scope"],
        }
        output_dir.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix=f".{output_dir.name}.tmp-", dir=output_dir.parent) as staging_name:
            staging = Path(staging_name)
            with (staging / "protocol.yaml").open("xb") as stream:
                stream.write(protocol_bytes)
            for name, value in (("primary-comparison.json", estimate), ("provenance.json", provenance), ("comparison-result.json", summary)):
                with (staging / name).open("xb") as stream:
                    stream.write((json.dumps(value, ensure_ascii=True, allow_nan=False, indent=2) + "\n").encode())
            with (staging / "report.md").open("x", encoding="utf-8") as stream:
                stream.write("\n".join(report))
            os.replace(staging, output_dir)
        return summary
    except BenchmarkComparisonError:
        raise
    except ReproducibilityError as error:
        raise BenchmarkComparisonError(str(error)) from None
    except (OSError, ValueError, TypeError, RuntimeError, KeyError, RecursionError, OverflowError):
        raise BenchmarkComparisonError("Paired benchmark analysis failed; no result was published.") from None
