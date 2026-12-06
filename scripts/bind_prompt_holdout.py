"""Bind the frozen NIH archive003 prompt holdout to an aggregate cohort receipt."""
from hashlib import sha256
import json
from pathlib import Path
import sys
cohort, result, receipt=map(Path,sys.argv[1:])
rows=[json.loads(line) for line in cohort.read_bytes().splitlines()]
data=json.loads(result.read_bytes())
policy=data["policy"]
excluded={r["patient_group_id"] for r in rows if r["relative_path"].startswith(("archive-001/","archive-002/"))}
subset=sorted((r for r in rows if r["relative_path"].startswith("archive-003/") and r["patient_group_id"] not in excluded),
              key=lambda r:sha256((policy["hash_namespace"]+r["source_image_sha256"]).encode()).digest())[:policy["sample_limit"]]
assert len(subset)==data["images"] and len({r["patient_group_id"] for r in subset})==data["patients"]
d=dict(images=data["images"],patients=data["patients"],models=list(data["models"]),protocol_sha256=data["protocol_sha256"],
       cohort_sha256=sha256(json.dumps(subset,sort_keys=True,separators=(",",":")).encode()).hexdigest())
receipt.write_text(json.dumps(d,indent=2)+"\n",encoding="utf-8")
