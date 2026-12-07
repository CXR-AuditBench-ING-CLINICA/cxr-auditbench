"""Render stand-alone publication panels from aggregate evidence only."""
import json
from pathlib import Path
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

root = Path(sys.argv[1])
folder = root/"figures"
folder.mkdir(exist_ok=True)
plt.rcParams.update({"font.size":10,"axes.spines.top":False,"axes.spines.right":False,"pdf.fonttype":42})
colors = ["#15605c","#76433a"]


def load(name):
    return json.loads((root/"evidence"/name).read_bytes())


def save(fig, name):
    for suffix in ("pdf","png"):
        fig.savefig(folder/f"{name}.{suffix}",dpi=300,bbox_inches="tight")
    plt.close(fig)


signals = load("NIH_BOOTSTRAP_STABILITY.json")
data = signals["comparisons"]["chexzero_published_ensemble_10/chexzero_single"]["Edema"]["AUROC"]
fig,ax = plt.subplots(figsize=(7,3.3),layout="constrained")
for i,(name,row) in enumerate(zip(("Frozen: 2,000","Seed 260127","Seed 260129","Pooled: 40,000"),
                                  (data["replay"],*data["independent_runs"],data["pooled_40000"]))):
    lo,hi = row["interval"]
    ax.hlines(i,lo,hi,color=colors[0],lw=1.7)
    for point,band in zip((lo,hi),row["endpoint_monte_carlo_95_bands"]):
        ax.hlines(i,*band,color=colors[1],lw=4,alpha=.65)
        ax.plot(point,i,"|",color="#152a29",markersize=12)
ax.set_yticks(range(4),["Frozen: 2,000","Seed 260127 (20,000)","Seed 260129 (20,000)","Pooled: 40,000"])
ax.invert_yaxis()
ax.axvline(0,color="#65706f",ls="--",lw=1)
ax.set_xlabel("Paired AUROC difference · edema")
ax.set_title("CheXzero ensemble versus single checkpoint")
save(fig,"figure_1_bootstrap_endpoints")

data = load("NIH_PROJECTION_SHIFT_RECOGNITION.json")
fig,axes = plt.subplots(1,2,figsize=(8.1,2.9),layout="constrained",sharey=True)
for j,(field,clabel,title) in enumerate((
    ("recognition_auc","auc_uncertainty","All images · 25,530"),
    ("matched_AP_higher_entropy_concordance","matched_uncertainty","Matched pairs · 4,223"))):
    ax=axes[j]
    for i,(model,row) in enumerate(data["models"].items()):
        lo,hi=row[clabel]["interval"]
        ax.hlines(i,lo,hi,color=colors[i],lw=2)
        ax.plot(row[field],i,"o",color=colors[i])
    ax.set_xlim(.48,.82)
    ax.axvline(.5,color="#65706f",ls="--",lw=1)
    ax.set_yticks([0,1],["XRV MIMIC CheXpert","XRV MIMIC NegBio"])
    ax.set_xlabel("AUROC" if j==0 else "Within-pair concordance")
    ax.set_title(title)
axes[0].invert_yaxis()
save(fig,"figure_2_projection")

data=load("NIH_SPATIAL_EXPANSION.json")["models"]
fig,axes=plt.subplots(1,2,figsize=(8.9,3.1),layout="constrained",sharey=True)
for j,(field,title) in enumerate((("mass_minus_area_matched_translation","Box mass minus spatial control"),
                                   ("trained_minus_reset_mass_enrichment","Mass enrichment minus reset control"))):
    ax=axes[j]
    for i,label in enumerate(data["mimic_ch"]):
        for k,model in enumerate(data):
            row=data[model][label]["metrics"][field]
            y=i+(k-.5)*.23
            if row["interval"] is not None:
                ax.hlines(y,*row["interval"],color=colors[k],lw=2)
            ax.plot(row["point"],y,"o",color=colors[k])
    ax.set_yticks(range(3),list(data["mimic_ch"]))
    ax.set_xlabel("Difference in attribution-mass fraction")
    ax.set_title(title,fontsize=10)
    ax.axvline(0,color="#65706f",ls="--",lw=1)
axes[0].invert_yaxis()
axes[1].plot([],[],"o",color=colors[0],label="XRV MIMIC CheXpert")
axes[1].plot([],[],"o",color=colors[1],label="XRV MIMIC NegBio")
axes[1].legend(loc="upper center",bbox_to_anchor=(.5,-.25),frameon=False,fontsize=8)
save(fig,"figure_3_spatial")
