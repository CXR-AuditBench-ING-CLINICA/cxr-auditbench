"""Prepared CXR-CLIP ResNet50 offline adapter for a frozen binary-prompt route.

This five-label operational adaptation uses the authors' binary cosine softmax;
it is not the published multiclass CheXpert5x200 prompt-ensemble protocol.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
import io
import math
from pathlib import Path
from typing import Any

from .model_contract import (
    PRIMARY_LABELS, ModelContractError, checked_rows, image_bytes, load_assets,
    load_tensor_state, preserve_legacy_bert_position_ids, runtime_dependencies, validate_batch, validate_execution,
    validate_prompts, verified_bytes,
)


SOURCE_COMMIT = "31188857cc5e892c22c731b176080eb5d4484cf2"
SOURCE_HASHES = {
    "cxrclip/model/clip.py": "155048fdf48bc9ea142e2608e0d51bd1aecd222fc4179b091d54c6f03c09fa6e",
    "cxrclip/model/modules/__init__.py": "377e15d05024287f22eae1bd99117831a2891066fd72b25588883ad8e806cbf5",
    "cxrclip/model/modules/image_encoder.py": "a30f082fa0a48e8527cec511fd3a3d0790813846923e5407254707f584c9a080",
    "cxrclip/model/modules/text_encoder.py": "9d65b0c8e1dbdc7e5282e62fcdeba4ae38f653c9aaa378257a14749b94b4802e",
    "cxrclip/model/modules/projection.py": "5220744043a2de3594738a0f0a00faa526db56e9c2efc13a43c1dafbd359152e",
    "cxrclip/data/data_utils.py": "7e4e031d6196e5c24034bab25a44d5e2e0cceeaad4541e871e2ede177490142a",
    "cxrclip/data/datasets/image_classification.py": "88b24e771d8ed708c72eeb8701060fdd157d671dcc37d231e970041363ed0aa1",
    "cxrclip/evaluator.py": "9226c659d32ba706f7307dea1fc49eb4d7fadabcab6552dd6f9f1b951b4c5255",
    "configs/transform/default.yaml": "bfaae0fba26a134ed230d4693955bc6404c4424b0ab40d478906c948304caf23",
    "configs/model/clip_resnet_clinical.yaml": "98368d019d88dbe0d0b5c6719fab88448a2aa9af5bad1d7fa5f7f75853989053",
    "configs/tokenizer/clinical_bert.yaml": "919dbe52f88b3b2a1140e3e6c2ca70489d4707302abb7230922e04a50397f4c7",
    "configs/train.yaml": "7c48f89abe8665806bcbe33f5f26645d2c1b38f6bd1f60b444b0df26dddbc1d7",
}
PREPROCESSING_PROFILE = "cxr_clip_resnet_rgb_resize224_centercrop_imagenet"
CXRClipError = ModelContractError


def validate_model_config(config: Mapping[str, Any]) -> dict:
    model = config.get("model_config")
    if not isinstance(model, dict) or config.get("checkpoint_config_verified") is not True:
        raise ModelContractError("Inspect the actual CXR-CLIP checkpoint config, freeze model_config and mark checkpoint_config_verified true.")
    image = model.get("image_encoder", {})
    text = model.get("text_encoder", {})
    projection = model.get("projection_head", {})
    if not isinstance(image, dict) or image.get("name") != "resnet" or image.get("source") != "torchvision":
        raise ModelContractError("The frozen CXR-CLIP checkpoint must use the reviewed torchvision ResNet50 encoder.")
    if not isinstance(text, dict) or text.get("source") != "huggingface" or text.get("name") != "emilyalsentzer/Bio_ClinicalBERT" or text.get("pooling") not in ("eos", "bos", "mean"):
        raise ModelContractError("The frozen CXR-CLIP checkpoint must use Bio_ClinicalBERT and an explicit eos/bos/mean pooling rule.")
    if not isinstance(projection, dict) or projection.get("name") not in ("linear", "mlp") or projection.get("proj_dim") != 512:
        raise ModelContractError("The reviewed CXR-CLIP ResNet50 profile requires complete 512-dimensional linear/MLP projection heads.")
    dropout = projection.get("dropout", 0.1)
    if isinstance(dropout, bool) or not isinstance(dropout, (int, float)) or not 0 <= dropout < 1:
        raise ModelContractError("The frozen projection dropout is invalid.")
    temperature = model.get("temperature")
    if temperature is not None and (isinstance(temperature, bool) or not isinstance(temperature, (int, float)) or not math.isfinite(temperature) or temperature <= 0):
        raise ModelContractError("The frozen CXR-CLIP model temperature must be positive when present.")
    length = config.get("text_max_length")
    if type(length) is not int or not 2 <= length <= 512:
        raise ModelContractError("Freeze CXR-CLIP text_max_length from checkpoint config.base.text_max_length, within BERT's context.")
    return model


def preprocess_jpeg(path: Path, *, expected_sha256: str | None = None):
    """Pinned test transform: PIL RGB, bilinear short-side resize, center crop."""
    try:
        from PIL import Image
        from torchvision import transforms
        with Image.open(io.BytesIO(image_bytes(path, expected_sha256))) as image:
            rgb = image.convert("RGB")
            image = transforms.Resize(224, interpolation=transforms.InterpolationMode.BILINEAR, antialias=True)(rgb)
            image = transforms.CenterCrop(224)(image)
            tensor = transforms.ToTensor()(image)
        return transforms.Normalize(mean=[0.485, 0.456, 0.406], std=[0.229, 0.224, 0.225])(tensor)
    except ModelContractError:
        raise
    except ImportError:
        raise ModelContractError("Install Pillow, torch and torchvision in the isolated CXR-CLIP environment.") from None
    except Exception:
        raise ModelContractError("Unable to preprocess a selected image with the CXR-CLIP ResNet inference profile.") from None


def _build_runtime(assets, checkpoint: bytes, suffix: str, device: str, threads: int):
    torch, torchvision, BertModel, bert_config, tokenizer, selected = runtime_dependencies(device, threads, assets.text_dir)
    nn = torch.nn
    config = assets.config["model_config"]
    if assets.config["text_max_length"] > bert_config.max_position_embeddings:
        raise ModelContractError("Frozen text context exceeds the local BERT configuration.")

    class ImageEncoder(nn.Module):
        def __init__(self):
            super().__init__()
            self.resnet = torchvision.models.resnet50(weights=None)
            self.resnet = nn.SyncBatchNorm.convert_sync_batchnorm(self.resnet)

        def forward(self, x):
            for name in ("conv1", "bn1", "relu", "maxpool", "layer1", "layer2", "layer3", "layer4", "avgpool"):
                x = getattr(self.resnet, name)(x)
            return torch.flatten(x, 1)

    class TextEncoder(nn.Module):
        def __init__(self):
            super().__init__()
            self.text_encoder = BertModel(bert_config)

        def forward(self, tokens):
            return self.text_encoder(**tokens, return_dict=True)["last_hidden_state"]

    class Projection(nn.Module):
        def __init__(self, in_dim):
            super().__init__()
            head = config["projection_head"]
            self.projection = nn.Linear(in_dim, head["proj_dim"])
            if head["name"] == "mlp":
                self.gelu = nn.GELU()
                self.fc = nn.Linear(head["proj_dim"], head["proj_dim"])
                self.dropout = nn.Dropout(head.get("dropout", 0.1))
                self.layer_norm = nn.LayerNorm(head["proj_dim"])

        def forward(self, x):
            projected = self.projection(x)
            if config["projection_head"]["name"] == "linear":
                return projected
            return self.layer_norm(self.dropout(self.fc(self.gelu(projected))) + projected)

    class NativeCXRClip(nn.Module):
        def __init__(self):
            super().__init__()
            self.image_encoder = ImageEncoder()
            self.text_encoder = TextEncoder()
            self.image_projection = Projection(2048)
            self.text_projection = Projection(768)
            if config.get("temperature"):
                self.logit_scale = nn.Parameter(torch.tensor(math.log(1 / config["temperature"])))
            else:
                # Exactly as the source: this unlearned value is not a buffer.
                self.logit_scale = torch.tensor(1, dtype=torch.float32)

        def encode_text(self, tokens):
            hidden = self.text_encoder(tokens)
            pooling = config["text_encoder"]["pooling"]
            if pooling == "eos":
                hidden = hidden[torch.arange(hidden.shape[0], device=hidden.device), tokens["attention_mask"].sum(dim=-1) - 1]
            elif pooling == "bos":
                hidden = hidden[:, 0]
            else:
                mask = tokens["attention_mask"].unsqueeze(-1).expand(hidden.size()).float()
                hidden = (hidden * mask).sum(dim=1) / mask.sum(dim=1).clamp(min=1e-9)
            return self.text_projection(hidden)

    try:
        state = load_tensor_state(torch, checkpoint, suffix=suffix, family="cxr_clip", model_config=config, text_max_length=assets.config["text_max_length"])
        model = NativeCXRClip()
        if not any(key in state for key in ("image_encoder.resnet.fc.weight", "image_encoder.resnet.fc.bias")):
            del model.image_encoder.resnet.fc
        preserve_legacy_bert_position_ids(model.text_encoder.text_encoder.embeddings, state,
                                         "text_encoder.text_encoder.embeddings.position_ids")
        model.load_state_dict(state, strict=True)
        model = model.float().eval().to(selected)
        if tokenizer.bos_token_id is None:
            tokenizer.bos_token_id = tokenizer.cls_token_id
        prompt_features = []
        with torch.inference_mode():
            for label in PRIMARY_LABELS:
                tokens = tokenizer(assets.config["prompts"][label], padding="longest", truncation=True, max_length=assets.config["text_max_length"], return_tensors="pt")
                tokens = {k: v.to(selected) for k, v in tokens.items()}
                features = model.encode_text(tokens)
                features = features / features.norm(dim=1, keepdim=True)
                if not torch.isfinite(features).all():
                    raise ModelContractError("CXR-CLIP text embeddings contain non-finite values.")
                prompt_features.append(features)
    except ModelContractError:
        raise
    except Exception:
        raise ModelContractError("Complete CXR-CLIP state does not match its frozen ResNet50/BERT/projection architecture; partial or random-weight fallback is disabled.") from None

    class Runtime:
        def predict_images(self, paths, expected_sha256):
            batch = torch.stack([preprocess_jpeg(path, expected_sha256=expected_sha256[i] if expected_sha256 is not None else None) for i, path in enumerate(paths)]).to(selected)
            with torch.inference_mode():
                features = model.image_projection(model.image_encoder(batch))
                features = features / features.norm(dim=1, keepdim=True)
                # Authors' binary evaluation uses unscaled cosine, not logit_scale.
                scores = torch.stack([(features @ prompts.T).softmax(dim=1)[:, 1] for prompts in prompt_features], dim=1)
            return scores.cpu().tolist()

    return Runtime()


class CXRClipModel:
    labels = PRIMARY_LABELS
    probabilities = True
    score_semantics = "binary_prompt_softmax"

    def __init__(self, checkpoint_path: Path, checkpoint_sha256: str, asset_config: Path | Mapping[str, Any], device: str = "cpu", threads: int = 4):
        validate_execution(device, threads)
        assets = load_assets(asset_config, family="cxr_clip", source_commit=SOURCE_COMMIT, source_hashes=SOURCE_HASHES, preprocessing_profile=PREPROCESSING_PROFILE, adapter_file=__file__)
        validate_prompts(assets.config, paired=True)
        validate_model_config(assets.config)
        if assets.config.get("probability_method") != self.score_semantics:
            raise ModelContractError("Freeze CXR-CLIP binary_prompt_softmax score semantics without temperature scaling.")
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
            raise ModelContractError("CXR-CLIP inference failed for the selected batch.") from None
