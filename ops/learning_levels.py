"""GENESIS-II Part VI — hierarchical cheapest-effective learning policy.

L0 evidence correction < L1 belief adaptation < L2 memory/skill
< L3 statistical adaptation < L4 specialized neural heads
< L5 backbone parameter learning < L6 architecture research

Select the CHEAPEST level capable of correcting the failure class.
Escalate only when the cheaper level is measured-insufficient.
"""

LEVELS = ["L0_evidence", "L1_belief", "L2_memory", "L3_statistical",
          "L4_neural_head", "L5_backbone", "L6_architecture"]

# failure-class -> minimum level known to correct it (measured priors)
FAILURE_MAP = {
    "wrong_fact": "L0_evidence",
    "invalidated_claim": "L0_evidence",
    "stale_belief": "L1_belief",
    "missing_experience": "L2_memory",
    "miscalibrated_forecast": "L3_statistical",
    "regime_shift_error": "L3_statistical",
    "residual_pattern": "L4_neural_head",
    "representation_gap": "L5_backbone",
    "structural_incapacity": "L6_architecture",
}
NEVER_NEURAL = {"wrong_fact", "invalidated_claim", "stale_belief"}


def select_learning_level(failure_class: str,
                          cheaper_level_failed: bool = False) -> dict:
    """Cheapest level for the failure class; +1 escalation only with
    evidence the cheaper level failed."""
    base = FAILURE_MAP.get(failure_class)
    if base is None:
        return {"level": "L2_memory", "escalated": False,
                "reason": f"unknown failure class '{failure_class}' — "
                          "default to memory capture, not training"}
    idx = LEVELS.index(base)
    if cheaper_level_failed:
        idx = min(idx + 1, len(LEVELS) - 1)
    lvl = LEVELS[idx]
    if failure_class in NEVER_NEURAL and idx >= 4:
        lvl = base  # facts are never fixed by gradient descent
    return {"level": lvl, "escalated": cheaper_level_failed,
            "reason": f"cheapest level for '{failure_class}'"
                      + (" (cheaper level measured-insufficient)"
                         if cheaper_level_failed else "")}
