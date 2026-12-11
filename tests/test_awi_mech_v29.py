"""Tests for awi-mech-v29: self-knowledge deconfounding —
Delta(customers) flow proxy + action-week masking."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.awi_mech_v29 import (_episodes, _interp,
                                  to_funnel_masked,
                                  MOVING_ACTIONS, MASK_TAIL)


def _rec(t, cust, action=10, spend=1.0, rev=10.0, gated=False):
    feat = [0.0] * 19
    feat[12] = cust / 5.0
    return {"t": t, "feat": feat, "action": action,
            "gated": gated, "spend": spend,
            "rev_seq": [rev] * (t + 1)}


def test_interp_fills_masked_only():
    s = _interp([1.0, 5.0, 9.0, 13.0], [False, True, False, False])
    assert s[1] == (1.0 + 9.0) / 2.0
    assert s[0] == 1.0 and s[3] == 13.0


def test_interp_uses_nearest_known_at_edges():
    s = _interp([1.0, 5.0, 9.0], [True, True, False])
    assert s[0] == 9.0 and s[1] == 9.0


def test_action_mask_deletes_action_footprint():
    # PRICE at ep2 week0 spikes customers 0->50 (the action's own
    # footprint); raw Delta would read 50 at week0, mask removes it.
    recs = ([_rec(t, cust=10.0 * t) for t in range(4)] +
            [_rec(0, 0.0, action=0),
             _rec(1, 50.0), _rec(2, 60.0), _rec(3, 70.0)])
    out = to_funnel_masked(recs)
    ep2 = out[4:]
    assert ep2[0]["demand"] == 10.0   # 50-spike interpolated away
    assert ep2[1]["demand"] == 10.0   # tail week also masked
    assert ep2[2]["demand"] == 10.0   # unmasked raw delta
    assert ep2[3]["demand"] == 10.0


def test_gated_action_does_not_mask():
    recs = [_rec(0, 0.0, action=0, gated=True),
            _rec(1, 3.0), _rec(2, 6.0)]
    out = to_funnel_masked(recs)
    assert out[0]["demand"] == 3.0   # unmasked raw delta


def test_demand_is_customer_flow_not_revenue():
    recs = [_rec(t, cust=2.0 * t, rev=999.0) for t in range(5)]
    out = to_funnel_masked(recs)
    demands = [r["demand"] for r in out]
    assert all(abs(d - 2.0) < 1e-9 for d in demands)


def test_episode_split_on_t0():
    recs = [_rec(0, 0), _rec(1, 2), _rec(0, 0), _rec(1, 4)]
    eps = _episodes(recs)
    assert len(eps) == 2 and eps[1][1]["feat"][12] == 4 / 5.0
