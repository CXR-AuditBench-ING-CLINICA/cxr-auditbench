"""Pinned inputs for an offline observatory build."""
from hashlib import sha256
import json
from pathlib import Path, PurePosixPath
import re

DIGEST = re.compile(r"[a-f0-9]{64}")

def hash_bytes(data):
    return sha256(data).hexdigest()

class Sources:
    def __init__(self, manifest, roots):
        self.records = {}
        self.contents = {}
        for item in json.loads(manifest.read_bytes()):
            key, name, expected = (item[f] for f in ("id", "name", "sha256"))
            if not re.fullmatch(r"[a-z0-9_]+", key) or key in self.records:
                raise ValueError("Invalid or duplicate source ID.")
            parts = name.split("/")
            if (len(parts) < 2 or parts[0] not in roots or "\\" in name or ":" in name
                    or PurePosixPath(name).is_absolute() or any(p in ("", ".", "..") for p in parts)
                    or not DIGEST.fullmatch(expected)):
                raise ValueError("Unsafe source path or invalid digest.")
            root = roots[parts[0]].resolve(strict=True)
            path = root
            for part in parts[1:]:
                path = path / part
                if path.is_symlink():
                    raise ValueError("Symlink in evidence input.")
            real = path.resolve(strict=True)
            if not real.is_relative_to(root) or not real.is_file():
                raise ValueError("Source is outside its evidence root.")
            data = real.read_bytes()
            if hash_bytes(data) != expected:
                raise ValueError(f"Evidence digest differs for {key}.")
            self.records[key] = {"name": name, "sha256": expected, "bytes": len(data), "ingress_status":"VERIFIED_SOURCE_BYTES", "included_in_exports":False}
            if "procedure_sha256" in item:
                procedure = item["procedure_sha256"]
                if not DIGEST.fullmatch(procedure):
                    raise ValueError("Invalid evidence procedure digest.")
                self.records[key]["procedure_sha256"] = procedure
            self.contents[key] = data

    def json(self, key):
        return json.loads(self.contents[key])
