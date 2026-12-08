# Project map and route to Benchmark

_ CXR-AuditBench - status revised on 16 November 2026 _

## Status on a page

The base of the benchmark and its engineering history are in the repository. The next proposed MVP compares the published ensemble of CheXzero with TorchXRayVision `mimic_ch` in the same hand studies of PadChest; `mimic_nb` it is as sensibility. There are still scientific signatures, access to metadata/datos, exact assets, XRV-PadChest integration and bundle closure. The preparation of phases 1-4 is authorized. Real execution requires a second gate on the frozen protocol.

```mermaid
flowchart TB
    accTitle: Preparation and implementation route
    accDescr: Distinguish existing, authorized preparation, outstanding signatures and accesses, and the second approval required before any execution with images or models.

    history["History: CheXzero in CheXpert validation\nPrior engineering"]
    base["Modular base: records, metrics, evidence and reports"]
    prep["1-4 approved\nprotocol, access, integration, validation"]
    metadata["Metadata PadChest added\nbefore opening images"]
    decisions["Sign clinical decisions / statistics\nvariant, labels, views, rules"]
    integration["Integrate CheXzero + XRV ensemble\nPadChest reader and parity"]
    bundle["Validation of software and bundle\nconsistent, no inference"]
    freeze["Preflight after phases 1-4\nfreeze protocol and register commit / hash"]
    gate{Second explicit approval\nPhase 5?}
    access{Authorized data, weights and computation?}
    run["Phase 5: replications and inference\nonly with approval and access"]
    report["Phase 6: analysis of the\nand report with limits"]
    hpc["Optional HPC\nAuthorized local GPU or cluster"]

    history --> base
    base --> prep
    prep --> metadata
    prep --> decisions
    prep --> integration
    prep --> bundle
    metadata --> decisions
    decisions --> freeze
    integration --> bundle
    bundle --> freeze
    freeze --> gate
    gate -->|No| wait["Closed preparation; not run"]
    gate -->|Yes| access
    access -->|No| wait_access["Resolve access and return to the preflight"]
    access -->|Yes| run
    hpc -. alternativa de cómputo .-> run
    run --> report
```

**Current control:** the new replications and the PadChest benchmark have not been run. The approval of preparation does not imply approval of each clinical decision or the 5 phase.

## What exists

| Area | State | Evidence and limit |
|---|---|---|
| Repository structure | Implementada | Modules for registration, adapters, evaluation, evidence, reports, configurations and documentation. |
| Review and lineage | Avanzada | Documented sources and conocidas/desconocidas relationships by dataset and model. Eligibility is decided by artifact; registration does not certify the local checkpoint. |
| CheXpert | Adaptor and historical engineering | CSV original and selection per study; the history includes engineering inference in validation. The official test images are not locally verified. |
| Models | Parcial | Individual CheXzero, MedCLIP and CXR-CLIP adapters exist; MedCLIP/CXR-CLIP are paused from the local MVP. XRV already applies strict load of `safetensors` and exposes raw logotypes, but is not integrated into the runner and does not have pesos/paridad. CheXzero still requires the ten-member ensemble. |
| Evaluation | Available modules | Six-dimensional libraries are maintained. `bootstrap_paired_macro_auroc` already has focused testing and synthetic validation of coverage in a balanced scenario; it has not been validated in PadChest or in low prevalence scenarios. |
| Evidence and reports | Implementados | Manifestos and cards by dimension; there is no composite security score. Secondary cards do not replace the primary result Ο + IC. |
| Acceso PadChest | No confirmado | A metadata plan-first and a draft application that has not been sent were prepared. The agreement restricts redistribution and derivatives; BIMCV and institution should clarify in writing the proposed processing before reading metadata. |
| Compual | Configurable; HPC opcional | Bash, Slurm and PBS are templates. Scheduler, GPU, CUDA, routes and credentials are not yet confirmed. A local team is only used if the institution and terms authorize it. |

Detail in [delivery scope](DELIVERY_SCOPE.md), [status and history](STATUS.md), [protocol](RESEARCH_PROTOCOL.md), [signature decisions](research/DECISIONS_FOR_SIGNATURE_2026-11-16.md), [XRV-PadChest contract](research/XRV_PADChest_INTEGRATION_CONTRACT_2026-11-14.md) and [access plan](research/PADCHEST_ACCESS_AND_METADATA_FIRST_2026-11-16.md).

## Proposed primary research question

In the PadChest subset with manual reference, estimate the paired difference of macro-AUROC between the published CheXzero ensemble and the DenseNet121 XRV `mimic_ch`on the same cohort and harmonised labels. `mimic_nb` The unit is the study; the 95% interval is calculated with bootstrap grouped by patient. This contrast compares complete artifacts and does not identify a causal effect of zero-shot training versus supervised.

Clinical and statistical proposals remain to be signed: four candidate primary labels, oedema such as sensitivity, aggregation of descendants, selection of PA/AP views, exclusions and rules for incertidumbre/no mention. The aggregate metadata will be reviewed before opening images; their prevalence and cluster sizes will inform the accuracy, but will not set the equivalence margin alone.

The report will first show you and your pampered IC. Without justified and signed before you know results, no equivalence will be affirmed. Calibration transferred from MIMIC remains `INSUFFICIENT` by the available lineage; MedCLIP, CXR-CLIP, PBS and non-estimable dimensions under this design are outside the active MVP.

## Phases and gates

| Phase | Work | Reviewable outcome | Status |
|---:|---|---|---|
| 1 | Close the scientific protocol: ensemble, XRV variant, labels, views, denominator, uncertainty and tolerances. | Protocol signed by decision, versioned and without criteria adapted to results. | In preparation; the recommendations are pending signature. |
| 2 | Confirm release/t PadChest erminos, methadata availability, manual labels and exact model assets. | Added report of methadata, complete contracts and fingerprints; no images for planning. | In preparation; access and files not yet available. |
| 3 | Complete authorized cohort reader, study manifesto, XRV adapter integration, CheXzero ensemble and runner office. | Offline integration with synthetic tests, safe load and parity against software/tensores. references | Partial: PNG16 audit, mixed manifesto and XRV adapter are implemented; the metadata, ensemble and runner reader is missing. |
| 4 | Valid synthetic contracts and scenarios, review dependencies, prepare computer profile and make consistent commitments. | Removable preflight and documented software status. | In progress; 56 focused tests passed. No charge on the XRV checkpoint or check official parity. |
| Preflight tras 1–4 | Complete datos/assets signatures and blockages, freeze protocol and present your commit/hash with the exact plan. | Removable protocol and unchangeable identifier to decide whether to start the 5 phase. | Pending; it is not an implementation phase and does not imply automatic approval. |
| 5 | Run parity of both adapters; replicate CheXzero in the official CheXpert test when the exact files are available; then run the authorized primary comparison. | Tracable predictions, logs, hashes, incidences and deviations of the approved plan. | Not yet authorized; it requires a second explicit yes on commit/hash and independent access to data, assets and computation. |
| 6 | Calculate · and CI, evaluate only estimable secondary analysis and prepare the report. | Reproducible report headed by ∞ + IC, with additional limits and cards. | Future; depends on 5 phase results. |

## Existing approvals and limits

- **Authorized now:** preparation of 1 - 4 phases, documentary review, draft application for access, implementation, ethical software/sint checks and coherent local commitments.
- **It requires signature before freezing:** variant and artifacts, taxonomy, hierarchy of labels, views and exclusions, tolerances, support, replication criterion and ∞ if equivalence is formulated.
- **It requires second approval:** inference, replication in evaluation images, bootstrap on real scores or sending jobs to a scheduler. The approval should refer to the frozen commit/hash and the concrete execution plan.
- **Separate access:** scientific approval does not replace the supplier's permissions or institutional policy. BIMCV application has not been sent; local GPU or HPC must belong to the approved environment.

## Concrete blocks before 5 phase

| Bloqueo | Unresolved | What Enables |
|---|---|---|
| Protocol signatures | Confirm modelo/variante, four primary and mapping labels, descendants, incertidumbre/no mention, vistas/desempate, exclusions, minimum support and numerical tolerance. Decide if you propose equivalence and sign it with a scientific justification; if not, report hp + IC without calling it equivalence. | Freeze denominator, score, output rule and interpretative criterion before looking at predictions. |
| Access and terms | BIMCV and institution must interpret in writing the 7 clause for metadata, cohortes/manifiestos, predictions, aggregates and publication; confirm whether the CSV can be accessed first. It is also necessary to verify the images and labels of the official CheXpert test. | Permission to read PadChest metadata and, later, to process only the authorized data; verifiable replication cohorts. |
| Assets | Identify and hashear the ten CheXzero weights and the primary XRV `mimic_ch`; maintain `mimic_nb` as sensitivity. | Accurate device reproducibility and safe local load. |
| Integration and parity | Apply authorized metadata reader, running and ensemble CheXzero; convertir/verificar XRV to secure load format. Compare both adapters against official sources with the same preset tensors and tolerance. | 1 level parity door for both; not replaced by synthetic tests. |
| Replication published | Only CheXzero has here an exact objective proposed: its ensemble in CheXpert test. XRV does not have a published figure aligned with these specific checkpoints. | 2 level door for CheXzero; XRV is not published numerical replication (`INSUFFICIENT`) and is valid for parity. |
| Viabilidad de la cohorte | After written authorization, count manual metadata, con/sin prevalence descendants and cluster sizes; evaluate precision under defined scenarios. Prevalence does not choose either. | Confirm expected support and precision before opening images or scores. |

The access draft is prepared, not sent. The access request needs to be submitted by the responsible investigator and will not be sent from this work without explicit permission to contact the supplier.

No secrets, patient identifiers, clinical data or weights restricted to the repository will be copied. CheXzero's background in CheXpert validation will be retained as prior engineering and are not the result of this external comparison.
