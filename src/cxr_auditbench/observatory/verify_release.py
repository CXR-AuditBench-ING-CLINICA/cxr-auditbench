"""Verify an offline release against an independently obtained manifest SHA256."""
from argparse import ArgumentParser
import hmac
import json
from pathlib import Path, PurePosixPath
from .sources import DIGEST, hash_bytes

MANIFEST = "SCIENTIFIC_OBSERVATORY_MANIFEST.json"

def verify(directory, trusted):
    if not DIGEST.fullmatch(trusted):
        raise ValueError("A trusted manifest SHA256 is required.")
    base=directory.resolve(strict=True)
    raw=(base/MANIFEST).read_bytes()
    if not hmac.compare_digest(hash_bytes(raw),trusted):
        raise ValueError("Release manifest differs from the independently trusted SHA256.")
    data=json.loads(raw)
    release = data.get("release")
    if data.get("schema") != "cxr-observatory-manifest-1" or release not in ("v0.1.0-rc.1", "v0.1.0-evidence.2", "v0.1.0-evidence.3"):
        raise ValueError("Unrecognized release manifest.")
    if release in ("v0.1.0-evidence.2", "v0.1.0-evidence.3") and (
        data.get("base_release") != "v0.1.0-rc.1"
        or not DIGEST.fullmatch(data.get("validation_source_manifest_sha256", ""))
    ):
        raise ValueError("Unrecognized evidence edition provenance.")
    listed=data["files"]
    for name,digest in listed.items():
        if (not DIGEST.fullmatch(digest) or PurePosixPath(name).is_absolute() or "\\" in name or ":" in name
                or any(p in (".","..","") for p in name.split("/"))):
            raise ValueError("Unsafe path or invalid file digest.")
        path=base
        for part in name.split("/"):
            path=path/part
            if path.is_symlink():
                raise ValueError("Release contains a symlink.")
        if not path.resolve(strict=True).is_relative_to(base) or not path.is_file():
            raise ValueError("Listed file is not inside the release.")
        if not hmac.compare_digest(hash_bytes(path.read_bytes()),digest):
            raise ValueError(f"File digest differs: {name}")
    found={path.relative_to(base).as_posix() for path in base.rglob("*") if path.is_file() or path.is_symlink()}
    if found!=set(listed)|{MANIFEST}:
        raise ValueError("Release contains unlisted files.")
    return len(listed)

if __name__=="__main__":
    p=ArgumentParser(description=__doc__)
    p.add_argument("directory",type=Path)
    p.add_argument("trusted_manifest_sha256")
    a=p.parse_args()
    print(f"Verified {verify(a.directory,a.trusted_manifest_sha256)} files against the trusted manifest.")
