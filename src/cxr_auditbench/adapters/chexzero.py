"""Pinned CheXzero single-checkpoint inference for development engineering."""

from __future__ import annotations

import gc
import hashlib
import io
import json
from pathlib import Path
import re
import types
from typing import Sequence


PRIMARY_LABELS = ("Atelectasis", "Cardiomegaly", "Consolidation", "Edema", "Pleural Effusion")
SOURCE_COMMIT = "5c341db0fe0db2f663a2c136c7120a8b303f1d11"
SOURCE_HASHES = {
    "model.py": "e71725f5690d9f0724d3dfc5dc80e7c10f9e39662ec06c8875de9f154b128c1f",
    "simple_tokenizer.py": "c6c554c66cf1d2d5837a89c23a3ce6ce6076dce3469386d0ece6eb775856787f",
    "bpe_simple_vocab_16e6.txt.gz": "924691ac288e54409236115652ad4aa250f48203de50a9e4722a6ecd48d6804a",
}
ENSEMBLE_AGGREGATION_SOURCE_SHA256 = "010725cda6bba7996946ce0aa826fcd8223bff293f8596ca5cb234fafe2ae548"
PUBLISHED_ENSEMBLE_MEMBERS = tuple(sorted((
    "best_64_0.0001_original_17000_0.863.pt",
    "best_128_5e-05_original_22000_0.855.pt",
    "best_64_0.0001_original_35000_0.864.pt",
    "best_64_5e-05_original_18000_0.862.pt",
    "best_128_0.0002_original_8000_0.857.pt",
    "best_64_5e-05_original_22000_0.864.pt",
    "best_64_5e-05_original_16000_0.858.pt",
    "best_128_0.0002_original_15000_0.859.pt",
    "best_64_0.0002_original_23000_0.854.pt",
    "best_64_0.0001_original_16000_0.861.pt",
)))


class CheXzeroError(ValueError):
    """A model/input failure with no clinical identifier in its message."""


def _verified_bytes(path: Path, expected: str) -> bytes:
    if not isinstance(expected, str) or not re.fullmatch(r"[a-fA-F0-9]{64}", expected):
        raise CheXzeroError("A complete SHA-256 fingerprint is required.")
    try:
        data = Path(path).read_bytes()
    except (OSError, RuntimeError):
        raise CheXzeroError("A required model or input file cannot be read.") from None
    if hashlib.sha256(data).hexdigest() != expected.lower():
        raise CheXzeroError("A required file does not match its frozen SHA-256.")
    return data


def preprocess_jpeg(path: Path, *, expected_sha256: str | None = None):
    """Adapt the authors' OpenCV/PIL 320px path and un-antialiased tensor resize."""
    try:
        import cv2
        import numpy as np
        from PIL import Image
        import torch
        if expected_sha256 is not None:
            encoded = _verified_bytes(path, expected_sha256)
        else:
            encoded = Path(path).read_bytes()
        if len(encoded) > 64 * 1024 * 1024 or not encoded.startswith(b"\xff\xd8\xff"):
            raise CheXzeroError("Expected a bounded original JPEG input.")
        bgr = cv2.imdecode(np.frombuffer(encoded, dtype=np.uint8), cv2.IMREAD_COLOR)
        if bgr is None:
            raise CheXzeroError("Unable to decode the selected inference image.")
        rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
        image = Image.fromarray(rgb)
        ratio = 320.0 / max(image.size)
        size = tuple(int(dimension * ratio) for dimension in image.size)
        if min(size) < 1:
            raise CheXzeroError("Selected image has unsupported aspect ratio.")
        resized = image.resize(size, Image.Resampling.LANCZOS)
        square = Image.new("L", (320, 320))
        square.paste(resized, ((320 - size[0]) // 2, (320 - size[1]) // 2))
        pixels = np.asarray(square, dtype=np.float32).copy()
        tensor = torch.from_numpy(pixels).unsqueeze(0).repeat(3, 1, 1)
        tensor = (tensor - 101.48761) / 83.43944
        result = torch.nn.functional.interpolate(
            tensor.unsqueeze(0), size=(224, 224), mode="bicubic",
            align_corners=False, antialias=False,
        )[0]
        if not torch.isfinite(result).all():
            raise CheXzeroError("Preprocessing produced non-finite pixels.")
        return result
    except CheXzeroError:
        raise
    except ImportError:
        raise CheXzeroError("Install the inference extra before running CheXzero.") from None
    except Exception:
        raise CheXzeroError("Unable to preprocess the selected inference image.") from None


def _source_module(name: str, payload: bytes, path: Path):
    module = types.ModuleType(name)
    module.__file__ = str(path)
    exec(compile(payload, str(path), "exec"), module.__dict__)
    return module


class CheXzeroModel:
    """Load only the pinned source and a fingerprinted tensor state dictionary."""
    labels = PRIMARY_LABELS
    probabilities = True
    score_semantics = "unscaled_positive_negative_prompt_softmax"

    def __init__(
        self, source_dir: Path, checkpoint_path: Path, checkpoint_sha256: str,
        device: str = "cpu", threads: int = 4,
    ):
        if not isinstance(device, str) or not (
            device in ("cpu", "mps") or re.fullmatch(r"cuda(?::(?:0|[1-9][0-9]*))?", device)
        ):
            raise CheXzeroError("Choose an explicit CPU, MPS or CUDA device.")
        if type(threads) is not int or not 1 <= threads <= 64:
            raise CheXzeroError("Thread count must be an integer from 1 to 64.")
        self.source_hashes = dict(SOURCE_HASHES)
        source_dir = Path(source_dir)
        payloads = {
            name: _verified_bytes(source_dir / name, digest)
            for name, digest in SOURCE_HASHES.items()
        }
        checkpoint = _verified_bytes(checkpoint_path, checkpoint_sha256)
        self.checkpoint_sha256 = checkpoint_sha256.lower()
        try:
            import torch
            torch.set_num_threads(threads)
            self.device = torch.device(device)
            if device == "mps" and not torch.backends.mps.is_available():
                raise CheXzeroError("MPS is unavailable; choose CPU explicitly.")
            if self.device.type == "cuda":
                if not torch.cuda.is_available():
                    raise CheXzeroError("The requested CUDA runtime is unavailable; there is no CPU fallback.")
                if self.device.index is not None and self.device.index >= torch.cuda.device_count():
                    raise CheXzeroError("The requested CUDA device index is unavailable.")
            model_module = _source_module(
                "_cxr_chexzero_model", payloads["model.py"], source_dir / "model.py",
            )
            tokenizer_module = _source_module(
                "_cxr_chexzero_tokenizer", payloads["simple_tokenizer.py"],
                source_dir / "simple_tokenizer.py",
            )
            state = torch.load(io.BytesIO(checkpoint), map_location="cpu", weights_only=True)
            if not isinstance(state, dict) or not state or any(
                not isinstance(key, str) or not isinstance(value, torch.Tensor)
                for key, value in state.items()
            ):
                raise CheXzeroError("Expected a plain tensor state dictionary.")
            self.model = model_module.build_model(state).float().eval().to(self.device)
            if self.model.context_length != 77 or self.model.visual.input_resolution != 224:
                raise CheXzeroError("Checkpoint dimensions do not match the pinned engineering contract.")
            tokenizer = tokenizer_module.SimpleTokenizer(
                bpe_path=str(source_dir / "bpe_simple_vocab_16e6.txt.gz")
            )
            texts = [label for label in PRIMARY_LABELS] + [f"no {label}" for label in PRIMARY_LABELS]
            tokens = torch.zeros((len(texts), 77), dtype=torch.long)
            for index, text in enumerate(texts):
                sequence = [
                    tokenizer.encoder["<|startoftext|>"],
                    *tokenizer.encode(text),
                    tokenizer.encoder["<|endoftext|>"],
                ]
                if len(sequence) > 77:
                    raise CheXzeroError("Prompt exceeds the frozen tokenizer context.")
                tokens[index, :len(sequence)] = torch.tensor(sequence, dtype=torch.long)
            with torch.inference_mode():
                features = self.model.encode_text(tokens.to(self.device))
                self.text_features = features / features.norm(dim=-1, keepdim=True)
            if not torch.isfinite(self.text_features).all():
                raise CheXzeroError("Text embeddings contain non-finite values.")
        except CheXzeroError:
            raise
        except ImportError:
            raise CheXzeroError("Install the inference extra before loading CheXzero.") from None
        except Exception:
            raise CheXzeroError("Unable to load the pinned CheXzero tensor checkpoint.") from None

    def predict_images(
        self, paths: Sequence[Path], *, expected_sha256: Sequence[str] | None = None,
    ) -> list[list[float]]:
        import torch
        if not paths:
            raise CheXzeroError("An inference batch must contain at least one image.")
        if expected_sha256 is not None and len(expected_sha256) != len(paths):
            raise CheXzeroError("Every selected image needs exactly one frozen fingerprint.")
        batch = torch.stack([
            preprocess_jpeg(path, expected_sha256=expected_sha256[index] if expected_sha256 is not None else None)
            for index, path in enumerate(paths)
        ]).to(self.device)
        try:
            with torch.inference_mode():
                features = self.model.encode_image(batch)
                features = features / features.norm(dim=-1, keepdim=True)
                cosine = features @ self.text_features.T
                # Matches exp(cos_positive)/(exp(cos_positive)+exp(cos_negative)).
                # The official softmax evaluation does not apply model.logit_scale.
                scores = torch.sigmoid(cosine[:, :len(PRIMARY_LABELS)] - cosine[:, len(PRIMARY_LABELS):])
            if not torch.isfinite(scores).all():
                raise CheXzeroError("Inference produced non-finite scores.")
            return scores.cpu().tolist()
        except CheXzeroError:
            raise
        except Exception:
            raise CheXzeroError("CheXzero inference failed for the selected batch.") from None


def _unique_json_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate JSON key.")
        result[key] = value
    return result


def _reject_json_constant(_value):
    raise ValueError("Non-finite JSON number.")


class CheXzeroEnsembleModel:
    """Verify ten published members and average their per-image scores serially.

    Keeping one checkpoint resident at a time avoids multiplying model memory
    by ten. This still requires output parity against the pinned official path.
    """

    labels = PRIMARY_LABELS
    probabilities = True
    score_semantics = "unscaled_positive_negative_prompt_softmax_ensemble_mean"

    def __init__(
        self, source_dir: Path, ensemble_manifest_path: Path,
        ensemble_manifest_sha256: str, *, device: str = "cpu", threads: int = 4,
    ):
        manifest_path = Path(ensemble_manifest_path)
        if manifest_path.is_symlink() or not manifest_path.is_file():
            raise CheXzeroError("Stage a regular local manifest for the published ten-member ensemble.")
        raw = _verified_bytes(manifest_path, ensemble_manifest_sha256)
        if len(raw) > 64 * 1024:
            raise CheXzeroError("The ensemble member manifest exceeds the supported size.")
        try:
            manifest = json.loads(
                raw.decode("utf-8"), object_pairs_hook=_unique_json_object,
                parse_constant=_reject_json_constant,
            )
        except (UnicodeDecodeError, ValueError, TypeError):
            raise CheXzeroError("The ensemble manifest is not strict UTF-8 JSON.") from None
        if (
            not isinstance(manifest, dict)
            or set(manifest) != {"schema_version", "aggregation", "members"}
            or manifest.get("schema_version") != "chexzero-ensemble-manifest-0.1.0"
            or manifest.get("aggregation") != "arithmetic_mean_of_member_prompt_softmax_scores"
            or not isinstance(manifest.get("members"), list)
            or len(manifest["members"]) != len(PUBLISHED_ENSEMBLE_MEMBERS)
        ):
            raise CheXzeroError("The manifest must declare the published ten-member CheXzero ensemble contract.")
        members = manifest["members"]
        expected_names = set(PUBLISHED_ENSEMBLE_MEMBERS)
        if any(
            not isinstance(member, dict) or set(member) != {"filename", "sha256"}
            or not isinstance(member.get("filename"), str)
            or not isinstance(member.get("sha256"), str)
            or not re.fullmatch(r"[a-fA-F0-9]{64}", member["sha256"])
            for member in members
        ):
            raise CheXzeroError("Every ensemble member requires its published filename and SHA-256.")
        names = [member["filename"] for member in members]
        if tuple(names) != PUBLISHED_ENSEMBLE_MEMBERS or set(names) != expected_names:
            raise CheXzeroError("The ensemble must include the ten published members in canonical order.")
        member_hashes = [member["sha256"].lower() for member in members]
        if len(set(member_hashes)) != len(member_hashes):
            raise CheXzeroError("Ensemble members must have distinct verified artifact fingerprints.")
        checkpoint_root = manifest_path.parent
        if checkpoint_root.is_symlink():
            raise CheXzeroError("The staged ensemble directory cannot be a symlink.")
        source_path = Path(source_dir)
        aggregation_source = _verified_bytes(source_path / "zero_shot.py", ENSEMBLE_AGGREGATION_SOURCE_SHA256)
        del aggregation_source
        checkpoint_paths = []
        for member in members:
            checkpoint = checkpoint_root / member["filename"]
            if checkpoint.is_symlink() or not checkpoint.is_file():
                raise CheXzeroError("A published ensemble checkpoint is missing or is not a regular file.")
            checkpoint_paths.append((checkpoint, member["sha256"].lower()))
        self.source_dir = source_path
        self.checkpoint_paths = tuple(checkpoint_paths)
        self.device = device
        self.threads = threads
        self.checkpoint_sha256 = ensemble_manifest_sha256.lower()
        self.source_hashes = dict(SOURCE_HASHES)
        self.source_hashes["zero_shot.py"] = ENSEMBLE_AGGREGATION_SOURCE_SHA256
        self.source_hashes["ensemble_manifest"] = self.checkpoint_sha256
        self.source_hashes.update({
            f"ensemble_member::{member['filename']}": member["sha256"].lower()
            for member in members
        })

    def predict_images(
        self, paths: Sequence[Path], *, expected_sha256: Sequence[str] | None = None,
    ) -> list[list[float]]:
        if not paths:
            raise CheXzeroError("An inference batch must contain at least one image.")
        try:
            import numpy as np
            if expected_sha256 is not None and len(expected_sha256) != len(paths):
                raise CheXzeroError("Every selected image needs exactly one frozen fingerprint.")
            predictions = []
            for checkpoint, checkpoint_sha256 in self.checkpoint_paths:
                model = CheXzeroModel(
                    self.source_dir, checkpoint, checkpoint_sha256,
                    device=self.device, threads=self.threads,
                )
                try:
                    scores = np.asarray(model.predict_images(paths, expected_sha256=expected_sha256))
                    if scores.shape != (len(paths), len(PRIMARY_LABELS)):
                        raise CheXzeroError("An ensemble member returned an unexpected score shape.")
                    if not np.isfinite(scores).all() or (scores < 0).any() or (scores > 1).any():
                        raise CheXzeroError("An ensemble member returned invalid probability scores.")
                    predictions.append(scores)
                finally:
                    del model
                    gc.collect()
                    if self.device.startswith("cuda"):
                        import torch
                        torch.cuda.empty_cache()
            mean_scores = np.mean(np.asarray(predictions), axis=0)
            if mean_scores.shape != (len(paths), len(PRIMARY_LABELS)) or not np.isfinite(mean_scores).all():
                raise CheXzeroError("The ensemble produced an invalid score matrix.")
            return mean_scores.tolist()
        except CheXzeroError:
            raise
        except ImportError:
            raise CheXzeroError("Install the inference extra before averaging ensemble scores.") from None
        except Exception:
            raise CheXzeroError("CheXzero ensemble inference failed for the selected batch.") from None
