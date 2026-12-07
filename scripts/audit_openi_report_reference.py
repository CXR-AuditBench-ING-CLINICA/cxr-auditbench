"""Audit exact reference-tag coverage in NLM's public Open-i report metadata."""
import hashlib
import json
from pathlib import Path
import sys
import tarfile
from xml.etree import ElementTree

archive, target = map(Path, sys.argv[1:])
terms = {"Atelectasis": "pulmonary atelectasis", "Cardiomegaly": "cardiomegaly",
         "Consolidation": "consolidation", "Edema": "pulmonary edema",
         "Pleural Effusion": "pleural effusion"}
cases = {label: 0 for label in terms}
images = dict.fromkeys(terms, 0)
tagged_reports = positive_reports = reports = links = unlinked = 0
with tarfile.open(archive, "r:gz") as source:
    for member in source:
        if not member.isfile() or not member.name.lower().endswith(".xml"):
            continue
        if not 0 < member.size <= 2_000_000:
            raise ValueError("Unexpected report size.")
        with source.extractfile(member) as stream:
            report = ElementTree.fromstring(stream.read())
        tags = {(tag.text or "").split("/", 1)[0].strip().casefold()
                for tag in report.findall("./MeSH/major")}
        labels = {label for label, token in terms.items() if token in tags}
        pointers = len(report.findall("./parentImage"))
        for label in labels:
            cases[label] += 1
            images[label] += pointers
        reports += 1
        tagged_reports += bool(tags)
        positive_reports += bool(labels)
        links += pointers
        unlinked += not pointers
with archive.open("rb") as stream:
    source_digest = hashlib.file_digest(stream, "sha256").hexdigest()
result = dict(source_url="https://openi.nlm.nih.gov/imgs/collections/NLMCXR_reports.tgz",
              source_sha256=source_digest,
              study="Exact-base-term coverage census of the NLM public report release.",
              scope="Report-level tag presence. Absence is not a verified negative. Multiple images can share one report.",
              source_code_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
              reports=reports, reports_with_major_tags=tagged_reports, reports_with_one_or_more_mapped_tags=positive_reports,
              image_links=links, reports_without_image_link=unlinked,
              mapped_findings={label: {"mesh_major_base": terms[label], "reports_with_tag": cases[label],
                                      "linked_images_in_tagged_reports": images[label]} for label in terms})
target.write_text(json.dumps(result,indent=2,allow_nan=False)+"\n",encoding="utf-8",newline="\n")
