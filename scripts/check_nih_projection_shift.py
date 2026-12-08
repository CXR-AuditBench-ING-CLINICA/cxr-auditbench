"""Independent projection-shift recognition on frozen NIH predictions."""
import json
from pathlib import Path
import sys
from collections import defaultdict
import numpy as np
from scipy.special import xlogy
from cxr_auditbench.evaluation.image_research import draw_patients, interval, paired_records, rank_metrics
from expand_original_nih_partition import digest
a,b,output=map(Path,sys.argv[1:])
(_, _),hashes,data=paired_records(a,b)
ref,s1,s2,patient,view,source=data
assert set(view)=={"AP","PA"}
target=(view=="AP").astype(int)
draws,index=draw_patients(patient,2000,260411)
strata=defaultdict(lambda:[[],[]])
for j,(g,v,y) in enumerate(zip(patient,target,ref)):
    strata[(g,tuple(y))][v].append(j)
pairs=[]
for pa,ap in strata.values():
    if pa and ap:
        choose=lambda z:sorted(z,key=lambda i:source[i])
        pairs.extend(zip(choose(pa),choose(ap)))
pi,ai=np.asarray(pairs).T
md,mi=draw_patients(patient[pi],2000,260419)
res={}
for name,score in (("mimic_ch",s1),("mimic_nb",s2)):
    entropy=np.mean(-xlogy(score,score)-xlogy(1-score,1-score),axis=1)
    val=rank_metrics(target,entropy,np.ones((1,draws.shape[1])),index,np.ones(len(target)))[0,0]
    bootstrap=rank_metrics(target,entropy,draws,index,np.ones(len(target)))[:,0]
    signs=(entropy[ai]>entropy[pi]).astype(float)+.5*(entropy[ai]==entropy[pi])
    groups=np.zeros(md.shape[1]); success=np.zeros(md.shape[1])
    np.add.at(groups,mi,1); np.add.at(success,mi,signs)
    matched=md@success/(md@groups)
    res[name]=dict(recognition_auc=float(val),auc_uncertainty=interval(bootstrap,True,.95,.95),
        matched_AP_higher_entropy_concordance=float(signs.mean()),matched_uncertainty=interval(matched,True,.95,.95),
        median_entropy_AP=float(np.median(entropy[target==1])),median_entropy_PA=float(np.median(entropy[target==0])))
output.write_text(json.dumps(dict(run_manifest_sha256=list(hashes),source_manifest_sha256=[digest(x/"run-manifest.json") for x in (a,b)],
    independent_shift_definition="Acquisition projection recorded in NIH metadata; PA is reference and AP is target. Mean binary entropy of uncalibrated sigmoid scores is a fixed projection-shift recognition score.",
    support=dict(images=len(target),patients=len(set(patient)),AP=int(target.sum()),PA=int((1-target).sum()),
                 matched_pairs=len(pi),matched_patients=len(set(patient[pi]))),
    matched_rule="One-to-one pairing without replacement within patient and identical five-label weak-reference vector, ordered by source SHA256; no timing or disease equivalence claimed.",
    replicates=2000,seed_unmatched=260411,seed_matched=260419,models=res,
    scope="Within-dataset acquisition-shift recognition, not external OOD validation or causal isolation of projection."),
    allow_nan=False,indent=2)+"\n",encoding="utf-8")
