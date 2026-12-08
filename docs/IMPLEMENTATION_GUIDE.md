# Phase implementation guide

This guide converts the specification of CXR -AuditBench into executable work. Each phase produces an artifact that must be ready before depending on it in the next. The sequence prioritizes scientific validity before expanding the number of models.

## Phase 0 - Prepare the repository and freeze the initial protocol

### What do we do?

- We agreed on the task contract: multilabel classification of chest X-rays.
- We define which entries a model accepts, what its outputs mean and what policy will be used for uncertain labels.
- We set an initial version of the protocol, the size names and the format of the artifacts.
- We agree limits for data, credentials and weights: they are kept outside Git.
- We register decisions and protocol changes in ** docs/**.

### How do we do it?

It is first worked with documentation and configuration, without running models. ** configs/benchmark-mvp.yaml** is an initial proposal. Before producing confirmatory results, the computer reviews and freezes its version; any change after the analysis creates a new version.

### Why?

If cohorts, labels or thresholds are changed after the results are known, the benchmark can be inadvertently adapted to the compared models. Freezing the rules reduces that risk and allows you to interpret reproducible results.

### Delivery and phase output

Work contract and versioned protocol, with primary objectives, eligibility criteria, separate exploratory analysis and explicit limits of conclusions.

## Phase I - Registration of models, datasets and lineage

### What do we do?

- We complete ** registry/models.yaml** for each exact checkpoint: DOI, repository, version, hash, code, license, preprocessing and entrenamiento/desarrollo. sources
- We complete ** registry/datasets.yaml**: version, access, institution and period when there are, partitions per patient, labels, reference and known limitations.
- We review the native ontology of each dataset and complete ** registry/labels.yaml** with only justified equivalencies.
- We replace UNKNOWN in ** registry/lineage.csv** only when there is sufficient documentary evidence.
- We mark each model pair -dataset as eligible or not eligible for the specific question.

### How do we do it?

The lineage unit is the checkpoint, not just the name of the model. **registry/lineage.csv** separates the state of lineage from the scope of the evidence: `checkpoint_specific` only used when evidence identifies that checkpoint; `publication_family` identifies evidence that speaks of the model or publication without testing the exact binary; `unknown` keeps the lack of evidence explicit `checkpoint_specific`. The sources of training, pre-training, validation, selection and evidence reported are compared with the exact version of the candidate dataset. The source of each data is kept and any uncertainty is recorded.

### Why?

A set used to train, adjust or select a checkpoint cannot be presented as independent external validation of that checkpoint. The similarity of the label names also does not guarantee that they measure the same clinical concept.

### Delivery and phase output

Records with verifiable sources, a revised canon map and a matrix that allows to explain why each comparison enters or is excluded. No UNKNOWN pair supports an external validation statement.

## Phase II - Adapters and evaluation engine

### What do we do?

1. We implement the dataset adapter to obtain eligible cohorts and permitted metadata.
2. We implement the model adapter to convert compatible inputs into standard outputs.
3. We keep a table of reusable predictions, separate from the metric calculation.
4. We record manifests with versions, hashes, configuration, seeds, environment and artifacts.
5. We add each evaluation suite as a versioned module, starting with:
   - generalization between eligible domains;
   - calibration;
   - abstention and risk curves - coverage;
   - subgrupos prespecificados;
   - robustness to acquisition changes;
   - atajos y contrafactuales validados.
6. We calculate uncertainty and sample support where appropriate; the interpretation criteria are set before execution.

### How do we do it?

Each adapter implements a common contract. Inference produces predictions once; the metrics and the analysis per subgroup are recalculated from that cached result. Each suite declares eligible cohort, comparison or transformation, metric, uncertainty, validation of the intervention and limits of interpretation.

The inference runner only supports Linux hosts. It creates a `running` manifesto before producing predictions and publishes the `complete` manifesto at the end; a interrupted directory is not resumed and is not valid for the analyzer, which requires a complete execution. The current recovery is to keep the directory for audit and launch a new execution at a new destination; the automatic recovery is still pending.

A small vertical path is first completed: a checkpoint, an eligible dataset and a suite. Then models, datasets and suites are expanded on an incremental basis. All combinations are not assumed to be executable or valid.

### Why?

Separate analysis inference saves compute and prevents each metric from producing predictions again. Common contracts make it possible to compare implementations without concealing differences in preprocessing or semantics.

### Delivery and phase output

A reproducible flow that is part of a configuration and produces predictions, metrics, uncertainty intervals, execution records and linked artifacts.

## III phase - frozen Benchmark and audit cards

### What do we do?

- We freeze the set of models, cohorts, tags map, suites, implementations, parameters and rules of interpretation for the main version.
- We run only eligible and task-compatible comparisons.
- We generate a card per model with evidence per dimension.
- We export the same results in machine-readable formats, along with support devices.
- We checked a sample of executions to confirm that the manifesto allows them to be rebuilt.

### How do we do it?

The report generator consumes validated evidence objects. Each state - PASS, WARN, FAIL, EVIDENCE INSUFFICIENT or NOT APPLICABLE - shows the estimate, interval, sample size, criterion applied and link to the corresponding artifact. If a threshold was not defined before the analysis, it is not later invented to convert the result to PASS or FAIL.

### Why?

A single average can hide a serious failure in a hospital, a population or an acquisition condition. The card retains the fault profile and distinguishes the observed behavior from the quality of the evidence available.

### Delivery and phase output

A versioned benchmark, comparable audit cards and evidence packages that allow to review each conclusion. No added security score is produced.

## Phase IV - Extension and release

### What do we do?

- We add other checkpoints only after completing your registration and lineage.
- We add OOD, location, segmentation, explanation and safety when there are cohorts, outputs and appropriate references.
- We publish documentation, code and synthetic examples compatible with the applicable licences.
- We print protocol, schemas and results to distinguish methodological changes.

### How do we do it?

The extensions implement the same configuration, evidence and reporting interfaces. The access units and the scope of each result are documented. Before making any device public it is verified that it does not contain restricted images, identifiers, credentials or materials.

### Why?

The architecture should allow to grow without turning the first MVP into an unmanageable collection of experiments. Extensions are only valuable when the question, data and outputs are compatible.

### Delivery and phase output

A reproducible public version of the code and of the results that can be shared, with its documented limitations and provenance.

## Suggested order of execution

1. Review and approve the initial protocol.
2. Check DOI, access, license, version and lineage of the first checkpoint and first dataset.
3. Complete a small and reproducible vertical path.
4. Validate the predictive and evidence contract.
5. Implement the MVP suites one by one.
6. Extend to the remaining candidates and freeze the main benchmark.
7. Generate cards and prepare a revised release.

The calendar weeks depend on data access permits, availability of checkpoints and computation capacity; therefore the plan uses verifiable milestones and not assumed dates.

## Implementation status to 10 November 2026

The repository already contains records of candidates, contracts for CheXzero, MedCLIP ResNet50 and CXR-CLIP ResNet50, output of traceable predictions, six analytical dimensions, preparation of matched interventions, evidence cards and HPC profiles. The infrastructure has been operated with synthetic tests and stubs. It has not yet been shown that official checkpoints of the MedCLIP/CXR-CLIP load on the server or that the UPGs produce numerical parity; these tests belong to the future execution of the user.

The native CheXpert entry retains its label states. There is also a cohort contract prepared in JSONL with revised binary references, prints and pseudonym identities. The contract accepts JPEG and, if explicitly stated, PNG grey 16 bits. The XRV adapter includes synthetic preprocessing for this format, but a PadChest manifest with authorized metadata is still to be generated and the adapter is connected to the runner. The conversion, selection of pixels and references must be left under approved protocol.

The six dimensions implemented in code are external generalization, calibration, selective prediction, subgroups, atajos/contrafactuales and robustness to acquisition. They are accompanied by intervals by grouped bootstrap, support and repeatability. There is no need to add a seventh indicator at the moment: you must decide first what scientific question to answer, what entry requires and what interpretation criteria will be set.

### What information closes the remote preparation

- Available queue system (or interactive execution confirmation), tipo/n omerus GPU and memory, supported driver/CUDA/PyTorch versions and CPU/memoria/tiempo. limits These data complete a profile without guessing resources.
- Repository routes, interpreter, installed environment, frozen protocol, authorized data, checkpoint, fuentes/assets offline and output directory. Do not incorporate credentials into the repository.
- For each data source: variant and license, patient-grouped partition, list of native labels, management of undetermined labels and map footprint to the five labels of the model. MIMIC/PadChest require native adapters before affirming intake coverage.
- For confirmatory analysis: eligible cohorts and lineage, subgroup analysis, valid interventions and pairs, decision thresholds and minimum support, all pre-specified in a protocol version.
- For additional models: exact files, hashes, effective configuration within the checkpoint, solved license and export of tensors compatible with restricted load `draft` as long as any of those elements are missing.

Without this information the software can be prepared and its interfaces tested, but it cannot declare a clinical or external comparison as a list. See [the scope of delivery](DELIVERY_SCOPE.md) and [HPC](HPC.md) to separate the tasks already tested from these scientific and operational blocks.
