"""Content-addressed publication of opaque engineering artifacts.

Callers select an authorized private filesystem. Existing entries are verified
before reuse. A partial temporary file cannot be mistaken for a committed entry.
"""
from hashlib import sha256
from math import isfinite
import os
from pathlib import Path
from tempfile import NamedTemporaryFile

from .reproducibility import SHA256, compare_engineering_runs


def _hex(value):
    return isinstance(value, str) and SHA256.fullmatch(value) is not None


def _published_path(directory, identity, expected_content):
    root = Path(directory)
    if not root.is_dir() or root.is_symlink() or not _hex(identity) or not _hex(expected_content):
        raise ValueError("Require a real authorized cache directory and frozen SHA-256 identities.")
    key = sha256(f"cxr-audit-cache-v1:{identity}:{expected_content}".encode("ascii")).hexdigest()
    return root / key


def _verified(path, expected_content):
    if path.is_symlink() or not path.is_file():
        raise ValueError("Cache entry is unavailable or invalid.")
    with path.open("rb") as handle:
        from hashlib import file_digest
        if file_digest(handle, "sha256").hexdigest() != expected_content:
            raise ValueError("Existing cache bytes differ from the registered digest.")
    return path


def cache_artifact(directory, identity, expected_content, payload):
    """Atomically publish content on a filesystem supporting hard link creation."""
    final = _published_path(directory, identity, expected_content)
    if not isinstance(payload, bytes) or sha256(payload).hexdigest() != expected_content:
        raise ValueError("Payload does not match the registered SHA-256.")
    if final.exists() or final.is_symlink():
        return _verified(final, expected_content)
    staged = None
    try:
        with NamedTemporaryFile(prefix=".incomplete-", dir=final.parent, delete=False) as stream:
            staged = Path(stream.name)
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
        try:
            os.link(staged, final)
        except FileExistsError:
            pass
        return _verified(final, expected_content)
    finally:
        if staged is not None:
            staged.unlink(missing_ok=True)


def verify_prediction_replay(runs, *, expected_reference_sha256, tolerable_absolute_drift):
    """Validate the exact reference manifest and at least three controlled repeats."""
    if not _hex(expected_reference_sha256):
        raise ValueError("Reference manifest identity must be frozen independently.")
    if (type(tolerable_absolute_drift) not in (int, float)
            or not isfinite(tolerable_absolute_drift) or tolerable_absolute_drift < 0):
        raise ValueError("A finite nonnegative replay tolerance is required.")
    if len(runs) < 4:
        raise ValueError("A reference and at least three controlled repeats are required.")
    result = compare_engineering_runs(runs)
    if result["runtime_manifest"][0]["manifest_sha256"] != expected_reference_sha256:
        raise ValueError("Replay does not match the frozen reference manifest.")
    return dict(result, replay_tolerance=tolerable_absolute_drift,
                replay_within_tolerance=result["aggregate"]["max_absolute_drift"] <= tolerable_absolute_drift)
