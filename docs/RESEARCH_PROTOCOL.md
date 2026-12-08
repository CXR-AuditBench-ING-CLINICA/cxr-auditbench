# Research Protocol - v0.2 draft

**State:** draft in preparation, not frozen. The preparation of phases 1–4 is authorized; this draft does not enable confirmatory inference. Phase 5 requires a second explicit approval of the frozen protocol, identified by commit or hash. No models or experiments of the proposed Benchmark have been performed.

## Proposed primary research question

In the PadChest cohort with manual radiologist reference, what is the paired difference of macro-AUROC between the published ensemble of ten CheXzero and TorchXRayVision DenseNet121 `mimic_ch`, on the same studies and a predeclared set of K harmonized labels? `mimic_nb` remains as a sensitivity analysis.

\[
\Delta = \frac{1}{K}\sum_{k=1}^{K}\left(\operatorname{AUROC}_{CheXzero,k} - \operatorname{AUROC}_{DenseNet,k}\right)
\]

The observation unit is the **study**: an image PA, upright AP or recumbent AP chosen by a deterministic rule to be determined before observing scores. It is proposed to exclude pediatric, lateral and costal; PA only remains as sensitivity. The uncertainty is estimated to be resampling **patients** and applying each same resampling to the two models. Labels weigh equally on the macro-mean; within each label, the studies weigh equally.

The contrast compares **two published artifacts** with differences in architecture, resolution and supervision. It does not estimate a causal effect of "zero-shot versus supervised." PadChest is external to the MIMIC corpus used for training according to the revised evidence, but it already appears in published assessments of CheXzero and MIMIC models; therefore, cohort is not a new or blind validation. The question is a common and reproducible comparison, not a statement of novelty of cohort.

## Candidate models and devices

- **CheXzero:** the recommendation is to use as a primary model the published ensemble of ten checkpoints; the individual checkpoint of the historical execution remains as engineering evidence, not as a substitute for the ensemble. The ten files must be identified and hashed together with architecture, prompts and preprocessing. The prompt template is frozen before assessing PadChest.
- **TorchXRayVision DenseNet121:** `mimic_ch` is proposed as primary comparator and `mimic_nb` as sensitivity. Both names and their exact hashes must be verified against authorized assets. This selection is still pending signature.
- The TorchXRayVision weights have not been downloaded or fingerprinted. The candidate register does not prove that the published artifact corresponds exactly to a specific training recipe or partition.

The local runner supports the ensemble of ten CheXzero members and the XRV candidates `mimic_ch`/`mimic_nb`. The XRV adapter implements the transformation set to the pinned code version and requires a reviewed output map with a recorded hash. These routes are unvalidated code: they have not been compared to the authors and have not been executed with the official weights. PadChest's reader from authorized metadata remains absent, as does an approved conversion from PNG16 to JPEG required by CheXzero. The fixed list of five software labels is a technical candidate; the ontology, number of labels and edema treatment require clinical signature before freezing the protocol [the mapping and replication review](research/LABEL_MAPPING_AND_REPLICATION_TARGETS_2026-11-12.md) and [XRV-PadChest contract](research/XRV_PADChest_INTEGRATION_CONTRACT_2026-11-14.md).

## Population and reference

The PadChest article describes 109,931 studies and 27,593 manually annotated reports, corresponding to 39,039 images; the other labels were generated with an RNN. The CheXzero article reports 39,053 images in its manual evaluation of PadChest. The difference of 14 images requires to identify release, label files, filters and exact keys before setting the denominator. See the [article by PadChest](https://arxiv.org/abs/1901.07441) and [article by CheXzero](https://pmc.ncbi.nlm.nih.gov/articles/PMC9792370/).

The recommendation for signature is to include PA, upright AP and recumbent AP; to exclude paediatric, lateral, and rib-focused studies; and to select an image per study by deterministic tie-breaking. PA would only be a sensitivity. The rule is not yet signed. It is also proposed to declare positive the term when it appears directly or by an approved descendant and report counts and prevalence with and without descendants. The policy of uncertain and not mentioned requires signature along with the map of concepts.

To be frozen:

- accurate version of PadChest, hash of the label file and authorized access;
- manual intersection of studies and images between the two checkpoints;
- final rule of view, priority and tie-breaking order and exclusions will order pediatric and rib-focused studies;
- list and ontology of the K primary labels, uncertainty policy, unmentioned labels and excluded rows;
- inclusion and exclusion criteria and final denominator, fixed without inspecting scores.

The original article differentiates radiographic findings and differential diagnostics. In particular, PadChest edema will not be assumed equivalent to CheXpert edema. oedema may be left as sensitivity, or included among the K labels only with a clinical mapping justified before the analysis.

## Estimation and uncertainty

The new `bootstrap_paired_macro_auroc` module implements the proposed estimation. It uses the same patient resampling for both models, keeps all the study rows of each patient, calculates each AUROC within each replica and then the difference between the macro mean. The IDs are used only internally to group and are not included in the output.

- Proposed two-sided 95% percentile interval.
- Attempt at least 2,000 replicates. A replicate is usable only when every primary label has both positive and negative observations.
- Minimum patient threshold, support per class and minimum fraction of usable replicas should be defined before freezing the protocol. Precision planning will first be done with aggregate metadata and explicit scenarios of prevalence, correlation and cluster size, before opening images or inspecting scores.
- The equivalence margin \(\delta\) is still pending. Failure to reject a null difference does not show equivalence; equivalence can only be affirmed if the full interval is within \([-\delta, +\delta]\), with justified and predeclared margin.
- \(\Delta\) macro is the only proposed primary estimate. Contrasts by label, view, age, sex and other subgroups are exploratory until a hierarchy and control of multiplicity is defined.

The weighting of the point estimate is by study, with resampling grouped by patient; patients with more studies can contribute more to the point metric. If the scientific question requires equal weight per patient, the estimation will have to be changed and justified before freezing it. The prevalence and cluster sizes help to evaluate accuracy, but do not set the margin of equivalence \(\delta\), which requires scientific justification and prior signature.

## Replication as an exit criterion

The door has two levels. **Level 1, mandatory for both models:** the same checkpoint and input tensors, with numerical tolerance fixed and recorded before running. **Level 2, published replication:** only when there is a numerical reference corresponding to the exact artifact. For CheXzero, the objective is the ensemble published in the official CheXpert test; it requires to identify the ensemble and verify disponibilidad/autorizacion the images and test tags. For the proposed XRV checkpoints there is no numerical objective aligned; that state remains `INSUFFICIENT`without replacing it with a different ensemble or artifact. The tables and their limits are in [the mapping and replication review](research/LABEL_MAPPING_AND_REPLICATION_TARGETS_2026-11-12.md).

For TorchXRayVision, the publication of Cohen et al. presents three-model ensembles per dataset and the official benchmark available does not provide a figure that can be unambiguously attributed to the registered checkpoints seed0 mimic_ch or mimic_nb. The specific replication gate of these artifacts remains INSUFFICIENT. Do not compare an individual checkpoint to an average of several models or to the DenseNet that includes PadChest in its training.

The primary comparison is only enabled after implementation parity for both adapters. The absence of an exact published reference for XRV blocks the numerical replication of XRV, not the adapter parity test. If an aligned reference cannot be identified, `INSUFFICIENT_EVIDENCE` is preserved without relaxing criteria after seeing results.

The [`preprocess_padchest.py` current from CheXzero](https://github.com/rajpurkarlab/CheXzero/blob/main/preprocess_padchest.py) is not fixed to the commitment of the checkpoint and will not be used as an executable specification: it has a fixed HDF5 form of 2.978 rows, uses `DataFrame.append` and reference `df_lab` outside the function where it is created. A determinist decoding of 16-bit PNG images will be documented and then the native pre-processing of each model. The contract must set bit depth, conversion to grey scale, dynamic range, orientation, redimensioning, normalization, input size and image selection.

## Calibration: secondary and not estimable with the currently documented source

The secondary proposal was to adjust by label and model a logistic recalibration in a MIMIC partition disjunted by training patient and apply it without readjustment to PadChest. Current evidence does not allow to certify that partition for CheXzero: the [CheXzero's fixed preprocessing](https://github.com/rajpurkarlab/CheXzero/blob/5c341db0fe0db2f663a2c136c7120a8b303f1d11/data_process.py) it recursively runs the image directory and the [fixed workflow](https://github.com/rajpurkarlab/CheXzero/blob/5c341db0fe0db2f663a2c136c7120a8b303f1d11/run_preprocess.py) calls that enumeration for MIMIC without a visible partition filter. Cohen et al. report subsets and seeds, but the publication does not give a list or rule of patient IDs that link the specific checkpoint to a clean source subset.

For this reason, **the calibration transferred to MIMIC remains `INSUFFICIENT` for the pair published with the current evidence**. Training a new DenseNet in the official MIMIC train would not fix the possible exposure of the Checkpoint CheXzero. To reopen this question, a calibration source with labels and lineage is required to be demonstrably unshared with either of the two models, or a new model strategy to certify that separation.

If it is enabled later, the set of adjustment, patient's IDs, logistic procedure, input logs and label policy will be frozen. It will be reported on label and model calibration intercept and slope, Brier and paired difference in PadChest. The intercept can reflect both the change in prevalence and the differences in label definition; it will not be interpreted only as model failure. To obtain raw logs in TorchXRayVision you have to deactivate the normalization by operational thresholds and the sigmoid, verifying the exact contract of the artifact. In CheXzero the difference will be used as negative calibration, if it is not validated.

## Secondary dimensions and status

Calibration, abstention, subgroups, prompt sensitivity, acquisition robustness and reproducibility remain separate. They will not be summarized in a composite score. Synthetic and countercurrent disturbances do not enter the primary result AP/PA may describe observed stratification, but they will not cause the acquisition of clinical gravity to be isolated.

This draft does not determine clinical PASS/WARN states. It also does not demonstrate safety, clinical utility, benefit in patient results or absence of unevaluated failures.

## Active scope and decisions for signature

MedCLIP, CXR-CLIP, PBS and dimensions that are not estimable under the cohort and the primary protocol are paused in this MVP. Its modules and templates can remain in the repository as reusable components, but are not part of the primary execution `INSUFFICIENT` by lineage. The primary report will start with \(\Delta\) and its 95% CI; the size cards will be complementary. In addition, PadChest's agreement has a broad prohibition of creating derivative works; it will not be read or transformed into metadata until it is written interpretation of BIMCV and institutional review.

The recommendations of variant, ensemble, labels, hierarchy, views, margins, tolerances and access are collected in [decisions for signature](research/DECISIONS_FOR_SIGNATURE_2026-11-16.md). The current terms of PadChest and the metadata plan are first in [access and metadata](research/PADCHEST_ACCESS_AND_METADATA_FIRST_2026-11-16.md). The preparation of computation does not presuppose a supercomputer: any local or remote equipment must be within the authorized organization and comply with the terms of the supplier and institutional policy.

No inference, replication on assessment images, or analysis of real scores are performed until the preparation phases are completed, this protocol is frozen in a reportable commit/hash and the user gives a second explicit approval. After that approval, authorized access, data and exact artifacts are still required.
