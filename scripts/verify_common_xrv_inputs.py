"""Verify historical XRV outputs bind to the same source-image frame as the originals."""
import json
from pathlib import Path
import sys
from cxr_auditbench.evaluation.image_research import paired_records
from expand_original_nih_partition import digest

cohort, ch, nb, output=map(Path,sys.argv[1:])
rows={r["source_image_sha256"]:r for line in cohort.read_bytes().splitlines() if (r:=json.loads(line))}
(a,_), run_ids, aligned=paired_records(ch,nb)
ref, _, _, group, view, sources=aligned
mapping,reverse={},{}
for labels,g,v,key in zip(ref,group,view,sources):
    row=rows[key]
    prior=row["patient_group_id"]
    if mapping.setdefault(prior,g)!=g or reverse.setdefault(g,prior)!=prior:
        raise ValueError("Source and verified run patient clusters differ.")
    if v!=row["view_detail"] or labels.tolist()!=[row["reference_labels"][k] for k in a["task"]["primary_native_labels"]]:
        raise ValueError("Projection or reference changed.")
if len(rows)!=len(set(sources)) or len(mapping)!=2792:
    raise ValueError("Historical XRV image or patient coverage differs.")
output.write_text(json.dumps(dict(images=len(sources),patients=len(mapping),manifest_sha256=digest(cohort),
    scientific_cohort_sha256=a["cohort_sha256"],run_manifest_sha256=run_ids,
    matched_fields=["source-image SHA256","patient cluster bijection","view","five-label reference"],
    scope="Historical XRV predictions reused without rescoring."),
    allow_nan=False,indent=2)+"\n",encoding="utf-8")
