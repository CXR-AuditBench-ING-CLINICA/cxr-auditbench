# Primary comparison design - 10 November 2026 historical note

> **State:** This draft was overtaken by the November 16 review. For the current scope, please consult [RESEARCH _ PROTOCOL.md](../RESEARCH_PROTOCOL.md), [decisions for signature](DECISIONS_FOR_SIGNATURE_2026-11-16.md) and [updated map](../PROJECT_ROADMAP_2026-11-16.md). The current proposal uses the published CheXzero ensemble of ten checkpoints, XRV `mimic_ch` as primary and `mimic_nb` as sensitivity. The execution requires a second explicit approval of the frozen protocol. The lower content is kept as a design and evidence history.

## Purpose

Convert the approved approach to continue to a realizable design of the first study between two models. The document does not freeze the protocol: decisions on checkpoint DenseNet, labels, exact sample, tolerances and precision are still missing. No data or weights were downloaded and no inference was executed.

## Question and estimate

Compare CheXzero and a TorchXRayVision DenseNet121 trained with MIC-CXR in the same cohort studies with manual reference of PadChest.

\[
\Delta = \frac{1}{K}\sum_{k=1}^{K}\left(AUROC_{CheXzero,k} - AUROC_{DenseNet,k}\right)
\]

The contrast compares complete artifacts. They change architecture, input size and form of supervision; therefore it will not be interpreted as a causal effect of the monitoring method. A single macro comparison is the primary result. Tag results are exploratory until a hierarchy and its control of multiplicity is agreed.

## Why PadChest and what "external" means here

PadChest is a common cohort outside the MIMIC corpus used in the training of these candidates. This allows a paired contrast between models in data from another center. However, PadChest was already evaluated by CheXzero and appears in the Cohen et al. transfer matrix for MIMIC models. The correct description is **cohort outside the training with previous published results**, not new or blind evaluation.

The PadChest article reports 109,931 studies, 27.593 reports with manual medical notation and 39,039 images associated with these reports. CheXzero reports 39,053 images in its manual subset: there are 14 different images that should not be ignored. It must be resolved with the exact edition, the CSV and its hashes, filter rules and study keys. Source: [original article by PadChest](https://arxiv.org/abs/1901.07441), [CheXzero evaluation](https://pmc.ncbi.nlm.nih.gov/articles/PMC9792370/).

The candidate mapping proposes four primary labels - atelectasia, cardiomegaly, consolidation and pleural effusion - and leaves edema as sensitivity. The mapping table explains why the set is not frozen: PadChest organises terms in hierarchies and pulmonary oedema appears as a differential diagnosis, so that the authorized file, its codes and the aggregation of child terms should be reviewed before setting the targets [the mapping and replication table](LABEL_MAPPING_AND_REPLICATION_TARGETS_2026-11-12.md).

## Linking of the devices and calibration limits

The CheXzero documentation describes training with MIMIC and model selection with CheXpert; PadChest was used as a published test cohort. In the CheXzero fixed code, the file listing recursively runs all `.jpg` in a directory. The workflow invokes that listing for the MIMIC directory without a visible split filter: [`data_process.py` to the project's commitment](https://github.com/rajpurkarlab/CheXzero/blob/5c341db0fe0db2f663a2c136c7120a8b303f1d11/data_process.py), [workflow](https://github.com/rajpurkarlab/CheXzero/blob/5c341db0fe0db2f663a2c136c7120a8b303f1d11/run_preprocess.py).

TorchXRayVision publishes `mimic_ch` and `mimic_nb` The training code documents patient division, but the hash and manifesto of patients of the downloadable checkpoint have not been linked to this execution. Cohen et al. report subsets and three seeds, but the article does not provide IDs or a sufficient rule to certify the non-overlap of a specific partition with each artifact. The average number of three seeds is not a direct reference for a single published checkpoint. Sources: [TorchXRayVision repository, model file set](https://github.com/mlmed/torchxrayvision/blob/be1cefcc4967c1143520070fb7d760dc3d485e07/torchxrayvision/models.py), [Cohen et al., MIDL 2020](https://proceedings.mlr.press/v121/cohen20a/cohen20a.pdf).

Consequence: an official partition of MIMIC is not considered a clean recalibration source for CheXzero with the current evidence. For now the recalibration source → PadChest is `INSUFFICIENT`. Training only a new DenseNet in the official train does not correct the CheXzero lineage. To reopen the analysis it would be necessary to document a separate source from both models, with comparable labels and authorized access, or to change the design of models.

## Replication and pre-processing

The AUROC references of CheXzero for CheXpert test and PadChest have already been extracted and are linked to the primary sources in [the mapping and replication table](LABEL_MAPPING_AND_REPLICATION_TARGETS_2026-11-12.md). Corresponding to the published ensemble of ten checkpoints, not necessarily to the local file to be used. For mic _ ch and mic _ nb a published figure aligned to the recorded checkpoint seed0 was not found: the evidence of Cohen et al. is of ensemble of three models per dataset and the official benchmark does not resolve the identity of the artifact. The replication of TorchXRayVision remains INSUFFICIENT until a direct reference is obtained. For both models follow the exact identity of the artifact, the cohort, or a prepoint, or an individual, a prefix, a prefix, or a prefix;

The [`preprocess_padchest.py` current from CheXzero](https://github.com/rajpurkarlab/CheXzero/blob/main/preprocess_padchest.py) is a mutable branch, not attached to the commitment of the checkpoint. In the revised version it has a fixed HDF5 form of 2.978 images, calls to `DataFrame.append` (removed in panda 2) and reference `df_lab` from a function where it is not defined. Therefore it will not be taken as executable specification. The protocol must set common 16-bit PNG decoding and then native pre-processing of each architecture. Also, the exact checkpoint, the prompts, the selection should be frozen AP/PAthe resolution and all conversion of pixels, all of which remains pending.

## Incertidumbre pareada

`bootstrap_paired_macro_auroc` was added to `src/cxr_auditbench/evaluation/uncertainty.py`. The procedure resamples patients with replacement, includes all their study rows, uses the same replica for both models and calculates the macro difference within each replica. It requires at least 2.000 replica; minimum pacientes/cl uster, class support and fraction of usable replica should be declared when calling it.

The proposed interval is bilateral percentile of 95%. Its expected accuracy was not yet estimated. Precision planning with plausible cluster prevalence and sizes should be done before freezing, minimum support should be established and the margin \(\delta\) declared if equivalence is to be assessed. A zero-crossing interval does not prove equivalence.

The estimated point gives the same weight to each study within a label and to each label in the macro-medium. The bootstrap respects dependence between studies of a patient. The inclusion of patients with more studies weighs more on the punctual metric; any change to equal weight per patient would be another estimate.

## Decisions that remain open

1. `mimic_ch` versus `mimic_nb` as primary DenseNet; leave the other variant as sensitivity only if it is obtained and verified.
2. Confirm or adjust the four candidate labels, the mapping and incertidumbre/no policy mention; oedema remains in sensitivity unless clinical justification.
3. Reconciliation the 14 different images and fix PadChest by version, hashes and study IDs.
4. AP/PA rule, image selection by study, pediatric exams and rib-focused views.
5. Setting tolerances: CheXzero has documented candidate references; for the MIMIC Checkpoints of TorchXRayVision there is a lack of a figure aligned to the artifact.
6. Equivalent margin, minimum support and expected interval width.
7. Data access, terms of use, weight license and HPC environment.
8. Keep calibration as `INSUFFICIENT` or get evidence from a really separate adjustment source.

## Worktime

1. **Close design:** solve previous decisions and record version n/fecha of protocol.
2. **Close contracts:** dataset, labels, adapters, pixels, prompts, replication targets and manifests without personal identifiers in shared outputs.
3. **Prepare HPC:** playable environment, commands, configuration files, resources and configurable routes. Do not run models in this local phase.
4. **Replicate:** execute independent verification by model on the supercomputer, where there are approved credentials, data, artifacts and environment.
5. **Compare:** if both pass the replication gate and the cohort and labels are frozen, calculate\(\Delta\) and its paired bootstrap.
6. **Analyze secondary:** activate calibration only if a clean source is verified; run separately sensitivity, subgroups and robustness with your own protocol.
