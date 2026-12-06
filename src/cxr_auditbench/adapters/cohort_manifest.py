"""Load bounded, fingerprinted prepared cohorts without exporting source identifiers."""

from __future__ import annotations

from collections import Counter
import hashlib
import json
from pathlib import Path
import re
from typing import Sequence

from PIL import __version__ as pillow_version

from .image_audit import ImageAuditError, audit_image


MAX_MANIFEST_BYTES = 32 * 1024 * 1024
MAX_MANIFEST_ROWS = 100_000
SHA256 = re.compile(r"^[0-9a-fA-F]{64}$")
PSEUDONYM = re.compile(r"^[0-9a-f]{64}$")
REQUIRED_FIELDS = {
    "case_id", "study_id", "patient_group_id", "relative_path", "image_sha256",
    "view", "reference_labels",
}
OPTIONAL_FIELDS = {"boxes", "image_format", "source_image_sha256", "selection_rule_sha256", "view_detail"}


class CohortManifestError(ValueError):
    """An input failure whose message contains no paths or supplied identifiers."""


def _unique_pairs(pairs: list[tuple]) -> dict:
    result = {}
    for key, value in pairs:
        if key in result:
            raise CohortManifestError("Duplicate JSON keys are not accepted.")
        result[key] = value
    return result


def _reject_constant(value: str) -> None:
    raise CohortManifestError("Nonfinite JSON values are not accepted.")


def _labels(labels: Sequence[str]) -> list[str]:
    if isinstance(labels, (str, bytes)) or not isinstance(labels, Sequence):
        raise CohortManifestError("Declare an ordered sequence of reference labels.")
    result = list(labels)
    if (
        not result or len(result) > 1000
        or any(not isinstance(label, str) or not label.strip() or len(label) > 200
               or any(ord(char) < 32 for char in label) for label in result)
        or len(set(result)) != len(result)
    ):
        raise CohortManifestError("Reference labels must be unique nonempty strings.")
    return result


def _relative_parts(value: object) -> tuple[str, ...]:
    if (
        not isinstance(value, str) or not value or len(value) > 4096
        or value.startswith("/") or "\\" in value or ":" in value
        or any(ord(char) < 32 or ord(char) == 127 for char in value)
        or any(part in ("", ".", "..") for part in value.split("/"))
    ):
        raise CohortManifestError("Expected a safe relative POSIX image path.")
    return tuple(value.split("/"))


def _read_manifest(manifest_path: Path, expected_manifest_sha256: str, unit: str = "study") -> tuple[list[dict], str]:
    """Parse JSONL once; retained rows are internal and never an audit payload."""
    if not isinstance(expected_manifest_sha256, str) or not SHA256.fullmatch(expected_manifest_sha256):
        raise CohortManifestError("A fixed manifest SHA-256 is required.")
    try:
        with Path(manifest_path).open("rb") as stream:
            payload = stream.read(MAX_MANIFEST_BYTES + 1)
    except (OSError, RuntimeError, ValueError):
        raise CohortManifestError("Unable to read the prepared cohort manifest.") from None
    if len(payload) > MAX_MANIFEST_BYTES:
        raise CohortManifestError("Manifest exceeds the supported 32 MiB limit.")
    digest = hashlib.sha256(payload).hexdigest()
    if digest != expected_manifest_sha256.lower():
        raise CohortManifestError("Manifest SHA-256 does not match its frozen fingerprint.")
    try:
        text = payload.decode("utf-8")
    except UnicodeError:
        raise CohortManifestError("Manifest must use UTF-8 encoding.") from None
    rows = []
    for line in text.splitlines():
        if not line.strip():
            raise CohortManifestError("Blank JSONL records are not accepted.")
        if len(rows) >= MAX_MANIFEST_ROWS:
            raise CohortManifestError("Manifest exceeds the supported record limit.")
        try:
            row = json.loads(line, object_pairs_hook=_unique_pairs, parse_constant=_reject_constant)
        except CohortManifestError:
            raise
        except (ValueError, TypeError, RecursionError):
            raise CohortManifestError("Manifest contains an invalid JSON record.") from None
        required = REQUIRED_FIELDS if unit == "study" else REQUIRED_FIELDS - {"study_id"}
        if not isinstance(row, dict) or not required.issubset(row) or set(row) - required - OPTIONAL_FIELDS:
            raise CohortManifestError("Manifest record fields do not match the prepared-cohort contract.")
        rows.append(row)
    if not rows:
        raise CohortManifestError("Manifest contains no cohort records.")
    return rows, digest


def _boxes(value: object, width: int, height: int) -> list[list[int]]:
    if not isinstance(value, list) or not value or len(value) > 1000:
        raise CohortManifestError("Boxes must be a nonempty bounded list of pixel rectangles.")
    result = []
    for box in value:
        if not isinstance(box, list) or len(box) != 4 or any(type(item) is not int for item in box):
            raise CohortManifestError("Each box requires four integer pixel coordinates.")
        x0, y0, x1, y1 = box
        if not (0 <= x0 < x1 <= width and 0 <= y0 < y1 <= height):
            raise CohortManifestError("Boxes must be nonempty and within the decoded image dimensions.")
        if box in result:
            raise CohortManifestError("Duplicate boxes are not accepted.")
        result.append(list(box))
    return result


def load_prepared_cohort(
    manifest_path: Path,
    image_root: Path,
    *,
    expected_manifest_sha256: str,
    labels: Sequence[str],
    expected_studies: int | None = None,
    unit: str = "study",
    expected_selection_rule_sha256: str | None = None,
) -> tuple[list[dict], dict]:
    """Verify declared JPEG/16-bit PNG inputs and return cases plus aggregate audit.

    Pseudonyms must be lowercase 64-character HMAC-shaped hex strings. Their
    cryptographic origin cannot be established without the custodian's secret.
    ``source_image_sha256`` is a provenance declaration from the cohort builder;
    this loader checks the derived model-input bytes, not the separate source
    image bytes. Paths and pseudonyms are internal and never public logs.
    """
    if unit not in ("image", "study") or (unit == "image" and expected_studies is not None):
        raise CohortManifestError("Invalid cohort observation unit or study count.")
    ordered_labels = _labels(labels)
    if expected_selection_rule_sha256 is not None and (
        not isinstance(expected_selection_rule_sha256, str)
        or not SHA256.fullmatch(expected_selection_rule_sha256)
    ):
        raise CohortManifestError("A valid frozen selection-rule SHA-256 is required.")
    if expected_studies is not None and (type(expected_studies) is not int or expected_studies <= 0):
        raise CohortManifestError("Expected study count must be a positive integer.")
    rows, manifest_sha256 = _read_manifest(manifest_path, expected_manifest_sha256, unit)
    try:
        anchor = Path(image_root).resolve(strict=True)
        if not anchor.is_dir():
            raise CohortManifestError("Image root must be an existing directory.")
    except (OSError, RuntimeError, ValueError):
        raise CohortManifestError("Unable to resolve the image root.") from None
    case_ids, paths, resolved_paths, identities, encoded, decoded, source_images = (set() for _ in range(7))
    patients, studies = set(), {}
    inventory, cases = [], []
    selection_rule_hashes = set()
    modes, resolutions, views, image_formats, view_details = Counter(), Counter(), Counter(), Counter(), Counter()
    for row in rows:
        identity_fields = ("case_id", "study_id", "patient_group_id") if unit == "study" else ("case_id", "patient_group_id")
        if any(not isinstance(row[key], str) or not PSEUDONYM.fullmatch(row[key])
               for key in identity_fields):
            raise CohortManifestError("Case, study and patient identifiers require canonical HMAC-shaped hex strings.")
        if row["case_id"] in case_ids:
            raise CohortManifestError("Duplicate case identifiers are not accepted.")
        case_ids.add(row["case_id"])
        parts = _relative_parts(row["relative_path"])
        relative = "/".join(parts)
        image_format = row.get("image_format", "jpeg")
        if image_format not in ("jpeg", "png8_grayscale", "png16_grayscale"):
            raise CohortManifestError("Image format must be explicitly supported by the image audit contract.")
        expected_suffix = ".png" if image_format in ("png8_grayscale", "png16_grayscale") else None
        if expected_suffix and not relative.lower().endswith(expected_suffix):
            raise CohortManifestError("Declared PNG images must use a .png path suffix.")
        if relative in paths:
            raise CohortManifestError("Duplicate image selections are not accepted.")
        paths.add(relative)
        if not isinstance(row["image_sha256"], str) or not SHA256.fullmatch(row["image_sha256"]):
            raise CohortManifestError("Each image requires its encoded SHA-256 fingerprint.")
        source_image_sha256 = row.get("source_image_sha256", row["image_sha256"])
        if not isinstance(source_image_sha256, str) or not SHA256.fullmatch(source_image_sha256):
            raise CohortManifestError("Each model input requires its original-source image fingerprint.")
        if source_image_sha256.lower() in source_images:
            raise CohortManifestError("Duplicate original-source images are not accepted.")
        selection_rule_sha256 = row.get("selection_rule_sha256")
        if expected_selection_rule_sha256 is not None and (
            not isinstance(selection_rule_sha256, str)
            or not SHA256.fullmatch(selection_rule_sha256)
            or selection_rule_sha256.lower() != expected_selection_rule_sha256.lower()
        ):
            raise CohortManifestError("A cohort row does not match the frozen selection-rule fingerprint.")
        if selection_rule_sha256 is not None:
            if not isinstance(selection_rule_sha256, str) or not SHA256.fullmatch(selection_rule_sha256):
                raise CohortManifestError("A selection-rule fingerprint is invalid.")
            selection_rule_hashes.add(selection_rule_sha256.lower())
        if row["view"] not in ("frontal", "lateral"):
            raise CohortManifestError("Each image requires a frontal or lateral view.")
        view_detail = row.get("view_detail")
        if view_detail is not None and (
            not isinstance(view_detail, str) or not view_detail.strip() or len(view_detail) > 100
            or any(ord(char) < 32 or ord(char) == 127 for char in view_detail)
        ):
            raise CohortManifestError("Detailed view metadata must be a bounded, nonempty string.")
        references = row["reference_labels"]
        if (
            not isinstance(references, dict) or not set(ordered_labels).issubset(references)
            or any(not isinstance(key, str) or not key.strip() or len(key) > 200
                   or any(ord(char) < 32 for char in key) for key in references)
            or any(type(value) is not int or value not in (0, 1) for value in references.values())
        ):
            raise CohortManifestError("Reference labels must contain binary integers for every requested label.")
        if unit == "study":
            study_contract = (row["patient_group_id"], references)
            if row["study_id"] in studies and studies[row["study_id"]] != study_contract:
                raise CohortManifestError("A study has conflicting patient membership or reference labels.")
            studies[row["study_id"]] = study_contract
        patients.add(row["patient_group_id"])
        try:
            image = anchor.joinpath(*parts).resolve(strict=True)
            if not image.is_relative_to(anchor) or not image.is_file():
                raise CohortManifestError("Selected image is missing or escapes its image root.")
            identity = image.stat()
            object_id = (identity.st_dev, identity.st_ino)
            if not identity.st_ino or image in resolved_paths or object_id in identities:
                raise CohortManifestError("Multiple selections resolve to the same filesystem object.")
            resolved_paths.add(image)
            identities.add(object_id)
            metadata = audit_image(image, image_format)
        except CohortManifestError:
            raise
        except ImageAuditError as error:
            raise CohortManifestError(str(error)) from None
        except (OSError, RuntimeError, ValueError):
            raise CohortManifestError("Unable to resolve or read a selected image safely.") from None
        if metadata["encoded_sha256"] != row["image_sha256"].lower():
            raise CohortManifestError("Selected image SHA-256 does not match its manifest fingerprint.")
        if metadata["encoded_sha256"] in encoded or metadata["decoded_sha256"] in decoded:
            raise CohortManifestError("Duplicate encoded images or unchanged decoded pixels are not accepted.")
        encoded.add(metadata["encoded_sha256"])
        decoded.add(metadata["decoded_sha256"])
        source_images.add(source_image_sha256.lower())
        case = {
            "path": image, "relative": relative, "patient": row["patient_group_id"],
            "study": row.get("study_id"), "references": [references[label] for label in ordered_labels],
            "image_sha256": metadata["encoded_sha256"], "view": row["view"], "case_id": row["case_id"],
            "source_image_sha256": source_image_sha256.lower(),
            "image_format": image_format,
            "view_detail": view_detail,
            # Internal source references are retained for manifest-preserving transformations.
            "reference_labels": dict(references),
        }
        if "boxes" in row:
            case["boxes"] = _boxes(row["boxes"], metadata["width"], metadata["height"])
        cases.append(case)
        inventory.append([relative, metadata["encoded_sha256"], metadata["decoded_sha256"]])
        modes[metadata["mode"]] += 1
        resolutions[f"{metadata['width']}x{metadata['height']}"] += 1
        views[row["view"]] += 1
        image_formats[image_format] += 1
        if view_detail is not None:
            view_details[view_detail] += 1
    if expected_studies is not None and len(studies) != expected_studies:
        raise CohortManifestError("Observed study count does not match the frozen expectation.")
    if len(selection_rule_hashes) > 1:
        raise CohortManifestError("The cohort manifest mixes selection-rule fingerprints.")
    # Bind the original cohort independently of model-specific derived input
    # names, paths, and pixel encodings. The source image hash, pseudonymous
    # patient/study keys, and reference labels are the cross-model identity.
    source_inventory = sorted(
        [case["source_image_sha256"], case["patient"], case["study"], case["references"], case["view"], case["view_detail"]]
        for case in cases
    )
    audit = {
        "adapter": "prepared-cohort-jsonl", "adapter_version": "0.1.0",
        "manifest_sha256": manifest_sha256, "reference_fingerprint_matched": True,
        "selection_rule_sha256": next(iter(selection_rule_hashes), None),
        "n_source_rows": len(cases), "n_images": len(cases), "n_studies": len(studies) if unit == "study" else None,
        "n_patients": len(patients), "images_checked": True, "file_identity_checked": True,
        "image_decode_checked": True, "views": dict(views), "view_details": dict(view_details),
        "image_formats": dict(image_formats),
        "pseudonym_validation": "format_only_custodian_responsible_for_HMAC_origin",
        "image_audit": {
            "decoded_images": len(cases), "modes": dict(modes), "resolutions": dict(resolutions),
            "duplicate_encoded_images": 0, "duplicate_decoded_images": 0,
            "inventory_sha256": hashlib.sha256(json.dumps(
                sorted(inventory), separators=(",", ":"), ensure_ascii=True,
            ).encode()).hexdigest(),
            "decoder": f"Pillow {pillow_version}",
            "pixel_hash_scope": "JSON dimensions/mode, NUL, unchanged decoded pixel bytes",
        },
        "source_image_inventory_sha256": hashlib.sha256(json.dumps(
            source_inventory, separators=(",", ":"), ensure_ascii=True,
        ).encode()).hexdigest(),
        "source_image_hash_scope": "declared_by_cohort_builder; source_image_sha256 is not recalculated from a separate source image here",
        "claim_scope": "Cohort integrity only; no clinical validity, performance or externality claim.",
    }
    return cases, audit
