"""Official NIH expert-reference overlap and reader disagreement before score inspection."""
from collections import Counter, defaultdict
import csv
from hashlib import sha256
from itertools import combinations
import json
from pathlib import Path
import sys

from freeze_nih_official_test import summary


def read(path):
    with path.open(encoding="utf-8-sig",newline="") as handle:
        return list(csv.DictReader(handle))


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def status(row,label):
    code=row.get(label,"").strip().upper()
    if code=="YES":
        return "positive"
    if code=="NO":
        return "negative"
    if code in ("HEDGE","UNCERTAIN"):
        return "uncertain"
    return "missing"


def audit(root, selection_path, output, precision_path):
    selection=json.loads(selection_path.read_bytes())
    labels=selection["labels"]
    source=root/"Data_Entry_2017_v2020.csv"
    test_file=root/"test_list.txt"
    n=dict()
    for row in read(source):
        name=row["Image Index"]
        if name in n:
            raise ValueError("Duplicate metadata Image Index")
        n[name]=row
    test=test_file.read_text().splitlines()
    if len(test)!=len(set(test)) or not set(test)<=n.keys():
        raise ValueError("Invalid official test frame")
    official=set(test)
    metadata=[]
    for key in test:
        row=n[key]
        tokens=set(row["Finding Labels"].split("|"))
        metadata.append(dict(patient=row["Patient ID"],view=row["View Position"],
                      references={label:int(native in tokens) for label,native in labels.items()}))
    precision=dict(status="MEASURED_OFFICIAL_TEST_METADATA",official_source="NIH Clinical Center",
        source_metadata_sha256=digest(source),test_list_sha256=digest(test_file),selection_sha256=digest(selection_path),
        official_test=summary(metadata,labels),
        projections={view:summary([row for row in metadata if row["view"]==view],labels) for view in ("AP","PA")},
        precision_plan=selection["precision"],bootstrap=selection["bootstrap"],
        scope="Metadata frame before expanded image eligibility. Effective count uses ICC sensitivity, not model-score estimates.")
    precision_path.write_text(json.dumps(precision,indent=2,allow_nan=False)+"\n",encoding="utf-8")
    data=root/"expert"
    groups={}
    seen={}
    for name, adjudicated, readers, image_column, mapping in (
        ("all_findings_PA","all_findings_expert_labels_test_labels.csv","all_findings_expert_labels_test_individual_readers.csv","Image ID",labels),
        ("four_findings_test","four_findings_expert_labels_test_labels.csv","four_findings_expert_labels_individual_readers.csv","Image Index",
         {"Pneumothorax":"Pneumothorax"}),
    ):
        final=read(data/adjudicated)
        if name=="four_findings_test":
            final=[r for r in final if r.get("Set Id","test").lower()=="test"]
        source_keys=[r[image_column] for r in final]
        if len(set(source_keys))!=len(source_keys):
            raise ValueError("Duplicate adjudicated image")
        records=[r for r in final if r[image_column] in official]
        matched={r[image_column] for r in records}
        seen[name]=matched
        votes=defaultdict(dict)
        repeated_votes=set()
        repeated_rows=0
        for row in read(data/readers):
            key=row["Image ID"]
            if key not in matched or (name=="four_findings_test" and row.get("Set ID","").lower()!="test"):
                continue
            reader_id=row["Reader ID"]
            if (key,reader_id) in repeated_votes:
                repeated_rows+=1
                continue
            if reader_id in votes[key]:
                repeated_rows+=2
                repeated_votes.add((key,reader_id))
                del votes[key][reader_id]
                continue
            if n[key]["Patient ID"]!=row["Patient ID"]:
                raise ValueError("Reader patient binding differs")
            votes[key][row["Reader ID"]]=row
        per={}
        for canonical,native in mapping.items():
            contingency=Counter()
            positive,negative=set(),set()
            discord,pairs,hetero,vote_hedges,vote_missing=0,0,0,0,0
            for row in records:
                key=row[image_column]
                raw=n[key]
                if row["Patient ID"]!=raw["Patient ID"]:
                    raise ValueError("Adjudicated patient identity differs")
                outcome=status(row,native)
                weak="positive" if native in raw["Finding Labels"].split("|") else "negative"
                contingency[f"expert_{outcome}_weak_{weak}"]+=1
                if outcome=="positive":
                    positive.add(row["Patient ID"])
                elif outcome=="negative":
                    negative.add(row["Patient ID"])
                answers=[status(reader,native) for reader in votes[key].values()]
                vote_hedges+=answers.count("uncertain")
                vote_missing+=answers.count("missing")
                qualified=[x for x in answers if x in ("negative","positive")]
                hetero+=int(len(set(qualified))>1)
                for a,b in combinations(qualified,2):
                    pairs+=1
                    discord+=int(a!=b)
            per[canonical]=dict(contingency=dict(contingency),positive_patients=len(positive),negative_patients=len(negative),
                reader_pair_count=pairs,reader_discordant_pairs=discord,
                reader_pair_disagreement=discord/pairs if pairs else None,
                images_with_binary_reader_disagreement=hetero,uncertain_reader_votes=vote_hedges,
                missing_reader_votes=vote_missing)
        groups[name]=dict(publisher_rows=len(final),official_test_overlap_images=len(records),
            patients=len({r["Patient ID"] for r in records}),with_reader_rows=sum(bool(v) for v in votes.values()), duplicate_reader_keys_excluded=len(repeated_votes), duplicate_reader_rows_excluded=repeated_rows,
            with_overlap_projection_counts=dict(Counter(n[key]["View Position"] for key in matched)),
            sha256=dict(adjudication=digest(data/adjudicated),individual_readers=digest(data/readers)),labels=per)
    results=dict(status="MEASURED_REFERENCE_METADATA",clinical_claim="None; publisher-selected expert subsets.",
        groups=groups,both_collections_official_overlap=len(seen["all_findings_PA"]&seen["four_findings_test"]),
        do_not_conflate="All-findings comparison preserves the five common labels. Four-findings reports Pneumothorax as an exact reference-only endpoint; airspace opacity is not mapped to consolidation.",
        reference_source="https://docs.cloud.google.com/healthcare-api/docs/resources/public-datasets/nih-chest#additional_labels")
    output.write_text(json.dumps(results,indent=2,allow_nan=False)+"\n",encoding="utf-8")
    print(json.dumps({k:(v["official_test_overlap_images"],v["patients"]) for k,v in groups.items()}))


if __name__=="__main__":
    audit(*map(Path,sys.argv[1:]))
