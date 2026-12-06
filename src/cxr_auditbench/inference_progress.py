"""Atomic, identity-bound checkpoints for the Linux engineering runner."""
import hashlib
import json
import os
from pathlib import Path
import stat
from tempfile import NamedTemporaryFile


MAX_BATCH_BYTES = 16 * 1024 * 1024


def _encode(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def progress_identity(contract):
    return hashlib.sha256(_encode(contract)).hexdigest()


class PredictionProgress:
    """Reuse immutable batches from a private durable engineering directory."""

    def __init__(self, directory, identity):
        root = Path(directory)
        root.mkdir(mode=0o700, exist_ok=True)
        self._validate_directory(root)
        self.path = root / identity
        self.path.mkdir(mode=0o700, exist_ok=True)
        self._validate_directory(self.path)

    @staticmethod
    def _validate_directory(path):
        info = path.lstat()
        if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077:
            raise ValueError("Progress requires a private directory owned by the execution account.")

    def _batch(self, offset, input_identity):
        return self.path / f"{offset:09d}-{input_identity}.json"

    def load(self, offset, input_identity):
        path = self._batch(offset, input_identity)
        try:
            fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        except FileNotFoundError:
            return None
        with os.fdopen(fd, "rb") as stream:
            if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
                raise ValueError("Invalid progress record type.")
            raw = stream.read(MAX_BATCH_BYTES + 1)
        if len(raw) > MAX_BATCH_BYTES:
            raise ValueError("Progress record exceeds its supported size.")
        envelope = json.loads(raw)
        if set(envelope) != {"scores", "sha256"} or progress_identity(envelope["scores"]) != envelope["sha256"]:
            raise ValueError("Progress record failed integrity validation.")
        return envelope["scores"]

    def publish(self, offset, input_identity, scores):
        path = self._batch(offset, input_identity)
        data = _encode({"scores": scores, "sha256": progress_identity(scores)})
        if len(data) > MAX_BATCH_BYTES:
            raise ValueError("Progress record exceeds its supported size.")
        temporary = None
        try:
            with NamedTemporaryFile(dir=self.path, prefix=".incomplete-", delete=False) as stream:
                temporary = Path(stream.name)
                stream.write(data)
                stream.flush()
                os.fsync(stream.fileno())
            try:
                os.link(temporary, path)
            except FileExistsError:
                if self.load(offset, input_identity) != scores:
                    raise ValueError("Concurrent computations produced different cached scores.") from None
            fd = os.open(self.path, os.O_RDONLY | os.O_DIRECTORY)
            try:
                os.fsync(fd)
            finally:
                os.close(fd)
        finally:
            if temporary is not None:
                temporary.unlink(missing_ok=True)
