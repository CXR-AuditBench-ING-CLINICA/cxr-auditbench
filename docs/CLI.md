# Project CLI

The CLI separates metadata preparation and explicit execution. Record, protocol, hpc prepare and evaluate prepare do not load weights or process X-rays. Future execution is carried out by the user in an authorized, local or remote environment; HPC is optional.

## Reproductable installation

It requires Python 3.11 or above and uv. From the root of the project:

    uv sync --frozen
    uv run --no-sync cxr-auditbench registry validate
    uv run --no-sync cxr-auditbench registry eligibility --all

The alternative installation is to create a virtual environment and run pipe install -e.; that route resolves the range of dependencies of pyproject.toml. uv.lock sets the execution unit for the recommended route. The inference environment of each model will be set separately. Preparing it does not authorize inference; frozen protocol and a second explicit approval are required.

## Comandos

Validate structure, duplicate YAML keys, states, model and dataset references, duplicate CSV rows and matrix coverage:

    cxr-auditbench registry validate --root . --format json

Consult the barriers for a comparison:

    cxr-auditbench registry eligibility --model chexzero --dataset chexpert --root . --format json

Check all registered combinations:

    cxr-auditbench registry eligibility --all --root . --format json

The default root is the current folder. From another folder the project path must be provided by --root.

## Meaning of the results

- 0 code in validate: the records are structurally consistent. Metadata may be left pending.
- 0 code in eligibility: all the pairs consulted meet the declared requirements of this eligibility door.
- 2 code: invalid files or arguments.
- 3 code in eligibility: at least one pair is blocked; the result lists its reasons.

The door verifies recorded statements and consistency; it does not automatically discover pollution or demonstrate scientific independence. A person must resolve the sources and their limitations before declaring EXTERNAL_ELIGIBLE.

## External eligibility requirements

The checkpoint and the version of the dataset must match exactly the line row. Only EXTERNAL_ELIGIBLE can overcome this door. A documented development use in the model blocks the pair even if the CSV declares otherwise. REPORTED_TEST remains differentiated: a reported replication needs its own protocol and does not automatically become a new external evaluation.

Model and dataset require ready status, verified DOI and revised license. The dataset requires registered access, standard reference, partition and documented native tags. The model requires SHA-256, complete code commitment and a revised entry contract that specifies resolution, channels, standardization, views and source.

The protocol and the map of labels must be frozen, their uncertainty policies must match and all canon labels must have an accepted mapping and source to an existing native label. The outputs must match the canon order.

The contract may declare multilabel- scores or multilabel- probabilities. In the second case, a conversion to documented probabilities is required; a similarity is not automatically accepted. Clinical calibration also requires your own evidence.

The current records are not ready and the protocol is still in draft; the expected result of eligibility is 3. The barriers are part of the project outcome, not an execution error.

## Software verification

    uv run --no-sync python -m unittest discover -s tests -v

The tests use temporary and synthetic records. They cover known pollution, unknown lineage, checkpoint/release discrepancies, pending states, malformed metadata, ambiguous labels and exit contracts.

## CheXpert inspection

The subcommand data inspect-chexpert uses --csv, --image-root and --split. The options --path-prefix, --check-images, --expected-studies and --expected-csv- sha256 control the selection and explicit checks. The contract and examples are in docs/CHEXPERT_ADAPTER.md. This inspection is independent of an inference execution and does not by itself authorize performance claims.

## Preparation without experiments

Freeze full statements and validate your copy:

    cxr-auditbench protocol freeze \
      --template configs/chexzero-chexpert-hpc.template.yaml \
      --output outputs/protocols/chexzero-prepared
    cxr-auditbench protocol validate \
      --config outputs/protocols/chexzero-prepared/protocol.yaml

This checks the contract, not the existence of data, weights, remote routes or GPU. The prints of the example correspond to the small copy of the documented history; they are not automatically transferred to another original variant. MedCLIP/CXR-CLIP templates require to complete hashes and assets before freezing them.

Prepare an analysis plan only from your YAML:

    cxr-auditbench evaluate prepare \
      --protocol configs/analysis.example.yaml \
      --output outputs/analysis/prepared

Where there are two complete executions, the primary comparator may read them without further inferring:

First only the frozen protocol is validated and your SHA-256 is obtained exactly:

    cxr-auditbench benchmark validate \
      --protocol /AUTHORIZED/protocols/benchmark-comparison.yaml

Luego se copia `protocol_sha256` a `--approved-protocol-sha256` en el comparador:

    cxr-auditbench benchmark compare \
      --model-a-run /AUTHORIZED/runs/chexzero-complete \
      --model-b-run /AUTHORIZED/runs/xrv-complete \
      --protocol /AUTHORIZED/protocols/benchmark-comparison.yaml \
      --approved-protocol-sha256 <protocol_sha256> \
      --output /AUTHORIZED/analysis/primary-comparison \
      --execute

This command does read and analyze saved predictions and calculates uncertainty; `--execute` remains required. The current template is not approved, and the command should not be used until the access and signature of the protocol is closed.

Prepare a Bash, Slurm or PBS bundle after completing the profile and changing status to ready:

    cxr-auditbench hpc prepare \
      --profile configs/hpc/site.yaml \
      --output outputs/hpc/site-prepared

The `hpc-profile-0.2.0` profile requires `approved_protocol_sha256`, calculated on the exact bytes of `protocol.yaml`. Get it with `cxr-auditbench protocol validate --config /REMOTE/protocol.yaml` and copy the `protocol_sha256` field. The remote script compares that hash before creating results or opening data; the execution command rechecks it before reading the location or loading weights. The example profiles remain in temperate and are rejected while they have placeholders. None of these preparers connect to the center or send jobs. All outputs require new directories.

## Future and manual execution on the supercomputer

These commands are documented for the user; they are not executed during the current delivery:

    cxr-auditbench run engineering --execute \
      --config /REMOTE/protocol.yaml --location /REMOTE/location.json \
      --checkpoint /REMOTE/checkpoint.pt --source-dir /REMOTE/pinned-source \
      --approved-protocol-sha256 <protocol_sha256> \
      --key-file /PRIVATE/pseudonym.key --output /REMOTE/runs/new-run

    cxr-auditbench evaluate run --execute \
      --run /REMOTE/runs/completed-run --protocol /REMOTE/analysis.yaml \
      --output /REMOTE/analysis/new-analysis

    cxr-auditbench challenge generate --execute \
      --protocol /REMOTE/challenge.yaml --manifest /PRIVATE/cohort.jsonl \
      --image-root /PRIVATE/images --output /REMOTE/challenges/new-pair

Without --execute the three commands stop before opening experiment entries. The API Python is low level: directly invoke run_engineering, analyze_run or generate_challenge does the corresponding work, and is reserved for future launch or for synthetic fixtures.

run compare --runs compare complete artifacts without re-inferring, but do read and analyze predictions. data inspect-expert reads CSV and, if requested, images. They are not now invoked on real data. Scientific instructions are in EVALUATION_SUITES.md and CHALLENGES .md.
