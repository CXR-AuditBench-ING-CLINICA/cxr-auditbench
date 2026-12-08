# Evaluation Suites

Here you will experience the scientific assessments of the Benchmark. Each suite must document:

- cohorte y reglas de elegibilidad;
- processing or comparison, with validity check;
- primary metric and denominator;
- the method of uncertainty and minimum support;
- interpretation, prespecified rule and limits;
- version of the module and devices generated.

## Combined comparison of two models

`bootstrap_paired_macro_auroc` estimates the `modelo_a − modelo_b` difference on the same set of studies. It receives unique study IDs in a common order, a binary vector and two label score vectors, in addition to one patient identifier per row. The caller must align both score matrices with that order. It reverses patients with replacement; each replica applies to both models and again calculates the macro-AUROC. Labels have the same weight in the macro mean and the study rows retain equal weight within each label.

The calculation requires at least 2,000 replicates. Whoever invokes it must explicitly pass the minimum patient and group support per class and the minimum fraction of usable replicas. No return of patient IDs. If a class is missing, the support does not reach the minimum or there are too many replicas of a single class, the output points out `insufficient_evidence`.

The function estimates conditional uncertainty to the cohort, labels and group delivered. It does not establish comparability of the labels, externality, clinical significance or equivalence. No models or clinical data have been run with this implementation; the thresholds of the protocol remain pending.

External evaluation, OOD, acquisition robustness, adversarial and counter-current attacks are different questions and should not be reported as a single category of robustness.
