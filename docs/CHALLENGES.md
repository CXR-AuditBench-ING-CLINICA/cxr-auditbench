# Cohorts prepared and matched challenges

The software of this phase prepares input data for a future execution on the supercomputer. No challenges have been generated on clinical images or executed models. The tests use only temporary synthetic JPEGs. The machine's status, credentials and resources remain to be confirmed by the institution.

## Contrato de cohorte preparada

`load_prepared_cohort(manifest_path, image_root, *, expected_manifest_sha256, labels, expected_studies=None)` returns `(cases, audit)`. `cases` contains resolved routes and pseudonym identifiers for internal use of the runner. `audit` contains only counts, prints and added integrity results; it contains no original routes or case, study or patient identifiers.

The JSONL manifesto must use UTF - 8, one row per image, up to 32 MiB and 100 000 rows. Your SHA-256 is required before opening images. Each record supports exactly these fields and optional `boxes`:

| Campo | Contrato |
|---|---|
| `case_id` | HMAC image identifier from 64 tiny, unique hexadecimal characters. |
| `study_id` | Study identifier with the same format. |
| `patient_group_id` | Patient identifier with the same format, stable to group studies. |
| `relative_path` | Relative POSIX path under `image_root`, without empty components, `.` or `..`, absolute routes, controls or leaks through links. |
| `image_sha256` | SHA-256 of the exact bytes of the JPEG. |
| `view` | `frontal` o `lateral`. |
| `reference_labels` | Object with native label names and entire values `0` or `1`; must include all the required labels. No uncertainty, absent values or booleans are accepted. |
| `boxes` | Optional: list of `[x0, y0, x1, y1]` rectangles of whole coordinates, with exclusive derecho/inferior edge. They must be left inside the image and have a positive area. |

The hexadecimal format alone does not allow you to check that the custodian used HMAC: the creation of pseudonyms and the custody of its key remain under your responsibility. This charger does not take original IDs and does not generate pseudonyms from them.

All the images of a study should share patient and all its references, including unselected labels. Repeated cases or routes, alias of the same file, duplicate bytes and double decoded pixels, are rejected even if only the JPEG metadata change `image_audit.inventory_sha256` is calculated as SHA-256 of the JSON of `sorted([[relative_path, encoded_sha256, decoded_sha256], ...])`, with `separators=(",", ":")` and `ensure_ascii=True`, like the CheXpert adapter inventory.

Decoding uses `audit_jpeg`: only fully decoded JPEG `L` or `RGB`, up to 64 MiB encoded and 64 million pixels. It does not orient, cut or normalize images. **This contract requires pre-prepared JPEGs.** It does not amount to complete native support from PadChest, DICOM, 16-bit PNG or other collections. Conversion of these sources, dynamic range conservation, image selection, authorisation and clinical mapping of labels require an independent adapter and review; this conversion is not implemented at this stage.

To use the cohort on the runner `dataset.format: prepared_manifest` is declared and its print and label contract is frozen in the engineering protocol. The local location file has `authorized_access: user-reported`, `manifest_path` and `image_root`. The actual routes remain in that local file; they should not be published along with credentials. Review [MODEL_ADAPTERS.md](MODEL_ADAPTERS.md), [HPC .md](HPC.md) and the corresponding protocol before preparing an execution.

## Transformaciones implementadas

`generate_challenge(protocol_path, manifest_path, image_root, destination)` prepares two cohorts, without inference or evaluation. It is image processing and is reserved for subsequent manual execution on the authorized equipment. Import the module or prepare a HPC bundle does not call this function.

| `transform.kind` | Parameter | Comportamiento |
|---|---|---|
| `jpeg_compression` | `quality`: entero 1–94 | It encodes the altered variant with that JPEG quality. |
| `resolution` | `long_side`: entero 1–8192 | It reduces the larger side to the declared value and restores the original dimensions; both operations use LANCZOS. It must reduce each selected image. |
| `contrast` | `factor`: finite number 0 - 4 other than 1 | Aplica `Pillow.ImageEnhance.Contrast` al JPEG decodificado. |
| `mask_boxes` | `fill`: entero 0–255 | It fills only the explicit boxes of the manifesto; for RGB it repeats the value in its three channels. It does not infest or propose anatomical regions. |

The control is also decodified and recodified to JPEG quality 95. The altered variants use 95 quality except for the compression challenge. Both pass once by the same encoder, with 0 subsampling, without optimization or progressive encoding. Comments, EXIF and other original metadata are removed. This control makes common recoding explicit; it does not in itself demonstrate clinical equivalence and does not eliminate all the differences introduced by each transformation.

The current transformations are determinative and do not use a random generator. `seed` is an integer reserved between 0 and 2 ³ ² − 1, recorded as a metadata with `randomness_used: false`. The reproduction of the bytes also depends on the version of Pillow and its JPEG encoder, which is recorded at the output; the comparisons between environments must review these versions.

## Protocol and revision

The four examples of [configs/challenges](../configs/challenges) have `template` status and are blocked. Before generating images, the responsible must copy the example, set `source_manifest_sha256`, review the tags and parameters, document its justification and change the status to `frozen`.

The scheme `challenge-protocol-0.1.0` requires `schema_version`, `status`, `labels`, `source_manifest_sha256`, `seed`, `transform` and `validation`; also accepts `expected_studies`He doesn't admit extra fields. `validation` requires `reviewed: true`, `preserves_target: true` It is a statement of the responsible, not a clinical validation calculated by the software. If the transformation can erase the objective pathology or alter its reference, it should not be declared preservation until it is reviewed. The public artifact records the mark of the justification, without copying its free text.

The boxes are reviewed on a case-by-case basis against the decoded pixels of origin. The module checks only their dimensions and limits. The choice of regions and their relationship to possible shortcuts or clinical content require external review of the module.

## Artefacts of a future generation

A new destination contains `control/<case_id>.jpg`, `transformed/<case_id>.jpg`, `controls.jsonl`, `transformed.jsonl` and `run-manifest.json`. Both manifests maintain the same identities, references and views, with their own routes and image prints. They are reloaded and audited before declaring `status: complete`, to avoid duplicated or invalid generated cohorts. A transformation that leaves bytes identical to the control is rejected.

The public output contains only HMAC names, relative routes generated, counts, prints and parameters. It does not copy original routes or protocol with its free text. It preserves native references to subsequently feed related runner and results analyzer executions. Preparing these images does not produce model scores or robustness metrics; these metrics require separate subsequent executions.

An existing destination is not overwritten. If the generation fails after creating the destination, `run-manifest.json` is left with `status: failed` and progress counts. Partial files remain identified as incomplete; they should not be used as final cohort or resume their writing within the same destination.

The CLI `challenge generate` requires explicit `--execute`. That flag authorizes the processing of images from that command; it has not been used with real data during this preparation. Direct calls to the API are the responsibility of the code that invokes them. To verify only the software are used `python -m unittest tests.test_cohort_manifest tests.test_challenges`, which create and destroy its own synthetic images.
