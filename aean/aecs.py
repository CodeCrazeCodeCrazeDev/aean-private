"""AECS decision core -- choose actions under uncertainty, not just predict.

Implements the spec's decision rule::

    a* = argmax_{a in A_safe}  E[V(a) | b_t]
                              - lambda * CVaR_95(L(a))
                              + beta  * VOI(a)

where ``b_t`` is the current belief state, ``V`` expected business value,
``L`` possible losses, ``VOI`` the expected value of information the action
buys, and ``A_safe`` contains only authorized, financially feasible
actions. Irreversibility is handled through the loss term: a costly,
hard-to-undo action carries larger downside samples and therefore a larger
CVaR penalty.

This module is deliberately torch-free and model-free: estimators (value,
loss samples, VoI) are injected by the caller -- world-model rollouts, a
statistical forecaster, or real evidence. That keeps the governance math
unit-testable and lets the same chooser sit behind the kernel's approval
layer for real ventures.
"""

import math
from dataclasses import dataclass, field


def cvar(losses: list[float], alpha: float = 0.95) -> float:
    """Expected shortfall (CVaR) of a loss distribution at level alpha.

    losses are positive numbers where larger = worse. With n samples the
    tail is the worst ceil((1-alpha)*n) observations; the CVaR is their
    mean. n < 2 returns the worst observed loss (max), which is the honest
    worst-case bound when there is no distribution yet.
    """
    if not losses:
        return 0.0
    s = sorted(losses, reverse=True)
    k = max(1, math.ceil((1.0 - alpha) * len(s) - 1e-9))
    return sum(s[:k]) / k


@dataclass
class ActionCandidate:
    """One scored action under the current belief state.

    expected_value : E[V(a)|b] in utility units (e.g. terminal cash).
    losses         : sample of possible losses L(a); CVaR is taken over
                     these. Empty -> CVaR treated as 0 (optimistic); the
                     caller should supply samples whenever downside is real.
    voi            : expected value of information gained by taking a.
    cost           : immediate resource cost (cash/time proxy).
    reversible     : False marks irreversible actions; they additionally
                     require ``authorized=True`` and are penalized by
                     ``irreversible_penalty`` in the score.
    authorized     : governance flag -- only True actions may be chosen.
    feasible       : financial feasibility flag (cost fits budget).
    param          : action parameter (e.g. spend fraction for ACQUIRE).
    """
    action: str
    expected_value: float = 0.0
    losses: list = field(default_factory=list)
    voi: float = 0.0
    cost: float = 0.0
    reversible: bool = True
    authorized: bool = True
    feasible: bool = True
    irreversible_penalty: float = 0.0
    param: float = 0.0

    def safe(self) -> bool:
        return self.authorized and self.feasible

    def score(self, lam: float, beta: float) -> float:
        if not self.safe():
            return -math.inf
        risk = cvar(self.losses) if self.losses else 0.0
        irr = 0.0 if self.reversible else self.irreversible_penalty
        return (self.expected_value - lam * risk
                + beta * self.voi - self.cost - irr)


def choose(candidates: list[ActionCandidate],
           lam: float = 1.0, beta: float = 1.0) -> dict:
    """AECS argmax. Returns the winning candidate plus the full scored
    ranking as an auditable receipt (deterministic tie-break by input
    order, matching the kernel's determinism requirements)."""
    scored = [(c.score(lam, beta), i, c) for i, c in enumerate(candidates)]
    scored.sort(key=lambda t: (-t[0], t[1]))
    if not scored or scored[0][0] == -math.inf:
        return {"action": None, "reason": "no_safe_action",
                "ranking": [{"action": c.action, "score": s}
                            for s, _, c in scored]}
    best_s, _, best = scored[0]
    return {"action": best.action, "score": best_s, "lam": lam,
            "beta": beta, "param": best.param,
            "ranking": [{"action": c.action, "score": round(s, 6)}
                        for s, _, c in scored]}
