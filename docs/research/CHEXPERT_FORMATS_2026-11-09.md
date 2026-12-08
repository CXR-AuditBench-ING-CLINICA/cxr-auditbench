# Contrato de archivos de CheXpert original

_ Review of primary sources for the local CXR -AuditBench adapter; 9 November 2026. No images were downloaded and no clinical rows were incorporated into the repository. _

---

## 📋 Esquemas observados

| Entrada | Unidad de la fila | Clave | Evidence and scope |
| --- | --- | --- | --- |
| Original `train.csv` | Image, with labels derived from the study report | `Path` | The official processor Stanford- AIMI reads this file and its `Path`, `Frontal/Lateral` and `AP/PA` columns; the full header of the restricted original file was not recovered in this review. [^1] |
| Original `valid.csv` | Image, with reference of readers for the study | `Path` | The sample published by the laboratory confirms the five metadata fields and the 14 tags; it does not in itself test the identity of a complete local file. [^2] |
| Public test `groundtruth.csv` | Estudio | `Study` | The official repository publishes the added reference of the readers; the full file was reviewed in memory and only its aggregates were issued. [^3] |

The official validation sample has this header, in order: `Path`, `Sex`, `Age`, `Frontal/Lateral`, `AP/PA`, followed by the 14 comments. `groundtruth.csv` replace those five fields with `Study` and does not contain demography or projection column.[^2][^3]

The observation columns, in the order of the added test file, are:

1. `No Finding`
2. `Enlarged Cardiomediastinum`
3. `Cardiomegaly`
4. `Lung Opacity`
5. `Lung Lesion`
6. `Edema`
7. `Consolidation`
8. `Pneumonia`
9. `Atelectasis`
10. `Pneumothorax`
11. `Pleural Effusion`
12. `Pleural Other`
13. `Fracture`
14. `Support Devices`

The labels should be read by name. Having the same 14 columns does not make the files or the construction of their reference interchangeable.

## - States of labels

The official documentation defines `1` positive, `0` negative, `-1` uncertain and empty as not mentioned for reporting. The adapter will preserve that distinction; a later policy must decide to exclude or map before the analysis. [^4]

The aggregate test file set to commit contains **500 rows**, 15 columns and only `0` or `1` values in the 14 observation columns. The memory check did not find rows with a number of fields other than the header. These aggregates describe that public file; they do not prove that a local copy has the same content or that all its images are present. [^3]

For an optional binary identity check, the bytes of the file attached to the commit were recovered by the GitHub connector API in base64 and their hash was decoded and calculated in memory: **SHA-256 `307325997d3260cf2a08b7d6314bb5707391fa255cf83cd9427f6d49b15867c0`**, 33,692 bytes, LF and no final line jump `9a588dad52c32a08200266ae162d93e285195299`. A file reserved with other line terminations can represent the same cells and have a different hash; in that case, binary identity should not be affirmed without preserving the change and reviewing the equivalence.[^3]

The test reference comes from study and vote readings of five radiologists; validation uses three readers in 200 studies. In both processes uncertain readings were binarized according to the protocol described by the authors. The binary states of that reference should not be replaced by NLP outputs of `labeler/chexpert_labels.csv` or `labeler/chexbert_labels.csv`. [^5] [^6]

## - Link studies and images

`Study` represents a study route with the overall form `CheXpert-v1.0/test/patient<id>/study<id>`, without image name. CheXzero README documents the `view1_frontal.jpg` file within each study for replication of the test. [^3] [^7]

Its script set to commit seeks JPG, filters the routes containing `view1`, orders and requires 500 entries. Then the reference reader keeps the order of rows; does not make an explicit joint between predictions and `Study`. [^8] [^9] For the adapter it is proposed to keep the documented selection, but to match by the study key and validate each route.

```mermaid
flowchart LR
    accTitle: CheXpert test explicit link
    accDescr: The adapter validates each Study key and links it to a declared front image, retaining the reference and rejecting missing or ambiguous routes.
    reference["Read Study and Labels"] --> study_key["Valid study key"]
    study_key --> image_path["Solve declared front image"]
    image_path --> check_path{"A unique and present route?"}
    check_path -->|Yes| aligned_case["Case linked by key"]
    check_path -->|No| stop_case["Record Data Barrier"]
```

For the first replication contract, the exact name `view1_frontal.jpg`, declared in configuration, is recommended. If missing, the barrier should be informed; another view should be silently replaced changes the protocol. The adapter should also keep separate the image, study and patient units to avoid counting several images of the same study as independent observations.

## 🗂️ Variantes y nombres de archivo

The official CheXlocue package documents `CheXpert/val_labels.csv` and `CheXpert/test_labels.csv`, with low images `CheXpert/val/` and `CheXpert/test/`They are names of another official package, whose README describes 234 and 668 images, respectively. The CSV header included in that downloadable file was not recovered here.[^10] So, the name `test_labels.csv` is not generally invalid, but is not the name of the added file published in `cheXpert-test-set-labels`.

The original full, original small CheXpert, the CheXlocue and CheXpert Plus package must be registered as separate artifacts. The Stanford- AIMI processor observes the `CheXpert-v1.0-small/` prefix; the laboratory sample and the added test observe `CheXpert-v1.0/`. [^1] [^2] [^3] The adapter must declare the prefix that normalizes and rejects unexpected mixtures, without identifying a variant only by the name of a user-chosen folder.

## ▪ Outstanding verifications in the local copy

- Get downloaded route and partition; calculate hash of the CSV and record physical variante/release.
- Check the complete header of `train.csv` if that file is used; the evidence of `valid.csv` does not replace that reading.
- Check unique keys, image correspondence, extension, declared view and absence of routes out of the permitted root.
- Preserve empty and uncertain in a different way and record the exact chosen reference.
- Compare pacientes/estudios between partitions if combined files.
- Valid decoding, dimensions and pre-processing at a later stage; that a file exists does not prove that the image is valid.

These checks prepare a documented replication. The user's declared authorized access does not make CheXpert a source independent of the development of a checkpoint that already used it.

## - Sources consulted

[^1]: Stanford-AIMI. `CheXagent`, procesador `chexpert_public.py`, commit `e4f31e6e517f442620fe816f90c846cbcb28b746`, blob `de359519d3c097f4a733c46092e6042b399d8450`. https://github.com/Stanford-AIMI/CheXagent/blob/e4f31e6e517f442620fe816f90c846cbcb28b746/data_chexinstruct/dataset_processors/chexpert_public.py
[^2]: Rajpurkar Lab. `cheXlocalize/sample/valid.csv`, commit `2a79492e9ecdf1c3cad74d968134cadc16be4a70`, header verificado, blob `a4c63ec98c4697bc65e596af5461fe3a388b5756`. https://github.com/rajpurkarlab/cheXlocalize/blob/2a79492e9ecdf1c3cad74d968134cadc16be4a70/sample/valid.csv
[^3]: Rajpurkar Lab. `cheXpert-test-set-labels/groundtruth.csv`, commit `a03eb3438ca55c28eb4379dd0dd09e3b38c0c414`, blob `9a588dad52c32a08200266ae162d93e285195299`. https://github.com/rajpurkarlab/cheXpert-test-set-labels/blob/a03eb3438ca55c28eb4379dd0dd09e3b38c0c414/groundtruth.csv
[^4]: Stanford ML Group. CheXpert, labeler and state explanation. https://stanfordmlgroup.github.io/competitions/chexpert/
[^5]: Irvin et al. CheXpert: A Large Chest Radiograph Database with Uncertain Labels and Expert Comparison, validation and test sections. https://arxiv.org/html/1901.07031
[^6]: Rajpurkar Lab. Test set label release README, commit `a03eb3438ca55c28eb4379dd0dd09e3b38c0c414`. https://github.com/rajpurkarlab/cheXpert-test-set-labels/blob/a03eb3438ca55c28eb4379dd0dd09e3b38c0c414/README.md
[^7]: Rajpurkar Lab. CheXzero README, test structure for replication, commit `5c341db0fe0db2f663a2c136c7120a8b303f1d11`. https://github.com/rajpurkarlab/CheXzero/blob/5c341db0fe0db2f663a2c136c7120a8b303f1d11/README.md
[^8]: Rajpurkar Lab. CheXzero `run_preprocess.py`, commit `5c341db0fe0db2f663a2c136c7120a8b303f1d11`, blob `2c01667f24ed91d44ff7a802804262e46cf16798`. https://github.com/rajpurkarlab/CheXzero/blob/5c341db0fe0db2f663a2c136c7120a8b303f1d11/run_preprocess.py
[^9]: Rajpurkar Lab. CheXzero `zero_shot.py`, `make_true_labels` function, commit `5c341db0fe0db2f663a2c136c7120a8b303f1d11`, blob `ac5b60b2c691f551ecfc6bc820b26227c264f75b`. https://github.com/rajpurkarlab/CheXzero/blob/5c341db0fe0db2f663a2c136c7120a8b303f1d11/zero_shot.py
[^10]: Rajpurkar Lab. CheXlocue README, description of the downloadable package, commit `2a79492e9ecdf1c3cad74d968134cadc16be4a70`. https://github.com/rajpurkarlab/cheXlocalize/blob/2a79492e9ecdf1c3cad74d968134cadc16be4a70/README.md
