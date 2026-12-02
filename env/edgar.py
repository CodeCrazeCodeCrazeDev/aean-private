"""SEC EDGAR real-data fetcher -- the real trajectory corpus, sourced.

Public companies file machine-readable XBRL financials. EDGAR's
companyconcept API gives quarterly series for cash, revenue, and net
income -- including for companies that later died or delisted, which is
exactly the failure-mode data a judgment model needs and toy corpora
lack.

Provenance: these are REALIZED facts (filed financials) -- the strongest
ground truth this codebase has. Actions are still inferred (filings
don't record decisions), so action labels carry params[3]=1 + the
'inferred' flag from record_to_episode. Fields we cannot observe stay
missing -> zero-filled downstream and marked, never fabricated.

Usage:
    python -m env.edgar PTON GRPN CVNA    # -> data/edgar_corpus.jsonl
"""

import json
import math
import os
import re
import time
import urllib.error
import urllib.request
from datetime import date, timedelta

UA = {"User-Agent": "AEAN research aean-research@local.dev",
      "Accept-Encoding": "identity"}
BASE = "https://data.sec.gov/api/xbrl"

# XBRL concepts we map into the obs schema, with fallbacks
CONCEPTS = {
    "cash": ["CashAndCashEquivalentsAtCarryingValue",
             "CashCashEquivalentsRestrictedCashAndRestrictedCashEquivalents",
             "Cash"],
    "revenue": ["RevenueFromContractWithCustomerExcludingAssessedTax",
                "Revenues", "SalesRevenueNet"],
    "net_income": ["NetIncomeLoss", "ProfitLoss"],
}
_CIK_RE = re.compile(r"[0-9]{1,10}\Z")
_CONCEPT_RE = re.compile(r"[A-Za-z0-9_]{1,128}\Z")
_TICKER_RE = re.compile(r"[A-Za-z0-9.-]{1,16}\Z")


def _iso_date(value, field: str) -> str:
    if not isinstance(value, str):
        raise ValueError(f"{field} must be an ISO date")
    try:
        date.fromisoformat(value)
    except ValueError as exc:
        raise ValueError(f"{field} must be an ISO date") from exc
    return value


def _finite_num(value, field: str) -> float:
    if (isinstance(value, bool)
            or not isinstance(value, (int, float))
            or not math.isfinite(value)):
        raise ValueError(f"{field} must be finite")
    return float(value)


def _bounded_identifier(value, pattern: re.Pattern, field: str) -> str:
    if not isinstance(value, str) or not pattern.fullmatch(value):
        raise ValueError(f"{field} is not a bounded identifier")
    return value


_MAX_RESPONSE = 64 * 1024 * 1024


def _get(url: str) -> dict:
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=20) as r:
        data = r.read(_MAX_RESPONSE + 1)
    if len(data) > _MAX_RESPONSE:
        raise ValueError("EDGAR response exceeds the size bound")
    payload = json.loads(data)
    if not isinstance(payload, dict):
        raise ValueError("EDGAR response must be a JSON object")
    return payload


def ticker_to_cik(ticker: str) -> str | None:
    ticker = _bounded_identifier(ticker, _TICKER_RE, "ticker")
    d = _get("https://www.sec.gov/files/company_tickers.json")
    for v in d.values():
        if not isinstance(v, dict):
            continue
        symbol = v.get("ticker")
        if isinstance(symbol, str) and symbol.upper() == ticker.upper():
            cik = v.get("cik_str")
            valid = ((isinstance(cik, int) and not isinstance(cik, bool)
                      and cik >= 0)
                     or (isinstance(cik, str) and cik.isdigit()))
            if not valid:
                raise ValueError("matched EDGAR ticker has malformed CIK")
            return str(cik).zfill(10)
    return None


def _quarterly(cik: str, concept: str, as_of: str | None = None,
               kind: str = "duration") -> list:
    """Select quarterly USD facts available at as_of, by period end."""
    cik = _bounded_identifier(cik, _CIK_RE, "cik")
    concept = _bounded_identifier(concept, _CONCEPT_RE, "concept")
    if kind not in ("instant", "duration", "annual"):
        raise ValueError(f"unsupported fact kind: {kind}")
    if as_of is not None:
        as_of = _iso_date(as_of, "as_of")
    try:
        d = _get(f"{BASE}/companyconcept/CIK{cik}/us-gaap/{concept}.json")
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            return []
        raise
    units = d.get("units", {})
    if not isinstance(units, dict):
        raise ValueError("EDGAR units must be a JSON object")
    raw = units.get("USD", [])
    if not isinstance(raw, list):
        raise ValueError("EDGAR USD facts must be a list")
    seen, seen_rank = {}, {}
    for i, u in enumerate(raw):
        if not isinstance(u, dict):
            raise ValueError(f"EDGAR fact {i} must be a JSON object")
        filed = _iso_date(u.get("filed"), f"fact {i} filed")
        end = _iso_date(u.get("end"), f"fact {i} end")
        if as_of and filed > as_of:
            continue
        form = u.get("form")
        if form not in ("10-Q", "10-Q/A", "10-K", "10-K/A"):
            continue
        _finite_num(u.get("val"), f"fact {i} val")
        if kind == "instant":
            if u.get("start") is not None:
                continue
        elif kind in ("duration", "annual"):
            if u.get("start") is None:
                continue
            start = _iso_date(u["start"], f"fact {i} start")
            days = (date.fromisoformat(end) - date.fromisoformat(start)).days
            lo, hi = (70, 105) if kind == "duration" else (340, 380)
            if not lo <= days <= hi:
                continue
        else:
            raise ValueError(f"unsupported fact kind: {kind}")
        rank = (filed, 1 if form.endswith("/A") else 0,
                str(u.get("accn") or ""), str(u.get("fp") or ""),
                str(u.get("frame") or ""))
        if end not in seen or rank > seen_rank[end]:
            seen[end], seen_rank[end] = u, rank
    return sorted(seen.values(), key=lambda u: u["end"])


def fetch_trajectory(ticker: str, sleep: float = 0.3,
                     as_of: str | None = None) -> dict | None:
    """One public company -> a company record in the corpus schema.
    Cash is in $100M units; quarterly revenue is divided into months.
    Accepts 'TICKER' or 'CIK:0000886158' -- dead/delisted companies drop
    out of the live ticker file but their filings persist by CIK."""
    if not isinstance(ticker, str):
        raise ValueError("ticker must be a string")
    if ticker.upper().startswith("CIK:"):
        cik_text = ticker.split(":", 1)[1]
        cik = _bounded_identifier(cik_text, _CIK_RE, "cik").zfill(10)
        name = ticker
    else:
        ticker = _bounded_identifier(ticker, _TICKER_RE, "ticker")
        cik = ticker_to_cik(ticker)
        name = ticker.lower()
    if cik is None:
        return None
    sleep = _finite_num(sleep, "sleep")
    if not 0 <= sleep <= 5:
        raise ValueError("sleep must be in [0,5]")
    if as_of is not None:
        as_of = _iso_date(as_of, "as_of")
    time.sleep(sleep)
    series, annuals = {}, {}
    for field, names in CONCEPTS.items():
        for concept in names:
            kind = "instant" if field == "cash" else "duration"
            q = _quarterly(cik, concept, as_of=as_of, kind=kind)
            time.sleep(sleep)
            if len(q) >= 4:
                series[field] = {u["end"]: {"concept": concept,
                    "unit": "USD", "value": u["val"],
                    "period_kind": kind,
                    "start": u.get("start"),
                    "end": u["end"], "filed_at": u["filed"],
                    "accn": u.get("accn"), "form": u.get("form")}
                    for u in q}
                break
        if field != "cash":
            # annual facts are derivation input only, never series data
            for concept in names:
                a = _quarterly(cik, concept, as_of=as_of, kind="annual")
                time.sleep(sleep)
                if a:
                    annuals[field] = {u["end"]: {"concept": concept,
                        "unit": "USD", "value": u["val"],
                        "period_kind": "annual",
                        "start": u.get("start"), "end": u["end"],
                        "filed_at": u["filed"], "accn": u.get("accn"),
                        "form": u.get("form")} for u in a}
                    break
    if "cash" not in series:
        return None

    ends = sorted(series["cash"])
    # derive missing Q4 duration facts: annual fact minus the three
    # quarterly facts in the same fiscal window. Marked 'derived';
    # annual facts themselves never enter the series.
    for field, avals in annuals.items():
        vals = series.get(field)
        if not vals:
            continue
        for end, a in avals.items():
            if end in vals:
                continue  # explicit quarterly fact already exists
            s = date.fromisoformat(a["start"])
            qs = [v for v in vals.values()
                  if v.get("start") and v["end"] != end
                  and date.fromisoformat(v["start"]) >= s
                  and date.fromisoformat(v["end"])
                  <= date.fromisoformat(end)]
            if len(qs) == 3:
                value = a["value"] - sum(q["value"] for q in qs)
                if not math.isfinite(value):
                    continue
                derived_start = max(
                    date.fromisoformat(q["end"]) for q in qs
                ) + timedelta(days=1)
                if derived_start > date.fromisoformat(end):
                    continue
                vals[end] = {**a, "value": value,
                             "period_kind": "duration",
                             "start": derived_start.isoformat(),
                             "filed_at": max(
                                 [a["filed_at"]]
                                 + [q["filed_at"] for q in qs]),
                             "source_accns": [a.get("accn")]
                                 + [q.get("accn") for q in qs],
                             "derived": True,
                             "basis": "annual_minus_q1_q3"}
    # month index from real spacing between consecutive period ends —
    # filings are not guaranteed contiguous quarters
    months = []
    prev_end = None
    for end in ends:
        d_end = date.fromisoformat(end)
        month_idx = 0 if prev_end is None else months[-1]["month"] +             max(1, round((d_end - prev_end).days / 91.31))
        prev_end = d_end
        facts = {field: values[end] for field, values in series.items()
                 if end in values}
        cash = facts["cash"]["value"] / 1e8
        revenue = (facts["revenue"]["value"] / 3e8
                   if "revenue" in facts else None)
        months.append({"month": month_idx, "cash": cash,
                       "revenue": revenue, "burn": None,
                       "customers": None, "share": None,
                       "date": end, "known_at": max(
                           fact["filed_at"] for fact in facts.values()),
                       "facts": facts,
                       "missing": [field for field in
                                   ("revenue", "net_income", "burn",
                                    "customers", "share")
                                   if field not in facts]})

    return {"company": name, "sector": "public",
            "approx": False, "provenance": "sec-edgar", "cik": cik,
            "months": months, "outcome": "unknown",
            "exit_valuation": None}


def build_corpus(tickers: list, out_path: str,
                 as_of: str | None = None) -> dict:
    """Fetch a batch -> validated episode JSONL. Failures are reported,
    never silently skipped. `as_of` (YYYY-MM-DD) limits facts to what
    was filed by that date — required for leakage-free replay."""
    from .history import record_to_episode, validate_episode
    if (not isinstance(tickers, (list, tuple)) or not tickers
            or not all(isinstance(t, str) and t for t in tickers)):
        raise ValueError("tickers must be a nonempty list of strings")
    if not isinstance(out_path, str) or not out_path:
        raise ValueError("out_path must be a nonempty string")
    if as_of is not None:
        as_of = _iso_date(as_of, "as_of")
    os.makedirs(os.path.dirname(out_path) or ".", exist_ok=True)
    ok, failed = [], []
    with open(out_path, "x", encoding="utf-8") as f:
        for t in tickers:
            try:
                rec = fetch_trajectory(t, as_of=as_of)
                if rec is None or len(rec["months"]) < 6:
                    failed.append(t)
                    continue
                ep = record_to_episode(rec)
                errs = validate_episode(ep)
                if errs:
                    failed.append(f"{t}: {errs[:1]}")
                    continue
                ep["meta"]["source"] = "sec-edgar"
                ep["meta"]["approx"] = False
                f.write(json.dumps(ep) + "\n")
                ok.append(t)
            except (OSError, ValueError, TypeError, KeyError,
                    OverflowError) as exc:
                failed.append(f"{t}: {type(exc).__name__}")
    return {"fetched": ok, "failed": failed, "path": out_path}


if __name__ == "__main__":
    import sys
    tickers = sys.argv[1:] or ["GRPN", "PTON", "CVNA", "BBBY", "ZYGA"]
    print(build_corpus(tickers, "data/edgar_corpus.jsonl"))
