# Numerical repetition of engineering executions

The CLI allows you to compare complete directories without exposing identifiers:

    uv run --no-sync cxr-auditbench run compare --runs \
      runs/chexzero-valid-engineering-01 \
      runs/chexzero-valid-engineering-02 \
      runs/chexzero-valid-engineering-03

_ Descriptive contract for repetitions of the same development protocol. _

---

## Scope

`compare_engineering_runs(run_dirs)` accepts an orderly sequence of at least two complete execution directories. The first directory is the reference and each subsequent directory constitutes a repetition. The directories and their execution identifiers must be different. The comparison describes the scores per study saved by the runner; it does not produce a clinical conclusion or confidence intervals.

The API is in [reproducibility.py](../src/cxr_auditbench/evaluation/reproducibility.py). The current runner emits `engineering-run-0.4.0`; the analyzer maintains compatibility with historical manifests `0.1.0` - `0.3.0`.

## 🔒 Identidad e integridad

Before calculating differences, all manifests must declare `complete` state, `development_engineering` purpose and `independent_external_claim: false`. The following conditions must match:

| Grupo | Condiciones comparadas |
| --- | --- |
| Settings | `canonical_configuration_sha256` |
| Model | Full dictionary: checkpoint, source commit, file hashes and other fields |
| Data | Full identity dictionary of the dataset, `cohort_sha256` and counts |
| Tarea | Native Tags, selection, aggregation and reference policy |
| Entradas | Diccionario completo de preprocesamiento |
| Implementation | Device, software versions, seed, threads, batch size and other declared fields |
| Seudonyms | `pseudonym_key_sha256` |
| Implementation | Diccionario completo `implementation.file_sha256` |

The compact Git and the modified tree indicator may vary: a change of documentation can modify those metadata without changing the executed files. They can also vary the textual representation of the configuration, the execution identifier, the times and dates; the canonical configuration and the hashes of the implementation files remain the same.

Each `image-predictions.jsonl` and `study-predictions.jsonl` file is read as a byte snapshot and verified in front of its own SHA-256 file and registered size. Both are verified before interpreting the predictions per study. Only those fixed names are opened; the artifacts routes provided by the manifesto are not executed or routed. Symbolic links of the read files are rejected.

`case_id` keys align the studies in memory, regardless of the order of the rows or labels. Double keys, absent or different tags, absent or non-finite scores, and metadata or reference differences are rejected. The coverage by study, image and patient must match the manifesto counts. Individual keys and routes are not returned or included in errors.

The verification establishes consistency with the supplied manifesto. It does not authenticate a manifest of unknown origin, it does not show that two directories have been independently executed and does not recalculate the image media to study. The interpretation of the JSONL of images is in charge of the runner. The reading limits are 1 MiB by manifesto and 256 MiB by object of predictions.

## 📐 Diferencias calculadas

For each repetition the vector of absolute differences between scores of the same study and label is formed with respect to the first execution. **RPD** is the median of the study differences - label grouped on all declared repetitions; it is expressed in units of score and is not a relative percentage. The maximum is calculated on the same set. In addition, the independent summary of each replay is kept.

| Field by repetition | Definition |
| --- | --- |
| `rpd_median_absolute_drift` | Median of all absolute differences; for torque length, average of the two central values |
| `max_absolute_drift` | Greater absolute difference |
| `mean_absolute_drift` | Average absolute differences |
| `n_differences` | Number of numerically different scores, no tolerance or previous rounding |
| `n_compared_scores` | Number of studies per number of labels |

The `aggregate` output together represents all the differences of all the repeat with respect to the first execution; `comparisons` retains the replay summaries. A zero difference describes numerical equality in these artifacts under the proven conditions. `runtime_manifest` times come from the manifests; the comparator does not measure the inference again. The result includes its running hashes and ordinals, without copying observation identifiers. `uncertainty.status` is `not_estimated`. OTRI is not implemented; it requires a separate definition and validation for counter-current interventions.

```mermaid
flowchart LR
    accTitle: Comparison of engineering repetitions
    accDescr: Complete executions with matching identity and verified artifacts are aligned by study and label to generate aggregate differences against the first execution.
    manifests["Full Manifesto"] --> identity["Coincident identity"]
    identity --> hashes["SHA-256 and sizes"]
    hashes --> aligned["Linked studies and labels"]
    aligned --> aggregate["Differences against reference"]
```

## ▪ Use and verification

```python
from pathlib import Path
from cxr_auditbench.evaluation.reproducibility import compare_engineering_runs

result = compare_engineering_runs([
    Path("runs/reference"),
    Path("runs/repeat-1"),
    Path("runs/repeat-2"),
])
```

`ReproducibilityError`, subclass of `ValueError`, points to incomplete evidence or incompatible with a message without observation identifiers. The tests use only synthetic artifacts with exact hashes:

```bash
.venv/bin/python -m unittest tests.test_reproducibility -v
```
