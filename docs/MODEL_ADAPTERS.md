# Model adapters

## MVP propuesto: CheXzero y TorchXRayVision

| Adaptador | Contrato local | Entrada/salida | State |
| --- | --- | --- | --- |
| `CheXzeroEnsembleModel` | Ten member names set; valid a local manifesto with the SHA-256 of each file; averages the ten positivo/negativo. prompt outputs Maintain one loaded member at a time. | JPEG; unscaled proppt softmax; the average is not declared calibrated. | Integrated runner route, without fixed weights or numerical parity. The conversion of PNG16 from PadChest to JPEG is not decided or implemented. |
| `TorchXRayVisionModel` | Variants `mimic_ch` and `mimic_nb`; tensor-only strict load and one-to-one map with canonical footprint. | PNG monochromatic unsigned 16 -bit; normalization contract, central-crop and resize fixed to the registered commitment; sigmoid of native logits. | Local integrated runner and transform route; safe checkpoint, clinical map and parity remain outstanding. |

The list of names and the addition of the ensemble are noted with the sources set in `registry/sources/models.json`. The names do not prove that the local binaries correspond to the published artifacts. The hash that is set in the ensemble template corresponds to the exact manifesto of the ten names and hashes. `mimic_ch` is the primary candidate and `mimic_nb` a proposed sensitivity, even without signature.

The related templates are [CheXzero member manifest](../configs/chexzero-ensemble-members.template.json), [PadChest selection policy](../configs/padchest-selection-policy.template.yaml), [CheXzero ensemble protocol](../configs/chexzero-ensemble-padchest.template.yaml), [XRV mimic_ch](../configs/xrv-mimic-ch-padchest.template.yaml) and [primary comparison](../configs/benchmark-comparison.template.yaml). All remain `template` and contain outstanding values; they cannot be frozen or run as they are.

## Adaptadores preparados: MedCLIP y CXR-CLIP

The adapters contain real architecture construction, strict weight load and specific pre-processing per model. **No official checkpoint has been downloaded, loaded or executed.** The tests use synthetic bytes and stub modules; they do not test clinical performance or compatibility of a real binary. The examples remain `draft` and block the construction of the model.

| Adaptador | Variante preparada | Native departure from this contract | State of validation |
| --- | --- | --- | --- |
| `MedCLIPModel` | MedCLIP ResNet50 + Bio_ClinicalBERT | Similitudes escaladas, `probabilities=False`, `scaled_similarity_logits` | Contracts and failures with stubs |
| `CXRClipModel` | CXR-CLIP ResNet50, candidato `r50_m.tar` | binary softmax between negativo/positivo, `probabilities=True`, `binary_prompt_softmax` prompts | Contracts and failures with stubs |

Swin, fine-tuned models, checkpoints and location ensembles are not implemented in these two adapters. The labels, in order, are `Atelectasis`, `Cardiomegaly`, `Consolidation`, `Edema`, `Pleural Effusion`.

## Runner interface

```python
model = MedCLIPModel(  # o CXRClipModel
    checkpoint_path=checkpoint_path,
    checkpoint_sha256=frozen_checkpoint_sha256,
    asset_config=frozen_asset_config_path,  # también admite un mapping
    device="cpu",  # or cuda / cuda:0; choose explicitly
    threads=4,
)
# Only for an authorized run in the selected environment (local GPU or cluster):
scores = model.predict_images(paths, expected_sha256=frozen_image_sha256)
```

The builder is not a preflight: when it is invoked in the future, it will load the checkpoint and prepare text embeddings. The project preflight must read and verify contracts without building these models. Import modules does not matter torch/transformersHe doesn't read images and he doesn't load weights. `source_hashes` record SHA-256 of the contract, local HF files, relevant official files and native adapter code; the runner must also keep the external hash of the YAML before building the model. `checkpoint_sha256`, `labels`, `probabilities` and `score_semantics` are part of the interface.

`cpu`, `cuda` and `cuda:<índice>` are accepted without automatic detection or fallback. A requested but absent device produces an error. Errors do not expose image names or clinical identifiers.

## Assets offline and preparation phases

1. **Freeze provenance.** Copy the corresponding example of `configs/models/`, maintain `status: draft`, identify the specific checkpoint, its terms and its provenance. The existing documentary review is in `registry/sources/models.json`; the modelo/dataset ratio remains a decision of the registry, not the adapter.
2. **Prepare assets at an authorized station, in a future task.** To have the official repository in the required commission and config/tokenizer of `emilyalsentzer/Bio_ClinicalBERT` The computer workers receive local files, without automatic downloads. This session does not perform that binary preparation.
3. **Complete the contract.** Set `asset_root`, `source_dir`, 40-character HF review and SHA-256 of all the files `text_encoder_dir`. Required `config.json`, `tokenizer_config.json`, `vocab.txt`; if they exist `special_tokens_map.json`, `tokenizer.json` or other files, they should also appear in `files`. No additional files allowed without print, escapes `../` or symbols that come out of the directory `official_source_sha256` must match the revised constants of the adapter.
4. **Inspect the binary configuration, in a future task.** For CXR-CLIP, copy the `model` complete and `base.text_max_length` Checkpoint a `model_config` and `text_max_length`, record the method of inspection and establish `checkpoint_config_verified: true`The public training YAML uses 256 tokens; the final contract must reflect the real binary, not assume that value. If an export retains a `config` primitive within the checkpoint, the adapter compares both relevant sections with the sidecar.
5. **Close environment and contract.** Create and record a specific environment and accelerator lock, solve the licensing conditions and freeze the YAML as `status: frozen`. The runner verifies the track of the checkpoint and the contract before building the model. The execution authorization and programming in the cluster belong to a later phase; they are not done here.

The relative routes of a YAML are interpreted from its directory. A Python mapping needs absolute routes. Examples include all required fields and explicit placeholders; changing only `draft` to `frozen` does not make them valid contracts.

There is no need for additional ResNet/BERT base weights in the worker: architecture is built from `weights=None` and local config, and then a complete final checkpoint with `strict=True` is required. Each parameter and persistent buffer must be replaced. A partial load aborts before producing embeddings or predictions; there is no simulated output or fallback with random initialization.

## Checkpoints load and CXR export - CLIP

The formats prepared are a `state_dict` complete of tensors, a checkpoint CXR-CLIP with `model` tensorial and primal config, or a file `.safetensors` complete the frozen YAML. Any PyTorch load specifies `map_location="cpu", weights_only=True`; it is never retried with `weights_only=False`, `pickle`, `safe_globals` no object allowlists. The load is done on the same bytes whose SHA-256 was checked.

One `r50_m.tar` original may contain `OmegaConf` or objects that the restricted shipper does not accept. That is a **explicit format lock**. The preferred solution is to obtain from the supplier a tensor-only and config JSON primitive export. If the custodian decides to convert the file, it should do so as separate, revised and isolated preparation, preserving original SHA-256, SHA-256 exported, exact config, herramienta/versiOn and traceability between the two. That conversion is not part of the runner or has been executed in this session. A simple rename extension does not convert the file.

## Numeric contract and pre-processing

**MedCLIP.** The `MedCLIPFeatureExtractor` of inference: square coves in grey with black pating and side `max(224, ancho, alto)`, resize PIL at 224, three channels equal and normalization `(pixel/255 - 0.5862785803043838) / 0.27950088968644304`. Training transform is not used. Bio _ ClinicalBERT averages layers 1, 2 and last and all tokens, including paving; therefore each class is tokenized separately with maximum length 77. Prompts are explicitly frozen. `prompt_pooling: mean` corresponds to `PromptClassifier(ensemble=True)` and `max` a `ensemble=False`It's used `exp(clamp(logit_scale, 0, 4.6052))` by cosine. This output is not transformed into probability, and the runner must omit Brier/ECE The simple prompts of the example are an engineering choice; they do not represent the published ensemble alone `.cuda()` by `.to(device)` allows the explicit device to keep the numerical operation. [Official model source](https://github.com/RyanWangZf/MedCLIP/blob/9c3396f20d5d54e4fae241b8cb06ca45848e98c9/medclip/modeling_medclip.py), [processor](https://github.com/RyanWangZf/MedCLIP/blob/9c3396f20d5d54e4fae241b8cb06ca45848e98c9/medclip/dataset.py).

**CXR-CLIP ResNet.** The test transform: JPEG converted to RGB is reproduced, `torchvision.Resize(224)` on the short side with bilineal PIL interpolation, `CenterCrop(224)`, `ToTensor` and standardization ImageNet. Architecture conserves ResNet50/SyncBatchNorm, Bio _ ClinicalBERT, checking pooling and full projection heads. For each class the exact pair is tokenized `["No " + clase, clase]`, the projections are normalized and softmax applied to the cosine between the two columns, retaining the positive. It does not multiply by temperature or `logit_scale`. `probabilities=True` indicates an output that is bound by this transformation; it does not claim calibration. [Official Transforms](https://github.com/Soombit-ai/cxr-clip/blob/31188857cc5e892c22c731b176080eb5d4484cf2/cxrclip/data/data_utils.py), [config test](https://github.com/Soombit-ai/cxr-clip/blob/31188857cc5e892c22c731b176080eb5d4484cf2/configs/transform/default.yaml), [encoder and pooling](https://github.com/Soombit-ai/cxr-clip/blob/31188857cc5e892c22c731b176080eb5d4484cf2/cxrclip/model/clip.py), [binary evaluator](https://github.com/Soombit-ai/cxr-clip/blob/31188857cc5e892c22c731b176080eb5d4484cf2/cxrclip/evaluator.py).

The original evaluator applies that binary route to certain cohorts. Using it for five independent tags of original CheXpert is an operational adaptation that should be declared in the protocol. The result does not reproduce the published protocol of CheXpert5x200, which uses multiple prompts and multilayer selection by similarity. It should not be compared as if they were the same task.

## Levels and validation limits

Maintain separate environments for CheXzero and each family if their dependencies conflict. These ports need torch with support `weights_only` restricted (the project requires > = 2.6), torchvision compatible with that torch version, transformers with `BertModel`, numpy and Pillow; `.safetensors` also requires `safetensors`. The current CheXzero extra does not install itself torchvision/transformers. Do not copy the authors' entire old environment without revision: CXR-CLIP fixed torch 2.0.1 / torchvision 0.15.2 / transformers 4.26.1, while the current contract requires modern restricted load torch/torchvision and the build Cuda must be fixed from the [official version matrix](https://pytorch.org/get-started/previous-versions/) and register in the supercomputer lock. [Original requirements](https://github.com/Soombit-ai/cxr-clip/blob/31188857cc5e892c22c731b176080eb5d4484cf2/requirements.txt).

`tests/test_additional_models.py` tests check inventory, hashes, contract block draft, explicit devices, hors offline of HF, `weights=None`, `weights_only=True` without reattempts, `strict=True`, semantics of outputs and config correspondence of the checkpoint using stubs. They do not install real models or open X-rays. Binary compatibility, numerical parity with the original code, GPU, memory, performance and clinical metrics remain unverified and will only be checked in a later approved execution.

**Licences pending.** MedCLIP Announces a BSD in `setup.py`, but no complete root license was identified in the revised commit. CXR-CLIP has a discrepancy: README declares CC BY-NC 4.0 and LICENSE declares CC BY-NC-SA 4.0. Technical preparation does not solve any of these registry blocks. [MedCLIP setup](https://github.com/RyanWangZf/MedCLIP/blob/9c3396f20d5d54e4fae241b8cb06ca45848e98c9/setup.py), [CXR-CLIP README](https://github.com/Soombit-ai/cxr-clip/blob/31188857cc5e892c22c731b176080eb5d4484cf2/README.md), [CXR-CLIP LICENSE](https://github.com/Soombit-ai/cxr-clip/blob/31188857cc5e892c22c731b176080eb5d4484cf2/LICENSE).
