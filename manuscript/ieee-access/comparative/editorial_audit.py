"""Inventory the earlier PDF elements and verified experiment groups without changing them."""
import collections
import csv
import hashlib
import json
from pathlib import Path
import re
import sys

old, release, outputs = map(Path,sys.argv[1:])
rows=[]
for path in sorted(old.rglob("*.tex")):
    for index, caption in enumerate(re.findall(r"\\caption\{([^}\n]+)\}",path.read_text(encoding="utf-8")),1):
        name=path.name
        title=caption.lower()
        if name=="comprehensive.tex":
            classification="REDUNDANT_PRESENTATION"
            disposition="Detailed historical supplement; cite only synthesized results in main"
        elif name=="supplementary.tex":
            classification="SUPPORTING_DOCUMENTATION"
            disposition="Preserve in archival supplement"
        elif "official nih test" in title or "common-cohort paired" in title:
            classification="PRIMARY_SCIENTIFIC_EVIDENCE"
            disposition="Replace with integrated table or forest retaining original contrast identity"
        elif any(word in title for word in ("browser","verified claim","architecture","evidence inspector","phases","work capabilities")):
            classification="SUPPORTING_DOCUMENTATION"
            disposition="Replace overview figure with verified flow and concise dissemination subsection"
        elif "bootstrap" in title:
            classification="METHODOLOGICAL_VALIDATION"
            disposition="Retain as plot of numerical endpoint stability and explicitly separate from coverage"
        else:
            classification="SECONDARY_SCIENTIFIC_EVIDENCE"
            disposition="Synthesize with a related result panel and move detail to supplement"
        rows.append([path.relative_to(old).as_posix(),index,caption,classification,disposition])
p=release/"observatory/LIMITATION_EVIDENCE_REGISTER.json"
data=json.loads(p.read_bytes())
group=collections.defaultdict(list)
for x in data["records"]:
    group[(x["cohort"],x["experiment"],x["dimension"])].append(x)
for (cohort,exp,dim),items in sorted(group.items()):
    category=("METHODOLOGICAL_VALIDATION" if "bootstrap" in cohort or "oracle" in cohort else
              "ENGINEERING_REPRODUCIBILITY" if dim in ("efficiency","reproducibility") else
              "PRIMARY_SCIENTIFIC_EVIDENCE" if cohort=="expanded" and dim in ("discrimination","uncertainty") else
              "SUPPORTING_DOCUMENTATION" if not any(i["measurement_availability"]=="AVAILABLE" for i in items) else
              "EXPLORATORY_EVIDENCE" if dim in ("subgroups","shortcuts","ood") else "SECONDARY_SCIENTIFIC_EVIDENCE")
    rows.append(["register",exp,f"{cohort} / {dim} ({len(items)} records)",category,
                 "Retain original result bytes; summarize when relevant to the research question"])
for name in ("EDITORIAL_EVIDENCE_RELEVANCE.csv","VERIFIED_RESULT_INVENTORY.csv"):
    records=rows if name.startswith("EDITORIAL") else [
        [x["cohort"],x["evidence_id"],x["metric"],x["statistical_sufficiency"],
         str(x["point_estimate"]) if x["point_estimate"] is not None else ""] for x in data["records"]]
    with (outputs/name).open("w",encoding="utf-8",newline="") as f:
        w=csv.writer(f);w.writerow(["source","element","title_or_metric","classification_or_support","disposition_or_estimate"])
        w.writerows(records)
print(len(rows),len(data["records"]),hashlib.sha256(p.read_bytes()).hexdigest())
