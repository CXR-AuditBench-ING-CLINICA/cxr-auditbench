"""Freeze the complete admitted NIH test set from independently sealed archive manifests."""
from collections import Counter, defaultdict
from hashlib import sha256
import hmac
import json
import os
from pathlib import Path
import secrets
import sys

from cxr_auditbench.adapters.torchxrayvision import NIH_PREPROCESSING_CONTRACT, output_mapping_sha256
from cxr_auditbench.inference import PRIMARY_LABELS, XRV_NATIVE_LABELS, _validate_config


def encode(value, *, compact=False):
    return json.dumps(value,sort_keys=False, ensure_ascii=True, allow_nan=False,
                      indent=None if compact else 2, separators=(",",":") if compact else None).encode()


def sha(data):
    return sha256(data).hexdigest()


def require(ok,message):
    if not ok:
        raise ValueError(message)


def summary(records, labels):
    patients = Counter(r["patient"] for r in records)
    clusters = sorted(patients.values())
    n=len(records)
    design={}
    for rho in (.05,.2,.4):
        design[str(rho)] = n*n/(n+rho*(sum(m*m for m in clusters)-n)) if n else None
    support={}
    for column in labels:
        y={v:{r["patient"] for r in records if r["references"][column]==v} for v in (0,1)}
        support[column]=dict(positive_patients=len(y[1]),negative_patients=len(y[0]),
            positive_images=sum(r["references"][column] for r in records),
            negative_images=len(records)-sum(r["references"][column] for r in records))
    return dict(images=n,patients=len(patients),min_images_per_patient=min(clusters,default=0),
        maximum_images_per_patient=max(clusters,default=0),five_largest_total=sum(clusters[-5:]),
        median_images_per_patient=(clusters[(len(clusters)-1)//2]+clusters[len(clusters)//2])/2 if clusters else None,
        effective_images_icc_scenarios=design,support=support)


def prepare(archives, metadata, selection_path, analysis_path, destination, key_file):
    selection_raw=selection_path.read_bytes()
    selection_hash=sha(selection_raw)
    selection=json.loads(selection_raw)
    analysis=json.loads(analysis_path.read_bytes())
    labels=selection["labels"]
    require(list(labels)==list(PRIMARY_LABELS),"Unexpected common labels.")
    test_payload=(metadata/"test_list.txt").read_bytes()
    official=test_payload.decode().splitlines()
    require(len(set(official))==len(official)==25596,"NIH official test metadata counts differ.")
    stage=[]
    summaries=[]
    for spec in selection["archives"]:
        name="archive-"+spec["id"]
        manifest=json.loads((archives/name/"manifest.json").read_bytes())
        require(manifest["archive"]==spec["id"] and manifest["official_file_id"]==spec["box"]
                and manifest["bytes"]==spec["bytes"] and len(manifest["sha256"])==64,"Source archive contract differs.")
        summaries.append({k:v for k,v in manifest.items() if k!="test_members"})
        for row in manifest["test_members"]:
            stage.append(dict(**row,archive=name))
    observed=[row["image_id"] for row in stage]
    require(len(set(observed))==len(observed) and set(observed)==set(official),
            "The original archives do not cover exactly the official test frame.")
    occurrences=defaultdict(list)
    excludes=Counter()
    for row in stage:
        if "excluded" in row:
            excludes[row["excluded"]]+=1
        else:
            occurrences[row["decoded_sha256"]].append(row)
    final=[]
    for group in occurrences.values():
        group.sort(key=lambda r:r["image_id"])
        if len(group)>1 and any((r["patient"],r["references"],r["view"]) !=
                               (group[0]["patient"],group[0]["references"],group[0]["view"]) for r in group[1:]):
            excludes["duplicate_conflicting_patient_reference_or_view"]+=len(group)
        else:
            excludes["duplicate_same_patient_reference_view"]+=len(group)-1
            final.append(group[0])
    final.sort(key=lambda r:r["image_id"])
    require(len({r["source_sha256"] for r in final})==len(final),"Encoded duplicate remains after decoded reconciliation.")
    key_file.parent.mkdir(parents=True,exist_ok=True)
    if not key_file.exists():
        with os.fdopen(os.open(key_file,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600),"wb") as stream:
            stream.write(secrets.token_bytes(32))
    require(not key_file.is_symlink() and len(key_file.read_bytes())==32 and not key_file.stat().st_mode&0o077,
            "A private pseudonym key is required.")
    key=key_file.read_bytes()
    def identifier(kind,value):
        return hmac.new(key, (kind+"\0"+value).encode(),"sha256").hexdigest()
    files=[]
    rows=[]
    demographic={}
    for ref in final:
        relative=ref["archive"]+"/images/"+ref["image_id"]
        require((archives/relative).is_file(),"An eligible source image is missing.")
        rows.append(dict(case_id=identifier("nih-full-image",ref["image_id"]),
            patient_group_id=identifier("nih-full-patient",ref["patient"]),relative_path=relative,
            image_sha256=ref["source_sha256"],source_image_sha256=ref["source_sha256"],image_format="png8_grayscale",
            view="frontal",view_detail=ref["view"],reference_labels=ref["references"],selection_rule_sha256=selection_hash))
        files.append([relative,ref["source_sha256"],ref["decoded_sha256"]])
        demographic[ref["source_sha256"]]=dict(age=int(ref["age"]) if ref["age"].isdigit() else None,sex=ref["sex"])
    inventory_hash=sha(encode(sorted(files),compact=True))
    cohort_raw=b"".join(encode(row,compact=True)+b"\n" for row in rows)
    digest=sha(cohort_raw)
    grouped=summary(final,labels)
    report=dict(status="FROZEN_OFFICIAL_TEST",official_images=len(official),tested_archive_members=len(stage),
        source="NIH Clinical Center",source_url=selection["source"],selection_rule_sha256=selection_hash,
        ship_scope="Original public NIH PNG8, existing archive checksums and selected test files only",
        weak_reference=selection["weak_reference"],cohort_manifest_sha256=digest,decoded_inventory_sha256=inventory_hash,
        metadata_sha256=sha((metadata/"Data_Entry_2017_v2020.csv").read_bytes()),test_list_sha256=sha(test_payload),
        cohort=grouped,strata={view:summary([r for r in final if r["view"]==view],labels) for view in ("AP","PA")},
        age_missing_or_outside_count=sum(d["age"] is None or not 18<=d["age"]<=100 for d in demographic.values()),
        sex_missing_or_invalid_count=sum(d["sex"] not in ("F","M") for d in demographic.values()),
        archives=summaries,exclusions={k:v for k,v in excludes.items() if v},frozen_precision=selection["precision"])
    destination.mkdir(parents=True,exist_ok=False)
    (destination/"cohort.jsonl").write_bytes(cohort_raw)
    (destination/"demographics.json").write_bytes(encode(demographic)+b"\n")
    (destination/"NIH_EXPANDED_COHORT_MANIFEST.json").write_bytes(encode(report)+b"\n")
    (destination/"location.json").write_bytes(encode(dict(authorized_access="public_attribution_nih",
        manifest_path=str(destination/"cohort.jsonl"),image_root=str(archives)))+b"\n")
    for variant,checkpoint in analysis["checkpoint_sha256"].items():
        config=dict(schema_version="engineering-protocol-0.2.0",status="frozen",purpose="development_engineering",
            independent_external_claim=False,
            dataset=dict(registry_id="nih_chestxray14",unit="image",format="prepared_manifest",
                variant="NIH original public distribution v2020 / 12 archives / official test",split="official NIH test",
                source=selection["source"],lineage_state="UNKNOWN",selection="all_frontal",aggregation="identity_per_image",
                primary_labels=list(labels),label_map_reviewed=True,label_map_sha256=sha(encode(dict(sorted(labels.items())),compact=True)),
                selection_rule_sha256=selection_hash,manifest_sha256=digest,
                expected_image_inventory_sha256=inventory_hash,expected_images=len(rows),
                expected_selected_images=len(rows),expected_patients=grouped["patients"]),
            model=dict(registry_id="torchxrayvision_"+variant,variant=variant,
                source_commit="be1cefcc4967c1143520070fb7d760dc3d485e07",
                checkpoint_id=variant+"-densenet121-d121-tw-lr001-rot45-tr15-sc15-seed0-best.pt",
                checkpoint_sha256=checkpoint,preprocessing=NIH_PREPROCESSING_CONTRACT,
                native_label_by_output=XRV_NATIVE_LABELS,label_map_reviewed=True,
                label_map_sha256=output_mapping_sha256(PRIMARY_LABELS,XRV_NATIVE_LABELS),lineage_evidence_granularity="unknown"),
            execution=dict(device="cuda:0",batch_size=32,threads=4,seed=selection["bootstrap"]["seed"],
                deterministic_algorithms=True,allow_tf32=False,profile_forward_timing=True),
            evaluation=dict(probability_method="uncalibrated_sigmoid_raw_logit",calibration_bins=10,uncertainty="not_estimated"))
        _validate_config(config)
        payload=encode(config)+b"\n"
        (destination/(variant+"-protocol.json")).write_bytes(payload)
        (destination/(variant+"-protocol.sha256")).write_text(sha(payload)+"\n")
    print(json.dumps(grouped,indent=2,allow_nan=False))


if __name__=="__main__":
    prepare(*map(lambda s:Path(s).resolve(),sys.argv[1:]))
