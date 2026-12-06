"""Offline TorchXRayVision DenseNet adapter with a strict tensor-only load path.

The adapter intentionally does not use XRV's ``weights=`` constructor: that
path downloads a serialized module and uses unrestricted pickle loading.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
import hashlib
import importlib.metadata
import json
from pathlib import Path
from time import perf_counter
import re

from .image_audit import MAX_IMAGE_BYTES, audit_png8, audit_png16
from .model_contract import ModelContractError, load_tensor_state, validate_execution


SOURCE_COMMIT = "be1cefcc4967c1143520070fb7d760dc3d485e07"
MAX_CHECKPOINT_BYTES = 2 * 1024 * 1024 * 1024
SHA256 = re.compile(r"^[a-fA-F0-9]{64}$")
PREPROCESSING_CONTRACT = {
    "source": "TorchXRayVision datasets.XRayCenterCrop and utils.fix_resolution at pinned commit",
    "decode": "single-channel unsigned PNG16; preserve stored pixel range",
    "normalization": "(2 * (pixel / 65535) - 1) * 1024",
    "geometry": "center-crop-long-dimension-then-bilinear-resize-224-antialias-true",
    "resize_implementation": "torch.nn.functional.interpolate, align_corners=false",
}
NIH_PREPROCESSING_CONTRACT = {
    **PREPROCESSING_CONTRACT,
    "source": "TorchXRayVision NIH_Dataset, XRayCenterCrop and fix_resolution at pinned commit",
    "decode": "single-channel unsigned PNG8; preserve stored pixel range",
    "normalization": "(2 * (pixel / 255) - 1) * 1024",
}
SENSITIVITY_OUTPUTS = ("Atelectasis", "Cardiomegaly", "Consolidation", "Edema", "Pleural Effusion")
NATIVE_TARGET_NAMES = {
    "Atelectasis": "Atelectasis",
    "Cardiomegaly": "Cardiomegaly",
    "Consolidation": "Consolidation",
    "Edema": "Edema",
    "Pleural Effusion": "Effusion",
}


class TorchXRayVisionError(ValueError):
    """An adapter failure whose message contains no input paths or IDs."""


def output_mapping_sha256(
    labels: Sequence[str], native_label_by_output: Mapping[str, str],
) -> str:
    """Fingerprint the canonical output order and its unique native-label map."""
    if (
        isinstance(labels, (str, bytes)) or not isinstance(labels, Sequence)
        or not labels or len(labels) > 18
        or any(not isinstance(label, str) or not label.strip() for label in labels)
        or len(set(labels)) != len(labels)
        or not isinstance(native_label_by_output, Mapping)
        or set(native_label_by_output) != set(labels)
        or any(not isinstance(value, str) or not value.strip() for value in native_label_by_output.values())
        or len(set(native_label_by_output.values())) != len(labels)
    ):
        raise TorchXRayVisionError("The output-label map must be complete and one-to-one.")
    canonical = json.dumps(
        {
            "schema_version": "xrv-output-map-0.1.0",
            "labels": list(labels),
            "native_label_by_output": {
                label: native_label_by_output[label] for label in labels
            },
        },
        sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False,
    ).encode("utf-8")
    return hashlib.sha256(canonical).hexdigest()


def validate_output_mapping(
    labels: Sequence[str], native_label_by_output: Mapping[str, str], *,
    label_map_reviewed: bool, label_map_sha256: str,
) -> tuple[str, ...]:
    """Require a complete, ordered, fingerprinted and reviewed output map."""
    if (
        isinstance(labels, (str, bytes)) or not isinstance(labels, Sequence)
        or not labels or len(labels) > 18
        or any(not isinstance(label, str) or not label.strip() for label in labels)
        or len(set(labels)) != len(labels)
        or not isinstance(native_label_by_output, Mapping)
        or set(native_label_by_output) != set(labels)
        or any(not isinstance(value, str) or not value.strip() for value in native_label_by_output.values())
        or len(set(native_label_by_output.values())) != len(labels)
        or label_map_reviewed is not True
        or not isinstance(label_map_sha256, str) or not SHA256.fullmatch(label_map_sha256)
    ):
        raise TorchXRayVisionError("Freeze a reviewed, fingerprinted native-to-canonical output-label map.")
    if output_mapping_sha256(labels, native_label_by_output) != label_map_sha256.lower():
        raise TorchXRayVisionError("The reviewed output-label map does not match its frozen SHA-256.")
    return tuple(native_label_by_output[label] for label in labels)


def _require_pinned_distribution() -> None:
    try:
        distribution = importlib.metadata.distribution("torchxrayvision")
        direct_url = distribution.read_text("direct_url.json")
        record = json.loads(direct_url) if direct_url else {}
        commit = record.get("vcs_info", {}).get("commit_id")
    except Exception:
        commit = None
    if commit != SOURCE_COMMIT:
        raise TorchXRayVisionError("Install TorchXRayVision from the reviewed source commit before loading this adapter.")


def _verified_checkpoint(path: Path, expected_sha256: str) -> bytes:
    if not isinstance(expected_sha256, str) or not SHA256.fullmatch(expected_sha256):
        raise TorchXRayVisionError("Freeze the checkpoint SHA-256 before loading XRV.")
    try:
        path = Path(path)
        if path.is_symlink() or not path.is_file() or path.stat().st_size > MAX_CHECKPOINT_BYTES:
            raise TorchXRayVisionError("Stage a regular, bounded local XRV checkpoint file.")
        payload = path.read_bytes()
    except TorchXRayVisionError:
        raise
    except (OSError, RuntimeError, ValueError):
        raise TorchXRayVisionError("The local XRV checkpoint is missing or unreadable.") from None
    if hashlib.sha256(payload).hexdigest() != expected_sha256.lower():
        raise TorchXRayVisionError("The local XRV checkpoint differs from its frozen SHA-256.")
    if path.suffix.lower() != ".safetensors":
        raise TorchXRayVisionError("Convert the verified official checkpoint to tensor-only safetensors before loading.")
    return payload


def preprocess_xrv_png16(path: Path, *, expected_sha256: str | None = None):
    """Decode, normalize, center-crop and resize one XRV PNG16 image.

    The integer crop rule matches ``XRayCenterCrop`` in the pinned XRV source.
    The resize matches the model's pinned ``fix_resolution`` path. Applying it
    per image makes differently sized inputs batchable without changing IDs.
    """
    return _preprocess_xrv_png(path, expected_sha256, audit_png16, 65535)


def preprocess_xrv_png8(path: Path, *, expected_sha256: str | None = None):
    """Apply the pinned NIH adapter's fixed 8-bit normalization."""
    return _preprocess_xrv_png(path, expected_sha256, audit_png8, 255)


def _preprocess_xrv_png(path: Path, expected_sha256, audit_input, max_value):
    try:
        import io
        import numpy as np
        import torch
        from PIL import Image

        if expected_sha256 is not None and (
            not isinstance(expected_sha256, str) or not SHA256.fullmatch(expected_sha256)
        ):
            raise TorchXRayVisionError("A complete frozen image SHA-256 is required.")
        with Path(path).open("rb") as stream:
            payload = stream.read(MAX_IMAGE_BYTES + 1)
        if len(payload) > MAX_IMAGE_BYTES:
            raise TorchXRayVisionError("Selected XRV image exceeds the encoded-byte limit.")
        payload_digest = hashlib.sha256(payload).hexdigest()
        if expected_sha256 is not None and payload_digest != expected_sha256.lower():
            raise TorchXRayVisionError("A selected image differs from its frozen SHA-256.")
        audit = audit_input(path)
        if audit["encoded_sha256"] != payload_digest:
            raise TorchXRayVisionError("A selected image changed while it was being audited.")
        with Image.open(io.BytesIO(payload), formats=("PNG",)) as image:
            image.load()
            pixels = np.asarray(image)
        if pixels.ndim != 2 or pixels.dtype.kind not in "ui":
            raise TorchXRayVisionError("Expected a single-channel integer pixel array from the PNG decoder.")
        if pixels.min() < 0 or pixels.max() > max_value:
            raise TorchXRayVisionError("Decoded PNG pixels exceed the unsigned 16-bit range.")
        tensor = torch.from_numpy(pixels.astype(np.float32, copy=True)).unsqueeze(0)
        tensor = (2.0 * (tensor / max_value) - 1.0) * 1024.0
        height, width = tensor.shape[-2:]
        crop_size = min(height, width)
        start_x = width // 2 - crop_size // 2
        start_y = height // 2 - crop_size // 2
        tensor = tensor[:, start_y:start_y + crop_size, start_x:start_x + crop_size]
        tensor = torch.nn.functional.interpolate(
            tensor.unsqueeze(0), size=(224, 224), mode="bilinear", antialias=True,
        )[0]
        if not torch.isfinite(tensor).all():
            raise TorchXRayVisionError("PNG normalization produced non-finite pixel values.")
        return tensor
    except TorchXRayVisionError:
        raise
    except ImportError:
        raise TorchXRayVisionError("Install the inference dependencies before decoding XRV inputs.") from None
    except Exception:
        bits = max_value.bit_length()
        raise TorchXRayVisionError(f"Unable to decode the selected {bits}-bit XRV image.") from None


class TorchXRayVisionModel:
    """Load one reviewed MIMIC DenseNet checkpoint locally and return raw-logit sigmoid scores."""

    probabilities = False
    score_semantics = "uncalibrated_sigmoid_raw_logit"

    def __init__(
        self, checkpoint_path: Path, checkpoint_sha256: str, *, variant: str,
        labels: Sequence[str], native_label_by_output: Mapping[str, str],
        label_map_reviewed: bool, label_map_sha256: str, device: str = "cpu", threads: int = 4,
        source_dir: Path | None = None, record_timing: bool = False,
    ):
        if variant not in ("mimic_ch", "mimic_nb"):
            raise TorchXRayVisionError("Choose the reviewed mimic_ch or mimic_nb checkpoint variant.")
        try:
            self.labels = tuple(labels)
            native_labels = validate_output_mapping(
                self.labels, native_label_by_output,
                label_map_reviewed=label_map_reviewed, label_map_sha256=label_map_sha256,
            )
            validate_execution(device, threads)
        except ModelContractError:
            raise TorchXRayVisionError("Choose a supported XRV device and thread count.") from None
        except TorchXRayVisionError:
            raise
        except Exception:
            raise TorchXRayVisionError("The XRV output-label contract is invalid.") from None
        self.native_labels = native_labels
        self.variant = variant
        self._forward_timings = [] if record_timing else None
        self.checkpoint_sha256 = checkpoint_sha256.lower() if isinstance(checkpoint_sha256, str) else ""
        self.label_map_sha256 = label_map_sha256.lower()
        self.source_hashes = {
            "torchxrayvision_commit": SOURCE_COMMIT,
            "output_map_sha256": self.label_map_sha256,
        }
        payload = _verified_checkpoint(checkpoint_path, checkpoint_sha256)
        try:
            import torch

            torch.set_num_threads(threads)
            self.device = torch.device(device)
            if self.device.type == "cuda" and (
                not torch.cuda.is_available()
                or (self.device.index is not None and self.device.index >= torch.cuda.device_count())
            ):
                raise TorchXRayVisionError("The explicitly requested CUDA device is unavailable; automatic fallback is disabled.")
            if source_dir is None:
                _require_pinned_distribution()
                import torchxrayvision as xrv
                factory, metadata = xrv.models.DenseNet, xrv.models.model_urls
            else:
                from .xrv_source import PIN, architecture
                modules, _, _ = architecture(Path(source_dir))
                factory, metadata = modules["DenseNet"], modules["model_urls"]
                self.source_hashes.update({f"upstream_{name}_sha256": digest for name, digest in PIN.items()})
            self._install_tensor_model(factory, metadata, payload)
        except TorchXRayVisionError:
            raise
        except ModelContractError:
            raise TorchXRayVisionError("The tensor-only XRV checkpoint did not load strictly.") from None
        except ImportError:
            raise TorchXRayVisionError("Install the pinned TorchXRayVision and safetensors dependencies.") from None
        except Exception:
            raise TorchXRayVisionError("Unable to construct the pinned XRV model or load its tensor checkpoint.") from None

    def _install_tensor_model(self, model_factory, model_metadata, payload):
        """Bind a tensor-only state to an already provenance-verified architecture."""
        import torch

        model = model_factory(weights=None, apply_sigmoid=False)
        metadata = model_metadata.get(self.variant)
        if not isinstance(metadata, dict) or metadata.get("labels") is None or metadata.get("op_threshs") is None:
            raise TorchXRayVisionError("The pinned XRV source is missing the reviewed model metadata.")
        targets = metadata["labels"]
        if len(targets) != 18 or any(native not in targets for native in self.native_labels):
            raise TorchXRayVisionError("The pinned XRV output labels do not match the reviewed map.")
        state = load_tensor_state(torch, payload, suffix=".safetensors", family="xrv")
        expected = model.state_dict()
        if state.keys() != expected.keys() or any(
            state[name].shape != tensor.shape or state[name].dtype != tensor.dtype
            for name, tensor in expected.items()
        ):
            raise TorchXRayVisionError("Checkpoint tensor names, shapes or dtypes differ from the pinned model.")
        model.load_state_dict(state, strict=True)
        model.targets = list(targets)
        model.pathologies = model.targets
        model.input_resolution = metadata["input_resolution"]
        # The pinned upstream installs these publisher thresholds after loading
        # the state dict. They are metadata, not serialized training tensors.
        model.op_threshs = torch.tensor(metadata["op_threshs"], dtype=torch.float32)
        model.eval().to(self.device)
        self.model = model
        self.output_indexes = tuple(targets.index(native) for native in self.native_labels)

    def attribution_experiment_png16(
        self, path: Path, *, expected_sha256: str, output_label: str,
        reference_roi, reference_sha256: str, seed: int,
    ) -> dict:
        """Generate CPU FP32 raw-logit gradient controls for one supported label.

        Reference ROI coordinates are in the declared 224-by-224 model frame.
        The caller independently verifies reference-region custody.
        """
        import torch
        from ..evaluation.spatial_generation import gradient_attribution_experiment

        if self.device.type != "cpu" or output_label not in self.labels:
            raise TorchXRayVisionError("Attribution requires an accepted CPU model and supported output label.")
        tensor = preprocess_xrv_png16(path, expected_sha256=expected_sha256)
        image = audit_png16(path)
        if image["encoded_sha256"] != expected_sha256.lower():
            raise TorchXRayVisionError("The geometry source changed after verified preprocessing.")
        height, width = image["height"], image["width"]
        size = min(height, width)
        y, x = height // 2 - size // 2, width // 2 - size // 2

        class RawLogitModel(torch.nn.Module):
            def __init__(self, trunk):
                super().__init__()
                self.trunk = trunk

            def forward(self, pixels):
                return self.trunk.classifier(self.trunk.features2(pixels))

        return gradient_attribution_experiment(
            RawLogitModel(self.model), tensor[None], reference_roi=reference_roi,
            label_index=self.output_indexes[self.labels.index(output_label)],
            randomize_submodule="trunk.classifier", seed=seed,
            model_id="torchxrayvision_" + self.variant, checkpoint_sha256=self.checkpoint_sha256,
            image_sha256=image["encoded_sha256"], reference_sha256=reference_sha256,
            source_shape=(height, width), model_shape=(224, 224), crop=(y, x, y+size, x+size),
        )

    def predict_images(
        self, paths: Sequence[Path], *, expected_sha256: Sequence[str] | None = None,
        image_format: str = "png16_grayscale",
    ) -> list[list[float]]:
        try:
            import torch

            if not paths or expected_sha256 is None or len(expected_sha256) != len(paths):
                raise TorchXRayVisionError("Every nonempty XRV batch requires one image fingerprint per input.")
            if image_format not in ("png8_grayscale", "png16_grayscale"):
                raise TorchXRayVisionError("The declared XRV input format is unsupported.")
            preprocess = preprocess_xrv_png8 if image_format == "png8_grayscale" else preprocess_xrv_png16
            images = [
                preprocess(
                    path, expected_sha256=expected_sha256[index] if expected_sha256 is not None else None,
                )
                for index, path in enumerate(paths)
            ]
            batch = torch.stack(images).to(self.device)
            timing = getattr(self,"_forward_timings",None)
            if timing is not None and self.device.type == "cuda":
                torch.cuda.synchronize(self.device)
            start = perf_counter() if timing is not None else None
            with torch.inference_mode():
                features = self.model.features2(batch)
                logits = self.model.classifier(features)
                scores = torch.sigmoid(logits[:, self.output_indexes])
            if timing is not None:
                if self.device.type == "cuda":
                    torch.cuda.synchronize(self.device)
                timing.append((len(images),perf_counter()-start))
            if not torch.isfinite(scores).all():
                raise TorchXRayVisionError("XRV produced non-finite output scores.")
            return scores.detach().cpu().tolist()
        except TorchXRayVisionError:
            raise
        except Exception:
            raise TorchXRayVisionError("XRV inference failed for the selected batch.") from None

    def forward_profile(self) -> dict | None:
        timing = self._forward_timings
        if not timing:
            return None
        images, durations = zip(*timing)
        seconds = sum(durations)
        return {"images": sum(images), "batches": len(images), "batch_1_seconds": durations[0],
                "seconds": seconds, "images_per_second": sum(images) / seconds,
                "scope": "Synchronized network forward and score operation; excludes decoding, preprocessing and transfers."}
