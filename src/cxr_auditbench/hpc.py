"""Prepare static remote job bundles without launching or submitting work."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path, PurePosixPath
import re
import shlex
from typing import Any

import yaml

from .registry import StrictSafeLoader


PROFILE_SCHEMA = "hpc-profile-0.2.0"
MAX_PROFILE_BYTES = 128 * 1024
PATH_KEYS = {
    "project_root", "python", "config", "location", "checkpoint", "source_dir",
    "output_root", "key_file",
}
COHORT_PATH_KEYS = {"chexpert_csv": {"dataset_root", "valid_csv"},
                    "prepared_manifest": {"manifest_path", "image_root"}}
RESOURCE_KEYS = {"cpus", "memory_gb", "walltime", "gpus", "partition", "account", "queue", "gpu_type"}
IDENTIFIER = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,63}$")
DEVICE = re.compile(r"^(cpu|cuda(?::(0|[1-9][0-9]*))?)$")
WALLTIME = re.compile(r"^([0-9]{1,4}):([0-5][0-9]):([0-5][0-9])$")
SHA256 = re.compile(r"^[a-fA-F0-9]{64}$")


class HPCPreparationError(ValueError):
    """An invalid preparation request; messages never include profile values."""


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise HPCPreparationError(message)


def _integer(value: Any, lower: int, upper: int) -> bool:
    return type(value) is int and lower <= value <= upper


def _remote_path(value: Any) -> bool:
    if not isinstance(value, str) or not value or value != value.strip():
        return False
    if any(ord(char) < 32 or ord(char) == 127 for char in value) or "\\" in value:
        return False
    if any(marker in value.casefold() for marker in ("required", "replace_me", "<", ">")):
        return False
    path = PurePosixPath(value)
    return (
        path.is_absolute() and len(path.parts) > 1 and ".." not in path.parts
        and ":" not in value and not value.startswith(("/Users/", "/System/Volumes/"))
    )


def _load_profile(path: Path) -> tuple[dict, str]:
    try:
        with Path(path).open("rb") as stream:
            snapshot = stream.read(MAX_PROFILE_BYTES + 1)
        _require(len(snapshot) <= MAX_PROFILE_BYTES, "The HPC profile exceeds the supported size.")
        profile = yaml.load(snapshot.decode("utf-8"), Loader=StrictSafeLoader)
    except HPCPreparationError:
        raise
    except (OSError, RuntimeError, UnicodeError, ValueError, TypeError, yaml.YAMLError):
        raise HPCPreparationError("Unable to read a valid HPC profile.") from None
    _require(isinstance(profile, dict), "The HPC profile must be a mapping.")
    required = {
        "schema_version", "status", "scheduler", "name", "device", "repeats",
        "approved_protocol_sha256", "paths", "resources",
    }
    _require(
        required.issubset(profile) and not set(profile) - required - {"cohort_format"},
        "The HPC profile contains missing or unsupported fields.",
    )
    _require(profile.get("schema_version") == PROFILE_SCHEMA, "Unsupported HPC profile schema.")
    _require(profile.get("status") == "ready", "Edit the profile and mark it ready before preparing jobs.")
    _require(
        isinstance(profile.get("approved_protocol_sha256"), str)
        and SHA256.fullmatch(profile["approved_protocol_sha256"]) is not None,
        "Supply the exact reviewed protocol.yaml SHA-256 before preparing a job.",
    )
    _require(profile.get("scheduler") in ("bash", "slurm", "pbs"), "Choose bash, slurm or pbs explicitly.")
    _require(
        isinstance(profile.get("name"), str) and IDENTIFIER.fullmatch(profile["name"]) is not None,
        "The job name must use a short scheduler-safe identifier.",
    )
    _require(_integer(profile.get("repeats"), 1, 100), "Repeats must be an integer from 1 to 100.")
    device = profile.get("device")
    _require(isinstance(device, str), "Declare a CPU or CUDA device.")
    match = DEVICE.fullmatch(device)
    _require(match is not None, "Declare a CPU or CUDA device.")
    cohort_format = profile.get("cohort_format", "chexpert_csv")
    _require(
        isinstance(cohort_format, str) and cohort_format in COHORT_PATH_KEYS,
        "Choose chexpert_csv or prepared_manifest explicitly.",
    )
    path_keys = PATH_KEYS | COHORT_PATH_KEYS[cohort_format]
    paths = profile.get("paths")
    _require(
        isinstance(paths, dict) and set(paths) == path_keys and all(_remote_path(value) for value in paths.values()),
        "Supply all absolute remote POSIX paths without local Mac paths, placeholders or control characters.",
    )
    _require(
        paths["output_root"] not in {paths[key] for key in path_keys if key != "output_root"}
        and paths["key_file"] not in {paths[key] for key in path_keys if key != "key_file"},
        "Output and pseudonym-key paths must be distinct from input paths.",
    )
    resources = profile.get("resources")
    _require(
        isinstance(resources, dict)
        and {"cpus", "memory_gb", "walltime", "gpus"}.issubset(resources)
        and not set(resources) - RESOURCE_KEYS,
        "Supply explicit CPUs, memory, walltime and GPUs; unsupported resource fields are rejected.",
    )
    _require(_integer(resources.get("cpus"), 1, 1024), "CPUs must be an integer from 1 to 1024.")
    _require(_integer(resources.get("memory_gb"), 1, 65536), "Memory must be an integer number of GiB.")
    _require(_integer(resources.get("gpus"), 0, 1024), "GPUs must be an integer from 0 to 1024.")
    walltime = resources.get("walltime")
    _require(isinstance(walltime, str), "Walltime must use HH:MM:SS.")
    walltime_match = WALLTIME.fullmatch(walltime)
    _require(
        walltime_match is not None and any(int(part) for part in walltime_match.groups()),
        "Walltime must be a positive HH:MM:SS duration.",
    )
    for key in ("partition", "account", "queue", "gpu_type"):
        if key in resources and resources[key] is not None:
            _require(
                isinstance(resources[key], str) and IDENTIFIER.fullmatch(resources[key]) is not None,
                "Scheduler labels must be short identifiers without whitespace or directives.",
            )
    if device == "cpu":
        _require(resources["gpus"] == 0, "A CPU profile must request zero GPUs.")
    else:
        index = int(match.group(2) or "0")
        _require(resources["gpus"] > index, "The declared CUDA index must fit the requested GPU count.")
    _require(
        profile["scheduler"] == "slurm" or not resources.get("partition"),
        "Partition is a Slurm-only field.",
    )
    _require(profile["scheduler"] == "pbs" or not resources.get("queue"), "Queue is a PBS-only field.")
    _require(
        profile["scheduler"] != "bash" or not resources.get("account"),
        "A scheduler account is not used by a Bash profile.",
    )
    _require(
        profile["scheduler"] == "slurm" or not resources.get("gpu_type"),
        "GPU type is supported only by the Slurm GRES renderer.",
    )
    _require(
        resources["gpus"] > 0 or not resources.get("gpu_type"),
        "A GPU type requires a positive GPU request.",
    )
    return profile, hashlib.sha256(snapshot).hexdigest()


def _script_body(profile: dict) -> str:
    paths = profile["paths"]
    variables = {
        "PROJECT_ROOT": paths["project_root"], "PYTHON": paths["python"],
        "CONFIG": paths["config"], "LOCATION": paths["location"],
        "CHECKPOINT": paths["checkpoint"], "SOURCE_DIR": paths["source_dir"],
        "OUTPUT_ROOT": paths["output_root"], "KEY_FILE": paths["key_file"],
        "EXPECTED_DEVICE": profile["device"],
        "EXPECTED_COHORT_FORMAT": profile.get("cohort_format", "chexpert_csv"),
        "APPROVED_PROTOCOL_SHA256": profile["approved_protocol_sha256"].lower(),
    }
    lines = [
        "set -euo pipefail", "umask 077", "",
        "# This script performs experiments only when a person launches it.",
        "# The preparation command that generated it did not execute any work.",
    ]
    lines.extend(f"{name}={shlex.quote(value)}" for name, value in variables.items())
    lines.extend([
        "", 'cd -- "$PROJECT_ROOT"',
        'if [[ -e "$OUTPUT_ROOT" || -L "$OUTPUT_ROOT" ]]; then',
        "  printf '%s\\n' 'Output root already exists; select a new path.' >&2",
        "  exit 2", "fi",
        '[[ -x "$PYTHON" ]] || { printf "%s\\n" "The configured Python is unavailable." >&2; exit 2; }',
        '[[ -f "$CONFIG" && -f "$LOCATION" && -f "$CHECKPOINT" ]] || {',
        '  printf "%s\\n" "Stage the protocol, location and checkpoint before launching." >&2',
        "  exit 2", "}",
        '[[ -d "$SOURCE_DIR" ]] || { printf "%s\\n" "Stage pinned model sources before launching." >&2; exit 2; }',
        "export HF_HUB_OFFLINE=1", "export TRANSFORMERS_OFFLINE=1", "export HF_DATASETS_OFFLINE=1",
        "export CUBLAS_WORKSPACE_CONFIG=:4096:8",
        "", '# Validate the remote protocol before creating experiment output.',
        '"$PYTHON" - "$CONFIG" "$EXPECTED_DEVICE" ' + str(profile["resources"]["cpus"]) + ' "$EXPECTED_COHORT_FORMAT" "$APPROVED_PROTOCOL_SHA256"' + " <<'CXR_PROTOCOL_CHECK'",
        "import sys",
        "import hashlib",
        "import yaml",
        "from cxr_auditbench.registry import StrictSafeLoader",
        "try:",
        "    with open(sys.argv[1], 'rb') as stream:",
        "        snapshot = stream.read(256 * 1024 + 1)",
        "    protocol_sha256 = hashlib.sha256(snapshot).hexdigest()",
        "    config = yaml.load(snapshot.decode('utf-8'), Loader=StrictSafeLoader)",
        "    execution = config.get('execution', {})",
        "    valid = (len(snapshot) <= 256 * 1024",
        "             and protocol_sha256 == sys.argv[5]",
        "             and config.get('status') == 'frozen'",
        "             and config.get('purpose') == 'development_engineering'",
        "             and config.get('independent_external_claim') is False",
        "             and config.get('dataset', {}).get('format', 'chexpert_csv') == sys.argv[4]",
        "             and execution.get('device') == sys.argv[2]",
        "             and type(execution.get('threads')) is int",
        "             and 1 <= execution['threads'] <= int(sys.argv[3]))",
        "except Exception:",
        "    valid = False",
        "if not valid:",
        "    raise SystemExit('Remote frozen protocol and resource/device profile do not agree.')",
        "CXR_PROTOCOL_CHECK",
        'mkdir -p -- "$(dirname -- "$OUTPUT_ROOT")"',
        'mkdir -m 700 -- "$OUTPUT_ROOT"', "",
    ])
    output_paths = []
    for repeat in range(1, profile["repeats"] + 1):
        name = f"run-{repeat:02d}"
        output_paths.append(f'"$OUTPUT_ROOT/{name}"')
        lines.extend([
            '"$PYTHON" -m cxr_auditbench run engineering --execute \\',
            '  --config "$CONFIG" --location "$LOCATION" \\',
            '  --checkpoint "$CHECKPOINT" --source-dir "$SOURCE_DIR" \\',
            '  --approved-protocol-sha256 "$APPROVED_PROTOCOL_SHA256" \\',
            f'  --output "$OUTPUT_ROOT/{name}" --key-file "$KEY_FILE" --format json \\',
            f'  > "$OUTPUT_ROOT/{name}-summary.json"', "",
        ])
    if len(output_paths) >= 2:
        lines.extend([
            '"$PYTHON" -m cxr_auditbench run compare --runs \\',
            "  " + " \\\n  ".join(output_paths) + ' > "$OUTPUT_ROOT/reproducibility.json"',
        ])
    lines.extend(["", "printf '%s\\n' 'Manual experiment job completed; review the local evidence.'"])
    return "\n".join(lines) + "\n"


def _scheduler_header(profile: dict) -> str:
    scheduler = profile["scheduler"]
    resources = profile["resources"]
    if scheduler == "slurm":
        lines = [
            f"#SBATCH --job-name={profile['name']}",
            "#SBATCH --nodes=1", "#SBATCH --ntasks=1",
            f"#SBATCH --cpus-per-task={resources['cpus']}",
            f"#SBATCH --mem={resources['memory_gb']}G",
            f"#SBATCH --time={resources['walltime']}",
        ]
        for key in ("partition", "account"):
            if resources.get(key):
                lines.append(f"#SBATCH --{key}={resources[key]}")
        if resources["gpus"]:
            gpu_type = resources.get("gpu_type")
            gres = f"gpu:{gpu_type}:{resources['gpus']}" if gpu_type else f"gpu:{resources['gpus']}"
            lines.append(f"#SBATCH --gres={gres}")
        return "\n".join(lines) + "\n\n"
    if scheduler == "pbs":
        select = f"select=1:ncpus={resources['cpus']}:mem={resources['memory_gb']}gb"
        if resources["gpus"]:
            select += f":ngpus={resources['gpus']}"
        lines = [
            f"#PBS -N {profile['name']}", f"#PBS -l {select}",
            f"#PBS -l walltime={resources['walltime']}", "#PBS -j oe",
        ]
        if resources.get("queue"):
            lines.append(f"#PBS -q {resources['queue']}")
        if resources.get("account"):
            lines.append(f"#PBS -A {resources['account']}")
        return "\n".join(lines) + "\n\n"
    return ""


def _json_bytes(value: Any) -> bytes:
    return (json.dumps(value, indent=2, sort_keys=True, ensure_ascii=True, allow_nan=False) + "\n").encode()


def prepare_hpc_bundle(profile_path: Path, destination: Path) -> dict:
    """Write inspectable scripts and metadata; never execute or submit jobs.

    Only the profile is read. Remote paths are declarations, not inspected
    files. Source, data, weights, credentials and results are not copied.
    """
    destination = Path(destination)
    try:
        if destination.exists() or destination.is_symlink():
            raise HPCPreparationError("Preparation destination already exists; select a new directory.")
    except (OSError, RuntimeError):
        raise HPCPreparationError("Unable to inspect the preparation destination safely.") from None
    profile, source_sha = _load_profile(Path(profile_path))
    body = _script_body(profile)
    location = ({
        "dataset_id": "chexpert", "located_variant": "CheXpert-v1.0-small",
        "root": profile["paths"]["dataset_root"], "valid_csv": profile["paths"]["valid_csv"],
        "path_prefix": "CheXpert-v1.0-small",
    } if profile.get("cohort_format", "chexpert_csv") == "chexpert_csv" else {
        "manifest_path": profile["paths"]["manifest_path"], "image_root": profile["paths"]["image_root"],
    })
    location.update({
        "authorized_access": "REQUIRED_CONFIRM_AUTHORIZED_ACCESS",
        "note": "Template only. Review the paths and access declaration before copying to the remote location file.",
    })
    files: dict[str, bytes] = {
        "run.sh": ("#!/usr/bin/env bash\n" + body).encode(),
        "profile.normalized.json": _json_bytes(profile),
        "paths.example.json": _json_bytes(profile["paths"]),
        "location.example.json": _json_bytes(location),
    }
    scheduler_file = {"slurm": "submit.slurm", "pbs": "submit.pbs"}.get(profile["scheduler"])
    if scheduler_file:
        files[scheduler_file] = ("#!/usr/bin/env bash\n" + _scheduler_header(profile) + body).encode()
    launch = (
        f"sbatch {scheduler_file}" if profile["scheduler"] == "slurm"
        else f"qsub {scheduler_file}" if profile["scheduler"] == "pbs"
        else "bash run.sh"
    )
    files["README.md"] = (
        "# Prepared remote experiment bundle\n\n"
        "**Status: prepared, not executed.** Generation did not contact any remote system, "
        "load a model, inspect clinical data, create a GPU instance or submit work.\n\n"
        "Before launch, stage the repository, locked environment, frozen protocol, location JSON, "
        "authorized dataset, exact checkpoint and pinned source assets at the declared remote paths. "
        "The profile pins the exact frozen protocol bytes by SHA-256, checked before location or weight access. "
        "The location example is a template and is not installed automatically. Do not copy credentials "
        "into this bundle. Scripts stay non-executable until a person deliberately invokes a shell or scheduler.\n\n"
        f"Scheduler: {profile['scheduler']}. Device declaration: {profile['device']}. "
        f"Repeats: {profile['repeats']}.\n\n"
        "Read run-plan.json and inspect the scripts. On the remote computer only, the manual launch "
        f"command is:\n\n    {launch}\n\n"
        "The GPU model, VRAM, CUDA/runtime compatibility and site scheduler resource names must be "
        "confirmed on that system. Slurm uses GRES gpu requests; PBS uses the site-defined ngpus "
        "resource. No modules, activation commands or network installations are guessed.\n\n"
        "Launching the script starts experiments. An existing output root is rejected; choose a new "
        "output root for another series. Each repeat calls the explicit --execute command and "
        "retains its own evidence; comparison runs only after successful repeats.\n"
    ).encode()
    plan = {
        "schema_version": "hpc-preparation-0.1.0",
        "status": "prepared_not_executed", "experiments_executed": False,
        "jobs_submitted": False, "remote_connections_opened": False,
        "profile_sha256": source_sha,
        "scheduler": profile["scheduler"], "job_name": profile["name"],
        "device": profile["device"], "repeats": profile["repeats"],
        "cohort_format": profile.get("cohort_format", "chexpert_csv"),
        "resources": profile["resources"],
        "remote_protocol": profile["paths"]["config"],
        "remote_inputs_validated": False,
        "scientific_protocol_frozen_by_preparation": False,
        "data_weights_and_credentials_packaged": False,
        "artifacts": {
            name: {"sha256": hashlib.sha256(payload).hexdigest(), "bytes": len(payload)}
            for name, payload in sorted(files.items())
        },
    }
    files["run-plan.json"] = _json_bytes(plan)
    try:
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.mkdir(exist_ok=False)
        for name, payload in files.items():
            with (destination / name).open("xb") as stream:
                stream.write(payload)
            (destination / name).chmod(0o600)
    except (OSError, RuntimeError, ValueError):
        raise HPCPreparationError("Unable to write a complete preparation bundle; existing files were preserved.") from None
    return {
        "schema_version": plan["schema_version"],
        "status": plan["status"],
        "experiments_executed": False,
        "jobs_submitted": False,
        "scheduler": profile["scheduler"], "device": profile["device"],
        "repeats": profile["repeats"],
        "profile_sha256": source_sha,
        "run_plan_sha256": hashlib.sha256(files["run-plan.json"]).hexdigest(),
        "artifacts": sorted(files),
    }
