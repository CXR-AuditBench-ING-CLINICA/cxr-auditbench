"""Create a portable aggregate manuscript inventory from the audited source map."""
from hashlib import sha256
import json
from pathlib import Path
import re
import shutil
import sys

output, previous, frozen, repo = map(Path, sys.argv[1:])
mapped = json.loads((previous/"MANUSCRIPT_EVIDENCE_MAP.json").read_bytes())
old_release = json.loads((frozen/"MVP_RELEASE_MANIFEST.json").read_bytes())
files = {}
destinations = {}

def digest(path):
    return sha256(path.read_bytes()).hexdigest()

def dump(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")

def bind(path, prior_sha=None):
    name = path.relative_to(output).as_posix()
    content = digest(path)
    artifact_id = "sha256:" + content
    entry = {"path": name, "sha256": content}
    if prior_sha is not None and prior_sha != content:
        entry["historical_source_sha256"] = prior_sha
    if artifact_id in files and files[artifact_id]["path"] != name:
        return artifact_id
    files[artifact_id] = entry
    return artifact_id

def migrate(item):
    src = Path(item["path"])
    previous_sha = item["sha256"]
    if digest(src) != previous_sha:
        raise ValueError(f"Historical source bytes differ for {src.name}")
    if str(src) in destinations:
        return destinations[str(src)]
    subdir = output/"evidence"
    dst = subdir/src.name
    if src.name == "lineage.csv":
        assert digest(repo/"registry/lineage.csv") == previous_sha
        dst = subdir/"registry"/src.name
    if src.name == "LIMITATION_EVIDENCE_REGISTER.json":
        src = frozen/"PUBLIC"/src.name
        trusted = old_release["packages"]["public"]["manifest_sha256"]
        manifest = src.parent/"SCIENTIFIC_OBSERVATORY_MANIFEST.json"
        assert digest(manifest)==trusted
        assert digest(src)==json.loads(manifest.read_bytes())["files"][src.name]
        assert json.loads(src.read_bytes())["records"] == json.loads(Path(item["path"]).read_bytes())["records"]
        dst = subdir/"FROZEN_PUBLIC_EVIDENCE_REGISTER.json"
    if src.name == "cross-node-audit.json":
        old = json.loads(src.read_bytes())
        for row in old["models"].values():
            row.pop("first_source_sha256")
        dst = subdir/"CROSS_NODE_AGGREGATE.json"
        dump(dst, old)
    else:
        if dst.exists():
            assert digest(dst) == digest(src)
        else:
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(src,dst)
    identity = bind(dst, previous_sha)
    destinations[item["path"]] = identity
    return identity

claims = {}
for name, row in mapped["claims"].items():
    claims[name] = dict(claim=row["claim"], locator=row["locator"], source=migrate(row["source"]),
                       supporting_sources=[migrate(src) for src in row["supporting_sources"]])

def add(key, claim, name, locator, *support):
    claims[key] = dict(claim=claim, locator=locator, source=bind(output/name),
                       supporting_sources=[bind(output/path) for path in support])

add("R13","Direct numerical comparison of the two common-cohort metrics with scikit-learn",
    "evidence/NIH_METRIC_ORACLE_COMPARISON.json","/models and tolerance","RELATED_WORK_MATRIX.md")
add("R14","Classification attribution on held-out NIH box strata with controls",
    "evidence/NIH_SPATIAL_EXPANSION.json","/support and /models")
add("R15","Homogeneous A100 profiling and fresh image-to-score replay with explicit gate",
    "evidence/NIH_GPU_REPLAY_PROFILE.json","/trials, /replay_pass and /atol","evidence/NIH_GPU_REPLAY_DIAGNOSTIC.json","evidence/NIH_GPU_JOB_ACCOUNTING.txt")
add("R16","Aggregate-only dissemination and verification of the evidence release",
    "observatory/SCIENTIFIC_OBSERVATORY_MANIFEST.json","version and file hashes")
add("R17","Paired XRV score response under observed NIH acquisition projection",
    "evidence/NIH_MATCHED_PROJECTION_SCORE_CHANGE.json","/models, /pairs and /patients")
claims["X01"]["supporting_sources"].append(bind(output/"EXTERNAL_ADMISSION.md"))
claims["RW1"]["supporting_sources"].append(bind(output/"RELATED_WORK_MATRIX.md"))
study = (output/"MANUSCRIPT_DRAFT.md").read_text(encoding="utf-8")
keys = set(re.findall(r"\b(?:Q|RW|M|P|S|B|R|X)\d{1,2}\b",study))
if not keys <= claims.keys():
    raise ValueError(f"Unbound manuscript claims: {keys - claims.keys()}")
for entry in files.values():
    path = output/entry["path"]
    assert path.resolve().is_relative_to(output.resolve()) and not path.is_symlink()
    assert digest(path)==entry["sha256"]
dump(output/"MANUSCRIPT_EVIDENCE_MAP.json", dict(schema="cxr-portable-claim-map-2", version="v0.1.0-evidence.2",
    locator_convention="Paths relative to this package and artifact IDs derived from file SHA256. Historical digests accompany transformed aggregate copies.",
    claims=claims, artifacts=files))
trace = json.loads((previous/"UPDATED_TRACEABILITY.json").read_bytes())
old = Path(trace["baseline"]["path"])
assert digest(old) == trace["baseline"]["sha256"]
f = output/"evidence/HISTORICAL_REQUIREMENTS_AND_FINDINGS.csv"
shutil.copyfile(old, f)
trace["baseline"]={"path":f.relative_to(output).as_posix(),"sha256":digest(f)}
for row in trace["records"]:
    key=row["prior"]["id"]
    extra={"P3":["R16"],"E05":["R13"],"E13":["R14"],"E15":["R15"],"E16":["R15"],"C04":["R15"],
           "CXR-014":["R15"],"E12":["R14"]}.get(key,[])
    row["evidence_release_claims"]=extra
    if key in ("E15","E16","C04","CXR-014"):
        row["followup_limitation"]="Aggregate and fixed-score replay verified. Fresh replay with historical batch/runtime matched on 128 NIH images. Off-configuration replay exceeded the threshold. Full-cohort replay remains unverified."
    if key in ("E12","E13"):
        row["followup_limitation"]="Expanded box attribution assessed on compatible NIH labels. Segmentation status stays as historically recorded."
assert len(trace["records"])==57
dump(output/"UPDATED_HISTORICAL_TRACEABILITY.json",trace)
print(len(claims),len(files),len(trace["records"]))
