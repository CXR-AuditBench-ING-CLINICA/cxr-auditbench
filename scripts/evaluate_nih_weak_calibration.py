"""Fit patient-disjoint calibration to the weak NIH reference for feasibility only."""
from argparse import ArgumentParser
from hashlib import sha256
import json
from pathlib import Path

import numpy as np
from sklearn.linear_model import LogisticRegression
from cxr_auditbench.evaluation.image_research import paired_records
from expand_original_nih_partition import digest

def main(args):
    policy=json.loads(args.protocol.read_bytes())
    (a,b),manifest,data=paired_records(args.first,args.second)
    y,sa,sb,patients,_,_=data
    mask=np.array([int.from_bytes(sha256((policy["namespace"]+p).encode()).digest()[:8],"big")<int(.4*2**64)
                   for p in patients])
    if set(patients[mask])&set(patients[~mask]):
        raise ValueError("Fit and evaluation patient groups overlap.")
    output={}
    for variant,scores in (("mimic_ch",sa),("mimic_nb",sb)):
        results={}
        for i,label in enumerate(a["task"]["primary_native_labels"]):
            target=y[:,i]
            supports=[]
            for condition in (mask,~mask):
                groups=patients[condition]
                truth=target[condition]
                supports.append(dict(images=len(groups),patients=len(set(groups)),
                                  positive_patients=len(set(groups[truth==1])),negative_patients=len(set(groups[truth==0])),
                                  positive_images=int(truth.sum()),negative_images=int((truth==0).sum())))
            if any(s["positive_patients"]<15 or s["negative_patients"]<15 for s in supports):
                results[label]=dict(status="INSUFFICIENT_SUPPORT",fit=supports[0],evaluation=supports[1])
                continue
            raw=np.clip(scores[:,i],1e-6,1-1e-6)
            predictors=np.log(raw/(1-raw))[:,None]
            model=LogisticRegression(solver="lbfgs",C=1,max_iter=1000)
            model.fit(predictors[mask],target[mask])
            calibrated=model.predict_proba(predictors[~mask])[:,1]
            truth=target[~mask]
            bins=np.minimum((10*calibrated).astype(int),9)
            aggregate=[]
            for j in range(10):
                take=bins==j
                count=int(take.sum())
                aggregate.append(dict(lower=j/10,upper=(j+1)/10,images=count,
                    mean_calibrated_score=float(calibrated[take].mean()) if count else None,
                    observed_weak_reference_fraction=float(truth[take].mean()) if count else None))
            ece=sum(row["images"]*abs(row["mean_calibrated_score"]-row["observed_weak_reference_fraction"])
                    for row in aggregate if row["images"])/len(truth)
            results[label]=dict(status="MEASURED_DESCRIPTIVE",fit=supports[0],evaluation=supports[1],
                                brier=float(np.mean((calibrated-truth)**2)),ece=ece,reliability=aggregate)
        output[variant]=results
    result=dict(status="INTERNAL_WEAK_REFERENCE_FEASIBILITY",source_cohort_sha256=a["cohort_sha256"],
                protocol_sha256=digest(args.protocol),source_run_manifest_sha256=manifest,
                implementation_sha256=digest(Path(__file__)),patient_overlap=0,policy=policy,models=output)
    args.output.write_text(json.dumps(result,indent=2,allow_nan=False)+"\n",encoding="utf-8")
if __name__=="__main__":
    p=ArgumentParser(description=__doc__)
    for name in ("first","second","protocol","output"):
        p.add_argument(name,type=Path)
    main(p.parse_args())
