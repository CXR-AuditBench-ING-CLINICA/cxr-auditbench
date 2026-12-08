"""Bind prior Archive002 contrasts to actual frozen source identities."""
import hashlib,json
from pathlib import Path
import sys
nih,private,preceding,scale,out=map(Path,sys.argv[1:])
def read(p): return json.loads(p.read_bytes())
def digest(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def canon(rows): return hashlib.sha256(json.dumps(rows,sort_keys=True,separators=(",",":")).encode()).hexdigest()
manifest=nih/"expanded-analysis-inputs/cohort.jsonl"
ref={r["source_image_sha256"]:r for line in manifest.read_bytes().splitlines() if (r:=json.loads(line))["relative_path"].startswith("archive-002/images/")}
comparison=read(preceding/"COMMON_COHORT_BENCHMARK_RESULTS.json")
inputs={m:private/file for m,file in (("medclip","archive-002-medclip.json"),("cxr_clip","archive-002-cxr_clip.json"),("chexzero","archive-002-chexzero-shard.json"))}
objects={m:read(f) for m,f in inputs.items()}
assert comparison["source_cohort_sha256"]==digest(manifest)
assert comparison["source_run_sha256"]=={m:digest(f) for m,f in inputs.items()}
def keys(model): return {r["source_image_sha256"] for r in objects[model]["records"]}
assert keys("medclip")==keys("cxr_clip")==set(ref)
assert len(keys("chexzero"))==128 and keys("chexzero")<=set(ref)
identity={}
for cohort,models,subset,report in (
    ("archive002",("medclip","cxr_clip"),keys("medclip"),comparison["comparisons"][0]),
    ("archive002_chex_shard",("chexzero_single","chexzero_published_ensemble_10"),keys("chexzero"),comparison["comparisons"][1])):
    selected=[ref[k] for k in sorted(subset)]
    patients=len({r["patient_group_id"] for r in selected})
    assert report["patients"]==patients and report["images"]==len(selected)
    config={model:objects[model]["configuration_sha256"] for model in models if model in objects}
    if not config:
        legacy=read(scale/"evidence/chexzero-ensemble-nih-archive001-results.json")
        config={models[0]:objects["chexzero"]["implementation_sha256"],models[1]:legacy["ensemble_artifact_sha256"]}
    identity[cohort]=dict(images=len(selected),patients=patients,models=list(models),cohort_sha256=canon(selected),
                          protocol_sha256=comparison["protocol_sha256"],configuration_sha256=config,
                          parent_cohort_sha256=digest(manifest))
(out/"archive002-cohort-evidence.json").write_text(json.dumps(identity,indent=2)+"\n",encoding="utf-8")
print(json.dumps(identity))
