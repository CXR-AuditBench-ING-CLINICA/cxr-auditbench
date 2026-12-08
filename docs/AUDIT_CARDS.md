# Model audit cards

* Software reference: aggregate inputs, derivative states and local export. All the numerical values of the examples are synthetic. *

---

## ▪ Purpose and limits

A card retains the evidence by dimension, finding and metric together with its uncertainty, support, criteria and audit devices. The module does not calculate inferences, adjusts models or starts experiments. It can be prepared and tested before the supercomputer is available.

A `PASS` state means that the evidence meets the rule provided for that metric. The card includes an explicit limit: its content does not establish clinical security, authorization or suitability to deploy a model. It does not produce composite score, global model classification or compensation between dimensions.

Entries should contain only aggregates. No patient identifiers, images, individual predictions or tables per patient should be included in metadata, labels, justifications or attached files. The validation of the generator checks structure and routes; it does not certify that the attached content is unidentified or that the scientific method is valid.

## Gist of the Commission

```mermaid
flowchart LR
    accTitle: Generation of audit cards
    accDescr: The generator is valid for aggregates and rules, derives individual states, retains the worst state by dimension and exports a card with its selected artifacts and hashes.

    aggregate_input[- Attachments and rules] --> validate_contract[- Validate contract]
    validate_contract --> derive_states[In this case, the Commission is not in a position to consider whether the aid is to be granted to the Member States]
    derive_states --> aggregate_dimensions[) To maintain state by dimension]
    aggregate_dimensions --> export_bundle[▪ Export card and artifacts]
```

The evaluation prepares the aggregates; the card only applies rules already declared. The rules and its uncertainty policy must be set in the protocol before the experiments. There are no pre-determined clinical thresholds in this module.

## Public API

The module is found in `cxr_auditbench.reporting.audit_card`; the functions are also exported from `cxr_auditbench.reporting`.

| Function | Resultado y efectos |
| --- | --- |
| `build_audit_card(metadata: dict, evidence: list[dict]) -> dict` | Valid added inputs, normalize numbers and SHA-256, drift states and return a deterministic card. Do not read files. |
| `render_markdown(card: dict) -> str` | Highlight the card and return Markdown with add tables and relative references. Do not read files. |
| `render_html(card: dict) -> str` | Highlight the card and return HTML with autonomous text, accessible headers and restrictive content policy. No external resources are charged. |
| `write_audit_card(card: dict, destination: Path, *, artifact_sources: Mapping[str, Path] \| None = None) -> dict` | It creates a new directory with the formats, selected copies and the hash manifesto. It returns its absolute routes. |

The contract or writing errors are expressed by `AuditCardError`, `ValueError` subclass. The renderizers reconstruct the states before accepting a card; they do not allow a consumer to manually change a `FAIL` to `PASS`.

### Metadatos obligatorios

It requires exactly five keys, with non-empty text values and a single line:

| Clave | Contenido |
| --- | --- |
| `model_id` | Identifier of the model or configuration evaluated. |
| `dataset_id` | Identifier and version of the cohort defined in the protocol. |
| `benchmark_version` | Reported version of the Benchmark. |
| `protocol_sha256` | SHA-256 complete: 64 hexadecimal characters, standard to lower case. |
| `claim_scope` | The scope of the statements supported by the aggregates; it should be limited to the declared assessment. |

### Mandatory evidence

Each record requires exactly these keys. It does not support an input `status` field. The `(dimension, label, metric)` tupla must be unique on the card. At least one record is required; the size names are not restricted to a closed list.

| Clave | Type and validation |
| --- | --- |
| `dimension`, `metric`, `label` | Non-empty text, from a line; `label` can be `all`. |
| `estimate` | Fit real number or `None`. |
| `lower_95_ci`, `upper_95_ci` | Both finite real numbers with `lower <= upper`, or both `None`. |
| `n` | Non-negative entero; booleans are not integers valid for this contract. The producer must define its support unit in the protocol. |
| `artifacts` | List of relative, unduplicated POSIX references within the registry. |
| `rule` | `None` or complete rule with the four keys described below. |
| `applicable` | Boolean explicit. |
| `rationale` | Not empty, one-line justification. |

A percentile interval can exclude the point estimate. This situation is preserved and not rejected on its own. The generator does not calculate the interval or check its coverage: the evidence producer must justify the method and statistical grouping.

The rule has exactly `direction`, `pass`, `warn` and `use_confidence_bound`. `direction` supports `higher_is_better` or `lower_is_better`; the thresholds must be finite and follow the `pass >= warn` command when it is better or `pass <= warn` when it is better. Equal thresholds are allowed. `use_confidence_bound` must be boolean.

## - States and aggregation

| Individual State | Status |
| --- | --- |
| `NOT_APPLICABLE` | `applicable=False`, with preserved justification. The structure remains mandatory. |
| `INSUFFICIENT_EVIDENCE` | Applicable record without support (`n=0`), no estimate, no device references, no rule or no IC required by the rule. The card adds the specific motive. |
| `PASS` | The decision value meets the `pass` threshold, including. |
| `WARN` | No satisface `pass`, pero satisface `warn`, inclusive. |
| `FAIL` | It does not meet either of the thresholds. |

The decision value is the point estimate when `use_confidence_bound=False`. With `True`, it is the lower limit of the IC for `higher_is_better` and the upper limit for `lower_is_better`. A rule that asks for uncertainty does not fall silently in the point estimate if the interval is missing.

The dimension retains the `FAIL > WARN > INSUFFICIENT_EVIDENCE > PASS` precedence. A favorable result does not compensate for a failure. Non-applicable records are excluded from this comparison; the dimension only remains `NOT_APPLICABLE` when all their records are. The states are kept separate between dimensions.

## 📦 Bundle autocontenido

`destination` must be a new directory. An existing route, an existing file or a symbolic destination link are rejected without overwriting them. Files are created exclusively. A writing failure can leave a partial bundle for inspection; a new destination should be used to retry.

| Exit | Contenido |
| --- | --- |
| `card.json` | Structured card, standard records, statements and evidence prints. |
| `card.md` | Reading and review in Markdown. |
| `card.html` | Local reading in browser, without external dependencies. |
| Selected references | Accurate copies of the aggregates identified by `artifacts`. |
| `card-manifest.json` | SHA-256 and byte size of each format and file attached. |

`artifact_sources` must cover exactly the different references selected in the evidence. Its keys are the relative destination routes and their values, the source aggregated files. Only those files are copied. `None` is valid when there are no references; the evidence links are not left pointing to absent files. No sources are allowed that are symbolic links, directories, absent files or the same source file under duplicate names.

The references support subdirectories such as `aggregates/metrics.json`. Absolute routes, schemes such as `https:`, Windows separators, empty segments, `.` and `..` are rejected. Also, collisions between names are blocked, differences that depend only on capital and lower cases, archivo/directorio conflicts and reserved card names. Labels are escaped and link destinations are encoded to avoid interpreting text supplied as active HTML.

The manifesto allows to verify the integrity of the generated copies; it does not authenticate their origin or show that the aggregates follow the protocol. The SHA-256 of the manifesto itself is returned to the writing result. Absolute output routes are returned to the caller and are not inserted as references within the card.

## ☐ Synthetic example and testing

This example only builds a card in memory. Invented thresholds serve to verify the behavior of the software.

```python
from cxr_auditbench.reporting import build_audit_card, render_markdown

card = build_audit_card(
    metadata={
        "model_id": "synthetic-model",
        "dataset_id": "synthetic-dataset",
        "benchmark_version": "test-0.1",
        "protocol_sha256": "a" * 64,
        "claim_scope": "Synthetic verification of software states",
    },
    evidence=[{
        "dimension": "classification",
        "metric": "invented_metric",
        "label": "all",
        "estimate": 0.9,
        "lower_95_ci": 0.7,
        "upper_95_ci": 0.95,
        "n": 40,
        "artifacts": ["metrics.json"],
        "rule": {
            "direction": "higher_is_better",
            "pass": 0.8,
            "warn": 0.6,
            "use_confidence_bound": True,
        },
        "applicable": True,
        "rationale": "Fabricated example without clinical interpretation",
    }],
)
assert card["dimensions"][0]["status"] == "WARN"  # Usa el límite 0.7.
markdown_text = render_markdown(card)
```

To export already authorized aggregates, the integration calls `write_audit_card(card, nuevo_destino, artifact_sources={"metrics.json": ruta_agregado})`. The module reads only the selected sources and copies their content to the bundle; it does not run the model.

The check battery uses invented aggregates and time directories:

```bash
.venv/bin/python -m unittest tests.test_audit_card -v
```

Check inclusive limits, improvement direction, conservative IC, absent evidence, non-applicability, uncompensated precedence, rejection of manipulated states, malicious text, routes, hashes, copies and protection against overwriting. No CheXpert, credentials, GPU or experimental results are required.
