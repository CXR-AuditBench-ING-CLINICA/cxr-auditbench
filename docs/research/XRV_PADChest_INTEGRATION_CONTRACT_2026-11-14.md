# Integration contract: TorchXRayVision and PadChest manual

_ Technical preparation note for CXR -AuditBench - 14 November 2026. Status: engineering draft; no inference enabled. _

---

## ▪ Purpose and status

This document converts the CheXzero-TorchXRayVision design into verifiable requirements to integrate a TorchXRayVision DenseNet121 (XRV) and a PadChest cohort with manual notation. It is based on the XRV code review set in the commit `be1cefcc4967c1143520070fb7d760dc3d485e07` and in the current interfaces of the repository.

The configuration `benchmark-mvp.yaml` The approved release of PadChest and XRV weights has not been obtained; no X-rays have been inspected. There is already an audit of 16-bit grey PNG, support of that format in the manifesto and a local XRV adapter that requires fixed source, revised label map and checkpoint `safetensors` with strict load. It is not yet connected to the runner, it has no parity validation and cannot be run with current assets. The selection of variant and clinical rules are still pending signature. In addition, clause 7 of the BIMCV agreement requires written clarification before processing metadata or creating derivative devices; see [the access plan](PADCHEST_ACCESS_AND_METADATA_FIRST_2026-11-16.md).

| Componente | State observed | Integration requirement |
|---|---|---|
| Settings | `mimic_ch` and `mimic_nb` are listed as draft candidates. | Choose one primary variant; record the other, if preserved, as sensitivity. |
| Runner | The engineering run remains limited to individual CheXzero, MedCLIP and CXR-CLIP. | Integrate XRV office and CheXzero ensemble into a frozen Benchmark runner. |
| Cohorte | The manifesto accepts JPEG or PNG grey 16 -bit with binary reference; test only with synthetic data. | Create the PadChest manifest from metadata only after written authorization and signature of the protocol. |
| Weights | El adaptador XRV exige un `safetensors` local, fuente XRV instalada desde el commit fijado y carga estricta. | Identify, authorize, convert and hashear the official checkpoint in an isolated environment. The conversion has not been implemented or executed. |
| Exit contract | The adapter accepts configurable order and requires versionado/revisado map with SHA-256. | Sign the clinical mapping (including `Effusion` → pleural effusion) and validate it against the approved reference. |

## Projected data flow

The flow ends in a reproducible bundle. The last stage is a future execution on the supercomputer, initiated by the user; it is not part of this preparation.

```mermaid
flowchart LR
    accTitle: Integration of XRV and PadChest
    accDescr: Flow from authorized release and label rules to audited manifesto, local weight load and future controlled inference.

    source[Release PadChest authorized] --> labels{Manual source and ontology verified}
    labels --> manifest[Study Manifesto and PNG with footprints]
    manifest --> audit[Local image and coverage audit]
    checkpoint[Local and tense Checkpoint XRV] --> strict[Local construction and strict loading]
    audit --> inference[Future interference in the supercomputer]
    strict --> inference
    inference --> results[Tracable predictions and aggregates]
```

## 📥 Contrato de cohorte PadChest

The selection should be based on the release to which the equipment has access and on its effective documentation. The article describes annotations of manual and NN-generated reports; the repository also records that `MethodLabel` distinguishes values like `Physician` and `RNN_model`. The exact name of the field and its values must be checked against the approved release before building the manifesto; the origin of a label should not be inferred by its presence in a row. [PadChest, original article](https://arxiv.org/html/1901.07441) · [local source registration](LABEL_MAPPING_AND_REPLICATION_TARGETS_2026-11-12.md)

### Selection and unit of analysis

- **Unit:** study. Each study provides at most a front image chosen by a deterministic rule, documented and fixed before seeing the predictions.
- **Candidate views:** AP or PA. The priority when a study has both, the tipping and exclusions should be approved before freezing the cohort.
- **Unit:** maintain a stable patient pseudonym for bootstrap and grouped analysis. The original identifiers remain in the authorized environment and are not written in logs or compartable results.
- **Reference source:** include only entries that release it explicitly identify as manuals. Do not combine `Physician` tags with `RNN_model`.
- **Label values:** positive, negative, uncertain and not mentioned should be retained until a rule is adopted to convert them to binary reference. No mention automatically amounts to negative.
- **Ontology:** the aggregation of child-to-father concepts and the equivalence of terms are set on a map versioned with hash. Edema remains as a candidate sensitivity; its inclusion in primary analysis remains pending.

### Preparation and manifest

The current generic manifesto can audit JPEG or PNG monochromatic 16 bits when `image_format` is explicitly declared as `jpeg` or `png16_grayscale`; its tests are synthetic. This does not amount to a PadChest reader: it is still necessary to interpret the approved scheme, select cohorts and views, apply the signed ontology and produce binary references under the approved rules.

| Field added by estudio/imagen | Regla |
|---|---|
| `case_id`, `study_id`, `patient_group_id` | Pseudonyms HMAC hexadecimals; consistent within the cohort. |
| `relative_path` | Relative POSIX route, without `..` components, absolute or links that escape the root. |
| `image_format` | `png16_grayscale`; conservar el archivo original, no recodificar a JPEG. |
| `image_sha256` | SHA-256 encoded bytes from the selected file. |
| Pixel thread | SHA-256 on decoded pixel dimensions, mode and bytes, along with observed dtype and depth metadata. |
| `view` | Canon category `frontal`; native source and value are recorded in local manifest metadata. |
| References | Binary values by label only after applying the approved map and uncertainty policy. |
| `cohort_metadata` | ID and release version, split if applicable, SHA-256 from the label map, view rule, verified manual origin, counting and reader version. |

The audit must fail in the face of truncated images, unexpected format, hash discrepancies, pixel duplicates, unknown fields or notation values, multiple selections per study, coverage gaps or a release change. Public logs should only show aggregate counts, vistas/modos/resoluciones distribution, intensity ranges and label prevalence; never source routes or IDs.

PadChest is described with 16-bit PNG, but the actual type and range must be confirmed in the authorized release `maxval=65535`; this is a candidate specification that must be contrasted with the actual bytes, not a justification for automatically climbing any file to that range. No windowing, 8-bit conversion, investment, self-contrast or compression with loss without a documented and frozen rule. [XRV `datasets.py`, fixed commitment](https://github.com/mlmed/torchxrayvision/blob/be1cefcc4967c1143520070fb7d760dc3d485e07/torchxrayvision/datasets.py)

## The XRV Adapter Contract

### Checkpoint and architecture

- Record variant (`mimic_ch` or `mimic_nb`), official name of the artifact, URL of origin, SHA-256, code commit, licencia/t erminos and architecture.
- The XRV builder with `weights=...` should not be run on the runner: its route downloads weights and deerises with `weights_only=False`.
- The adapter must build the architecture locally without initializing pre-trained weights, loading the tensorial device started without network, and demanding strict match of all keys and forms. No partial weights or silent random initialization.
- `safetensors` or a `state_dict` accepted by the restricted load are candidate formats. The physical format of the official file is not known until it is inspected under a controlled conversion and left traces of entrada/salida and provenance.
- The checkpoint license must be reviewed in addition to the source code.

### Departures and semantics of scores

The code set list 18 outputs for both variants. The five outputs corresponding to the candidate task are:

| XRV Index | Nombre nativo | Candidate canonical label | State |
|---:|---|---|---|
| 0 | `Atelectasis` | Atelectasis | Candidato directo, sujeto a congelar el mapa. |
| 1 | `Consolidation` | Consolidation | Candidato directo, sujeto a congelar el mapa. |
| 4 | `Edema` | Edema | Candidate sensitivity, outside the proposed primary set. |
| 7 | `Effusion` | Pleural Effusion | Candidate equivalence; it requires explicit approval of the map. |
| 10 | `Cardiomegaly` | Cardiomegaly | Candidato directo, sujeto a congelar el mapa. |

The empty values of `targets` in other indices mean that they should not be assigned a clinical name per position or used for the task. Code references list `mimic_ch` and `mimic_nb`, label indices, 224 resolution and associated operating thresholds. [XRV `models.py`, fixed commit](https://github.com/mlmed/torchxrayvision/blob/be1cefcc4967c1143520070fb7d760dc3d485e07/torchxrayvision/models.py)

There is a critical distinction for calibration: the official `forward` applies sigmoid and, if you find `op_threshs`, rescale the result to bring that operating threshold to 0.5. This output should not be reported as raw probability or used as model calibration score.

The adapter must remove the logits from the classifier head before that remake and save `sigmoid(logit)` as a score in [0, 1] with semantics `uncalibrated_sigmoid_raw_logit`. They are scores of the unrecalibrated model; it should not be stated that they are calibrated probabilities. The order exported will be that of the canonical contract of the runner and each column must be linked to the `label_map_sha256`. The hash of the XRV map is calculated on JSON UTF-8 canonical with `schema_version: xrv-output-map-0.1.0`The order `labels` explicit and `native_label_by_output`, serialized with ordered and separator keys `,` and `:`; it is not enough to declare a hexadecimal chain; the mapping must be one- to- one.

### Preprocesamiento de imagen

The current audit and preprocessor only accept 16-bit monochrome PNG, record its footprint and apply XRV normalization `maxval=65535`The adapter rejects unsquare entries because the cut is not defined; the internal resolution of XRV is taken to 224 × 224 by the fixed route of the model. The Pillow reading should still be compared to the native route of the fixed commission and with an official reference of tensors before giving parity as approved. No windowing, investment or recoding has been applied. [XRV `datasets.py` and `utils.py`, fixed commitment](https://github.com/mlmed/torchxrayvision/tree/be1cefcc4967c1143520070fb7d760dc3d485e07/torchxrayvision)

## 🔒 Condiciones de bloqueo

The integration must remain non-executable and return an explicit error or `INSUFFICIENT_EVIDENCE` when any of these cases occur:

- The authorized release, the origin of the manual labels or the physical version of PadChest cannot be identified.
- The policy of AP/PA, uncertainty, no mention or hierarchy is not approved and registered with hash.
- An attempt is made to pass PNG to the existing JPEG reader or alter the image without declaring the pre-processing.
- The variant, hash, license or tensory state of the checkpoint are not verified.
- The tense state does not load strictly, the order of outputs does not match or the map `Effusion` → `Pleural Effusion` remains unapproved.
- An automatic discharge, an unrestricted deerialization in the runner is invoked, or the `op_threshs` reclimbing output is used for probabilistic metrics.

## Sequence to leave it executable

1. Confirm version and terms of access of PadChest, and review your image and notation scheme locally.
2. Approval of clinical and cohort decisions; freeze the map and deterministic rule of a view per study.
3. Complete the cohort contract from authorized metadata and determine the permitted effect of the 7 clause before generating manifests.
4. Connect the XRV adapter and the CheXzero ensemble to the runner and to the frozen configuration.
5. Identificar/verificar assets, play official exits in test tensors and validate PNG's preprocessing against source implementation.
6. Validate synthetic software and prepare optional computer bundle. Real execution requires a second explicit approval of the frozen protocol and datos/modelos. authorizations

The PNG audit, the mixed manifesto and the unitary contrato/preprocesador of the adapter were added in the current preparation. The focused suite reported 56 approved tests, including new synthetic checks. The XRV source set in this environment has not been installed, loaded the XRV checkpoint, verified official parity, generated a PadChest manifest or open clinical images. The 7 clause still blocks any actual processing until written clarification.

## ▪ Related sources and files

- TorchXRayVision, [`models.py` fijado al commit `be1cefcc4967c1143520070fb7d760dc3d485e07`](https://github.com/mlmed/torchxrayvision/blob/be1cefcc4967c1143520070fb7d760dc3d485e07/torchxrayvision/models.py).
- TorchXRayVision, [`datasets.py` fijado al mismo commit](https://github.com/mlmed/torchxrayvision/blob/be1cefcc4967c1143520070fb7d760dc3d485e07/torchxrayvision/datasets.py) y [`utils.py`](https://github.com/mlmed/torchxrayvision/blob/be1cefcc4967c1143520070fb7d760dc3d485e07/torchxrayvision/utils.py).
- Bustos et al., [PadChest: A large chest X-ray image dataset with multi-label annotated reports](https://arxiv.org/html/1901.07441).
- State of predictions and scientific questions: [`LABEL_MAPPING_AND_REPLICATION_TARGETS_2026-11-12.md`](LABEL_MAPPING_AND_REPLICATION_TARGETS_2026-11-12.md).
- Interfaces actuales a extender: [`inference.py`](../../src/cxr_auditbench/inference.py), [`cohort_manifest.py`](../../src/cxr_auditbench/adapters/cohort_manifest.py) y [`image_audit.py`](../../src/cxr_auditbench/adapters/image_audit.py).
