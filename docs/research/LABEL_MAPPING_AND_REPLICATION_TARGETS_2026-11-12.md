# Candidate map of labels and replication references
**Date of documentary review:** 12 November 2026
**State:** draft for scientific review; does not freeze protocol.

This document proposes an initial mapping for the comparison CheXzero- TorchXRayVision in PadChest and records what published results could be used to check implementation. No data were downloaded, no predictions were generated and no experiments were performed.

## 1. Candidate mapping for primary comparison

Four candidate labels are proposed: atelectasia, cardiomegaly, consolidation and pleural effusion. oedema is out of the primary comparison and can be evaluated as sensitivity. Labels appear in the candidate models; PadChest publishes a hierarchical ontology that requires deciding how to add child terms before building the binary target. Therefore, this table does not amount to a frozen mapping. [E1-E3]

| Candidate canon concept | CheXzero: n/prompt Condition | TorchXRayVision: output | PadChest: hallazgo nativo descrito | Status and pending decision |
|---|---|---|---|---|
| Atelectasia | Atelectasis; positivo “atelectasis” frente a “no atelectasis” | Atelectasis | atelectasis, CUI C0004144 | Candidate. Define if the subtypes are added to the father and how an unmentioned label is coded. [E1-E3] |
| Cardiomegalia | Cardiomegaly | Cardiomegaly | cardiomegaly, CUI C0018800 | Near Candidate. Confirm the columna/c ID of the authorized version and rule for not mentioning. [E1-E3] |
| Consolidation | Consolidation | Consolidation | consolidation, CUI C0521530, in the hierarchy under alveolar pattern | Candidate. Define if descent findings, such as air bronchogram, are included and verify the code of the authorized version. [E1-E3] |
| Derrame pleural | Pleural effusion | Effusion | pleural effusion, CUI C2073625 | Candidate with possible range difference. Define treatment of child terms, such as localized pleural effusion, and verify that the generic output Effusion is interpreted as the same concept. [E1-E3] |
| Edema (sensibilidad) | Oedema | Edema | pulmonary oedema appears in the PadChest differential diagnosis hierarchy | Temporarily excluded from primary: a differential diagnosis is not equated to a radiographic finding without justification. [E1-E2] |

### Rules for the construction of the missing target

- Use only the manual reference of PadChest; distinguish it from the automatic labels generated for the rest of the dataset. [E2]
- Solve the codes and hierarchy from the label file of the really authorized version; the article describes the ontology, but does not determine how the file that will be obtained is encoded.
- To define for each label what they mean positive, negative, uncertain and not mentioned. Do not automatically convert the absence of a mention into negative.
- For a parent label, fix before inference if your children are added; apply the same rule to all models.
- Keep the study as an analysis unit and freeze a rule to choose a front image AP/PA per study. The rule and set of IDs will be fixed before reading predictions.
- Do not change yet registry/labels.yaml: it remains empty and with pending_ontology_review, as appropriate until these decisions are resolved.

### Implications of TorchXRayVision's official charger

The official PC_Dataset of TorchXRayVision should not be used as a cohort selector of this protocol. In the revised commit, its default configuration selects PA views, groups by PatientID and conserves the first row per patient, applies an age filter based on 2019 - PatientBirth, excludes a fixed list of files and derives labels with text searches in Labels and seed rules. That route does not set the manual reference per study and the AP/PA selection required here. [E6]

The class loads the images with imread and normalizes them by maxval = 65535 before the transformations. That figure and the sequence of transformations are a reference of implementation, but the entry must be verified against the authorized release and its real profundidad/rango. The primary cohort needs an own loader that preserves studies, filters the manual notation with a documented variable and applies the approved rules of view and ontology. [E6]

The official DenseNet charger requests torch.load with weights_only = False and its weight route can download the file automatically. The failed-closed runner should not invoke that path by default. Before integrating the adapter you have to choose a verifiable safe tense state and a local construction without downloads, or document a controlled and traceable conversion. [E3]

The original article by PadChest reports 39,039 images linked to 27.593 manual reports; CheXzero reports a manual evaluation of PadChest with 39,053 images. The difference of 14 images must be reconciled with editing, files, hashes, filters and identifiers before freezing the cohort. [E1-E2]

## 2. CheXzero's numerical references

The following figures are published references, no approval tolerances. CheXzero describes an ensemble of the ten best classified checkpoints by CheXpert validation medium AUROC, averaging probabilities after softmax. An individual checkpoint should not be compared as if it were that ensemble. [E1]

| Cohorte publicada | Tag | AUROC (IC 95%) | Reading for replication |
|---|---|---:|---|
| CheXpert test, n=500 | Atelectasis | 0.816 (0.777–0.852) | Candidate reference; match checkpoint/ensemble, split, prompt and label treatment. [E1] |
| CheXpert test, n=500 | Cardiomegaly | 0.906 (0.876–0.930) | Candidate reference; the figures in the article table correspond to the published CheXzero method. [E1] |
| CheXpert test, n=500 | Consolidation | 0.892 (0.823–0.947) | Candidate reference. [E1] |
| CheXpert test, n=500 | Pleural effusion | 0.932 (0.906–0.955) | Candidate reference. [E1] |
| CheXpert test, n=500 | Oedema, sensibilidad | 0.897 (0.864–0.928) | Sensitivity; outside the proposed primary K. [E1] |
| PadChest manual, n = 39.053 according to CheXzero | Atelectasis | 0.798 (0.780–0.817) | Published external reference of the CheXzero ensemble; the n differs from the PadChest count. [E1-E2] |
| PadChest manual, n = 39.053 according to CheXzero | Cardiomegaly | 0.898 (0.894–0.903) | Published external reference of the ensemble; review etiqueta/c equality codes. [E1-E2] |
| PadChest manual, n = 39.053 according to CheXzero | Consolidation | 0.871 (0.851–0.888) | Published external reference of the ensemble; review padre/hijo. rule [E1-E2] |
| PadChest manual, n = 39.053 according to CheXzero | Pleural effusion | 0.958 (0.953–0.963) | Published external reference of the ensemble; review rule of descending terms. [E1-E2] |
| PadChest manual, n = 39.053 according to CheXzero | Oedema, sensibilidad | 0.961 (0.946–0.974) | Sensitivity; the original article of PadChest places pulmonary oedema in differential diagnoses. [E1-E2] |

A published AUROC macro of four labels as a replication gate is not fixed: it depends on the same cohort and the same mapping rules being confirmed. Any calculated average of the table would be descriptive, not a new published result or an acceptance criterion.

## 3. Status of references for TorchXRayVision

| Artefacto | Evidence available | Direct replication reference? | Decision |
|---|---|---|---|
| DenseNet121 mimic_ch | The official code set identifies the checkpoint file, its outputs and input resolution 224. Cohen et al. 's article presents comparisons between domains for models trained with MIMIC_CH and communicates a three-model ensemble per dataset. [E3, E5] | Not established for the published seed0 file: there is no evidence that weights, seeds, ensemble, code version, cohort, mapping and preprocessing match. | INSUFFICIENT as a numerical replication gate to link a published table or output to that specific file. |
| DenseNet121 mimic_nb | The official code set identifies the file of the checkpoint, its outputs and input resolution 224. Cohen et al. present results of the MIMIC_NB family, with ensemble by dataset. [E3, E5] | Not established for the seed0 file published for the same reason. | INSUFFICIENT as a numerical replication gate. |
| densenet121-res224-all on PadChest | The official benchmarking table publishes values for the "all" model in PadChest's 20%. The documentation identifies "all" as being trained with several datasets that include PadChest. [E3-E4] | No. This differs from the proposed MIMIC-only artifact and includes PadChest in training. | Do not use it as an external generalization reference or mimic_ch/mimic_nb. replication gate |
| Cohen et al., cross-results | The article compares MIMIC_CH/MIMIC_NB families with other domains and averages three models per dataset. [E5] | Context reference of the family, not necessarily of the checkpoint currently published by TorchXRayVision. | It can contextualize, but does not determine PASS/FAIL for an individual file. |

For now, the replication gate for TorchXRayVision remains **INSUFFICIENT**: no PadChest figure was found in the revised primary sources that can be unambiguously attributed to the current checkpoint seed0 mimic_ch or mimic_nb. This lack is not replaced by the figure of a "all" model or by the average of three models.

## 4. Criterion to convert a candidate reference to replication gate

Before enabling the primary comparison, record for each adapter:

1. Identifier, provenance, SHA-256, architecture, seed and number of models of the device evaluated.
2. Version and hash of the reference dataset; exact split, analysis unit, eligible IDs and denominator.
3. Tags, origin of annotation, ontology, padre/hijo rule and policy for incertidumbre/no mention.
4. Preprocessing of images and model input; for CheXzero, exact prompts and logits/probabilidades. aggregation rule
5. Definition of AUROC and management of scores, empates, absences and labels without positivos/negativos.
6. Maximum acceptable difference against the figure published, defined before implementation and with justification.

The 1 - 6 points are still not closed. No numerical tolerance is assigned from the published intervals: these intervals describe uncertainty from the original study and do not indicate in themselves what implementation discrepancy is acceptable. If an aligned reference cannot be identified, the state is INSUFFICIENT and the comparison door is not opened.

## 5. Revised primary sources

The opening and reading of these sources by the agent does not replace the final verification by a person on the team. The IDs allow the source and its locator to link statements of this document to the source.

| ID | Fuente y localizador utilizado | Use in this document |
|---|---|---|
| E1 | Tiu et al., article CheXzero, Nature Biomedical Engineering (2022), [full text in PMC](https://pmc.ncbi.nlm.nih.gov/articles/PMC9792370/), Table 1, Figure 3 and associated text, Table 5, methods "Meeting" and "Statistical analysis." | n and AUROC by CheXpert and PadChest; selection and average of ten checkpoints. |
| E2 | Bustos et al., original article PadChest (2019), [HTML of the article](https://arxiv.org/html/1901.07441), abstract, Table 7, Appendix A. 1.1 and A. 1.2. | Hierical tags, conceptos/CUI, differential findings and diagnoses; original manual counts. |
| E3 | TorchXRayVision, [models.py in commit be1cefcc4967c1143520070fb7d760dc3d485e07](https://github.com/mlmed/torchxrayvision/blob/be1cefcc4967c1143520070fb7d760dc3d485e07/torchxrayvision/models.py), mimic_ch/mimic_nb definitions, DenseNet targets and checkpoint load. | Checkpoint names, outputs, resolution and use of torch.load with weights_only = Fake on the official route. |
| E4 | TorchXRayVision, [BENCHMARKS .md official](https://raw.githubusercontent.com/mlmed/torchxrayvision/master/BENCHMARKS.md), header and table PadChest; mutable branch, results updated by the repository the 23 - 07 - 2023. | Scope of the benchmarking table and distinction against the MIMIC -only candidates. |
| E5 | Cohen et al., "On the limits of cross-domain generalization in automated X-ray prediction," MIDL 2020, [article](https://proceedings.mlr.press/v121/cohen20a/cohen20a.pdf), section 3 and Figure 1 - 2. | Context of cross-results and ensemble note of three models per dataset. |
| E6 | TorchXRayVision, [datasets.py in commit be1cefcc4967c1143520070fb7d760dc3d485e07](https://github.com/mlmed/torchxrayvision/blob/be1cefcc4967c1143520070fb7d760dc3d485e07/torchxrayvision/datasets.py), class PC_Dataset: views, grouping, age, exclusions, label rule, reading and standardization. | Default Loader Behavior and own loader cohort requirements. |

**Verification limit:** primary sources opened by Codex the 12 - 11 - 2026; human verification of clinical concepts, mapping and exact device correspondence is pending.
