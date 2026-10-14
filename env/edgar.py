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
import os
import time
import urllib.error
import urllib.request
from datetime import date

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


def _get(url: str) -> dict:
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.loads(r.read())


def ticker_to_cik(ticker: str) -> str | None:
    d = _get("https://www.sec.gov/files/company_tickers.json")
    for v in d.values():
        if v["ticker"].upper() == ticker.upper():
            return str(v["cik_str"]).zfill(10)
    return None


def _quarterly(cik: str, concept: str, as_of: str | None = None,
               kind: str = "duration") -> list:
    """Select quarterly USD facts available at as_of, by period end."""
    try:
        d = _get(f"{BASE}/companyconcept/CIK{cik}/us-gaap/{concept}.json")
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            return []
        raise
    seen = {}
    for u in d.get("units", {}).get("USD", []):
        filed, end = u.get("filed"), u.get("end")
        if not filed or not end or (as_of and filed > as_of):
            continue
        if u.get("form") not in ("10-Q", "10-Q/A", "10-K", "10-K/A"):
            continue
        if kind == "instant":
            if "start" in u:
                continue
        elif kind == "duration":
            if "start" not in u:
                continue
            days = (date.fromisoformat(end) - date.fromisoformat(u["start"])).days
            if not 70 <= days <= 105:
                continue
        else:
            raise ValueError(f"unsupported fact kind: {kind}")
        if end not in seen or filed > seen[end]["filed"]:
            seen[end] = u
    return sorted(seen.values(), key=lambda u: u["end"])


def fetch_trajectory(ticker: str, sleep: float = 0.3,
                     as_of: str | None = None) -> dict | None:
    """One public company -> a company record in the corpus schema.
    Cash is in $100M units; quarterly revenue is divided into months.
    Accepts 'TICKER' or 'CIK:0000886158' -- dead/delisted companies drop
    out of the live ticker file but their filings persist by CIK."""
    if ticker.upper().startswith("CIK:"):
        cik = ticker.split(":", 1)[1].zfill(10)
        name = ticker
    else:
        cik = ticker_to_cik(ticker)
        name = ticker.lower()
    if cik is None:
        return None
    time.sleep(sleep)
    series = {}
    for field, names in CONCEPTS.items():
        for concept in names:
            kind = "instant" if field == "cash" else "duration"
            q = _quarterly(cik, concept, as_of=as_of, kind=kind)
            time.sleep(sleep)
            if len(q) >= 4:
                series[field] = {u["end"]: {"concept": concept,
                    "unit": "USD", "value": u["val"], "start": u.get("start"),
                    "end": u["end"], "filed_at": u["filed"],
                    "accn": u.get("accn"), "form": u.get("form")}
                    for u in q}
                break
    if "cash" not in series:
        return None

    ends = sorted(series["cash"])
    months = []
    for end in ends:
        facts = {field: values[end] for field, values in series.items()
                 if end in values}
        cash = facts["cash"]["value"] / 1e8
        revenue = (facts["revenue"]["value"] / 3e8
                   if "revenue" in facts else None)
        months.append({"month": len(months) * 3, "cash": cash,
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


def build_corpus(tickers: list, out_path: str) -> dict:
    """Fetch a batch -> validated episode JSONL. Failures are reported,
    never silently skipped."""
    from .history import record_to_episode, validate_episode
    os.makedirs(os.path.dirname(out_path) or ".", exist_ok=True)
    ok, failed = [], []
    with open(out_path, "x", encoding="utf-8") as f:
        for t in tickers:
            rec = fetch_trajectory(t)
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
    return {"fetched": ok, "failed": failed, "path": out_path}


if __name__ == "__main__":
    import sys
    tickers = sys.argv[1:] or ["GRPN", "PTON", "CVNA", "BBBY", "ZYGA"]
    print(build_corpus(tickers, "data/edgar_corpus.jsonl"))
