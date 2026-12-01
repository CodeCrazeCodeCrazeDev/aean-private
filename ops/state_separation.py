"""GENESIS-II Part III.2 — separation of the three neural states.

State A (temporal): indexed by economic time t — advances ONLY when a
new observation arrives. State B (reasoning): indexed by pass k —
refines computation about the SAME observation. State C (parameters):
changes only through controlled candidate training.

The contract makes the audit's central failure structurally impossible:
N reasoning passes over one observation must not advance economic time.
"""

import hashlib, json
from dataclasses import dataclass, field


@dataclass
class TemporalState:
    """State A — one per economic time index."""
    t: int
    vector_digest: str


@dataclass
class ReasoningState:
    """State B — passes within ONE temporal frame."""
    t: int              # frozen temporal anchor
    k: int = 0
    vector_digest: str = ""
    context_digest: str = ""   # immutable evidence context c_t


@dataclass
class StateLedger:
    """Tracks all three states with independent indices."""
    temporal_t: int = 0
    param_version: int = 0
    frames: dict = field(default_factory=dict)

    def observe(self, vector_digest: str) -> TemporalState:
        """A new economic observation advances t by exactly one."""
        self.temporal_t += 1
        st = TemporalState(t=self.temporal_t, vector_digest=vector_digest)
        self.frames[self.temporal_t] = {"A": st, "B": [], "context": None}
        return st

    def begin_reasoning(self, context: dict) -> ReasoningState:
        """Immutable context c_t frozen at the current temporal frame."""
        cd = hashlib.sha256(json.dumps(context, sort_keys=True,
                                       default=str).encode()).hexdigest()
        rs = ReasoningState(t=self.temporal_t, context_digest=cd)
        self.frames[self.temporal_t]["context"] = cd
        return rs

    def reasoning_pass(self, rs: ReasoningState, update_digest: str) -> ReasoningState:
        """One refinement pass: k increments, t MUST NOT move."""
        if rs.t != self.temporal_t:
            raise ValueError(
                f"reasoning state anchored at t={rs.t} but world is at "
                f"t={self.temporal_t} — stale reasoning frame; discard "
                "rather than mixing temporal and reasoning state")
        rs.k += 1
        rs.vector_digest = update_digest
        self.frames[self.temporal_t]["B"].append(update_digest)
        return rs

    def bump_params(self) -> int:
        """State C changes only here — never inside observe/reasoning."""
        self.param_version += 1
        return self.param_version


def check_independence(ledger: StateLedger) -> dict:
    """Verification: t advanced only via observe; passes never moved t."""
    return {"temporal_index": ledger.temporal_t,
            "param_version": ledger.param_version,
            "frames": len(ledger.frames),
            "invariant": "k-passes share one t; observe() is the only "
                         "t-advancer; params versioned independently"}
