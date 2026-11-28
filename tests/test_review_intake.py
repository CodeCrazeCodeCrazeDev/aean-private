import pytest

from aean.memory import VentureWorkspace
from ops.review_intake import (coding_counts, ingest_reviews,
                               record_coding)
from ops.web_intake import evidence_from_snapshot


def _snap(body_sha256="a" * 64, url="https://example.com/page"):
    return {"requested_url": url, "final_url": url,
            "http_status": 200, "body_sha256": body_sha256,
            "title": "t", "retrieved_at": "2026-11-05T00:00:00+00:00"}


def test_web_snapshot_dedups_on_unchanged_body(tmp_path):
    ws = _ws(tmp_path)
    ev = evidence_from_snapshot(ws, _snap(), "claim",
                                observed_at="2026-11-01",
                                known_at="2026-11-05")
    again = evidence_from_snapshot(ws, _snap(), "claim",
                                   observed_at="2026-11-02",
                                   known_at="2026-11-06")
    assert again["duplicate"] and again["id"] == ev["id"]
    assert len([e for e in ws.events if e["kind"] == "evidence"]) == 1
    # changed content is a new observation; unverifiable content never dedups
    changed = evidence_from_snapshot(ws, _snap("b" * 64), "claim",
                                     observed_at="2026-11-03",
                                     known_at="2026-11-07")
    empty = evidence_from_snapshot(ws, _snap(""), "claim",
                                   observed_at="2026-11-04",
                                   known_at="2026-11-08")
    empty2 = evidence_from_snapshot(ws, _snap(""), "claim",
                                    observed_at="2026-11-05",
                                    known_at="2026-11-09")
    assert "duplicate" not in changed and "duplicate" not in empty
    assert "duplicate" not in empty2
    assert len([e for e in ws.events if e["kind"] == "evidence"]) == 4


def _ws(tmp_path):
    return VentureWorkspace(str(tmp_path / "v.jsonl"),
                            venture_id="reply-time",
                            business_type="b2b-service")


def test_ingest_writes_provenance_tagged_evidence(tmp_path):
    ws = _ws(tmp_path)
    revs = [{"text": "Love it, replies to missed calls fast",
             "rating": 5, "date": "2026-09-01",
             "url": "https://example.com/r1"},
            {"text": "slow to respond sometimes", "rating": 2}]
    evs = ingest_reviews(ws, revs, source_id="shopify-app-reviews",
                         observed_at="2026-09-30",
                         known_at="2026-11-05")
    assert len(evs) == 2
    assert all(e["basis"] == "reported_by_source" for e in evs)
    assert all(e["fields"]["consent_basis"]["value"] == "public_post"
               for e in evs)
    # the consent basis must persist on the committed event, not only
    # on the in-memory copy
    ws2 = VentureWorkspace(str(ws.path), "reply-time")
    assert all(e["fields"]["consent_basis"]["value"] == "public_post"
               for e in ws2.events if e["kind"] == "evidence")
    assert evs[0]["fields"]["rating"]["value"] == "5"
    assert evs[1]["fields"]["text"]["source_id"] == "shopify-app-reviews"
    # hash chain still verifies on reload
    VentureWorkspace(str(tmp_path / "v.jsonl"),
                     venture_id="reply-time",
                     business_type="b2b-service")
    counts = coding_counts(evs)
    assert counts["n"] == 2 and counts["mentions_responsiveness"] == 2
    assert counts["basis"] == "inferred"


def test_reingest_appends_only_new_reviews(tmp_path):
    ws = _ws(tmp_path)
    first = ingest_reviews(ws, [{"text": "fast replies"},
                                {"text": "meh"}],
                           source_id="export-1", observed_at="2026-09-30",
                           known_at="2026-11-05")
    assert len(first) == 2
    # re-running the same export appends nothing
    again = ingest_reviews(ws, [{"text": "fast replies"},
                                {"text": "meh"}],
                           source_id="export-1", observed_at="2026-09-30",
                           known_at="2026-11-05")
    assert again == []
    # an updated export appends only the genuinely new review
    updated = ingest_reviews(ws, [{"text": "fast replies"},
                                  {"text": "meh"},
                                  {"text": "new review"}],
                             source_id="export-1",
                             observed_at="2026-09-30",
                             known_at="2026-11-06")
    assert len(updated) == 1
    ev = [e for e in ws.events if e["kind"] == "evidence"]
    assert len(ev) == 3


def test_ingest_requires_consent_basis_and_text(tmp_path):
    ws = _ws(tmp_path)
    with pytest.raises(ValueError):
        ingest_reviews(ws, [{"text": "ok"}], source_id="s",
                       observed_at="2026-09-30", known_at="2026-11-05",
                       consent_basis="scraped_anyway")
    with pytest.raises(ValueError):
        ingest_reviews(ws, [{"text": "  "}], source_id="s",
                       observed_at="2026-09-30", known_at="2026-11-05")


def test_ingest_rejects_future_or_reversed_dates(tmp_path):
    ws = _ws(tmp_path)
    with pytest.raises(ValueError):
        ingest_reviews(ws, [{"text": "x"}], source_id="s",
                       observed_at="2026-11-05", known_at="2026-10-01")


def test_ingest_writes_typed_per_review_coding(tmp_path):
    ws = _ws(tmp_path)
    evs = ingest_reviews(ws, [{"text": "replies fast, great"},
                              {"text": "nice app"}],
                         source_id="s", observed_at="2026-09-30",
                         known_at="2026-11-05")
    m0, m1 = (e["fields"]["responsiveness_mention"] for e in evs)
    assert m0["value"] is True and m0["basis"] == "inferred"
    assert m1["value"] is False and m1["basis"] == "inferred"
    # matched terms are stored so an operator can audit every label
    assert evs[0]["fields"]["responsiveness_terms"]["value"] == "fast"


def test_record_coding_writes_aggregate_typed_fact(tmp_path):
    ws = _ws(tmp_path)
    evs = ingest_reviews(ws, [{"text": "slow to answer"},
                              {"text": "great app"},
                              {"text": "quick support"}],
                         source_id="s", observed_at="2026-09-30",
                         known_at="2026-11-05")
    ce = record_coding(ws, evs, "s#coding", "2026-11-05")
    f = ce["fields"]
    assert ce["basis"] == "inferred"
    assert f["reviews_coded"]["value"] == 3
    assert f["responsiveness_mentions"]["value"] == 2
    assert f["responsiveness_mention_rate"]["value"] == pytest.approx(2 / 3)
    assert evs[0]["id"] in f["coded_review_ids"]["value"]
    # reload verifies the chain including the coding event
    VentureWorkspace(str(tmp_path / "v.jsonl"), venture_id="reply-time")


def test_typed_rate_grounds_workspace_review_answer(tmp_path):
    from ops.evidence_review import evidence_first_workflow
    from ops.workspace_review import workspace_task
    ws = _ws(tmp_path)
    evs = ingest_reviews(ws, [{"text": "fast replies"}, {"text": "meh"}],
                         source_id="s", observed_at="2026-09-30",
                         known_at="2026-11-05")
    record_coding(ws, evs, "s#coding", "2026-11-05")
    task = workspace_task(ws, "responsiveness_mention_rate",
                          "rate?", as_of="2026-11-05")
    answer = evidence_first_workflow(task)
    assert not answer["abstained"]
    c = answer["claims"][0]
    assert c["value"] == 0.5 and c["epistemic"] == "inferred"


def test_record_coding_requires_reviews(tmp_path):
    ws = _ws(tmp_path)
    with pytest.raises(ValueError):
        record_coding(ws, [], "s", "2026-11-05")
