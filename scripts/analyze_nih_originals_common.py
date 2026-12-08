"""Prespecified paired analysis of the four exact originals on the NIH official test."""
import json
from pathlib import Path
import sys

import numpy as np

from cxr_auditbench.evaluation.image_research import draw_patients, interval, rank_metrics
from expand_original_nih_partition import digest

cohort,folder,policy_path,out=map(Path,sys.argv[1:])
p=json.loads(policy_path.read_bytes())
if digest(cohort)!=p["cohort_sha256"]:
    raise ValueError("Frozen official cohort differs.")
rows=[json.loads(line) for line in cohort.read_bytes().splitlines()]
keys=[r["source_image_sha256"] for r in rows]
groups=np.asarray([r["patient_group_id"] for r in rows])
if len(set(keys))!=p["images"] or len(set(groups))!=p["patients"]:
    raise ValueError("Official cohort coverage differs.")
draws,ids=draw_patients(groups,p["replicates"],p["seed"])
labels=np.asarray([[r["reference_labels"][label] for label in p["labels"]] for r in rows])
weights=np.ones(len(rows))
records={}
derivatives=None
for m in dict.fromkeys(x for contrast in p["comparisons"] for x in contrast):
    path=folder/(m+"-keyed.json")
    run=json.loads(path.read_bytes())
    if run["cohort_sha256"]!=p["cohort_sha256"] or [row["source_image_sha256"] for row in run["records"]]!=keys:
        raise ValueError("Image identity or order differs.")
    found=[row["derivative_sha256"] for row in run["records"]]
    if derivatives is not None and found!=derivatives:
        raise ValueError("The original models used different JPEG bytes.")
    derivatives=found
    records[m]=dict(source_result_sha256=digest(path),scores=np.asarray([r["scores"] for r in run["records"]]),labels={})
comparisons={"/".join(x):{} for x in p["comparisons"]}
for i,label in enumerate(p["labels"]):
    y=labels[:,i]
    positive,negative=len(set(groups[y==1])),len(set(groups[y==0]))
    support=dict(positive_patients=positive,negative_patients=negative,positive_images=int(y.sum()),negative_images=int((1-y).sum()))
    valid=positive>=p["patient_floor"] and negative>=p["patient_floor"]
    points,bootstrap={},{}
    for m,item in records.items():
        s=item["scores"][:,i]
        points[m]=rank_metrics(y,s,np.ones((1,draws.shape[1])),ids,weights)[0]
        bootstrap[m]=rank_metrics(y,s,draws,ids,weights)
        item["labels"][label]=dict(support=support,AUROC=float(points[m][0]),AP=float(points[m][1]))
    for first,second in p["comparisons"]:
        payload={}
        for j,measure in enumerate(("AUROC","AP")):
            diff=bootstrap[first][:,j]-bootstrap[second][:,j]
            payload[measure]=dict(point=float(points[first][j]-points[second][j]),
                **interval(diff,valid,.95,p["confidence_level"]))
        comparisons[first+"/"+second][label]=dict(support=support,**payload)
for item in records.values():
    del item["scores"]
result=dict(policy=p,protocol_sha256=digest(policy_path),models=records,comparisons=comparisons,
            cohort_sha256=p["cohort_sha256"],images=p["images"],patients=p["patients"],
            observed_run_final_sha256=digest(folder/"complete.json"),analysis_source_sha256=digest(Path(__file__)))
out.write_text(json.dumps(result,indent=2,allow_nan=False)+"\n",encoding="utf-8")
