"""Versioned evaluation functions for auditable model evidence."""

from .classification import summarize_binary
from .benchmark import compare_benchmark_runs, validate_benchmark_protocol
from .uncertainty import bootstrap_paired_macro_auroc

__all__ = [
    "summarize_binary", "bootstrap_paired_macro_auroc",
    "compare_benchmark_runs", "validate_benchmark_protocol",
]
