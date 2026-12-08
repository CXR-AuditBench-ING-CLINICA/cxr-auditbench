"""Pair weak and adjudicated NIH references on the same completed source-image predictions."""
from collections import Counter
import csv
import json
from pathlib import Path
import sys

import numpy as np
from cxr_auditbench.evaluation.image_research import digest, draw_patients, interval, load_run, rank_metrics, require
from cxr_auditbench.inference import XRV_NATIVE_LABELS


def compare(first, second, cohort_path, metadata_path, expert_root, protocol, out):
    frozen=json.loads(protocol.read_bytes())
    cfg=frozen["bootstrap"]
    results={}
    a,pred_a,ad=load_run(first)
    b,pred_b,bd=load_run(second)
    require(a["cohort_sha256"]==b["cohort_sha256"] and pred_a.keys()==pred_b.keys(),
            "Reference comparison image keys differ.")
    names={}
    for line in cohort_path.read_text(encoding="utf-8").splitlines():
        row=json.loads(line)
        names[Path(row["relative_path"]).name]=row["source_image_sha256"]
    require(digest(cohort_path)==a["dataset"]["label_manifest_sha256"]
            and len(names)==len(pred_a),"Executed cohort source keys differ.")
    by_hash={r["source_image_sha256"]:(r,pred_b[k]) for k,r in pred_a.items()}
    with metadata_path.open(encoding="utf-8-sig",newline="") as stream:
        metadata={row["Image Index"]:row for row in csv.DictReader(stream)}
    adjudicated=expert_root/"all_findings_expert_labels_test_labels.csv"
    with adjudicated.open(encoding="utf-8-sig",newline="") as stream:
        panel=[row for row in csv.DictReader(stream) if row["Image ID"] in names]
    require(len(panel)==len({r["Image ID"] for r in panel}),"Duplicate expert image.")
    for row in panel:
        sample=row["Image ID"]
        require(metadata[sample]["Patient ID"]==row["Patient ID"]
                and metadata[sample]["View Position"]=="PA","Expert patient or view did not match publisher metadata.")
    for label,native in XRV_NATIVE_LABELS.items():
        valid=[]
        excluded=Counter()
        for row in panel:
            ref=row[native]
            if ref not in ("YES","NO"):
                excluded["uncertain" if ref=="HEDGE" else "missing"]+=1
                continue
            left,right=by_hash[names[row["Image ID"]]]
            la={r["label_id"]:r for r in left["outputs"]}[label]
            ra={r["label_id"]:r for r in right["outputs"]}[label]
            require(la["reference_label"]==ra["reference_label"],"Weak reference pairing differs.")
            valid.append((row["Patient ID"],int(ref=="YES"),la["reference_label"],la["score"],ra["score"]))
        if not valid:
            results[label]={"status":"INSUFFICIENT_EVIDENCE"}
            continue
        patients,expert,weak,sa,sb=map(np.asarray,zip(*valid))
        draws,membership=draw_patients(patients,cfg["iterations"],cfg["seed"])
        count={kind:dict(positive=len(set(patients[target==1])),negative=len(set(patients[target==0])))
               for kind,target in (("expert",expert),("weak",weak))}
        adequate=all(row["positive"]>=cfg["min_positive_patients"] and row["negative"]>=cfg["min_negative_patients"]
                     for row in count.values())
        points,bootcasts={},{}
        for variant,scores in (("mimic_ch",sa),("mimic_nb",sb)):
            for criterion,target in (("expert",expert),("weak",weak)):
                key=variant+"_"+criterion
                point=rank_metrics(target,scores,np.ones((1,draws.shape[1])),membership,np.ones(len(valid)))[0]
                points[key]=[float(x) if np.isfinite(x) else None for x in point]
                bootcasts[key]=rank_metrics(target,scores,draws,membership,np.ones(len(valid)))
        estimates={}
        for i,metric in enumerate(("AUROC","AP")):
            def difference(first_key,second_key):
                val=None
                if points[first_key][i] is not None and points[second_key][i] is not None:
                    val=points[first_key][i]-points[second_key][i]
                return dict(point=val,ci=interval(bootcasts[first_key][:,i]-bootcasts[second_key][:,i],
                            adequate,cfg["min_usable_fraction"],cfg["confidence_level"]))
            pair_delta={
                ref:difference("mimic_ch_"+ref,"mimic_nb_"+ref) for ref in ("expert","weak")}
            reference_contrast={
                variant:difference(variant+"_expert",variant+"_weak") for variant in ("mimic_ch","mimic_nb")}
            p=pair_delta
            interaction=p["expert"]["point"]-p["weak"]["point"] if all(v["point"] is not None for v in p.values()) else None
            repeat=(bootcasts["mimic_ch_expert"][:,i]-bootcasts["mimic_nb_expert"][:,i]
                    -bootcasts["mimic_ch_weak"][:,i]+bootcasts["mimic_nb_weak"][:,i])
            estimates[metric]=dict(model_values={k:v[i] for k,v in points.items()},
                pair_delta_by_reference=pair_delta,expert_minus_weak_by_model=reference_contrast,
                reference_by_model_interaction=dict(point=interaction,ci=interval(
                    repeat,adequate,cfg["min_usable_fraction"],cfg["confidence_level"])))
        contingency=Counter(f"expert_{x}_weak_{y}" for x,y in zip(expert,weak))
        results[label]=dict(images=len(valid),patients=len(set(patients)),positive_negative_patient_support=count,
                            missing_uncertain=dict(excluded),contingency=dict(contingency),estimates=estimates)
    payload=dict(status="MEASURED_PAIRED_SCORES_AGAINST_OFFICIAL_EXPERT_REFERENCES",panel="All Findings PA adjudicated",
                 matched_images=len(panel),matched_patients=len({r["Patient ID"] for r in panel}),
                 claims="Publisher-selected PA panel. Comparison is separate from the primary weak-label estimand.",
                 run_manifests=[ad,bd],protocol_sha256=digest(protocol),adjudicated_sha256=digest(adjudicated),labels=results)
    out.write_text(json.dumps(payload,indent=2,allow_nan=False)+"\n",encoding="utf-8")


if __name__=="__main__":
    compare(*map(Path,sys.argv[1:]))
