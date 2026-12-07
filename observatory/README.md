# Scientific Observatory

The observatory reads existing scientific measurements and separately projects new aggregate ROC and PR series, calibration results and diagnostic evidence. It never starts a model or accesses HPC from a browser. The source manifest pins the experimental bytes to verify before the build.

## Local build

Use Python 3.12 in a separate dissemination environment with NumPy, scikit-learn and Matplotlib. Install the editable project and those packages in that environment. Run from the repository root.

```powershell
python -m pip install -e . numpy scikit-learn matplotlib
python -m cxr_auditbench.observatory.build . <scale-up-evidence> <archive001-evidence> <observatory-followup-evidence> <mvp-followup-evidence> <new-private-output> --private
python -m cxr_auditbench.observatory.build . <scale-up-evidence> <archive001-evidence> <observatory-followup-evidence> <mvp-followup-evidence> <new-sanitized-output>
python -m http.server 8875 --bind 127.0.0.1 --directory <new-private-output>
```

Obtain the private or sanitized release manifest digest from the authenticated private release PR. Run `python -m cxr_auditbench.observatory.verify_release <output> <trusted-digest>` before serving. Open `http://127.0.0.1:8875/?manifest_sha256=<trusted-digest>`. A digest stored inside the downloaded package is not an independent trust anchor. The package is static and uses a local secure context for Web Crypto. The build verifies the source files and the browser verifies the manifest against the trusted digest and then verifies the emitted register. For institutional deployment, serve the private directory through authenticated HTTPS. The locally built sanitized release is a candidate for public dissemination and requires review of redistribution terms before hosting. The private attribution figures use attribution-only arrays and annotated rectangles. They contain no underlying radiographs.

Input roots must contain the paths declared in `sources-v1.json`. The follow-up root contains the aggregate archive002 comparison and the pinned MedCLIP and weak-label calibration diagnostics. The original inference files stay outside the generated tree. An altered or missing input fails the build. A new evidence release needs a new explicit source manifest version.

## Interpretation

- Archive001, the expanded official test and the generated device fixture appear as distinct cohorts. No aggregate leaderboard is computed.
- Measurement availability, statistical sufficiency and scientific decision eligibility are separate. Absent estimates remain null. An observed estimate with a missing interval remains visible.
- The five original decision states are preserved using the audit-card rules. No clinical acceptance cutoff or model safety score is assigned.
- Calibrated outputs apply to held-out NIH weak references inside the same release. They remain research measurements.
- Spatial attribution with annotated boxes tests concentration with respect to those boxes. Segmentation metrics remain unavailable.
- Unvalidated OOD, shortcuts and counterfactuals remain explicit. The archive002 exploratory comparisons preserve the 1,487-image partition and the 128-image shard separately.

## Validation

Run `python -m unittest discover -s tests`. To exercise navigation, cohort gating, the measured-but-insufficient-support case, responsive layout and corrupt evidence handling in a real browser, open the local release with Playwright CLI and run `playwright-cli run-code --filename observatory/interaction-check.js`. The browser checks write screenshots to a pre-existing `validation` directory under the CLI working directory.

## Scientific evidence edition

Supply `--validation <aggregate-json-directory>` to build `v0.1.0-evidence.2`. Input names and bytes are pinned by `sources-validation-v1.json`, and procedure identities accompany the inputs. This builds into a new directory using the existing register, manifest and card format. The omitted flag selects the original edition. Where a source does not publish a membership digest, the new cohort record declares an evidence-scope identity explicitly. The acquisition-shift cohorts are NIH; an external OOD conclusion requires its own admitted evidence.

Compare the generated records against the audited frozen release by evidence ID. The pinned JSON accompanying each new record is included under `VALIDATION_EVIDENCE`. Build without `--private` for the aggregate dissemination candidate.
