"""Persistent, bounded research job runtime. No model or broker authority is included."""

from .queue import ResearchQueue

__all__ = ["ResearchQueue"]
