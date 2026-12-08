# Software tests

This folder is reserved for automated implementation tests: validation of schemes, adapters, metrics and reports. It will be kept separate from ** src/cxr_auditbench/evaluation/**, which contains the scientific tests applied to the models.

Current tests verify records, eligibility, CSV, decoding, metrics, engineering execution with synthetic model and device comparison. Run from the root:

    uv run --no-sync python -m unittest discover -s tests -v

They do not download data, load weights and produce clinical results.

The optional numerical tests of the CheXzero preprocessor require uv sync --frozen --extra inference. In the base installation these tests are explicitly omitted; the executor tests use images and a synthetic model.
