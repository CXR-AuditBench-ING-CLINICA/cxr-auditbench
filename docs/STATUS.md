# Audit Update - 30 November 2026

This section incorporates the comprehensive technical review of 30 November 2026, referring to `main` in `18107d5` and `feat/padchest-benchmark-preparation` in `1be5557`. Summarize transcribed evidence of that review; it does not represent a new implementation of the repository.

### Corrections prepared after review

In the current continuation, the local office of the CheXzero and XRV ensemble, its incomplete templates, a primary patient-like comparison and a stricter contract to match source images, studies, patients and references were added. The guide was also separated from the comparison and descriptions were corrected that claimed that there were no model routes. The current manifesto is `engineering-run-0.4.0`.

These changes remain without independent validation. No tests, CI, BIC, models or scor analysis were corrected, and no x-rays or PadChest metadata were read acceso/autorizacion, reader, approved conversion from PNG16 to JPEG for CheXzero, assets/hashes/licencias, signature of labels and statistical rules, numerical parity and specific approval before the execution phase. Therefore, the review of 18 findings and the BIC challenge remains an open base line; no finding is declared closed.

- **Scope:** the three-phase scientific proposal and its multidimensional dimensions are preserved. The CheXzero- XRV comparison in PadChest is the first MVP, not the total scope of the project.
- **Benchmark status:** there is no primary estimate of PadChest and the review records 0/24 pairs model- dataset eligible for an external affirmation.
- **Engineering:** the review records 397/397 Linux checks with expanded CPU dependencies. They are ticas/de software synth checks; they do not demonstrate clinical performance or adaptor parity.
- **Identity:** 12 weight hashes verify the identity of candidate files, not the numerical equivalence of official routes.
- **Findings in that snapshot:** the review recorded 18: 1 P0, 12 P1, 4 P2 and 1 P3. It is the base line prior to the local corrections below, not an updated count or an affirmation that all remain intact.
- **Access:** according to the revised evidence, the PadChest access was still without documented authorization and the methadata-first request had no shipping record. No metadata or images should be read until the permissions were resolved.
- **Historical results:** CheXpert's figures come from the project documentation; JSONL/manifests were not available to recalculate them independently.
- **Subsequent local reprocessing:** The Paid Bootstrap aligns each model by study ID; the XRV adapter verifies that the hash corresponds to the canon map one- to- one; the execution requires the approved SHA-256 of the exact protocol bytes before reading the location of the dataset or loading weights; and the card adds RPD on the student differences - label of all repetitions. The lineage matrix distinguishes specific evidence from the publication evidence and the external door requires the specific level. The XRV preprocessing omits checks if missing from the Linux file and does not contain the maximum number of files; The database and the database is not available when it contains a number of the number of files.
- **Validation pending:** pruebas/CI has not been executed after these changes and the result of the new matrix has not been revised. Partial executions are left `running` if the signals cannot be handled, they are not reusable and the analyser requires complete manifesto; the recovery remains open. The technical review continues as a base line and the PadChest inference remains closed.
- **Documentation:** the blueprint, the remediation sheet and a new copy of the presentation were updated to reflect scope, evidence and G1-G7 doors. No inference was performed and no confirmatory phase was opened.

The updated remediation plan is in [REMEDIATION_ROADMAP_2026-11-30.md](REMEDIATION_ROADMAP_2026-11-30.md).

## Preparation register - 16 November 2026 (historical)

## Current scope: approved preparation, unexecuted benchmark

The user authorized the continuation of the 1 - 4 preparation phases. The 5 phase (replications and inference with evaluation images) requires a second explicit approval of the frozen protocol, identified by either commit or SHA-256. The computation is not set to a supercomputer: it can be local or remote only if the terms of access and institutional policy allow it. No new inferences of the PadChest benchmark have been executed, no real predictions were reanalyzed and no official X-rays or checkpoints were opened.

The code retains adapters and modules of the general benchmark. The active MVP has been limited to the comparison of the published ensemble of ten CheXzero checkpoints with XRV `mimic_ch`, leaving `mimic_nb` as sensitivity; MedCLIP, CXR-CLIP, PBS and non-estimable dimensions are paused. 16-bit grey PNG audit, manifesto PNG support and an XRV adapter that requires a revised map, fixed source and weights were added `safetensors` With strict load. We need to connect that adapter and a PadChest metadata reader to the runner, implement the CheXzero ensemble and check parity. The new synthetic validation of the paired bootstrap and its limits are in [the cover record](research/BOOTSTRAP_COVERAGE_2026-11-16.md); does not value real data or low prevalence.

The detail of the implemented, tested and pending is in [DELIVERY_SCOPE.md](DELIVERY_SCOPE.md). Additional contracts remain `draft` until they set assets, provenance and environment; the compute profiles remain `template`. The absent results are kept as insufficient evidence, without clinical figures or invented security states.

Visual overview, phases, decisions and the second gate: [project map](PROJECT_ROADMAP_2026-11-16.md). Proposals requiring signature are in [signature decisions](research/DECISIONS_FOR_SIGNATURE_2026-11-16.md); current terms and the metadata access plan -first are in [access to PadChest](research/PADCHEST_ACCESS_AND_METADATA_FIRST_2026-11-16.md). The application to the supplier follows as unsent draft.

## Preparation and validation - 16 November

- `bootstrap_paired_macro_auroc` was implemented, with patient-grouped resampling, and targeted tests were added. 13 `tests.test_evaluation_uncertainty` tests passed.
- They were added `audit_png16`, explicit support of 16-bit grey PNG in the manifesto and an XRV adapter that requires source commitment, revised output map, SHA-256 and state `safetensors` with strict load. New and existing imaging audit tests, manifest, contrato/preproceso XRV and bootstrap were 56 approved. They did not test the official checkpoint or numerical parity.
- A synthetic simulation of 1.000 balanced cohorts obtained 94,1% coverage (95%: 92,46% - 95,40%); the calculation was compared to an independent NumPy reference. The coverage remains unevaluated in low prevalence or variable cluster sizes.
- The map, record and configuration were updated to differentiate the CheXzero ensemble from the historical individual checkpoint, prioritize `mimic_ch`, and leave `mimic_nb` as sensitivity.
- PadChest's current official page and agreement was reviewed; metadata/im is not requested or downloaded. The supplier requests formal application for the full base and the agreement requires protection of redistribution and review of the treatment of derivatives. See [access note](research/PADCHEST_ACCESS_AND_METADATA_FIRST_2026-11-16.md).
- The nicas/estad and the BIMCV and the institution's written review of derivatives, the meta-first access, the hashes of the ten Checkpoints CheXzero and XRV, ensemble and runner release, adaptor parity and final bundle are still pending.
- No benchmarking experiments were run: no images or checkpoints were read and no real scores were analyzed. The tests and simulation were only of software and synthetic data.

## Technical progress - 14 November

- The XRV-PadChest integration contract was documented: PNG loader that preserves manual annotation and study, adaptor with strictly loaded local checkpoint, and use of sigmoid over raw logits to avoid confusing scores with the output reescalating by operational thresholds. [Technical contract](research/XRV_PADChest_INTEGRATION_CONTRACT_2026-11-14.md).
- The blocks remain: PadChest acceso/release, mapping approval and AP/PA selection, secure XRV device with revised hash and license, and implementation of the loader/adaptador/conexi on the runner.
- This follow-up did not download data or weights, did not inspect images, did not add or execute evidence and did not carry out experiments.

## Scientific Design Progress - 13 November

- The v0.2 draft proposes as primary estimation the paired difference of macro-AUROC CheXzero − TorchXRayVision DenseNet121 in the PadChest cohort with manual labels.
- `bootstrap_paired_macro_auroc` was added for patient-to-patient intervals, with the same replicas for both models and a minimum of 2.000 attempts. This implementation was not executed or tested.
- PadChest has previous published results; it is an external cohort to training, but not a new or blind evaluation. The difference in counting between 39,039 images manually annotated on the PadChest paper and 39.053 informed by CheXzero should be resolved before setting the denominator.
- The source calibration → PadChest in MIMIC remains `INSUFFICIENT` with current evidence: CheXzero's public flow lists the full directory of images without visible partition per patient. Training only the DenseNet with an official split does not eliminate this problem.
- The DenseNet variant, the candidate labels and their mapping, AP/PA selection, tolerances, equivalence margin and minimum support remain unfrozen. CheXzero references are already documented; the figure aligned to the TorchXRayVision MIMIC checkpoint follows INSUFFICIENT.
- I registered torchxrayvision_mimic_ch and torchxrayvision_mimic_nb as draft candidates in Benchmark-mvp.yaml. The runner does not yet have XRV adapter: the official PadChest loader changes unit, views, filters and labels construction; it requires a self-contained cohort loader that preserves the manual reference per study. The official load of the checkpoint uses weights_only = False, so a safe local tense route is missing. [Review and fixed source](research/LABEL_MAPPING_AND_REPLICATION_TARGETS_2026-11-12.md).

Detail: [draft protocol](RESEARCH_PROTOCOL.md), [primary comparison design](research/PRIMARY_COMPARISON_2026-11-10.md) and [candidate mapping and replication references](research/LABEL_MAPPING_AND_REPLICATION_TARGETS_2026-11-12.md).

## preserved history - November 9 record

The following points belong to the project's prior registration. They are preserved without re-inspecting data, checkpoints or real artifacts during the current preparation. The number of tests and the executions mentioned in this block correspond to that milestone, not to the state of validation of the new software.

- Documentary review of three model families and four datasets, with 40 input from primary sources.
- Registration with repositories and code commitments, DOI data separated from publications when there is evidence, access conditions and limitations.
- Complete matrix of 12 combinations: five development relationships, three reported evaluation and four unknown. None still holds a new affirmation of external independence.
- CLI for structural validation and eligibility testing; tests with synthetic metadata; unit set in uv.lock.
- Local adapter for the original CSV train/valid/test from CheXpert, with a Study link and aggregate summaries without identifiers.
- Access to the original CheXpert confirmed by the user. Small copy located in ZIP within MIT and Kaggle cache: valid has 234 JPEG decoded for 200 estudios/200 patients, without exact duplicates by bytes or pixels.
- ZIP and cache CSV match for SHA-256. Train CSV has 223,414 rows; 17 projections LL/RL require a review of the strict contract docs/CHEXPERT_DATA_DISCOVERY.md.
- Public reference of the hash-tested test: 500 estudios/500 patients; their images were not verified.
- Official CheXzero Checkpoint recovered and set by SHA-256; cited official digo/tokenizer/BPE set to commit and finance. Engineering protocol defined for 202 front and middle by 200 studies.
- First real inference completed three times over front 202 and 200 studies. The comparator confirmed 1,000 scores per study identical in each repetition against the first; it dries medium and maximum zero.
- Seven executed devices verified by hashes and sizes. Reports and pseudonymic predictions stored locally; outputs/chexzero-first-run-summary.md. summary
- 211 software tests approved with inference units, no omissions. The base CI installation explicitly omits the optional numerical tests required by PyTorch.

## Scientific decisions retained

CheXpert validation intervened in the selection of CheXzero, so your row retains the development role even if the test has another partition. MedCLIP used MIMIC - CXR and CheXpert during development. The proposal of CXR-CLIP is limited to the announced r50_m.tar artifact; choosing mc/mcc would change the lineage and require another record.

The DOI data from VinDr- CXR is different from the DOI of your article. For CheXpert the DOI of the AIMI catalogue is retained and the exact original file is left to be left to be left behind: CheXpert Plus is not replaced silently by the original. For PadChest the DOI available here is the publication; the physical release is still pending.

## Context of the previous engineering course

CheXpert- v1.0-small train and valid were located; the routes are locally saved in data/local-chexpert.json. Valid allows you to prepare an input-to-development data test. The original test is still pending images: the CheXzero- CheXpert replication configuration is not run with valid as a substitute. The adapter and replication configuration are documented in docs/CHEXPERT_ADAPTER.md.

The first chosen checkpoint is best_64_0.0001_original_16000_0.861.pt, from the public folder linked by CheXzero. Its identity is set in configs/chexzero-chexpert-valid-engineering.yaml; the adapter reproduces the specific route of pixels and prompts.Without standard or ensemble CLIP. The procedure and its limits are described in docs/ENGINEERING_RUN.md.

The first executions use the code set in commit 07795a0 and the frozen protocol before generating predictions. They were completed in CPU with seed 42 and four threats. Local results are engineering observations on valid, with unestimated confidence intervals and without allocation of clinical states.

## Pending requirements for confirmatory inference

- Set the equivalence of the small copy with the Stanford source. Valid is decoded and fingerprinted; for replication of the original test its images are missing.
- Review the scope of the weight license in addition to the code before redistribution or extension of the Benchmark.
- Review of the licensing discrepancy of CXR-CLIP and incomplete MedCLIP terms.
- Initial encoders, prompts and preprocessing of the exact checkpoint.
- Ontology and mappings accepted, uncertainty policy, imagen/estudio unit and cohorts.
- Protocol and statistical procedures frozen.

Phase I remains pending for the confirmatory benchmark. The first development course has an audit of JPEG, CheXzero adapter and descriptive metrics; it is not interpreted as independent external evaluation.

## The current scientific background and preparation

- The libraries of grouped intervals, abstention, subgroups, comparisons and cards already have implementation and synthetic tests; they lack validation of real evidence under a new frozen protocol.
- Complete and freeze the label contract for the benchmark between datasets/modelos, without replacing the original CheXpert with another edition or partition.
- Verify the exact binaries and assets of the additional adapters, their licenses and their numerical parity in a future execution.
- Solve eligible external cohorts and robustness interventions that preserve the target before interpreting its results.
- Confirm credentials, Scheduler, GPU/VRAM, CUDA and routes; freeze a compatible environment in destination. This phase has not been implemented.
