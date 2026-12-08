"""Fetch small, hash-pinned official source assets needed by the local adapter."""

from __future__ import annotations

import argparse
import hashlib
from pathlib import Path
import urllib.error
import urllib.request

from cxr_auditbench.adapters.chexzero import (
    ENSEMBLE_AGGREGATION_SOURCE_SHA256, SOURCE_COMMIT, SOURCE_HASHES,
)


ASSETS = dict(SOURCE_HASHES, **{
    "zero_shot.py": ENSEMBLE_AGGREGATION_SOURCE_SHA256,
    "LICENSE": "df79d7fddeb1395599f38d5f0f4448e9ff9f43aa87c046988f9aef40fdf47cc1",
    "NOTICE.md": "a875dbff136eba3e6c35ead19e2fb074b55e01488523be58b94da4e9570ab866",
})


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--directory", type=Path, default=Path("checkpoints/chexzero-source/pinned"))
    args = parser.parse_args()
    args.directory.mkdir(parents=True, exist_ok=True)
    for name, expected in ASSETS.items():
        path = args.directory / name
        if path.is_symlink():
            raise SystemExit("Refusing to use a symlink as a source asset.")
        if path.exists():
            if hashlib.sha256(path.read_bytes()).hexdigest() != expected:
                raise SystemExit("An existing source asset has a different fingerprint; it was preserved.")
            continue
        url = f"https://raw.githubusercontent.com/rajpurkarlab/CheXzero/{SOURCE_COMMIT}/{name}"
        try:
            with urllib.request.urlopen(url, timeout=60) as response:
                payload = response.read(8 * 1024 * 1024 + 1)
        except (OSError, urllib.error.URLError):
            raise SystemExit("Unable to retrieve an official source asset; retry later.") from None
        if len(payload) > 8 * 1024 * 1024 or hashlib.sha256(payload).hexdigest() != expected:
            raise SystemExit("The retrieved source asset does not match its frozen fingerprint.")
        with path.open("xb") as stream:
            stream.write(payload)
    print(f"Verified {len(ASSETS)} official source assets at commit {SOURCE_COMMIT}.")
    print("No model weights or clinical data were downloaded.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
