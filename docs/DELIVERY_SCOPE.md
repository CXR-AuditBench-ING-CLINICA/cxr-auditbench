# Scope of software delivery

* State to 16 November 2026. Preparation of 1 - 4 phases is authorized; inference requires a second approval of the frozen protocol. *

---

## What does it mean prepared?

The delivery brings together modules, contracts, configurations and documentation to organize a future execution. 56 focused bootstrap tests, image audit, manifests, mapping and XRV synthetic preprocessing were performed; 13 are for bootstrap. It also simulated coverage with 1.000 balanced cohorts; its limits are in [the coverage report](research/BOOTSTRAP_COVERAGE_2026-11-16.md). XRV tests do not charge official checkpoint or check numerical parity. No new clinical metrics are presented or confirmed support of official binaries or remote hardware is claimed.

No new Benchmark inferences, training, Checkpoints conversions, analysis of actual predictions or the scheduler's work have been initiated during this preparation. Data and computation access is not yet confirmed. No secrets need to be shared to complete hardware profiles, scheduler and routes.

The [project history](STATUS.md) keeps the CheXzero routes documented before this restriction. These records are not deleted or counted as validation of newly incorporated modules; they are also not an independent external evaluation.

## ▪ Components and available verification

| Componente | Implementation prepared | Current evidence and limit |
| --- | --- | --- |
| Registros y elegibilidad | Six model records, four datasets, lineage, access, labels and comparison barriers | Correct structural validation for 24 pairs; scientific and licensing barriers remain active. |
| Entrada y formatos de cohorte | CSV CheXpert; manifiesto mixto JPEG/PNG gris 16-bit | Synthetic tests; PadChest was not opened. The authorized reader from methadata is still missing. |
| Benchmark adapters | Individual CheXzero for prior engineering; MedCLIP/CXR-CLIP `draft`; local XRV adapter with revised map and strict load | Ten-member CheXzero is still missing and XRV is on the run. Checkpoint was not loaded. MedCLIP/CXR-CLIP is paused from the active MVP. |
| Metric and six-dimensional | General modules; paired macro-AUROC difference bootstrap per patient | 56 focused tests, including the simulation of coverage and synthetic cases of PNG/XRV. A balanced scenario does not value low prevalence, PadChest or real statistical sufficiency; XRV cases do not verify official checkpoint or parity. |
| Ofline analysis | Preparation of protocol and explicit connection of aggregates, evidence and card | Integration through fictitious executions in temporary directories; no real results are analyzed now. |
| Audit cards | Derivatives, dimension aggregation and JSON/Markdown/HTML | Synthetic tests of thresholds, CI, malicious text, references, copies, hashes and non-overwriting. No overall safety score. |
| Computer preparation | Bash, Slurm and PBS profiles as reusable templates | HPC is optional; no real GPU or Scheduler has been tested. The computer selection depends on institutional authorization and data terms. PBS is paused from the operational MVP. |

The analysis modules do not themselves acquire external data, subgroup notes or transformed pairs. For PadChest, clause 7 of the agreement widely prohibits derivatives; BIMCV and the institution must interpret in writing if they allow aggregate metadata, manifests and outputs before processing the dataset. The sources and limits of each implementation are in [CLASSIFICATION _ METRICS.md](CLASSIFICATION_METRICS.md), [EVALUATION _ SUITES.md](EVALUATION_SUITES.md), [MODEL _ ADAPTERS.md](MODEL_ADAPTERS.md), [AUDIT _ CARDS.md](AUDIT_CARDS.md) and [HPC.md](HPC.md).

## - The six dimensions

| Dimension | Software disponible | Condition pending to interpret real evidence |
| --- | --- | --- |
| External generalization | Comparison by site, EGG divide and worst WSP site | Eligible cohorts, compatible task and scale, revised ontology and sufficient lineage for an external affirmation. |
| Calibration | Brier y ECE cuando el contrato declara probabilidades | Verified output semantics, bins and prespecified support; an output in `[0,1]` does not demonstrate calibration. |
| Selective prediction | Risks -coverage and AURC with jointly treated emates | Rule of decision, trust, support and previously established policy of use. |
| Atajos y contrafactuales | Comparaciones emparejadas, SRI y CCR | Validated intervention, correct pairs and preservation of the objective; an arbitrary image transformation is not enough. |
| Subgrupos | Group support and SPR disparity | Authorized public categories, cohort correspondence and minimum justified support. |
| Acquisition theft | Matched comparisons between original and modified condition | Perturbations or conditions of acquisition justified and validated; no robustness results are generated without these pairs. |

EGG, WSP, PRR, SPR, SRI and CCR are identified as operational project proposals when appropriate; their implementation does not make them validated clinical indicators. `PASS`, `WARN` and `FAIL` states require prespecified rules. When rules, required intervals or sufficient evidence are missing, the card retains `INSUFFICIENT_EVIDENCE` and explains the reason.

## Compute environment

| Information | Current status | How is it represented |
| --- | --- | --- |
| Data and computer access | Not yet confirmed | PadChest's request follows as draft; secrets outside Git. GPU local or cluster must be authorized by the responsible organization. |
| Scheduler | Unconfirmed | Examples Bash, Slurm and PBS; the actual profile is then selected and completed. |
| GPU y VRAM | Unconfirmed | explicit devices and resources; no automatic selection or fallback. |
| Driver, CUDA and libraries | Unconfirmed | Specific environment to be fixed in destination, compatible with the adapter and the GPU. |
| Routes, counters, queues or partitions | Unconfirmed | Placeholders `REQUIRED` and `template` profiles block preparation as if they were real values. |
| Accurate data, weights and assets | They must be verified for the destination environment | Contracts, SHA-256, provenance, terms and offline files; are not downloaded or converted into this delivery. |

Generating a bundle does not run its scripts. The binary compatibility, necessary memory, numerical parity and determinism can only be checked in the approved system chosen. The user maintains the launch control and will give a second explicit approval once the frozen commit/hash is reviewed.

## - Tour after access

1. Sign the proposed scientific decisions and ask for access to PadChest metadata before images; check terms and the approved scheme.
2. Integrate the PNG loader, cohort rules and CheXzero and XRV ensemble adapters, with strict local loads and parity tests.
3. Complete synthetic validation, review optional compute profiles and prepare a reproducible bundle.
4. Freeze the protocol by commit/hash and request a second explicit execution approval.
5. Only after that approval and the authorized accesses, run replications and primary comparison; then calculate ∞ + IC and document evidence.

The current delivery covers software preparation and checks. Scientific acceptance, binary validation and operation in the authorized computation environment remain explicitly pending.

The current scientific design is in [RESEARCH_PROTOCOL.md](RESEARCH_PROTOCOL.md) and [PRIMARY_COMPARISON_2026-11-10.md](research/PRIMARY_COMPARISON_2026-11-10.md). The transferred calibration remains `INSUFFICIENT` until it documents a separate adjustment source of CheXzero and the selected DenseNet.
