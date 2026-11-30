"""Traceable development-only execution; invoked explicitly on the compute host."""

from __future__ import annotations

import csv
from datetime import datetime, timezone
import hashlib
import hmac
import importlib.metadata
import io
import json
from math import fsum, isfinite
from numbers import Real
import os
from pathlib import Path
import platform
import random
import re
import secrets
import subprocess
import time
from typing import Any

import yaml

from .adapters.chexpert import MAX_CSV_BYTES, _case_path, _safe_parts, inspect_chexpert
from .adapters.image_audit import audit_jpeg
from .evaluation.classification import summarize_binary
from .registry import StrictSafeLoader


PRIMARY_LABELS = (
    "Atelectasis", "Cardiomegaly", "Consolidation", "Edema", "Pleural Effusion",
)
SOURCE_COMMIT = "5c341db0fe0db2f663a2c136c7120a8b303f1d11"
HASH = re.compile(r"^[a-fA-F0-9]{64}$")
PREPROCESSING = {
    "jpeg_decoder": "OpenCV color decode then BGR to RGB",
    "long_side_resize": "PIL LANCZOS, 320, integer truncation",
    "padding": "centered grayscale L canvas, 320x320, black",
    "channels": "repeat grayscale to 3",
    "intensity_scale": "0-255 float32",
    "normalize_mean": 101.48761,
    "normalize_std": 83.43944,
    "final_resize": "tensor bicubic 224x224, align_corners false, antialias false",
}
PROMPTS = {"positive": "{}", "negative": "no {}", "context_length": 77, "logit_scaling": "none"}


class EngineeringRunError(ValueError):
    """A preflight or run failure with no input identifiers in its message."""


def _digest(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def _json_bytes(value: Any) -> bytes:
    return (json.dumps(value, indent=2, ensure_ascii=True, allow_nan=False) + "\n").encode()


def _read_mapping(path: Path, *, yaml_format: bool) -> tuple[dict, bytes]:
    try:
        with Path(path).open("rb") as stream:
            snapshot = stream.read(256 * 1024 + 1)
        if len(snapshot) > 256 * 1024:
            raise EngineeringRunError("Configuration exceeds the supported size.")
        value = (
            yaml.load(snapshot.decode("utf-8"), Loader=StrictSafeLoader)
            if yaml_format else json.loads(snapshot)
        )
        if not isinstance(value, dict):
            raise EngineeringRunError("Configuration must contain a mapping.")
        return value, snapshot
    except EngineeringRunError:
        raise
    except (OSError, RuntimeError, ValueError, TypeError, yaml.YAMLError):
        raise EngineeringRunError("Unable to read a valid local configuration.") from None


def _positive_integer(value: Any) -> bool:
    return type(value) is int and value > 0


def _validate_config(config: dict) -> None:
    version = config.get("schema_version")
    if (
        version not in ("engineering-protocol-0.1.0", "engineering-protocol-0.2.0")
        or config.get("status") != "frozen"
        or config.get("purpose") != "development_engineering"
        or config.get("independent_external_claim") is not False
    ):
        raise EngineeringRunError("Only a frozen development-engineering configuration is accepted.")
    dataset = config.get("dataset")
    model = config.get("model")
    execution = config.get("execution")
    evaluation = config.get("evaluation")
    if any(not isinstance(item, dict) for item in (dataset, model, execution, evaluation)):
        raise EngineeringRunError("Dataset, model, execution and evaluation contracts are required.")
    cohort_format = dataset.get("format", "chexpert_csv")
    if (
        cohort_format not in ("chexpert_csv", "prepared_manifest")
        or dataset.get("selection") != "all_frontal"
        or dataset.get("aggregation") != "mean_score_per_study"
        or dataset.get("require_complete_study_coverage") is not True
        or dataset.get("primary_labels") != list(PRIMARY_LABELS)
    ):
        raise EngineeringRunError("Unsupported dataset selection, aggregation or label contract.")
    if cohort_format == "chexpert_csv":
        if dataset.get("registry_id") != "chexpert" or dataset.get("split") != "valid":
            raise EngineeringRunError("The native CSV adapter supports CheXpert validation only.")
    elif (
        version != "engineering-protocol-0.2.0"
        or dataset.get("registry_id") not in ("chexpert", "mimic_cxr_jpg_v2_1_0", "padchest")
        or any(not isinstance(dataset.get(field), str) or not dataset[field].strip()
               for field in ("variant", "split", "source"))
        or dataset.get("label_map_reviewed") is not True
        or not isinstance(dataset.get("label_map_sha256"), str)
        or not HASH.fullmatch(dataset["label_map_sha256"])
    ):
        raise EngineeringRunError("Prepared cohorts require explicit identity and a reviewed, fingerprinted native-label mapping.")
    reference_field = "manifest_sha256" if cohort_format == "prepared_manifest" else "csv_sha256"
    for field in (reference_field, "expected_image_inventory_sha256"):
        if not isinstance(dataset.get(field), str) or not HASH.fullmatch(dataset[field]):
            raise EngineeringRunError("Dataset fingerprints must be fixed before execution.")
    for field in ("expected_images", "expected_selected_images", "expected_studies", "expected_patients"):
        if not _positive_integer(dataset.get(field)):
            raise EngineeringRunError("Positive expected cohort counts are required.")
    model_id = model.get("registry_id")
    expected_commits = {
        "chexzero": SOURCE_COMMIT,
        "medclip": "9c3396f20d5d54e4fae241b8cb06ca45848e98c9",
        "cxr_clip": "31188857cc5e892c22c731b176080eb5d4484cf2",
    }
    if (
        not isinstance(model_id, str) or model_id not in expected_commits
        or model.get("source_commit") != expected_commits[model_id]
        or not isinstance(model.get("checkpoint_id"), str)
        or not model["checkpoint_id"].strip()
        or model["checkpoint_id"].strip().casefold().startswith(("pending", "unknown", "tbd"))
        or "/" in model["checkpoint_id"] or "\\" in model["checkpoint_id"]
        or not isinstance(model.get("checkpoint_sha256"), str)
        or not HASH.fullmatch(model["checkpoint_sha256"])
    ):
        raise EngineeringRunError("The exact model source and checkpoint fingerprint must be fixed.")
    if model_id == "chexzero":
        if model.get("preprocessing") != PREPROCESSING or model.get("prompts") != PROMPTS:
            raise EngineeringRunError("CheXzero preprocessing and prompts must match its pinned contract.")
    elif (
        version != "engineering-protocol-0.2.0"
        or not isinstance(model.get("asset_config"), str) or not model["asset_config"].strip()
        or not isinstance(model.get("asset_config_sha256"), str)
        or not HASH.fullmatch(model["asset_config_sha256"])
        or model.get("preprocessing") != {"contract_source": "asset_config"}
    ):
        raise EngineeringRunError("This model requires a frozen local asset contract and its SHA-256.")
    if version == "engineering-protocol-0.2.0":
        expected_lineage = {
            "chexpert": {"chexzero": "PRETRAIN_DEVELOPMENT", "medclip": "PRETRAIN_DEVELOPMENT", "cxr_clip": "REPORTED_TEST"},
            "mimic_cxr_jpg_v2_1_0": {name: "PRETRAIN_DEVELOPMENT" for name in expected_commits},
            "padchest": {"chexzero": "REPORTED_TEST", "medclip": "UNKNOWN", "cxr_clip": "UNKNOWN"},
        }[dataset["registry_id"]][model_id]
        if dataset.get("lineage_state") != expected_lineage:
            raise EngineeringRunError("Declare the reviewed lineage for this engineering model/cohort pair.")
    device = execution.get("device")
    device_valid = isinstance(device, str) and (
        device == "cpu" or re.fullmatch(r"cuda(?::(?:0|[1-9][0-9]*))?", device)
    )
    if (
        not device_valid or (version == "engineering-protocol-0.1.0" and device != "cpu")
        or not _positive_integer(execution.get("batch_size"))
        or not _positive_integer(execution.get("threads"))
        or execution["threads"] > 64
        or type(execution.get("seed")) is not int
        or not 0 <= execution["seed"] < 2**32
    ):
        raise EngineeringRunError("Choose an explicit supported device, batch, threads and seed.")
    if version == "engineering-protocol-0.2.0" and (
        execution.get("deterministic_algorithms") is not True
        or execution.get("allow_tf32") is not False
    ):
        raise EngineeringRunError("GPU-capable profiles require deterministic algorithms and TF32 disabled.")
    expected_method = {
        "chexzero": "unscaled_positive_negative_prompt_softmax",
        "medclip": "scaled_similarity_logits",
        "cxr_clip": "binary_prompt_softmax",
    }[model_id]
    if (
        evaluation.get("probability_method") != expected_method
        or evaluation.get("calibration_bins") != 10
        or evaluation.get("uncertainty") != "not_estimated"
    ):
        raise EngineeringRunError("The probability and statistical summary contracts must be explicit.")


def _private_key(path: Path) -> bytes:
    try:
        path = Path(path)
        if path.is_symlink():
            raise EngineeringRunError("Pseudonym keys must be regular private local files.")
        path.parent.mkdir(parents=True, exist_ok=True)
        try:
            descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        except FileExistsError:
            if path.stat().st_mode & 0o077:
                raise EngineeringRunError("An existing pseudonym key must have private permissions.")
        else:
            with os.fdopen(descriptor, "wb") as stream:
                stream.write(secrets.token_bytes(32))
        key = path.read_bytes()
        if len(key) != 32:
            raise EngineeringRunError("A pseudonym key must contain exactly 32 bytes.")
        return key
    except EngineeringRunError:
        raise
    except (OSError, RuntimeError, ValueError):
        raise EngineeringRunError("Unable to create or read the private pseudonym key.") from None


def _pseudonym(key: bytes, namespace: str, value: str) -> str:
    return hmac.new(key, (namespace + "\0" + value).encode(), hashlib.sha256).hexdigest()


def _create_model(source_dir: Path, checkpoint_path: Path, config: dict):
    # Optional dependencies remain outside registry/test-only installations.
    execution = config["execution"]
    if execution["device"].startswith("cuda"):
        os.environ.setdefault("CUBLAS_WORKSPACE_CONFIG", ":4096:8")
    import numpy as np
    import torch

    seed = config["execution"]["seed"]
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)
    torch.use_deterministic_algorithms(True)
    if execution["device"].startswith("cuda"):
        torch.backends.cuda.matmul.allow_tf32 = False
        torch.backends.cudnn.allow_tf32 = False
        torch.backends.cudnn.benchmark = False
        torch.backends.cudnn.deterministic = True
    model_config = config["model"]
    if model_config["registry_id"] == "chexzero":
        from .adapters.chexzero import CheXzeroModel
        return CheXzeroModel(
            source_dir, checkpoint_path, model_config["checkpoint_sha256"],
            device=execution["device"], threads=execution["threads"],
        )
    asset = Path(model_config["asset_config"])
    if _digest(asset) != model_config["asset_config_sha256"].lower():
        raise EngineeringRunError("The local model asset contract has changed.")
    if model_config["registry_id"] == "medclip":
        from .adapters.medclip import MedCLIPModel as Adapter
    else:
        from .adapters.cxr_clip import CXRClipModel as Adapter
    return Adapter(
        checkpoint_path, model_config["checkpoint_sha256"], asset_config=asset,
        device=execution["device"], threads=execution["threads"],
    )


def _cohort(config: dict, location: dict) -> tuple[list[dict], dict]:
    dataset = config["dataset"]
    if location.get("authorized_access") != "user-reported":
        raise EngineeringRunError("The local dataset access declaration is required.")
    if dataset.get("format") == "prepared_manifest":
        from .adapters.cohort_manifest import CohortManifestError, load_prepared_cohort
        if any(not isinstance(location.get(field), str) or not location[field].strip()
               for field in ("manifest_path", "image_root")):
            raise EngineeringRunError("The prepared cohort location is incomplete.")
        try:
            all_cases, audit = load_prepared_cohort(
                Path(location["manifest_path"]), Path(location["image_root"]),
                expected_manifest_sha256=dataset["manifest_sha256"], labels=PRIMARY_LABELS,
                expected_studies=dataset["expected_studies"],
            )
        except CohortManifestError as error:
            raise EngineeringRunError(str(error)) from None
        cases = [case for case in all_cases if case["view"] == "frontal"]
        if (
            audit["n_images"] != dataset["expected_images"]
            or audit["n_patients"] != dataset["expected_patients"]
            or audit["image_audit"]["inventory_sha256"] != dataset["expected_image_inventory_sha256"].lower()
            or len(cases) != dataset["expected_selected_images"]
            or {case["study"] for case in cases} != {case["study"] for case in all_cases}
        ):
            raise EngineeringRunError("Prepared cohort identity, counts or complete frontal coverage differ from the frozen protocol.")
        return sorted(cases, key=lambda case: case["case_id"]), audit
    if location.get("located_variant") != "CheXpert-v1.0-small":
        raise EngineeringRunError("This engineering protocol is scoped to the located small variant.")
    if any(not isinstance(location.get(field), str) for field in ("root", "valid_csv", "path_prefix")):
        raise EngineeringRunError("The local dataset location is incomplete.")
    root = Path(location["root"]).resolve()
    csv_path = Path(location["valid_csv"])
    audit = inspect_chexpert(
        csv_path, root, "valid", path_prefix=location["path_prefix"],
        decode_images=True, expected_studies=dataset["expected_studies"],
        expected_csv_sha256=dataset["csv_sha256"],
    )
    image_audit = audit["image_audit"]
    if (
        audit["n_images"] != dataset["expected_images"]
        or audit["n_patients"] != dataset["expected_patients"]
        or image_audit["inventory_sha256"] != dataset["expected_image_inventory_sha256"].lower()
    ):
        raise EngineeringRunError("The decoded local cohort does not match the frozen fingerprints and counts.")
    if image_audit["duplicate_encoded_images"] or image_audit["duplicate_decoded_images"]:
        raise EngineeringRunError("Duplicated image content needs review before execution.")
    with csv_path.open("rb") as stream:
        snapshot = stream.read(MAX_CSV_BYTES + 1)
    if len(snapshot) > MAX_CSV_BYTES or hashlib.sha256(snapshot).hexdigest() != dataset["csv_sha256"].lower():
        raise EngineeringRunError("The label reference changed during preflight.")
    prefix = _safe_parts(location["path_prefix"])
    cases = []
    all_studies = set()
    inventory = []
    for row_number, row in enumerate(csv.DictReader(io.StringIO(snapshot.decode("utf-8-sig"))), 2):
        relative, patient_study, view = _case_path(row["Path"], "valid", prefix, row_number)
        path = root.joinpath(*relative.parts).resolve()
        if not path.is_relative_to(root):
            raise EngineeringRunError("An input path escaped the local dataset root.")
        identity = audit_jpeg(path)
        inventory.append([relative.as_posix(), identity["encoded_sha256"], identity["decoded_sha256"]])
        all_studies.add(patient_study)
        if view != "frontal":
            continue
        references = []
        for label in PRIMARY_LABELS:
            value = row[label].strip()
            if value not in ("0", "0.0", "1", "1.0"):
                raise EngineeringRunError("Primary validation references must be binary before inference.")
            references.append(int(float(value)))
        cases.append({
            "path": path, "relative": relative.as_posix(), "patient": patient_study[0],
            "study": "/".join(patient_study), "references": references,
            "image_sha256": identity["encoded_sha256"],
        })
    # A second, per-file inventory binds the hashes passed to inference to the
    # same all-view cohort that passed the aggregate preflight audit.
    inventory_hash = hashlib.sha256(json.dumps(
        sorted(inventory), separators=(",", ":"), ensure_ascii=True,
    ).encode()).hexdigest()
    if inventory_hash != image_audit["inventory_sha256"]:
        raise EngineeringRunError("Image content changed during preflight.")
    selected_studies = {tuple(case["study"].split("/")) for case in cases}
    if selected_studies != all_studies:
        raise EngineeringRunError("The frontal selection does not cover every frozen validation study.")
    if len(cases) != dataset["expected_selected_images"]:
        raise EngineeringRunError("The selected image count differs from the frozen protocol.")
    return sorted(cases, key=lambda case: case["relative"]), audit


def _software_versions() -> dict:
    versions = {"python": platform.python_version()}
    for name in ("cxr-auditbench", "torch", "torchvision", "transformers", "timm", "safetensors", "numpy", "Pillow", "opencv-python-headless", "ftfy", "regex", "PyYAML"):
        try:
            versions[name] = importlib.metadata.version(name)
        except importlib.metadata.PackageNotFoundError:
            versions[name] = "not_installed"
    return versions


def _implementation_sources() -> dict:
    root = Path(__file__).resolve().parent
    hashes = {path.relative_to(root).as_posix(): _digest(path) for path in sorted(root.rglob("*.py"))}
    commit = None
    dirty = None
    try:
        result = subprocess.run(
            ["git", "rev-parse", "HEAD"], cwd=root, capture_output=True,
            text=True, timeout=5, check=False,
        )
        if result.returncode == 0 and re.fullmatch(r"[a-fA-F0-9]{40}", result.stdout.strip()):
            commit = result.stdout.strip()
        result = subprocess.run(
            ["git", "status", "--porcelain", "--", str(root)],
            cwd=root, capture_output=True, text=True, timeout=5, check=False,
        )
        if result.returncode == 0:
            dirty = bool(result.stdout.strip())
    except (OSError, subprocess.SubprocessError):
        pass
    return {"file_sha256": hashes, "git_commit": commit, "git_worktree_dirty": dirty}


def _write_json(path: Path, value: Any) -> None:
    with path.open("xb") as stream:
        stream.write(_json_bytes(value))


def _report(metrics: dict, counts: dict, model_id: str, score_semantics: str) -> str:
    lines = [
        f"# {model_id} development-engineering run", "",
        f"Selected frontal images: {counts['selected_images']}; studies: {counts['studies']}; patients: {counts['patients']}.",
        "", f"Score contract: {score_semantics}; scores are averaged within study.",
        "This run uses a development-engineering cohort; no independent externality is established.",
        "Metrics are descriptive; confidence intervals have not been estimated.", "",
        "| Finding | Positive | Negative | AUROC | AP | Brier | ECE |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    def display(value):
        return "undefined" if value is None else f"{value:.6f}"
    for label, item in metrics.items():
        lines.append(
            f"| {label} | {item['positives']} | {item['negatives']} | "
            + " | ".join(display(item[name]) for name in ("auroc", "average_precision", "brier", "ece")) + " |"
        )
    return "\n".join(lines) + "\n"


def run_engineering(
    config_path: Path, location_path: Path, checkpoint_path: Path,
    source_dir: Path, output_dir: Path, key_file: Path, *,
    approved_protocol_sha256: str,
) -> dict:
    """Execute a frozen development protocol and save a new evidence directory.

    Patient, study and image keys are local HMAC pseudonyms. Input paths are not
    written to prediction tables, reports or manifests. An existing output is
    never overwritten. Failed runs retain a sanitized failure record. Execution
    is supported only on Linux; incomplete runs are not resumable and are never
    accepted by the downstream analysis loader.
    """
    if platform.system() != "Linux":
        raise EngineeringRunError("Engineering inference is supported only on Linux compute hosts.")
    try:
        output_dir = Path(output_dir)
        if output_dir.exists() or output_dir.is_symlink():
            raise EngineeringRunError("Output directory already exists; choose a new run directory.")
    except EngineeringRunError:
        raise
    except (OSError, RuntimeError, ValueError):
        raise EngineeringRunError("Unable to inspect the new output directory safely.") from None
    try:
        if not isinstance(approved_protocol_sha256, str) or not HASH.fullmatch(approved_protocol_sha256):
            raise EngineeringRunError("An approved frozen-protocol SHA-256 is required before execution.")
        config, config_bytes = _read_mapping(Path(config_path), yaml_format=True)
        actual_protocol_sha256 = hashlib.sha256(config_bytes).hexdigest()
        if not hmac.compare_digest(actual_protocol_sha256, approved_protocol_sha256.lower()):
            raise EngineeringRunError("The frozen protocol differs from its approved SHA-256.")
        _validate_config(config)
        canonical_config_bytes = json.dumps(
            config, sort_keys=True, separators=(",", ":"), ensure_ascii=True,
            allow_nan=False,
        ).encode()
        location, _ = _read_mapping(Path(location_path), yaml_format=False)
        cases, data_audit = _cohort(config, location)
        model = _create_model(Path(source_dir), Path(checkpoint_path), config)
        if model.checkpoint_sha256.lower() != config["model"]["checkpoint_sha256"].lower():
            raise EngineeringRunError("The model reports an unexpected checkpoint fingerprint.")
        score_probabilities = config["model"]["registry_id"] != "medclip"
        score_semantics = config["evaluation"]["probability_method"]
        if (
            tuple(getattr(model, "labels", PRIMARY_LABELS)) != PRIMARY_LABELS
            or getattr(model, "probabilities", score_probabilities) is not score_probabilities
            or getattr(model, "score_semantics", score_semantics) != score_semantics
        ):
            raise EngineeringRunError("The adapter output contract does not match the frozen protocol.")
        key = _private_key(Path(key_file))
        output_dir.mkdir(parents=True, exist_ok=False)
    except EngineeringRunError:
        raise
    except (OSError, RuntimeError, ValueError, TypeError, ImportError):
        raise EngineeringRunError("Engineering preflight failed; no performance result was produced.") from None

    run_id = "cxr-engineering-" + secrets.token_hex(8)
    started = datetime.now(timezone.utc).isoformat()
    config_hash = hashlib.sha256(config_bytes).hexdigest()
    canonical_config_hash = hashlib.sha256(canonical_config_bytes).hexdigest()
    dataset = config["dataset"]
    prepared = dataset.get("format") == "prepared_manifest"
    dataset_id = dataset["registry_id"]
    reference_field = "label_manifest_sha256" if prepared else "label_csv_sha256"
    reference_hash = dataset["manifest_sha256"] if prepared else dataset["csv_sha256"]
    manifest = {
        "schema_version": "engineering-run-0.2.0" if config["schema_version"] == "engineering-protocol-0.2.0" else "engineering-run-0.1.0",
        "run_id": run_id,
        "status": "running",
        "started_at_utc": started,
        "purpose": "development_engineering",
        "independent_external_claim": False,
        "configuration_sha256": config_hash,
        "canonical_configuration_sha256": canonical_config_hash,
        "implementation": _implementation_sources(),
        "dataset": {
            "registry_id": dataset_id, "variant": dataset["variant"] if prepared else "CheXpert-v1.0-small",
            "split": dataset["split"], "lineage_state": dataset.get("lineage_state", "PRETRAIN_DEVELOPMENT"),
            reference_field: reference_hash,
            "image_inventory_sha256": data_audit["image_audit"]["inventory_sha256"],
            "source": dataset["source"] if prepared else "Local Kaggle mirror; Stanford archive equivalence is not established.",
            **({"label_map_sha256": dataset["label_map_sha256"], "label_map_reviewed": True} if prepared else {}),
        },
        "model": {
            "registry_id": config["model"]["registry_id"], "checkpoint_id": config["model"].get("checkpoint_id"),
            "checkpoint_sha256": model.checkpoint_sha256,
            "source_commit": config["model"]["source_commit"],
            "source_hashes": model.source_hashes,
            "score_semantics": score_semantics,
            "probabilities": score_probabilities,
        },
        "task": {
            "primary_native_labels": list(PRIMARY_LABELS),
            "selection": "all_frontal", "aggregation": "mean_score_per_study",
            "reference_policy": "Require binary primary labels; preserve the fingerprinted reference contract.",
        },
        "preprocessing": config["model"].get("preprocessing"),
        "execution": dict(config["execution"], software_versions=_software_versions()),
        "pseudonym_key_sha256": hashlib.sha256(key).hexdigest(),
        "artifacts": {},
    }
    start_time = time.perf_counter()
    try:
        _write_json(output_dir / "configuration.json", config)
        with (output_dir / "configuration.yaml").open("xb") as stream:
            stream.write(config_bytes)
        _write_json(output_dir / "data-audit.json", data_audit)
        _write_json(output_dir / "run-manifest.json", manifest)
        image_records = []
        groups: dict[str, list[dict]] = {}
        batch_size = config["execution"]["batch_size"]
        for offset in range(0, len(cases), batch_size):
            batch = cases[offset:offset + batch_size]
            scores = model.predict_images(
                [case["path"] for case in batch],
                expected_sha256=[case["image_sha256"] for case in batch],
            )
            if len(scores) != len(batch):
                raise EngineeringRunError("Model output batch size does not match selected inputs.")
            for case, values in zip(batch, scores):
                if (
                    len(values) != len(PRIMARY_LABELS)
                    or any(isinstance(value, bool) or not isinstance(value, Real)
                           or not isfinite(float(value))
                           or score_probabilities and not 0 <= float(value) <= 1 for value in values)
                ):
                    raise EngineeringRunError("Model output violates the declared probability-estimate contract.")
                study_id = _pseudonym(key, dataset_id + "-study-v1", case["study"])
                record = {
                    "schema_version": "engineering-prediction-0.1.0",
                    "run_id": run_id, "unit": "image",
                    "case_id": _pseudonym(key, dataset_id + "-image-v1", case["case_id"] if prepared else case["relative"]),
                    "patient_group_id": _pseudonym(key, dataset_id + "-patient-v1", case["patient"]),
                    "study_id": study_id, "image_sha256": case["image_sha256"],
                    "model_id": config["model"]["registry_id"], "dataset_id": dataset_id, "view": "frontal",
                    "outputs": [
                        {"label_id": label, "score": float(value), "probability": float(value) if score_probabilities else None,
                         "reference_label": reference}
                        for label, value, reference in zip(PRIMARY_LABELS, values, case["references"])
                    ],
                }
                image_records.append(record)
                groups.setdefault(study_id, []).append(record)
        study_records = []
        for study_id, records in sorted(groups.items()):
            if any(
                item["patient_group_id"] != records[0]["patient_group_id"]
                or [output["reference_label"] for output in item["outputs"]]
                != [output["reference_label"] for output in records[0]["outputs"]]
                for item in records
            ):
                raise EngineeringRunError("Study aggregation encountered inconsistent patient or reference keys.")
            study_records.append({
                "schema_version": "engineering-prediction-0.1.0",
                "run_id": run_id, "unit": "study", "case_id": study_id,
                "patient_group_id": records[0]["patient_group_id"], "n_images": len(records),
                "image_case_ids": [item["case_id"] for item in records],
                "outputs": [
                    {"label_id": label,
                     "score": fsum(item["outputs"][index]["score"] for item in records) / len(records),
                     "reference_label": records[0]["outputs"][index]["reference_label"]}
                    for index, label in enumerate(PRIMARY_LABELS)
                ],
            })
        if len(study_records) != config["dataset"]["expected_studies"]:
            raise EngineeringRunError("Output study count violates the frozen complete-coverage contract.")
        for filename, records in (
            ("image-predictions.jsonl", image_records), ("study-predictions.jsonl", study_records),
        ):
            with (output_dir / filename).open("x", encoding="utf-8") as stream:
                for record in records:
                    stream.write(json.dumps(record, allow_nan=False, separators=(",", ":")) + "\n")
        metrics = {
            label: summarize_binary(
                [record["outputs"][index]["reference_label"] for record in study_records],
                [record["outputs"][index]["score"] for record in study_records],
                probabilities=score_probabilities, bins=config["evaluation"]["calibration_bins"],
            )
            for index, label in enumerate(PRIMARY_LABELS)
        }
        counts = {
            "selected_images": len(image_records), "studies": len(study_records),
            "patients": len({record["patient_group_id"] for record in study_records}),
        }
        _write_json(output_dir / "metrics.json", {
            "run_id": run_id, "unit": "study", "counts": counts,
            "score_semantics": score_semantics,
            "uncertainty": {"status": "not_estimated"},
            "claim_scope": "Development-engineering observations; no clinical safety or independent external-validity conclusion.",
            "labels": metrics,
        })
        with (output_dir / "report.md").open("x", encoding="utf-8") as stream:
            stream.write(_report(metrics, counts, config["model"]["registry_id"], score_semantics))
        manifest.update(
            status="complete", finished_at_utc=datetime.now(timezone.utc).isoformat(),
            runtime_seconds=time.perf_counter() - start_time, counts=counts,
        )
        cohort_projection = [
            {"case_id": item["case_id"], "image_sha256": item["image_sha256"],
             "study_id": item["study_id"], "references": [entry["reference_label"] for entry in item["outputs"]]}
            for item in image_records
        ]
        manifest["cohort_sha256"] = hashlib.sha256(_json_bytes(cohort_projection)).hexdigest()
        manifest["artifacts"] = {
            path.name: {"sha256": _digest(path), "bytes": path.stat().st_size}
            for path in sorted(output_dir.iterdir()) if path.name != "run-manifest.json"
        }
        temporary = output_dir / "run-manifest.complete.json"
        _write_json(temporary, manifest)
        temporary.replace(output_dir / "run-manifest.json")
        return {
            "run_id": run_id, "status": "complete", "counts": counts,
            "configuration_sha256": config_hash, "manifest_sha256": _digest(output_dir / "run-manifest.json"),
            "artifacts": sorted(manifest["artifacts"]), "metrics": metrics,
            "claim_scope": "Development engineering on the declared cohort; no independent external validation.",
        }
    except Exception:
        # Preserve the failed run, but never serialize an exception that may
        # contain source paths, third-party output or patient identifiers.
        try:
            _write_json(output_dir / "failure.json", {
                "run_id": run_id, "status": "failed",
                "reason": "Engineering inference failed; no completed benchmark result is available.",
            })
            manifest["status"] = "failed"
            manifest["runtime_seconds"] = time.perf_counter() - start_time
            temporary = output_dir / "run-manifest.failed.json"
            _write_json(temporary, manifest)
            temporary.replace(output_dir / "run-manifest.json")
        except OSError:
            pass
        raise EngineeringRunError("Engineering inference failed; inspect the sanitized local failure record.") from None
