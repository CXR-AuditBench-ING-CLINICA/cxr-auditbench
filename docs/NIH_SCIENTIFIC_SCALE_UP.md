# NIH official-test research scale-up

The new research protocol in `configs/nih-official-test-feasibility-v1.json` records the official test frame, exact Box inventory, image eligibility, duplicate handling, patient-clustered estimand, precision target and subgroup policy. The archive-001 evidence is the separate preceding feasibility baseline.

The streaming acquisition script computes an archive digest without retaining the full compressed download and extracts only the original eligible test images. Each local or compute-node acquisition produces a private per-archive manifest. After all 12 manifests are available, `scripts/freeze_nih_official_test.py` checks coverage, processes duplicates across archives, creates the pseudonymized image-level manifest and prepares a separate frozen engineering protocol for each variant. Public data and local keys belong outside Git. Use the NIH Clinical Center Box distribution and apply the NIH attribution requirements. [Original NIH distribution](https://nihcc.app.box.com/v/ChestXray-NIHCC) · [NIH distribution terms](https://docs.cloud.google.com/healthcare-api/docs/resources/public-datasets/nih-chest)

```text
cxr-auditbench research pair-images \
  --first RUN_MIMIC_CH --second RUN_MIMIC_NB \
  --selection-protocol SELECTION_JSON --selection-sha256 SELECTION_SHA \
  --analysis-protocol ANALYSIS_JSON --analysis-sha256 ANALYSIS_SHA \
  --demographics DEMOGRAPHICS_JSON --demographics-sha256 DEMOGRAPHICS_SHA \
  --secondary expert-reference.json EXPERT_EVIDENCE_JSON EXPERT_SHA \
  --output NEW_ANALYSIS_DIRECTORY
```

The analysis rechecks the completed run artifact manifests, regenerates the keyed cohort hash, requires matching cases and references, and binds separate protocol digests and implementation hash. The primary five-label macro endpoint weights images equally. The patient-equal sensitivity gives each patient total image weight one. Projection comparisons share patient draws. Model Audit Cards preserve available intervals and patient support. The research use of weak NIH reference labels does not establish external independence or clinical validity.

For VinDr-CXR, `read_native_dicom` covers verified native little-endian single-frame grayscale, stored-domain padding, linear modality rescale, selected LINEAR or LINEAR_EXACT VOI window, and explicit presentation polarity. `scripts/qualify_native_dicom.py` measures this path using generated signed 12-bit matrices and independent hand-calculated values. Compressed transfers, sequence-based LUTs, and interpretation of actual VinDr release instances require separate qualification. This preparation uses no restricted VinDr image.
