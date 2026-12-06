"""Offline assets and restricted checkpoint loading shared by prepared adapters.

Importing this module never imports a model framework, opens an image or loads
weights. Runtime construction is an explicit action of the experiment runner.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
import hashlib
import io
import json
import math
from pathlib import Path, PurePosixPath
import re
from typing import Any


PRIMARY_LABELS = ("Atelectasis", "Cardiomegaly", "Consolidation", "Edema", "Pleural Effusion")
ASSET_SCHEMA = "model-assets-0.1.0"


class ModelContractError(ValueError):
    """An actionable contract failure whose message omits clinical filenames."""


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def require_sha256(value: str) -> str:
    if not isinstance(value, str) or re.fullmatch(r"[a-fA-F0-9]{64}", value) is None:
        raise ModelContractError("Freeze a complete SHA-256 for every required artifact.")
    return value.lower()


def verified_bytes(path: Path, expected: str) -> bytes:
    expected = require_sha256(expected)
    try:
        payload = Path(path).read_bytes()
    except (OSError, RuntimeError):
        raise ModelContractError("A required local asset is missing or unreadable; stage the frozen assets first.") from None
    if sha256_bytes(payload) != expected:
        raise ModelContractError("A local artifact differs from its frozen SHA-256; restore the staged artifact.")
    return payload


def validate_execution(device: str, threads: int) -> None:
    if not isinstance(device, str) or re.fullmatch(r"cpu|cuda(?::(?:0|[1-9][0-9]*))?", device) is None:
        raise ModelContractError("Choose an explicit cpu or cuda[:index] device; automatic fallback is disabled.")
    if type(threads) is not int or not 1 <= threads <= 64:
        raise ModelContractError("Thread count must be an integer from 1 to 64.")


def _plain(value: Any) -> Any:
    """Copy only bounded JSON-compatible configuration, never executable objects."""
    try:
        payload = json.dumps(value, allow_nan=False, sort_keys=True, separators=(",", ":"))
        if len(payload) > 1024 * 1024:
            raise ValueError
        return json.loads(payload)
    except (TypeError, ValueError, RecursionError):
        raise ModelContractError("The asset configuration must contain bounded primitive JSON/YAML values.") from None


def _relative_path(value: str) -> PurePosixPath:
    if not isinstance(value, str) or not value or "\\" in value:
        raise ModelContractError("Asset paths must be nonempty relative POSIX paths.")
    path = PurePosixPath(value)
    if path.is_absolute() or any(p in (".", "..") for p in value.split("/")):
        raise ModelContractError("Asset paths must stay inside the staged asset directory.")
    return path


def _inside(root: Path, relative: str) -> Path:
    path = root.joinpath(*_relative_path(relative).parts)
    try:
        path.resolve().relative_to(root.resolve())
    except (OSError, RuntimeError, ValueError):
        raise ModelContractError("A staged asset path escapes its declared directory.") from None
    return path


@dataclass(frozen=True)
class AssetContract:
    config: dict[str, Any]
    text_dir: Path
    source_hashes: dict[str, str]


def load_assets(
    asset_config: Path | Mapping[str, Any], *, family: str, source_commit: str,
    source_hashes: Mapping[str, str], preprocessing_profile: str, adapter_file: str,
) -> AssetContract:
    """Validate every local dependency before importing torch or constructing models."""
    if isinstance(asset_config, Mapping):
        config = _plain(dict(asset_config))
        base = None
        payload = json.dumps(config, sort_keys=True, separators=(",", ":")).encode()
    else:
        try:
            path = Path(asset_config)
            payload = path.read_bytes()
            if len(payload) > 1024 * 1024:
                raise ValueError
            import yaml
            config = _plain(yaml.safe_load(payload))
            base = path.resolve().parent
        except (OSError, RuntimeError, TypeError, ValueError):
            raise ModelContractError("Cannot read the bounded local YAML/JSON asset configuration.") from None
        except ImportError:
            raise ModelContractError("Install the package dependencies to read the asset configuration.") from None
        except Exception:
            raise ModelContractError("The local asset configuration is not valid safe YAML/JSON.") from None
    if not isinstance(config, dict) or config.get("schema_version") != ASSET_SCHEMA:
        raise ModelContractError("Use the model-assets-0.1.0 asset schema.")
    if config.get("status") != "frozen":
        raise ModelContractError("Asset configuration is draft; stage, inspect and fingerprint assets before freezing it.")
    if config.get("family") != family or config.get("source_commit") != source_commit:
        raise ModelContractError("Asset family/source commit does not match the pinned adapter.")
    if config.get("official_source_sha256") != dict(source_hashes):
        raise ModelContractError("Freeze the exact reviewed official-source SHA-256 manifest for this adapter.")
    if config.get("variant") != "resnet50":
        raise ModelContractError("This prepared adapter supports only the reviewed ResNet50 variant.")
    if config.get("preprocessing_profile") != preprocessing_profile:
        raise ModelContractError("Choose the adapter's reviewed, source-specific preprocessing profile.")
    if config.get("labels") != list(PRIMARY_LABELS):
        raise ModelContractError("Freeze the five native labels in the documented adapter order.")
    if config.get("text_encoder_id") != "emilyalsentzer/Bio_ClinicalBERT" or not isinstance(config.get("text_encoder_revision"), str) or re.fullmatch(r"[a-fA-F0-9]{40}", config["text_encoder_revision"]) is None:
        raise ModelContractError("Freeze the Bio_ClinicalBERT config/tokenizer revision as a full source commit.")

    roots = {}
    for name in ("asset_root", "source_dir"):
        value = config.get(name)
        if not isinstance(value, str) or not value:
            raise ModelContractError("Declare explicit local asset_root and source_dir directories.")
        root = Path(value)
        if not root.is_absolute():
            if base is None:
                raise ModelContractError("Mapping asset configurations require absolute local directories.")
            root = base / root
        roots[name] = root.resolve()
    frozen = {"asset_config": sha256_bytes(payload)}
    for name, digest in source_hashes.items():
        verified_bytes(_inside(roots["source_dir"], name), digest)
        frozen[f"official/{name}"] = require_sha256(digest)

    text_rel = config.get("text_encoder_dir")
    text_dir = _inside(roots["asset_root"], text_rel)
    files = config.get("files")
    if not isinstance(files, dict) or not files:
        raise ModelContractError("List and fingerprint every local text config/tokenizer file.")
    actual = set()
    try:
        for path in text_dir.rglob("*"):
            if path.is_file():
                path.resolve().relative_to(roots["asset_root"])
                actual.add(path.relative_to(roots["asset_root"]).as_posix())
    except (OSError, ValueError, RuntimeError):
        raise ModelContractError("Cannot inventory the staged local text assets safely.") from None
    if actual != set(files):
        raise ModelContractError("Text asset inventory differs from the frozen manifest; include every local file.")
    required = {f"{text_rel}/{name}" for name in ("config.json", "tokenizer_config.json", "vocab.txt")}
    if not required.issubset(files):
        raise ModelContractError("Stage local BERT config.json, tokenizer_config.json and vocab.txt with SHA-256 values.")
    for name, digest in files.items():
        verified_bytes(_inside(roots["asset_root"], name), digest)
        frozen[f"asset/{name}"] = require_sha256(digest)
    for name, path in (("adapter", Path(adapter_file)), ("model_contract", Path(__file__))):
        frozen[f"native/{name}.py"] = sha256_bytes(path.read_bytes())
    return AssetContract(config, text_dir, frozen)


def validate_prompts(config: Mapping[str, Any], *, paired: bool = False) -> dict[str, list[str]]:
    prompts = config.get("prompts")
    if not isinstance(prompts, dict) or set(prompts) != set(PRIMARY_LABELS):
        raise ModelContractError("Freeze an explicit prompt list for each native label.")
    for label in PRIMARY_LABELS:
        values = prompts[label]
        if not isinstance(values, list) or not 1 <= len(values) <= 10000 or any(not isinstance(p, str) or not p.strip() or len(p) > 4096 for p in values):
            raise ModelContractError("Prompts must be bounded nonempty strings in explicit class order.")
        if paired and values != [f"No {label}", label]:
            raise ModelContractError("The reviewed CXR-CLIP binary profile requires [No label, label] per class.")
    return {label: prompts[label] for label in PRIMARY_LABELS}


def load_tensor_state(torch: Any, payload: bytes, *, suffix: str, family: str, model_config: dict | None = None, text_max_length: int | None = None) -> dict:
    """Load tensor-only data; never retry with unrestricted pickle or allowlists."""
    try:
        if suffix.lower() == ".safetensors":
            from safetensors.torch import load
            state = load(payload)
        else:
            state = torch.load(io.BytesIO(payload), map_location="cpu", weights_only=True)
        if family == "cxr_clip" and isinstance(state, dict) and "model" in state:
            if "config" in state:
                embedded = _plain(state["config"])
                if not isinstance(embedded, dict) or embedded.get("model") != model_config:
                    raise ModelContractError("Checkpoint model config differs from the frozen primitive sidecar.")
                if embedded.get("base", {}).get("text_max_length") != text_max_length:
                    raise ModelContractError("Checkpoint text context differs from the frozen sidecar.")
            state = state["model"]
        if not isinstance(state, dict) or not state or any(not isinstance(k, str) or not isinstance(v, torch.Tensor) for k, v in state.items()):
            raise ModelContractError("Expected a complete, plain tensor state dictionary for this model.")
        return state
    except ModelContractError:
        raise
    except ImportError:
        raise ModelContractError("Install safetensors in the isolated model environment for this checkpoint format.") from None
    except Exception:
        raise ModelContractError("Restricted tensor loading failed. Stage a tensor-only safetensors/state_dict export and primitive JSON config; unrestricted pickle is disabled.") from None


def preserve_legacy_bert_position_ids(bert, state, key: str) -> None:
    """Retain the exact deterministic buffer persisted by older Transformers."""
    if key not in state:
        return
    import torch

    observed = state[key]
    embeddings = bert.embeddings
    expected = embeddings.position_ids
    if observed.shape != expected.shape or observed.dtype != expected.dtype or not torch.equal(observed, expected):
        raise ModelContractError("The legacy BERT position index does not match the pinned architecture.")
    embeddings.register_buffer("position_ids", expected, persistent=True)

def runtime_dependencies(device: str, threads: int, text_dir: Path):
    """Local BERT architecture and tokenizer, with no pretrained weight fetch."""
    try:
        import torch
        import torchvision
        from transformers import AutoConfig, AutoTokenizer, BertModel
        torch.set_num_threads(threads)
        selected = torch.device(device)
        if selected.type == "cuda" and (not torch.cuda.is_available() or (selected.index is not None and selected.index >= torch.cuda.device_count())):
            raise ModelContractError("The explicitly requested CUDA device is unavailable; choose a valid device explicitly.")
        bert_config = AutoConfig.from_pretrained(str(text_dir), local_files_only=True, trust_remote_code=False)
        if bert_config.model_type != "bert" or bert_config.hidden_size != 768 or bert_config.num_hidden_layers < 2:
            raise ModelContractError("The frozen text config is incompatible with the reviewed Bio_ClinicalBERT adapter.")
        tokenizer = AutoTokenizer.from_pretrained(str(text_dir), local_files_only=True, trust_remote_code=False, use_fast=False)
        return torch, torchvision, BertModel, bert_config, tokenizer, selected
    except ModelContractError:
        raise
    except ImportError:
        raise ModelContractError("Install compatible torch, torchvision and transformers in the documented isolated model environment.") from None
    except Exception:
        raise ModelContractError("Local-only BERT config/tokenizer initialization failed; complete the staged text assets and dependency lock.") from None


def validate_batch(paths: Sequence[Path], expected_sha256: Sequence[str] | None) -> None:
    if not paths:
        raise ModelContractError("An inference batch must contain at least one image.")
    if expected_sha256 is not None:
        if len(expected_sha256) != len(paths):
            raise ModelContractError("Every selected image needs exactly one frozen SHA-256.")
        for value in expected_sha256:
            require_sha256(value)


def image_bytes(path: Path, expected_sha256: str | None) -> bytes:
    try:
        data = verified_bytes(path, expected_sha256) if expected_sha256 is not None else Path(path).read_bytes()
    except OSError:
        raise ModelContractError("Unable to read a selected inference image.") from None
    if len(data) > 64 * 1024 * 1024 or not data.startswith(b"\xff\xd8\xff"):
        raise ModelContractError("Expected a bounded original JPEG image.")
    return data


def checked_rows(rows: Any, batch_size: int, *, probabilities: bool) -> list[list[float]]:
    if not isinstance(rows, list) or len(rows) != batch_size:
        raise ModelContractError("Model output batch size differs from the requested input batch.")
    if any(not isinstance(row, list) or len(row) != len(PRIMARY_LABELS) or any(isinstance(v, bool) or not isinstance(v, (float, int)) or not math.isfinite(v) or (probabilities and not 0 <= v <= 1) for v in row) for row in rows):
        raise ModelContractError("Model scores must be finite and match the five-label output contract.")
    return [[float(v) for v in row] for row in rows]
