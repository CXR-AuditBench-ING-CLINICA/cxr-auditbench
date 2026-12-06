"""Preserve historical traceability and append verified observatory references."""
import csv
import json
from pathlib import Path
import sys

DIMENSIONS=dict(zip(("E02","E03","E04","E05","E06","E07","E08","E09","E10","E11","E12","E13","E14","E15","E16","E17"),
    ("generalization","discrimination","calibration","uncertainty","abstention","ood","shortcuts","counterfactual",
     "subgroups","acquisition","attribution","attribution","reference","reproducibility","efficiency","adversarial")))
DIMENSIONS.update({"CXR-011":"uncertainty","CXR-014":"reproducibility","CXR-015":"calibration","CXR-017":"counterfactual",
                   "C04":"reproducibility","C07":"reproducibility"})
TEXT={
    "P1":"Six configurations and source lineage remain inspectable.",
    "P2":"Approved evaluation families appear with separate measurement and decision states.",
    "P3":"Six JSON, HTML and Markdown cards and a same-cohort comparison.",
    "M01":"CheXzero single and ten-member ensemble executed a new archive002 hash shard.",
    "M02":"MedCLIP ran full archive002 and passed exact upstream component parity.",
    "M03":"CXR-CLIP ran full archive002 on the same sources and JPEG derivatives as MedCLIP.",
    "A01":"Evidence identity binds configuration, cohort, protocol and observation condition.",
    "C06":"Aggregate conclusions link to verified input hashes. Individual source data remain under research custody.",
    "C08":"All five decision states preserve source identity and eligibility.",
    "C09":"The archive002 pairing and weak calibration have separate frozen protocol versions.",
    "CXR-015":"Patient-disjoint calibration measured with NIH weak labels; clinical calibration and external independence remain unresolved.",
    "E04":"Weak-reference Platt calibration measured on patient-disjoint fit and evaluation splits.",
    "E12":"Box-based attribution localization measured. Segmentation remains unvalidated.",
    "CXR-007":"Digest-pinned intake, path traversal regression and aggregate-only dissemination.",
}
if __name__=="__main__":
    source,register,destination=map(Path,sys.argv[1:])
    evidence=json.loads(register.read_bytes())["records"]
    with source.open(encoding="utf-8-sig",newline="") as stream:
        rows=list(csv.DictReader(stream))
    if len(rows)!=57 or len({r["id"] for r in rows})!=57:
        raise ValueError("Historical traceability rows are incomplete.")
    for row in rows:
        key=row["id"]
        dim=DIMENSIONS.get(key)
        options=[r for r in evidence if r["dimension"]==dim]
        record=next((r for r in options if r["measurement_availability"]=="AVAILABLE"),options[0] if options else None)
        row.update(observatory_dimension=dim or "",observatory_record=record["evidence_id"] if record else "",
                   observatory_measurement=record["measurement_availability"] if record else "",
                   observatory_evidence=TEXT.get(key,"Dimension is represented with its current scientific boundaries."
                                                 if record else "Historical assessment preserved."))
    with destination.open("w",encoding="utf-8",newline="") as stream:
        writer=csv.DictWriter(stream,fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
