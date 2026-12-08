# Proposed decisions for signature of the protocol

_ Prepared from the user review - 16 November 2026. No option in this table is considered signed by appearing here. _

---

## - Decisions that require your signature

The review allows to continue the 1 - 4 preparation phases. The implementation phase requires further approval of the frozen protocol, identified by either commit or SHA-256. The following options are the recommendations to be signed before the protocol is set.

| Decision | Proposal for signature | State |
|---|---|---|
| CheXzero primario | Use the published ensemble of ten checkpoints. Keep the individual checkpoint already executed only as engineering evidence. Record the ten files and their hashes before running. | Pending signature and identification of the exact ten files. |
| XRV | `mimic_ch` as primary model; `mimic_nb` as sensitivity. | Pending signature. |
| Resultado primario | In the case of a small-scale, the following is added: `mimic_ch`in the same studies. Report estimate and HF tested by 95% of patients' bootstrap. | Proposed; to be signed. |
| Equivalencia | If it is intended to use "comparable," set a margin, with scientific justification fica/externa, before seeing predictions. Without a reasonable margin, report, and IC and do not declare equivalence. | In the absence of a signature. |
| Tags | Four primary candidates: atelectasia, cardiomegaly, consolidation and pleural effusion; oedema as sensitivity. Approval of the `Effusion`-pleural effusion link and PadChest terms pending. | Pending signature and review of ontology. |
| Hierarchy | A study will be positive if the term appears directly or by any of its descendants; report counts and prevalence with and without descendants. | Pending clinical signature. |
| Vistas | Include PA, upright AP and recumbent AP; exclude pediatric, lateral and costal; one image per study per deterministic rule. PA only remains as sensitivity. | Pending signature; the debugging rule must also be fixed. |
| Replication cohort | Replicate published CheXzero figures in the official CheXpert test using its ensemble and labels; it requires obtener/verificar test images. | Pending access and signature of the protocol. |
| Replication gates | Required 1 level for both: Adapter parity against official code over the same tensors and checkpoint, with fixed numerical tolerance. 2 level: replicate published figure only when applicable to the exact artifact; currently apply to CheXzero/CheXpert test, there is no aligned figure for the proposed XRV checkpoint. | Incorporation of the protocol; tolerance and outstanding artifacts. |
| Scope of MVP | Pausar MedCLIP, CXR-CLIP, PBS and dimensions that are not estimated with primary cohorte/protocolo. Head the report with ∞ and IC; leave PASS/WARN/FAIL cards as secondary material and store `INSUFFICIENT_EVIDENCE` when thresholds are missing. | Proposed for active scope. |
| Compual | Treat HPC as optional. Process in a local GPU only if access is authorized by terms and institutional policy; use the cluster if storage, access or performance require it. | Proposed; authorized machine and performance pending. |

## - Metadata and precision

After receiving access to PadChest metadata and before opening images, counts will be calculated for the proposed manual selection, the four labels, the standard of view, the studies and the patient clusters. This allows to plan the expected width of the IC under explicit cluster-size and prevalence scenarios.

The **counts do not alone determine the**. ∞ is a margin of equivalence that requires a scientific justification or team decision and prior signature. The prevalence and cluster sizes serve to assess accuracy and feasibility; once available, the planning will add plausible score/correlaci on scenarios without looking at predictions of the evaluation set.

## - Phase approval

- **Authorized now:** protocol preparation, revision of fuentes/t erminos, application preparation for access, implementation and validation of software, optional computation profile and coherent commitments.
- **Not yet authorized:** Benchmark inference, replication on evaluation images, performance of the bootstrap on real scores or launch of the scheduler's work.
- **Implementation gate:** after the preparation is completed, the protocol will be frozen in an commit/hash and presented for second explicit approval. The approval of this phase does not replace the authorized access to PadChest, CheXpert test, checkpoints and computation.
