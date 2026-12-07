"""Build a static observatory from a pinned evidence package."""
from argparse import ArgumentParser
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory

from .exports import save_json, write_cards, write_figures, write_tables
from .register import build_register
from .sources import Sources, hash_bytes

def build(repo,scale,pilot,followup,mvp,output,private,validation=None):
    if output.exists():
        raise FileExistsError("Choose a new output directory.")
    static=repo/"observatory"
    s=Sources(static/"sources-v1.json",dict(repo=repo,scale=scale,pilot=pilot,followup=followup,mvp=mvp))
    validation_manifest = static / "sources-validation-v1.json"
    if validation is not None:
        added = Sources(validation_manifest, {"validation": validation})
        if added.records.keys() & s.records.keys():
            raise ValueError("Validation evidence IDs collide with historical sources.")
        for record in added.records.values():
            record["name"] = "VALIDATION_EVIDENCE/" + Path(record["name"]).name
            record["included_in_exports"] = True
        s.records.update(added.records)
        s.contents.update(added.contents)
    result=build_register(s)
    release = "v0.1.0-evidence.3" if validation is not None else "v0.1.0-rc.1"
    if validation is not None:
        result["release"] = release
    result["release_scope"]="private research evidence; attribution-only maps" if private else "sanitized aggregate public-facing export"
    if not private:
        result["artifacts"]={key:r for key,r in result["artifacts"].items() if not key.startswith("map_")}
    output.parent.mkdir(parents=True,exist_ok=True)
    with TemporaryDirectory(dir=output.parent,prefix="observatory-build-") as work:
        root=Path(work)/"site"
        root.mkdir()
        for name in ("index.html","app.js","style.css","favicon.svg"):
            shutil.copyfile(static/name,root/name)
        result["figures"]=write_figures(root/"SCIENTIFIC_FIGURES",result,s,private)
        write_tables(root/"SCIENTIFIC_TABLES",result)
        if "reproduce_guide" in s.contents:
            (root/"REPRODUCE_MVP.md").write_bytes(s.contents["reproduce_guide"])
        save_json(root/"ARCHIVE002_BENCHMARK_RESULTS.json",s.json("common"))
        save_json(root/"COMMON_COHORT_BENCHMARK_RESULTS.json",s.json("common_full" if "common_full" in s.records else "common"))
        if validation is not None:
            evidence = root / "VALIDATION_EVIDENCE"
            evidence.mkdir()
            for key, record in added.records.items():
                name = Path(record["name"]).name
                (evidence / name).write_bytes(added.contents[key])
        write_cards(root/"UPDATED_MODEL_AUDIT_CARDS",result)
        save_json(root/"LIMITATION_EVIDENCE_REGISTER.json",result)
        files={p.relative_to(root).as_posix():hash_bytes(p.read_bytes()) for p in sorted(root.rglob("*")) if p.is_file()}
        manifest=dict(schema="cxr-observatory-manifest-1", release=release,evidence_records=len(result["records"]),
                      models=len(result["models"]),figures=len(result["figures"]),scope=result["release_scope"],
                      source_manifest_sha256=hash_bytes((static/"sources-v1.json").read_bytes()),files=files,
                      data_boundary="Aggregate derived evidence only. NIH Clinical Center provides the source images and metadata.")
        if validation is not None:
            manifest["validation_source_manifest_sha256"] = hash_bytes(validation_manifest.read_bytes())
            manifest["base_release"] = "v0.1.0-rc.1"
        save_json(root/"SCIENTIFIC_OBSERVATORY_MANIFEST.json",manifest)
        root.rename(output)
    return manifest

def main():
    args=ArgumentParser(description=__doc__)
    for name in ("repo","scale","pilot","followup","mvp","output"):
        args.add_argument(name,type=Path)
    args.add_argument("--private",action="store_true")
    args.add_argument("--validation", type=Path, help="Directory containing pinned aggregate validation JSON inputs.")
    a=args.parse_args()
    result=build(a.repo,a.scale,a.pilot,a.followup,a.mvp,a.output,a.private,a.validation)
    print(f"Built {result['models']} models, {result['evidence_records']} records, {result['figures']} figures.")

if __name__=="__main__":
    main()
