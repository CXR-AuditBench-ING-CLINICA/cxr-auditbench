"""Plot the separate all-six expert-reference and metadata experiments."""
import sys,json
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D

p,d=map(Path,sys.argv[1:])
data=json.loads(p.read_bytes())
models=("mimic_ch","mimic_nb","chexzero_single","chexzero_published_ensemble_10","medclip","cxr_clip")
names=("XRV-CH","XRV-NB","CZ1","CZ10","MedCLIP","CXR-CLIP")
colors=("#177f7d","#6a9142","#193c88","#627ace","#cd6847","#8a538c")
plt.rcParams.update({"font.size":9,"axes.spines.top":False,"axes.spines.right":False,"pdf.fonttype":42})

def save(fig,name):
    for ext in ("pdf","svg","png"):fig.savefig(d/f"{name}.{ext}",bbox_inches="tight",dpi=300)
    plt.close(fig)

def point(ax,idx,v,color):
    ax.plot(v["point"],idx,"o",color=color,ms=4,mfc=color if v["interval"] else "white")
    if v["interval"]:ax.hlines(idx,*v["interval"],color=color,lw=1.5)

f,ax=plt.subplots(1,3,figsize=(10.8,3.2),layout="constrained",sharey=True)
for a,l in zip(ax,("Atelectasis","Consolidation","Edema")):
    b=data["expert"]["findings"][l]
    for i,m in enumerate(models):
        row=b["models"][m]["AUROC"]
        point(a,i,{"point":row["delta"],"interval":row["interval"]},colors[i])
    a.axvline(0,color="#888",ls="--",lw=.8);a.set(yticks=range(6),yticklabels=names,
     title=l+"\nExpert / weak positive patients: "+str(b["class_support"]["expert"]["positive"])+" / "+str(b["class_support"]["weak"]["positive"]),
     xlabel="Expert minus weak AUROC")
ax[0].invert_yaxis()
save(f,"R06_six_reference")
f,axes=plt.subplots(1,2,figsize=(9.7,3.6),layout="constrained",sharey=True)
for ax,l in zip(axes,("Edema","Pleural Effusion")):
    for i,(k,group) in enumerate(data["subgroups"].items()):
        n=group["findings"][l]["positive_patients"]
        for j,m in enumerate(models):
            y=i+.10*(j-2.5)
            point(ax,y,group["findings"][l]["models"][m]["AUROC"],colors[j])
    ax.axvline(.5,color="#888",ls="--",lw=.8)
    ax.set(yticks=range(5),yticklabels=[k.replace("_"," ") for k in data["subgroups"]],xlabel="AUROC",title=l)
axes[0].invert_yaxis()
axes[1].legend(handles=[Line2D([],[],marker="o",linestyle="",color=c,label=n) for c,n in zip(colors,names)],fontsize=6)
save(f,"R07_recorded_subgroups")
f,axes=plt.subplots(1,2,figsize=(9.6,3.5),layout="constrained",sharey=True)
for ax,l in zip(axes,("Edema","Cardiomegaly")):
    for i,m in enumerate(models):
        point(ax,i,data["matched"]["models"][m][l],colors[i])
    ax.set(yticks=range(6),yticklabels=names, title=l,xlabel="Mean AP minus PA in native score units")
    ax.axvline(0,color="#888",ls="--",lw=.8)
axes[0].invert_yaxis();save(f,"R12_six_matched")
