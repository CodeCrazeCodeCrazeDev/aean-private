"""Competitive neural architecture discovery prototypes (research-only)."""

from .architectures import ARCHITECTURE_FAMILIES, make_model, parameter_count

__all__ = ["ARCHITECTURE_FAMILIES", "make_model", "parameter_count"]
