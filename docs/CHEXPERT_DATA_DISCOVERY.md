# Copia local de CheXpert encontrada — 9 de noviembre de 2026

The search in the MIT folder found an ZIP from CheXpert- v1.0-small and scripts references to a copy extracted from the Kaggle cache, ashery/chexpert dataset, 1 version. The specific locations are in data/local-chexpert.json, a local file ignored by Git. The MIT projects and cache were not modified.

## What was found

| Elemento | Resultado observado | Scope |
| --- | --- | --- |
| ZIP | 11,557,753,157 bytes; directorio central legible | CRC of all images not verified |
| CSV de train y valid | SHA-256 identical between ZIP and cache | CRC of the two CSV of the ZIP read successfully |
| Validation | 234 selected images, 200 studies and 200 patients | All routes exist; without detected file aliases; undecoded images |
| Validation views | 202 frontales y 32 laterales | Image contours; label counts per study |
| Entrenamiento | 223,414 rows, 187,641 studies and 64,540 patients | Audit of CSV; presence and decoding of its pending images |
| Proyecciones de entrenamiento | 16 LL and an RL outside the AP/PA contract of the adapter | The strict inspection was stopped; they require explicit review of the contract |
| Inventory of ZIP | All CSV image routes are in the file; an additional JPG not referenced | The additional JPG is outside the cohorts defined by CSV |
| Test | No images or a split test were located on these two copies | The public reference of 500 project studies is just a label file |

The CSV training shows no duplicate routes or contradictory tags between images from the same study. This does not prove the absence of duplicates by image content.

LL/RL values can represent legitimate or inconsistent projection metadata; this audit only states that they are outside the current contract. They were not converted to AP/PA or removed rows. The policy of support, exclusion or review should be declared before using training in an analysis.

## Footprints of CSV

- train.csv: b4bcd3d7942de23349bbe922a2389185d639cb06a24e700efb4980caae80b8e8
- valid.csv: aa43403f7bb183a35ae3bb9152896c1fe9a5b297635e0b541e363b776830ec4a

The match between the two local copies does not demonstrate equivalence with an independent Stanford file or change the operating origin of the cache. CheXpert's canon record keeps the physical version of the original test pending.

## Artefactos locales

- data/local-chexpert.json: routes of the copy found and the selection available.
- outputs/local-chexpert/discovery.json: comparison of hashes between ZIP and cache.
- outputs/local-chexpert/valid-inspection.json: added result of the CLI with file check.
- outputs/local-chexpert/train-inspection.json: barrier issued by the strict adapter.
- outputs/local-chexpert/train-metadata-audit.json: the exploratory audit of the CSV training.

These local files are not versioned. Abstracts omit identifiers and original rows.

## Consequence for the next tour

The valid partition can be used to check input integration once the checkpoint and its pre-processing are identified. It is an engineering course on development data; it does not amount to replicating the original 500 test studies or independent external validation.

The selection of front 202, one image per study or all 234 images produces different cohorts. The addition of several images and view policy remain pending for inference. The first check done here uses all the rows of the CSV only for inspection.

No checkpoints were found from the three candidate families in the search limited to MIT. The execution of the model remains to identify and obtain authorized weights, their hashes and the exact contract.
