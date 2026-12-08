"""Stage verified author source and reconstruct the local-default BERT tokenizer."""
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import subprocess
import sys

from cxr_auditbench.adapters import cxr_clip,medclip

root=Path(sys.argv[1])
def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()
def fetch(module, repository, name):
    staging=root/name
    def transfer(item):
        relative,expected=item
        path=staging/relative
        path.parent.mkdir(parents=True,exist_ok=True)
        if path.is_file() and sha(path)==expected:
            return
        url=f"https://raw.githubusercontent.com/{repository}/{module.SOURCE_COMMIT}/{relative}"
        subprocess.run(["curl.exe","-fLsS","--retry","1","--max-time","35","-o",str(path),url],check=True)
        if sha(path)!=expected:
            raise ValueError(f"Exact upstream blob differs: {relative}")
    with ThreadPoolExecutor(max_workers=3) as callers:
        list(callers.map(transfer,module.SOURCE_HASHES.items()))
fetch(medclip,"RyanWangZf/MedCLIP","medclip-source")
fetch(cxr_clip,"Soombit-ai/cxr-clip","cxrclip-source")
print("Pinned source blobs verified.")
