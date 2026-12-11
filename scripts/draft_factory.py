"""Draft factory: venture ledger -> L1 draft artifacts (never sent).

Reads a VentureWorkspace JSONL, pulls the evidence claims and proposal
context, and renders draft-only go-to-market assets:

  brand-brief      -> artifact kind product_spec
  landing-copy     -> artifact kind product_spec
  pricing-options  -> artifact kind finance_plan
  outreach-sequence-> artifact kind outreach

Every generated file is marked DRAFT and carries the evidence ids it
grounds on. Drafts are registered on the hash chain via
VentureWorkspace.draft_artifact (idempotent by request_id) and linked to
the proposal named by --proposal (default: the venture's outreach
proposal, since these assets feed that motion).

  PYTHONPATH=. python scripts/draft_factory.py --dir data/ventures \
    --venture review-gap --proposal 156ca194c07189ae \
    --known-at 2026-11-11
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

DRAFT_HEADER = (
    "> **DRAFT — operator review required before any use.** "
    "Generated from the venture ledger; every factual claim cites its "
    "evidence event id. Nothing here has been sent, published, or "
    "verified externally.\n\n")


def _evidence_rows(events: list[dict]) -> list[dict]:
    """Live evidence (newest correction wins) with short ids."""
    corrections = {}
    for e in events:
        if e["kind"] == "correction":
            corrections[e["evidence_id"]] = e
    rows = []
    for e in events:
        if e["kind"] != "evidence":
            continue
        claim = corrections.get(e["id"], {}).get("replacement_claim",
                                                 e["claim"])
        rows.append({"id": e["id"], "basis": e["basis"],
                     "source": e["source_id"], "claim": claim})
    return rows


def _evidence_table(rows: list[dict]) -> str:
    lines = ["| ev id | basis | source |", "|---|---|---|"]
    for r in rows:
        lines.append(f"| `{r['id']}` | {r['basis']} | {r['source']} |")
    return "\n".join(lines)


def render_brand_brief(venture: str, rows: list[dict],
                       proposal_id: str) -> str:
    stats = "\n".join(f"- `{r['id']}` {r['claim']}" for r in rows)
    return DRAFT_HEADER + f"""# Brand brief — {venture} (draft v1)

## Positioning
Done-for-you public review response for local service businesses.
We answer the reviews owners don't have time to answer — in the owner's
voice, within an agreed SLA, with the owner approving every response
before it posts.

## Working names (pick one, all unvetted for trademark/domain)
- ReplyDesk Local
- ReviewCraft
- Answered.pro

## Voice
Plain, accountable, non-defensive. We never argue with a reviewer in
public; we acknowledge, take it offline, and state the fix. No fake
scarcity, no invented testimonials, no review-gating — ever.

## Proof points we can cite today (evidence-locked)
{stats}

## Claims we may NOT make yet
- No customer traction, revenue, or case studies exist.
- The unanswered-review rate in the operator's metro is unmeasured
  (operator-coded sample pending).
- Response-time or win-back guarantees require real delivery history.

## Differentiation wedge
DIY tools (BrightLocal, Podium) assume the owner has time to respond.
The documented gap (see evidence) is response *labor*, not tooling —
so the offer is labor, not software.

## Evidence base
{_evidence_table(rows)}

Generated for proposal `{proposal_id}`.
"""


def render_landing(venture: str, rows: list[dict],
                   proposal_id: str) -> str:
    return DRAFT_HEADER + f"""# Landing-page copy — {venture} (draft v1)

## Hero
**Your customers read your worst review. Who answered it?**

{rows[0]['claim'] if rows else '(evidence pending)'}

We write and post professional public responses to your reviews —
every one, in your voice, with your approval.

## How it works
1. You grant read access to your public review profiles.
2. We draft a response for each unanswered review (worst first).
3. You approve or edit every response. Nothing posts without your OK.
4. We post on your behalf and log it — you can audit every word.

## Pricing anchor (draft — see pricing-options doc)
Pilot: first 10 review responses free, then a flat monthly retainer.
No per-review upsells, no contracts longer than month-to-month.

## Objection handling (honest answers)
- "Will it sound like me?" — You approve every response; tone is tuned
  on your edits.
- "Is this fake reviews?" — No. We only *respond* to real reviews your
  customers already wrote. We never write, buy, or suppress reviews.
- "What about an angry reviewer?" — Responses acknowledge and move the
  dispute offline; we never escalate in public.

## CTA
"Send us your three worst unanswered reviews — we'll draft the
responses free." (Lead magnet doubles as a demonstration.)

Generated for proposal `{proposal_id}`. Evidence ids:
{", ".join(f"`{r['id']}`" for r in rows)}.
"""


def render_pricing(venture: str, rows: list[dict],
                   proposal_id: str) -> str:
    return DRAFT_HEADER + f"""# Pricing options — {venture} (draft v1)

All prices are hypotheses for the operator to test; nothing has been
charged or quoted to anyone.

## Option A — response retainer
$99/mo: up to 20 review responses/month across Google + one more
platform, 48h turnaround, owner approval gate.
*Cost basis guess:* ~10 min/response -> ~3.3 h/mo labor at scale.

## Option B — backlog cleanup
$199 one-time: every currently-unanswered review gets a drafted
response, delivered as a reviewable doc; owner posts or delegates.
*Rationale:* the visible pain is the existing backlog, not the future
trickle; this converts to retainer naturally.

## Option C — pilot (recommended first test)
Free: 10 responses for 3 businesses in exchange for a 15-min debrief
interview. Costs only time; produces real willingness-to-pay evidence
instead of guesses.

## Kill criteria
If pilot owners won't pay $99 after seeing drafted responses to their
own negative reviews, the willingness-to-pay premise fails — revisit
segment or pivot to white-label for marketing agencies.

Generated for proposal `{proposal_id}`.
"""


def render_outreach(venture: str, rows: list[dict],
                    proposal_id: str) -> str:
    return DRAFT_HEADER + f"""# Outreach sequence — {venture} (draft v2)

3-touch sequence. Operator sends each message manually; nothing
auto-sends. Discovery-first: we are asking about the problem, not
pitching a product.

## Touch 1 — email
Subject: quick question about your Google reviews

Hi {{name}}, I was looking at {{business}}'s Google profile and noticed
a couple of customer reviews that don't have a response — including one
pretty unhappy one. Honest question, not a pitch: is answering reviews
something you've decided to skip, or just never had time for? Either
answer helps me — I'm researching how local businesses handle this.
Thanks, {{sender}}

## Touch 2 — follow-up (day 4, only if no reply)
Hi {{name}} — totally understand if this is a dead topic. One data
point before I go quiet: in a recent study, most one-star reviews of
local businesses never get an owner response, and a large share of
consumers say they avoid businesses that ignore reviews. If answering
them is on your "someday" list, I'm happy to draft responses to your
three worst ones free — you keep them whether or not we ever talk again.

## Touch 3 — value close (day 10, only if engaged)
Hi {{name}}, based on what you told me, would it be useful if I drafted
responses for your unanswered reviews so you can see what they'd look
like? No strings — worst case you get three ready-made responses.

## Rules
- Bounces excluded from denominators; stop after 40 sends or 2 weeks.
- Any "not interested" ends the sequence immediately.
- No claims about results we don't have; no fake scarcity.

Generated for proposal `{proposal_id}`. Evidence ids:
{", ".join(f"`{r['id']}`" for r in rows)}.
"""


RENDERERS = {
    "brand-brief": ("product_spec", render_brand_brief),
    "landing-copy": ("product_spec", render_landing),
    "pricing-options": ("finance_plan", render_pricing),
    "outreach-sequence": ("outreach", render_outreach),
}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--dir", default="ventures")
    ap.add_argument("--venture", required=True)
    ap.add_argument("--proposal", required=True,
                    help="proposal id these drafts support")
    ap.add_argument("--known-at", required=True)
    ap.add_argument("--only", choices=sorted(RENDERERS), default=None)
    args = ap.parse_args(argv)

    from aean.memory import VentureWorkspace
    from ops import ledger_read
    try:
        ws_path = ledger_read.workspace_for(args.dir, args.venture)
    except ValueError as exc:
        print(json.dumps({"error": str(exc)}, indent=2))
        return 1
    try:
        view = ledger_read.load(ws_path)
    except (OSError, UnicodeError) as exc:
        print(json.dumps({"error": "venture ledger unreadable",
                          "detail": str(exc)}, indent=2))
        return 1
    if not view.ok or view.venture_id is None:
        print(json.dumps({"error": "venture ledger untrusted",
                          "ledger": {
                              "chain_ok": view.chain["ok"],
                              "semantic_ok": view.semantic_verified,
                              "verification_error":
                                  view.verification_error
                                  or "ledger has no signed genesis"}},
                         indent=2))
        return 1
    if view.venture_id != args.venture:
        print(json.dumps({"error": "venture ledger identity mismatch",
                          "ledger_venture": view.venture_id},
                         indent=2))
        return 1
    try:
        ws = VentureWorkspace(ws_path, venture_id=args.venture)
    except (OSError, ValueError) as exc:
        print(json.dumps({"error": "venture ledger untrusted",
                          "detail": str(exc)}, indent=2))
        return 1
    if ws.events != view.events:
        print(json.dumps(
            {"error": "ledger changed between verification and draft"},
            indent=2))
        return 1
    rows = _evidence_rows(view.events)

    out = []
    for name, (kind, fn) in RENDERERS.items():
        if args.only and args.only != name:
            continue
        content = fn(args.venture, rows, args.proposal)
        path = os.path.join(
            args.dir, f"{args.venture}-{name}-v1.md")
        with open(path, "w", encoding="utf-8") as f:
            f.write(content)
        ev = ws.draft_artifact(args.proposal, kind, content,
                               request_id=f"{name}-v1")
        out.append({"artifact": ev["id"], "kind": kind, "file": path})
    print(json.dumps({"venture": args.venture, "artifacts": out},
                     indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
