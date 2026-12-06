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
import signal
import subprocess
import time
from typing import Any

try:
    import resource
except ImportError:  # pragma: no cover - execution is blocked on non-Linux hosts.
    resource = None

import yaml

from .adapters.chexpert import MAX_CSV_BYTES, _case_path, _safe_parts, inspect_chexpert
from .adapters.image_audit import audit_jpeg
from .adapters.torchxrayvision import (
    NIH_PREPROCESSING_CONTRACT, PREPROCESSING_CONTRACT as XRV_PREPROCESSING, output_mapping_sha256,
)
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
XRV_VARIANTS = {
    "torchxrayvision_mimic_ch": "mimic_ch",
    "torchxrayvision_mimic_nb": "mimic_nb",
}
XRV_NATIVE_LABELS = {
    "Atelectasis": "Atelectasis",
    "Cardiomegaly": "Cardiomegaly",
    "Consolidation": "Consolidation",
    "Edema": "Edema",
    "Pleural Effusion": "Effusion",
}


class EngineeringRunError(ValueError):
    """A preflight or run failure with no input identifiers in its message."""


def _interrupt_run(signum, _frame):
    """Turn scheduler termination into a persistable, sanitized run state."""
    raise InterruptedError


def _install_run_signal_handlers():
    previous = {}
    for name in ("SIGTERM", "SIGHUP"):
        signum = getattr(signal, name, None)
        if signum is None:
            continue
        try:
            previous[signum] = signal.signal(signum, _interrupt_run)
        except (OSError, ValueError):
            # Python allows handlers only on the main thread. In that case the
            # caller still receives normal exceptions and the manifest stays
            # explicitly incomplete if the process is terminated externally.
            continue
    return previous


def _restore_run_signal_handlers(previous):
    for signum, handler in previous.items():
        try:
            signal.signal(signum, handler)
        except (OSError, ValueError):
            pass


def _resource_usage(device: str) -> dict[str, int | None]:
    """Capture bounded process/GPU peak memory metadata for the run record."""
    result: dict[str, int | None] = {"process_peak_rss_bytes": None}
    try:
        # On Linux, ru_maxrss is reported in KiB.
        if resource is not None:
            peak_kib = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
            if isinstance(peak_kib, (int, float)) and peak_kib >= 0:
                result["process_peak_rss_bytes"] = int(peak_kib * 1024)
    except (AttributeError, OSError, ValueError):
        pass
    result["cuda_peak_allocated_bytes"] = None
    result["cuda_peak_reserved_bytes"] = None
    if isinstance(device, str) and device.startswith("cuda"):
        try:
            import torch
            result["cuda_peak_allocated_bytes"] = int(torch.cuda.max_memory_allocated(device))
            result["cuda_peak_reserved_bytes"] = int(torch.cuda.max_memory_reserved(device))
        except Exception:
            pass
    return result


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
    is_nih = dataset.get("registry_id") == "nih_chestxray14"
    if is_nih:
        if (
            dataset.get("unit") != "image" or dataset.get("aggregation") != "identity_per_image"
            or "expected_studies" in dataset or dataset.get("require_complete_study_coverage") is not None
            or dataset.get("selection") != "all_frontal" or cohort_format != "prepared_manifest"
            or model.get("registry_id") not in XRV_VARIANTS
        ):
            raise EngineeringRunError("NIH requires an explicit image-level XRV cohort without study identifiers.")
    elif dataset.get("unit", "study") != "study":
        raise EngineeringRunError("Only the NIH feasibility path supports image-level observations.")
    if (
        cohort_format not in ("chexpert_csv", "prepared_manifest")
        or dataset.get("selection") not in ("all_frontal", "one_frontal_per_study")
        or (not is_nih and dataset.get("aggregation") != "mean_score_per_study")
        or (not is_nih and dataset.get("require_complete_study_coverage") is not True)
        or dataset.get("primary_labels") != list(PRIMARY_LABELS)
    ):
        raise EngineeringRunError("Unsupported dataset selection, aggregation or label contract.")
    if cohort_format == "chexpert_csv":
        if dataset.get("registry_id") != "chexpert" or dataset.get("split") != "valid":
            raise EngineeringRunError("The native CSV adapter supports CheXpert validation only.")
    elif (
        version != "engineering-protocol-0.2.0"
        or dataset.get("registry_id") not in ("chexpert", "mimic_cxr_jpg_v2_1_0", "padchest", "nih_chestxray14")
        or any(not isinstance(dataset.get(field), str) or not dataset[field].strip()
               for field in ("variant", "split", "source"))
        or dataset.get("label_map_reviewed") is not True
        or not isinstance(dataset.get("label_map_sha256"), str)
        or not HASH.fullmatch(dataset["label_map_sha256"])
    ):
        raise EngineeringRunError("Prepared cohorts require explicit identity and a reviewed, fingerprinted native-label mapping.")
    if dataset.get("selection") == "one_frontal_per_study" and (
        not isinstance(dataset.get("selection_rule_sha256"), str)
        or not HASH.fullmatch(dataset["selection_rule_sha256"])
    ):
        raise EngineeringRunError("One-image-per-study selection requires a frozen selection-rule SHA-256.")
    if dataset.get("registry_id") == "padchest" and (
        cohort_format != "prepared_manifest"
        or dataset.get("selection") != "one_frontal_per_study"
        or not isinstance(dataset.get("selection_rule_sha256"), str)
        or not HASH.fullmatch(dataset["selection_rule_sha256"])
        or dataset.get("expected_selected_images") != dataset.get("expected_studies")
    ):
        raise EngineeringRunError("PadChest requires a frozen selection rule and exactly one selected frontal image per study.")
    reference_field = "manifest_sha256" if cohort_format == "prepared_manifest" else "csv_sha256"
    for field in (reference_field, "expected_image_inventory_sha256"):
        if not isinstance(dataset.get(field), str) or not HASH.fullmatch(dataset[field]):
            raise EngineeringRunError("Dataset fingerprints must be fixed before execution.")
    count_fields = ("expected_images", "expected_selected_images", "expected_patients")
    if not is_nih:
        count_fields += ("expected_studies",)
    for field in count_fields:
        if not _positive_integer(dataset.get(field)):
            raise EngineeringRunError("Positive expected cohort counts are required.")
    model_id = model.get("registry_id")
    expected_commits = {
        "chexzero": SOURCE_COMMIT,
        "chexzero_published_ensemble_10": SOURCE_COMMIT,
        "medclip": "9c3396f20d5d54e4fae241b8cb06ca45848e98c9",
        "cxr_clip": "31188857cc5e892c22c731b176080eb5d4484cf2",
        **{name: "be1cefcc4967c1143520070fb7d760dc3d485e07" for name in XRV_VARIANTS},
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
    if model_id in ("chexzero", "chexzero_published_ensemble_10"):
        if model.get("preprocessing") != PREPROCESSING or model.get("prompts") != PROMPTS:
            raise EngineeringRunError("CheXzero preprocessing and prompts must match its pinned contract.")
    elif model_id in XRV_VARIANTS:
        if (
            version != "engineering-protocol-0.2.0"
            or cohort_format != "prepared_manifest"
            or model.get("variant") != XRV_VARIANTS[model_id]
            or model.get("checkpoint_id") != f"{XRV_VARIANTS[model_id]}-densenet121-d121-tw-lr001-rot45-tr15-sc15-seed0-best.pt"
            or model.get("preprocessing") != (NIH_PREPROCESSING_CONTRACT if is_nih else XRV_PREPROCESSING)
            or model.get("native_label_by_output") != XRV_NATIVE_LABELS
            or model.get("label_map_reviewed") is not True
            or model.get("label_map_sha256") != output_mapping_sha256(PRIMARY_LABELS, XRV_NATIVE_LABELS)
        ):
            raise EngineeringRunError("XRV requires the pinned format-specific transform, exact variant and reviewed output-map fingerprint.")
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
            "chexpert": {"chexzero": "PRETRAIN_DEVELOPMENT", "chexzero_published_ensemble_10": "PRETRAIN_DEVELOPMENT", "medclip": "PRETRAIN_DEVELOPMENT", "cxr_clip": "REPORTED_TEST", "torchxrayvision_mimic_ch": "UNKNOWN", "torchxrayvision_mimic_nb": "UNKNOWN"},
            "mimic_cxr_jpg_v2_1_0": {name: "PRETRAIN_DEVELOPMENT" for name in expected_commits},
            "nih_chestxray14": {name: "UNKNOWN" for name in XRV_VARIANTS},
            "padchest": {"chexzero": "REPORTED_TEST", "chexzero_published_ensemble_10": "REPORTED_TEST", "medclip": "UNKNOWN", "cxr_clip": "UNKNOWN", "torchxrayvision_mimic_ch": "UNKNOWN", "torchxrayvision_mimic_nb": "UNKNOWN"},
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
    if version == "engineering-protocol-0.2.0" and model.get("lineage_evidence_granularity") not in (
        "checkpoint_specific", "publication_family", "unknown",
    ):
        raise EngineeringRunError("Declare the evidence granularity for this exact model/dataset pair.")
    expected_method = {
        "chexzero": "unscaled_positive_negative_prompt_softmax",
        "chexzero_published_ensemble_10": "unscaled_positive_negative_prompt_softmax_ensemble_mean",
        "medclip": "scaled_similarity_logits",
        "cxr_clip": "binary_prompt_softmax",
        "torchxrayvision_mimic_ch": "uncalibrated_sigmoid_raw_logit",
        "torchxrayvision_mimic_nb": "uncalibrated_sigmoid_raw_logit",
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
        torch.cuda.init()
        torch.cuda.reset_peak_memory_stats(execution["device"])
    model_config = config["model"]
    if model_config["registry_id"] == "chexzero":
        from .adapters.chexzero import CheXzeroModel
        return CheXzeroModel(
            source_dir, checkpoint_path, model_config["checkpoint_sha256"],
            device=execution["device"], threads=execution["threads"],
        )
    if model_config["registry_id"] == "chexzero_published_ensemble_10":
        from .adapters.chexzero import CheXzeroEnsembleModel
        return CheXzeroEnsembleModel(
            source_dir, checkpoint_path, model_config["checkpoint_sha256"],
            device=execution["device"], threads=execution["threads"],
        )
    if model_config["registry_id"] in XRV_VARIANTS:
        from .adapters.torchxrayvision import TorchXRayVisionModel
        return TorchXRayVisionModel(
            checkpoint_path, model_config["checkpoint_sha256"],
            variant=model_config["variant"], labels=PRIMARY_LABELS,
            native_label_by_output=model_config["native_label_by_output"],
            label_map_reviewed=model_config["label_map_reviewed"],
            label_map_sha256=model_config["label_map_sha256"],
            device=execution["device"], threads=execution["threads"],
            source_dir=source_dir if config["dataset"].get("unit") == "image" else None,
            record_timing=execution.get("profile_forward_timing") is True,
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
    is_nih = dataset["registry_id"] == "nih_chestxray14"
    access = "public_attribution_nih" if is_nih else "user-reported"
    if location.get("authorized_access") != access:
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
                expected_studies=dataset.get("expected_studies"), unit="image" if is_nih else "study",
                expected_selection_rule_sha256=dataset.get("selection_rule_sha256"),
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
        if dataset["selection"] == "one_frontal_per_study" and (
            len(cases) != dataset["expected_studies"]
            or len({case["study"] for case in cases}) != dataset["expected_studies"]
            or audit.get("selection_rule_sha256") != dataset.get("selection_rule_sha256", "").lower()
        ):
            raise EngineeringRunError("The prepared cohort does not contain exactly one image per study under the frozen selection rule.")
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


def _validate_model_image_format(model_id: str, cases: list[dict], dataset_id: str | None = None) -> None:
    """Reject a model/cohort format mismatch before loading any checkpoint."""
    expected = "png16_grayscale" if model_id in XRV_VARIANTS else "jpeg"
    if dataset_id == "nih_chestxray14" and model_id in XRV_VARIANTS:
        expected = "png8_grayscale"
    if any(case.get("image_format", "jpeg") != expected for case in cases):
        raise EngineeringRunError("The selected cohort image format does not match the model input contract.")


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
    unit = "study" if "studies" in counts else "image"
    lines = [
        f"# {model_id} development-engineering run", "",
        f"Selected frontal images: {counts['selected_images']}; {unit} observations: {counts.get('studies', counts['selected_images'])}; patients: {counts['patients']}.",
        "", f"Score contract: {score_semantics}; observation unit: {unit}.",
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
    approved_protocol_sha256: str, progress_dir: Path | None = None,
) -> dict:
    """Execute a frozen development protocol and save a new evidence directory.

    Patient, study and image keys are local HMAC pseudonyms. Input paths are not
    written to prediction tables, reports or manifests. An existing output is
    never overwritten. Failed runs retain a sanitized failure record. Execution
    is supported only on Linux. With a private progress directory, verified
    batches can be reused in a new output directory after interruption.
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
        _validate_model_image_format(config["model"]["registry_id"], cases, config["dataset"]["registry_id"])
        model = _create_model(Path(source_dir), Path(checkpoint_path), config)
        if model.checkpoint_sha256.lower() != config["model"]["checkpoint_sha256"].lower():
            raise EngineeringRunError("The model reports an unexpected checkpoint fingerprint.")
        score_probabilities = config["model"]["registry_id"] in {
            "chexzero", "chexzero_published_ensemble_10", "cxr_clip",
        }
        score_semantics = config["evaluation"]["probability_method"]
        if (
            tuple(getattr(model, "labels", PRIMARY_LABELS)) != PRIMARY_LABELS
            or getattr(model, "probabilities", score_probabilities) is not score_probabilities
            or getattr(model, "score_semantics", score_semantics) != score_semantics
        ):
            raise EngineeringRunError("The adapter output contract does not match the frozen protocol.")
        key = _private_key(Path(key_file))
        if progress_dir is not None and config["execution"].get("deterministic_algorithms") is not True:
            raise EngineeringRunError("Recoverable inference requires an explicit deterministic execution contract.")
        from .inference_progress import PredictionProgress, progress_identity

        implementation = _implementation_sources()
        execution = dict(config["execution"], software_versions=_software_versions())
        identity = progress_identity({
            "protocol": actual_protocol_sha256, "data_audit": data_audit,
            "key": hashlib.sha256(key).hexdigest(), "implementation": implementation,
            "model_sources": model.source_hashes, "execution": execution,
            "machine": platform.node(), "machine_type": platform.machine(),
        }) if progress_dir is not None else None
        progress = PredictionProgress(progress_dir, identity) if identity is not None else None
        output_dir.mkdir(parents=True, exist_ok=False)
    except EngineeringRunError:
        raise
    except (OSError, RuntimeError, ValueError, TypeError, ImportError):
        raise EngineeringRunError("Engineering preflight failed; no performance result was produced.") from None

    run_id = "cxr-engineering-" + (identity[:16] if identity else secrets.token_hex(8))
    started = datetime.now(timezone.utc).isoformat()
    config_hash = hashlib.sha256(config_bytes).hexdigest()
    canonical_config_hash = hashlib.sha256(canonical_config_bytes).hexdigest()
    dataset = config["dataset"]
    prepared = dataset.get("format") == "prepared_manifest"
    dataset_id = dataset["registry_id"]
    image_unit = dataset.get("unit") == "image"
    unit = "image" if image_unit else "study"
    reference_field = "label_manifest_sha256" if prepared else "label_csv_sha256"
    reference_hash = dataset["manifest_sha256"] if prepared else dataset["csv_sha256"]
    manifest = {
        "schema_version": "engineering-run-0.4.0",
        "run_id": run_id,
        "status": "running",
        "started_at_utc": started,
        "purpose": "development_engineering",
        "independent_external_claim": False,
        "configuration_sha256": config_hash,
        "canonical_configuration_sha256": canonical_config_hash,
        "implementation": implementation,
        "dataset": {
            "registry_id": dataset_id, "variant": dataset["variant"] if prepared else "CheXpert-v1.0-small",
            "split": dataset["split"], "lineage_state": dataset.get("lineage_state", "PRETRAIN_DEVELOPMENT"),
            "selection_rule_sha256": dataset.get("selection_rule_sha256"),
            reference_field: reference_hash,
            "image_inventory_sha256": data_audit["image_audit"]["inventory_sha256"],
            "source_image_inventory_sha256": data_audit.get("source_image_inventory_sha256", data_audit["image_audit"]["inventory_sha256"]),
            "source": dataset["source"] if prepared else "Local Kaggle mirror; Stanford archive equivalence is not established.",
            **({"label_map_sha256": dataset["label_map_sha256"], "label_map_reviewed": True} if prepared else {}),
        },
        "model": {
            "registry_id": config["model"]["registry_id"], "checkpoint_id": config["model"].get("checkpoint_id"),
            "checkpoint_sha256": model.checkpoint_sha256,
            "source_commit": config["model"]["source_commit"],
            "lineage_evidence_granularity": config["model"].get("lineage_evidence_granularity", "unknown"),
            "source_hashes": model.source_hashes,
            "score_semantics": score_semantics,
            "probabilities": score_probabilities,
        },
        "task": {
            "primary_native_labels": list(PRIMARY_LABELS),
            "selection": dataset.get("selection", "all_frontal"),
            "selection_rule_sha256": dataset.get("selection_rule_sha256"),
            "aggregation": dataset["aggregation"],
            **({"unit": "image"} if image_unit else {}),
            "reference_policy": "Require binary primary labels; preserve the fingerprinted reference contract.",
        },
        "preprocessing": config["model"].get("preprocessing"),
        "execution": execution,
        "pseudonym_key_sha256": hashlib.sha256(key).hexdigest(),
        "recovery": {
            "resume_supported": progress is not None,
            "progress_identity_sha256": identity,
            "analysis_requires_status": "complete",
            "incomplete_run_action": "retain_directory_and_choose_a_new_output_path",
        },
        "artifacts": {},
    }
    start_time = time.perf_counter()
    previous_signal_handlers = _install_run_signal_handlers()
    try:
        _write_json(output_dir / "configuration.json", config)
        with (output_dir / "configuration.yaml").open("xb") as stream:
            stream.write(config_bytes)
        _write_json(output_dir / "data-audit.json", data_audit)
        _write_json(output_dir / "run-manifest.json", manifest)
        image_records = []
        groups: dict[str, list[dict]] = {}
        batch_size = config["execution"]["batch_size"]
        reused_batches = computed_batches = 0
        validated_batch_images = 0
        for offset in range(0, len(cases), batch_size):
            batch = cases[offset:offset + batch_size]
            batch_identity = progress_identity([
                [case.get("case_id", case.get("relative")), case["image_sha256"],
                 case["study"], case["patient"], case["references"]] for case in batch
            ]) if progress is not None else None
            scores = progress.load(offset, batch_identity) if progress is not None else None
            cached = scores is not None
            if not cached:
                scores = model.predict_images(
                    [case["path"] for case in batch],
                    expected_sha256=[case["image_sha256"] for case in batch],
                    **({"image_format": "png8_grayscale"} if image_unit else {}),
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
                study_id = None if image_unit else _pseudonym(key, dataset_id + "-study-v1", case["study"])
                record = {
                    "schema_version": "engineering-prediction-0.1.0",
                    "run_id": run_id, "unit": "image",
                    "case_id": _pseudonym(key, dataset_id + "-image-v1", case["case_id"] if prepared else case["relative"]),
                    "patient_group_id": _pseudonym(key, dataset_id + "-patient-v1", case["patient"]),
                    **({"study_id": study_id} if not image_unit else {}),
                    "image_sha256": case["image_sha256"],
                    "source_image_sha256": case.get("source_image_sha256", case["image_sha256"]),
                    "model_id": config["model"]["registry_id"], "dataset_id": dataset_id,
                    "view": case.get("view", "frontal"), "view_detail": case.get("view_detail"),
                    "outputs": [
                        {"label_id": label, "score": float(value), "probability": float(value) if score_probabilities else None,
                         "reference_label": reference}
                        for label, value, reference in zip(PRIMARY_LABELS, values, case["references"])
                    ],
                }
                image_records.append(record)
                if not image_unit:
                    groups.setdefault(study_id, []).append(record)
            validated_batch_images += len(batch)
            if cached:
                reused_batches += 1
            else:
                computed_batches += 1
                if progress is not None:
                    progress.publish(offset, batch_identity, [[float(value) for value in row] for row in scores])
        manifest["recovery"].update(reused_batches=reused_batches, computed_batches=computed_batches,
                                     validated_images=validated_batch_images,
                                     **({"completed_studies": len(groups)} if not image_unit else {}))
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
        if not image_unit and len(study_records) != config["dataset"]["expected_studies"]:
            raise EngineeringRunError("Output study count violates the frozen complete-coverage contract.")
        outputs = [("image-predictions.jsonl", image_records)]
        if not image_unit:
            outputs.append(("study-predictions.jsonl", study_records))
        observations = image_records if image_unit else study_records
        for filename, records in outputs:
            with (output_dir / filename).open("x", encoding="utf-8") as stream:
                for record in records:
                    stream.write(json.dumps(record, allow_nan=False, separators=(",", ":")) + "\n")
        metrics = {
            label: summarize_binary(
                [record["outputs"][index]["reference_label"] for record in observations],
                [record["outputs"][index]["score"] for record in observations],
                probabilities=score_probabilities, bins=config["evaluation"]["calibration_bins"],
            )
            for index, label in enumerate(PRIMARY_LABELS)
        }
        counts = {
            "selected_images": len(image_records), **({"studies": len(study_records)} if not image_unit else {}),
            "patients": len({record["patient_group_id"] for record in observations}),
        }
        _write_json(output_dir / "metrics.json", {
            "run_id": run_id, "unit": unit, "counts": counts,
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
            resource_usage=_resource_usage(config["execution"]["device"]),
        )
        if config["execution"].get("profile_forward_timing") is True and hasattr(model,"forward_profile"):
            manifest["model_forward_profile"] = model.forward_profile()
        cohort_projection = sorted(
            [
                {"source_image_sha256": item["source_image_sha256"],
                 "patient_group_id": item["patient_group_id"],
                 **({"case_id": item["case_id"]} if image_unit else {"study_id": item["study_id"]}),
                 "view": item["view"], "view_detail": item["view_detail"],
                 "references": [entry["reference_label"] for entry in item["outputs"]]}
                for item in image_records
            ],
            key=lambda item: (item["source_image_sha256"], item["case_id"] if image_unit else item["study_id"]),
        )
        manifest["cohort_sha256"] = hashlib.sha256(_json_bytes(cohort_projection)).hexdigest()
        manifest["artifacts"] = {
            path.name: {"sha256": _digest(path), "bytes": path.stat().st_size}
            for path in sorted(output_dir.iterdir()) if path.name != "run-manifest.json"
        }
        temporary = output_dir / "run-manifest.complete.json"
        _write_json(temporary, manifest)
        temporary.replace(output_dir / "run-manifest.json")
        result = {
            "run_id": run_id, "status": "complete", "counts": counts,
            "configuration_sha256": config_hash, "manifest_sha256": _digest(output_dir / "run-manifest.json"),
            "artifacts": sorted(manifest["artifacts"]), "metrics": metrics,
            "claim_scope": "Development engineering on the declared cohort; no independent external validation.",
        }
        _restore_run_signal_handlers(previous_signal_handlers)
        return result
    except (Exception, KeyboardInterrupt) as error:
        # Preserve the failed run, but never serialize an exception that may
        # contain source paths, third-party output or patient identifiers.
        if "groups" in locals():
            manifest["recovery"].update(reused_batches=reused_batches, computed_batches=computed_batches,
                                         validated_images=validated_batch_images, observed_studies=len(groups))
        terminal_status = "interrupted" if isinstance(error, (InterruptedError, KeyboardInterrupt)) else "failed"
        try:
            _write_json(output_dir / "failure.json", {
                "run_id": run_id, "status": terminal_status,
                "reason": "Engineering inference did not complete; no benchmark result is available.",
            })
            manifest["status"] = terminal_status
            manifest["runtime_seconds"] = time.perf_counter() - start_time
            manifest["finished_at_utc"] = datetime.now(timezone.utc).isoformat()
            manifest["resource_usage"] = _resource_usage(config["execution"]["device"])
            temporary = output_dir / f"run-manifest.{terminal_status}.json"
            _write_json(temporary, manifest)
            temporary.replace(output_dir / "run-manifest.json")
        except OSError:
            pass
        finally:
            _restore_run_signal_handlers(previous_signal_handlers)
        if terminal_status == "interrupted":
            raise EngineeringRunError("Engineering inference was interrupted; retain this directory and choose a new output path.") from None
        raise EngineeringRunError("Engineering inference failed; inspect the sanitized local failure record.") from None
