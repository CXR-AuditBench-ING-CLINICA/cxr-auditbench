"""Generate scientific panels from verified secondary aggregates."""
import csv,json,shutil,sys
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

root,evidence,old,dest=map(Path,sys.argv[1:])
dest.mkdir(exist_ok=True)
new=json.loads((root/"NIH_SIX_CONFIGURATION_SECONDARY.json").read_bytes())
models=("mimic_ch","mimic_nb","chexzero_single","chexzero_published_ensemble_10","medclip","cxr_clip")
short=dict(zip(models,("XRV-CH","XRV-NB","CZ1","CZ10","MedCLIP","CXR-CLIP")))
labels=list(new["strata"]["All"]["models"][models[0]]["findings"])
colors=("#157c7d","#83a93b","#173580","#637cd0","#be6239","#864b83")
plt.rcParams.update({"font.size":9,"axes.spines.top":False,"axes.spines.right":False,"pdf.fonttype":42})
def save(fig,name):
    for ext in ("pdf","svg","png"):fig.savefig(dest/f"{name}.{ext}",dpi=300,bbox_inches="tight")
    plt.close(fig)
def vals(model,label,weight,metric,stratum="All"):
    group=new["strata"][stratum]["models"][model]
    return group["findings"][label][weight][metric] if label else group["macro"][weight][metric]
def forest(ax,rows,zero=0):
    for i,(name,r,color) in enumerate(rows):
        p=r["point"]; j=r["interval"]
        if j:ax.hlines(i,*j,color=color,lw=2)
        ax.plot(p,i,"o",color=color,ms=4)
    ax.set_yticks(range(len(rows)),[a for a,_,_ in rows]);ax.invert_yaxis()
    ax.axvline(zero,color="#aaa",linestyle="--",lw=.8)
f,ax=plt.subplots(1,2,figsize=(8.9,3.0),layout="constrained")
for j,(a,metric) in enumerate(zip(ax,("AUROC","AP"))):
    z=np.array([[vals(m,l,"image_equal",metric)["point"] for l in labels] for m in models])
    a.imshow(z,vmin=0,vmax=1 if not j else .48,cmap="YlGnBu",aspect="auto")
    a.set(yticks=list(range(6)),yticklabels=[short[m] for m in models],xticks=list(range(5)),title=metric)
    a.set_xticklabels(("Atelect.","Cardiom.","Consol.","Edema","Effusion"),rotation=22,ha="right")
    for y in range(6):
        for x in range(5):a.text(x,y,f"{z[y,x]:.3f}",ha="center",va="center",color="white" if z[y,x]>(.60 if not j else .29) else "#143040")
save(f,"R01_heatmaps")
for key in ("roc","pr"):
    f,ax=plt.subplots(2,3,figsize=(9.4,5.5),layout="constrained")
    for a,l in zip(ax.flat,labels):
        for idx,m in enumerate(models):
            row=new["strata"]["All"]["models"][m]["findings"][l]
            c=np.asarray(row["curve"][key])
            a.plot(c[:,0],c[:,1],color=colors[idx],label=short[m],lw=1.35)
        if key=="roc":
            a.plot([0,1],[0,1],color="#888",ls="--",lw=.8)
        else:
            a.axhline(row["positive_images"]/25530,color="#888",ls="--",lw=.8)
        a.set(xlim=(0,1),ylim=(0,1),title=l,xlabel="False-positive rate" if key=="roc" else "Recall",
              ylabel="True-positive rate" if key=="roc" else "Precision")
    ax.flat[-1].axis("off");ax.flat[-1].legend(*ax.flat[0].get_legend_handles_labels(),loc="center")
    save(f,"R02_ROC" if key=="roc" else "R03_PR")
h=json.loads((evidence/"COMMON_COHORT_BENCHMARK_RESULTS.json").read_bytes())
f,axes=plt.subplots(1,2,figsize=(8.8,3.5),layout="constrained",sharey=True)
for a,(pair,info) in zip(axes,h["comparisons"].items()):
    for i,l in enumerate(labels):
        for k,metric in enumerate(("AUROC","AP")):
            r=info[l][metric];y=i+(k-.5)*.24
            if r["interval"]:a.hlines(y,*r["interval"],color=colors[k*2],lw=1.5)
            a.plot(r["point"],y,"o",color=colors[k*2],ms=4,label=metric if i==0 else "")
    a.axvline(0,color="#888",ls="--",lw=.8);a.set_yticks(range(5),labels)
    a.set_title(" / ".join(short.get(p,p) for p in pair.split("/")));a.legend(fontsize=8)
axes[0].invert_yaxis()
save(f,"R04_original_paired")
f,ax=plt.subplots(1,2,figsize=(8.8,3.25),layout="constrained")
for a,k in zip(ax,("AUROC","AP")):
    for i,m in enumerate(models):
        x=[vals(m,None,w,k)["point"] for w in ("image_equal","patient_equal")]
        a.plot([0,1],x,"o-",color=colors[i],lw=1.4,label=short[m],ms=4)
    a.set(xticks=(0,1),xticklabels=("Image-equal","Patient-equal"),ylabel=f"Macro {k}")
ax[1].legend(loc="best",fontsize=7)
save(f,"R05_estimands")
f,axes=plt.subplots(1,2,figsize=(9.2,3.2),layout="constrained")
for a,label in zip(axes,("Edema","Pleural Effusion")):
    r=[]
    for i,m in enumerate(models):
        for group in ("AP","PA"):
            p=vals(m,label,"image_equal","AUROC",group)
            r.append((short[m]+" "+group,p,colors[i]))
    forest(a,r,.5);a.set(xlabel="AUROC (95% marginal CI)",title=label)
save(f,"R07_projection_strata")
f,axes=plt.subplots(1,3,figsize=(11.1,3.1),layout="constrained")
label="Edema"
for k,m in enumerate(models):
    s=new["calibration"]["models"][m][label]
    bins=s["reliability"]
    axes[0].plot([r["mean_predicted"] for r in bins],[r["observed"] for r in bins],"o-",label=short[m],color=colors[k],ms=3)
    vals2=[r for r in s["selective"] if r["balanced_error"] is not None]
    axes[2].plot([r["actual_coverage"] for r in vals2],[r["balanced_error"] for r in vals2],"o-",color=colors[k],ms=3)
axes[0].plot([0,1],[0,1],":",color="#777")
axes[0].set(title="Reliability · occupied bins",xlabel="Mean probability",ylabel="Observed fraction")
axes[0].legend(fontsize=6)
forest(axes[1],[(short[m],new["calibration"]["models"][m][label]["skill"],colors[i]) for i,m in enumerate(models)])
axes[1].set(title="Skill against fit prevalence",xlabel="Brier skill (95% marginal CI)")
axes[2].set(title="Selective classification",xlabel="Achieved coverage",ylabel="Balanced error")
save(f,"R08_R10_calibration")
f,ax=plt.subplots(figsize=(8.1,3.0),layout="constrained")
groups=[.5,1,2,5,10,20,50];over=[1000,1000,120,120,120,120,120];valid=[61,21,63,117,120,120,120];cover=[50,21,54,106,114,116,114]
for title,values,color,mark in (("Interval yield",np.array(valid)/over,colors[0],"o"),
   ("Conditional coverage",np.array(cover)/valid,colors[3],"s"),("Unconditional success",np.array(cover)/over,colors[4],"^")):
    ax.plot(range(7),values,marker=mark,color=color,label=title)
ax.set(xticks=range(7),xticklabels=[f"{v:g}%" for v in groups],xlabel="Scenario prevalence (other conditions also vary)",ylabel="Fraction",ylim=(0,1.08))
ax.legend(fontsize=8)
save(f,"R17_statistical_assurance")
f,ax=plt.subplots(figsize=(8.1,2.8),layout="constrained")
labs=["Expected detection","Invalid acceptances\namong interpretable","Improper clean blocks","Inconclusive"]
for i,v in enumerate(([8,0,np.nan,6],[12,0,0,0])):
    ax.bar(np.arange(4)+(i-.5)*.35,v,.34,color=colors[i*3],label=("Earlier baseline","Audited candidate")[i])
ax.text(1.83,.75,"No earlier\ndenominator",ha="center",fontsize=7)
ax.set(xticks=range(4),xticklabels=labs,ylabel="Distinct cases",ylim=(0,14))
ax.legend()
save(f,"R18_integrity_challenge")
a=json.loads((evidence/"NIH_GPU_REPLAY_PROFILE.json").read_bytes());b=json.loads((evidence/"NIH_GPU_REPLAY_DIAGNOSTIC.json").read_bytes())
f,axes=plt.subplots(1,2,figsize=(8.6,2.85),layout="constrained")
x=[r["profiles"]["10"]["seconds"]-r["profiles"]["9"]["seconds"] for r in a["trials"]]
axes[0].bar(range(1,4),x,color=colors[0]);axes[0].axhline(0,color="#aaa");axes[0].set(xticks=(1,2,3),xlabel="Matched trial",ylabel="Ten minus nine (s)")
z=[max(r["profiles"]["10"]["image_to_member_max_absolute_delta"] for r in j["trials"]) for j in (a,b)]
axes[1].bar(("Off-configuration","Historical runtime"),z,color=[colors[4],colors[0]])
axes[1].axhline(a["atol"],color="#666",ls="--",label="Predeclared tolerance")
axes[1].set(ylabel="Maximum absolute member drift");axes[1].legend(fontsize=7)
save(f,"R15_R19_runtime")
for key,name in {"R06_reference":"reference-sensitivity","R12_matched_APPA":"matched-projection-sensitivity",
                  "R16_spatial":"figure_3_spatial","R_bootstrap":"figure_1_bootstrap_endpoints",
                  "R20_coverage_prior":"evidence-availability"}.items():
    for ext in ("pdf","svg","png"):
        p=old/f"{name}.{ext}"
        if p.exists():shutil.copyfile(p,dest/f"{key}.{ext}")

# Gradient and robustness summaries use only frozen export measurements.
registry=old.parent/"observatory"/"LIMITATION_EVIDENCE_REGISTER.json"
records=json.loads(registry.read_bytes())["records"]
f,ax=plt.subplots(1,2,figsize=(9.1,3.35),layout="constrained")
for i,m in enumerate(models[:2]):
    rr=[r for r in records if r["cohort"]=="pilot" and r["dimension"]=="acquisition" and r["model"]==m
        and r["metric"]=="AUROC change" and r["label"]=="Edema"]
    for j,r in enumerate(rr):
        ax[0].plot(r["point_estimate"],i*4+j,"o",color=colors[i],ms=4)
    if rr:
        for j,r in enumerate(rr):
            ax[0].text(0.02,i*4+j,r["experimental_condition"][:28],ha="left",va="center",transform=ax[0].get_yaxis_transform(),fontsize=6)
ax[0].axvline(0,color="#888",ls="--")
ax[0].set(xlabel="Edema AUROC change",title="Archived intensity attenuation",yticks=())
border=json.loads((evidence/"NIH_BORDER_CONTROL_REPLICATION.json").read_bytes())
keyrows=[]
for i,m in enumerate(("medclip","cxr_clip")):
    r=border["models"][m]["location_contrast"]["Atelectasis"]
    keyrows.append((short[m],{"point":r["signed_mean"],"interval":r["interval"]["interval"]},colors[i]))
forest(ax[1],keyrows)
ax[1].set(xlabel="Paired change in atelectasis score",title="Opposite marker corners")
save(f,"R11_acquisition_interventions")
prompt=[r for r in records if r["cohort"]=="prompt_holdout" and r["dimension"]=="prompts"
        and r["metric"]=="paired AUROC difference" and r["label"]=="Cardiomegaly"
        and r["point_estimate"] is not None and r["model"]=="medclip"]
if prompt:
    f,ax=plt.subplots(figsize=(8.1,2.65),layout="constrained")
    forest(ax,[(r["experimental_condition"].replace("_"," "),{"point":r["point_estimate"],"interval":r["interval"]},colors[i%6])
               for i,r in enumerate(prompt)])
    ax.set(xlabel="Paired AUROC change",title="MedCLIP prompt alternatives · cardiomegaly")
    save(f,"R13_prompt_sensitivity")
e=json.loads((evidence/"NIH_ENSEMBLE_BENEFIT_COST.json").read_bytes())
f,ax=plt.subplots(1,2,figsize=(9.2,3.4),layout="constrained")
for i,l in enumerate(labels):
    for j,(name,z) in enumerate(e["score_construction_contrasts"][l]["alternatives"].items()):
        q=z["AUROC"]; y=i+(j-.5)*.22
        if q["interval"]:ax[0].hlines(y,*q["interval"],color=colors[j],lw=1.5)
        ax[0].scatter(q["point"],y,color=colors[j],s=16,label=name if not i else None)
    values=[v[l]["AUROC"] for v in e["full_test_leave_one_member_out_descriptive"].values()]
    ax[1].plot(values,[i]*len(values),"o",ms=3,color=colors[2],alpha=.65)
for a,title in zip(ax,("Aggregation alternatives","Ten individual member omissions")):
    a.set(yticks=range(len(labels)),yticklabels=labels,xlabel="AUROC difference",title=title)
    a.invert_yaxis();a.axvline(0,color="#888",ls="--",lw=.8)
ax[0].legend(fontsize=7)
save(f,"R14_ensemble_sensitivity")
