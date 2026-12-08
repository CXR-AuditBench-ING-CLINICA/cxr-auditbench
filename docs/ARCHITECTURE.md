# Initial architecture

## Data flow

Frozen configuration → eligibility validation and lineage → dataset adapters and model → standard predictions → evaluation suites → evidence objects → audit and export card.

Each stage retains version identifiers and references to its inputs. Predictions are generated once and reused in metrics, curves and strata.

## Modules

- ** registry/** defines which models, datasets, labels and relationships are known.
- ** adapters/** translates specific contracts for each model or dataset to shared interfaces.
- ** harmonization/** implements the versioned map of labels, without resolving equivalencies by matching names.
- ** inference/** generates a standardized table of results from an eligible configuration.
- ** evaluation/** contains suites; each suite defines cohort, method, metric, uncertainty, required evidence and limits.
- ** evidence/** validates and persists manifests, predictions, estimates and references to artifacts.
- ** reporting/** presents the states by dimension and exports structured evidence.
- ** schemas/** contains initial contracts for modules to exchange data explicitly.

## Separation of responsibilities

- The registration decides eligibility; the suite should not infer independence on its own.
- The adapter knows the entrada/salida format, but does not decide whether a comparison is scientifically valid.
- The suite calculates evidence; the card does not recalculate metrics or change thresholds.
- A state label is always accompanied by estimation, uncertainty, support, rule and provenance.

## Versioning

The benchmark, protocol, label map, adapters, metrics and schemas are released separately. The results keep set-up and input hashes available. A post-result change creates a new version of the protocol.

## State

This architecture describes planned contracts. There are still no production adapters, metric calculation or card generator implemented.
