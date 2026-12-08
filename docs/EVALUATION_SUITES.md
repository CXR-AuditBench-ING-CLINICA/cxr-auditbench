# In-memory evaluation libraries

_ MVP software prepared for frozen protocols; the checks of this delivery use only synthetic inputs. _

---

## - Contracts and scope

These modules receive observations or summaries already prepared in memory. They do not open images, datasets, models or predictive tables. The observation unit, label correspondence, matching, public categories and the validity of the interventions should be established before calling them. No function assigns PASS/FAIL clinical statements or a composite safety score.

| Biblioteca | Staff case | Resultado principal |
| --- | --- | --- |
| `uncertainty.py` | `bootstrap_binary` | Intervales by label by resampling of complete groups |
| `selective_prediction.py` | `summarize_selective_binary` | Risks -coverage and AURC with explicit decision rule |
| `comparisons.py` | `summarize_external_gap` | EGG per site, WSP and PRR optional |
| `comparisons.py` | `summarize_subgroups` | Support and SPR of declared groups |
| `comparisons.py` | `summarize_paired_shift` | SRI, CCR and related descriptive changes |

Labels should be whole 0/1.. Incompatible sizes, absent or non-finite values, boolean used as numbers and unordered containers are rejected. Ranking scores may be out of [0,1]. Brier/ECE require `probabilities=True` and [0,1] scores; that statement does not show calibration. Errors do not include the values provided or patient identifiers. The names of sites, groups and transformations returned must be public configuration labels.

Empty inputs, of a single class or without the declared support produce `insufficient_evidence` for the affected analysis. A poorly formed input produces `ValueError`. `descriptive` and `estimated` describe the calculation made; they do not amount to a clinical decision. The minima are operational engineering rules that must be presspecified and justified for the study, and do not guarantee statistical accuracy.

## 🎲 Incertidumbre agrupada

The group bootstrap serves the dependence within each group, but its adequacy depends on the design and sample model. [^1] This implementation presupposes interchangeable groups and preserves all rows of each selected group. It does not mix a patient's rows independently or model additional groupings, complex sampling or changes between sites.

```python
bootstrap_binary(
    y_true, scores, group_ids, *, probabilities=False, bins=10,
    iterations=1000, seed=0, confidence_level=0.95,
    min_groups=5, min_class_groups=2, min_usable_fraction=0.8,
)
```

In each replica, as many groups as original groups are removed with replacement, with equal probability per group. A repeated selection adds again all their observations. The resulting metrics weigh observations, do not assign the same weight to each patient; with different group sizes, the number of rows per replica may vary. `group_ids` supports not empty or whole chains and is never returned. Its canonical order is by type and value; the local RNG is `random.Random(seed).randrange`without changing the global generator. Python's version should be kept in the manifesto to reproduce the environment.

A bilateral percentile interval is calculated, at 95% by default, with the `(1-level)/2` and `1-(1-level)/2` of the usable replicas.[^2] The quantil uses linear interpolation: for `m` values sorted, `h=(m-1)*p`; interpolates between the indexes adjacent to the `h`, according to the convention also documented as `linear`.[^3] The module uses only the standard library, without relying on SciPy or NumPy. It does not implement BCa, stratification or bias corrections.

The result declares method, seed, level, iterations requested and tried, groups with each class, replicas of a single class and replicas utilizables/no usable by metric. AUROC does not exist if a replica lacks a class; AP does not exist if it lacks positive. Brier/ECE remains calculable for those replicas if they were declared to be probable. The interval is retained only with at least `max(2,ceil(iterations*min_usable_fraction))` usable replicas; the calculation is conditioned to the usable subset when they are downloaded. The correct ratio must be reviewed and not set out on its own.

Insufficient or at least `min_class_groups` groups containing each class prevent resampling and return `None` limits. Mixed groups count for both classes. They are allowed between 2 and 100000 iterations as software limits: the lower end allows synthetic testing, and it is not a scientific recommendation. `min_groups=5` also represents a guarantee of sufficiency. A degenerated interval can result from the inputs, such as a perfect AUROC in all replicas; no lack of uncertainty outside of that cohort.

## ▪ Selective prediction

The selective risk is the average loss in the accepted observations and the coverage is its fraction over the total. [^4] The function requires a decision-making and confidence threshold provided by the caller:

```python
summarize_selective_binary(
    y_true, scores, confidence, *, decision_threshold,
    min_samples=2, min_class_count=1,
)
```

The binary decision is `score >= decision_threshold` and the loss is the 0/1 error against the reference. The most reliable observations are accepted first, always incorporating all the confidence points together. The function does not transform scores into confidence, does not select thresholds and does not mean that confidence is a probability. Risks-coverage is an established metric; the result explicitly labels the used numerical convention.

The curve contains only achievable coverage. AURC is calculated as `sum((coverage_k-coverage_previous)*risk_k)`, with extreme right rectangles. It does not use trapecia or solve emates according to the order of the rows. The risk to zero coverage remains `None`; no zero risk point is invented. With insufficient global support, AURC is `None` and the preserved curve is only descriptive. No abstention model is adjusted or a guaranteed error level is demonstrated.

## 📏 Comparaciones propuestas

The following abbreviations are retained as **PROJECT_PROPOSED**, with project operational formulas. They are not presented as clinically validated indexes. AUROC/AP/Brier/ECE base metrics and the bootstrap or risk-coverage retain their own definitions. AUROC/AP of an isolated cohort are kept as descriptive performance in `metrics.json`; they are not placed in the external generalization dimension and cannot approve an external rule.

`metric` and `higher_is_better` are declared. `q` quality is the value of the metric when it is better, and its negative when it is better. AUROC/AP requires positive orientation; Brier/ECE requires negative orientation. WSP with a loss is therefore expressed on the negative scale of that loss and the original base value is also preserved.

| Proposed chemical | Formula | Status |
| --- | --- | --- |
| EGG | `q_reference - q_external` | Same label, task and scale; an external improvement produces negative gap |
| WSP | `min(q_site)` | All declared sites have support; not an insufficient site is replaced |
| PRR | `q_external / q_reference` | Only non-negative rate, explicit justification and positive reference |
| SPR | `max(q_group) - min(q_group)` | At least two groups declared and all with support |
| SRI | `abs(q_clean-q_transformed)/max(abs(q_clean),epsilon)` | explicit positive `epsilon`; validated intervention and objective preservation |
| CCR | `N(decision_clean == decision_transformed)/N_pairs` | Same rule of decision, aligned pairs and intervention that preserves the objective |

SRI is not a difference in percentage points and can exceed 1, especially close to zero quality. CCR high may include wrong but consistent decisions. The error rate change and absolute shift of scores are reported separately as descriptive; they do not replace these formulas or prove causal dependence on a shortcut.

```python
summarize_external_gap(
    reference, external_sites, *, metric, higher_is_better,
    min_samples, min_class_count,
    ratio_meaningful=False, ratio_basis=None,
)

summarize_subgroups(
    y_true, scores, subgroups, *, metric, higher_is_better,
    min_group_size, min_class_count, probabilities=False, bins=10,
)

summarize_paired_shift(
    y_true, clean_scores, transformed_scores, *, decision_threshold,
    metric, higher_is_better, epsilon, min_samples, min_class_count,
    transformation_id, transformation_validated, preserves_target,
    probabilities=False, bins=10,
)
```

`reference` and the values of `external_sites` are summaries by label with `n`, `positives`, `negatives` and the field of the metric, compatible with `summarize_binary`. Sites use a map of public labels to summaries. The function does not certify that a site is external or detects contamination. PRR is disabled by default and is rejected for AUROC/AP; a reason between AUROC is not interpreted as standard performance retention.

`subgroups` is a map of public categories to boolean masks with one entry per observation. It can contain overlapping groups or leave unassigned observations; both counts are reported. SPR is complete if `None` is missing support in any group; `spr_among_eligible_groups` is a partial description labeled separately. WSP follows the same rule for sites and distinguishes `wsp_among_eligible_sites`. These selections should not be used to hide groups or unfavorable sites.

The pairs limpios/transformados they are aligned by position and the caller must verify their identity in advance. Only the same reference is accepted on both sides. The library does not inspect images or validate interventions: it requires explicit Boolean statements `transformation_validated` and `preserves_target`. If any is missing or is false, SRI/CCR They're left `None` with insufficient evidence, although descriptive changes of scores are maintained. Comparations do not calculate intervals; `uncertainty.status` is `not_estimated`. The bootstrap of a cohort does not replace a specific interval for its matched difference or between sites.

## ▪ Flow and verification

```mermaid
flowchart LR
    accTitle: Memory evaluation without experiments
    accDescr: A previously declared protocol defines the entries and rules. Libraries validate support and produce descriptive metrics or insufficient evidence, without running models or reading datasets.
    protocol["Protocol and explicit rules"] --> inputs["In memory"]
    inputs --> checks["Types, pairing and support"]
    checks --> established["Base and uncertainty"]
    checks --> proposed["Proposed comparisons"]
    established --> evidence["Description and limitations"]
    proposed --> evidence
```

The delivery includes only synthetic evidence; it does not allow inference or assessment of actual data.

```bash
.venv/bin/python -m unittest \
  tests.test_evaluation_uncertainty \
  tests.test_selective_prediction \
  tests.test_evaluation_comparisons -v
```

## ▪ Orquestation and preparation without execution

`evaluation.pipeline` connects the six suites, the cross-sectional repeatability and the audit card. It exposes two different operations:

```python
prepare_analysis(protocol_path: Path, destination: Path) -> dict
analyze_run(run_dir: Path, protocol_path: Path, output_dir: Path) -> dict
```

`prepare_analysis` only reads and validates the YAML of the protocol and writes a new folder with `protocol.yaml` and `analysis-plan.json`. It returns `status: prepared_not_executed`. It does not inspect run routes, subgroup metadata, predictions, images or models, even if those routes appear in the protocol. The preparation does not then automatically invoke the analysis.

`analyze_run` is a separate manual operation for the authorized analysis environment. Read only complete manifests and existing prediction artifacts; check sizes and SHA-256 of JSONL images and studies before interpreting records. Never run inference, checkpoints load or open images. The tests of this delivery invoke this function exclusively on temporary synthetic files.

The protocol should use `schema_version: analysis-protocol-0.1.0`, `status: frozen`, `purpose: development_engineering` and `independent_external_claim: false`. Your labels must match exactly and in order with the manifesto. `probabilities` must match `manifest.model.probabilities`; for old CheXzero manifests that lack the field your `true` historical contract is preserved. Other models must declare it explicitly.

The template [analysis. example.yaml](../configs/analysis.example.yaml) contains all mandatory settings. Its numbers are engineering examples, including decisions to 0.5: they must be reviewed and prespected for each protocol. The frozen template illustrates the format and does not authorize experiments. The secure YAML reader is used already included in the project; no dependencies are added.

| Contrato YAML | Contenido |
| --- | --- |
| `labels`, `probabilities` | Native and semantic scores |
| `calibration.bins` | Express number of ECE intervals |
| `bootstrap` | `iterations`, `seed`, `confidence_level: 0.95`, `min_groups`, `min_class_groups`, `min_usable_fraction` |
| `support` | `min_samples` and `min_class_count` for comparisons and base evidence |
| `selective` | Tab threshold, minimum and `confidence: distance_from_decision_threshold` |
| `paired` | AUROC/AP and `epsilon`-positive quality technique |
| `decision_rules` | Rules for `dimension.metric.label` key, default vacuum |

The selective trust of this version is exactly `abs(score-decision_threshold)`It is a distance in units of score and is not interpreted as a probability of success. The intervals that feed the contract `lower_95_ci`/`upper_95_ci` should be 0.95; other levels are rejected. Evidence of external generalization requires EGG/WSP of comparisons between declared sites. AUROC/AP of the main cohort is preserved as a descriptive base line in `metrics.json` and does not present itself as external evidence.

The following inputs are optional. Their omission or lack of mapping review are reported as insufficient evidence. When an entry is declared and enabled for analysis, an non-existing route, an incomplete manifesto or poorly formed, inconsistent or altered artifacts are rejected with `AnalysisError`; they are not silently converted into an omitted suite. Relative routes are interpreted with respect to the protocol directory and are only inspected when invoking the explicit analysis. Preparation allows future routes without inspection.

| Entrada opcional | Contrato |
| --- | --- |
| `subgroup_metadata` | `{path, allowed_values: {field: [public_value, ...]}}`; JSONL with `case_id` and `groups` per study |
| `reference_run`, `external_runs` | Public reference and map `site: run_dir`, along with `label_maps_reviewed: true` |
| `paired_runs` | Public map `transformation: {run_dir, kind, validated, preserves_target}` |
| `repeat_runs` | Lista ordenada opcional de al menos dos directorios de repeticiones controladas |

Metadata should cover exactly the set of studies, without duplicates. Only fields and categories authorized by `allowed_values` are reported; foreign or missing values in those fields cause an error without printing their content. Each approved campo/valor combination generates a mask. SPR considers the complete set of declared masks, which can be overstated; no categories are invented for unknown values. Unselected fields are not exported.

External comparisons require the same checkpoint and source code of the model, preprocessing and labels, in addition to the map review statement. EGG is kept by site in the metrics; its summary input of evidence is the greatest gap between declared sites. WSP is the lowest quality between sites with full coverage. The software does not certify external independence or no contamination.

The pairs require exactly the same study keys, patient grouping and references; the image identifiers may vary with the transformation. `kind` is `shortcuts` or `acquisition_robustness`. SRI/CCR are only estimated if the intervention is validated and preserves the target. The evidence entries are called `sri@transformation` and `ccr@transformation`, so that the rules are not implicitly shared between different transformations.

The repeatability uses `compare_engineering_runs` on `repeat_runs`The first route on that list is the reference of the repetitions; the main run is not implicitly added. The complete comparator and its manifest hashes are kept at the source `reproducibility.rpd_median_absolute_drift.all` is the median of all absolute differences studied - label grouped on repetitions, and `reproducibility.max_absolute_drift.all` is the maximum of the same set `comparisons`; the global aggregate is in `aggregate`. No intervals are invented. OTHER remains absent until you set and validate your estimation with clinically valid pairs. An empty or omitted list produces insufficient evidence.

```yaml
decision_rules:
  calibration.brier.Edema:
    direction: lower_is_better
    pass: 0.10
    warn: 0.20
    use_confidence_bound: true
```

This rule illustrates syntax; its limits do not have clinical validation. `decision_rules` only supports metrics and transformations recognized by the protocol. Each rule contains `direction`, `pass`, `warn` and `use_confidence_bound`. Without a rule `INSUFFICIENT_EVIDENCE` is obtained, even if there is a numerical estimate. Insufficient support suppresses the audit estimate even when a rule would use the point only; the descriptives and their denominators remain available in `metrics.json`.

The analysis writes a new, unoverwritten directory with `metrics.json`, `evidence.json`, `provenance.json`, `protocol.yaml` and `analysis-result.json`. The provenance of SHA-256 from the protocol and from each read manifesto, plus the hash of the selected metadata. It does not export patient keys, study or image. The names of sitio/transformaci and permitted values come from the public protocol, not from values discovered during the analysis.

The `card/` subfolder contains the JSON/Markdown/HTML card, its manifesto and basheed copies of `metrics.json`, `protocol.yaml` and `provenance.json`, which are the evidence references. The integration uses `build_audit_card` and `write_audit_card`; if this implementation is not available, the analysis fails explicitly and does not declare a complete package. A global security state is not calculated.

The integration tests remain synthetic:

```bash
.venv/bin/python -m unittest tests.test_evaluation_pipeline -v
```

[^1]: Field CA, Welsh AH. *Bootstrapping clustered data*. JRSS B, 2007. Fuente primaria: https://rss.onlinelibrary.wiley.com/doi/abs/10.1111/j.1467-9868.2007.00593.x
[^2]: SciPy, official documentation of `scipy.stats.bootstrap`, percentile method and explicit RNG: https://docs.scipy.org/doc/scipy/reference/generated/scipy.stats.bootstrap.html
[^3]: Number, official `numpy.quantile` documentation, `linear` convention: https://numpy.org/doc/stable/reference/generated/numpy.quantile.html
[^4]: El-Yaniv R, Wiener Y. *On the Foundations of Noise-Free Selective Classification*. JMLR, 2010. Fuente primaria: https://jmlr.csail.mit.edu/papers/volume11/el-yaniv10a/el-yaniv10a.pdf
