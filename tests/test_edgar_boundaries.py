"""EDGAR ingestion boundaries: malformed filing payloads cannot become
realized evidence, amendments resolve deterministically, and derived facts
keep provenance distinct from observed facts."""
from __future__ import annotations

import json
import math
from unittest.mock import patch

import pytest

from env.edgar import (_quarterly, build_corpus, fetch_trajectory,
                       ticker_to_cik)


def _fact(end, val, filed, form="10-Q", start=None, accn=None):
    fact = {"end": end, "val": val, "filed": filed, "form": form,
            "accn": accn}
    if start is not None:
        fact["start"] = start
    return fact


def _sec_record(months=7):
    return {
        "company": "example", "sector": "public", "approx": False,
        "provenance": "sec-edgar", "outcome": "unknown",
        "months": [
            {"month": i * 3, "cash": 10.0 - i,
             "revenue": None, "burn": None, "customers": None,
             "share": None, "date": f"2024-{i + 1:02d}-28",
             "known_at": f"2024-{i + 2:02d}-15",
             "facts": {"cash": {"value": (10.0 - i) * 1e8,
                                  "filed_at": f"2024-{i + 2:02d}-15"}},
             "missing": ["revenue", "burn", "customers", "share"]}
            for i in range(months)
        ],
    }


def test_quarterly_rejects_malformed_payloads_and_controls():
    valid = _fact("2024-03-31", 100, "2024-05-01",
                  start="2024-01-01")
    bad_payloads = [
        {"units": []},
        {"units": {"USD": {}}},
        {"units": {"USD": [[]]}},
        {"units": {"USD": [{**valid, "filed": None}]}},
        {"units": {"USD": [{**valid, "filed": "not-a-date"}]}},
        {"units": {"USD": [{**valid, "end": "not-a-date"}]}},
        {"units": {"USD": [{**valid, "start": "not-a-date"}]}},
        {"units": {"USD": [{**valid, "val": math.nan}]}},
        {"units": {"USD": [{**valid, "val": True}]}},
    ]
    for payload in bad_payloads:
        with patch("env.edgar._get", return_value=payload):
            with pytest.raises(ValueError):
                _quarterly("0000000001", "Revenues")

    with pytest.raises(ValueError, match="cik"):
        _quarterly("../bad", "Revenues")
    with pytest.raises(ValueError, match="concept"):
        _quarterly("0000000001", "bad concept")
    with pytest.raises(ValueError, match="as_of"):
        _quarterly("0000000001", "Revenues", as_of="later")
    with patch("env.edgar._get", return_value={"units": {"USD": []}}):
        with pytest.raises(ValueError, match="fact kind"):
            _quarterly("0000000001", "Revenues", kind="mystery")


def test_quarterly_amendment_ordering_is_deterministic():
    payload = {"units": {"USD": [
        # Same end and filed date: the amended row must win even if the
        # original row appears later in the API payload.
        _fact("2024-03-31", 11, "2024-05-01", "10-Q/A",
              "2024-01-01", "new"),
        _fact("2024-03-31", 10, "2024-05-01", "10-Q",
              "2024-01-01", "old"),
        # A later availability date wins even when the later row is not an
        # amendment form.
        _fact("2024-06-30", 21, "2024-07-01", "10-Q/A",
              "2024-04-01", "older"),
        _fact("2024-06-30", 22, "2024-08-01", "10-Q",
              "2024-04-01", "latest"),
    ]}}
    with patch("env.edgar._get", return_value=payload):
        facts = _quarterly("0000000001", "Revenues")
    assert [f["val"] for f in facts] == [11, 22]
    assert facts[0]["accn"] == "new"
    assert facts[1]["accn"] == "latest"


def test_fetch_trajectory_derived_q4_keeps_derived_period_and_sources():
    cash_ends = ["2023-03-31", "2023-06-30", "2023-09-30", "2023-12-31",
                 "2024-03-31", "2024-06-30", "2024-09-30", "2024-12-31"]
    cash = [_fact(e, 1000 + i, f"filed-{i}", "10-Q", accn=f"cash-{i}")
            for i, e in enumerate(cash_ends)]
    for i, fact in enumerate(cash):
        fact["filed"] = f"202{3 + i // 4}-{(i % 4) + 5:02d}-01"

    revenue_q = [
        _fact("2023-03-31", 100, "2023-05-01", "10-Q",
              "2023-01-01", "rev-q1"),
        _fact("2023-06-30", 110, "2023-08-01", "10-Q",
              "2023-04-01", "rev-q2"),
        _fact("2023-09-30", 120, "2023-11-01", "10-Q",
              "2023-07-01", "rev-q3"),
        _fact("2024-03-31", 130, "2024-05-01", "10-Q",
              "2024-01-01", "rev-q4"),
    ]
    revenue_annual = [
        _fact("2023-12-31", 480, "2024-02-01", "10-K",
              "2023-01-01", "rev-fy"),
    ]

    def fake_quarterly(cik, concept, as_of=None, kind="duration"):
        if concept == "CashAndCashEquivalentsAtCarryingValue":
            return cash if kind == "instant" else []
        if concept == "RevenueFromContractWithCustomerExcludingAssessedTax":
            return revenue_q if kind == "duration" else revenue_annual
        return []

    with patch("env.edgar.ticker_to_cik", return_value="0000000001"), \
         patch("env.edgar._quarterly", side_effect=fake_quarterly):
        rec = fetch_trajectory("EXAMPLE", sleep=0)

    by_end = {m["date"]: m["facts"] for m in rec["months"]}
    q4 = by_end["2023-12-31"]["revenue"]
    assert q4["value"] == 150
    assert q4["derived"] is True
    assert q4["basis"] == "annual_minus_q1_q3"
    assert q4["period_kind"] == "duration"
    assert q4["start"] == "2023-10-01"
    assert q4["filed_at"] == "2024-02-01"
    assert q4["source_accns"] == [
        "rev-fy", "rev-q1", "rev-q2", "rev-q3"]
    assert by_end["2023-12-31"]["cash"]["period_kind"] == "instant"


def test_fetch_and_lookup_reject_malformed_controls():
    for ticker in (None, 7, "BAD/TICKER", "CIK:not-a-cik"):
        with pytest.raises(ValueError):
            fetch_trajectory(ticker)
    with patch("env.edgar.ticker_to_cik", return_value="0000000001"):
        for sleep in (-0.1, math.nan, True, 6):
            with pytest.raises(ValueError, match="sleep"):
                fetch_trajectory("EXAMPLE", sleep=sleep)
        with pytest.raises(ValueError, match="as_of"):
            fetch_trajectory("EXAMPLE", sleep=0, as_of="later")

    with pytest.raises(ValueError, match="ticker"):
        ticker_to_cik("BAD/TICKER")
    payload = {"x": {"ticker": "EXAMPLE", "cik_str": -1}}
    with patch("env.edgar._get", return_value=payload):
        with pytest.raises(ValueError, match="CIK"):
            ticker_to_cik("EXAMPLE")


def test_build_corpus_reports_per_record_failures(tmp_path):
    def fake_fetch(ticker, as_of=None):
        if ticker == "BAD":
            raise ValueError("malformed filing payload")
        return _sec_record()

    path = tmp_path / "edgar.jsonl"
    with patch("env.edgar.fetch_trajectory", side_effect=fake_fetch):
        report = build_corpus(["BAD", "GOOD"], str(path))
    assert report["fetched"] == ["GOOD"]
    assert report["failed"] == ["BAD: ValueError"]
    rows = [json.loads(line) for line in path.read_text().splitlines()]
    assert len(rows) == 1
    assert rows[0]["meta"]["source"] == "sec-edgar"


class _Resp:
    def __init__(self, data):
        self._data = data

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def read(self, n=-1):
        return self._data if n < 0 else self._data[:n]


def test_get_rejects_oversized_response():
    """EDGAR responses are size-bounded: a body past the bound fails
    closed instead of being buffered into memory."""
    import env.edgar as edgar

    body = b'{"x": 1}' + b" " * 32
    with patch("env.edgar._MAX_RESPONSE", 16), \
            patch("env.edgar.urllib.request.urlopen",
                  return_value=_Resp(body)):
        with pytest.raises(ValueError, match="size bound"):
            edgar._get("https://www.sec.gov/files/x.json")

    ok = b'{"x": 1}'
    with patch("env.edgar._MAX_RESPONSE", 16), \
            patch("env.edgar.urllib.request.urlopen",
                  return_value=_Resp(ok)):
        assert edgar._get("https://www.sec.gov/files/x.json") == {"x": 1}
