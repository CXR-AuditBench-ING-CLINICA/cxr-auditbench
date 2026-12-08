# CXR -AuditBench: project blueprint

_ Summary for planning and presentation. Updated 30 November 2026 from the comprehensive technical report and the documentary inspection of the repository; no tests or inference were performed for this update. _

---

## The project's Blueprint

**CXR -AuditBench** is a modular and traceable benchmark to evaluate chest X-ray models between datasets and conditions. It seeks to keep the exact model artifacts, versions of datasets, label mapping, inference, statistical evaluation and reports connected by an explicit source.

### Global scope and first milestone

The approved scientific proposal retains three phases: (I) registration, lineage and eligibility; (II) multi-dimensional assessment engine; and (III) frozen benchmark with Model Audit Cards. The overall scope includes external generalization, calibration, uncertainty and abstention, OOD, short cuts and counter-current, subgroups, acquisition robustness, n/XAI located when the task allows, reproducibility and computational behavior. The MVP of two models is the first executable milestone of this platform, not a replacement of its range.

The proposed MVP compares the **published ensemble of ten CheXzero checkpoints** with * TorchXRayVision DenseNet121 `mimic_ch` **, on the same eligible studies of PadChest with manual reference. `mimic_nb` is proposed as a sensitivity analysis. As a supplementary question, **Benchmark Integrity Challenge (BIC)** * would assess whether the controls detected so invalid without an unacceptable rate of false blockades, using only fixtures or a synthetic approval of Padchestone has not yet been executed.

The project does not summarize the evidence in a single security score. It presents estimates, uncertainty, support, provenance and explicit state `INSUFFICIENT_EVIDENCE` when evidence or a prespecified rule is missing.

## The project's architecture

```mermaid
flowchart LR
    accTitle: CXR-AuditBench Architecture
    accDescr: The exact data and artifacts pass through cohort preparation, image audit, adapters, inference, combined statistical evaluation and evidence report. The components still pending for the MVP are marked.

    cfg["Protocol, registration and map of versioned labels"] --> elig["Eligibility and lineage"]
    data["Authorized dataset and manual labels"] --> cohort["Cohort reader and study selection\nPadChest integration pending"]
    cohort --> audit["Image decoding and audit\n16-bit grey PNG support prepared"]
    model["The exact weights and source of the model"] --> adapt["Adapters\nEnsemble CheXzero pending\nXRV integration to the pending runner"]
    audit --> adapt
    elig --> adapt
    adapt --> infer["Standard predictions by study"]
    infer --> eval["Primary evaluation\nΟ macro- AUROC + patient-grouped CI"]
    cohort --> eval
    eval --> evidence["Evidence and audit report"]
    cfg --> evidence
```

| Module | Responsabilidad | Status for MVP |
|---|---|---|
| `registry/` | Register models, datasets, labels, access and known lineage | It exists; the registration of lineage and eligibility is documented. |
| `adapters/` | Translate specific inputs and outputs to shared contracts | There is an adapter for a Checkpoint CheXzero for prior engineering; the ensemble and XRV integration to the runner are missing. |
| `harmonization/` | Apply versioned and revised mapping between labels | The structure exists; the PadChest mapping and its clinical approval are missing. |
| `inference/` | Produce standard predictions from an eligible and frozen configuration | There is a general runner; the PadChest cohort and the office of the target adapters are missing. |
| `evaluation/` | Calculate primary estimate, uncertainty and secondary analysis separately | There are general modules; the peer-to-patient bootstrap is implemented and evaluated synthetically. |
| `evidence/` y `reporting/` | Maintain provenance and export estimates, limits and states | There are cards and reports; there is still no PadChest evidence. |
| `configs/`, `schemas/`, `scripts/` | Definir contratos, configuraciones y operaciones reproducibles | They exist; the computation profiles are templates, not actual hardware validations. |

**X-ray flow to result:** once the data is authorized, the reader selects eligible studies and their manual labels; the audit verifies the image representation; each exact model adaptor produces scores; the predictions are aligned with the labels per study; the primary analysis calculates the paired contrast and its uncertainty per patient; finally, the evidence layer records inputs and limitations. The inference adaptor does not decide whether the comparison is scientifically valid: this depends on the protocol and the lineage verifications.

## - Research questions

### Global question of the project

Can an auditable infrastructure identify generalization, calibration, abstention, OOD, short cuts, subgroups, robustness and reproducibility that the original published metrics do not show?

### Proposed primary research question

In the same eligible studies of PadChest with manual reference labels, what is the paired difference of macro-AUROC between the published ten-checkpoint CheXzero and TorchXRayVision DenseNet121 `mimic_ch`?

\[
\Delta = \operatorname{macroAUROC}(\text{CheXzero}) - \operatorname{macroAUROC}(\text{XRV mimic\_ch})
\]

An interval of 95% is proposed by a patient-grouped paired bootstrap, using the same resampled patients for both models. This contrast compares two published artifacts; it alone does not identify a causal effect of "zero- shot" training against "supervised." The pair of models, the cohort, the label mapping, the vistas/im rule and other decisions should be approved and frozen.

### Secondary questions (only if specified and supported)

1. Does the primary contrast change under predefined sensitivity options, such as `mimic_nb`, the treatment of the label hierarchy or a single PA cohort?
2. How do estimates vary by label and by eligible layers of view, showing support and uncertainty for each layer?
3. Do the exact implementations reproduce the exits from your official sources with identical inputs and within a declared tolerance before assessing?

### Additional question on the integrity of the benchmark

Do lineage controls, key alignment, artifacts identity and frozen protocol reduce the acceptance of invalid comparisons against a reference flow, maintaining a rate of false predeclared blocks? This question evaluates the platform, not the clinical performance of the models.

The transferred calibration, the sensitivity to prompts, the selective prediction, the robustness of acquisition, the disparities between subgroups and the general six-dimensional framework are left as separate or future analysis. They do not automatically enter the result of the MVP: each one needs a valid estimation, data authorization, support and prespecified rules. The calibration transferred from MIMIC is currently recorded as `INSUFFICIENT`because a clean and disjoint source lineage has not been established for the two proposed models.

## What is to be assessed?

The MVP seeks to assess the **comparative discrimination in a common cohort outside the training**, with explicit uncertainty and provenance. It also seeks to check that the software adapters correspond to the official implementations before analyzing their predictions.

The result alone will not demonstrate clinical safety, benefit for patients, causal superiority, equivalence or generalization to all hospitals. It will not be stated that the models are "comparable" or "equivalent" without a scientifically justified and approved margin before seeing the results. PadChest already appears in published evaluations: it must be described as external to the relevant but previously reported training corpus; not as a new or blind set.

## - current State

### State to 30 November 2026

Technical review reports 397/397 verifications in the Linux environment with expanded CPU dependencies, but the verifications are engineering and do not show clinical performance **0 of 24 pairs model-dataset** they met external eligibility; **12 hashes** they identified candidate files, without showing numerical parity; and the record kept **18 open findings** (1 P0, 12 P1, 4 P2 and 1 P3) There is no primary estimate of PadChest. These values are the transcribed base line of the November 30 report and were not reexecuted.

After that instant, local changes were incorporated: alignment of the bootstrap by study IDs; hash calculated on the map XRV canonical one-to-one; CLI/HPC door to compare protocol bytes with the SHA-256 approved before reading the location of the dataset or loading weights; RPD added on study differences - label of all repetitions; lineage with explicit evidence range; and controls of optional and Linux execution dependencies. The publication evidence is now separated from the data that have not been validated and has not been tested as an accurate data-based change.

### Preparado en el repositorio

- Modular record, lineage documentation, datos/modelos contracts, evaluation modules, evidence records and card and report generation.
- Patient-pounded Bootstrap for the proposed difference of macro-AUROC.
- **56 approved focused tests** for bootstrap, image audit, manifests, map of labels and synthetic XRV contracts were recorded. They did not load official weights or set numerical parity.
- A bootstrap simulation in 1.000 balanced cohorts reported empirical coverage of 94,1% (Wilson's Mount Carlo IC to 95%: 92,46% - 95,40%). It is a software check in a single balanced scenario, not evidence of performance or accuracy in PadChest.
- Metadata-first access and review plan by PadChest. According to the latest status record, the application was an unsent draft; no metadata or PadChest images had been downloaded or processed.

### Historical engineering execution (not the MVP benchmark)

A single Checkpoint of CheXzero - not the ten-model ensemble - was executed in CheXpert- v1.0-small validation: **202 front images of 200 studies and 200 patients**. The scores of several images were averaged by study. It is an engineering execution on development data, not an independent external evaluation or a replica of the published ensemble.

| Hallazgo | AUROC | Average accuracy (AP) | Brier | ECE |
|---|---:|---:|---:|---:|
| Atelectasia | 0.7829 | 0.6168 | 0.2483 | 0.2124 |
| Cardiomegalia | 0.8444 | 0.7131 | 0.2447 | 0.2532 |
| Consolidation | 0.8845 | 0.5443 | 0.2486 | 0.3401 |
| Edema | 0.8746 | 0.7291 | 0.2461 | 0.2949 |
| Derrame pleural | 0.8824 | 0.8063 | 0.2460 | 0.3150 |

Three repetitions in CPU produced zero differences in 1.000 scores compared by study. No confidence intervals were estimated; Brier and ECE of this cohort do not demonstrate clinical calibration.

### Requirements before running the benchmark

1. Close authorization and governance: release, permitted uses, users, host, derivatives, retention, publication and ethical determination.
2. Complete identity and eligibility: fleshy weight hashes, called digo/licencias, artefact-level lineage and pairs without `UNKNOWN` for external claims.
3. Approval of cohort and clinical map: reference rules, semantics, views, exclusions, duplication and support.
4. Integrate the reader and the models; demonstrate key alignment, parity and execution with fixtures without access to evaluation images.
5. Freezing by estimating, supporting, replicas, uncertainty and secondary analysis; all modified digest requires another approval.
6. Complete the G1-G7 preflight and obtain the second explicit authorization before inferring into the confirmatory cohort.

OTRI remains outside the software: it does not yet have an approved operational definition and it lacks clinically valid counterfactual pairs.

The detail is in [project status](STATUS.md), [delivery scope](DELIVERY_SCOPE.md), [research protocol](RESEARCH_PROTOCOL.md), [unsigned decisions](research/DECISIONS_FOR_SIGNATURE_2026-11-16.md) and [PadChest access plan](research/PADCHEST_ACCESS_AND_METADATA_FIRST_2026-11-16.md). HPC/scheduler templates are optional; no specific supercomputer is a methodological requirement.

## The project's potential development

The potential contribution is **methodological and reproducibility**: a modular flow that connects the exact lineage of models and data with eligibility verifications, a common cohort-like comparison, uncertainty at patient level and reports that keep the state of insufficient evidence rather than complete gaps with a score. The design also separates offline analysis inference, to review and report predictions without silently changing the model or protocol.

It should be presented as a **potential contribution**, not as "the first benchmark" or as a proven scientific finding. The main comparison has not been implemented, several decisions remain unsigned and a focused bibliographic review is missing to determine what aspects are novel against existing chest X-ray benchmarks. PadChest also has published assessments. The statement of novelty must be made after that review and to obtain auditable results.

## - Project documents

- [Architecture](ARCHITECTURE.md)
- [Research Protocol](RESEARCH_PROTOCOL.md)
- [Hoja de ruta](PROJECT_ROADMAP_2026-11-16.md)
- [Summary of the historical performance of CheXzero](../outputs/chexzero-first-run-summary.md)
- [Synthetic bootstrap coverage](research/BOOTSTRAP_COVERAGE_2026-11-16.md)
- [Primary comparison and lineage review](research/PRIMARY_COMPARISON_2026-11-10.md)
- [PadChest access and metadata review -first](research/PADCHEST_ACCESS_AND_METADATA_FIRST_2026-11-16.md)
