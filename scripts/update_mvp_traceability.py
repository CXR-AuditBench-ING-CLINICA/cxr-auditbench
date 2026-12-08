"""Append MVP evidence while preserving all 57 historical traceability records."""
import csv
import json
from pathlib import Path
import sys

original,register,destination=map(Path,sys.argv[1:])
data=json.loads(register.read_bytes())
with original.open(encoding="utf-8-sig",newline="") as stream:
    rows=list(csv.DictReader(stream))
if len(rows)!=57 or len({row["id"] for row in rows})!=57:
    raise ValueError("Historic traceability identity differs.")
targets={
    "E03":("common_full","discrimination"),"E04":("calibration_secondary","calibration"),
    "E05":("common","uncertainty"),"E08":("border_control","shortcuts"),
    "E11":("prompt_holdout","acquisition"),"E12":("attribution_controls","attribution"),
    "E13":("attribution_controls","attribution"),"E06":("expanded","abstention"),
    "E10":("expanded","subgroups"),"CXR-011":("common","uncertainty"),
    "CXR-015":("calibration_secondary","calibration"),"CXR-017":("border_control","shortcuts"),
}
notes={
    "P1":"Configurations and compatible cohorts have separate evidence identities.",
    "P2":"Localized updates preserve the approved evaluation dimensions.",
    "P3":"Archive002, its CheXzero shard and the NIH official test retain separate protocol and confidence semantics.",
    "E02":"Exact checkpoint-level external independence remains unresolved.",
    "E07":"A real, independent OOD reference remains unavailable.",
    "E08":"Matched zero-field synthetic marker on real images; causal shortcut reliance remains unresolved.",
    "E09":"Clinical target/off-target intervention validity remains unresolved.",
    "E12":"Box-based input-gradient localization; segmentation remains unavailable.",
    "C06":"Independent manifest anchor verifies every distributable file. Raw source hashes retain separate verification status.",
    "C09":"New experiments have explicit versioned frozen protocols.",
    "CXR-015":"Internal weak-reference calibration extended; no clinical calibration closure.",
    "CXR-017":"Data-compatible targeted controls measured; remaining OTRI and external-validation dependencies preserved.",
}
for row in rows:
    key=row["id"]
    artifact,dimension=targets.get(key,(None,None))
    matches=[r for r in data["records"] if r["dimension"]==dimension and
             any(src["id"]==artifact for src in r["sources"])]
    observed=next((r for r in matches if r["measurement_availability"]=="AVAILABLE"),None)
    row.update(mvp_v01_evidence_id=observed["evidence_id"] if observed else "",
               mvp_v01_measurement=observed["measurement_availability"] if observed else "",
               mvp_v01_scope=notes.get(key,"New evidence remains within its admitted cohort and protocol." if observed
                                      else "Historic classification preserved."))
with destination.open("w",encoding="utf-8",newline="") as stream:
    wr=csv.DictWriter(stream,fieldnames=list(rows[0]))
    wr.writeheader()
    wr.writerows(rows)
