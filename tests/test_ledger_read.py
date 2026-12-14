"""ledger-read-v1: the read-only venture view replays both hash steps,
survives (flags) tampering instead of crashing, merges corrections,
and computes proposal lifecycle states on the real ledgers."""
import json
import os

import pytest

from ops.ledger_read import (BASES, LedgerView, list_ventures, load,
                             load_venture, parse_events, verify_chain,
                             workspace_for)

VENTURES = os.path.join(os.path.dirname(__file__), os.pardir,
                        "data", "ventures")
# append-only ledgers: reply-time grew 14 -> 26 on 2026-11-27
# (9a3cd8f evidence refresh); review-gap grew 25 -> 44 on 2026-12-10
# through committed houzz-scan evidence/outcomes plus the small-metro
# proposal. Bump the pin when history legitimately grows, never to
# accommodate a rewrite.
REAL = {"reply-time": 26, "review-gap": 44, "no-show-followup": 4}


def test_lists_and_loads_real_ledgers():
    found = set(list_ventures(VENTURES))
    assert set(REAL) <= found
    for vid, n in REAL.items():
        view = load_venture(VENTURES, vid)
        assert view.ok, f"{vid}: {view.chain}"
        assert view.chain["checked"] == len(view.events) == n
        assert view.venture_id == vid
        s = view.summary()
        assert s["chain_ok"] and not s["unknown_bases"]


def test_reply_time_states_and_calibration():
    view = load_venture(VENTURES, "reply-time")
    props = view.proposals()
    states = {p.state for p in props}
    assert "closed" in states
    closed = next(p for p in props if p.state == "closed")
    assert closed.prediction_error == 0.0          # 0.55 predicted = 0.55
    assert closed.review and closed.review["approved"]
    # the other two proposals have reviews but no result
    pending = [p for p in props if p.state != "closed"]
    assert all(p.result is None for p in pending)
    s = view.summary()
    assert s["results"] == 1 and s["mean_abs_error"] == 0.0


def test_evidence_view_merges_corrections(tmp_path):
    path = _make_ledger(tmp_path)
    view = load(str(path))
    ev = view.evidence()
    corrected = [e for e in ev if e.get("corrected")]
    assert corrected and corrected[0]["live_claim"] == "replacement"
    assert corrected[0]["claim"] == "original claim"
    assert corrected[0]["correction_reason"] == "typo"


def _make_ledger(tmp_path):
    """Small valid ledger written through the real writer."""
    from aean.memory import VentureWorkspace
    p = tmp_path / "v1.jsonl"
    ws = VentureWorkspace(str(p), "v1", business_type="svc")
    ev = ws.add_evidence("original claim", "src-1", "2026-01-01",
                         "2026-01-01", basis="observed")
    ws.correct_evidence(ev["id"], reason="typo",
                        replacement_claim="replacement")
    return p


@pytest.mark.parametrize("mutate", ["claim", "previous_hash", "drop",
                                    "metric", "reorder", "id"])
def test_tamper_is_flagged_not_raised(tmp_path, mutate):
    src = os.path.join(VENTURES, "reply-time.jsonl")
    if not os.path.exists(src):
        pytest.skip("reply-time ledger not present")
    evs = parse_events(src)
    if mutate == "claim":
        evs[1]["claim"] += " (edited)"
    elif mutate == "previous_hash":
        evs[5]["previous_hash"] = "0" * 64
    elif mutate == "drop":
        del evs[4]
    elif mutate == "metric":
        next(e for e in evs if e["kind"] == "result"
             )["metric_value"] = 0.9
    elif mutate == "reorder":
        evs[2], evs[3] = evs[3], evs[2]
    elif mutate == "id":
        evs[6]["id"] = "f" * 16
    p = tmp_path / "bad.jsonl"
    p.write_text("".join(json.dumps(e, sort_keys=True) + "\n"
                         for e in evs), encoding="utf-8")
    view = load(str(p))
    assert not view.ok
    assert view.chain["bad_index"] is not None
    # a viewer still gets typed rows for display even when broken
    assert isinstance(view.summary()["proposals"], int)


def test_workspace_for_rejects_bad_ids(tmp_path):
    for bad in ("../x", "a/b", "", "UPPER", "a b", "x" * 65, None):
        with pytest.raises(ValueError):
            workspace_for(str(tmp_path), bad)
    assert workspace_for(str(tmp_path), "ok-vid").endswith("ok-vid.jsonl")


def test_missing_ledger_is_empty_view(tmp_path):
    view = load_venture(str(tmp_path), "nope")
    assert view.ok and view.events == [] and view.venture is None
    assert "does not exist" in view.warnings[0]


def test_genesis_warning_for_non_venture_first(tmp_path):
    p = _make_ledger(tmp_path)
    evs = parse_events(str(p))
    evs[0]["kind"] = "not-venture"          # breaks hash too — fine
    p2 = tmp_path / "bad-genesis.jsonl"
    p2.write_text(json.dumps(evs[0], sort_keys=True) + "\n",
                  encoding="utf-8")
    view = load(str(p2))
    assert any("genesis" in w for w in view.warnings)
    assert not view.ok


def test_basis_vocabulary_drift_flagged(tmp_path):
    p = _make_ledger(tmp_path)
    evs = parse_events(str(p))
    evs[1]["basis"] = "definitely-real"     # also breaks chain
    p2 = tmp_path / "drift.jsonl"
    p2.write_text("".join(json.dumps(e, sort_keys=True) + "\n"
                          for e in evs), encoding="utf-8")
    view = load(str(p2))
    drift = view.summary()["unknown_bases"]
    assert drift and drift[0]["basis"] == "definitely-real"


def test_result_without_predicted_value_does_not_crash(tmp_path):
    """A closed result on a proposal lacking predicted_value is legal —
    prediction_error must be None, not a KeyError through every
    view/summary consumer (same class fixed in decision_spine)."""
    path = _make_ledger(tmp_path)
    lines = path.read_text(encoding="utf-8").splitlines()
    evs = [json.loads(l) for l in lines]
    prop = {"kind": "proposal", "id": "p-x",
            "text": "no predicted value"}
    res = {"kind": "result", "proposal_id": "p-x",
           "metric_value": 0.5}
    evs += [prop, res]
    p2 = tmp_path / "v2.jsonl"
    p2.write_text("".join(json.dumps(e, sort_keys=True) + "\n"
                          for e in evs), encoding="utf-8")
    # chain is broken by the appended rows — proposals() must still run
    view = load(str(p2))
    assert not view.ok
    props = view.proposals()
    assert props[-1].prediction_error is None
    assert props[-1].state == "closed"


def test_truncated_tail_renders_broken_not_crash(tmp_path):
    """A crash mid-append leaves a partial JSON line — the viewer
    contract is 'chain broken at row N', not a JSONDecodeError."""
    path = _make_ledger(tmp_path)
    good = path.read_text(encoding="utf-8")
    partial = '{"kind": "evidence", "claim": "truncat'
    p2 = tmp_path / "trunc.jsonl"
    p2.write_text(good + partial, encoding="utf-8")
    view = load(str(p2))
    assert not view.ok
    assert "not valid JSON" in view.chain["reason"]
    assert view.chain["checked"] == len(good.strip().splitlines())
    assert any("truncated" in w for w in view.warnings)
    # the parsed prefix still produces typed rows
    assert view.summary()["proposals"] == 0


def test_parse_events_uses_canonical_strict_reader(tmp_path):
    path = tmp_path / "nonfinite.jsonl"
    path.write_text('{"kind":"evidence","value":NaN}\n',
                    encoding="utf-8")
    with pytest.raises(ValueError, match="non-finite"):
        parse_events(str(path))


def test_load_marks_malformed_rows_unreadable_without_crashing(tmp_path):
    path = tmp_path / "nonobject.jsonl"
    path.write_text('["not", "an", "event"]\n', encoding="utf-8")
    view = load(str(path))
    assert not view.ok
    assert view.semantic_verified is False
    assert "not valid JSON" in view.chain["reason"]
    assert view.summary()["semantic_ok"] is False


def test_signed_semantically_invalid_ledger_is_not_ok(tmp_path):
    from aean.memory import VentureWorkspace
    path = tmp_path / "semantic-bad.jsonl"
    ws = VentureWorkspace(str(path), "semantic-bad", business_type="svc")
    import datetime
    today = datetime.date.today().isoformat()
    ws._append("result", proposal_id="missing", metric="reply_rate",
               metric_value=0.5, observed_at=today, known_at=today,
               source_id="fixture-source", basis="observed")

    view = load(str(path))

    assert view.chain["ok"] is True
    assert view.semantic_verified is False
    assert view.ok is False
    assert "missing proposal" in view.verification_error
    summary = view.summary()
    assert summary["chain_ok"] is True
    assert summary["semantic_ok"] is False
    assert summary["ok"] is False


def test_verify_chain_returns_verdict_for_non_dict_event():
    verdict = verify_chain([[]])
    assert verdict["ok"] is False
    assert verdict["reason"] == "event is not an object"


def test_non_dict_field_flagged_not_crashed(tmp_path):
    path = _make_ledger(tmp_path)
    evs = parse_events(str(path))
    evs[1]["fields"] = {"stale": 42}        # non-dict field member
    p2 = tmp_path / "fld.jsonl"
    p2.write_text("".join(json.dumps(e, sort_keys=True) + "\n"
                          for e in evs), encoding="utf-8")
    drift = load(str(p2)).summary()["unknown_bases"]
    assert drift and drift[0]["field"] == "stale"


def test_malformed_nested_rows_render_bounded_diagnostics(tmp_path):
    path = _make_ledger(tmp_path)
    evs = parse_events(str(path))
    evs.extend([
        {"kind": "evidence", "claim": "idless evidence",
         "fields": ["not", "an", "object"]},
        {"kind": "artifact", "proposal_id": "missing"},
        {"kind": "artifact_review", "reviewer": "operator"},
    ])
    p2 = tmp_path / "malformed-rows.jsonl"
    p2.write_text("".join(json.dumps(e, sort_keys=True) + "\n"
                          for e in evs), encoding="utf-8")

    view = load(str(p2))

    assert not view.ok
    assert view.evidence()[-1]["live_claim"] == "idless evidence"
    assert view.artifacts()[-1]["review"] is None
    drift = view.summary()["unknown_bases"]
    assert any(row.get("field") == "fields"
               and row.get("error") == "fields is not an object"
               for row in drift)


def test_appends_fsync_before_return(tmp_path, monkeypatch):
    """Committed ledger appends must reach stable storage: every
    _append flushes and fsyncs the file before returning, and the
    parent directory is synced when the ledger file is created."""
    import aean.memory as mem
    calls = {"fsync": 0, "dir": 0}
    real_fsync = os.fsync
    def counting(fd):
        calls["fsync"] += 1
        return real_fsync(fd)
    monkeypatch.setattr(mem.os, "fsync", counting)
    monkeypatch.setattr(mem, "fsync_dir",
                        lambda d: calls.__setitem__("dir", calls["dir"] + 1))

    from aean.memory import VentureWorkspace
    p = tmp_path / "w.jsonl"
    ws = VentureWorkspace(str(p), "v1", business_type="svc")
    assert calls["fsync"] == 1 and calls["dir"] == 1
    ws.add_evidence("c", "s", "2024-01-01", "2024-01-02", "observed")
    assert calls["fsync"] == 2 and calls["dir"] == 1
