"""Imagination-audit machinery tests: pin constraint semantics on
synthetic imagined transitions (no training needed)."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ontology.imagination_audit import audit_transition, audit_trajectory, IDX


def _base():
    return [0.1] * 19


def test_clean_transition_passes():
    t = _base(); t1 = _base()
    t[9], t1[9] = 5 / 24, 6 / 24
    assert audit_transition(t, t1, action=10) == []


def test_imagined_equity_increase_flagged():
    t = _base(); t1 = _base()
    t[9], t1[9] = 5 / 24, 6 / 24
    t1[IDX['equity']] = t[IDX['equity']] + 0.05
    viol = audit_transition(t, t1, action=10)
    assert any(v[0] == 'equity_nonincreasing' for v in viol)


def test_imagined_team_growth_on_wait_flagged():
    # the classic model defect: imagination grows team without hiring
    t = _base(); t1 = _base()
    t[9], t1[9] = 5 / 24, 6 / 24
    t1[IDX['team']] = t[IDX['team']] + 0.02
    viol = audit_transition(t, t1, action=10)
    assert any(v[0] == 'team_only_on_hirefire' for v in viol)
    # same growth on HIRE is legitimate
    assert not any(v[0] == 'team_only_on_hirefire'
                   for v in audit_transition(t, t1, action=3))


def test_equity_dilution_on_raise_legitimate():
    t = _base(); t1 = _base()
    t[9], t1[9] = 5 / 24, 6 / 24
    t1[IDX['equity']] = t[IDX['equity']] - 0.03
    assert audit_transition(t, t1, action=5) == []


def test_frozen_clock_flagged():
    t = _base(); t1 = _base()
    t[9] = t1[9] = 5 / 24
    viol = audit_transition(t, t1, action=10)
    assert any(v[0] == 'month_increments' for v in viol)


def test_trajectory_aggregation():
    t = _base(); t1 = _base()
    t[9], t1[9] = 5 / 24, 6 / 24
    rep = audit_trajectory([(t, 10, t1), (t, 10, list(t1))])
    assert rep['transitions'] == 2
    assert rep['clean'] is True
