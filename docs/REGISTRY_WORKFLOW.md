# Flow to complete records

## Models

For each checkpoint, complete ** registry/models.yaml** from primary publication, official repository, weight documentation and license. Save the exact version, SHA-256, code commit, preprocessing and semantics of the outputs. Rebuild the training, pretraining, validation, selection and testing sources.

A publication DOI is not enough to identify a checkpoint or to solve its lineage. For models with various configurations, create a model_id per checkpoint.

## Datasets

For each dataset and version, document DOI, provenance, period, views, partitions per patient, access, ontology, construction of reference and limitations. Demographic or acquisition variables are included only if they are available and are suitable for prespecified analysis.

## Map of labels

For each candidate label, register native label, canon label, correspondence rule and source. Classify it as an exact semantic coincidence, clinically acceptable mapping, ambigua/no equivalent or excluded. If there is no justification, leave it unmapped.

## Linaje

Use exactly one of these states by model-checkpoint@-@ dataset relationship:

- TRAIN
- PRETRAIN_DEVELOPMENT
- REPORTED_TEST
- EXTERNAL_ELIGIBLE
- UNKNOWN

Record the source and evidence note together with the state. EXTERNAL_ELIGIBLE requires positive evidence of independence for the specific question and version; it is not the default state of a source that simply does not appear in an article.

## Execution block

Do not start a confirmatory comparison if version, access, license, label contract or lineage review is missing. Exploratory studies may be planned separately, but should be labelled as such and remain uncertain.
