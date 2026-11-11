# Decisions log

| Date | Decision | Basis | Label |
|---|---|---|---|
| 2026-11-11 | Beta = deterministic operator ledger + rules/VoI + local-model draft assist, NOT a new foundation model | canonical-verdict-v1 NO-ADVANCE; local QA probes 0.20–0.25; owner brief model-scale gate (≥500 real decisions / ≥20 ventures) | [MEASURED]+[REPO] |
| 2026-11-11 | Cockpit = FastAPI+Jinja2 on 127.0.0.1, single-operator auth | already installed (0.133.1); zero new deps constraint | [MEASURED] |
| 2026-11-11 | First venture = `aean-beta` (AEAN as AI co-founder for solo online founders) | operator choice | [USER] |
| 2026-11-11 | External actions limited to research / Netlify publish / approved emails, each a discrete approval | operator choice | [USER] |
| 2026-11-11 | PII lives only in `data/private/` (gitignored); ledgers use aliases + sha256 | privacy design; `data/ventures/*.jsonl|*.md` are pushed to backup | [REPO] |
| 2026-11-11 | `*.json` under `data/ventures/` stays untracked (send-kit/targets contain scraped business contacts) | existing .gitignore only un-ignores `*.jsonl`/`*.md` | [REPO] |
