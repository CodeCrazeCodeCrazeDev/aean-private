"""AWI — Adaptive World Intelligence research package.

Phase-1 bounded task (`awi-mech-v1`): can a compact model-construction
system detect an omitted mechanism (settlement delay) in a world model
and improve decisions? See docs/awi/ for the audit, hypotheses and the
preregistered protocol.
"""
from .collect import collect_records
from .constructor import (scan_settle_lag, MechanismProposal,
                          ConstructedTransition, LagFeatureRidge)
from .decide import (model_gated_policy, headroom_policy, run_episode,
                     spend_safety_labels, predict_safety)

__all__ = ["collect_records", "scan_settle_lag", "MechanismProposal",
           "ConstructedTransition", "LagFeatureRidge",
           "model_gated_policy", "headroom_policy", "run_episode",
           "spend_safety_labels", "predict_safety"]
