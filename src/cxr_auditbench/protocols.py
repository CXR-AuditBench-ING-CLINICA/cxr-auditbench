"""Configuration-only protocol validation/freezing; never read data or weights."""

from __future__ import annotations

from copy import deepcopy
import hashlib
import json
from pathlib import Path

import yaml

from .inference import EngineeringRunError, _read_mapping, _validate_config


class ProtocolPreparationError(ValueError):
    pass


def validate_protocol(path: Path) -> dict:
    try:
        config, snapshot = _read_mapping(path, yaml_format=True)
        _validate_config(config)
        canonical = json.dumps(config, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
    except (EngineeringRunError, ValueError, TypeError):
        raise ProtocolPreparationError("The protocol is incomplete, unsupported or not frozen.") from None
    return {
        "schema_version": "protocol-validation-0.1.0",
        "status": "configuration_valid",
        "protocol_sha256": hashlib.sha256(snapshot).hexdigest(),
        "canonical_sha256": hashlib.sha256(canonical).hexdigest(),
        "model_id": config["model"]["registry_id"],
        "device": config["execution"]["device"],
        "scope": "Configuration only; data, model assets and compute host have not been inspected.",
        "experiments_executed": False,
    }


def freeze_protocol(template: Path, destination: Path) -> dict:
    """Produce a new immutable-by-convention bundle from explicitly filled values."""
    destination = Path(destination)
    if destination.exists() or destination.is_symlink():
        raise ProtocolPreparationError("Protocol output already exists; use a new directory.")
    try:
        config, _ = _read_mapping(template, yaml_format=True)
        if config.get("status") not in ("template", "draft", "frozen"):
            raise ProtocolPreparationError("Unsupported protocol preparation state.")
        config = deepcopy(config)
        config["status"] = "frozen"
        _validate_config(config)
        canonical = json.dumps(config, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
        snapshot = yaml.safe_dump(config, sort_keys=False, allow_unicode=True).encode()
        result = {
            "schema_version": "protocol-preparation-0.1.0",
            "status": "prepared_not_executed",
            "protocol_sha256": hashlib.sha256(snapshot).hexdigest(),
            "canonical_sha256": hashlib.sha256(canonical).hexdigest(),
            "experiments_executed": False,
            "scope": "Only declarations were validated; runtime/data/asset checks occur on the execution host.",
        }
        destination.mkdir(parents=True, exist_ok=False)
        with (destination / "protocol.yaml").open("xb") as stream:
            stream.write(snapshot)
        with (destination / "preparation.json").open("x", encoding="utf-8") as stream:
            json.dump(result, stream, indent=2)
            stream.write("\n")
        return result
    except ProtocolPreparationError:
        raise
    except (EngineeringRunError, OSError, RuntimeError, TypeError, ValueError):
        raise ProtocolPreparationError("Protocol preparation failed without executing any experiment.") from None
