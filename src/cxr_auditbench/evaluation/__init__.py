"""Versioned evaluation functions for auditable model evidence."""

from .classification import summarize_binary
from .uncertainty import bootstrap_paired_macro_auroc

__all__ = ["summarize_binary", "bootstrap_paired_macro_auroc"]
