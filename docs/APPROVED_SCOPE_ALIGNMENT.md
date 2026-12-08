# Alignment with approved specification

Source of authority: * CXR AuditBench Technical Specification *, 22 pages, approved by Dr. Fernando Villalba Meneses as mandated by the project. SHA256 of the PDF inspected: `a465026ba8fb3d2d1dc090a28f504837dbc0bf273dfb60be26701d4911303a9c`. Matrix pagation corresponds to the physical PDF. The states describe evidence of this review.

| Approved phase | Entrega preservada |
| --- | --- |
| I. Model Registry, Dataset Lineage and Benchmark Eligibility | Versioned record of models and releases, granularity of provenance, eligibility by checkpoint, pairs and task, clinical mapping and permissions. |
| II. Multidimensional Evaluation Engine | Evaluation with metrics per family, uncertainty per patient, fixtures, contracts and reproducible evidence. The applicability depends on the task and the data. |
| III. Cross-Model Audit Benchmark and Model Audit Cards | Valid comparisons, reports and cards by dimension with evidence, uncertainty, blocking reasons and limits of use. Cards do not carry a composite security score. |

CheXzero, MedCLIP and CXR-CLIP remain original targets. TorchXRayVision is documented as an additional comparator. MIMIC-CXR-JPG, CheXpert, PadChest and VinDr-CXR remain on the program, with specific eligibility for checkpoint and release, rights of use and task correspondence. PadChest CheXzero-XRV is a conditional initial experimental milestone. The synthetic challenge complements the program when testing audit controls.

The [Diversion record](PROTOCOL_DEVIATIONS_REGISTER.md), the [requirement matrix](REQUIREMENTS_TRACEABILITY_MATRIX.csv), the [state by dimension](SCIENTIFIC_DIMENSION_STATUS.csv) and the [rates of Appendix C](MVP_ACCEPTANCE_CRITERIA.md) are updated with each change. Synthetic tests verify code and contracts. External scientific validation requires admissible evidence and evaluation under approved protocol. HPC preparation is documented with releases, runtime and jobartifacts.
