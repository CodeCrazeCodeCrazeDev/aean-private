from env.agents import C_PRICE, C_WAIT
from scripts.tom_price_response_sensitivity import (
    NoPriceResponseCompetitor, PriceAwareUndercutCompetitor, classify)
import random


def _trained(cls):
    c = cls(random.Random(0))
    for _ in range(10):
        c.observe_founder(0)
    return c


def test_no_price_response_waits_on_price_habit():
    c = _trained(NoPriceResponseCompetitor)
    a, p = c.act({"share": 0.5, "price": 1.0, "leader_price": 2.0,
                  "cash": 1.0})
    assert a == C_WAIT and p == [0.0]


def test_price_aware_undercut_targets_below_leader():
    c = _trained(PriceAwareUndercutCompetitor)
    a, p = c.act({"share": 0.5, "price": 1.0, "leader_price": 2.0,
                  "cash": 1.0})
    assert a == C_PRICE
    assert abs((0.6 + p[0]) - 1.4) < 1e-9  # clipped while closing gap
    a, p = c.act({"share": 0.5, "price": 2.0, "leader_price": 1.0,
                  "cash": 1.0})
    assert a == C_PRICE and abs((0.6 + p[0]) - 0.6) < 1e-9  # clipped downward move


def test_classify_artifact_when_controls_collapse():
    stats = {
        "legacy": {"return_excess": 40.0, "survival_diff": 0.1},
        "no_price_response": {"return_excess": 2.0, "survival_diff": -0.1},
        "price_aware_undercut": {"return_excess": 0.0, "survival_diff": -0.2},
    }
    assert classify(stats) == "TOM_PRICE_ADVANTAGE_RESPONSE_ARTIFACT"
