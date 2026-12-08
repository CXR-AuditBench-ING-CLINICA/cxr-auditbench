"""Measured limitation evidenciators and aggregate curve projections."""
from collections import defaultdict
import json

import numpy as np

from .register import XRV, LABELS, support

def _curve(r,s,cohort,model):
    from sklearn.metrics import roc_curve, precision_recall_curve
    source = ("pilot_rows_" if cohort=="pilot" else "rows_")+model
    labels = defaultdict(lambda:([],[]))
    cases = set()
    for line in s.contents[source].splitlines():
        row = json.loads(line)
        if row["case_id"] in cases:
            raise ValueError("Curve evidence repeats an image.")
        cases.add(row["case_id"])
        for item in row["outputs"]:
            if item["label_id"] in LABELS:
                refs,scores=labels[item["label_id"]]
                refs.append(item["reference_label"])
                scores.append(item["score"])
    published=s.json(cohort)["primary"]
    if len(cases)!=published["images"] or set(labels)!=set(LABELS):
        raise ValueError("Curve population does not match admitted analysis.")
    for label,(refs,scores) in labels.items():
        item=published["labels"][label]
        if len(refs)!=len(cases) or sum(refs)!=item["positive_images"]:
            raise ValueError("Curve reference support differs from the admitted analysis.")
        if not 0<sum(refs)<len(refs):
            continue
        fpr,tpr,_=roc_curve(refs,scores)
        precision,recall,_=precision_recall_curve(refs,scores)
        for metric,x,y in (("ROC curve",fpr,tpr),("Precision–recall curve",recall[::-1],precision[::-1])):
            # Preserve display vertices on a fixed grid in source order and exclude thresholds.
            vertices=np.linspace(0,len(x)-1,min(101,len(x)),dtype=int)
            r.add(model,cohort,"discrimination",label,metric,None,source,"/outputs",
                  counts=support(published,item),points=[dict(x=float(x[i]),y=float(y[i])) for i in vertices],
                  condition="Observed aggregate curve, up to 101 displayed vertices")

def _expert(r,s):
    data=s.json("expert")
    paired=data["scored_comparison"]
    for label,row in paired["labels"].items():
        for metric,summary in row["estimates"].items():
            for ref, stats in summary["pair_delta_by_reference"].items():
                counts=row["positive_negative_patient_support"][ref]
                r.add("mimic_ch","expanded","reference",label,"paired "+metric+" difference",stats["point"],
                      "expert",f"/scored_comparison/labels/{label}/estimates/{metric}/pair_delta_by_reference/{ref}",
                      counts=support(row,positive_patients=counts["positive"],negative_patients=counts["negative"]),
                      interval=stats["ci"],reference=ref,comparator="mimic_nb",condition="Official All Findings PA panel",
                      protocol=paired["protocol_sha256"],category="METHOD_SENSITIVITY_MEASUREMENT")
                for model in XRV:
                    r.add(model,"expanded","reference",label,metric,summary["model_values"][f"{model}_{ref}"],
                          "expert",f"/scored_comparison/labels/{label}/estimates/{metric}/model_values/{model}_{ref}",
                          counts=support(row,positive_patients=counts["positive"],negative_patients=counts["negative"]),
                          reference=ref,condition="Official All Findings PA panel",protocol=paired["protocol_sha256"])
            for model,stats in summary["expert_minus_weak_by_model"].items():
                r.add(model,"expanded","reference",label,f"{metric} expert minus weak",stats["point"],"expert",
                      f"/scored_comparison/labels/{label}/estimates/{metric}/expert_minus_weak_by_model/{model}",
                      counts=support(row),interval=stats["ci"],reference="Expert versus weak",condition="Identical scored images",
                      protocol=paired["protocol_sha256"],category="METHOD_SENSITIVITY_MEASUREMENT")
        for cell,count in row["contingency"].items():
            r.add("mimic_ch","expanded","reference",label,"reference contingency",count,"expert",
                  f"/scored_comparison/labels/{label}/contingency/{cell}",counts=support(row),
                  reference="Expert versus weak",condition=cell,unit="images",protocol=paired["protocol_sha256"])
    for label, row in data["groups"]["all_findings_PA"]["labels"].items():
        if label in LABELS:
            r.add("mimic_ch","expanded","reference",label,"reader discordance",row["reader_pair_disagreement"],
                  "expert",f"/groups/all_findings_PA/labels/{label}/reader_pair_disagreement",
                  reference="Independent radiologist reads",condition=f"{row['reader_pair_count']} binary reader pairs",
                  protocol=paired["protocol_sha256"],category="METHOD_SENSITIVITY_MEASUREMENT")
    r.add("mimic_ch","expanded","reference","All","Four Findings paired scoring",None,"expert",
          "/four_findings_scoring_scope",applicable=False,reference="Official Four Findings panel",
          condition="Adjudicated endpoints lack exact equivalence to the five benchmark labels.")

def _robustness(r,s):
    data=s.json("robust")
    protocol=data["protocol_sha256"]
    for model, group in data["models"].items():
        for severity, entry in group["intensity"].items():
            for label, row in entry["labels"].items():
                counts=support(images=data["sources"],patients=data["patient_support"],
                               positive_patients=row["positive_patients"],negative_patients=row["negative_patients"])
                values=(("median absolute score change","/median_absolute_score_change",row["median_absolute_score_change"]),
                        ("ranking inversions","/strict_ranking_inversions",row["strict_ranking_inversions"]),
                        ("AUROC change","/metric_change/auroc",row["metric_change"]["auroc"]),
                        ("AP change","/metric_change/ap",row["metric_change"]["ap"]))
                for metric,pointer,value in values:
                    r.add(model,"pilot","acquisition",label,metric,value,"robust",
                          f"/models/{model}/intensity/{severity}/labels/{label}"+pointer,counts=counts,
                          condition=f"Intensity multiplier {severity}",protocol=protocol,
                          points=[dict(x=float(severity),y=value)] if value is not None else None,
                          boundary="Paired pixel intervention; acquisition sensitivity under the declared transformation.")
        for label,item in group["attributions"].items():
            intervals=dict(interval=item["confidence_interval"],status=item["status"])
            r.add(model,"pilot","attribution",label,"mass above uniform",item["mean_mass_above_uniform"],"robust",
                  f"/models/{model}/attributions/{label}",interval=intervals,protocol=protocol,
                  counts=support(images=len(item["records"]),patients=item["patient_support"]),
                  condition="Eligible annotated bounding boxes",
                  boundary="Box-based attribution localization; clinical segmentation and causal explanation remain untested.")
            r.add(model,"pilot","attribution",label,"classifier reset verified",
                  sum(bool(row["parameter_reset_verified"]) for row in item["records"]),"robust",
                  f"/models/{model}/attributions/{label}/records",protocol=protocol,
                  counts=support(images=len(item["records"]),patients=item["patient_support"]),unit="cases",
                  condition="Deterministic re-run and classifier randomization")

def _compute(r,s):
    repro=s.json("repro")
    observed=s.json("drift_actual")
    for model in XRV:
        run=repro["expanded_runs"][model]
        for name,value,unit,pointer in (
            ("full runner throughput",run["complete_runner_images_per_second"],"images/s","/complete_runner_images_per_second"),
            ("synchronized forward throughput",run["forward_profile"]["images_per_second"],"images/s","/forward_profile/images_per_second"),
            *[(key,val,"bytes",f"/compute_process_rss_and_gpu_counters/{key}")
              for key,val in run["compute_process_rss_and_gpu_counters"].items()]):
            r.add(model,"expanded","efficiency","All",name,value,"repro",f"/expanded_runs/{model}"+pointer,
                  counts=support(s.json("expanded")["primary"]),condition="SLURM 39659, A100 40 GB",unit=unit)
        fresh=repro["fresh_uncached_replay"]["models"][model]
        r.add(model,"pilot","reproducibility","All","keyed uncached agreement",int(fresh["exact_keyed_outputs"]),"repro",
              f"/fresh_uncached_replay/models/{model}",counts=support(images=fresh["images"]),
              condition="Same hardware and execution profile, no cache",boundary="Operational smoke within archive001.")
        replay=s.json("pilot_repro")["recovery_replay"]
        pilot=s.json("pilot_repro")["runner"]["paired_variants"][model]
        r.add(model,"pilot","efficiency","All","run time",pilot["execution_seconds"],"pilot_repro",
              f"/runner/paired_variants/{model}/execution_seconds",counts=support(images=963,patients=62),unit="s")
        comp=observed["models"][model]["comparison"]
        for key,value in comp.items():
            if isinstance(value,(int,float)):
                r.add(model,"fixture","reproducibility","All",key,value,"drift_actual",
                      f"/models/{model}/comparison/{key}",counts=support(images=24),
                      reference="Generated PNG16 fixture",condition="CPU versus CUDA; fixed same-build comparison",
                      protocol=observed["protocol_sha256"])
        raw=observed["models"][model]
        a,b=(raw[device]["keyed_scores"] for device in ("cpu","cuda"))
        if set(a)!=set(b):
            raise ValueError("Drift score keys differ.")
        delta=np.abs(np.array([a[x] for x in a])-np.array([b[x] for x in a])).ravel()
        if not np.isclose(delta.max(), comp["max_abs"], atol=1e-12, rtol=0):
            raise ValueError("Generated-fixture drift maximum differs.")
        heights,edges=np.histogram(delta,bins=14)
        r.add(model,"fixture","reproducibility","All","absolute CPU–CUDA drift distribution",None,"drift_actual",
              f"/models/{model}/comparison",counts=support(images=24),reference="Generated PNG16 fixture",
              condition="CPU versus CUDA, drift histogram",unit="score elements",protocol=observed["protocol_sha256"],
              points=[dict(x=float(low),upper=float(high),y=int(count)) for low,high,count in zip(edges,edges[1:],heights)])

def add_secondary(r,s):
    for cohort in ("pilot","expanded"):
        for model in XRV:
            _curve(r,s,cohort,model)
    _expert(r,s)
    _robustness(r,s)
    _compute(r,s)
    _followups(r,s)
    add_mvp_calibration(r,s)
    add_observed_selective_weakness(r,s)

def _followups(r,s):
    calibration=s.json("calibration")
    if calibration["patient_overlap"] != 0 or calibration["source_cohort_sha256"] != s.json("expanded")["analysis"]["cohort_sha256"]:
        raise ValueError("Weak calibration split identity differs.")
    for model,labels in calibration["models"].items():
        for label, row in labels.items():
            condition="Patient-disjoint NIH weak-reference evaluation"
            counts=support(row["evaluation"])
            start=f"/models/{model}/{label}"
            for key in ("brier","ece"):
                r.add(model,"expanded","calibration",label,key.upper(),row.get(key),"calibration",start+"/"+key,
                      counts=counts,condition=condition,protocol=calibration["protocol_sha256"],
                      boundary=calibration["policy"]["scope"])
            if "reliability" in row:
                pts=[dict(x=x["mean_calibrated_score"],y=x["observed_weak_reference_fraction"],n=x["images"])
                     for x in row["reliability"] if x["images"]]
                r.add(model,"expanded","calibration",label,"reliability curve",None,"calibration",start+"/reliability",
                      counts=counts,points=pts,condition=condition,protocol=calibration["protocol_sha256"],
                      boundary=calibration["policy"]["scope"])
    prompt=s.json("prompt_diagnostic")
    for key, variant in prompt["variants"].items():
        r.add("medclip","pilot","prompts","All","median absolute score change",
              variant["median_absolute_change_vs_frozen"],"prompt_diagnostic",f"/variants/{key}",
              counts=support(images=prompt["images"]),condition=key,protocol=prompt["implementation_sha256"],
              reference="Frozen single positive prompt",boundary=prompt["scope"])

def add_mvp_calibration(r,s):
    data=s.json("calibration_secondary")
    if data["prior_result_sha256"]!=s.records["calibration"]["sha256"] or data["patient_overlap"]:
        raise ValueError("Calibration reproduction source or disjointness differs.")
    for model, labels in data["models"].items():
        for label,row in labels.items():
            prefix=f"/models/{model}/{label}"
            counts=support(row["evaluation"])
            for name,value in row["points"].items():
                r.add(model,"expanded","calibration",label,name,value,"calibration_secondary",prefix+"/points/"+name,
                      interval=row["uncertainty"][name],counts=counts,protocol=data["protocol_sha256"],
                      confidence_level=data["uncertainty_level"],condition="Patient-disjoint NIH weak-reference secondary analysis",
                      boundary="Internal weak-reference experiment. Raw sigmoid is a score comparator and does not represent a clinical probability.")
            for scoring,stats in row["slope_intercept"].items():
                for name,value in stats.items():
                    r.add(model,"expanded","calibration",label,"calibration "+name,value,"calibration_secondary",prefix+"/slope_intercept/"+scoring+"/"+name,
                          counts=counts,protocol=data["protocol_sha256"],condition=scoring+" diagnostic on evaluation split",
                          boundary="Descriptive diagnostic, conditional on results in this patient-disjoint weak-reference evaluation.")

def add_observed_selective_weakness(r,s):
    primary=s.json("expanded")["primary"]
    row=primary["labels"]["Edema"]["models"]["mimic_ch"]["risk_coverage"]
    weak=row["0.25"]["balanced_error"]-row["1.0"]["balanced_error"]
    if weak>0:
        r.add("mimic_ch","expanded","abstention","Edema","balanced error increase at 25% coverage",weak,
              "expanded","/primary/labels/Edema/models/mimic_ch/risk_coverage",counts=support(
                images=row["0.25"]["accepted"],positive_images=row["0.25"]["positive"],negative_images=row["0.25"]["negative"]),
              condition="Observed comparison of 25% versus full coverage",category="OBSERVED_MODEL_WEAKNESS",
              boundary="Descriptive increase in balanced error under this fixed NIH weak-reference selection rule. No decision threshold or inferential claim.")
