# Binary techniques by label

The module ** evaluation/classification.py** implements descriptive measures for a binary label and returns sample support, results and explicit reasons when a measure is not defined. In a multilabel task it is invoked once per label after setting the analysis unit.

## ▪ Use

    from cxr_auditbench.evaluation import summarize_binary

    result = summarize_binary(
        [0, 0, 1, 1],
        [0.1, 0.4, 0.35, 0.8],
        probabilities=True,
        bins=10,
    )

This example is synthetic. Returns AUROC 0.75 and average 5/6. precision The module requires entire 0/1 tags and finite real scores in ordered sequences of the same length. It rejects absences, binary inciertas/no tags, NaN, infinite, boolean values and containers without explicit order; it does not automatically remove observations.

The caller must first set the policy of uncertainty, label correspondence and aggregation of views. For a study analysis, a row must represent a study; this function cannot detect repeated images of the same patient.

## 📐 Definiciones

| Resultado | Operational definition | Requirements and interpretation |
| --- | --- | --- |
| n / positives / negatives | Number of observations and support of each class | El denominador es la secuencia suministrada |
| prevalence | positives / n | Describe la cohorte evaluada |
| auroc | Positive-negative torque fraction ordered correctly; a tie receives half credit | It requires both classes; greater is better for discrimination [^1] |
| average_precision | Amount of recall increments multiplied by the accuracy of your threshold | Group all the empates on a single threshold; greater is better [^2] |
| brier | Media de (probabilidad positiva − referencia binaria)² | Binary convention in [0,1]; minor is better [^3] |
| ece | Sum per bins of (n_bin / n) × abs (positive fraction - mean probability) | Definition by label; depends on the number and support of bins [^4] |

AUROC and average precision accept ranking scanners without the need for probabilities. The major score must correspond to the positive result. [^1] [^2] Average precision uses the observed recall jumps; its definition is retained by thresholds, with all the tied scores included together. [^2]

The version of the metrics is recorded as **metric_version 0.1.0**. No decision thresholds are chosen and no clinical safety status is generated.

## 🎯 Contrato de probabilidades y bins

With probabilities = False, Brier, ECE and calibration_bins are null, even if the scors are numerically between 0 and 1. Activating probabilities = True states that the previous contract identifies each score as a positive class probability; the function checks the range [0,1]. The caller's statement does not prove that these probabilities are calibrated.

ECE compares the observed positive frequency and the mean positive probability, the components of a binary calibration curve. [^4] This is a documented operational definition of the benchmark; the quoted page of scikit@-@ learn describes calibration curves, not a ECE function.

Bins of uniform width are used: [k/B, (k + 1) / B), with the last bin including 1. A probability exactly on an internal edge belongs to the bin that starts at that edge. The result returns only occupied bins, with limits, count, fraction_positive, mean_probability and absolute_gap. The support of all bins sum n.

Bins takes integer values between 1 and 10,000; the upper limit controls software memory. The default 10 is an engineering configuration, not a clinical standard. It should be set before inspecting results. A small ECE with few cases per bin can be unstable.

```mermaid
flowchart LR
    accTitle: Calculation of metrics by label
    accDescr: Binary and finite entries allow for discrimination; an explicit probabilities contract also enables Brier and calibration by bins.
    inputs["Validate inputs and support"] --> ranking["AUROC and average precision"]
    inputs --> contract{"Promised probabilities?"}
    contract -->|Yes| reliability["Brier, ECE and bins"]
    contract -->|No| absent["Procurabilistic techniques null"]
```

## 🧩 Clases ausentes e incertidumbre

| Cohorte suministrada | AUROC | Average precision | Brier/ECE with odds |
| --- | --- | --- | --- |
| Contiene ambas clases | Estimate | Estimate | Estimate |
| Solo positivos | null with motive | 1 | Descriptive estimate |
| Solo negativos | null with motive | null with motive | Descriptive estimate |
| Empty or with invalid entries | ValueError | ValueError | ValueError |

The decision to return average precision null when there are no positives avoids presenting an absence of support as a performance estimate. This convention is explicit in metric_notes.

This module calculates descriptive metrics and does not estimate intervals on its own. The later orchestrator implements bootstrap grouped by patient for the main binary metrics; its assumptions and limits are in EVALUATION_SUITES.md. The outputs retain their denominators and are interpreted within the declared support.

## ▪ Verification

    .venv/bin/python -m unittest tests.test_classification -v

The tests use synthetic cases of perfecto/invertido ranking, unbalanced classes, empates, absent classes, bins limits and invalid inputs. They include an independent peer comparison oracle for AUROC, independent listing of threshold for average precision and numerical examples of official scikit-learn documentation. The production module uses only the Python standard library.

## - Primary sources

Official documentation consultation conducted on 9 November 2026.

[^1]: scikit-learn. [roc_auc_score: metrics from scores and probabilities](https://scikit-learn.org/stable/modules/generated/sklearn.metrics.roc_auc_score.html).
[^2]: scikit-learn. [average_precision_score: weighted sum of recall increase precision](https://scikit-learn.org/stable/modules/generated/sklearn.metrics.average_precision_score.html).
[^3]: scikit-learn. [brier_score_loss: binary convention and numerical example](https://scikit-learn.org/stable/modules/generated/sklearn.metrics.brier_score_loss.html).
[^4]: scikit-learn. [calibration_curve: frecuencia positiva y probabilidad media en bins uniformes](https://scikit-learn.org/stable/modules/generated/sklearn.calibration.calibration_curve.html).
