"""Explicit local matched-control image challenges; never run inference or jobs."""

from __future__ import annotations

import hashlib
import io
import json
from math import isfinite
import os
from pathlib import Path

from PIL import Image, ImageEnhance, __version__ as pillow_version
import yaml

from .adapters.cohort_manifest import (
    CohortManifestError, MAX_MANIFEST_BYTES, SHA256, _labels, load_prepared_cohort,
)
from .adapters.image_audit import MAX_IMAGE_BYTES
from .registry import StrictSafeLoader


class ChallengeError(ValueError):
    """A preparation failure safe for public logs, without source paths or IDs."""


def _json_bytes(value: object) -> bytes:
    return (json.dumps(value, sort_keys=True, ensure_ascii=True, allow_nan=False,
                       separators=(",", ":")) + "\n").encode()


def _write_new(path: Path, payload: bytes) -> None:
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(descriptor, "wb") as stream:
        stream.write(payload)


def _protocol(path: Path) -> tuple[dict, str]:
    try:
        with Path(path).open("rb") as stream:
            snapshot = stream.read(64 * 1024 + 1)
        if len(snapshot) > 64 * 1024:
            raise ChallengeError("Challenge protocol exceeds its supported size.")
        value = yaml.load(snapshot.decode("utf-8"), Loader=StrictSafeLoader)
    except ChallengeError:
        raise
    except (OSError, RuntimeError, ValueError, TypeError, UnicodeError, RecursionError, yaml.YAMLError):
        raise ChallengeError("Unable to read a valid challenge protocol.") from None
    required = {"schema_version", "status", "labels", "source_manifest_sha256", "seed", "transform", "validation"}
    if not isinstance(value, dict) or not required.issubset(value) or set(value) - required - {"expected_studies"}:
        raise ChallengeError("Challenge protocol fields do not match the supported contract.")
    if value["schema_version"] != "challenge-protocol-0.1.0" or value["status"] != "frozen":
        raise ChallengeError("Only a frozen challenge-protocol-0.1.0 is accepted.")
    value["labels"] = _labels(value["labels"])
    if not isinstance(value["source_manifest_sha256"], str) or not SHA256.fullmatch(value["source_manifest_sha256"]):
        raise ChallengeError("Freeze the source manifest SHA-256 before preparation.")
    value["source_manifest_sha256"] = value["source_manifest_sha256"].lower()
    expected = value.get("expected_studies")
    if expected is not None and (type(expected) is not int or expected <= 0):
        raise ChallengeError("Expected study count must be a positive integer.")
    if type(value["seed"]) is not int or not 0 <= value["seed"] <= 2**32 - 1:
        raise ChallengeError("Declare an integer reserved seed within the supported range.")
    review = value["validation"]
    if (
        not isinstance(review, dict) or set(review) != {"reviewed", "preserves_target", "rationale"}
        or review["reviewed"] is not True or review["preserves_target"] is not True
        or not isinstance(review["rationale"], str) or not review["rationale"].strip()
        or len(review["rationale"]) > 8000 or "\0" in review["rationale"]
    ):
        raise ChallengeError("A reviewed caller declaration of target preservation and rationale is required.")
    transform = value["transform"]
    if not isinstance(transform, dict) or not isinstance(transform.get("kind"), str):
        raise ChallengeError("An explicit supported image transform is required.")
    kind = transform["kind"]
    field = {
        "jpeg_compression": "quality", "resolution": "long_side", "contrast": "factor",
        "mask_boxes": "fill", "brightness": "factor", "center_field_crop": "retained_fraction",
    }.get(kind)
    if field is None or set(transform) != {"kind", field}:
        raise ChallengeError("Transform parameters do not match the selected transform contract.")
    parameter = transform[field]
    valid = (
        type(parameter) is int and 1 <= parameter <= 94 if kind == "jpeg_compression" else
        type(parameter) is int and 1 <= parameter <= 8192 if kind == "resolution" else
        type(parameter) in (int, float) and isfinite(parameter) and 0 <= parameter <= 4 and parameter != 1 if kind in ("contrast", "brightness") else
        type(parameter) in (int, float) and isfinite(parameter) and .25 <= parameter < 1 if kind == "center_field_crop" else
        type(parameter) is int and 0 <= parameter <= 255
    )
    if not valid:
        raise ChallengeError("Transform parameter is outside the supported nontrivial range.")
    return value, hashlib.sha256(snapshot).hexdigest()


def _snapshot_image(case: dict) -> Image.Image:
    """Bind transformation to the exact source bytes already declared/audited."""
    try:
        with case["path"].open("rb") as stream:
            payload = stream.read(MAX_IMAGE_BYTES + 1)
        if len(payload) > MAX_IMAGE_BYTES or hashlib.sha256(payload).hexdigest() != case["image_sha256"]:
            raise ChallengeError("A source image changed after its cohort audit.")
        with Image.open(io.BytesIO(payload), formats=("JPEG",)) as source:
            source.load()
            decoded = source.copy()
            decoded.info.clear()
            return decoded
    except ChallengeError:
        raise
    except (OSError, RuntimeError, ValueError):
        raise ChallengeError("Unable to decode an unchanged source image.") from None


def _transform(image: Image.Image, case: dict, specification: dict) -> Image.Image:
    kind = specification["kind"]
    if kind == "resolution":
        long_side = specification["long_side"]
        if long_side >= max(image.size):
            raise ChallengeError("Resolution challenge must reduce every selected source image.")
        ratio = long_side / max(image.size)
        size = tuple(max(1, round(dimension * ratio)) for dimension in image.size)
        with image.resize(size, Image.Resampling.LANCZOS) as reduced:
            return reduced.resize(image.size, Image.Resampling.LANCZOS)
    if kind == "contrast":
        return ImageEnhance.Contrast(image).enhance(specification["factor"])
    if kind == "brightness":
        return ImageEnhance.Brightness(image).enhance(specification["factor"])
    if kind == "center_field_crop":
        fraction = specification["retained_fraction"]
        width, height = image.size
        inner_width, inner_height = max(1, int(width * fraction)), max(1, int(height * fraction))
        left, top = (width - inner_width) // 2, (height - inner_height) // 2
        with image.crop((left, top, left + inner_width, top + inner_height)) as crop:
            return crop.resize(image.size, Image.Resampling.BILINEAR)
    changed = image.copy()
    if kind == "mask_boxes":
        if not case.get("boxes"):
            changed.close()
            raise ChallengeError("Mask challenge requires explicit validated boxes for every case.")
        fill = specification["fill"]
        if image.mode == "RGB":
            fill = (fill, fill, fill)
        for box in case["boxes"]:
            changed.paste(fill, tuple(box))
    return changed


def _save_jpeg(path: Path, image: Image.Image, quality: int) -> str:
    # A fresh image copy and explicit encoder arguments omit source EXIF/comments.
    buffer = io.BytesIO()
    image.save(buffer, format="JPEG", quality=quality, subsampling=0,
               optimize=False, progressive=False, comment=b"", exif=b"", icc_profile=None, xmp=None)
    encoded = buffer.getvalue()
    if len(encoded) > MAX_IMAGE_BYTES:
        raise ChallengeError("Generated JPEG exceeds the supported encoded-byte limit.")
    _write_new(path, encoded)
    return hashlib.sha256(encoded).hexdigest()


def generate_challenge(
    protocol_path: Path,
    manifest_path: Path,
    image_root: Path,
    destination: Path,
) -> dict:
    """Prepare two matched JPEG cohorts only when explicitly called by the caller.

    This function performs image processing and is intended for later manual HPC
    execution. Importing it, preparing an HPC bundle and inspecting templates do
    not process images. A new destination is mandatory; failures retain an explicit
    failed run manifest and any partial artifacts, never a completed cohort claim.
    """
    destination = Path(destination)
    try:
        destination.mkdir(mode=0o700, parents=True, exist_ok=False)
    except (OSError, RuntimeError, ValueError):
        raise ChallengeError("Destination must be a new writable directory.") from None
    progress = {"control_images_written": 0, "transformed_images_written": 0}
    try:
        protocol, protocol_sha256 = _protocol(protocol_path)
        cases, source_audit = load_prepared_cohort(
            manifest_path, image_root, expected_manifest_sha256=protocol["source_manifest_sha256"],
            labels=protocol["labels"], expected_studies=protocol.get("expected_studies"),
        )
        for variant in ("control", "transformed"):
            (destination / variant).mkdir(mode=0o700)
        records = {"control": [], "transformed": []}
        for case in cases:
            with _snapshot_image(case) as source:
                with _transform(source, case, protocol["transform"]) as transformed:
                    for variant, image in (("control", source), ("transformed", transformed)):
                        relative = f"{variant}/{case['case_id']}.jpg"
                        quality = (protocol["transform"]["quality"]
                                   if variant == "transformed" and protocol["transform"]["kind"] == "jpeg_compression"
                                   else 95)
                        digest = _save_jpeg(destination / relative, image, quality)
                        progress[f"{variant}_images_written"] += 1
                        if variant == "transformed" and digest == records["control"][-1]["image_sha256"]:
                            raise ChallengeError("A selected transform produced an unchanged matched-control JPEG.")
                        records[variant].append({
                            "case_id": case["case_id"], "study_id": case["study"],
                            "patient_group_id": case["patient"], "relative_path": relative,
                            "image_sha256": digest, "view": case["view"],
                            "source_image_sha256": case["source_image_sha256"],
                            **{name: case[name] for name in ("view_detail",)
                               if case.get(name) is not None},
                            **({"selection_rule_sha256": source_audit["selection_rule_sha256"]}
                               if source_audit.get("selection_rule_sha256") else {}),
                            "reference_labels": case["reference_labels"],
                        })
        manifest_hashes, audits = {}, {}
        names = {"control": "controls.jsonl", "transformed": "transformed.jsonl"}
        for variant in ("control", "transformed"):
            payload = b"".join(_json_bytes(row) for row in records[variant])
            if len(payload) > MAX_MANIFEST_BYTES:
                raise ChallengeError("Generated cohort manifest exceeds the supported size.")
            filename = names[variant]
            _write_new(destination / filename, payload)
            manifest_hashes[variant] = hashlib.sha256(payload).hexdigest()
            _, audits[variant] = load_prepared_cohort(
                destination / filename, destination,
                expected_manifest_sha256=manifest_hashes[variant], labels=protocol["labels"],
                expected_studies=source_audit["n_studies"],
            )
        result = {
            "schema_version": "challenge-run-0.1.0", "status": "complete",
            "protocol_sha256": protocol_sha256,
            "source_manifest_sha256": protocol["source_manifest_sha256"],
            "source_audit": source_audit, "transform": protocol["transform"],
            "reserved_seed": protocol["seed"], "randomness_used": False,
            "validation": {
                "reviewed": True, "preserves_target": True,
                "rationale_sha256": hashlib.sha256(protocol["validation"]["rationale"].encode()).hexdigest(),
                "scope": "Caller declaration only; clinical target preservation is not automatically validated.",
            },
            "encoding": {
                "decoder_encoder": f"Pillow {pillow_version}", "control_jpeg_quality": 95,
                "transformed_jpeg_quality": protocol["transform"].get("quality", 95),
                "subsampling": 0, "optimize": False, "progressive": False,
                "source_metadata_copied": False,
                "resolution_resampling": "LANCZOS downsample then restore original dimensions",
                "matched_control_scope": "Both variants pass through the same JPEG encoder once after source decode.",
            },
            "cohorts": {variant: {
                "manifest": names[variant], "manifest_sha256": manifest_hashes[variant],
                "image_root": ".", "audit": audits[variant],
            } for variant in ("control", "transformed")},
            "progress": progress,
            "inference_executed": False, "jobs_submitted": False,
            "claim_scope": "Paired image preparation only; no causal, clinical or model-performance claim.",
        }
        _write_new(destination / "run-manifest.json", _json_bytes(result))
        return result
    except Exception as error:
        # No source strings or exception text enter persistent/public failure logs.
        failed = {
            "schema_version": "challenge-run-0.1.0", "status": "failed",
            "error": "Challenge preparation failed; partial artifacts are not a completed cohort.",
            "progress": progress, "inference_executed": False, "jobs_submitted": False,
        }
        try:
            _write_new(destination / "run-manifest.json", _json_bytes(failed))
        except (OSError, RuntimeError, ValueError):
            pass
        if isinstance(error, (ChallengeError, CohortManifestError)):
            raise ChallengeError(str(error)) from None
        raise ChallengeError("Challenge preparation failed; consult its sanitized run manifest.") from None
