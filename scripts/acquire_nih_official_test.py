"""Stream and fingerprint original NIH Box archives; retain official test PNG8 only."""
from concurrent.futures import ThreadPoolExecutor
from collections import Counter
import csv
from hashlib import sha256
import io
import json
import os
from pathlib import Path, PurePosixPath
import re
import subprocess
import sys
import tarfile
import time

from cxr_auditbench.adapters.image_audit import ImageAuditError, audit_png8

META, TARGET, PROTOCOL = map(Path,sys.argv[1:4])
PLAN=json.loads(PROTOCOL.read_bytes())
TEST=set((META/"test_list.txt").read_text().splitlines())
VALID_TOKENS=set("Atelectasis Cardiomegaly Effusion Infiltration Mass Nodule Pneumonia Pneumothorax Consolidation Edema Emphysema Fibrosis Pleural_Thickening Hernia".split())|{"No Finding"}
with (META/"Data_Entry_2017_v2020.csv").open(newline="",encoding="utf-8-sig") as handle:
    METADATA={}
    for row in csv.DictReader(handle):
        key=row["Image Index"]
        if key in METADATA:
            raise ValueError("Duplicate NIH metadata image")
        METADATA[key]=row
if len(TEST)!=25596 or not TEST.issubset(METADATA):
    raise ValueError("Official test frame did not match")
TARGET.mkdir(parents=True,exist_ok=True)

class Fingerprint(io.RawIOBase):
    def __init__(self,source):
        self.source=source
        self.digest=sha256()
        self.size=0
    def read(self,amount=-1):
        data=self.source.read(amount)
        self.digest.update(data)
        self.size+=len(data)
        return data

def atomic_json(path,value):
    temp=path.with_suffix(path.suffix+".partial")
    temp.write_text(json.dumps(value,indent=2,allow_nan=False)+"\n",encoding="utf8")
    os.replace(temp,path)

def visit(spec,stream,folder,url):
    source=Fingerprint(stream)
    archive_hash=sha256()
    image_inventory=sha256()
    encoded_formats=Counter()
    excludes=Counter()
    test_rows=[]
    names=set()
    png=folder/"images"
    png.mkdir(exist_ok=True)
    with tarfile.open(fileobj=source,mode="r|gz",bufsize=1024*1024) as archive:
        for item in archive:
            name=PurePosixPath(item.name).name
            if not item.isfile() or not re.fullmatch(r"\d{8}_\d{3}\.png",name):
                continue
            if name in names or name not in METADATA:
                raise ValueError("Duplicate or unknown NIH member")
            names.add(name)
            image_inventory.update((name+"\n").encode())
            if name not in TEST:
                excludes["outside_official_test"]+=1
                continue
            meta=METADATA[name]
            row=dict(image_id=name,patient=meta["Patient ID"],view=meta["View Position"],age=meta["Patient Age"],sex=meta["Patient Sex"])
            tokens=set(meta["Finding Labels"].split("|"))
            if not row["patient"] or row["view"] not in ("AP","PA"):
                row["excluded"]="invalid_patient_or_projection"
            elif not tokens or not tokens<=VALID_TOKENS or ("No Finding" in tokens and len(tokens)>1):
                row["excluded"]="unusable_reference"
            else:
                with archive.extractfile(item) as member:
                    content=member.read(2*1024*1024+1)
                if len(content)>2*1024*1024 or len(content)<33 or content[:8]!=b"\x89PNG\r\n\x1a\n":
                    row["excluded"]="invalid_png"
                else:
                    fmt=f"depth{content[24]}-color{content[25]}"
                    row["format"]=fmt
                    row["source_sha256"]=sha256(content).hexdigest()
                    encoded_formats[fmt]+=1
                    if fmt!="depth8-color0":
                        row["excluded"]="unsupported_png_encoding"
                    else:
                        path=png/name
                        path.write_bytes(content)
                        try:
                            info=audit_png8(path)
                        except ImageAuditError:
                            row["excluded"]="strict_png_decode_failed"
                        else:
                            row["decoded_sha256"]=info["decoded_sha256"]
                            row["height"]=info["height"]
                            row["width"]=info["width"]
                            row["references"]={label:int(native in tokens) for label,native in PLAN["labels"].items()}
                        if "excluded" in row:
                            path.unlink()
            if "excluded" in row:
                excludes[row["excluded"]]+=1
            test_rows.append(row)
    while source.read(4*1024*1024):
        pass
    if source.size!=spec["bytes"]:
        raise ValueError(f"Archive {spec['id']} length does not match the publisher: {source.size}")
    manifest=dict(archive=spec["id"],official_file_id=spec["box"],source_url=url,bytes=source.size,
        sha256=source.digest.hexdigest(),all_image_count=len(names),ordered_source_inventory_sha256=image_inventory.hexdigest(),
        test_candidate_count=len(test_rows),eligible_pre_dedup=sum("excluded" not in x for x in test_rows),
        test_png_headers=dict(encoded_formats),exclusions=dict(excludes),test_members=test_rows)
    atomic_json(folder/"manifest.json",manifest)
    return manifest

def acquire(spec):
    code=spec["id"]
    folder=TARGET/("archive-"+code)
    folder.mkdir(exist_ok=True)
    existing=folder/"manifest.json"
    if existing.is_file():
        return json.loads(existing.read_bytes())
    url=("https://nihcc.app.box.com/index.php?rm=box_download_shared_file"
         f"&shared_name=zx7xbtg7oj9ko9ghmgmsm5zd7tnhhscp&file_id=f_{spec['box']}")
    local=META/f"images_{code}.tar.gz"
    if local.is_file():
        with local.open("rb") as stream:
            result=visit(spec,stream,folder,url)
    else:
        failure=None
        for attempt in range(1,4):
            try:
                with subprocess.Popen(["curl.exe" if os.name=="nt" else "curl","-fLsS",
                        "--connect-timeout","35","--speed-limit","32768","--speed-time","150",url],
                        stdout=subprocess.PIPE) as response:
                    try:
                        result=visit(spec,response.stdout,folder,url)
                    finally:
                        response.stdout.close()
                    if response.wait()!=0:
                        raise ValueError("Official archive request returned a nonzero status")
                break
            except (ValueError, OSError, tarfile.TarError, EOFError) as error:
                failure=error
                print(f"archive {code} attempt {attempt}: {error}",flush=True)
                if attempt==3:
                    raise
                time.sleep(3*attempt)
    print(f"archive {code}: {result['sha256']} tested={result['test_candidate_count']} eligible={result['eligible_pre_dedup']}",
          flush=True)
    return result

with ThreadPoolExecutor(max_workers=3) as workers:
    scope = os.environ.get("NIH_ARCHIVE_SELECTION")
    batch = [x for x in PLAN["archives"] if not scope or x["id"] in scope.split(",")]
    results=list(workers.map(acquire,batch))
atomic_json(TARGET/"download-summary.json",[
    {k:v for k,v in result.items() if k!="test_members"} for result in results])
