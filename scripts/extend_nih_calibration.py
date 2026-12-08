"""Reproduce and extend the frozen NIH weak-reference calibration analysis."""
from hashlib import sha256
import json
from pathlib import Path
import sys

import numpy as np
from sklearn.linear_model import LogisticRegression

from cxr_auditbench.evaluation.image_research import draw_patients, interval, paired_records
from expand_original_nih_partition import digest

first,second,prior,protocol,out=map(Path,sys.argv[1:])
fixed=json.loads(protocol.read_bytes())
old=json.loads(prior.read_bytes())
(a,_),run_ids,data=paired_records(first,second)
y,score_a,score_b,g,_,_=data
assert list(run_ids)==old["source_run_manifest_sha256"]
fit=np.array([int.from_bytes(sha256((fixed["fit_namespace"]+p).encode()).digest()[:8],"big")<int(fixed["fit_fraction"]*2**64) for p in g])
assert not set(g[fit])&set(g[~fit])
cluster,ids=draw_patients(g[~fit],fixed["bootstrap"]["iterations"],fixed["bootstrap"]["seed"])
counts=np.bincount(ids,minlength=cluster.shape[1])
denominator=cluster@counts

def logit(s):
    s=np.clip(s,1e-6,1-1e-6)
    return np.log(s/(1-s))[:,None]

models={}
for name,scores in (("mimic_ch",score_a),("mimic_nb",score_b)):
    results={}
    for i,label in enumerate(a["task"]["primary_native_labels"]):
        train,test=y[fit,i],y[~fit,i]
        raw=scores[~fit,i]
        predictor=logit(scores[:,i])
        model=LogisticRegression(solver="lbfgs",C=1,max_iter=1000).fit(predictor[fit],train)
        calibrated=model.predict_proba(predictor[~fit])[:,1]
        fit_prevalence=float(train.mean())
        losses={"raw_score_brier":(raw-test)**2,"calibrated_brier":(calibrated-test)**2,
                "fit_prevalence_baseline_brier":(fit_prevalence-test)**2}
        observed={k:float(v.mean()) for k,v in losses.items()}
        assert abs(observed["calibrated_brier"]-old["models"][name][label]["brier"])<1e-12
        distributions={k:(cluster@np.bincount(ids,weights=v,minlength=cluster.shape[1]))/denominator
                       for k,v in losses.items()}
        observed["calibrated_brier_skill"]=1-observed["calibrated_brier"]/observed["fit_prevalence_baseline_brier"]
        distributions["calibrated_brier_skill"]=1-distributions["calibrated_brier"]/distributions["fit_prevalence_baseline_brier"]
        observed["relative_brier_improvement_vs_raw_score"]=1-observed["calibrated_brier"]/observed["raw_score_brier"]
        distributions["relative_brier_improvement_vs_raw_score"]=1-distributions["calibrated_brier"]/distributions["raw_score_brier"]
        diagnostics={}
        for key,p in (("raw",raw),("calibrated",calibrated)):
            lr=LogisticRegression(solver="lbfgs",C=1e8,max_iter=1000).fit(logit(p),test)
            diagnostics[key]={"slope":float(lr.coef_[0,0]),"intercept":float(lr.intercept_[0])}
        results[label]=dict(old["models"][name][label],fit_prevalence=fit_prevalence,points=observed,
                            uncertainty={key:interval(v,True,.95,.95) for key,v in distributions.items()},
                            slope_intercept=diagnostics)
    models[name]=results
result=dict(schema="nih-weak-calibration-secondary-1",models=models,source_cohort_sha256=a["cohort_sha256"],
            protocol_sha256=digest(protocol),prior_result_sha256=digest(prior),source_run_manifest_sha256=run_ids,
            patient_overlap=0,scope="Internal weak-reference feasibility; conditional on the fixed fitted calibrators.",
            uncertainty_level=fixed["bootstrap"]["level"])
out.write_text(json.dumps(result,indent=2,allow_nan=False)+"\n",encoding="utf-8")
