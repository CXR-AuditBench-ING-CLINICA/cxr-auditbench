# Monitoring of findings - November 30 review of 2026

The review reported 18 technical findings and the Benchmark Integrity Challenge (BIC - 01 - 10). The table keeps that inventory and separates unvalidated code changes from scientific, legal or access requirements that cannot be resolved by implementation. No finding is marked closed at this stage.

| ID | Correction requested | Preparado en el repositorio | Status and closure pending |
| --- | --- | --- | --- |
| CXR-001 | explicit gate before replicated n/evaluaci confirmation on. | Protocol signed by hash, prior validation and requirement for separate approval of documented implementation phase. | Partial. The future authorization and exact gate of the investigation officer before the implementation phase is missing. |
| CXR-002 | The runner must send the chosen MVP models. | 10-member CheXzero and XRV `mimic_ch` / `mimic_nb`; configuration templates. | Locally implemented, unvalidated; no weights were charged. |
| CXR-003 | Lector PadChest que preserve unidad, vista, referencia manual y claves. | JSONL cohort contract prepared with hashes, optional view detail, fingerprinted selection rule and PNG16. | Open. No reader was implemented from PadChest; it depends on access, release and approved formats. |
| CXR-004 | Do not align models by row position. | Comparator unites per study, verifies pacientes/referencias/vista and verifies the same set of origin hashes declared in both manifiestos/artefactos. | Locally implemented, not validated with fixtures or predictions. The authenticity of the source hash depends on the authorized cohort builder. |
| CXR-005 | Verify XRV output map identity. | Canon hash one-to-one of the map and revision requirement in the XRV configuration. | Implemented locally, without clinical decision of the final map or validation. |
| CXR-006 | Validate the approved SHA-256 protocol before opening datos/pesos. | CLI validation and protocol comparison; inference gate already compares bytes before reading the location or building the model. | Code prepared, without validating the operational order in the target host. |
| CXR-007 | Documentar permiso institucional, custodia, host y egreso. | Gate G1 and acceso/custodia notes kept in protocol and roadmap. | Open. It requires real permissions and institucional/proveedor. review |
| CXR-008 | Faithful changes by model for JPEG/PNG16 and geometry. | XRV contract for PNG16, center-crop and resize; CheXzero conserves the JPEG route. | Partial. decidir/implementar is missing and review the original PNG16 → JPEG conversion from CheXzero, then make parity of both adapters. The SHA-256 source is a statement of the cohort builder, it is not recalculated against a second original on this route. |
| CXR-009 | Identify exact weights, hashes and licenses. | Template with the ten names CheXzero and hashes pending; XRV configuration for export tensor- only fingerprinted. | Open. No localizaron/stagearon pesos; weight terms and unsolved redistribution. |
| CXR-010 | Distinguish specific lineage of the Checkpoint and familia/publicaci on. | `lineage_evidence_granularity` declared; familia/publicaci on claims do not prove independence of a checkpoint. | Partial. There is no evidence of specific lineage of the final files. |
| CXR-011 | Handle rare support and uncertainty explicitly. | Macro- AUROC pounded by patient, minimum 2,000 replicates and explicit support parameters in the comparison protocol. | Partial. Minimum and precision plan require signature and authorized data; no actual prevalence was analyzed. |
| CXR-012 | Separar dependencias base y de inferencia; no ocultar fallas de extras. | Jobs separados de CI y dependencias opcionales. | Configurated, without running CI or reviewing the result. |
| CXR-013 | Preserve the historical bundle or declare its absence. | The roadmap maintains the absence of JSONL/manifiestos as a limitation. | Abierto. No reconstruir predicciones perdidas; localizar o documentar formalmente el bundle. |
| CXR-014 | Interrupciones, reintentos y recursos medidos. | Handling signs end in `interrupted`; recorded peak memory when available; no-summary; analysis requires `complete`. | Partial. `SIGKILL` can leave `running`; it was not validated in a scheduler. |
| CXR-015 | Independent source per patient for transferred calibration. | Source calibration → PadChest declared `INSUFFICIENT` with available evidence. | Open by lineage. Do not use MIMIC split without documentary evidence of separation of both models. |
| CXR-016 | Compatibility of systems and file permissions. | Runner declara Linux; no acepta Windows silenciosamente. | Declared mitigation, not multi-platform support. Valid in target Linux; Windows not implemented. |
| CXR-017 | Define RPD and the OTRI counter-current intervention metric. | RPD uses median group of absolute differences studied - label on repetitions. | Partial. OTRI remains unimplemented until it defines valid pairs and estimating. |
| CXR-018 | Decide repository license and review third-party licenses. | README records that the project license is pending; sources keep separate states for code, weights and data. | Open. Decision of holders and review of each permit. |
| BIC-01–10 | Test controls against invalid scenarios and clean controls with independent oracle. | Requirements and scope are on the remediation sheet. | Not performed. adieron/ejecutaron fixtures were not aºand BIC results were not generated. |

## Related scientific corrections

- The proposed primary estimate is the combined difference of macro-AUROC in the same cohort and with bootstrap per patient. PASS/WARN/FAIL thresholds are not signed.
- An absence of statistical difference is not interpreted as equivalence. The comparator can assess whether an IC of the 95% falls into a declared margin, but does not implement a formal equivalence test.
- The MIMIC-transferred calibration remains `INSUFFICIENT`; no temperature or Platt is adjusted until an independent source is tested per patient.
- The edema label, the final set of labels, age, sex, view and exclusions require clinical justification n/firma. Synthetic and OTRI disturbances are preserved as secondary phases.
- The three project objectives are maintained. This first MVP does not replace calibration suites, abstention, subgroups, shortcuts, shift, acquisition, location n/XAI or repeatability.

## Scope of this update

The whole new code described above is just preparation. No tests, CI, BIC, experiments, inferences, or results analysis were run. PadChest's images or metadata were not opened, no checkpoints were loaded and no fictitious hashes were completed.
