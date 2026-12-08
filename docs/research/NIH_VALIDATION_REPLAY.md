# NIH scientific validation replay

The release tag `v0.1.0-rc.1` pins the original candidate. These companion analyses emit aggregate JSON into a separate output directory. Use the corresponding approved private artifacts and retain their initial hashes. The cross-format validation checks cohort, model, evidence and card agreement without running inference.

Run from the repository root in its existing research environment. The accelerated stability script additionally uses Numba 0.66.0 with NumPy 2.4.6 and Python 3.12. Use this combination in an isolated research environment. The release wheel has no new dependency. Set `PYTHONPATH=src` if using an uninstalled checkout.

| Analysis | Script | Positional arguments in order |
|---|---|---|
| Numerical stability of paired 99.5% intervals | `scripts/check_nih_bootstrap_stability.py` | Frozen NIH full cohort manifest, directory of exact keyed model results, frozen common-cohort comparison JSON, output JSON |
| AP/PA projection recognition | `scripts/check_nih_projection_shift.py` | Two XRV run directories, ordered CheXpert-label variant then native-label variant, output JSON |
| Calibration-refit uncertainty | `scripts/refit_nih_calibration_bootstrap.py` | Same two ordered XRV run directories, previous calibration-secondary result JSON, output JSON |
| Box-based attribution | `scripts/validate_attribution_localization.py` | Previous scientific scale-up output directory, frozen full NIH cohort manifest, output JSON |
| Marker control | `scripts/test_nih_border_control.py` | Permitted NIH source directory, verified original-model asset directory, frozen results directory, `observatory/border-replication-validation.json`, output JSON |
| CheXzero construction sensitivity | `scripts/check_ensemble_configuration_sensitivity.py` | Frozen full NIH cohort manifest, directory of exact keyed model results, private member-score directory, verified full-run telemetry JSON, `observatory/ensemble-scoring-validation.json`, output JSON |

The independent bootstrap seeds and patient selection rules are recorded in the scripts and protocol files. The 2,000-draw result is read as an input and must reproduce within the embedded tolerance. Statistical replay starts from frozen keyed predictions. The marker control uses real NIH images with synthetic markers and executes the admitted original weights. Archive segregation concerns the prior project experiments and does not establish checkpoint independence from NIH.

For the holdout correction, build the private observatory with its verified original sources and run `observatory/interaction-check.js` with Playwright on the result using the generated manifest digest. Compare evidence records and cohort hashes to the frozen package, and check that cohort membership, inverse model membership, cards and filters agree.
