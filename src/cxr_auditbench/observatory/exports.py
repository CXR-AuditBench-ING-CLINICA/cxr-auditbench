"""Offline publication figures and report exports sourced from the evidence register."""
from collections import defaultdict
import csv
from html import escape
import io
import json
from pathlib import Path

from .register import MODELS, canonical
from .sources import hash_bytes

def save_json(path,value):
    path.write_bytes(canonical(value)+b"\n")

def write_tables(directory, register):
    directory.mkdir()
    columns=("evidence_id","cohort","model","label","dimension","metric","point_estimate",
             "interval","confidence_level","support","bootstrap","estimand","reference","protocol_sha256",
             "measurement_availability","statistical_sufficiency","decision_status","sources")
    if any("engineering_replay" in record for record in register["records"]):
        columns += ("scientific_decision_eligibility", "engineering_replay")
    with (directory/"evidence.csv").open("w",encoding="utf-8",newline="") as stream:
        writer=csv.writer(stream)
        writer.writerow(columns)
        for record in register["records"]:
            writer.writerow([json.dumps(v,ensure_ascii=False) if isinstance(v,(list,dict)) else v
                             for v in (record.get(k) for k in columns)])
    def tex(value):
        mapping = {"\\":r"\textbackslash{}", "&":r"\&","%":r"\%","_":r"\_","#":r"\#","{":r"\{","}":r"\}","$":r"\$"}
        return "".join(mapping.get(char,char) for char in str(value))

    with (directory/"paired_label_intervals.tex").open("w",encoding="utf-8") as stream:
        eol=" "+chr(92)*2+"\n"
        stream.write(r"\begin{tabular}{lllrrrr}"+"\n"+r"\hline"+"\n")
        stream.write("Cohort & Finding & Contrast/estimand & Level & Difference & Lower & Upper"+eol)
        for row in register["records"]:
            if row["metric"]!="paired AUROC difference" or row["point_estimate"] is None:
                continue
            frame=row["cohort"]
            if frame not in ("archive002","archive002_chex_shard") and not (
                    frame=="expanded" and row["experimental_condition"] in
                    ("All eligible images","Frozen official-test Q95 JPEG derivative")):
                continue
            detail=(f"{row['model']} vs {row['comparator']}" if row["experimental_condition"]=="Frozen official-test Q95 JPEG derivative"
                    else row["estimand"])
            level=f"{row['confidence_level']:.1%}" if row["confidence_level"] is not None else "--"
            values=[tex(frame),tex(row["label"]),tex(detail),tex(level),f"{row['point_estimate']:.5f}"]
            values += [f"{n:.5f}" for n in row["interval"]] if row["interval"] else ["--","--"]
            stream.write(" & ".join(values)+eol)
        stream.write(r"\hline"+"\n"+r"\end{tabular}"+"\n")

def write_cards(directory, register):
    directory.mkdir()
    for model, title in MODELS.items():
        path=directory/model
        path.mkdir()
        rows=[r for r in register["records"] if r["model"]==model or r["comparator"]==model]
        by_dim=defaultdict(list)
        for row in rows:
            by_dim[row["dimension"]].append(row)
        card=dict(schema="cxr-observatory-audit-card-1",model=model,title=title,
                  dimensions={dim:dict(label=name, evidence=by_dim[dim],
                             measured_records=sum(r["measurement_availability"]=="AVAILABLE" for r in by_dim[dim]))
                              for dim,name in register["dimensions"].items()},
                  boundary="Research feasibility. Evaluate each dimension under its own evidence and decision rule.")
        if "release" in register:
            card["release"] = register["release"]
        save_json(path/"card.json",card)
        html=[f'<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>{escape(title)}</title><style>body{{font:16px system-ui;max-width:1040px;margin:2rem auto;padding:0 1rem}}section{{margin-bottom:1rem}}details{{padding:.75rem;background:#f0f6f7}}li{{margin:.4rem}}</style><h1>{escape(title)}</h1><p>{escape(card["boundary"])}</p>']
        md=[f"# {title}","",card["boundary"]]
        if "release" in card:
            html.append(f'<p>Evidence release {escape(card["release"])}</p>')
            md.extend([f'Evidence release {card["release"]}', ""])
        for dim in card["dimensions"].values():
            html.append(f'<section><details><summary>{escape(dim["label"])} · {dim["measured_records"]} measured</summary><ul>')
            md.extend(["",f'## {dim["label"]}',""])
            if not dim["evidence"]:
                html.append("<li>Unavailable under the current record.</li>")
                md.append("Unavailable under the current record.")
            for r in dim["evidence"]:
                estimate=r["point_estimate"]
                value=f"{estimate:.9g}" if estimate is not None else "aggregate series" if "series" in r else "unavailable"
                interval=f" · {r['confidence_level']:.1%} interval "+" to ".join(f"{x:.9g}" for x in r["interval"]) if r["interval"] else ""
                detail=(f'{r["label"]} · {r["metric"]} · {r["cohort"]} · {r["experimental_condition"]} · '
                        f'{value}{interval} · {r["statistical_sufficiency"]} · {r["decision_status"]}')
                if "engineering_replay" in r:
                    replay = r["engineering_replay"]
                    detail += (f' · Engineering replay {replay["status"]} · SLURM {replay["slurm_job_id"]}'
                               f' · per-member tolerance {replay["per_member_atol"]:.6g}')
                ref=r["sources"][0]
                provenance=f'{ref["name"]} {ref["pointer"]} · SHA256 {ref["sha256"]}'
                html.append(f'<li id="{r["evidence_id"]}">{escape(detail)}<br><small>{escape(provenance)}</small></li>')
                md.append(f'- {detail}. Evidence `{r["evidence_id"]}`. Source `{provenance}`.')
            html.append("</ul></details></section>")
        (path/"card.html").write_text("".join(html)+"</html>",encoding="utf-8")
        (path/"card.md").write_text("\n".join(md)+"\n",encoding="utf-8")

def write_figures(directory, register, sources, private):
    import numpy as np
    import matplotlib
    matplotlib.use("Agg")
    from matplotlib import pyplot as plt
    from matplotlib.patches import Rectangle
    directory.mkdir()
    matplotlib.rcParams.update({"font.family":"DejaVu Sans", "axes.spines.top":False, "axes.spines.right":False,
                                "axes.grid":True, "grid.alpha":0.2, "figure.dpi":110, "svg.fonttype":"none",
                                "axes.labelcolor":"#233b4a","text.color":"#1c3446"})
    figures=[]
    rows=register["records"]
    def select(**fields):
        return [r for r in rows if all(r.get(k)==v for k,v in fields.items())]
    def save(slug,title,fig,evidence,note):
        fig.suptitle(title,weight="bold",x=.08,ha="left",fontsize=14)
        fig.text(.08,.025,note,fontsize=8,color="#425667",wrap=True)
        fig.tight_layout(rect=(.035,.09,.98,.89))
        for ext in ("svg","png","pdf"):
            fig.savefig(directory/f"{slug}.{ext}",dpi=300 if ext=="png" else None)
        plt.close(fig)
        figures.append(dict(id=slug,title=title,evidence_ids=[r["evidence_id"] for r in evidence],note=note))
    for cohort, title in (("pilot","NIH archive001"),("expanded","NIH official test")):
        chosen=[r for r in select(cohort=cohort,dimension="discrimination",metric="AUROC")]
        fig,ax=plt.subplots(figsize=(9,4.6))
        for i,model in enumerate(dict.fromkeys(r["model"] for r in chosen)):
            group=[r for r in chosen if r["model"]==model]
            ax.scatter([r["label"] for r in group],[r["point_estimate"] for r in group],label=MODELS[model])
        ax.set(ylim=(0,1),ylabel="AUROC")
        ax.axhline(.5,color="#739096",ls="--")
        ax.legend(ncol=2,fontsize=8)
        save(f"{cohort}-discrimination",title+" · per-label discrimination",fig,chosen,
             "Image-equal ranking under NIH weak labels. Configurations have different score and acquisition contracts.")
    for cohort,title in (("archive002","Archive002 full partition"),("archive002_chex_shard","Archive002 CheXzero shard")):
        selected=select(cohort=cohort,dimension="uncertainty",metric="paired AUROC difference")
        fig,ax=plt.subplots(figsize=(8.4,4.6))
        for i,row in enumerate(selected):
            if row["point_estimate"] is not None:
                ax.scatter(row["point_estimate"],i,color="#187d74",marker="o" if row["interval"] else "x")
            if row["interval"]:
                ax.plot(row["interval"],[i,i],lw=2,color="#187d74")
        ax.axvline(0,color="#879ca8",ls="--")
        ax.set(yticks=range(len(selected)),yticklabels=[r["label"] for r in selected],xlabel="Paired AUROC difference")
        level=next(r["confidence_level"] for r in selected if r["confidence_level"])
        support_text=register["cohorts"][cohort]
        save(cohort+"-paired",title+" · paired estimates",fig,selected,
             f"{support_text['images']} images, {support_text['patients']} patients. {level:.0%} adjusted intervals when supported. × marks point only.")
    fig,ax=plt.subplots(figsize=(8,4.7))
    pairs=select(cohort="expanded",metric="paired AUROC difference",experimental_condition="All eligible images")
    for i,r in enumerate(pairs):
        lo,hi=r["interval"]
        value=r["point_estimate"]
        ax.plot([lo,hi],[i,i],lw=2,color="#0d7b75" if r["estimand"]=="Image-equal" else "#ba714b")
        ax.scatter([value],[i],color="#183e52",s=18)
    ax.axvline(0,ls="--",color="#78939b")
    ax.set(yticks=range(len(pairs)),yticklabels=[r["label"]+" · "+r["estimand"] for r in pairs],xlabel="Δ AUROC, mimic_ch − mimic_nb")
    save("paired-forest","NIH official test · estimand sensitivity",fig,pairs,
         f"Nominal {pairs[0]['confidence_level']:.1%} patient-clustered intervals. The two estimands weight patients differently.")
    for metric,slug,xlab,ylab in (
        ("ROC curve","nihtest-roc","False positive rate","True positive rate"),
        ("Precision–recall curve","nihtest-pr","Recall","Precision"),
        ("balanced error","edema-risk-coverage","Accepted fraction","Balanced error")):
        selection=select(cohort="expanded",label="Edema",metric=metric)
        fig,ax=plt.subplots(figsize=(7,4.2))
        for model in ("mimic_ch","mimic_nb"):
            points=[p for r in selection if r["model"]==model for p in r["series"]]
            ax.plot([p["x"] for p in points],[p["y"] for p in points],label=MODELS[model],
                    marker="o" if metric=="balanced error" else None)
        if metric.startswith("Precision"):
            ax.axhline(selection[0]["support"]["prevalence"],ls="--",color="#78939b",label="Weak-label prevalence")
        ax.set(xlim=(0,1),ylim=(0,1 if metric!="balanced error" else .6),xlabel=xlab,ylabel=ylab)
        ax.legend(fontsize=8)
        save(slug,f"NIH official test · Edema {metric}",fig,selection,"Research-only weak reference. Curves use aggregate vertices and omit individual thresholds.")
    for slug, title, kwargs,xlab,ylab in (
        ("intensity-response","Archive001 · intensity response",dict(cohort="pilot",label="Atelectasis",metric="median absolute score change"),"Intensity multiplier","Median |score change|"),
        ("device-drift","Generated fixtures · CPU/CUDA drift",dict(cohort="fixture",metric="absolute CPU–CUDA drift distribution"),"Absolute score drift","Score elements"),
        ("reference-sensitivity","Expert versus weak reference · paired differences",dict(cohort="expanded",dimension="reference",metric="paired AUROC difference"),"Δ AUROC, mimic_ch − mimic_nb","Finding"),
        ("subgroup-performance","NIH subgroups · edema discrimination",dict(cohort="expanded",dimension="subgroups",metric="AUROC",label="Edema"),"Age, sex or projection stratum","AUROC"),
        ("support-heatmap","NIH official test · patient support",dict(cohort="expanded",dimension="discrimination",metric="AUROC",model="mimic_ch"),"Finding","Reference class"),
        ("computational-profiles","SLURM 39659 · pipeline and forward",dict(cohort="expanded",dimension="efficiency"),"Measurement","Images per second")):
        fig,ax=plt.subplots(figsize=(8.6,4.4))
        selected=select(**kwargs)
        if slug in ("intensity-response","device-drift"):
            for model in ("mimic_ch","mimic_nb"):
                pts=sorted((p for r in selected if r["model"]==model for p in r["series"]),key=lambda p:p["x"])
                ax.plot([p["x"] for p in pts],[p["y"] for p in pts],label=MODELS[model],marker="o")
            ax.legend(fontsize=8)
        elif slug=="reference-sensitivity":
            for i,r in enumerate(selected):
                if r["point_estimate"] is not None:
                    ax.scatter(r["point_estimate"],i,color="#137a74" if r["reference"]=="expert" else "#ad6744")
                if r["interval"]:
                    ax.plot(r["interval"],[i,i],color="#6d8693")
            ax.set(yticks=range(len(selected)),yticklabels=[r["label"]+" · "+r["reference"] for r in selected])
        elif slug=="support-heatmap":
            values=[[r["support"][key+"_patients"] for r in selected] for key in ("positive","negative")]
            ax.imshow(values,cmap="GnBu",aspect="auto")
            ax.set(xticks=range(len(selected)),xticklabels=[r["label"] for r in selected],yticks=[0,1],yticklabels=["Positive","Negative"])
            for y,line in enumerate(values):
                for x,value in enumerate(line):
                    ax.text(x,y,str(value),ha="center",va="center",color="white" if value>1700 else "#173848")
        else:
            categories = ("Runner", "Forward") if slug=="computational-profiles" else ("AP","PA","18–39","40–64","65–100","F","M")
            if slug=="computational-profiles":
                selected=[r for r in selected if r["unit"]=="images/s"]
                ax.set_yscale("log")
            for i,model in enumerate(("mimic_ch","mimic_nb")):
                points = [r for r in selected if r["model"]==model and r["point_estimate"] is not None]
                def category(row):
                    if slug=="computational-profiles":
                        return "Runner" if row["metric"]=="full runner throughput" else "Forward"
                    return row["experimental_condition"]
                positions=[categories.index(category(row))+(i-.5)*.18 for row in points]
                color=("#137a74","#ad6744")[i]
                ax.scatter(positions,[r["point_estimate"] for r in points],color=color,label=MODELS[model])
                for x,row in zip(positions,points):
                    if row["interval"]:
                        ax.plot([x,x],row["interval"],color=color,lw=1.4)
            ax.set(xticks=range(len(categories)),xticklabels=categories)
            ax.legend(fontsize=8,loc="best")
        ax.set(xlabel=xlab,ylabel=ylab)
        save(slug,title,fig,selected,"Each measurement retains its source, protocol and denominator in the evidence inspector.")
    for cohort,title in (("pilot","NIH archive001"),("expanded","NIH official test")):
        chosen=select(cohort=cohort,dimension="discrimination",metric="AP")
        fig,ax=plt.subplots(figsize=(9,4.8))
        for model in dict.fromkeys(r["model"] for r in chosen):
            group=[r for r in chosen if r["model"]==model]
            ax.scatter([r["label"] for r in group],[r["point_estimate"] for r in group],label=MODELS[model])
        baseline=[next(r["support"]["prevalence"] for r in chosen if r["label"]==label)
                  for label in register["labels"]]
        ax.plot(register["labels"],baseline,color="#647c86",ls="--",label="Weak-label prevalence")
        ax.set(ylim=(0,1),ylabel="Average precision")
        ax.legend(ncol=2,fontsize=8)
        save(f"{cohort}-average-precision",title+" · per-label average precision",fig,chosen,
             "Image-equal ranking. The weak-label prevalence supplies a descriptive PR baseline.")
    cal=select(cohort="expanded",dimension="calibration",label="Edema",metric="reliability curve")
    fig,ax=plt.subplots(figsize=(7,4.4))
    for row in cal:
        pt=row["series"]
        ax.plot([p["x"] for p in pt],[p["y"] for p in pt],marker="o",label=MODELS[row["model"]])
    ax.plot([0,1],[0,1],ls="--",color="#78939b")
    ax.set(xlim=(0,1),ylim=(0,1),xlabel="Mean calibrated score",ylabel="Observed weak-reference fraction")
    ax.legend(fontsize=8)
    save("weak-calibration","NIH edema · patient-disjoint weak-reference calibration",fig,cal,
         "Reliability of research scores under NIH weak labels. Per-bin support is in the evidence inspector.")
    selected=select(cohort="expanded",dimension="reference",label="Edema",metric="reference contingency")
    cells={row["experimental_condition"]:row["point_estimate"] for row in selected}
    fig,ax=plt.subplots(figsize=(6.4,4.4))
    values=np.array([[cells.get(f"expert_{x}_weak_{y}",0) for y in (0,1)] for x in (0,1)])
    ax.imshow(values,cmap="GnBu")
    for y,line in enumerate(values):
        for x,value in enumerate(line):
            ax.text(x,y,str(value),ha="center",va="center",color="white" if value>values.max()/2 else "#173848")
    ax.set(xticks=[0,1],yticks=[0,1],xticklabels=["Weak negative","Weak positive"],
           yticklabels=["Expert negative","Expert positive"])
    save("reference-disagreement","All Findings PA · edema reference agreement",fig,selected,
         "Identical eligible selected PA images. Adjudication and weak labels are distinct reference definitions.")
    selected=[row for row in rows if row["cohort"]=="pilot"]
    dimensions=list(register["dimensions"])
    values=np.array([[sum(r["measurement_availability"]=="AVAILABLE" for r in selected
                          if r["dimension"]==dim and r["model"]==m) for dim in dimensions] for m in MODELS])
    fig,ax=plt.subplots(figsize=(12,4.3))
    ax.imshow(np.log1p(values),cmap="GnBu",aspect="auto")
    ax.set(xticks=range(len(dimensions)),yticks=range(len(MODELS)),yticklabels=list(MODELS.values()))
    ax.set_xticklabels([register["dimensions"][d] for d in dimensions],rotation=40,ha="right",fontsize=8)
    for y,line in enumerate(values):
        for x,count in enumerate(line):
            ax.text(x,y,str(count),ha="center",va="center",fontsize=8,color="#213747")
    save("evidence-availability","Archive001 · evidence availability by configuration",fig,[next(r for r in selected if r["dimension"]==dim) for dim in dimensions if any(r["dimension"]==dim for r in selected)],
         "Counts of measured evidence records per family. Zero denotes no measured record, never a zero metric.")

    if private:
        robust=sources.json("robust")
        for model,source in (("mimic_ch","map_ch"),("mimic_nb","map_nb")):
            item=robust["models"][model]["attributions"]["Atelectasis"]["records"][0]
            fig,axes=plt.subplots(1,3,figsize=(8,3.4))
            name=f'{item["source_sha256"]}_Atelectasis'
            y0,x0,h,w=item["experiment"]["crop"]
            mh,mw=item["experiment"]["model_shape"]
            x1,y1,x2,y2=item["bounding_box"]
            with np.load(io.BytesIO(sources.contents[source]),allow_pickle=False) as archive:
                for mode,ax in zip(("reference","repeat","randomized"),axes):
                    arr=archive[name+"_"+mode]
                    ax.imshow(arr,cmap="viridis",vmin=0,vmax=max(float(arr.max()),1e-18))
                    ax.add_patch(Rectangle(((x1-x0)*mw/w,(y1-y0)*mh/h),(x2-x1)*mw/w,(y2-y1)*mh/h,
                                           fill=False,ec="#f5aa51",lw=1.5))
                    ax.set_title(mode.capitalize())
                    ax.axis("off")
            selected=select(cohort="pilot",dimension="attribution",label="Atelectasis",model=model)
            save(f"attribution-{model}","Attribution-only maps · "+MODELS[model],fig,selected,
                 "Reference, deterministic repeat and randomized classifier. Per-map normalization. Orange rectangle denotes annotated region.")
    for cohort, metric, slug, title, xlabel in (
        ("nih_matched_projection_scores", "Mean paired AP minus PA score", "matched-projection-sensitivity",
         "Matched AP/PA within NIH", "Mean AP minus PA score"),
        ("nih_gpu_replay_profile", "Paired time difference", "ensemble-matched-time",
         "Matched A100 timing by trial", "Time for ten minus nine members (seconds)"),
        ("nih_metric_oracle", "AUROC implementation difference", "metric-oracle-audit",
         "Independent AUROC implementation check", "scikit-learn minus registered AUROC"),
    ):
        evidence = select(cohort=cohort, metric=metric)
        if not evidence:
            continue
        fig, ax = plt.subplots(figsize=(8, max(2.6, .27*len(evidence)+1.5)))
        y = np.arange(len(evidence))
        for at, row in zip(y, evidence, strict=True):
            value = row["point_estimate"]
            if row["interval"]:
                ax.hlines(at, *row["interval"], color="#175758", lw=1.5)
            ax.scatter(value, at, color="#175758", s=18)
        ax.axvline(0, color="#6b7679", linestyle="--", lw=.8)
        ax.set(yticks=y, yticklabels=[f'{r["label"]} · {r["model"]}' if r["label"] != "All"
                                    else r["experimental_condition"] for r in evidence],
               xlabel=xlabel)
        ax.invert_yaxis()
        save(slug, title, fig, evidence, "Aggregate companion measurement under the declared comparator and source.")
    return figures
