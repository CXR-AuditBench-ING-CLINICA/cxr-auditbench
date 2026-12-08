# CXR-AuditBench

CXR-AuditBench is a research prototype for reproducible, auditable evaluation of chest-radiograph AI. It traces each result to the model configuration, dataset release, reference labels, evaluation protocol, and supporting artifacts.

## What the project does

- Registers datasets and model checkpoints, documents lineage, and checks whether a comparison is eligible.
- Evaluates discrimination, calibration, uncertainty, selective prediction, distribution shift, robustness, subgroup performance, attribution, and computational reproducibility when the task and evidence support each analysis.
- Reports results by dimension in Model Audit Cards and the Scientific Observatory. The project provides no composite safety score or certification for clinical use.

The initial scope is multilabel classification. Localization and segmentation require compatible outputs and reference annotations. The integrated NIH research includes six configurations from TorchXRayVision, CheXzero, MedCLIP, and CXR-CLIP, with distinctions between engineering verification, within-cohort evidence, and external validation. The original PadChest milestone remains subject to dataset access, checkpoint-specific lineage, validated mappings, and protocol approval. A passing software test does not establish scientific eligibility.

## Quick start

Requires Python 3.11 or later and uv. Run these commands from the repository root.

~~~sh
uv sync --frozen
uv run --no-sync cxr-auditbench registry validate
uv run --no-sync cxr-auditbench registry eligibility --all
~~~

The eligibility command exits with code 3 when it finds unresolved gates. This is an expected outcome for ineligible comparisons. See the [CLI guide](docs/CLI.md) for commands and exit codes.

## Repository guide

| Path | Contents |
| --- | --- |
| [registry/](registry/) | Models, datasets, label ontology, source evidence, and lineage |
| [configs/](configs/) | Versioned protocols and benchmark configuration |
| [src/cxr_auditbench/](src/cxr_auditbench/) | Adapters, evaluation, evidence, and audit-card reporting |
| [schemas/](schemas/) | Manifest, prediction, and evidence contracts |
| [tests/](tests/) | Synthetic tests of contracts, adapters, metrics, and reporting |
| [observatory/](observatory/) | Evidence browser and export tooling |
| [manuscript/ieee-access/](manuscript/ieee-access/) | Manuscript source, figures, and aggregate evidence |
| [docs/](docs/) | Architecture, research protocol, implementation, and reproducibility |

Start with the [architecture](docs/ARCHITECTURE.md), [delivery scope](docs/DELIVERY_SCOPE.md), and [research protocol](docs/RESEARCH_PROTOCOL.md). The [PadChest comparison](docs/PRIMARY_BENCHMARK_COMPARISON.md) documents its paired evaluation design. The [scientific release guide](docs/research/SCIENTIFIC_RELEASE.md) describes the NIH evidence and Observatory. Operational instructions are in the [HPC guide](docs/HPC.md) and [reproducibility guide](docs/REPRODUCIBILITY.md).

## Data and model access

Access to each dataset and checkpoint is governed by its provider and the applicable project protocol. Keep source radiographs, raw reports, per-image predictions, model weights, and credentials outside this repository. See the [data governance policy](docs/DATA_GOVERNANCE.md).

## License

The original project software and its first-party implementation documentation are available under the [Apache License 2.0](LICENSE). Datasets, model checkpoints, third-party software and assets, the IEEE template, and scientific manuscript or figure content remain subject to their applicable rights and terms. See [NOTICE](NOTICE) for scope.
