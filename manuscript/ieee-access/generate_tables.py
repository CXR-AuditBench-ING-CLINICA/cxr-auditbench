"""Format existing aggregate observations as IEEE manuscript tables and figures."""
import json
from pathlib import Path
import shutil
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

release, companion, root = map(Path, sys.argv[1:])
register = json.loads((release / "LIMITATION_EVIDENCE_REGISTER.json").read_bytes())
rows = register["records"]
models = {"mimic_ch": "XRV-CH", "mimic_nb": "XRV-NB", "chexzero_single": "CZ1",
          "chexzero_published_ensemble_10": "CZ10", "medclip":"MedCLIP", "cxr_clip":"CXR-CLIP"}
labels = list(register["labels"])
tables = root/"tables"
figures = root/"figures"


def tex(s):
    return str(s).translate(str.maketrans({"−":"-", "–":"--", "—":"--", "·":" / ", "Δ":"delta",
        "%":r"\%","&":r"\&","_":r"\_","#":r"\#","$":r"\$","{":r"\{","}":r"\}"}))


def number(x):
    if x is None:
        return "--"
    if x == 0:
        return "0"
    if abs(x) < .0005:
        return f"{x:.2e}"
    if abs(x) > 1000:
        return f"{x:,.0f}"
    return f"{x:.4f}"


def make_table(title, headers, body, colspec, label=None, wide=False, small=False):
    env = "table*" if wide else "table"
    lines = [f"\\begin{{{env}}}[!t]", "\\centering", "\\caption{" + tex(title) + "}"]
    if label:
        lines.append("\\label{"+label+"}")
    lines.extend(["\\scriptsize" if small else "\\footnotesize", r"\begin{tabular}{" + colspec + "}",r"\toprule",
                  " & ".join(headers) + r"\\", r"\midrule"])
    lines.extend(" & ".join(str(x) for x in row)+r"\\" for row in body)
    lines.extend([r"\bottomrule",r"\end{tabular}","\\end{"+env+"}"])
    return "\n".join(lines)+"\n"


def entry(r):
    ci = r["interval"]
    value = number(r["point_estimate"])
    if ci:
        value += f" [{number(ci[0])}, {number(ci[1])}]"
    return value


primary=[]
lookup={(r["model"],r["label"],r["metric"]):r for r in rows
        if r["cohort"]=="expanded" and r["dimension"]=="discrimination" and r["metric"] in ("AUROC","AP")}
for label in labels:
    vals=[]
    for model in models:
        vals.append(" / ".join(number(lookup[model,label,k]["point_estimate"]) for k in ("AUROC","AP")))
    a=lookup["mimic_ch",label,"AUROC"]["support"]
    primary.append([label, f'{a["positive_patients"]}/{a["negative_patients"]}', f'{100*a["prevalence"]:.2f}']+vals)
macro=["Macro mean","--","--"]
for model in models:
    macro.append(" / ".join(number(sum(lookup[model,l,k]["point_estimate"] for l in labels)/len(labels)) for k in ("AUROC","AP")))
primary.append(macro)
out=make_table("Official NIH test. AUROC / AP. P and N are patients with a positive or negative image; they can overlap.",
    ["Finding","P / N",r"Prev. (\%)",*models.values()],primary,r"@{}lrr" + "c"*6 + "@{}","tab:primary",wide=True)
out+=make_table("Closest related-work capabilities and limits of the comparison.",
    ["Framework","Verified overlap","Scope of this comparison"],[
    ("TorchXRayVision","Cohort/model interfaces and domain shift","Reference and configuration identity"),
    ("CheXbench","Shared chest-radiograph evaluation tasks","Different task estimands"),
    ("MedPerf","Container and site benchmark provenance","Different execution model"),
    ("MEDFAIR","Subgroup tests on standard tasks","Different scientific endpoints"),
    ("SUDO","Evaluation under incomplete target labels","Different proxy estimand"),
    ("CheXlocalize","Expert spatial references","Localization versus prediction fidelity"),
    ("scikit-learn","AUROC and AP","Same-input numerical agreement")],r"lp{.31\textwidth}p{.32\textwidth}","tab:comparison",wide=True)
paired=[r for r in rows if r["cohort"]=="expanded" and r["dimension"]=="uncertainty" and
        r["metric"] in ("paired AUROC difference","paired AP difference") and r["interval"]]
out+=make_table("Common-cohort paired estimates. Intervals retain their original confidence levels.",
 ["Pair / finding","Metric","Estimate and interval","Level"],[
 (tex(models[r["model"]]+"/"+models[r["comparator"]]+" / "+r["label"]),tex(r["metric"].replace("paired ","").replace(" difference","")),entry(r),rf'{100*r["confidence_level"]:.1f}\%')
 for r in paired if r["comparator"] in models],r"lp{.13\textwidth}rl","tab:primary-pairs",wide=True)
(tables/"primary.tex").write_text(out,encoding="utf-8",newline="\n")

block=[]
phase = [
("Primary test estimates by finding and configuration", {"expanded"},{"discrimination"}),
("Archive002 original-model and CheXzero-shard comparison", {"archive002","archive002_chex_shard"},{"discrimination","uncertainty"}),
("Patient-equal sensitivity", {"expanded"},{"estimand"}),
("Expert reference and weak-reference sensitivity", {"expanded","pilot"},{"reference"}),
("Subgroup heterogeneity and projection contrasts", {"expanded"},{"subgroups"}),
("Bootstrap numerical stability and endpoint noise", {"nih_bootstrap_mc"},{"uncertainty"}),
("Calibration against weak references", {"expanded","nih_calibration_refit"},{"calibration"}),
("Conditional selective risk and coverage", {"expanded"},{"abstention"}),
("Holdout prompts, score semantics and acquisition", {"prompt_holdout"},{"prompts","acquisition"}),
("Real acquisition projection and artifact recognition", {"nih_projection_full","nih_projection_matched","nih_matched_projection_scores"},{"ood","acquisition"}),
("Border marker controls and spatial fidelity", {"nih_border_replication","nih_box_controls","nih_expanded_box_controls"},{"attribution","shortcuts"}),
("Alternative ensemble aggregation and member omission", {"nih_ensemble_construction","nih_ensemble_omission"},{"prompts","efficiency"}),
("Matched GPU profile, clean replay and metric oracle", {"nih_gpu_replay_profile","nih_gpu_historical_runtime","nih_metric_oracle"},{"efficiency","reproducibility"}),
("Device drift and throughput", {"fixture","expanded"},{"reproducibility","efficiency"}),
]
def brief_condition(r):
    text = r["experimental_condition"]
    if text.startswith("Omit ") and len(text)>20:
        text=text[:17]
    return text
for title,cohorts,dimensions in phase:
    selected = [r for r in rows if r["cohort"] in cohorts and r["dimension"] in dimensions and r["point_estimate"] is not None]
    if title.startswith("Primary test"):
        selected = [r for r in selected if r["metric"] in ("AUROC","AP")]
    if title.startswith("Archive002"):
        selected = [r for r in selected if r["dimension"] == "uncertainty"]
    if title.startswith("Expert reference"):
        selected = [r for r in selected if r["metric"] in ("AP expert minus weak", "AUROC expert minus weak",
                                                           "paired AUROC difference")]
    if title.startswith("Subgroup"):
        selected = [r for r in selected if r["metric"] in ("paired AUROC difference", "AP minus PA paired AUC",
                                                           "paired macro-AUROC difference")]
    if title.startswith("Calibration"):
        selected = [r for r in selected if "brier" in r["metric"].lower() and
                    ("skill" in r["metric"].lower() or r["cohort"] == "nih_calibration_refit")]
    if title.startswith("Conditional"):
        selected = [r for r in selected if r["label"] == "Edema" or "increase" in r["metric"]]
    if title.startswith("Holdout"):
        selected = [r for r in selected if "paired" in r["metric"]]
    if title.startswith("Alternative"):
        selected = [r for r in selected if "AUROC" in r["metric"] or r["cohort"] == "nih_ensemble_construction"]
    if title.startswith("Bootstrap"):
        selected = [r for r in selected if "Pooled" in r["experimental_condition"] or
                    (r["label"] == "Edema" and "endpoint" not in r["metric"])]
    for start in range(0,len(selected),22):
        data=[]
        for r in selected[start:start+22]:
            model=models[r["model"]]
            if r["comparator"] in models:
                model+="/"+models[r["comparator"]]
            n=r["support"]["patients"]
            data.append([tex(model),tex(f'{r["label"]} / {r["metric"]}'),tex(brief_condition(r)),entry(r),
                         "--" if n is None else str(n), "--" if r["interval"] is None else f'{100*r["confidence_level"]:.1f}'])
        block.append(make_table(f"{title}, panel {1+start//22}. n denotes patients; C is interval confidence in percent.",
                           ["Model","Finding / metric","Contrast or condition","Estimate [interval]","n","C"],
                           data,r"p{.10\textwidth}p{.192\textwidth}p{.27\textwidth}p{.19\textwidth}rr",
                           wide=True))
(tables/"comprehensive.tex").write_text("\n\\clearpage\n".join("".join(block[i:i+4]) for i in range(0,len(block),4)),encoding="utf-8",newline="\n")
supply = [panel for panel in block if any(key in panel for key in
    ("Numerical","Monte Carlo","Bootstrap","GPU","omission","Expert reference","Spatial","spatial","Device drift","Archive002"))]
(tables/"supplementary.tex").write_text("\n\\clearpage\n".join("".join(supply[i:i+4]) for i in range(0,len(supply),4)),
    encoding="utf-8",newline="\n")

fig, ax=plt.subplots(figsize=(8.5,2.55),layout="constrained")
ax.set_xlim(0,1); ax.set_ylim(0,1); ax.axis("off")
for i,(name,desc) in enumerate((("I. Registry and admission","Release, checkpoint, mapping\nEligibility and custody"),
    ("II. Evaluation engine","Keyed inference, estimands\nPaired uncertainty and controls"),
    ("III. Scientific evidence","Verified register and figures\nModel Audit Cards and Observatory"))):
    x=.16+i*.34
    ax.text(x,.56,name,ha="center",weight="bold",fontsize=10)
    ax.text(x,.35,desc,ha="center",va="center",fontsize=8.5)
    from matplotlib.patches import FancyBboxPatch
    ax.add_patch(FancyBboxPatch((x-.149,.20),.298,.47,boxstyle="round,pad=.004,rounding_size=.02",facecolor="#eaf5f2",edgecolor="#37706b"))
    if i<2:
        ax.annotate("",xy=(x+.193,.44),xytext=(x+.15,.44),arrowprops=dict(arrowstyle="->",color="#37706b"))
for ext in ("pdf","svg","png"):
    fig.savefig(figures/f"framework.{ext}",dpi=300)
plt.close(fig)
for p in (companion/"figures").glob("figure_*"):
    if p.is_file():
        shutil.copyfile(p,figures/p.name)
for name in ("expanded-discrimination","expanded-average-precision","edema-risk-coverage","weak-calibration",
             "weak-brier-skill","reference-sensitivity","subgroup-performance","support-heatmap","device-drift",
             "evidence-availability","matched-projection-sensitivity","ensemble-matched-time","metric-oracle-audit"):
    for ext in ("pdf","png","svg"):
        p=release/"SCIENTIFIC_FIGURES"/f"{name}.{ext}"
        if p.is_file():
            shutil.copyfile(p,figures/p.name)


fig, axes = plt.subplots(1, 2, figsize=(7.3, 2.9), layout="constrained")
for r in rows:
    if r["cohort"] != "expanded" or r["label"] != "Edema" or r["dimension"] != "discrimination" or not r.get("series"):
        continue
    a = axes[0 if r["metric"] == "ROC curve" else 1]
    xy = r["series"]
    a.plot([v["x"] for v in xy], [v["y"] for v in xy], label=models[r["model"]])
axes[0].plot([0, 1], [0, 1], color="#999", ls="--", linewidth=.8)
axes[0].set(xlabel="False-positive rate", ylabel="True-positive rate", title="ROC")
axes[1].set(xlabel="Recall", ylabel="Precision", title="Precision--recall")
axes[1].legend(loc="upper right", fontsize=8)
for ext in ("pdf", "svg", "png"):
    fig.savefig(figures / f"edema-roc-pr.{ext}", dpi=300)
plt.close(fig)
