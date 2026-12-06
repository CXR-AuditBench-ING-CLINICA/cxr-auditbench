"""Analyze exact source-image pairs from the newly executed original-model partitions."""
from argparse import ArgumentParser
import json
from pathlib import Path

import numpy as np
from cxr_auditbench.evaluation.image_research import draw_patients, interval, rank_metrics
from expand_original_nih_partition import digest

def main(args):
    policy=json.loads(args.protocol.read_bytes())
    cohort=args.nih/"expanded-analysis-inputs/cohort.jsonl"
    cohort_hash=digest(cohort)
    source={r["source_image_sha256"]:r for line in cohort.read_bytes().splitlines()
            if (r:=json.loads(line))["relative_path"].startswith("archive-002/images/")}
    files={name:args.runs/file for name,file in {
        "medclip":"archive-002-medclip.json","cxr_clip":"archive-002-cxr_clip.json",
        "chexzero":"archive-002-chexzero-shard.json"}.items()}
    runs={name:json.loads(path.read_bytes()) for name,path in files.items()}
    if any(run["cohort_sha256"]!=cohort_hash for run in runs.values()):
        raise ValueError("Run source cohort differs.")
    def index(run,key):
        rows=runs[run]["records"]
        out={row["source_image_sha256"]:(row[key],row["derivative_sha256"]) for row in rows}
        if len(out)!=len(rows) or set(out)-source.keys():
            raise ValueError("Run source key is duplicated or foreign.")
        return out
    left,right=index("medclip","scores"),index("cxr_clip","scores")
    single,ensemble=index("chexzero","single_scores"),index("chexzero","ensemble_scores")
    if set(left)!=set(source) or len(single)!=128:
        raise ValueError("Prespecified frame coverage differs.")
    def compare(a,b,names):
        if a.keys()!=b.keys() or any(a[k][1]!=b[k][1] for k in a):
            raise ValueError("Pair keys or derived inputs differ.")
        keys=sorted(a)
        groups=np.array([source[k]["patient_group_id"] for k in keys])
        draws,membership=draw_patients(groups,policy["replicates"],policy["seed"])
        rows={}
        for i,label in enumerate(policy["labels"]):
            y=np.array([source[k]["reference_labels"][label] for k in keys])
            pos,neg=len(set(groups[y==1])),len(set(groups[y==0]))
            weights=np.ones(len(y))
            score_a,score_b=(np.array([v[k][0][i] for k in keys]) for v in (a,b))
            a_stat,b_stat=(rank_metrics(y,s,draws,membership,weights) for s in (score_a,score_b))
            pts_a,pts_b=(rank_metrics(y,s,np.ones((1,draws.shape[1])),membership,weights)[0] for s in (score_a,score_b))
            adequacy=pos>=policy["minimum_positive_patients"] and neg>=policy["minimum_negative_patients"]
            rows[label]=dict(positive_patients=pos,negative_patients=neg,positive_images=int(y.sum()),
                            negative_images=int(len(y)-y.sum()),metrics={
                metric:dict(first=float(pts_a[j]) if np.isfinite(pts_a[j]) else None,
                            second=float(pts_b[j]) if np.isfinite(pts_b[j]) else None,
                            difference=float(pts_a[j]-pts_b[j]) if np.isfinite(pts_a[j]-pts_b[j]) else None,
                            **interval(a_stat[:,j]-b_stat[:,j],adequacy,policy["minimum_valid_fraction"],policy["confidence_per_label"]))
                for j,metric in enumerate(("AUROC","AP"))})
        return dict(first=names[0],second=names[1],frame=names[2],images=len(keys),
                    patients=len(set(groups)),labels=rows)
    first,second=policy["comparisons"]
    if any(left[k][1]!=single[k][1] for k in single):
        raise ValueError("The four-configuration overlap has a different JPEG derivative.")
    result=dict(status="OBSERVED_PARTITIONS",analysis_policy=policy,protocol_sha256=digest(args.protocol),
                source_cohort_sha256=cohort_hash,source_run_sha256={k:digest(p) for k,p in files.items()},
                full_target_images=25530,analysis_source_sha256=digest(Path(__file__)),
                four_configuration_overlap_images=len(single),four_configuration_overlap_patients=len({source[k]["patient_group_id"] for k in single}),
                comparisons=[compare(left,right,first),compare(single,ensemble,second)])
    args.output.write_text(json.dumps(result,indent=2,allow_nan=False)+"\n",encoding="utf-8")
if __name__=="__main__":
    p=ArgumentParser(description=__doc__)
    for name in ("nih","runs","protocol","output"):
        p.add_argument(name,type=Path)
    main(p.parse_args())
