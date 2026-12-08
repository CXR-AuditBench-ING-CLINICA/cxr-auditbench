"""Run a secondary shared-reference, subgroup and matched-acquisition analysis."""
import csv
from collections import defaultdict
import runpy
from pathlib import Path
import sys
import numpy as np

script, cohort, raw, scale, evidence, metadata, expert, first, output = sys.argv[1:]
sys.argv=[script,cohort,raw,scale,evidence,first]
a=runpy.run_path(script)
globals().update({k:a[k] for k in ("rows","Y","labels","patients","views","scores","calc","band","hashfile")})
with Path(metadata).open(encoding="utf-8-sig",newline="") as f:
    meta={r["Image Index"]:r for r in csv.DictReader(f)}
basenames=[Path(r["relative_path"]).name for r in rows]
names={p:i for i,p in enumerate(basenames)}
assert len(names)==len(rows)
assert all(meta[n]["View Position"]==v for n,v in zip(basenames,views))
assert len(set(zip(patients,[meta[n]["Patient ID"] for n in basenames])))==len(set(patients))==len({meta[n]["Patient ID"] for n in basenames})
prior=__import__("json").loads((Path(evidence)/"EXPERT_REFERENCE_BENCHMARK.json").read_bytes())
assert hashfile(Path(expert))==prior["groups"]["all_findings_PA"]["sha256"]["adjudication"]
with Path(expert).open(encoding="utf-8-sig",newline="") as f:
    x=[r for r in csv.DictReader(f) if r["Image ID"] in names]
assert len({r["Image ID"] for r in x})==len(x)==808
for r in x:
    md=meta[r["Image ID"]]
    assert md["Patient ID"]==r["Patient ID"] and md["View Position"]=="PA"
seed=260619; rng=np.random.default_rng(seed); repetitions=1500
def eval_rank(y,s,membership,draws):
    ix=np.argsort(-s,kind="stable")
    starts=np.r_[0,np.flatnonzero(np.diff(s[ix])!=0)+1,len(s)]
    return calc(y[ix],membership[ix],np.ones(len(ix)),starts,draws)
native={"Atelectasis":"Atelectasis","Cardiomegaly":"Cardiomegaly","Consolidation":"Consolidation",
        "Edema":"Edema","Pleural Effusion":"Effusion"}
eout={}
for j,l in enumerate(labels):
    admitted=[r for r in x if r[native[l]] in ("YES","NO")]
    ix=np.array([names[r["Image ID"]] for r in admitted])
    y=np.array([int(r[native[l]]=="YES") for r in admitted]); weak=Y[ix,j]
    groups,m=np.unique(patients[ix],return_inverse=True)
    support={k:{"positive":len(set(m[target==1])),"negative":len(set(m[target==0]))}
             for k,target in (("expert",y),("weak",weak))}
    accept=min(v for d in support.values() for v in d.values())>=10
    draws=np.vstack([np.ones(len(groups)),rng.multinomial(len(groups),np.full(len(groups),1/len(groups)),size=repetitions)]).astype(np.uint16)
    eout[l]={"images":len(ix),"patients":len(groups),"class_support":support,"adequate":accept,"models":{}}
    for mname,s in scores.items():
        ex=eval_rank(y,s[ix,j],m,draws);wk=eval_rank(weak,s[ix,j],m,draws)
        delta=ex-wk
        eout[l]["models"][mname]={k:{"expert_point":float(ex[0,t]),"weak_point":float(wk[0,t]),
                                     "delta":float(delta[0,t]),**(band(delta[1:,t],.95) if accept else
                                      {"interval":None,"confidence":.95,"attempted":repetitions,
                                       "valid":int(np.isfinite(delta[1:,t]).sum())})} for t,k in enumerate(("AUROC","AP"))}
metadata_age=np.array([int(meta[n]["Patient Age"]) for n in basenames])
metadata_sex=np.array([meta[n]["Patient Sex"] for n in basenames])
agegroups={"age_0_39":(metadata_age>=0)&(metadata_age<40),"age_40_64":(metadata_age>=40)&(metadata_age<65),
           "age_65_100":(metadata_age>=65)&(metadata_age<=100)}
sout={}
for name,mask in {**agegroups,"sex_F":metadata_sex=="F","sex_M":metadata_sex=="M"}.items():
    groups,m=np.unique(patients[mask],return_inverse=True)
    draws=np.vstack([np.ones(len(groups)),rng.multinomial(len(groups),np.full(len(groups),1/len(groups)),size=repetitions)]).astype(np.uint16)
    ranks={}
    for l in ("Edema","Pleural Effusion"):
        j=labels.index(l); y=Y[mask,j]
        p=len(set(m[y==1])); n=len(set(m[y==0])); estimates={}
        for k,s in scores.items():
            v=eval_rank(y,s[mask,j],m,draws)
            estimates[k]={metric:{"point":float(v[0,t]),**band(v[1:,t],.95)}
                          for t,metric in enumerate(("AUROC","AP"))}
            if min(p,n)<10:
                for a in estimates[k].values():a["interval"]=None
        ranks[l]={"positive_patients":p,"negative_patients":n,"models":estimates}
    sout[name]={"images":int(mask.sum()),"patients":len(groups),"findings":ranks}
pairs=[]
groups=defaultdict(lambda:[[],[]])
for i,(p,v,y) in enumerate(zip(patients,views,Y)):
    if v in ("AP","PA"):
        groups[(p,tuple(y))][int(v=="AP")].append(i)
for pa,ap in groups.values():
    order=lambda z:sorted(z,key=lambda i:rows[i]["source_image_sha256"])
    pairs.extend(zip(order(pa),order(ap)))
pa,ap=np.asarray(pairs).T
assert len(pairs)==4223 and len(set(patients[pa]))==959
groups,m=np.unique(patients[pa],return_inverse=True)
draws=rng.multinomial(len(groups),np.full(len(groups),1/len(groups)),size=repetitions)
count=draws@np.bincount(m)
mout={}
for model,s in scores.items():
    by={}
    for j,l in enumerate(labels):
        change=s[ap,j]-s[pa,j]
        sums=np.bincount(m,weights=change)
        by[l]={"point":float(change.mean()),**band((draws@sums)/count,.95)}
    mout[model]=by
payload={"scope":"secondary paired reference, recorded metadata strata and observational matched scores; descriptive marginal intervals only",
         "seed":seed,"replicates":repetitions,"expert_metadata_sha256":hashfile(Path(expert)),
         "nih_metadata_sha256":hashfile(Path(metadata)),"expert":{"images":len(x),"patients":len({r["Patient ID"] for r in x}),"findings":eout},
         "subgroups":sout,"matched":{"pairs":len(pairs),"patients":len(groups),"models":mout},
         "limits":"Metadata age bands refer to recorded study age and patients can contribute to several bands. Exact image identity, same member scores, and same support precede both references. No hypothesis-family claims."}
Path(output).write_text(__import__("json").dumps(payload,indent=2,allow_nan=False)+"\n",encoding="utf-8")
