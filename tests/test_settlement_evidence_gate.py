"""Synthetic scanner edge cases; not evidence of real-world discovery."""
import copy
import numpy as np
import pytest
from awi.constructor import scan_settle_lag,MIN_SETTLEMENT_OBSERVATIONS


def rows(best=0.,second=0.,count=3,scale=1.):
    # Candidate d=1 has error best, d=2 error second, d=0 error 5.
    # Distinct transition times, each a separate synthetic history.
    return [dict(action=0,gated=False,cash_next=5.*scale,cash_t=0.,
                 burn_next=0.,spend=0.,t=6+i,
                 rev_seq=[0.]*(4+i)+[(5.+second)*scale,(5.+best)*scale,10.*scale])
            for i in range(count)]


def test_empty_and_unidentifiable_evidence_defer():
    for evidence in ([],[dict(action=5,gated=False)],[dict(action=0,gated=True)]):
        p=scan_settle_lag(evidence)
        assert p.decided=='defer' and p.n==0 and p.reason=='insufficient_observations'


@pytest.mark.parametrize('count',[1,2])
def test_insufficient_observations_cannot_promote_unique_winner(count):
    p=scan_settle_lag(rows(second=2,count=count))
    assert p.decided=='defer' and p.reason=='insufficient_observations'


@pytest.mark.parametrize('best,second',[(0.,0.),(1.,1.),(1.,1.1),(1.,1.2),(0.,1e-14)])
def test_exact_zero_positive_near_and_boundary_ties_defer(best,second):
    p=scan_settle_lag(rows(best,second))
    assert p.decided=='defer' and p.reason=='ambiguous_delay'


def test_zero_error_reproducer_no_longer_promotes():
    original=dict(action=0,gated=False,cash_next=5.,cash_t=0.,burn_next=0.,spend=0.,t=3,rev_seq=[0.,5.,5.,10.])
    assert scan_settle_lag([original]).decided=='defer'
    p=scan_settle_lag(rows())
    assert p.err==p.runner_up_err==0 and p.decided=='defer'


@pytest.mark.parametrize('scale',[1e-12,1.,1e12])
def test_separated_winner_and_unit_rescaling(scale):
    p=scan_settle_lag(rows(0.,1e-5,scale=scale))
    assert p.decided=='promote' and p.lag==1
    assert scan_settle_lag(rows(1.,1.1,scale=scale)).decided=='defer'


def test_outside_near_tie_margin_promotes():
    p=scan_settle_lag(rows(1.,1.201))
    assert p.decided=='promote'


def test_all_zero_and_no_delay_ties_defer_but_unique_no_delay_rejects():
    evidence=rows()
    for r in evidence:r['cash_next']=0.;r['rev_seq']=[0.]*len(r['rev_seq'])
    assert scan_settle_lag(evidence).decided=='defer'
    for r in evidence:r['cash_next']=5.;r['rev_seq'][-1]=5.
    assert scan_settle_lag(evidence).decided=='reject'


def test_invalid_finite_grammar_and_nonfinite_evidence_fail_closed():
    for maximum in (-1,7,True,1.5):
        with pytest.raises(ValueError):scan_settle_lag([],maximum)
    for value in (float('nan'),float('inf')):
        evidence=rows();evidence[0]['cash_next']=value
        with pytest.raises(ValueError):scan_settle_lag(evidence)


def test_order_invariant_and_does_not_mutate_inputs():
    evidence=rows(1.,1.1);before=copy.deepcopy(evidence)
    a=scan_settle_lag(evidence);b=scan_settle_lag(list(reversed(evidence)))
    assert a==b and evidence==before


def test_five_step_delay_promotes_when_evidence_distinguishes_it():
    evidence=[]
    for i in range(3):
        evidence.append(dict(action=0,gated=False,cash_next=2.+i,cash_t=0.,
            burn_next=0.,spend=0.,t=6+i,
            rev_seq=[0.]*i+[40.,2.+i,8.,10.,13.,15.,20.]))
    p=scan_settle_lag(evidence)
    assert p.lag==5 and p.decided=='promote' and p.err==0
