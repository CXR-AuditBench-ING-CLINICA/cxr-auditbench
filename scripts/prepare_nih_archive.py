import collections
import csv
import hashlib
import json
from pathlib import Path, PurePosixPath
import re
import sys
import tarfile
from cxr_auditbench.adapters.image_audit import audit_png8, ImageAuditError

source, frozen, out = map(Path, sys.argv[1:4])
def sha(path):
    with path.open("rb") as file:
        return hashlib.file_digest(file,"sha256").hexdigest()
def write(path, payload):
    path.write_text(json.dumps(payload,indent=2,allow_nan=False)+"\n",encoding="utf-8")
config = json.loads(frozen.read_text(encoding="utf-8"))
labels=config["labels"]
known={"Atelectasis","Cardiomegaly","Effusion","Infiltration","Mass","Nodule","Pneumonia","Pneumothorax",
       "Consolidation","Edema","Emphysema","Fibrosis","Pleural_Thickening","Hernia","No Finding"}
reference=source/"Data_Entry_2017_v2020.csv"
original={}
duplicates=0
with reference.open(encoding="utf-8-sig",newline="") as file:
    reader=csv.DictReader(file)
    fieldnames=reader.fieldnames
    for row in reader:
        name=row["Image Index"]
        if name in original:
            duplicates+=1
            continue
        original[name]=(row["Patient ID"],row["View Position"],set(row["Finding Labels"].split("|")))
if duplicates:
    raise ValueError("Duplicate source Image Index")
splits={}
for split in ("train_val","test"):
    raw=(source/f"{split}_list.txt").read_text().splitlines()
    if len(raw)!=len(set(raw)) or not set(raw).issubset(original):
        raise ValueError("Unexpected duplicate or absent split entries")
    splits[split]=set(raw)
patient_sets={split:{original[name][0] for name in images} for split,images in splits.items()}
if splits["test"] & splits["train_val"] or patient_sets["test"] & patient_sets["train_val"]:
    raise ValueError("Official image or patient partitions overlap")
def usable(row):
    patient, view, values = row
    return bool(patient and view in ("AP","PA") and values and values <= known and
                ("No Finding" not in values or values == {"No Finding"}))
def summarize(names):
    rows=[original[name] for name in names]
    valid=[row for row in rows if usable(row)]
    results={}
    for stratum in ("all","AP","PA"):
        selected=[row for row in valid if stratum=="all" or row[1]==stratum]
        results[stratum]={label:dict(
            positive_images=sum(native in row[2] for row in selected),
            negative_images=sum(native not in row[2] for row in selected),
            positive_patients=len({row[0] for row in selected if native in row[2]}),
            negative_patients=len({row[0] for row in selected if native not in row[2]}))
            for label,native in labels.items()}
    return dict(images=len(rows),patients=len({row[0] for row in rows}),
                missing_patient=sum(not row[0] for row in rows),unusable_rows=len(rows)-len(valid),
                projection=dict(collections.Counter(row[1] for row in rows)),label_support=results)
out.mkdir(parents=True,exist_ok=True)
archive=source/config["archive"]
if archive.stat().st_size!=config["expected_archive_bytes"]:
    raise ValueError("Publisher archive size differs")
imgroot=out/"images"
imgroot.mkdir(exist_ok=True)
names=set()
study_fields=[name for name in fieldnames if "study" in name.lower()]
if study_fields:
    raise ValueError("Study identity contract needs review")
color_counts=collections.Counter()
smoke_candidates=[]
research_candidates=[]
excluded_format=0
with tarfile.open(archive,"r|gz") as tar:
    for item in tar:
        name=PurePosixPath(item.name).name
        if not item.isfile() or not re.fullmatch(r"[0-9]{8}_[0-9]{3}\.png",name):
            continue
        if name in names or name not in original:
            raise ValueError("Unexpected archive image key")
        names.add(name)
        if not usable(original[name]):
            continue
        with tar.extractfile(item) as handle:
            payload=handle.read(2*1024*1024+1)
        if len(payload)>2*1024*1024 or payload[:8]!=b"\x89PNG\r\n\x1a\n":
            raise ValueError("Unexpected image payload")
        depth,color=payload[24],payload[25]
        color_counts[f"depth{depth}-color{color}"]+=1
        if depth != 8 or color != 0:
            excluded_format+=1
            continue
        if name in splits["test"]:
            research_candidates.append(name)
        elif name in splits["train_val"]:
            smoke_candidates.append(name)
        else:
            continue
        (imgroot/name).write_bytes(payload)
def limit_smoke():
    patients=set()
    view_counts=collections.Counter()
    for name in sorted(smoke_candidates,key=lambda item:hashlib.sha256((item+"20261206").encode()).hexdigest()):
        patient,view,_=original[name]
        if patient not in patients and view_counts[view]<4:
            patients.add(patient)
            view_counts[view]+=1
            yield name
def prepare(names,name):
    seen=set()
    cohort=[]
    duplicates=0
    for image_id in names:
        path=imgroot/image_id
        try:
            info=audit_png8(path)
        except ImageAuditError as error:
            raise ValueError("Strict decoder rejected an eligible original image") from error
        if info["decoded_sha256"] in seen:
            duplicates+=1
            continue
        seen.add(info["decoded_sha256"])
        patient,view,findings=original[image_id]
        cohort.append(dict(image=image_id,patient=patient,view=view,
                           references={label:int(native in findings) for label,native in labels.items()},
                           **info))
    write(out/f"{name}-private-index.json",cohort)
    return dict(**summarize([row["image"] for row in cohort]),duplicate_decoded_excluded=duplicates,
                encoded_set_sha256=hashlib.sha256("\n".join(sorted(row["encoded_sha256"] for row in cohort)).encode()).hexdigest())
audit=dict(status="VERIFIED_METADATA_AND_ARCHIVE_SUBSET",origin="NIH Clinical Center",
    release="NIH Box folder 36938765345, Data_Entry_2017_v2020.csv, original archive 001",
    box_url="https://nihcc.app.box.com/v/ChestXray-NIHCC",archived_images=len(names),archive_sha256=sha(archive),
    metadata_sha256=sha(reference),split_sha256={name:sha(source/f"{name}_list.txt") for name in splits},
    metadata_fields=fieldnames,duplicate_image_identifiers=duplicates,split_image_overlap=0,split_patient_overlap=0,
    outside_split_count=len(original)-len(splits["train_val"]|splits["test"]),
    metadata=summarize(original),official_train_val=summarize(splits["train_val"]),official_test=summarize(splits["test"]),
    selected_archive_header_counts=dict(color_counts),incompatible_format_images=excluded_format,
    study_identity="UNAVAILABLE",reference="weak NLP report mining", unit="image",
    selection_rule_sha256=sha(frozen),smoke=prepare(limit_smoke(),"smoke"),
    research=prepare(sorted(research_candidates),"research"))
write(out/"cohort-aggregate.json",audit)
print(json.dumps({key:audit[key] for key in ("archived_images","selected_archive_header_counts","smoke","research")}))
