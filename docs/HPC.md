# Preparation for a separate supercomputer

The current objective is to deliver reviewable software, profiles and scripts. HPC is a computation option, not a design requirement. You can use an authorized local GPU or a cluster if required by the organization, data volume, storage or performance. No passwords, tokens, SSH keys or other secrets are needed to prepare profiles.

The specific environment is not yet confirmed: there is a lack of Scheduler, GPU/VRAM, CUDA and remote routes. None of the examples are presented as a real institution configuration.

## Available profiles

| Perfil | Planned use | Archivo |
| --- | --- | --- |
| Bash | Terminal of an already assigned GPU machine or instance | configs/hpc/bash.example.yaml |
| Slurm | Sistema que recibe trabajos mediante sbatch | configs/hpc/slurm.example.yaml |
| PBS/OpenPBS | Reusable template for future qsub systems; outside the current operational MVP | configs/hpc/pbs.example.yaml |

The examples have temperate status, REQUIRED routes and unallocated resources. The prepper rejects them until they are edited and set. It does not invent partition, tail, account, GPU model or amounts of resources. No profile in itself authorizes the execution: for the default of the benchmark it requires frozen protocol and a second explicit user approval.

The configuration of the scheduler is different from the scientific protocol. Preparing a work does not freeze cohorts, metrics or eligibility rules; the remote protocol must be reviewed and frozen independently.

## What should complete the profile

- Real sweeter and work name.
- explicit device cpu, cuda or cuda: N, consistent with protocol.
- Number of repetitions in the series.
- POSIX absolute repository routes, Python, protocol, data connection file, checkpoint, fixed source and new results directory.
- Private route of the pseudonyms key and routes of the dataset/CSV.
- CPUs, GiB memory, HH time: MM: SS and GPUs. For CPU, gpus must be zero.
- n/cuenta from Slurm or cola/cuenta from PBS participated if required by the institution. Slurm gpu_type is optional and must match the center GRES name.

The valid structure and consistency of these statements; do not contact the remote equipment to verify them. The compatibility between driver, CUDA, PyTorch, GPU and environment will be checked in the destination system.

## Generate files, not run

Create an editable copy of the appropriate example and complete the fields. Python interface is:

    from pathlib import Path
    from cxr_auditbench.hpc import prepare_hpc_bundle

    result = prepare_hpc_bundle(
        Path("configs/hpc/site.yaml"),
        Path("outputs/hpc/site-prepared"),
    )

La CLI equivalente es:

    cxr-auditbench hpc prepare \
      --profile configs/hpc/site.yaml \
      --output outputs/hpc/site-prepared

The destination folder should be new. The preparation reads only the profile and writes the following files:

- run.sh: Bash script self-contained for manual launch.
- submit.slurm o submit.pbs: script autocontenido cuando se elige ese scheduler.
- profile.normalized.json: perfil validado.
- paths.example.json: mapa de rutas declarado.
- location. example.json: connection template to the dataset; is not installed automatically.
- README .md: package instructions and preparation limits.
- Run- plan.json: state prepared_not_executed and hashes/tama devices.

The scripts are kept without executable permission. Generating them does not start Python of inference, load weights, read x-rays, install dependencies, create an GPU instance or send jobs.

## Before manual launch on remote equipment

After the second approval, the user installs the appropriate environment and places the code, frozen protocol, authorized data, exact weights and sources fixed on the profile routes. The connection template must be reviewed; the access declaration is deliberately pending in the example. The preacher does not transfer data or create that real connection. The institutional authorization must cover the selected processing site, whether local or remote.

When a person launches the script, it will first check that the protocol is frozen, that it uses the declared device and that its threats do not exceed the profile CPUs. The root directory of results must be new. Each repetition invokes the explicit execution command with --execute and keep its own artifacts; the comparison occurs after successful repetitions.

The launch commands are shown in the README generated for the user to run in destination. They are not actions made by the prepper:

- Bash: bash run.sh.
- Slurm: sbatch submit.slurm.
- PBS: qsub submit.pbs.

The Slurm directives use a task in a node, cpus-per-task, memory and GRES gpu. PBS uses select and the ngpus resource; the resource names and tags of the center must be confirmed. No modular load commands, environment activations, account requests or network facilities are generated without system information.

The work leaves the Hugging Face libraries in offline mode and configures CUBLAS_WORKSPACE_CONFIG before Python. This does not replace the preparation of assets or guarantee by itself determinism in a specific GPU.

## Software verification carried out

The evidence of tests/test_hpc.py they use synthetic profiles and temporary folders. They check hashes, lack of overwriting, rejection of templates/inyecciones and renderized of the three Schedulers. The basic review -n analyzes syntax; it does not run the generated commands. No actual Scheduler or GPU has been tested as part of this module.

## Technical sources

Official 10 November 2026 documentation consultation:

- [SchedMD: sbatch](https://slurm.schedmd.com/sbatch.html), Slurm's script directives, allocation and behavior.
- [OpenPBS: qsub manual](https://github.com/openpbs/openpbs/blob/master/doc/man1/qsub.1B), scripts and PBS shipping options.
