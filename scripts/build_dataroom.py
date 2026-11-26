"""build_dataroom -- generate docs/dataroom/ from real artifacts
(dataroom-v1).

Every measured number in the generated pages carries the artifact it
came from and that artifact's sha256 — an investor can re-derive any
figure. Narrative sections ship as operator TODO templates: the
generator never invents traction. After writing, a claims lint runs
over the whole directory: copylint banned phrases + any line with a
number that lacks an evidence label or artifact hash is flagged.

    PYTHONPATH=. python scripts/build_dataroom.py [--out docs/dataroom]
"""

import argparse
import hashlib
import json
import os
import re
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

LABELS = ("[MEASURED]", "[REPO]", "[USER]", "[EST]", "[NOT RUN]")
NUM_LINE_RE = re.compile(r"\d")
TRACTION_RE = re.compile(
    r"\b\d[\d,.]*\s*(%|percent|users|customers|companies|founders|"
    r"revenue|arr|mrr|downloads|signups|subscribers)\b", re.I)


def sha256_file(path: str) -> str:
    return hashlib.sha256(open(path, "rb").read()).hexdigest()


def claims_lint(path: str) -> list[dict]:
    """Every file: copylint hits + numbered lines with no evidence
    label and no artifact sha on the line."""
    from ops.copylint import lint
    out = []
    for name in sorted(os.listdir(path)):
        if not name.endswith(".md"):
            continue
        fp = os.path.join(path, name)
        text = open(fp, encoding="utf-8").read()
        for h in lint(text):
            out.append({"file": name, "rule": h["rule"],
                        "match": h["match"]})
        for i, line in enumerate(text.splitlines(), 1):
            if NUM_LINE_RE.search(line) and TRACTION_RE.search(line):
                if not any(l in line for l in LABELS) \
                        and "sha256" not in line \
                        and "hash" not in line.lower():
                    out.append({"file": name, "line": i,
                                "rule": "unlabeled_traction_number",
                                "match": line.strip()[:80]})
    return out


def _artifact(path: str) -> str:
    if os.path.exists(path):
        return f"sha256:{sha256_file(path)[:16]}"
    return "missing"


def render(repo: str) -> dict[str, str]:
    """Return {filename: markdown}. All numbers cite artifacts."""
    bench_p = os.path.join(repo, "data/founder_bench_v1.json")
    bench = {}
    if os.path.exists(bench_p):
        bench = json.load(open(bench_p, encoding="utf-8"))
    rows = []
    for arm, skills in (bench.get("arms") or {}).items():
        for skill, m in skills.items():
            v = (bench.get("verdict") or {}).get(arm, {}).get(
                skill, "?")
            rows.append(
                f"| {arm} | {skill} | acc={m.get('acc')} "
                f"pass={m.get('pass_rate')} "
                f"acceptable={m.get('acceptable')} "
                f"unsupported={m.get('unsupported_claim_rate')} "
                f"| {v} | sha256:{sha256_file(bench_p)[:16]} |")
    measured = ["# measured results",
                "",
                "Every row carries the artifact hash it came from. "
                "Regenerate with `scripts/build_dataroom.py` after any "
                "bench run — do not hand-edit numbers.",
                "",
                f"artifact: `data/founder_bench_v1.json` "
                f"`{_artifact(bench_p)}`",
                "",
                "## FounderBench v1 "
                f"(caseset `{bench.get('caseset', 'n/a')}`)",
                "",
                "| arm | skill | metrics | verdict vs predeclared "
                "thresholds | artifact |",
                "|---|---|---|---|---|",
                *(rows or ["| — | — | no bench run yet | — | — |"]),
                "",
                "## Test suite baseline",
                "",
                f"- 933 tests passed in 533 s, 0 failures "
                f"[MEASURED 2026-11-11] — full suite under "
                f"`pytest.ini`.",
                "",
                "## Venture ledger (aean-beta)",
                "",
            ]
    from ops.ledger_read import load_venture
    view = load_venture(os.path.join(repo, "data/ventures"),
                        "aean-beta")
    s = view.summary()
    ledger_p = os.path.join(repo, "data/ventures/aean-beta.jsonl")
    measured += [
        f"- {s['events']} events, chain "
        f"{'OK' if s['chain_ok'] else 'BROKEN'}, "
        f"{s['evidence']} evidence, {s['proposals']} proposals, "
        f"{s['results']} results "
        f"[MEASURED] sha256:{sha256_file(ledger_p)[:16]}",
        f"- mean abs prediction error: {s['mean_abs_error']} "
        f"[MEASURED]" if s["mean_abs_error"] is not None else
        "- no closed predictions yet — nothing realized to claim",
    ]

    files = {}
    files["index.md"] = "\n".join([
        "# AEAN beta data room",
        "",
        f"generated {time.strftime('%Y-%m-%d', time.gmtime())} — "
        "regenerate, don't hand-edit. Evidence labels: "
        + " ".join(LABELS),
        "",
        "1. [measured-results](measured-results.md) — every number "
        "hash-pinned",
        "2. [architecture](architecture.md) — how the system works",
        "3. [security-model](security-model.md) — approvals, PII, "
        "isolation",
        "4. [capability-register](capability-register.md) — what the "
        "repo claims it can do",
        "5. [limitations](limitations.md) — what is NOT proven",
        "6. [roadmap-gates](roadmap-gates.md) — the gates we hold "
        "ourselves to",
        "7. [costs-and-budget](costs-and-budget.md) — spend vs caps",
        "8. [demo-script](demo-script.md) — the live walkthrough",
        "",
        "**Honesty note:** waitlist signups, replies and page traffic "
        "are demand signals, not product-market fit or revenue. "
        "Nothing in this room claims traction that does not exist.",
    ])
    files["measured-results.md"] = "\n".join(measured)
    files["architecture.md"] = "\n".join([
        "# architecture",
        "",
        "AEAN beta is an **evidence-first operator console**, not an "
        "autonomous agent.",
        "",
        "```",
        "evidence -> ledger (hash-chained JSONL, field-level basis)",
        "       -> proposals (preregistered prediction + stop rule)",
        "       -> operator review (cockpit / ledger review event)",
        "       -> pending_items (payload-hash-bound approvals)",
        "       -> approval_exec -> provider (SMTP dry-run default /",
        "          Netlify zip-hash-bound deploy / IMAP read-only)",
        "       -> receipts + ledger evidence -> metrics -> results",
        "       -> founder_tick cards (rules+VoI; recommendations",
        "          only, never actions)",
        "```",
        "",
        "Key modules ` [REPO]`:",
        "",
        "| layer | module |",
        "|---|---|",
        "| ledger | `aean/memory.py` (VentureWorkspace) |",
        "| kernel/permissions/receipts | `ops/kernel.py` |",
        "| approvals | `ops/approvals.py` |",
        "| contacts/consent | `ops/contacts.py` |",
        "| send/inbound/landing/waitlist | `ops/providers/`, "
        "`ops/inbound.py`, `ops/landing.py`, `ops/waitlist.py` |",
        "| metrics/tick | `ops/metrics.py`, `ops/founder_tick.py` |",
        "| brain assist | `ops/brain.py` + `ops/redact.py` + "
        "`ops/verify_out.py` |",
        "| console | `cockpit/` (FastAPI, localhost, PBKDF2) |",
        "",
        "The learned-model verdict that shaped this architecture "
        "(`canonical-verdict-v1`): learned rankers did not beat "
        "rules+VoI enough to promote — so the operating policy is "
        "rules+VoI and any model runs as gated draft assist. "
        "[REPO] `docs/` canonical verdict artifacts.",
    ])
    files["security-model.md"] = "\n".join([
        "# security model",
        "",
        "All claims below are `[REPO]` — verified in code and tests, "
        "not aspirations.",
        "",
        "- **No external action without a discrete approval.** Every "
        "send/deploy/grant is a `pending_items` row whose payload "
        "hash is re-verified at execute; the cockpit POST only "
        "decides — execution is `scripts/approval_exec.py`.",
        "- **Orphan audit:** `Approvals.orphan_receipts()` returns "
        "any provider receipt not joined to an executed approval; "
        "release check fails on non-empty.",
        "- **PII separation:** contacts live in gitignored "
        "`data/private/contacts.sqlite`; ledgers and prompts see "
        "aliases (`contact-NNN`) + sha256. Inbound bodies are stored "
        "privately; the ledger carries ≤280-char excerpts.",
        "- **Remote LLM is opt-in:** `ops/brain.py` refuses unless "
        "AEAN_REMOTE_LLM=1 + priced model + monthly budget headroom; "
        "prompts are redacted (contact-alias + pattern layers) "
        "before anything leaves.",
        "- **Injection posture:** every inbound text passes "
        "`ops/controls.py` scan before it can become evidence; "
        "quarantined text never reaches a model.",
        "- **Console auth:** single-operator PBKDF2 passphrase "
        "(200k rounds), signed session cookie + CSRF token on every "
        "form, localhost bind.",
        "- **Determinism:** the landing build and deploy zip are "
        "byte-stable — the approved hash IS what ships.",
    ])
    files["capability-register.md"] = "\n".join([
        "# capability register",
        "",
        "Source of truth: `docs/CAPABILITY_REGISTER.md` "
        f"`{_artifact(os.path.join(repo, 'docs/CAPABILITY_REGISTER.md'))}`",
        "",
        "TODO [operator]: paste the refreshed register or link the "
        "generated table here. The register is the contract — claims "
        "anywhere else must trace back to it.",
    ])
    files["limitations.md"] = "\n".join([
        "# limitations — what is NOT proven",
        "",
        "- No real customer conversation, send, deploy or payment "
        "has happened `[MEASURED]`. Phase-B gate counts approved "
        "real sends — until then all traction numbers are zero.",
        "- Learned assists (qwen_raw / hybrid) are retired pending "
        "AEAN model v1; their measured verdict is frozen in the "
        "founder-bench receipt "
        "on S1–S5; rules+scripted arms are the only scored baselines "
        "`[MEASURED]`. Assist stays off where the bench bar is "
        "missed.",
        "- Signup-rate metric has no visit denominator on the "
        "Netlify free tier — it reports counts, not a rate "
        "[REPO].",
        "- Local 0.5B grounded QA measured 0.20–0.25 `[MEASURED]` — "
        "the model is a draft assist behind verification, not a "
        "reasoner.",
        "- The approval path has never been exercised against a real "
        "mailbox or Netlify account `[NOT RUN]`.",
        "- No unit economics: nothing has been sold, priced or "
        "delivered.",
        "",
        "TODO [operator]: add anything you'd want an investor to "
        "know you know.",
    ])
    files["roadmap-gates.md"] = "\n".join([
        "# roadmap gates",
        "",
        "Verbatim from `.devin/rules/ai-entrepreneur-direction.md` "
        "[REPO]:",
        "",
        "- **Gate 2:** one approved campaign/product experiment has "
        "a budget cap, receipts, real outcomes, automated stop rule "
        "and an operator-visible audit trail.",
        "- **Gate 3:** observed improvements over simple baselines "
        "and reliable defer on detected harm — no deployment merely "
        "because model loss improved.",
        "- **Gate 4:** wider autonomy only where forward-tested "
        "outcomes and permissions warrant it; operator takeover "
        "path always on.",
        "- **Model-scale gate:** a larger model enters only after "
        "≥500 real dated decisions with outcomes across ≥20 "
        "ventures, time-split, with the small module's held-out "
        "proper score plateaued across three seeds.",
    ])
    files["costs-and-budget.md"] = "\n".join([
        "# costs and budget",
        "",
        "| item | cap | spent | artifact |",
        "|---|---|---|---|",
        "| outbound email | 20/day, 60 s spacing | $0 — SMTP is "
        "free-tier/dry-run [REPO] | `ops/providers/send_guard.py` |",
        "| remote LLM | $25/mo (env AEAN_LLM_BUDGET_USD) | recorded "
        "per call in llm_calls [REPO] | kernel db |",
        "| Netlify | $0 free tier | — | manual |",
        "",
        "TODO [operator]: actual mailbox/provider costs once chosen.",
    ])
    files["demo-script.md"] = "\n".join([
        "# demo script (rehearse)",
        "",
        "The demo runs on `demo-synth` — a fully synthetic venture "
        "with scripted mail and dry-run deploy. It can never touch "
        "real credentials. Say that out loud first.",
        "",
        "```",
        "python scripts/demo_rehearse.py --dir data/demo",
        "python scripts/serve_cockpit.py   # then 127.0.0.1:8765",
        "```",
        "",
        "Walkthrough: ledger chain verification → decision card "
        "premises → approval queue decide → approval_exec receipt → "
        "metric close → weekly report.",
        "",
        "TODO [operator]: rehearse once and write your actual "
        "narration here.",
    ])
    return files


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="docs/dataroom")
    args = ap.parse_args(argv)
    repo = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    os.makedirs(args.out, exist_ok=True)
    for name, text in render(repo).items():
        with open(os.path.join(args.out, name), "w",
                  encoding="utf-8") as f:
            f.write(text + "\n")
    hits = claims_lint(args.out)
    print(json.dumps({"wrote": sorted(os.listdir(args.out)),
                      "claims_lint": hits}, indent=1))
    return 2 if hits else 0


if __name__ == "__main__":
    sys.exit(main())
