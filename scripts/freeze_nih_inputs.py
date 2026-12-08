import hashlib
import hmac
import json
import os
from pathlib import Path
import shutil
import sys
import tarfile
import secrets
import numpy as np
from skimage.io import imread
import torch
from cxr_auditbench.adapters.cohort_manifest import load_prepared_cohort
from cxr_auditbench.adapters.torchxrayvision import NIH_PREPROCESSING_CONTRACT, preprocess_xrv_png8, output_mapping_sha256
from cxr_auditbench.adapters.xrv_source import architecture
from cxr_auditbench.inference import PRIMARY_LABELS, XRV_NATIVE_LABELS, _validate_config

src, work, evidence, previous, mode = Path(sys.argv[1]),Path(sys.argv[2]),Path(sys.argv[3]),Path(sys.argv[4]),sys.argv[5]
def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream,"sha256").hexdigest()
def write(path,payload):
    path.write_text(json.dumps(payload,indent=2,allow_nan=False)+"\n",encoding="utf-8")
prepared=src/"prepared"
rows=json.loads((prepared/f"{mode}-private-index.json").read_text(encoding="utf-8"))
selection=evidence/"nih-frozen-selection.json"
labels=json.loads(selection.read_text(encoding="utf-8"))["labels"]
assert list(labels)==list(PRIMARY_LABELS)
bundle=work/mode
bundle.mkdir(parents=True,exist_ok=True)
archive=work/f"{mode}-inputs.tar"
keyfile=work/"local-cohort-hmac.key"
if not keyfile.exists():
    keyfile.write_bytes(secrets.token_bytes(32))
key=keyfile.read_bytes()
def pid(scope,value):
    return hmac.digest(key,(scope+"\0"+value).encode(),"sha256").hex()
reference_sha=hashlib.sha256(json.dumps(labels,sort_keys=True,separators=(",",":")).encode()).hexdigest()
cohort=bundle/"cohort.jsonl"
with cohort.open("w",encoding="utf-8",newline="\n") as handle:
    for row in rows:
        record=dict(case_id=pid("nih-2020-image",row["image"]),patient_group_id=pid("nih-2020-patient",row["patient"]),
                    relative_path=row["image"],image_sha256=row["encoded_sha256"],view="frontal",
                    view_detail=row["view"],reference_labels=row["references"],image_format="png8_grayscale",
                    selection_rule_sha256=sha(selection))
        handle.write(json.dumps(record,separators=(",",":"))+"\n")
checked,audit=load_prepared_cohort(cohort,prepared/"images",expected_manifest_sha256=sha(cohort),labels=PRIMARY_LABELS,
                                   unit="image",expected_selection_rule_sha256=sha(selection))
if mode=="smoke":
    torch.set_num_threads(2)
    _, util, crop = architecture(previous)
    differences=[]
    for case in checked:
        values=imread(case["path"])
        if values.dtype != np.uint8 or values.ndim != 2:
            raise ValueError("Independent decoder found a different acquisition contract")
        expected=util["fix_resolution"](torch.from_numpy(crop(util["normalize"](values,255,reshape=True))),224,"NIH")[0]
        actual=preprocess_xrv_png8(case["path"],expected_sha256=case["image_sha256"])
        differences.append(float((expected-actual).abs().max()))
    if any(differences):
        raise ValueError("Original PNG8 preprocessing differs from pinned upstream")
    write(evidence/"nih-png8-acquisition-qualification.json",dict(status="PASS",images=len(checked),dtype="uint8",
        fingerprint=sha(cohort), max_abs=max(differences), independent_decoder="skimage vs Pillow",
        source_blobs={p.name:sha(p) for p in previous.glob("upstream-*.py")}))
for variant in ("mimic_ch","mimic_nb"):
    proof=json.loads((previous/f"{variant}-tensor-spans.json").read_text())
    cfg=dict(schema_version="engineering-protocol-0.2.0",status="frozen",purpose="development_engineering",
             independent_external_claim=False,
             dataset=dict(registry_id="nih_chestxray14",unit="image",format="prepared_manifest",
                          variant="NIH ChestX-ray14 Data_Entry_2017_v2020 / archive 001",split="NIH "+mode,
                          source="https://nihcc.app.box.com/v/ChestXray-NIHCC",lineage_state="UNKNOWN",
                          selection="all_frontal",aggregation="identity_per_image",primary_labels=list(PRIMARY_LABELS),
                          label_map_reviewed=True,label_map_sha256=reference_sha,selection_rule_sha256=sha(selection),
                          manifest_sha256=sha(cohort),expected_image_inventory_sha256=audit["image_audit"]["inventory_sha256"],
                          expected_images=len(rows),expected_selected_images=len(rows),expected_patients=audit["n_patients"]),
             model=dict(registry_id=f"torchxrayvision_{variant}",variant=variant,source_commit="be1cefcc4967c1143520070fb7d760dc3d485e07",
                        checkpoint_id=f"{variant}-densenet121-d121-tw-lr001-rot45-tr15-sc15-seed0-best.pt",
                        checkpoint_sha256=proof["output_sha256"],preprocessing=NIH_PREPROCESSING_CONTRACT,
                        native_label_by_output=XRV_NATIVE_LABELS,label_map_reviewed=True,
                        label_map_sha256=output_mapping_sha256(PRIMARY_LABELS,XRV_NATIVE_LABELS),lineage_evidence_granularity="unknown"),
             execution=dict(device="cuda:0",batch_size=16,threads=2,seed=20261206,deterministic_algorithms=True,allow_tf32=False),
             evaluation=dict(probability_method="uncalibrated_sigmoid_raw_logit",calibration_bins=10,uncertainty="not_estimated"))
    _validate_config(cfg)
    protocol=bundle/f"{variant}-protocol.json"
    write(protocol,cfg)
    shutil.copyfile(protocol,evidence/f"{mode}-{variant}-protocol.json")
    (bundle/f"{variant}-protocol.sha256").write_text(sha(protocol)+"\n",encoding="ascii",newline="\n")
write(evidence/f"{mode}-input-audit.json",dict(**audit,unit="image",source_nih_attribution=True))
with tarfile.open(archive, "w") as package:
    for path in sorted(bundle.iterdir()):
        package.add(path,arcname=path.name,recursive=False)
    for row in rows:
        package.add(prepared/"images"/row["image"],arcname="images/"+row["image"],recursive=False)
print(mode,len(rows),audit["n_patients"],archive.stat().st_size,sha(archive))
