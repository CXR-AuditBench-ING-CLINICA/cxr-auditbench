"""Cluster-refitted Platt calibration against the frozen NIH weak reference."""
from hashlib import sha256
import json
from pathlib import Path
import sys
import numpy as np
from numba import njit, prange
from scipy.special import expit, logit
from cxr_auditbench.evaluation.image_research import draw_patients, paired_records
from expand_original_nih_partition import digest

@njit
def sigmoid(z):
    return 1/(1+np.exp(-max(-45.,min(45.,z))))

@njit
def fit(x,y,w):
    a=0.; b=0.
    for it in range(60):
        ga=0.; gb=b; saa=0.; sab=0.; sbb=1.
        for j in range(len(y)):
            p=sigmoid(a+b*x[j])
            d=w[j]*(p-y[j]); h=w[j]*p*(1-p)
            ga+=d; gb+=d*x[j]; saa+=h; sab+=h*x[j]; sbb+=h*x[j]*x[j]
        den=saa*sbb-sab*sab
        if den<1e-12: break
        da=(ga*sbb-gb*sab)/den; db=(gb*saa-ga*sab)/den
        scale=max(1.,abs(da)/2.,abs(db)/2.)
        a-=da/scale; b-=db/scale
        if max(abs(da),abs(db))<1e-8: break
    return a,b

@njit(parallel=True)
def experiment(xf,yf,xt,yt,fi,ti,fdraw,tdraw,a,b,prevalence):
    out=np.empty((len(fdraw),6))
    for i in prange(len(fdraw)):
        wf=fdraw[i,fi]; wt=tdraw[i,ti]
        af,bf=fit(xf,yf,wf)
        prev=(wf*yf).sum()/wf.sum()
        bl=0.; fixed=0.; refit=0.; bootbase=0.
        denom=wt.sum()
        for j in range(len(yt)):
            z=yt[j]; w=wt[j]
            bl+=w*(prevalence-z)**2; bootbase+=w*(prev-z)**2
            fixed+=w*(sigmoid(a+b*xt[j])-z)**2
            refit+=w*(sigmoid(af+bf*xt[j])-z)**2
        out[i,0]=fixed/denom; out[i,1]=refit/denom
        out[i,2]=1-fixed/bl; out[i,3]=1-refit/bootbase; out[i,4]=af; out[i,5]=bf
    return out

first,second,prior,out=map(Path,sys.argv[1:])
prior_data=json.loads(prior.read_bytes())
(manifest,_),digest_pair,data=paired_records(first,second)
y,s1,s2,p,_,_=data
fit_mask=np.array([int.from_bytes(sha256(("cxr-observatory-calibration-v1:"+k).encode()).digest()[:8],"big")<int(.4*2**64) for k in p])
assert not set(p[fit_mask])&set(p[~fit_mask])
assert list(digest_pair)==prior_data["source_run_manifest_sha256"]
ft,fi=draw_patients(p[fit_mask],1000,260301)
et,ei=draw_patients(p[~fit_mask],1000,260303)
results={}
for model,score in (("mimic_ch",s1),("mimic_nb",s2)):
    result={}
    for i,label in enumerate(manifest["task"]["primary_native_labels"]):
        x=logit(np.clip(score[:,i],1e-6,1-1e-6)); yf=y[fit_mask,i]; yt=y[~fit_mask,i]
        xf=x[fit_mask]; xt=x[~fit_mask]
        a,b=fit(xf,yf,np.ones(len(yf)))
        baseline=yf.mean()
        exact=float(np.mean((expit(a+b*xt)-yt)**2))
        old=prior_data["models"][model][label]["points"]["calibrated_brier"]
        if abs(exact-old)>2e-6:
            raise ValueError(f"Original point does not reproduce within tolerance: {model} {label} {exact-old}")
        sims=experiment(xf,yf,xt,yt,fi,ei,ft,et,a,b,baseline)
        summary={}
        for j,k in enumerate(("fixed_brier","refit_brier","fixed_brier_skill","refit_brier_skill","intercept","slope")):
            summary[k]=dict(interval=np.quantile(sims[:,j],[.025,.975]).tolist(),
                            bootstrap_sd=float(np.std(sims[:,j],ddof=1)))
        result[label]=dict(point_brier=exact,prior_point_brier=old,fit_prevalence=float(baseline),summary=summary)
    results[model]=result
out.write_text(json.dumps(dict(models=results,fit_patients=len(set(p[fit_mask])),evaluation_patients=len(set(p[~fit_mask])),
    fit_seed=260301,evaluation_seed=260303,replicates=1000,prior_result_sha256=digest(prior),
    scope="Weak NIH reference, fixed patient-disjoint split. Fixed analysis resamples evaluation only; joint analysis independently resamples both partitions and refits Platt plus the fit-prevalence comparator."),
    indent=2,allow_nan=False)+"\n",encoding="utf-8")
