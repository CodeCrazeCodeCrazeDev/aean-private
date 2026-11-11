"""The workspace bridge must ground real records and abstain on drafts,
corrections, wrong ventures and simulated facts."""
import json

import pytest

from aean.memory import VentureWorkspace
from ops.evidence_review import evidence_first_workflow
from ops.workspace_review import workspace_sources, workspace_task


def _ws(tmp_path):
    return VentureWorkspace(str(tmp_path / 'v.jsonl'),
                            venture_id='reply-time',
                            business_type='service')


def _evidence(ws, fields=None, basis='reported_by_source', **kw):
    opts = dict(claim='recorded claim', source_id='src-1',
                observed_at='2026-10-01', known_at='2026-10-02',
                basis=basis, fields=fields or {})
    opts.update(kw)
    return ws.add_evidence(**opts)


def _ask(ws, field, as_of='2026-11-05'):
    return evidence_first_workflow(
        workspace_task(ws, field, 'q?', as_of=as_of))


def test_evidence_fields_ground_real_claims(tmp_path):
    ws = _ws(tmp_path)
    _evidence(ws, fields={'rate': dict(value=0.55, basis='observed',
                                       known_at='2026-10-02',
                                       source_id='src-1')})
    answer = _ask(ws, 'rate')
    assert not answer['abstained']
    c = answer['claims'][0]
    assert c['value'] == 0.55 and c['epistemic'] == 'observed'


def test_result_metric_is_groundable_and_reported(tmp_path):
    ws = _ws(tmp_path)
    ev = _evidence(ws, basis='observed')
    prop = ws.draft_experiment(
        'h', 'reply_rate', 0.2, 0.0, 'stop at 40',
        ['alt'], [ev['id']], what_would_change='x',
        failure_modes=['f'], permissions_needed=[])
    ws.review_experiment(prop['id'], 'operator', True)
    today = prop['created_at'][:10]
    res = ws.record_result(prop['id'], 0.25, 'src-2', today, today)
    # ask as-of the result's own date: a fixed earlier as_of would
    # exclude it as future knowledge -- that exclusion is the feature
    answer = _ask(ws, 'reply_rate', as_of=today)
    assert answer['claims'][0]['value'] == 0.25
    assert answer['claims'][0]['epistemic'] == 'reported'
    assert answer['claims'][0]['evidence'] == [res['id']]


def test_drafts_never_become_evidence(tmp_path):
    ws = _ws(tmp_path)
    ev = _evidence(ws, basis='observed')
    ws.draft_experiment('predicted reply_rate 0.2', 'reply_rate', 0.2,
                        0.0, 'stop', ['alt'], [ev['id']],
                        what_would_change='x', failure_modes=['f'],
                        permissions_needed=[])
    # The proposal holds a predicted 0.2 — but nothing realized exists.
    assert _ask(ws, 'reply_rate')['abstained']


def test_correction_supersedes_without_typed_replacement(tmp_path):
    ws = _ws(tmp_path)
    ev = _evidence(ws, fields={'rate': dict(value=0.5, basis='observed',
                                          known_at='2026-10-02',
                                          source_id='s')})
    corr = ws.correct_evidence(ev['id'], 'coding error — recount pending')
    # The old typed value is superseded; free-text reasons ground nothing.
    # The correction's known_at is the ledger clock date -- a supersession
    # only counts when the correcting record is itself in scope, so ask
    # as-of its own date rather than a fixed earlier one.
    assert _ask(ws, 'rate', as_of=corr['created_at'][:10])['abstained']


def test_simulated_fields_cannot_ground_a_claim(tmp_path):
    ws = _ws(tmp_path)
    _evidence(ws, basis='simulated',
              fields={'rate': dict(value=0.9, basis='simulated',
                                   known_at='2026-10-02', source_id='sim')})
    assert _ask(ws, 'rate')['abstained']


def test_as_of_excludes_later_knowledge(tmp_path):
    ws = _ws(tmp_path)
    _evidence(ws, fields={'rate': dict(value=0.5, basis='observed',
                                       known_at='2026-10-20',
                                       source_id='s')},
              known_at='2026-10-20')
    assert _ask(ws, 'rate', as_of='2026-10-19')['abstained']
    assert not _ask(ws, 'rate', as_of='2026-10-20')['abstained']


def test_sources_carry_provenance_and_supersession(tmp_path):
    ws = _ws(tmp_path)
    ev = _evidence(ws)
    ws.correct_evidence(ev['id'], 'wrong number')
    sources = workspace_sources(ws)
    by_id = {s['id']: s for s in sources}
    assert by_id[ev['id']]['provenance'] == 'workspace:reported_by_source'
    corr = next(s for s in sources if s['id'] not in by_id or s.get('supersedes'))
    assert corr['supersedes'] == [ev['id']]
    # Hash chain still verifies end to end.
    VentureWorkspace(str(tmp_path / 'v.jsonl'), venture_id='reply-time')
