"""Quantify matched score changes for a real acquisition feature recorded in NIH."""
from collections import defaultdict
import hashlib
import json
from pathlib import Path
import sys

import numpy as np

from cxr_auditbench.evaluation.image_research import draw_patients, interval, paired_records
from cxr_auditbench.inference import PRIMARY_LABELS

first, second, output = map(Path, sys.argv[1:])
(_, _), hashes, (reference, xrv_ch, xrv_nb, patient, view, keys) = paired_records(first, second)
strata = defaultdict(lambda: [[], []])
for i, (person, projection, labels) in enumerate(zip(patient, view, reference)):
    strata[(person, tuple(labels))][("PA","AP").index(projection)].append(i)
pairs = []
for pa, ap in strata.values():
    pairs.extend(zip(sorted(pa,key=lambda i:keys[i]), sorted(ap,key=lambda i:keys[i])))
pa, ap = np.asarray(pairs).T
assert len(pa) == len(set(pa)) == len(set(ap)) == 4223
assert np.array_equal(reference[pa], reference[ap])
assert np.array_equal(patient[pa], patient[ap])
weights, index = draw_patients(patient[pa], 2000, 260617)
counts = np.bincount(index)
n = weights @ counts
summary = {}
for model, scores in (("mimic_ch",xrv_ch),("mimic_nb",xrv_nb)):
    change = scores[ap]-scores[pa]
    sums = np.zeros((len(counts),len(PRIMARY_LABELS)))
    np.add.at(sums,index,change)
    distribution = (weights @ sums)/n[:,None]
    summary[model] = {label:dict(signed_mean=float(change[:,j].mean()),
                                 median_absolute_change=float(np.median(np.abs(change[:,j]))),
                                 **interval(distribution[:,j],True,.995,.95))
                      for j,label in enumerate(PRIMARY_LABELS)}
payload=dict(scope="Matched observational AP minus PA scores within NIH. Real acquisition metadata, no assigned intervention or clinical equivalence.",
             pairs=len(pa), patients=int(len(set(patient[pa]))),source_run_manifest_sha256=hashes,
             membership_sha256=hashlib.sha256("".join(keys[i]+keys[j] for i,j in pairs).encode()).hexdigest(),
             seed=260617,replicates=2000,confidence_level=.995,
             multiplicity="Bonferroni over five findings and two configurations for mean score contrasts.",
             models=summary)
output.write_text(json.dumps(payload,indent=2,allow_nan=False)+"\n",encoding="utf-8")
