# Remediation roadmap — 30 November 2026

This roadmap translates the technical audit into work packages. The audit report is the source for the 18-finding baseline and the 397/397 Linux CPU-expanded snapshot. Local code changes below were made after that snapshot; they have not been tested or independently reviewed, so no finding is counted as closed.

## Project scope

The project retains the approved three-phase objective: (I) registry, lineage, and eligibility; (II) a multidimensional evaluation engine; and (III) a frozen benchmark that produces evidence-linked Model Audit Cards. The CheXzero 10-checkpoint ensemble versus TorchXRayVision `mimic_ch` comparison on eligible PadChest studies is the first MVP. `mimic_nb` remains a proposed sensitivity model. MedCLIP, CXR-CLIP, and task-dependent suites remain in the broader project scope.

The primary MVP estimand is the paired difference in macro-AUROC on the same eligible studies. The complementary Benchmark Integrity Challenge asks whether the controls reject invalid comparisons while keeping false blocks within a predeclared bound. The challenge must use synthetic or otherwise authorized fixtures and an independently fixed oracle.

## Work packages

| Package | Findings | Work and evidence needed | State in the 30 November audit |
|---|---|---|---|
| R0 — Preserve the baseline | All | Keep the audit snapshot, repository references, and reproduced defects immutable. | Audit records a baseline; no corrections are credited here. |
| R1 — Integrity gates | CXR-004–007 | Join model outputs by study/patient/reference keys; bind clinical maps to approved bytes; require the externally approved protocol digest before reading cohort or weights; confirm authorized storage and egress. | Code changes added for keyed paired alignment, canonical XRV map hashing, and a raw protocol SHA-256 gate in CLI/HPC. Still needs fixture validation, review, and authorization/custody controls. |
| R2 — Environment and recovery | CXR-012, 014, 016 | Separate base and inference dependency suites; define artifact lifecycle and recovery behavior; declare Linux support or implement and verify native Windows ACL/path behavior. | Existing XRV preprocessing checks now skip cleanly when inference extras are absent; model execution now refuses non-Linux hosts. A `running` manifest is not an accepted result, and runs are not resumable. No interruption/CI validation has been done; recoverability and artifact lifecycle remain open. |
| R3 — Model and input integration | CXR-002, 008–010 | Integrate CheXzero ensemble and XRV dispatch; define per-model transforms; establish tensor/output parity; bind evidence granularity to the exact checkpoint and cohort; review asset licenses. | The lineage registry now distinguishes `checkpoint_specific`, `publication_family`, and `unknown`; publication-level evidence cannot pass the external-eligibility gate. Ensemble integration, transformations, parity, exact-artifact evidence, and license review remain open. |
| R4 — Statistical contract | CXR-011, 015, 017 | Predefine support and uncertainty rules for rare labels; establish a disjoint calibration source before any transfer-calibration analysis; align RPD aggregation with its declared estimand. | Card RPD changed to the pooled median of study-label differences across declared repeats. Rare-label precision and disjoint calibration remain open. OTRI remains absent pending a defined estimand and valid counterfactual pairs. |
| R5 — Integrity challenge | BIC-01–10 | Define a blinded-to-implementation oracle and clean controls, then measure invalid acceptance, detection, false blocks, distortion, evidence completeness, and recovery. | Proposed; no full comparative challenge has run. |
| R6 — Authorized PadChest cohort | CXR-001, 003, 007 | Obtain provider/institution permission; define the release, custody, reference semantics, view selection, deduplication, and exclusions; implement the reader only against the authorized release. | Blocked by access and approvals. |
| R7 — Historical record | CXR-013 | Recover the authorized run bundle and recalculate offline, or document the loss without reconstructing missing predictions. | Blocked; raw JSONL/manifests were not located. |
| R8 — Full multidimensional scope | Original proposal | Add task-compatible OOD, calibration, abstention, shortcuts, subgroup, acquisition, localization/XAI, and reproducibility suites with linked evidence and uncertainty. | Retained as the global objective; some modules are partial or documentation-only. |
| R9 — Publication readiness | CXR-018 and scientific review | Resolve software and third-party asset/data licenses with the rights holders; complete a focused novelty review and independent replay. | Open; no license is assumed. |

## Confirmatory gates

No gate below is implied by passing another gate. Phase 5 remains closed until the responsible investigator separately approves the exact frozen protocol.

1. **G1 — Authorization:** provider and institution document release, purpose, users, host, derivative handling, retention, publication, and applicable ethics determination.
2. **G2 — Identity:** primary model and dataset references, downloadable weight hashes, licenses, and checkpoint-specific lineage evidence are complete. Publication-family evidence and `UNKNOWN` relationships cannot support an externality claim.
3. **G3 — Cohort and labels:** the approved reference standard, label map, view rule, exclusions, deduplication, and support plan are frozen.
4. **G4 — Integration:** cohort reader and exact adapters are exercised with fixtures; pairing keys and tensor/output parity meet prospectively approved criteria; no blocking defects remain.
5. **G5 — Statistics:** estimand, bootstrap support, interval procedure, multiplicity, and all secondary analyses are declared before outcomes are inspected.
6. **G6 — Freeze:** exact commit and protocol digest are approved; preflight verifies the digest before opening images or loading weights.
7. **G7 — Evidence and replay:** critical artifacts are complete and a prespecified audit subset can be replayed from the frozen manifest.

## Boundaries for the next work period

- Documentation, code hardening, configuration review, and synthetic fixtures may proceed without PadChest.
- No PadChest metadata, images, or evaluation scores should be accessed before G1–G3.
- No model inference or confirmatory statistical analysis should be run before G1–G7 and separate phase-5 approval.
- The 397/397 and 18-finding figures are the audit baseline, not current validation. No tests or experiments were run after the local code changes in this update; do not count a finding closed until it is validated and reviewed.
- Synthetic challenge results are a separate platform-validation outcome; they do not establish clinical performance.
- The audit's six-month schedule is a planning estimate, not a commitment.

## Licensing note

The audit reports no repository `LICENSE` file. Do not select or publish a project license until the project rights holders decide it. Review model weights, source code, and dataset terms separately; a code license does not grant redistribution rights for third-party weights or data.
