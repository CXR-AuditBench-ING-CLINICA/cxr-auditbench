"""Appendix C evidence gates. This module never opens datasets or executes models."""

from __future__ import annotations

import hashlib
from math import isfinite
from pathlib import Path, PurePosixPath
import re


_HASH = re.compile(r"[a-f0-9]{64}")
_DOI = re.compile(r"10\.\d{4,9}/\S+", re.ASCII)
_INVENTORIES = (
    "primary_entries", "external_pairs", "audit_cases", "primary_metrics",
    "critical_artifacts", "decisions",
)


def _is_hash(value):
    return isinstance(value, str) and _HASH.fullmatch(value) is not None


def _artifact_verified(root, item, expected=None):
    if not isinstance(item, dict) or not _is_hash(item.get("sha256")):
        return False
    raw = item.get("path")
    if not isinstance(raw, str) or not raw or "\\" in raw or ":" in raw:
        return False
    relative = PurePosixPath(raw)
    if relative.is_absolute() or not relative.parts or ".." in relative.parts:
        return False
    path = root
    for part in relative.parts:
        path = path / part
        if path.is_symlink():
            return False
    if not path.is_file() or expected is not None and item["sha256"] != expected:
        return False
    try:
        with path.open("rb") as stream:
            return hashlib.file_digest(stream, "sha256").hexdigest() == item["sha256"]
    except OSError:
        return False


def _number(value):
    return type(value) in (float, int) and isfinite(value) and value >= 0


def _mapping(container, key):
    value = container.get(key)
    return value if isinstance(value, dict) else {}


def evaluate_acceptance(evidence_root: Path, contract: dict, evidence: dict) -> dict:
    """Check complete inventories and hash-bound evidence under the supplied root.

    Callers must obtain the inventories, tolerance, protocol and evidence from
    their approved release process. This check does not authenticate reviewers,
    reproduce inference, resolve DOIs, or open a scientific execution gate.
    """
    root = Path(evidence_root).resolve(strict=True)
    if not root.is_dir() or not isinstance(contract, dict) or not isinstance(evidence, dict):
        raise ValueError("An evidence directory, frozen contract and evidence object are required.")
    for name in _INVENTORIES:
        values = contract.get(name)
        if (
            not isinstance(values, list) or (not values and name != "external_pairs")
            or not all(isinstance(value, str) and value.strip() for value in values)
            or len(set(values)) != len(values)
        ):
            raise ValueError(f"Invalid frozen inventory: {name}")
    checkpoints = _mapping(contract, "checkpoints")
    version, digest = contract.get("benchmark_version"), contract.get("protocol_sha256")
    tolerance = contract.get("rpd_tolerance")
    prior_version = contract.get("previous_version")
    prior_digest = contract.get("previous_protocol_sha256")
    explicit_predecessor = {"previous_version", "previous_protocol_sha256"} <= contract.keys()
    predecessor_valid = explicit_predecessor and (
        prior_version is None and prior_digest is None or (
            isinstance(prior_version, str) and bool(prior_version.strip()) and _is_hash(prior_digest)
        )
    )
    if (
        not checkpoints or not all(isinstance(key, str) and key and _is_hash(value)
                                   for key, value in checkpoints.items())
        or not isinstance(version, str) or not version.strip() or not _is_hash(digest)
        or not _number(tolerance) or not predecessor_valid
    ):
        raise ValueError("Freeze checkpoint hashes, current and previous protocol identities, and numerical tolerance.")

    def records(section, inventory, policy):
        entries = _mapping(evidence, section)
        return set(entries) == set(contract[inventory]) and all(
            isinstance(row, dict) and policy(row) and _artifact_verified(root, row.get("verification"))
            for row in entries.values()
        )

    actual_weights = _mapping(evidence, "checkpoints")
    artifacts = _mapping(evidence, "artifacts")
    rpd = _mapping(evidence, "rpd")
    protocol = _mapping(evidence, "protocol")
    gates = {
        "C01": records("bibliography", "primary_entries", lambda row:
                       isinstance(row.get("doi"), str) and _DOI.fullmatch(row["doi"])),
        "C02": set(actual_weights) == set(checkpoints) and all(
            _artifact_verified(root, actual_weights[key], expected) for key, expected in checkpoints.items()),
        "C03": records("lineage", "external_pairs", lambda row:
                       row.get("state") == "EXTERNAL_ELIGIBLE" and row.get("granularity") == "checkpoint_specific"),
        "C04": records("replay", "audit_cases", lambda row: row.get("matched") is True),
        "C05": records("metrics", "primary_metrics", lambda row: row.get("passed") is True),
        "C06": set(artifacts) == set(contract["critical_artifacts"]) and all(
            _artifact_verified(root, item) for item in artifacts.values()),
        "C07": _number(rpd.get("value")) and _artifact_verified(root, rpd.get("measurement")) and (
            rpd["value"] <= tolerance or _artifact_verified(root, rpd.get("investigation"))),
        "C08": records("decisions", "decisions", lambda row: row.get("status") in ("PASS", "WARN", "FAIL")),
        "C09": (
            protocol.get("benchmark_version") == version and protocol.get("protocol_sha256") == digest
            and _artifact_verified(root, protocol.get("version_record"))
            and {"previous_version", "previous_protocol_sha256"} <= protocol.keys()
            and protocol["previous_version"] == prior_version
            and protocol["previous_protocol_sha256"] == prior_digest
            and (prior_digest is None or prior_digest == digest or prior_version != version)
        ),
    }
    result = {key: "PASS" if outcome else "FAIL" for key, outcome in gates.items()}
    if gates["C03"] and not contract["external_pairs"]:
        result["C03"] = "NOT_APPLICABLE_NO_EXTERNAL_CLAIMS"
    return {"status": "PASS" if all(gates.values()) else "FAIL", "gates": result,
            "benchmark_version": version, "scope": "engineering_evidence_only"}
