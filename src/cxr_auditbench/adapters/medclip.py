"""Prepared offline MedCLIP-ResNet adapter, with genuine similarity outputs.

The official constructor downloads base encoders and forces CUDA in forward.
This architecture-preserving port instead uses a complete, strict checkpoint,
local config/tokenizer files and the caller's explicit CPU/CUDA device.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
import io
from pathlib import Path
from typing import Any

from .model_contract import (
    PRIMARY_LABELS, ModelContractError, checked_rows, image_bytes, load_assets,
    load_tensor_state, preserve_legacy_bert_position_ids, runtime_dependencies, validate_batch, validate_execution,
    validate_prompts, verified_bytes,
)


SOURCE_COMMIT = "9c3396f20d5d54e4fae241b8cb06ca45848e98c9"
SOURCE_HASHES = {
    "medclip/modeling_medclip.py": "53286d5012eb19591b276bf1d0ea68967f4d202b0e61ae53cdef831e18e43475",
    "medclip/dataset.py": "9769c7bca5db7ac0cf7b0ecbeffb45ce17e44db65f7c9a30ad188cf9e0793451",
    "medclip/constants.py": "a17984a1afdeccbc1957772e4d1d29618606245cd0ce65091b71132c28e5b4c3",
}
PREPROCESSING_PROFILE = "medclip_feature_extractor_pad224_bicubic_gray"
MedCLIPError = ModelContractError


def preprocess_jpeg(path: Path, *, expected_sha256: str | None = None):
    """Port the pinned inference FeatureExtractor, not the training transform."""
    try:
        import numpy as np
        from PIL import Image
        import torch
        with Image.open(io.BytesIO(image_bytes(path, expected_sha256))) as image:
            width, height = image.size
            side = max(224, width, height)
            square = Image.new("L", (side, side), 0)
            square.paste(image, (int((side - width) / 2), int((side - height) / 2)))
            square = square.resize((224, 224), resample=Image.Resampling.BICUBIC)
            pixels = np.asarray(square, dtype=np.float32).copy() / 255.0
        values = torch.from_numpy(pixels).unsqueeze(0).repeat(3, 1, 1)
        values = (values - 0.5862785803043838) / 0.27950088968644304
        if not torch.isfinite(values).all():
            raise ModelContractError("MedCLIP preprocessing produced non-finite values.")
        return values
    except ModelContractError:
        raise
    except ImportError:
        raise ModelContractError("Install numpy, Pillow and torch in the isolated MedCLIP environment.") from None
    except Exception:
        raise ModelContractError("Unable to preprocess a selected image with the MedCLIP inference profile.") from None


def _build_runtime(assets, checkpoint: bytes, suffix: str, device: str, threads: int):
    """Construct real architecture only when an authorized future run requests it."""
    torch, torchvision, BertModel, bert_config, tokenizer, selected = runtime_dependencies(device, threads, assets.text_dir)
    bert_config.output_hidden_states = True
    nn = torch.nn

    class TextModel(nn.Module):
        def __init__(self):
            super().__init__()
            self.model = BertModel(bert_config)
            self.projection_head = nn.Linear(768, 512, bias=False)

        def forward(self, tokens):
            output = self.model(input_ids=tokens["input_ids"], attention_mask=tokens["attention_mask"], return_dict=True)
            # Exact author pooling: layers 1, 2 and last; includes padding tokens.
            hidden = torch.stack([output["hidden_states"][1], output["hidden_states"][2], output["hidden_states"][-1]])
            return self.projection_head(hidden.permute(1, 0, 2, 3).mean(2).mean(1))

    class VisionModel(nn.Module):
        def __init__(self):
            super().__init__()
            self.model = torchvision.models.resnet50(weights=None)
            self.model.fc = nn.Linear(self.model.fc.in_features, 512, bias=False)

        def forward(self, pixels):
            return self.model(pixels)

    class NativeMedCLIP(nn.Module):
        def __init__(self):
            super().__init__()
            self.vision_model = VisionModel()
            self.text_model = TextModel()
            self.logit_scale = nn.Parameter(torch.log(torch.tensor(1 / 0.07)))

    try:
        state = load_tensor_state(torch, checkpoint, suffix=suffix, family="medclip")
        model = NativeMedCLIP()
        preserve_legacy_bert_position_ids(model.text_model.model.embeddings, state,
                                         "text_model.model.embeddings.position_ids")
        # Every parameter and persistent buffer must come from the full artifact.
        model.load_state_dict(state, strict=True)
        model = model.float().eval().to(selected)
        tokenizer.model_max_length = 77
        prompt_features = []
        with torch.inference_mode():
            for label in PRIMARY_LABELS:
                # Tokenize classes separately: padding affects author text pooling.
                tokens = tokenizer(assets.config["prompts"][label], padding=True, truncation=True, max_length=77, return_tensors="pt")
                tokens = {k: v.to(selected) for k, v in tokens.items()}
                features = model.text_model(tokens)
                features = features / features.norm(dim=-1, keepdim=True)
                if not torch.isfinite(features).all():
                    raise ModelContractError("MedCLIP text embeddings contain non-finite values.")
                prompt_features.append(features)
    except ModelContractError:
        raise
    except Exception:
        raise ModelContractError("Complete MedCLIP state does not match the pinned ResNet50/BERT architecture; no partial or random-weight fallback is permitted.") from None

    class Runtime:
        def predict_images(self, paths, expected_sha256):
            batch = torch.stack([preprocess_jpeg(path, expected_sha256=expected_sha256[i] if expected_sha256 is not None else None) for i, path in enumerate(paths)]).to(selected)
            with torch.inference_mode():
                image_features = model.vision_model(batch)
                image_features = image_features / image_features.norm(dim=-1, keepdim=True)
                scale = model.logit_scale.clamp(0, 4.6052).exp()
                similarities = [scale * (image_features @ features.T) for features in prompt_features]
                scores = torch.stack([values.mean(dim=1) if assets.config["prompt_pooling"] == "mean" else values.max(dim=1).values for values in similarities], dim=1)
            return scores.cpu().tolist()

    return Runtime()


class MedCLIPModel:
    labels = PRIMARY_LABELS
    probabilities = False
    score_semantics = "scaled_similarity_logits"

    def __init__(self, checkpoint_path: Path, checkpoint_sha256: str, asset_config: Path | Mapping[str, Any], device: str = "cpu", threads: int = 4):
        validate_execution(device, threads)
        assets = load_assets(asset_config, family="medclip", source_commit=SOURCE_COMMIT, source_hashes=SOURCE_HASHES, preprocessing_profile=PREPROCESSING_PROFILE, adapter_file=__file__)
        validate_prompts(assets.config)
        if assets.config.get("prompt_pooling") not in ("mean", "max") or assets.config.get("text_max_length") != 77:
            raise ModelContractError("Freeze MedCLIP prompt_pooling mean/max and text_max_length 77.")
        if assets.config.get("probability_method") != self.score_semantics:
            raise ModelContractError("MedCLIP outputs scaled similarity logits; do not declare probability outputs.")
        checkpoint = verified_bytes(checkpoint_path, checkpoint_sha256)
        self.checkpoint_sha256 = checkpoint_sha256.lower()
        self.source_hashes = assets.source_hashes
        self._runtime = _build_runtime(assets, checkpoint, Path(checkpoint_path).suffix, device, threads)

    def predict_images(self, paths: Sequence[Path], *, expected_sha256: Sequence[str] | None = None) -> list[list[float]]:
        validate_batch(paths, expected_sha256)
        try:
            rows = self._runtime.predict_images(paths, expected_sha256)
            return checked_rows(rows, len(paths), probabilities=self.probabilities)
        except ModelContractError:
            raise
        except Exception:
            raise ModelContractError("MedCLIP inference failed for the selected batch.") from None
