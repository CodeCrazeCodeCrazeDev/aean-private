"""Founder cockpit — localhost-only operator console for AEAN ventures.

Single-operator FastAPI app: read-only views over the hash-chained
venture ledgers plus (in later phases) the approval queue. Never binds
a public interface; never sends, deploys or publishes anything itself —
external actions exist only as approval items the operator decides.
"""
from .app import CockpitSettings, create_app, rotate_console_passphrase

__all__ = ["CockpitSettings", "create_app", "rotate_console_passphrase"]
