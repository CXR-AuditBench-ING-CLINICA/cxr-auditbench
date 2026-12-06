"""Fetch only ten identified publisher members and validate their exact historical local hashes."""
import csv
from concurrent.futures import ThreadPoolExecutor
from hashlib import file_digest
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

inventory,original,destination=map(Path,sys.argv[1:])
rows=list(csv.DictReader(inventory.open(encoding="utf-8-sig")))
if len(rows)!=10 or len({r["sha256"] for r in rows})!=10:
    raise ValueError("Expected exactly ten recorded publisher members")
destination.mkdir(parents=True,exist_ok=True)
def download(item):
    name=item["name"]
    target=destination/name
    partial=target.with_suffix(".partial")
    def verify(path):
        return path.stat().st_size == int(item["bytes"]) and file_digest(path.open("rb"),"sha256").hexdigest() == item["sha256"]
    if target.exists() and verify(target):
        return item
    if name=="best_64_0.0001_original_16000_0.861.pt":
        shutil.copyfile(original,partial)
    else:
        direct=f"https://drive.usercontent.google.com/download?id={item['drive_file_id']}&export=download&authuser=0&confirm=t"
        subprocess.run(["curl.exe","-fLsS","--retry","1","--max-time","450","-o",str(partial),direct],check=True)
    if not verify(partial):
        raise ValueError(f"Publisher content differs: {name}")
    os.replace(partial,target)
    print(name,item["sha256"],flush=True)
    return item
with ThreadPoolExecutor(max_workers=3) as pool:
    acquired=list(pool.map(download,rows))
(destination/"acquired-source-inventory.json").write_text(json.dumps(acquired,indent=2),encoding="utf-8")
