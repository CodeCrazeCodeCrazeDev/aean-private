"""Gate-0 audit replay: the reply-time decision-to-outcome ledger must
recompute end-to-end from raw bytes -- the hash chain AND the event-id
bindings -- and the preregistered 0.55 prediction must pair with its
recorded observation. A replay check that cannot detect corruption is
not a check, so tampered copies must fail on four independent edits.

The replay here is deliberately independent of VentureWorkspace: it
re-derives both hash steps from the JSONL bytes so a drift in either
the data or the hashing convention surfaces as a failure, not a load.
"""
import hashlib
import json
import os
from datetime import date

import pytest

LEDGER = os.path.join(os.path.dirname(__file__), os.pardir,
                      "data", "ventures", "reply-time.jsonl")

# record-level basis vocabulary: the epistemic set plus ledger-only
# workflow states. Anything outside this set is drift.
BASES = {"observed", "reported_by_source", "inferred", "simulated",
         "counterfactual", "proxy", "missing",
         "draft", "operator_input"}


def _sha(d: dict) -> str:
    return hashlib.sha256(json.dumps(
        d, sort_keys=True, allow_nan=False).encode()).hexdigest()


def replay(path: str) -> list:
    """Recompute the ledger from bytes, in order. Raises AssertionError
    on the first inconsistency; returns the events on success."""
    with open(path, encoding="utf-8") as f:
        events = [json.loads(line) for line in f if line.strip()]
    previous = None
    for e in events:
        body = {k: v for k, v in e.items() if k != "hash"}
        # the id binds to the pre-id body; the hash binds to the
        # id-carrying body -- replaying only the final hash would let a
        # re-pointed id survive
        assert e["id"] == _sha(
            {k: v for k, v in body.items() if k != "id"})[:16], \
            f"event {e.get('id')} id does not recompute"
        assert e["hash"] == _sha(body), \
            f"event {e.get('id')} hash does not recompute"
        assert e["previous_hash"] == previous, \
            f"event {e.get('id')} chain link broken"
        previous = e["hash"]
    return events


def pair_predictions(events: list) -> list:
    """Match result events to their preregistered proposals and check
    the ordering that makes it an experiment rather than a story:
    prediction + stop rule + approval all precede the observation."""
    by_id = {e["id"]: e for e in events}
    pairs = []
    for r in (e for e in events if e["kind"] == "result"):
        p = by_id[r["proposal_id"]]
        assert p["kind"] == "proposal"
        assert r["metric"] == p["metric"]
        assert "predicted_value" in p and p.get("stop_rule")
        assert p["created_at"] <= r["created_at"], \
            "result precedes its proposal -- ordering is the preregistration"
        approved = [e for e in events if e["kind"] == "review"
                    and e["proposal_id"] == p["id"] and e["approved"]]
        assert approved and approved[-1]["created_at"] <= r["created_at"]
        pairs.append({"proposal_id": p["id"], "metric": p["metric"],
                      "predicted": p["predicted_value"],
                      "realized": r["metric_value"],
                      "basis": r["basis"],
                      "error": abs(r["metric_value"]
                                   - p["predicted_value"])})
    return pairs


@pytest.fixture
def events():
    if not os.path.exists(LEDGER):
        pytest.skip(f"venture ledger not present: {LEDGER}")
    return replay(LEDGER)


def test_reply_time_ledger_replays(events):
    # the production loader agrees with the independent replay --
    # two checks, same conclusion
    from aean.memory import VentureWorkspace
    ws = VentureWorkspace(LEDGER, venture_id="reply-time")
    # append-only ledger: 9a3cd8f added 12 evidence events (10
    # reported_by_source reviews + 2 inferred codings, 2026-11-27).
    # The pin is exact on purpose -- unexpected growth should be
    # noticed and re-verified, not silently tolerated.
    assert len(ws.events) == len(events) == 26
    assert events[0]["kind"] == "venture"


def test_reply_time_prediction_observation_pairing(events):
    pairs = pair_predictions(events)
    assert len(pairs) == 1
    pr = pairs[0]
    assert pr["metric"] == "responsiveness_mention_rate"
    # the preregistered value pairs exactly with the recorded
    # observation (n=20 public reviews -- a weak evidence tier; the
    # pairing is what is verified here, not the effect size)
    assert pr["predicted"] == 0.55 and pr["realized"] == 0.55
    assert pr["error"] == 0.0
    assert pr["basis"] == "reported_by_source"
    # the other two proposals are logged predictions still awaiting
    # outcomes -- replay must not invent pairings for them
    paired = {x["proposal_id"] for x in pairs}
    pending = [p for p in events if p["kind"] == "proposal"
               and p["id"] not in paired]
    assert len(pending) == 2
    assert all("predicted_value" in p and p.get("stop_rule")
               for p in pending)


def test_every_record_and_field_is_labelled(events):
    for e in events:
        assert e.get("basis") in BASES, \
            f"event {e['id']} basis {e.get('basis')!r} outside vocabulary"
        assert e.get("created_at")
        if e["kind"] in ("evidence", "result"):
            assert e.get("source_id"), \
                f"{e['kind']} {e['id']} has no source"
            assert e.get("observed_at") and e.get("known_at")
            assert date.fromisoformat(e["observed_at"]) \
                <= date.fromisoformat(e["known_at"]) <= date.today()
        for name, f in (e.get("fields") or {}).items():
            assert f.get("basis") in BASES, \
                f"field {name} basis {f.get('basis')!r} outside vocabulary"
            assert f.get("source_id") and f.get("known_at")
            assert "value" in f


@pytest.mark.parametrize("mutate",
                         ["claim", "previous_hash", "drop_event",
                          "metric_value", "reorder"])
def test_tampered_ledger_fails_replay(tmp_path, mutate):
    with open(LEDGER, encoding="utf-8") as f:
        evs = [json.loads(line) for line in f if line.strip()]
    if mutate == "claim":
        evs[1]["claim"] += " (edited after the fact)"
    elif mutate == "previous_hash":
        evs[5]["previous_hash"] = "0" * 64
    elif mutate == "drop_event":
        del evs[4]
    elif mutate == "metric_value":
        next(e for e in evs if e["kind"] == "result")["metric_value"] = 0.9
    elif mutate == "reorder":
        evs[2], evs[3] = evs[3], evs[2]
    path = tmp_path / "tampered.jsonl"
    path.write_text("".join(json.dumps(e, sort_keys=True) + "\n"
                            for e in evs), encoding="utf-8")
    with pytest.raises(AssertionError):
        replay(str(path))
