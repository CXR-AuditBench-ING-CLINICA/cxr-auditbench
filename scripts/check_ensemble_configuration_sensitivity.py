"""Measure CheXzero configuration sensitivity and observed inference cost."""
import json
from pathlib import Path
import sys
import numpy as np
from scipy.special import expit,logit
from cxr_auditbench.evaluation.image_research import draw_patients, interval, rank_metrics
from expand_original_nih_partition import digest
cohort,raw,member_dir,telemetry,protocol,out=map(Path,sys.argv[1:])
policy=json.loads(protocol.read_bytes())
t=json.loads(telemetry.read_bytes())
prior=json.loads((raw/"chexzero_published_ensemble_10-keyed.json").read_bytes())
assert prior["cohort_sha256"]==digest(cohort)
rows=[json.loads(line) for line in cohort.read_bytes().splitlines()]
assert [x["source_image_sha256"] for x in prior["records"]]==[r["source_image_sha256"] for r in rows]
member=[]
stacks=[]
keys=[]
for x in t["complete"]["members"]:
    k="chex_"+x["sha256"]
    path=member_dir/(k+".json")
    assert digest(path)==t["verified_outputs"][k]["sha256"]
    d=json.loads(path.read_bytes())
    assert d["identity"]["cohort_sha256"]==digest(cohort)
    assert d["identity"]["checkpoint_sha256"]==x["sha256"]
    assert d["identity"]["jpeg_inventory_sha256"]==t["complete"]["jpeg_inventory_sha256"]
    member.append(x["sha256"]); stacks.append(d["scores"]); keys.append(k)
V=np.asarray(stacks)
assert V.shape==(10,len(rows),5)
mean=V.mean(axis=0)
np.testing.assert_allclose(mean,np.asarray([r["scores"] for r in prior["records"]]),atol=2e-15,rtol=0)
excluded={r["patient_group_id"] for r in rows if r["relative_path"].split("/")[0] in policy["exclude"]}
ix=[i for i,r in enumerate(rows) if r["relative_path"].split("/")[0] in policy["evaluation_archives"]
    and r["patient_group_id"] not in excluded]
selected=[rows[i] for i in ix]
patients=np.asarray([r["patient_group_id"] for r in selected])
draws,ids=draw_patients(patients,policy["replicates"],policy["seed"])
one=np.ones((1,draws.shape[1]))
from cxr_auditbench.inference import PRIMARY_LABELS
Y=np.asarray([[r["reference_labels"][x] for x in PRIMARY_LABELS] for r in rows])
ids_all=np.unique([r["patient_group_id"] for r in rows],return_inverse=True)[1]
all_one=np.ones((1,int(ids_all.max())+1))
loo={m:{} for m in member}
contrasts={}
for i,label in enumerate(PRIMARY_LABELS):
    y=Y[ix,i]
    b=mean[ix,i]
    weights=np.ones(len(ix))
    baseline=rank_metrics(y,b,one,ids,weights)[0]
    base=rank_metrics(y,b,draws,ids,weights)
    po,ne=len(set(patients[y==1])),len(set(patients[y==0]))
    alternatives=np.median(V[:,ix,i],axis=0),expit(logit(np.clip(V[:,ix,i],1e-6,1-1e-6)).mean(axis=0))
    result={}
    for name,s in zip(("median","log_odds_mean"),alternatives):
        value=rank_metrics(y,s,one,ids,weights)[0]
        delta=rank_metrics(y,s,draws,ids,weights)-base
        result[name]={k:dict(point=float(value[j]-baseline[j]),
                             **interval(delta[:,j],po>=15 and ne>=15,.95,policy["confidence"]))
                      for j,k in enumerate(("AUROC","AP"))}
    contrasts[label]=dict(positive_patients=po,negative_patients=ne,alternatives=result)
    yy=Y[:,i]; wa=np.ones(len(rows))
    mp=rank_metrics(yy,mean[:,i],all_one,ids_all,wa)[0]
    for k,m in enumerate(member):
        value=rank_metrics(yy,(10*mean[:,i]-V[k,:,i])/9,all_one,ids_all,wa)[0]
        loo[m][label]={"AUROC":float(value[0]-mp[0]),"AP":float(value[1]-mp[1])}
observed={k:{f:t["verified_outputs"][k][f] for f in ("elapsed_seconds","images")} for k in keys}
out.write_text(json.dumps(dict(protocol_sha256=digest(protocol),telemetry_sha256=digest(telemetry),
    full_ensemble_result_sha256=digest(raw/"chexzero_published_ensemble_10-keyed.json"),
    full_test_leave_one_member_out_descriptive=loo,score_construction_contrasts=contrasts,
    secondary_support=dict(images=len(ix),patients=len(set(patients))),observed_member_phases=observed,
    archived_start_to_finish="Member timings are from different execution paths. Cache staging, batch verification, and data assembly are outside individual measurements; no nine-member latency was measured.",
    scope=policy["scope"]),indent=2,allow_nan=False)+"\n",encoding="utf-8")
