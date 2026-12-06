"""Compare completed engineering repeats without disclosing observation keys."""

from __future__ import annotations

from collections.abc import Mapping, Sequence, Set
import hashlib
import json
from math import fsum, isfinite
from pathlib import Path
import re
from typing import Any


MAX_MANIFEST_BYTES = 1024 * 1024
MAX_PREDICTION_BYTES = 256 * 1024 * 1024
SHA256 = re.compile(r"^[a-f0-9]{64}$")
COMMIT = re.compile(r"^[a-f0-9]{40}$")


class ReproducibilityError(ValueError):
    """Invalid or incomparable evidence; messages contain no observation keys."""


def _required(condition: bool, message: str) -> None:
    if not condition:
        raise ReproducibilityError(message)


def _text(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _hash(value: Any) -> bool:
    return isinstance(value, str) and SHA256.fullmatch(value) is not None


def _positive_int(value: Any) -> bool:
    return type(value) is int and value > 0


def _pairs(pairs: list[tuple[str, Any]]) -> dict:
    value = {}
    for key, item in pairs:
        _required(key not in value, "Evidence contains duplicate JSON object fields.")
        value[key] = item
    return value


def _constant(_: str) -> None:
    raise ReproducibilityError("Evidence contains a nonfinite JSON number.")


def _json(snapshot: bytes) -> Any:
    try:
        return json.loads(snapshot, object_pairs_hook=_pairs, parse_constant=_constant)
    except ReproducibilityError:
        raise
    except (UnicodeError, ValueError, TypeError, RecursionError):
        raise ReproducibilityError("Evidence contains invalid JSON.") from None


def _canonical(value: Any) -> bytes:
    try:
        return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
    except (ValueError, TypeError, OverflowError, RecursionError):
        raise ReproducibilityError("Evidence contains unsupported identity metadata.") from None


def _hashes(value: Any) -> bool:
    return isinstance(value, dict) and bool(value) and all(
        _text(name) and _hash(digest) for name, digest in value.items()
    )


def _identity(manifest: dict) -> dict:
    _required(
        manifest.get("schema_version") in (
            "engineering-run-0.1.0", "engineering-run-0.2.0", "engineering-run-0.3.0", "engineering-run-0.4.0",
        )
        and manifest.get("status") == "complete"
        and manifest.get("purpose") == "development_engineering"
        and manifest.get("independent_external_claim") is False,
        "Only completed development-engineering run manifests are accepted.",
    )
    _required(_text(manifest.get("run_id")), "The run manifest is incomplete.")
    for name in ("canonical_configuration_sha256", "cohort_sha256", "pseudonym_key_sha256"):
        _required(_hash(manifest.get(name)), "A required run identity fingerprint is missing or invalid.")
    sections = ("model", "dataset", "task", "preprocessing", "execution", "implementation", "counts")
    _required(
        all(isinstance(manifest.get(name), dict) and manifest[name] for name in sections),
        "Required run identity metadata is missing or invalid.",
    )
    model, dataset, task, execution = (manifest[name] for name in ("model", "dataset", "task", "execution"))
    _required(
        all(_text(model.get(name)) for name in ("registry_id", "checkpoint_id"))
        and _hash(model.get("checkpoint_sha256"))
        and isinstance(model.get("source_commit"), str)
        and COMMIT.fullmatch(model["source_commit"]) is not None
        and _hashes(model.get("source_hashes")),
        "Required model identity metadata is missing or invalid.",
    )
    _required(
        all(_text(dataset.get(name)) for name in ("registry_id", "variant", "split", "lineage_state", "source"))
        and _hash(dataset.get("image_inventory_sha256"))
        and (_hash(dataset.get("label_csv_sha256")) or (
            manifest["schema_version"] in ("engineering-run-0.2.0", "engineering-run-0.3.0", "engineering-run-0.4.0")
            and _hash(dataset.get("label_manifest_sha256"))
            and _hash(dataset.get("label_map_sha256"))
            and dataset.get("label_map_reviewed") is True
        )),
        "Required dataset identity metadata is missing or invalid.",
    )
    if manifest["schema_version"] in ("engineering-run-0.3.0", "engineering-run-0.4.0"):
        recovery = manifest.get("recovery")
        _required(
            isinstance(recovery, dict)
            and type(recovery.get("resume_supported")) is bool
            and (not recovery["resume_supported"] or _hash(recovery.get("progress_identity_sha256")))
            and recovery.get("analysis_requires_status") == "complete"
            and recovery.get("incomplete_run_action") == "retain_directory_and_choose_a_new_output_path"
            and manifest.get("resource_usage", {}).get("process_peak_rss_bytes") is not None,
            "The run recovery policy or resource record is missing or invalid.",
        )
    if manifest["schema_version"] == "engineering-run-0.4.0":
        _required(
            _hash(dataset.get("source_image_inventory_sha256")),
            "The original-source cohort fingerprint is missing or invalid.",
        )
    labels = task.get("primary_native_labels")
    _required(
        isinstance(labels, list) and bool(labels) and all(_text(label) for label in labels)
        and len(set(labels)) == len(labels)
        and all(_text(task.get(name)) for name in ("selection", "aggregation", "reference_policy")),
        "Required task identity metadata is missing or invalid.",
    )
    software = execution.get("software_versions")
    _required(
        _text(execution.get("device"))
        and _positive_int(execution.get("threads"))
        and _positive_int(execution.get("batch_size"))
        and type(execution.get("seed")) is int and 0 <= execution["seed"] < 2**32
        and isinstance(software, dict) and bool(software)
        and all(_text(name) and _text(version) for name, version in software.items()),
        "Required execution identity metadata is missing or invalid.",
    )
    _required(
        _hashes(manifest["implementation"].get("file_sha256")),
        "Required implementation file fingerprints are missing or invalid.",
    )
    _required(
        all(_positive_int(manifest["counts"].get(name)) for name in ("selected_images", "studies", "patients")),
        "Required cohort counts are missing or invalid.",
    )
    runtime = manifest.get("runtime_seconds")
    _required(
        type(runtime) in (int, float) and isfinite(runtime) and runtime >= 0,
        "The manifest runtime must be finite and nonnegative.",
    )
    identity = {name: manifest[name] for name in (
        "canonical_configuration_sha256", "cohort_sha256", "pseudonym_key_sha256",
        "model", "dataset", "task", "preprocessing", "execution", "counts",
    )}
    identity["implementation_file_sha256"] = manifest["implementation"]["file_sha256"]
    # Serialize now so nested NaN/infinite metadata cannot survive equality checks.
    _canonical(identity)
    return identity


def _artifact(run_dir: Path, manifest: dict, filename: str) -> bytes:
    artifacts = manifest.get("artifacts")
    _required(isinstance(artifacts, dict), "Required prediction artifact fingerprints are missing.")
    item = artifacts.get(filename)
    _required(
        isinstance(item, dict) and _hash(item.get("sha256"))
        and _positive_int(item.get("bytes")) and item["bytes"] <= MAX_PREDICTION_BYTES,
        "A prediction artifact fingerprint or byte count is missing or invalid.",
    )
    # The basename is selected by this module, never taken from manifest paths.
    path = run_dir / filename
    _required(not path.is_symlink() and path.is_file(), "A required prediction artifact is unavailable.")
    with path.open("rb") as stream:
        snapshot = stream.read(item["bytes"] + 1)
    _required(
        len(snapshot) == item["bytes"] and hashlib.sha256(snapshot).hexdigest() == item["sha256"],
        "A prediction artifact does not match its recorded bytes and SHA-256.",
    )
    return snapshot


def _studies(snapshot: bytes, manifest: dict) -> tuple[dict, dict]:
    expected_labels = set(manifest["task"]["primary_native_labels"])
    predictions, metadata = {}, {}
    image_keys, patient_keys = set(), set()
    for line in snapshot.splitlines():
        record = _json(line)
        _required(isinstance(record, dict), "A study prediction record is invalid.")
        case = record.get("case_id")
        _required(_text(case) and case not in predictions, "Study case keys are missing or duplicated.")
        _required(
            record.get("schema_version") == "engineering-prediction-0.1.0"
            and record.get("unit") == "study" and record.get("run_id") == manifest["run_id"],
            "A study prediction record has an inconsistent execution identity.",
        )
        outputs = record.get("outputs")
        _required(isinstance(outputs, list) and bool(outputs), "Study outputs are missing or invalid.")
        scores, references = {}, {}
        for output in outputs:
            _required(isinstance(output, dict), "A study output is invalid.")
            label, score = output.get("label_id"), output.get("score")
            _required(_text(label) and label not in scores, "Study label keys are missing or duplicated.")
            _required(
                type(score) in (int, float) and isfinite(score),
                "Study scores must contain finite real numbers.",
            )
            reference = output.get("reference_label")
            _required(type(reference) is int and reference in (0, 1), "Study reference labels must be binary integers.")
            scores[label], references[label] = float(score), reference
        _required(set(scores) == expected_labels, "Study predictions have a different or incomplete label set.")
        patient, images, n_images = record.get("patient_group_id"), record.get("image_case_ids"), record.get("n_images")
        _required(
            _text(patient) and _positive_int(n_images) and isinstance(images, list)
            and len(images) == n_images and all(_text(image) for image in images)
            and len(set(images)) == n_images and not image_keys.intersection(images),
            "Study observation metadata is missing, duplicated or inconsistent.",
        )
        image_keys.update(images)
        patient_keys.add(patient)
        predictions[case] = scores
        metadata[case] = (patient, tuple(sorted(images)), references)
    counts = manifest["counts"]
    _required(
        len(predictions) == counts["studies"] and len(image_keys) == counts["selected_images"]
        and len(patient_keys) == counts["patients"],
        "Study prediction support does not match the completed manifest counts.",
    )
    return predictions, metadata


def _summary_differences(differences: list[float]) -> dict:
    _required(all(isfinite(value) for value in differences), "Prediction drift exceeds finite numeric support.")
    ordered = sorted(differences)
    count = len(ordered)
    midpoint = count // 2
    median = ordered[midpoint] if count % 2 else ordered[midpoint - 1] + (ordered[midpoint] - ordered[midpoint - 1]) / 2
    rank = .95 * (count - 1)
    lower_rank = int(rank)
    p95 = ordered[lower_rank] + (rank - lower_rank) * (ordered[min(lower_rank + 1, count - 1)] - ordered[lower_rank])
    mean = fsum(value / count for value in ordered)
    _required(isfinite(mean), "Mean prediction drift exceeds finite numeric support.")
    return {
        "rpd_median_absolute_drift": median,
        "max_absolute_drift": ordered[-1],
        "p95_absolute_drift": p95,
        "mean_absolute_drift": mean,
        "n_differences": sum(value != 0 for value in ordered),
        "n_compared_scores": count,
    }


def _summary(reference: dict, repeated: dict, labels: list[str]) -> tuple[dict, list[float]]:
    differences = [
        abs(repeated[case][label] - reference[case][label])
        for case in sorted(reference) for label in labels
    ]
    return _summary_differences(differences), differences


def compare_engineering_runs(run_dirs: Sequence[Path]) -> dict:
    """Compare each complete run against the first under identical conditions.

    Hashes bind the exact prediction snapshots to each run's own manifest; they
    do not establish authenticity of an untrusted manifest. Observation keys
    remain internal and are never placed in the result or exception messages.
    """
    _required(
        not isinstance(run_dirs, (str, bytes, bytearray, Mapping, Set))
        and isinstance(run_dirs, Sequence) and len(run_dirs) >= 2,
        "At least two ordered engineering run directories are required.",
    )
    try:
        directories = tuple(Path(directory).resolve() for directory in run_dirs)
        _required(len(set(directories)) == len(directories), "Each repeat must use a distinct run directory.")
        runtime_manifest, comparisons, aggregate_differences = [], [], []
        run_keys = set()
        reference_identity, reference_predictions, reference_metadata = None, None, None
        for index, directory in enumerate(directories):
            path = directory / "run-manifest.json"
            _required(not path.is_symlink() and path.is_file(), "A completed run manifest is unavailable.")
            with path.open("rb") as stream:
                snapshot = stream.read(MAX_MANIFEST_BYTES + 1)
            _required(len(snapshot) <= MAX_MANIFEST_BYTES, "A run manifest exceeds the supported size.")
            manifest = _json(snapshot)
            _required(isinstance(manifest, dict), "The run manifest must contain an object.")
            identity = _identity(manifest)
            _required(manifest["run_id"] not in run_keys, "Each repeat must have a distinct execution identity.")
            run_keys.add(manifest["run_id"])
            if reference_identity is not None:
                _required(_canonical(identity) == _canonical(reference_identity), "Runs have different configuration, model, cohort or execution identities.")
            # Verify BOTH snapshots before interpreting prediction records.
            _artifact(directory, manifest, "image-predictions.jsonl")
            study_snapshot = _artifact(directory, manifest, "study-predictions.jsonl")
            predictions, metadata = _studies(study_snapshot, manifest)
            if index == 0:
                reference_identity, reference_predictions, reference_metadata = identity, predictions, metadata
            else:
                _required(
                    metadata == reference_metadata,
                    "Runs have different study case sets, observation metadata or reference labels.",
                )
                summary, differences = _summary(
                    reference_predictions, predictions,
                    identity["task"]["primary_native_labels"],
                )
                aggregate_differences.extend(differences)
                comparisons.append(dict(reference_run_index=0, run_index=index, **summary))
            runtime_manifest.append({
                "run_index": index,
                "manifest_sha256": hashlib.sha256(snapshot).hexdigest(),
                "runtime_seconds": float(manifest["runtime_seconds"]),
            })
        return {
            "schema_version": "engineering-reproducibility-0.1.0",
            "n_runs": len(directories), "n_repeats": len(comparisons),
            "n_studies": len(reference_predictions),
            "n_labels": len(reference_identity["task"]["primary_native_labels"]),
            "identity_fingerprint_sha256": hashlib.sha256(_canonical(reference_identity)).hexdigest(),
            "canonical_configuration_sha256": reference_identity["canonical_configuration_sha256"],
            "cohort_sha256": reference_identity["cohort_sha256"],
            "artifact_integrity": "verified_against_each_manifest",
            "comparisons": comparisons,
            "aggregate": _summary_differences(aggregate_differences),
            "runtime_manifest": runtime_manifest,
            "uncertainty": {"status": "not_estimated", "reason": "No resampling or confidence intervals were computed."},
            "claim_scope": "Descriptive numerical repeatability under matched development-engineering conditions; no clinical conclusion.",
        }
    except ReproducibilityError:
        raise
    except (OSError, RuntimeError, ValueError, TypeError, OverflowError, RecursionError):
        raise ReproducibilityError("Unable to compare complete local engineering evidence safely.") from None
