"""Inspect original CheXpert CSVs and optionally decode JPEGs without identifiers.

The adapter preserves uncertain and unmentioned states, fingerprints unchanged
pixels when requested and does not infer reference quality from headers.
"""

from __future__ import annotations

from collections import Counter
import csv
import hashlib
import io
import json
from pathlib import Path, PurePosixPath
import re


LABELS = (
    "No Finding", "Enlarged Cardiomediastinum", "Cardiomegaly", "Lung Opacity",
    "Lung Lesion", "Edema", "Consolidation", "Pneumonia", "Atelectasis",
    "Pneumothorax", "Pleural Effusion", "Pleural Other", "Fracture",
    "Support Devices",
)
LABEL_STATES = ("positive", "negative", "uncertain", "unmentioned")
MAX_CSV_BYTES = 128 * 1024 * 1024
RELEASE_FOLDERS = {"CheXpert-v1.0", "CheXpert-v1.0-small"}
IMAGE_NAME = re.compile(r"^view[0-9]+_(frontal|lateral)\.jpg$")
PATIENT = re.compile(r"^patient[0-9]+$")
STUDY = re.compile(r"^study[0-9]+$")
SHA256 = re.compile(r"^[a-fA-F0-9]{64}$")


class CheXpertError(ValueError):
    """An invalid input, with a message safe for aggregate logs."""


def _error(message: str, row: int | None = None) -> CheXpertError:
    return CheXpertError(f"Row {row}: {message}" if row is not None else message)


def _safe_parts(value: str, row: int | None = None) -> tuple[str, ...]:
    if (
        not value or value.startswith("/") or "\\" in value or "\0" in value
        or ":" in value or any(part in ("", ".", "..") for part in value.split("/"))
    ):
        raise _error("Expected a safe relative POSIX path.", row)
    return PurePosixPath(value).parts


def _case_path(
    value: str, split: str, prefix: tuple[str, ...] | None, row: int
) -> tuple[PurePosixPath, tuple[str, str], str]:
    parts = _safe_parts(value, row)
    if prefix is not None:
        if parts[:len(prefix)] != prefix:
            raise _error("The row does not start with the explicitly configured path prefix.", row)
        parts = parts[len(prefix):]
    content = parts[1:] if parts and parts[0] in RELEASE_FOLDERS else parts
    count = 3 if split == "test" else 4
    if len(content) != count or content[0] != split:
        raise _error("Path hierarchy does not match the declared original split.", row)
    if not PATIENT.fullmatch(content[1]) or not STUDY.fullmatch(content[2]):
        raise _error("Expected the original patient/study hierarchy.", row)
    patient_study = (content[1], content[2])
    if split == "test":
        return PurePosixPath(*parts) / "view1_frontal.jpg", patient_study, "frontal"
    match = IMAGE_NAME.fullmatch(content[3])
    if match is None:
        raise _error("Expected an original view-number JPEG filename.", row)
    return PurePosixPath(*parts), patient_study, match.group(1)


def _label_state(value: str, split: str, row: int) -> str:
    normalized = value.strip()
    states = {
        "1": "positive", "1.0": "positive",
        "0": "negative", "0.0": "negative",
        "-1": "uncertain", "-1.0": "uncertain", "": "unmentioned",
    }
    if normalized not in states:
        raise _error("Unsupported reference-label value.", row)
    state = states[normalized]
    if split == "test" and state not in ("positive", "negative"):
        raise _error("The documented original test reference requires binary labels.", row)
    return state


def inspect_chexpert(
    csv_path: Path,
    image_root: Path,
    split: str,
    *,
    path_prefix: str | None = None,
    check_images: bool = False,
    decode_images: bool = False,
    expected_studies: int | None = None,
    expected_csv_sha256: str | None = None,
) -> dict:
    """Return aggregate cohort metadata, keeping image/study counts distinct.

    image_root anchors CSV paths. path_prefix is removed only when explicitly
    supplied and exactly matched. Test rows are joined by Study directory, with
    one explicit view1_frontal.jpg per study, never by ordinal CSV/image alignment.
    """
    if split not in ("train", "valid", "test"):
        raise _error("Declare train, valid or test explicitly.")
    if type(check_images) is not bool:
        raise _error("Image-presence checking must be explicitly enabled or disabled.")
    if type(decode_images) is not bool:
        raise _error("Image decoding must be explicitly enabled or disabled.")
    if decode_images:
        check_images = True
        from PIL import __version__ as pillow_version
        from .image_audit import ImageAuditError, audit_jpeg
    if expected_studies is not None and (
        type(expected_studies) is not int or expected_studies <= 0
    ):
        raise _error("Expected study count must be a positive integer.")
    if expected_csv_sha256 is not None and not SHA256.fullmatch(expected_csv_sha256):
        raise _error("Expected CSV SHA-256 must have 64 hexadecimal characters.")
    prefix = _safe_parts(path_prefix) if path_prefix is not None else None
    try:
        anchor = Path(image_root).resolve()
        if not anchor.is_dir():
            raise _error("Image root must be an existing directory.")
        with Path(csv_path).open("rb") as stream:
            snapshot = stream.read(MAX_CSV_BYTES + 1)
    except (OSError, RuntimeError):
        raise _error("Unable to read the label CSV or image root.") from None
    if len(snapshot) > MAX_CSV_BYTES:
        raise _error("CSV exceeds the supported 128 MiB inspection limit.")
    csv_sha256 = hashlib.sha256(snapshot).hexdigest()
    if expected_csv_sha256 and csv_sha256 != expected_csv_sha256.lower():
        raise _error("CSV SHA-256 does not match the supplied reference fingerprint.")
    try:
        text = snapshot.decode("utf-8-sig")
    except UnicodeError:
        raise _error("Label CSV must use UTF-8 encoding.") from None
    reader = csv.DictReader(io.StringIO(text, newline=""), strict=True)
    path_column = "Study" if split == "test" else "Path"
    metadata_columns = set() if split == "test" else {"Frontal/Lateral", "AP/PA"}
    try:
        headers = reader.fieldnames
        if (
            headers is None or len(headers) != len(set(headers))
            or not set(LABELS).union({path_column}, metadata_columns).issubset(headers)
            or ("Path" in headers if split == "test" else "Study" in headers)
        ):
            raise _error("CSV header is missing required columns or has duplicate/ambiguous keys.")
        studies: dict[tuple[str, str], tuple[str, ...]] = {}
        patients = set()
        image_paths = set()
        resolved_paths = set()
        file_identities = set()
        image_inventory = []
        image_modes: Counter = Counter()
        image_resolutions: Counter = Counter()
        encoded_hashes: Counter = Counter()
        decoded_hashes: Counter = Counter()
        source_layout = None
        label_counts = {label: Counter({state: 0 for state in LABEL_STATES}) for label in LABELS}
        views: Counter = Counter({"frontal": 0, "lateral": 0, "unknown": 0})
        projections: Counter = Counter({"AP": 0, "PA": 0, "unknown": 0})
        row_count = 0
        for row_number, row in enumerate(reader, 2):
            if None in row or any(value is None for value in row.values()):
                raise _error("CSV row has the wrong number of columns.", row_number)
            raw_parts = _safe_parts(row[path_column], row_number)
            layout = raw_parts[0] if raw_parts[0] in RELEASE_FOLDERS else "split-relative"
            if source_layout is not None and layout != source_layout:
                raise _error("CSV mixes different release folders or path layouts.", row_number)
            source_layout = layout
            relative, study, view = _case_path(row[path_column], split, prefix, row_number)
            if relative in image_paths:
                raise _error("Duplicate image or study selection.", row_number)
            image_paths.add(relative)
            try:
                image = anchor.joinpath(*relative.parts).resolve()
                if not image.is_relative_to(anchor):
                    raise _error("Image selection escapes the configured image root.", row_number)
                if image in resolved_paths:
                    raise _error("Multiple selections resolve to the same image file.", row_number)
                resolved_paths.add(image)
                if check_images and not image.is_file():
                    raise _error("Selected JPEG file is missing.", row_number)
                if check_images:
                    metadata = image.stat()
                    identity = (metadata.st_dev, metadata.st_ino)
                    if not metadata.st_ino:
                        raise _error("Filesystem identity is unavailable for duplicate checking.", row_number)
                    if identity in file_identities:
                        raise _error("Multiple selections refer to the same filesystem object.", row_number)
                    file_identities.add(identity)
            except (OSError, RuntimeError):
                raise _error("Unable to resolve the selected image safely.", row_number) from None
            if decode_images:
                try:
                    metadata = audit_jpeg(image)
                except ImageAuditError as error:
                    raise _error(str(error), row_number) from None
                image_inventory.append([
                    relative.as_posix(), metadata["encoded_sha256"], metadata["decoded_sha256"],
                ])
                image_modes[metadata["mode"]] += 1
                image_resolutions[f"{metadata['width']}x{metadata['height']}"] += 1
                encoded_hashes[metadata["encoded_sha256"]] += 1
                decoded_hashes[metadata["decoded_sha256"]] += 1
            if split != "test":
                declared_view = row["Frontal/Lateral"].strip().lower()
                if declared_view not in ("frontal", "lateral") or declared_view != view:
                    raise _error("View metadata is unknown or disagrees with the image filename.", row_number)
                projection = row["AP/PA"].strip().upper()
                if projection not in ("", "AP", "PA") or (view == "lateral" and projection):
                    raise _error("Projection metadata is invalid for the selected view.", row_number)
                if view == "frontal":
                    projections[projection or "unknown"] += 1
            else:
                projections["unknown"] += 1
            states = tuple(_label_state(row[label], split, row_number) for label in LABELS)
            if study in studies:
                if studies[study] != states:
                    raise _error("Images in the same study have conflicting reference labels.", row_number)
            else:
                studies[study] = states
                for label, state in zip(LABELS, states):
                    label_counts[label][state] += 1
            patients.add(study[0])
            views[view] += 1
            row_count += 1
    except csv.Error:
        raise _error("CSV quoting or field encoding is malformed.") from None
    if not row_count:
        raise _error("CSV contains no cohort records.")
    if expected_studies is not None and len(studies) != expected_studies:
        raise _error("Observed study count does not match the explicitly expected count.")
    return {
        "adapter": "chexpert-original-csv",
        "adapter_version": "0.2.0",
        "dataset_id": "chexpert",
        "split": split,
        "source_row_unit": "study" if split == "test" else "image",
        "image_selection": "view1_frontal.jpg_per_study" if split == "test" else "all_csv_images",
        "label_csv_sha256": csv_sha256,
        "reference_fingerprint_matched": expected_csv_sha256 is not None,
        "n_source_rows": row_count,
        "n_images": len(image_paths),
        "image_count_interpretation": "selected_paths_not_confirmed_image_content",
        "n_studies": len(studies),
        "n_patients": len(patients),
        "label_counts_unit": "study",
        "label_counts": {label: dict(counts) for label, counts in label_counts.items()},
        "views": dict(views),
        "frontal_projection_counts": dict(projections),
        "images_checked": check_images,
        "image_files_present": len(image_paths) if check_images else None,
        "file_identity_checked": check_images,
        "image_decode_checked": decode_images,
        "image_audit": {
            "decoded_images": len(image_inventory),
            "modes": dict(image_modes),
            "resolutions": dict(image_resolutions),
            "duplicate_encoded_images": sum(n - 1 for n in encoded_hashes.values()),
            "duplicate_decoded_images": sum(n - 1 for n in decoded_hashes.values()),
            "inventory_sha256": hashlib.sha256(json.dumps(
                sorted(image_inventory), separators=(",", ":"), ensure_ascii=True,
            ).encode()).hexdigest(),
            "decoder": f"Pillow {pillow_version}",
            "pixel_hash_scope": "JSON dimensions/mode, NUL, unchanged decoded pixel bytes",
        } if decode_images else None,
        "claim_scope": "Dataset inspection only; no performance, calibration or externality claim.",
    }
