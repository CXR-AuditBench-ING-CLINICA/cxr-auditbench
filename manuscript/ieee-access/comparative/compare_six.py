"""Secondary common-cohort analysis. Only aggregate output leaves this process."""
import hashlib
import json
from pathlib import Path
import sys

import numpy as np
from numba import njit, prange
from sklearn.metrics import roc_curve, precision_recall_curve
from sklearn.linear_model import LogisticRegression

cohort, original, scale, evidence, dest = map(Path,sys.argv[1:])
hashfile = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
historical=json.loads((evidence/"COMMON_COHORT_BENCHMARK_RESULTS.json").read_bytes())
assert hashfile(cohort)==historical["cohort_sha256"]
rows=[json.loads(s) for s in cohort.read_bytes().splitlines()]
keys=[r["source_image_sha256"] for r in rows]
patients=np.array([r["patient_group_id"] for r in rows])
views=np.array([r["view_detail"] for r in rows])
assert len(set(keys))==len(keys)==25530 and len(set(patients))==2792 and set(views)=={"AP","PA"}
labels=historical["policy"]["labels"]
Y=np.array([[r["reference_labels"][l] for l in labels] for r in rows])
scores={}
inputs={"cohort":hashfile(cohort)}
for model,item in historical["models"].items():
    p=original/(model+"-keyed.json")
    assert hashfile(p)==item["source_result_sha256"]
    rec=json.loads(p.read_bytes())["records"]
    assert [r["source_image_sha256"] for r in rec]==keys
    scores[model]=np.asarray([r["scores"] for r in rec])
    inputs[model]=hashfile(p)
pinned_replay=json.loads((evidence/"NIH_PROJECTION_SHIFT_RECOGNITION.json").read_bytes())
for i,model in enumerate(("mimic_ch","mimic_nb")):
    base=scale/"evidence"/("expanded-"+model)
    man=base/"run-manifest.json"
    assert hashfile(man)==pinned_replay["run_manifest_sha256"][i]
    manifest=json.loads(man.read_bytes())
    from cxr_auditbench.evaluation.image_research import paired_records
    if i==0:
        (_, _),hashes,(ref,a,b,pats,proj,seq)=paired_records(base,scale/"evidence/expanded-mimic_nb")
        ix={k:j for j,k in enumerate(seq)}
        order=[ix[k] for k in keys]
        assert np.array_equal(Y,ref[order]), "References differ"
        assert np.array_equal(views,proj[order]), "Projections differ"
        assert len(set(zip(patients,pats[order])))==len(set(patients))==len(set(pats)), "Patient partition differs"
        scores["mimic_ch"], scores["mimic_nb"]=a[order],b[order]
    inputs[model]=hashfile(man)

@njit(parallel=True)
def calc(labels,groups,weights,starts,counts):
    a=np.empty((len(counts),2))
    for row in prange(len(counts)):
        tp=0.; fp=0.; ap=0.; auc=0.
        for j in range(len(starts)-1):
            pos=0.;neg=0.
            for k in range(starts[j],starts[j+1]):
                v=weights[k]*counts[row,groups[k]]
                if labels[k]:pos+=v
                else:neg+=v
            tp+=pos;fp+=neg
            auc+=(tp-.5*pos)*neg
            if tp+fp>0:ap+=pos*tp/(tp+fp)
        a[row,0]=auc/(tp*fp) if tp*fp else np.nan
        a[row,1]=ap/tp if tp and fp else np.nan
    return a

def band(x,c=.95):
    x=np.asarray(x)
    v=x[np.isfinite(x)]
    return {"interval":np.quantile(v,[(1-c)/2,(1+c)/2]).tolist() if len(v)>=.95*len(x) else None,
            "valid":len(v),"attempted":len(x),"confidence":c}

def linear(y,s,n):
    x,z,_=roc_curve(y,s)
    p,r,_=precision_recall_curve(y,s)
    def reduce(x,y):
        keep=np.unique(np.rint(np.linspace(0,len(x)-1,min(len(x),401))).astype(int))
        return np.column_stack([x[keep],y[keep]]).tolist()
    return {"roc":reduce(x,z),"pr":reduce(r,p)}

seed=20261207; rng=np.random.default_rng(seed); reps=1500
result={}
for stratum in ("All","AP","PA"):
    mask=np.ones(len(keys),dtype=bool) if stratum=="All" else views==stratum
    names,groups=np.unique(patients[mask],return_inverse=True)
    counts=rng.multinomial(len(names),np.full(len(names),1/len(names)),size=reps).astype(np.uint16)
    full=np.concatenate([np.ones((1,len(names)),dtype=np.uint16),counts])
    per=np.bincount(groups)
    population=Y[mask]
    values={}
    for model,ss in scores.items():
        out={}; draws={k:[] for k in ("image_equal","patient_equal")}
        for j,l in enumerate(labels):
            y=population[:,j]; s=ss[mask,j]
            ix=np.argsort(-s,kind="stable"); starts=np.r_[0,np.flatnonzero(np.diff(s[ix])!=0)+1,len(s)]
            item={"positive_images":int(y.sum()),"negative_images":int(len(y)-y.sum()),
                  "positive_patients":len(set(groups[y==1])),"negative_patients":len(set(groups[y==0]))}
            if stratum=="All":
                item["curve"]=linear(y,s,len(names))
            for weight,w in [("image_equal",np.ones(len(y))),("patient_equal",1/per[groups])]:
                if stratum!="All" and weight=="patient_equal":continue
                v=calc(y[ix],groups[ix],w[ix],starts,full)
                draws[weight].append(v)
                ci=.975 if stratum=="All" else .95
                item[weight]={k:{"point":float(v[0,h]),**band(v[1:,h],ci)} for h,k in enumerate(("AUROC","AP"))}
            out[l]=item
        macros={}
        for weight,d in draws.items():
            if d:
                v=np.mean(np.asarray(d),axis=0)
                macros[weight]={k:{"point":float(v[0,h]),**band(v[1:,h],.975 if stratum=="All" else .95)} for h,k in enumerate(("AUROC","AP"))}
        values[model]={"findings":out,"macro":macros}
    result[stratum]={"images":int(mask.sum()),"patients":len(names),"models":values}
    print("Stratum",stratum,flush=True)

for model,item in historical["models"].items():
    for label,r in item["labels"].items():
        for metric in ("AUROC","AP"):
            np.testing.assert_allclose(result["All"]["models"][model]["findings"][label]["image_equal"][metric]["point"],r[metric],atol=2e-12,rtol=0)
fitting=np.array([int(hashlib.sha256(("cxr-observatory-calibration-v1:"+p).encode()).hexdigest()[:16],16)<int(.4*2**64) for p in patients])
assert not set(patients[fitting])&set(patients[~fitting])
tg,gi=np.unique(patients[~fitting],return_inverse=True)
boot=rng.multinomial(len(tg),np.full(len(tg),1/len(tg)),size=reps)
n=boot@np.bincount(gi)
def covariate(x):
    return (x-x[fitting].mean())/max(x[fitting].std(),1e-12)
cal={}
for model,s in scores.items():
    output={}
    for j,l in enumerate(labels):
        x=covariate(s[:,j]).reshape(-1,1); y=Y[:,j]
        fit=LogisticRegression(C=1,max_iter=500).fit(x[fitting],y[fitting])
        pred=fit.predict_proba(x[~fitting])[:,1]
        ref=y[~fitting]
        base=y[fitting].mean()
        loss=(pred-ref)**2; ref_loss=(base-ref)**2
        model_sums=np.bincount(gi,weights=loss); base_sums=np.bincount(gi,weights=ref_loss)
        replicates=1-(boot@model_sums)/(boot@base_sums)
        bins=[]
        for k in range(10):
            ix=(pred>=k/10)&(pred<(k+1)/10 if k<9 else pred<=1)
            if ix.any():bins.append({"n":int(ix.sum()),"mean_predicted":float(pred[ix].mean()),"observed":float(ref[ix].mean())})
        selective=[]
        for c in (0.25,0.5,0.75,1.):
            # Keep equal-confidence observations at the selected boundary together.
            q=abs(pred-.5)
            cutoff=np.sort(q)[-max(1,int(np.ceil(len(q)*c)))]
            ix=q>=cutoff; a=ref[ix]==1;b=~a
            err=(pred[ix]>=.5)!=a
            selective.append({"requested_coverage":c,"actual_coverage":float(ix.mean()),"count":int(ix.sum()),
                              "positive_images":int(a.sum()),"negative_images":int(b.sum()),
                              "balanced_error":float((err[a].mean()+err[b].mean())/2) if a.any() and b.any() else None})
        output[l]={"brier":float(loss.mean()),"reference_brier":float(ref_loss.mean()),
                   "skill":{"point":float(1-loss.mean()/ref_loss.mean()),**band(replicates,.95)},
                   "fit_prevalence":float(base),"reliability":bins,"selective":selective}
    cal[model]=output
dest.write_text(json.dumps({"scope":"Secondary descriptive estimation of frozen systems",
    "input_sha256":inputs,"seed":seed,"replicates":reps,
    "interval_plan":"97.5% marginal for overall two weighting descriptions; 95% marginal for subgroup and Brier diagnostics. No family-wise hypothesis claims. Historical adjusted contrast families preserved separately.",
    "strata":result,"calibration":{"fit_patients":len(set(patients[fitting])),"evaluation_patients":len(tg),
                                  "evaluation_images":int((~fitting).sum()),"models":cal,
                                  "limits":"Fixed fitted model and fit-prevalence reference; bootstrap the evaluation clusters only. Prior XRV refit study is a separate estimand."}},indent=2,allow_nan=False)+"\n",encoding="utf-8")
