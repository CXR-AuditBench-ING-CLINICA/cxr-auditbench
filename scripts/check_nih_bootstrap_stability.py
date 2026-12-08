"""Numerical stability of frozen paired NIH intervals, preserving the original draws."""
import json
from pathlib import Path
import sys
import numpy as np
from numba import njit, prange
from scipy.stats import binom
from cxr_auditbench.evaluation.image_research import draw_patients, rank_metrics
from expand_original_nih_partition import digest

@njit(parallel=True)
def kernel(draws, groups, labels, starts):
    out=np.empty((len(draws),2))
    for i in prange(len(draws)):
        tp=0.; fp=0.; auc=0.; ap=0.
        for j in range(len(starts)-1):
            pos=0.; neg=0.
            for k in range(starts[j],starts[j+1]):
                w=draws[i,groups[k]]
                if labels[k]==1: pos+=w
                else: neg+=w
            tp+=pos; fp+=neg
            auc+=(tp-.5*pos)*neg
            if tp+fp>0: ap+=tp/(tp+fp)*pos
        out[i,0]=auc/(tp*fp) if tp and fp else np.nan
        out[i,1]=ap/tp if tp else np.nan
    return out

def evaluate(y,score,draws,ids):
    order=np.argsort(-score,kind="stable")
    starts=np.r_[0,np.flatnonzero(np.diff(score[order])!=0)+1,len(y)]
    return kernel(draws,ids[order],y[order],starts)

def summarize(x,tail):
    v=np.sort(x[np.isfinite(x)])
    result=np.quantile(v,[tail,1-tail]).tolist()
    mc=[]
    for p in (tail,1-tail):
        # Binomial rank bands for Monte Carlo error of each empirical quantile.
        k=np.clip(binom.ppf([.025,.975],len(v),p).astype(int)+np.array([-1,0]),0,len(v)-1)
        mc.append(v[k].tolist())
    return dict(interval=result,endpoint_monte_carlo_95_bands=mc,valid_draws=len(v))

cohort,raw,prior,output=map(Path,sys.argv[1:])
orig=json.loads(prior.read_bytes())
p=orig["policy"]
assert digest(cohort)==orig["cohort_sha256"]
rows=[json.loads(line) for line in cohort.read_bytes().splitlines()]
keys=[r["source_image_sha256"] for r in rows]
patient=np.array([r["patient_group_id"] for r in rows])
draws,ids=draw_patients(patient,p["replicates"],p["seed"])
seeds=(260127,260129)
expanded=[draw_patients(patient,20000,s)[0].astype(np.uint16) for s in seeds]
all_draws=np.concatenate([draws.astype(np.uint16),*expanded])
scores={}
for model,item in orig["models"].items():
    path=raw/(model+"-keyed.json")
    assert digest(path)==item["source_result_sha256"]
    result=json.loads(path.read_bytes())["records"]
    assert [r["source_image_sha256"] for r in result]==keys
    scores[model]=np.asarray([r["scores"] for r in result])
out={}
tail=(1-p["confidence_level"])/2
for j,label in enumerate(p["labels"]):
    y=np.array([r["reference_labels"][label] for r in rows])
    by={}
    for model,s in scores.items():
        by[model]=evaluate(y,s[:,j],all_draws,ids)
        reference=rank_metrics(y,s[:,j],draws[:32],ids,np.ones(len(y)))
        np.testing.assert_allclose(by[model][:32],reference,rtol=0,atol=2e-12)
    for first,second in p["comparisons"]:
        name=first+"/"+second
        records={}
        for k,metric in enumerate(("AUROC","AP")):
            diff=(by[first]-by[second])[:,k]
            old=orig["comparisons"][name][label][metric]["interval"]
            replay=summarize(diff[:len(draws)],tail)
            np.testing.assert_allclose(old,replay["interval"],rtol=0,atol=2e-12)
            pools=[summarize(diff[len(draws)+i*20000:len(draws)+(i+1)*20000],tail) for i in range(2)]
            pooled=summarize(diff[len(draws):],tail)
            records[metric]=dict(frozen_2000=old,replay=replay,independent_runs=pools,pooled_40000=pooled,
                max_endpoint_shift=max(abs(a-b) for a,b in zip(old,pooled["interval"])))
        out.setdefault(name,{})[label]=records
    print(label,flush=True)
output.write_text(json.dumps(dict(source_frozen_analysis_sha256=digest(prior),source_cohort_sha256=digest(cohort),
    independent_seeds=seeds,draws_per_seed=20000,confidence_level=p["confidence_level"],comparisons=out,
    scope="Held predictions and patient clusters fixed. Binomial rank bands quantify endpoint Monte Carlo error only."),
    indent=2,allow_nan=False)+"\n",encoding="utf-8")
