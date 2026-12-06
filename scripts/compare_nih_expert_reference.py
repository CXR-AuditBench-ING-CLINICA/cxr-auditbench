import csv
import hashlib
import json
from pathlib import Path
import sys

from cxr_auditbench.evaluation.classification import summarize_binary
from cxr_auditbench.evaluation.image_research import load_run,require

root,evidence=map(Path,sys.argv[1:])
prepared=json.loads((root/"prepared/research-private-index.json").read_text())
cohort={row["image"]:row for row in prepared}
variants={}
for variant in ("mimic_ch","mimic_nb"):
    manifest, keyed, _ = load_run(evidence/("research-"+variant))
    variants[variant]={row["image_sha256"]:row for row in keyed.values()}
    require(len(variants[variant])==len(cohort),"Expert join received incomplete score evidence")

def read(path):
    with path.open(encoding="utf-8-sig",newline="") as file:
        return list(csv.DictReader(file))

def compare(dataset,image_field,patient_field,label_map,weak_available,use_scores):
    image_ids=[row[image_field] for row in dataset]
    require(len(set(image_ids))==len(image_ids),"Duplicate expert image ID")
    matched=[row for row in dataset if row[image_field] in cohort]
    scores={}
    for canonical,native in label_map.items():
        counts=dict(expert_positive_weak_positive=0,expert_positive_weak_negative=0,
                    expert_negative_weak_positive=0,expert_negative_weak_negative=0)
        outcomes=[]
        ref_weak=[]
        marks={variant:[] for variant in variants}
        excluded=0
        cp=set()
        cn=set()
        for row in matched:
            original=cohort[row[image_field]]
            require(row[patient_field]==original["patient"],"Expert patient binding differs")
            value=row[native]
            if value not in ("YES","NO"):
                excluded+=1
                continue
            expert=int(value=="YES")
            weak=weak_available(row,original,canonical)
            name=f"expert_{'positive' if expert else 'negative'}_weak_{'positive' if weak else 'negative'}"
            counts[name]+=1
            outcomes.append(expert)
            ref_weak.append(weak)
            (cp if expert else cn).add(row[patient_field])
            if use_scores:
                for variant,index in variants.items():
                    record=index[original["encoded_sha256"]]
                    output={field["label_id"]:field["score"] for field in record["outputs"]}
                    marks[variant].append(output[canonical])
        diagnostics={}
        if use_scores:
            for variant, values in marks.items():
                for ref,out in (("expert",outcomes),("weak",ref_weak)):
                    summary=summarize_binary(out,values,probabilities=False) if values else {}
                    diagnostics.setdefault(variant,{})[ref]={metric:summary.get(metric) for metric in ("auroc","average_precision")}
        scores[canonical]=dict(contingency=counts,excluded_missing_or_hedge=excluded,
            expert_positive_patients=len(cp),expert_negative_patients=len(cn),diagnostics=diagnostics)
    return dict(publisher_rows=len(dataset),matched_images=len(matched),
                 matched_patients=len({row[patient_field] for row in matched}),labels=scores)

expert=root/"expert"
all_labels=expert/"all_findings_expert_labels_test_labels.csv"
four=expert/"four_findings_expert_labels_test_labels.csv"
full=compare(read(all_labels),"Image ID","Patient ID",
    dict(Atelectasis="Atelectasis",Cardiomegaly="Cardiomegaly",Consolidation="Consolidation",
         Edema="Edema",**{"Pleural Effusion":"Effusion"}),
    lambda row,original,name:original["references"][name],True)
other=compare(read(four),"Image Index","Patient ID",dict(Pneumothorax="Pneumothorax"),
    lambda row,original,name:int(name in row["Finding Labels"].split("|")),False)
report=dict(status="MEASURED_REFERENCE_SENSITIVITY",scope="Separate official expert subset; descriptive with patient support",
    primary_estimand_unchanged=True, all_findings_pa=full, four_findings_pneumothorax_reference_only=other,
    source_files={path.name:hashlib.sha256(path.read_bytes()).hexdigest() for path in expert.iterdir() if path.is_file()},
    access="Official anonymous data access form; clinical interpretation and external independence not claimed.",
    citation=["Nabulsi et al., Scientific Reports 2021: Deep Learning for Distinguishing Normal versus Abnormal Chest Radiographs and Generalization to Two Unseen Diseases Tuberculosis and COVID-19.",
              "Majkowska et al., Radiology 2019: Chest Radiograph Interpretation Using Deep Learning Models."])
(evidence/"nih-expert-reference-results.json").write_text(json.dumps(report,indent=2,allow_nan=False)+"\n",encoding="utf-8")
print(json.dumps(dict(all_findings_matched=full["matched_images"],pneumothorax_matched=other["matched_images"])))
