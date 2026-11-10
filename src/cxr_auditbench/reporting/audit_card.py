"""Validated model audit cards from supplied aggregate evidence and declared rules."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Mapping
import hashlib
from html import escape
import json
from math import isfinite
from numbers import Integral, Real
import os
from pathlib import Path, PurePosixPath
import re
import stat
from typing import Any
from urllib.parse import quote


SCHEMA = "model-audit-card-0.1.0"
METADATA_KEYS = {"model_id", "dataset_id", "benchmark_version", "protocol_sha256", "claim_scope"}
EVIDENCE_KEYS = {
    "dimension", "metric", "label", "estimate", "lower_95_ci", "upper_95_ci",
    "n", "artifacts", "rule", "applicable", "rationale",
}
RULE_KEYS = {"direction", "pass", "warn", "use_confidence_bound"}
SHA256 = re.compile(r"^[a-fA-F0-9]{64}$")
PRECEDENCE = {"PASS": 0, "INSUFFICIENT_EVIDENCE": 1, "WARN": 2, "FAIL": 3}
CLAIMS_BOUNDARY = (
    "This card describes supplied aggregate evidence under its declared protocol. "
    "It does not establish clinical safety, approval or suitability for deployment."
)


class AuditCardError(ValueError):
    """Invalid aggregate evidence, report data or output request."""


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise AuditCardError(message)


def _text(value: Any, *, limit: int = 4096) -> bool:
    return (
        isinstance(value, str) and bool(value.strip()) and len(value) <= limit
        and not any(ord(char) < 32 or ord(char) == 127 for char in value)
    )


def _number(value: Any, *, optional: bool = False) -> float | None:
    if optional and value is None:
        return None
    _require(
        not isinstance(value, bool) and isinstance(value, Real),
        "Estimates, confidence limits and thresholds must be finite real numbers.",
    )
    try:
        result = float(value)
    except (TypeError, ValueError, OverflowError):
        raise AuditCardError("A numeric value cannot be represented safely.") from None
    _require(isfinite(result), "Estimates, confidence limits and thresholds must be finite.")
    return result


def _artifact(value: Any) -> str:
    _require(
        _text(value, limit=1024) and "\\" not in value and ":" not in value,
        "Artifact references must be safe relative POSIX paths.",
    )
    _require(
        not PurePosixPath(value).is_absolute()
        and all(part not in ("", ".", "..") for part in value.split("/")),
        "Artifact references must be safe relative POSIX paths.",
    )
    return value


def _rule(value: Any) -> dict | None:
    if value is None:
        return None
    _require(isinstance(value, dict) and set(value) == RULE_KEYS, "A decision rule has unsupported or missing fields.")
    direction = value["direction"]
    _require(direction in ("higher_is_better", "lower_is_better"), "A decision direction is invalid.")
    _require(type(value["use_confidence_bound"]) is bool, "The confidence-bound policy must be boolean.")
    pass_value, warn_value = _number(value["pass"]), _number(value["warn"])
    _require(
        pass_value >= warn_value if direction == "higher_is_better" else pass_value <= warn_value,
        "Pass and warn thresholds contradict the declared improvement direction.",
    )
    return {
        "direction": direction, "pass": pass_value, "warn": warn_value,
        "use_confidence_bound": value["use_confidence_bound"],
    }


def _decision(record: dict) -> tuple[str, float | None, str]:
    if not record["applicable"]:
        return "NOT_APPLICABLE", None, "The supplied task contract declares this evidence not applicable."
    if record["n"] == 0:
        return "INSUFFICIENT_EVIDENCE", None, "No observations support an audit decision."
    if record["estimate"] is None:
        return "INSUFFICIENT_EVIDENCE", None, "No metric estimate is available."
    if not record["artifacts"]:
        return "INSUFFICIENT_EVIDENCE", None, "No auditable artifact references were supplied."
    rule = record["rule"]
    if rule is None:
        return "INSUFFICIENT_EVIDENCE", None, "No prespecified decision rule was supplied."
    decision_value = record["estimate"]
    if rule["use_confidence_bound"]:
        field = "lower_95_ci" if rule["direction"] == "higher_is_better" else "upper_95_ci"
        decision_value = record[field]
        if decision_value is None:
            return "INSUFFICIENT_EVIDENCE", None, "The required confidence bound is unavailable."
    if rule["direction"] == "higher_is_better":
        state = "PASS" if decision_value >= rule["pass"] else "WARN" if decision_value >= rule["warn"] else "FAIL"
    else:
        state = "PASS" if decision_value <= rule["pass"] else "WARN" if decision_value <= rule["warn"] else "FAIL"
    basis = "conservative confidence bound" if rule["use_confidence_bound"] else "point estimate"
    return state, decision_value, f"The {basis} was compared with the supplied prespecified thresholds."


def _evidence(value: Any) -> dict:
    _require(isinstance(value, dict) and set(value) == EVIDENCE_KEYS, "Evidence has unsupported or missing fields.")
    for key in ("dimension", "metric", "label"):
        _require(_text(value[key], limit=256), "Evidence identifiers must be nonempty single-line text.")
    _require(_text(value["rationale"]), "Each evidence object requires a rationale.")
    _require(type(value["applicable"]) is bool, "Applicability must be declared as a boolean.")
    _require(
        not isinstance(value["n"], bool) and isinstance(value["n"], Integral) and value["n"] >= 0,
        "Sample support must be a nonnegative integer.",
    )
    estimate = _number(value["estimate"], optional=True)
    lower, upper = _number(value["lower_95_ci"], optional=True), _number(value["upper_95_ci"], optional=True)
    _require((lower is None) == (upper is None), "Confidence limits must be supplied together or both omitted.")
    if lower is not None:
        _require(lower <= upper, "The lower confidence limit cannot exceed the upper confidence limit.")
    refs = value["artifacts"]
    _require(isinstance(refs, list), "Artifact references must be supplied as a list.")
    artifacts = [_artifact(ref) for ref in refs]
    _require(len(set(artifacts)) == len(artifacts), "An evidence object contains duplicate artifact references.")
    record = {
        "dimension": value["dimension"], "metric": value["metric"], "label": value["label"],
        "estimate": estimate, "lower_95_ci": lower, "upper_95_ci": upper,
        "n": int(value["n"]), "artifacts": artifacts, "rule": _rule(value["rule"]),
        "applicable": value["applicable"], "rationale": value["rationale"],
    }
    fingerprint = hashlib.sha256(json.dumps(
        record, sort_keys=True, ensure_ascii=True, allow_nan=False, separators=(",", ":"),
    ).encode()).hexdigest()
    state, decision_value, explanation = _decision(record)
    return dict(
        record, evidence_id=fingerprint, status=state,
        decision_value=decision_value, decision_rationale=explanation,
    )


def build_audit_card(metadata: dict, evidence: list[dict]) -> dict:
    """Build a report from aggregates; never evaluate scores, images or models."""
    _require(
        isinstance(metadata, dict) and set(metadata) == METADATA_KEYS,
        "Metadata has unsupported or missing fields.",
    )
    _require(
        all(_text(value) for value in metadata.values()),
        "Metadata values must be nonempty single-line text.",
    )
    _require(SHA256.fullmatch(metadata["protocol_sha256"]) is not None, "A complete protocol SHA-256 is required.")
    _require(isinstance(evidence, list) and bool(evidence), "Supply at least one aggregate evidence object.")
    normalized, keys = [], set()
    for item in evidence:
        record = _evidence(item)
        key = (record["dimension"], record["label"], record["metric"])
        _require(key not in keys, "Evidence dimension/label/metric keys must be unique.")
        keys.add(key)
        normalized.append(record)
    grouped = defaultdict(list)
    for record in sorted(normalized, key=lambda item: (item["dimension"], item["label"], item["metric"])):
        grouped[record["dimension"]].append(record)
    dimensions = []
    for dimension, records in grouped.items():
        applicable = [item["status"] for item in records if item["status"] != "NOT_APPLICABLE"]
        status = max(applicable, key=PRECEDENCE.__getitem__) if applicable else "NOT_APPLICABLE"
        dimensions.append({
            "dimension": dimension, "status": status, "evidence_count": len(records), "evidence": records,
        })
    return {
        "schema_version": SCHEMA,
        "metadata": dict(metadata, protocol_sha256=metadata["protocol_sha256"].lower()),
        "claims_boundary": CLAIMS_BOUNDARY,
        "dimension_rule": "FAIL > WARN > INSUFFICIENT_EVIDENCE > PASS; NOT_APPLICABLE only if all evidence is not applicable.",
        "composite_safety_score": None,
        "dimensions": dimensions,
    }


def _validated_card(card: Any) -> dict:
    try:
        _require(isinstance(card, dict) and card.get("schema_version") == SCHEMA, "Unsupported audit-card schema.")
        _require(isinstance(card.get("dimensions"), list), "Audit-card dimensions are missing.")
        evidence = []
        for dimension in card["dimensions"]:
            _require(isinstance(dimension, dict) and isinstance(dimension.get("evidence"), list), "Audit-card dimensions are invalid.")
            for record in dimension["evidence"]:
                _require(isinstance(record, dict) and EVIDENCE_KEYS.issubset(record), "Audit-card evidence is invalid.")
                evidence.append({key: record[key] for key in EVIDENCE_KEYS})
        expected = build_audit_card(card.get("metadata"), evidence)
        _require(card == expected, "Audit-card states or derived fields do not match the supplied evidence and rules.")
        return expected
    except AuditCardError:
        raise
    except (TypeError, ValueError, KeyError, RecursionError):
        raise AuditCardError("Unable to validate the audit card safely.") from None


def _display(value: float | None) -> str:
    return "—" if value is None else f"{value:.6g}"


def _md(value: Any) -> str:
    text = escape(str(value), quote=True)
    for char in ("\\", "|", chr(96), "[", "]", "*", "_"):
        text = text.replace(char, "\\" + char)
    return text


def render_markdown(card: dict) -> str:
    card = _validated_card(card)
    metadata = card["metadata"]
    lines = [
        "# Model Audit Card", "",
        f"Modelo: {_md(metadata['model_id'])}; dataset: {_md(metadata['dataset_id'])}; benchmark: {_md(metadata['benchmark_version'])}.",
        "", f"Alcance declarado: {_md(metadata['claim_scope'])}.",
        "", _md(card["claims_boundary"]), "",
        f"Protocolo SHA-256: {_md(metadata['protocol_sha256'])}.", "",
    ]
    for dimension in card["dimensions"]:
        lines.extend([
            f"## {_md(dimension['dimension'])}: {dimension['status']}", "",
            "| Hallazgo | Métrica | Estimación | IC 95% | n | Estado |",
            "| --- | --- | ---: | --- | ---: | --- |",
        ])
        for item in dimension["evidence"]:
            ci = "—" if item["lower_95_ci"] is None else f"[{_display(item['lower_95_ci'])}, {_display(item['upper_95_ci'])}]"
            lines.append(
                f"| {_md(item['label'])} | {_md(item['metric'])} | {_display(item['estimate'])} | {ci} | {item['n']} | {item['status']} |"
            )
        lines.append("")
        for item in dimension["evidence"]:
            rule = item["rule"]
            criterion = (
                "Sin regla preespecificada." if rule is None else
                f"direction={rule['direction']}; pass={_display(rule['pass'])}; warn={_display(rule['warn'])}; "
                f"use_confidence_bound={rule['use_confidence_bound']}."
            )
            lines.extend([
                f"- {_md(item['label'])} / {_md(item['metric'])}: {_md(item['rationale'])} {_md(item['decision_rationale'])}",
                f"  Criterio: {_md(criterion)}",
            ])
            if item["artifacts"]:
                links = ", ".join(f"[{_md(ref)}]({quote(ref, safe='/._-~')})" for ref in item["artifacts"])
                lines.append("  Artefactos: " + links)
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def render_html(card: dict) -> str:
    card = _validated_card(card)
    metadata = card["metadata"]
    e = lambda value: escape(str(value), quote=True)
    pieces = [
        "<!doctype html><html lang=\"es\"><head><meta charset=\"utf-8\">",
        "<meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">",
        "<meta http-equiv=\"Content-Security-Policy\" content=\"default-src 'none'; style-src 'unsafe-inline'\">",
        "<title>Model Audit Card</title><style>",
        "body{font:16px/1.5 system-ui,sans-serif;max-width:1100px;margin:2rem auto;padding:0 1rem;color:#18212b;background:#fff}",
        "table{border-collapse:collapse;width:100%}th,td{border:1px solid #ccd2d8;padding:.5rem;text-align:left}th{background:#eef2f5}",
        ".state{font-weight:700}.boundary{padding:1rem;border-left:4px solid #526579;background:#f4f6f8}code{overflow-wrap:anywhere}",
        "</style></head><body><main><h1>Model Audit Card</h1>",
        f"<p>Modelo: {e(metadata['model_id'])}; dataset: {e(metadata['dataset_id'])}; benchmark: {e(metadata['benchmark_version'])}.</p>",
        f"<p>Alcance declarado: {e(metadata['claim_scope'])}.</p>",
        f"<p class=\"boundary\">{e(card['claims_boundary'])}</p>",
        f"<p>Protocolo SHA-256: <code>{e(metadata['protocol_sha256'])}</code></p>",
    ]
    for dimension in card["dimensions"]:
        pieces.append(f"<section><h2>{e(dimension['dimension'])}: <span class=\"state\">{e(dimension['status'])}</span></h2>")
        pieces.append("<table><caption>Evidencia agregada por hallazgo y métrica</caption><thead><tr>")
        pieces.extend(f"<th scope=\"col\">{title}</th>" for title in ("Hallazgo", "Métrica", "Estimación", "IC 95%", "n", "Estado"))
        pieces.append("</tr></thead><tbody>")
        for item in dimension["evidence"]:
            ci = "—" if item["lower_95_ci"] is None else f"[{_display(item['lower_95_ci'])}, {_display(item['upper_95_ci'])}]"
            pieces.append("<tr>" + "".join(f"<td>{e(value)}</td>" for value in (
                item["label"], item["metric"], _display(item["estimate"]), ci, item["n"], item["status"],
            )) + "</tr>")
        pieces.append("</tbody></table><ul>")
        for item in dimension["evidence"]:
            pieces.append(f"<li><strong>{e(item['label'])} / {e(item['metric'])}</strong>: {e(item['rationale'])} {e(item['decision_rationale'])}")
            rule = item["rule"]
            if rule is None:
                pieces.append("<p>Criterio: sin regla preespecificada.</p>")
            else:
                pieces.append(
                    f"<p>Criterio: {e(rule['direction'])}; pass={e(_display(rule['pass']))}; "
                    f"warn={e(_display(rule['warn']))}; use_confidence_bound={e(rule['use_confidence_bound'])}.</p>"
                )
            if item["artifacts"]:
                links = ", ".join(
                    f"<a href=\"{e(quote(ref, safe='/._-~'))}\">{e(ref)}</a>" for ref in item["artifacts"]
                )
                pieces.append("<p>Artefactos: " + links + "</p>")
            pieces.append("</li>")
        pieces.append("</ul></section>")
    pieces.append("</main></body></html>\n")
    return "".join(pieces)


def _source_payloads(card: dict, artifact_sources: Mapping[str, Path] | None) -> dict[str, bytes]:
    required = {
        ref for dimension in card["dimensions"] for item in dimension["evidence"] for ref in item["artifacts"]
    }
    sources = {} if artifact_sources is None else artifact_sources
    _require(isinstance(sources, Mapping), "Artifact sources must map relative references to aggregate files.")
    _require(set(sources) == required, "Artifact sources must exactly cover the selected evidence references.")
    reserved = {"card.json", "card.md", "card.html", "card-manifest.json"}
    paths = []
    for name in sorted(list(sources) + list(reserved)):
        parts = tuple(part.casefold() for part in _artifact(name).split("/"))
        _require(
            not any(parts[:len(other)] == other or other[:len(parts)] == parts for other in paths),
            "Artifact targets collide with another target or a reserved report filename.",
        )
        paths.append(parts)
    payloads, identities = {}, set()
    for name, source in sources.items():
        try:
            source = Path(source)
            _require(not source.is_symlink(), "Artifact source symlinks are not accepted.")
            _require(source.is_file(), "Artifact sources must be regular aggregate files.")
            descriptor = os.open(source, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0))
            with os.fdopen(descriptor, "rb") as stream:
                details = os.fstat(stream.fileno())
                _require(stat.S_ISREG(details.st_mode), "Artifact sources must be regular aggregate files.")
                identity = (details.st_dev, details.st_ino)
                _require(identity not in identities, "Duplicate artifact source files are not accepted.")
                identities.add(identity)
                payloads[name] = stream.read()
        except AuditCardError:
            raise
        except (OSError, RuntimeError, ValueError, TypeError):
            raise AuditCardError("Unable to read a selected regular aggregate artifact; no bundle was written.") from None
    return payloads


def write_audit_card(
    card: dict, destination: Path, *, artifact_sources: Mapping[str, Path] | None = None,
) -> dict:
    """Write a new report bundle without overwriting prior result directories."""
    card = _validated_card(card)
    payloads = _source_payloads(card, artifact_sources)
    payloads.update({
        "card.json": (json.dumps(card, indent=2, ensure_ascii=False, allow_nan=False) + "\n").encode(),
        "card.md": render_markdown(card).encode(),
        "card.html": render_html(card).encode(),
    })
    manifest = {
        "schema_version": "audit-card-bundle-0.1.0", "card_schema_version": SCHEMA,
        "artifacts": {
            name: {"sha256": hashlib.sha256(payload).hexdigest(), "bytes": len(payload)}
            for name, payload in payloads.items()
        },
    }
    payloads["card-manifest.json"] = (json.dumps(manifest, indent=2, sort_keys=True) + "\n").encode()
    try:
        destination = Path(destination)
        _require(not destination.exists() and not destination.is_symlink(), "Audit-card output directory already exists.")
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.mkdir(mode=0o700, exist_ok=False)
        for name, payload in payloads.items():
            (destination / name).parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            descriptor = os.open(destination / name, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            with os.fdopen(descriptor, "wb") as stream:
                stream.write(payload)
        return {
            "status": "written", "directory": str(destination.resolve()),
            "files": {name: str((destination / name).resolve()) for name in payloads},
            "manifest_sha256": hashlib.sha256(payloads["card-manifest.json"]).hexdigest(),
        }
    except AuditCardError:
        raise
    except (OSError, RuntimeError, ValueError, TypeError):
        raise AuditCardError("Unable to write a new audit-card bundle; existing outputs were preserved.") from None
