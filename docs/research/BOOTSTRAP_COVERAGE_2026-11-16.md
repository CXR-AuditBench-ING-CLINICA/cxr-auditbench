# Synthetic Validation of Macro-AUROC Paid Bootstrap

_ Software validation register - 16 November 2026 _

---

## 🧪 Resultado

`bootstrap_paired_macro_auroc` was evaluated with independent synthetic cohorts 1.000. Each cohort had 50 patients, two studies per patient and four labels; for each cohort 2,000 replicates of bootstrap per patient and a bilateral percentile interval of 95% were requested.

| Verification | Resultado |
|---|---:|
| Empirical range coverage | 94,1% (941/1.000) |
| IC Monte Carlo de Wilson of the 95% for coverage | 92,46%–95,40% |
| Valor verdadero de Δ macro-AUROC en el generador | 0,03815 |
| Non-estimable support cohorts | 0/1.000 |
| Bootstrap replicas by cohort | 2.000 |
| Maximum difference against independent reference | 1,11 × 10⁻¹⁶ |

The simulated coverage is compatible with the nominal target of 95% in this scenario. The independent reference calculated AUROC by the positive-negative, combined definition and expanded the samples of patients with replacement; it used NumPy, without reusing the package's grouped range calculation. Scikit@-@ learn was not installed and was not added as a dependency.

## 🧬 Escenario simulado

The labels per study were generated with prevalence 0,50. Each patient had two studies and a random effect shared by label with standard deviation 0,45; each score added study noise with standard deviation 1,0. The mean signals for models A/B were 0,90/0,70; 0,82/0,67; 0,75/0.58; and 0,68/0.54. The known population difference was obtained from normal marginal distributions of the scores.

The seed was `20261116`. The generator, the independent reference and the parameters are preserved in [`scripts/validate_paired_bootstrap_coverage.py`](../../scripts/validate_paired_bootstrap_coverage.py).

## ▪ Independent comparison and targeted tests

The NumPy reference used the same patient resampling sequences, but a different AUROC implementation based on comparing each positive score to each negative score. The estimated point, the two interval limits and the number of usable replicas coincided; the maximum absolute difference was 1,11 × 10,

The `tests.test_evaluation_uncertainty` focused suite ran 13 tests and finished correctly. It includes three new tests for the paired contrast: deterministic result and without exported IDs, alignment between models and n/soporte. configuration limits

Comando reproducible:

```bash
PYTHONPATH=src UV_CACHE_DIR=/private/tmp/cxr-auditbench-uv-cache \
  uv run --no-sync python scripts/validate_paired_bootstrap_coverage.py \
  --simulations 1000 --iterations 2000 --seed 20261116

PYTHONPATH=src UV_CACHE_DIR=/private/tmp/cxr-auditbench-uv-cache \
  uv run --no-sync python -m unittest tests.test_evaluation_uncertainty -q
```

## The scope of the evidence

This test validates internal consistency and coverage under a single balanced generator with uniform cluster sizes. It does not show coverage for low prevalence, variable cluster sizes, score ties, scarce supports, other study population or PadChest data. It does not estimate sufficient precision for the study or justify a margin of equivalence. These analyses require first authorized metadata and then explicit assumptions of prevalence, clusters and expected correlation between models.

**Status:** initial synthetic validation completed; maintenance of the method conditioned to extend precision scenarios when methadata exists. No images or checkpoints were read and no model experiments were performed.
