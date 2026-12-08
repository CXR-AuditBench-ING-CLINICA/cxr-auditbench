# PadChest access and methadata review before images

_ Access and data plan - 16 November 2026 _

---

## 📍 Lo verificado

The official BIMCV page publishes a sample and a full download of PadChest, reports approximately 1,02 TB for full release and requests a formal request to access the full clinical base. The agreement allows for research use, prohibits redistributing copies and download links outside the organization, and requires evaluationn/permiso separate for non-academic uses. It does not provide that a supercomputer should be used; it does require confirmation that any copy and processing are within the organization that meets the agreement. [Official portal PadChest](https://bimcv.cipf.es/bimcv-projects/padchest/) · [BIMCV Research Agreement](https://bimcv.cipf.es/bimcv-projects/padchest/padchest-dataset-research-use-agreement/)

**Blocking of terms:** the 7 clause also prohibits the modification or creation of works derived from the dataset, with an exception that refers to the 2 clause. This wording is extensive and does not allow to assume that aggregate metadata, pseudonyms, cohort manifests or pre-processed files are permitted. Before downloading metadata or generating any derivative, the responsible researcher must obtain written interpretation of BIMCV and institutional review of the proposed analysis, publication of digo/resultados and compute location. Until then, this repository contains only the Chest software and will not be processed;

The current portal lists the complete download and sample. The possibility to get only the CSV first must be confirmed with the BIMCV computer; the request has not yet been sent, the agreement has not been accepted and no files have been downloaded.

## Proposed order of processing

1. To request BIMCV the release/versionado, the applicable agreement, the field dictionary, methadata-first access and a written interpretation of the 7 clause for the processing, aggregates, manifests and publication planned.
2. Get institutional review of the agreement and confirm the authorized computation location before receiving or opening files.
3. Only if both reviews authorize the activity, review metadata and dictionary: check columns, manual source states, estudio/paciente IDs, projected n/posici on, age available and hierarchical fields.
4. If BIMCV and the institution allow the necessary derivatives, create the added report without identifiers: selected informes/estudios/pacientes, positive and negative counts by label, prevalence with and without descendants, paediatric proportion, views and distribution of the number of studies per patient.
5. With authorized counts, estimate the expected width of the CI of ∞ by prespecified scenarios of cluster sizes, correlation and performance; record the assumptions before seeing scores.
6. To present the counts and scenarios to sign the denominator, the minimum support and, if appropriate, the margin δ. ∞ requires scientific justification; it is not derived from the prevalence.
7. Only after written authorisation, freeze the selection and solicitar/descargar/procesar allowed it on the approved institutional machine.

The request should not include the CSV file, images, IDs, or private links in Git, third party mail or compartable reports. Metadata outputs will be added and the source material will remain in the authorized space.

## ✉️ Borrador de solicitud al proveedor

This text has not been sent. Complete the fields in square brackets and present it on the official BIMCV channel; the account and the statement of the institution must belong to the responsible usuario/investigador.

> **Subject:** PadChest research access and metadata-first review
>
> Dear BIMCV-PadChest team,
>
> I am [name], a researcher at [institution / department]. We are preparing a non-commercial research study comparing chest-radiograph models on the manually annotated PadChest subset. We will not use the data for patient care, attempt re-identification, redistribute images, reports, download links, or other source files.
>
> Could you please confirm the current release/version, the applicable Research Use Agreement and formal access procedure? Before transferring image archives, is it possible to obtain or review the labels/metadata CSV and data dictionary first, so we can pre-specify cohort counts and statistical precision without opening images?
>
> Please also confirm which field/value identifies physician-reviewed reports in the current release, how parent/descendant labels and projection/position fields should be interpreted, and whether research processing on [institutionally managed local GPU / institution cluster] is permitted under the agreement. In particular, may we create a local cohort manifest, pseudonymous patient grouping, aggregate prevalence/precision summaries and model prediction outputs for this study under clauses 2 and 7, and publish aggregate findings and analysis code? The compute location will be [organization and country]; no copy will be made available outside the authorized organization.
>
> Thank you,
> [name, institutional email, affiliation]

## Cópico: operational recommendation

The supercomputer is not a methodological requirement of the contrast of AUROC nor is it a requirement in the agreement consulted. A local team with GPU could suffice if BIMCV and the institution authorize that location and if storage and performance are sufficient. The choice is not closed until the written response on the agreement and the environment requirements is given. HPC is left as an option by policy, volume, storage, availability of GPU or calendar.

The complete download has a published size of around 1,02 TB. There is no evidence to copy the complete release to a personal team or to assume that the pending supercomputer is part of the authorized organization; both points require confirmation from the responsible researcher and the institution.

## 🧾 Bloqueos actuales

- No confirmation of access was received and no terms were accepted.
- The interpretation of the 7 clause for metadata, derived cohorts, pseudonyms, preprocessing and publication is pending; this blocks any reading or transformation of PadChest until written confirmation and institutional review.
- No se sabe si BIMCV permite acceso metadata-only antes de la descarga.
- The institutional location and local/remoto processing policy are not confirmed.
- The label file, dictionary and exact release IDs are not available to check the scheme.
- CheXpert test requires access to your images in addition to the public label; this set has also not been verified locally.
