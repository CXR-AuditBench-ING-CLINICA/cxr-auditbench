# Adaptador local de CheXpert original

The user confirmed authorized access to the original CheXpert. Train and valid of the small variant were located in MIT/cach and Kaggle, with inspection results in docs/CHEXPERT_DATA_DISCOVERY.md. The adapter works with local files and produces aggregate summaries; it does not export patient routes, run models or modify data.

## Contratos admitidos

- ** train/valid**: CSV by image with Path, Frontal/Lateral, AP/PA and 14 original label columns. Positive, negative, uncertain (- 1) and not mentioned (empty) as different states.
- **test**: CSV per study with Study and 14 binary tags. In the official reference examined the values are 0/1. Each Study explicitly selects view1_frontal.jpg within its directory; it is set by key, not by position between lists.

The labels of the same study should match their images. The label counts use studies as a denominator; the view counts use images. Therefore, a two-view study does not double the observed prevalence.

The partition is required to be declared. The adapter rejects absolute routes, traversal, synlink escapes, duplicate selections, allies to the same file, release folder mixes, view inconsistencies, duplicate CSV keys and invalid tags. Errors contain row number and problem type; they omit the original identifiers.

## Inspect a local copy

Example if the rows start with CheXpert- v1.0 / and the indicated root already points to that folder:

    uv run --no-sync cxr-auditbench data inspect-chexpert \
      --csv /ruta/local/groundtruth.csv \
      --image-root /ruta/local/CheXpert-v1.0 \
      --path-prefix CheXpert-v1.0 \
      --split test --expected-studies 500 --check-images --format json

If you imagine -root points to the parent folder containing CheXpert- v1.0, you omit path-prefix. The prefix removal is accurate and explicit: no attempt is made to guess the organization of the disk.

For valid it is used --split valid and the corresponding original CSV. No validation and test should be exchanged. The valid header was contrasted with an official sample; the complete train header will be checked against the local copy.

The --check-images check the presence of JPEG files and file identity aliases (dispositivo/inodo), including hardlinks. Copies with identical content will require image hashes; this stage does not verify decoding or pixels. Without this option the summary expressly indicates that the images were not checked. The output code is 0 for consistent inspection and 2 for invalid inputs.

The --decode-images option involves --check-images and adds verification of JPEG, full load of pixels without tolerating truncated, bytes/p limits, dimensions, modes, byte and pixel fingerpoints and aggregate inventory linked to the routes. No redimensione or modification of images. The exact duplicates are reported by count; the engineering executor blocks them before inference. The summary contains only aggregates and hashes, without patient routes.

The local valid copy passed this check: its 234 JPEG are L mode and have no exact duplicates detected by bytes or pixels. The local report is in outputs/local-chexpert/valid-decoded.json.

## Test reference identity

The public reference fixed to the a03eb3438ca55c28eb4379dd0dd09e3b38c0c414 commit has SHA-256:

    307325997d3260cf2a08b7d6314bb5707391fa255cf83cd9427f6d49b15867c0

It can be checked by adding:

    --expected-csv-sha256 307325997d3260cf2a08b7d6314bb5707391fa255cf83cd9427f6d49b15867c0

reference_fingerprint_matched means binary coincidence with the supplied hash. An arbitrary hash provided by the caller does not credit provenance. Changing line leaps or adding a newline changes the hash even if the tabular content is equivalent. For this particular fingerprint provenance is recorded in docs/research/CHEXPERT_FORMATS_2026-11-09.md.

The public reference was recovered on data/chexpert-reference/groundtruth.csv, a local route ignored by Git. Your 500 estudios/500 patients were inspected without access to images. The equality of the CSV, its header or its size does not prove the identity of the image file or a performance replication.

## Primer experimento

configs/chexpert-original-replication.yaml prepares the scope of a CheXzero replication on the original test. It is still in draft with disable inference: exact weights, terms, SHA-256, prompts/ensemble, preprocessing and statistical protocol are missing.

The access confirmation is recorded as a user statement and does not delete the license documentary findings or pending versions. CheXpert retains its development relationship in the global matrix.
