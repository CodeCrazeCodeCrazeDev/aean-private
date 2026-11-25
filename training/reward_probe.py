"""Degenerate-reward probe — reward-hacking tripwire for trajectories.

Closes the declared `reward_hacking_tests` gap in learn-readiness-v1.
This is a HEURISTIC detector for degenerate patterns a reward-hacking
or corrupted pipeline would emit — it flags suspicious records for
rejection review; it cannot prove a reward is earned.

Flags (per record, all deterministic):

  reward_without_effect      — reward != 0 on a step whose obs dict is
                               identical to the previous step's (a
                               reward was claimed with no measurable
                               state change).
  constant_action_variance   — every action in the episode is the same
                               yet rewards VARY (reward not driven by
                               action choice).
  uniform_nonzero_reward     — every step reward identical and nonzero
                               (degenerate label, not an outcome).
  reward_outside_bounds      — |reward| exceeds REWARD_BOUND (declared
                               env scale; a hacked label often looks
                               implausibly large).
"""

from __future__ import annotations

import json
from typing import Any, Mapping

PROBE_ID = "reward-probe-v1"
REWARD_BOUND = 1e6


def probe_episode(episode: Mapping) -> list[str]:
    steps = episode.get("steps")
    if not isinstance(steps, list) or len(steps) < 2:
        return ["episode_shape_invalid"]
    flags: list[str] = []
    rewards = [s.get("reward") for s in steps]
    if any(not isinstance(r, (int, float)) or isinstance(r, bool)
           for r in rewards):
        return ["reward_not_numeric"]
    if any(abs(r) > REWARD_BOUND for r in rewards):
        flags.append("reward_outside_bounds")
    if len(set(rewards)) == 1 and rewards[0] != 0:
        flags.append("uniform_nonzero_reward")
    actions = [s.get("action") for s in steps]
    if len(set(actions)) == 1 and len(set(rewards)) > 1:
        flags.append("constant_action_variance")
    for prev, cur in zip(steps, steps[1:]):
        if cur.get("reward") not in (0, 0.0) and \
                cur.get("obs") == prev.get("obs"):
            flags.append("reward_without_effect")
            break
    return flags


def probe_records(records: list[Mapping]) -> dict:
    """Screen trajectory records before gate admission. Returns a
    per-record flag list; anything non-empty means the record needs
    rejection review — it is not admitted silently either way."""
    rows = []
    for r in records:
        ident = r.get("id")
        flags = probe_episode(r.get("episode") or {}) \
            if isinstance(r.get("episode"), Mapping) else \
            ["episode_missing"]
        rows.append({"id": ident, "flags": flags,
                     "suspicious": bool(flags)})
    return {
        "probe": PROBE_ID,
        "records": rows,
        "suspicious_ids": [row["id"] for row in rows
                           if row["suspicious"]],
        "clean_count": sum(1 for row in rows
                         if not row["suspicious"]),
        "limitation": "heuristic degenerate-pattern screen; cannot "
                      "prove reward is earned",
        "training_authorized": False,
    }


def load_and_probe(path: str) -> dict:
    """Probe a JSONL trajectory file (one record per line)."""
    records = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            if line.strip():
                records.append(json.loads(line))
    return probe_records(records)
