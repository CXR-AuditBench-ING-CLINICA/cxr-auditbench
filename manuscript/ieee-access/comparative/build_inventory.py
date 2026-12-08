"""Generate coverage, source links and compact display tables from aggregate artifacts."""
import csv, hashlib, json, re, sys
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.colors import ListedColormap
import numpy as np

root, prior, source = map(Path,sys.argv[1:])
modelkeys=("mimic_ch","mimic_nb","chexzero_single","chexzero_published_ensemble_10","medclip","cxr_clip")
short=("XRV-CH","XRV-NB","CZ1","CZ10","MedCLIP","CXR-CLIP")
spec=[
("Common discrimination (image and patient)",[1]*6,"NIH_SIX_CONFIGURATION_SECONDARY.json"),
("Prespecified paired contrasts",[1,1,1,1,1,1],"COMMON_COHORT_BENCHMARK_RESULTS.json; NIH_EXPANDED_BENCHMARK_RESULTS.json"),
("Matched weak versus expert",[1]*6,"NIH_SIX_CONFIGURATION_REFERENCE_SUBGROUP.json"),
("AP and PA strata",[1]*6,"NIH_SIX_CONFIGURATION_SECONDARY.json"),
("Age and sex strata (edema and effusion)",[2]*6,"NIH_SIX_CONFIGURATION_REFERENCE_SUBGROUP.json"),
("Matched AP/PA change",[1]*6,"NIH_SIX_CONFIGURATION_REFERENCE_SUBGROUP.json"),
("Projection recognition inside NIH",[1,1,0,0,0,0],"NIH_PROJECTION_SHIFT_RECOGNITION.json"),
("Fixed-fit probability and abstention",[1]*6,"NIH_SIX_CONFIGURATION_SECONDARY.json"),
("Calibration refit uncertainty",[1,1,0,0,0,0],"NIH_CALIBRATION_REFIT_UNCERTAINTY.json"),
("Attenuation and native-codec comparisons",[2,2,2,2,2,2],"Archive001 attenuation and archive003 prompt-acquisition; distinct protocols"),
("Controlled border intervention",[0,0,0,0,1,1],"NIH_BORDER_CONTROL_REPLICATION.json"),
("Prompt sensitivity",[4,4,1,1,1,1],"prompt-acquisition-holdout.json; chexzero-ensemble-acquisition.json"),
("Ensemble construction and member effects",[4,4,4,1,4,4],"NIH_ENSEMBLE_BENEFIT_COST.json"),
("Spatial localization and classifier reset",[2,2,0,0,0,0],"NIH_SPATIAL_EXPANSION.json; unavailable labels and inconclusive intervals remain visible"),
("Pleural effusion box support, original pilot",[3,3,0,0,0,0],"NIH_ATTRIBUTION_LOCALIZATION.json; one patient per model"),
("Matched nine/ten time and historical replay",[4,4,4,1,4,4],"NIH_GPU_REPLAY_PROFILE.json; NIH_GPU_REPLAY_DIAGNOSTIC.json"),
("Independent external validation",[0]*6,"EXTERNAL_ADMISSION.md"),
("Clinical pathology counterfactual",[0]*6,"Unexecuted; semantics and custody unresolved"),
("Segmentation for available classification outputs",[4]*6,"No admitted mask outputs"),
]
tokens={0:"NOT_EXECUTED",1:"MEASURED",2:"PARTIAL",3:"INSUFFICIENT_STATISTICAL_EVIDENCE",4:"NOT_APPLICABLE"}
with (root/"MODEL_EXPERIMENT_COVERAGE.csv").open("w",encoding="utf-8",newline="") as f:
    w=csv.writer(f);w.writerow(["model","experiment","applicable","status","source"])
    for name,cols,ref in spec:
        for m,key in zip(modelkeys,cols):
            w.writerow([m,name,key!=4,tokens[key],ref])
table=r"""\begin{table*}[!t]
\centering
\caption{Cross-configuration experimental coverage. M=measured; P=partially evaluated; I=insufficient statistical evidence; U=unexecuted; N=not applicable to the configured output. Coverage describes evidence availability.}
\label{tab:coverage}
\footnotesize
\begin{tabular}{lcccccc}
\toprule
Experiment & XRV-CH & XRV-NB & CZ1 & CZ10 & MedCLIP & CXR-CLIP\\
\midrule
"""
for name,cols,_ in spec:
    table+=name+" & "+" & ".join("UMPIN"[k] for k in cols)+r"\\"+"\n"
table+=r"\bottomrule\end{tabular}\end{table*}"+"\n"
(source/"tables/reconstruction_coverage.tex").write_text(table,encoding="utf-8")
fig,ax=plt.subplots(figsize=(8.6,4.35),layout="constrained")
ax.imshow([s[1] for s in spec],aspect="auto",cmap=ListedColormap(["#eceff1","#82bdb3","#efd08c","#df9b91","#b4b9c9"]),vmin=-.5,vmax=4.5)
ax.set(xticks=range(6),xticklabels=short,yticks=range(len(spec)),yticklabels=[s[0] for s in spec])
ax.tick_params(labelsize=7.7)
for i,(_,v,_) in enumerate(spec):
    for j,s in enumerate(v):
        ax.text(j,i,"UMPIN"[s],ha="center",va="center",fontsize=8,color="#12242c")
for ext in ("pdf","svg","png"):fig.savefig(source/"figures"/f"R20_model_coverage.{ext}",bbox_inches="tight",dpi=300)
plt.close(fig)

secondary=json.loads((root/"NIH_SIX_CONFIGURATION_SECONDARY.json").read_bytes())
body=[]
for m,name in zip(modelkeys,short):
    g=secondary["strata"]["All"]["models"][m]
    for l,item in g["findings"].items():
        def fmt(x):
            return "{:.4f} [{:.4f}, {:.4f}]".format(x["point"],*x["interval"])
        body.append([name,l,str(item["positive_patients"]),fmt(item["image_equal"]["AUROC"]),fmt(item["image_equal"]["AP"]),
                     fmt(item["patient_equal"]["AUROC"]),fmt(item["patient_equal"]["AP"])])
out=[]
for start in (0,15):
    out.append(r"\begin{table*}[!t]\centering\footnotesize\caption{Secondary all-six estimates, 97.5\% marginal cluster intervals.}"
        r"\begin{tabular}{@{}llrllll@{}}\toprule Model & Finding & P & Image AUROC & Image AP & Patient AUROC & Patient AP\\\midrule"+
        "\n"+"\n".join(" & ".join(row)+r"\\" for row in body[start:start+15])+
        r"\bottomrule\end{tabular}\end{table*}")
(source/"tables/reconstruction_secondary.tex").write_text("\n".join(out)+"\n",encoding="utf-8")
old=(source/"tables/primary.tex").read_text(encoding="utf-8")
(source/"tables/reconstruction_primary.tex").write_text(old.split(r"\end{table*}",2)[0]+r"\end{table*}"+"\n"+
     old.split(r"\end{table*}",2)[1]+r"\end{table*}"+"\n",encoding="utf-8")
map_paths={
"M1":"APPROVED_SCOPE_ALIGNMENT.md; observatory/build.py","M2":"registry/lineage.csv; pinned model adapters",
"M3":"COMMON_COHORT_BENCHMARK_RESULTS.json","M4":"COMMON_COHORT_BENCHMARK_RESULTS.json; compare_six.py",
"M5":"STATISTICAL_ASSURANCE_EXPANDED.md; compare_six.py","M6":"BENCHMARK_INTEGRITY_CHALLENGE_REPORT.md",
"M7":"prompt-acquisition-holdout.json; NIH_BORDER_CONTROL_REPLICATION.json",
"M8":"NIH_SIX_CONFIGURATION_SECONDARY.json; NIH_CALIBRATION_REFIT_UNCERTAINTY.json","M9":"NIH_SPATIAL_EXPANSION.json",
"M10":"NIH_GPU_JOB_ACCOUNTING.txt; NIH_GPU_REPLAY_PROFILE.json","M11":"FINAL_RELEASE_EVIDENCE_VERIFICATION.json",
"R01":"NIH_SIX_CONFIGURATION_SECONDARY.json","R02":"NIH_SIX_CONFIGURATION_SECONDARY.json","R03":"NIH_SIX_CONFIGURATION_SECONDARY.json",
"R04":"COMMON_COHORT_BENCHMARK_RESULTS.json","R05":"NIH_SIX_CONFIGURATION_SECONDARY.json",
"R06":"EXPERT_REFERENCE_BENCHMARK.json","R07":"NIH_SIX_CONFIGURATION_SECONDARY.json","R08":"NIH_SIX_CONFIGURATION_SECONDARY.json",
"R09":"NIH_CALIBRATION_REFIT_UNCERTAINTY.json","R10":"NIH_SIX_CONFIGURATION_SECONDARY.json",
"R11":"LIMITATION_EVIDENCE_REGISTER.json; NIH_BORDER_CONTROL_REPLICATION.json","R12":"NIH_MATCHED_PROJECTION_SCORE_CHANGE.json",
"R13":"LIMITATION_EVIDENCE_REGISTER.json; prompt-acquisition-holdout.json","R14":"NIH_ENSEMBLE_BENEFIT_COST.json",
"R15":"NIH_GPU_REPLAY_PROFILE.json","R16":"NIH_SPATIAL_EXPANSION.json","R17":"STATISTICAL_ASSURANCE_EXPANDED.md",
"R18":"BENCHMARK_INTEGRITY_CHALLENGE_REPORT.md","R19":"NIH_GPU_REPLAY_PROFILE.json; NIH_GPU_REPLAY_DIAGNOSTIC.json",
"R20":"MODEL_EXPERIMENT_COVERAGE.csv"}
with (root/"FIGURE_TABLE_SOURCE_INVENTORY.csv").open("w",encoding="utf-8",newline="") as f:
    w=csv.writer(f);w.writerow(["file","sha256","evidence_or_code_source"])
    for path in sorted([*source.glob("figures/M*.pdf"),*source.glob("figures/R*.pdf"),*source.glob("tables/reconstruction_*.tex")]):
        name=path.stem; ids=re.findall(r"[MR]\d+",name)
        w.writerow([path.relative_to(source).as_posix(),hashlib.sha256(path.read_bytes()).hexdigest(),
                    " ; ".join(map_paths[k] for k in ids if k in map_paths) if ids else
                    "NIH_SIX_CONFIGURATION_SECONDARY.json; COMMON_COHORT_BENCHMARK_RESULTS.json; model coverage inventory"])
