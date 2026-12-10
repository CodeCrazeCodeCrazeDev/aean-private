# NEXT_ACTION — resumable state for the autonomous research loop

Updated 2026-12-10 (branch `devin/megaplan-v2`, head `432fafb`).
Registries of record: `AUTONOMOUS_RESEARCH_REGISTRY.md`,
`DAILY_RESEARCH_LOG.md`, `EXPERIMENT_MANIFEST.json`,
`RESEARCH_DECISION_LOG.jsonl`, `docs/awi/11_experimental_results.md`.

## Loop status

- **Mechanism-detection arc (`awi-mech-v6`–`v24`, 19 experiments):
  CLOSED.** Every named regime classifies correctly through
  `classify_delivery` (`awi/pipeline.py`): stationary, jitter,
  conditional, latent-lane, step/ramp drift, leaky — all pairwise
  compounds and the 3-way non-separated compound. Cross-ontology
  transfer is measured and bounded (`v23`/`v24`): channel-quality-
  gated; per-order attribution needs more completeness than
  per-month identity scoring; each ontology keeps its detector.
- **E1–E4 queue**: all `[MEASURED]`; canonical verdict NO-ADVANCE
  (rules+VoI is operating policy).
- **Neural line**: SUSPENDED (OUTCOME C governance); re-entry needs
  >=500 real decisions — operator-gated.
- **Gate-0**: exit criteria met at code level (verified 2026-12-10,
  79/79 boundary tests green).

## If you are a fresh agent resuming this loop

1. Read `OPERATOR_INBOX.md` top-to-bottom — the live frontier is
   there, not in this file.
2. `PYTHONPATH=. python scripts/program_status.py` for live gate
   states; `pending_items` in `data/kernel-beta.sqlite` for grants.
3. Do NOT reopen measured experiments. The manifest's `status`
   field is authoritative; `data/awi_mech_v*.json` are the raw
   artifacts.
4. Governance: predeclare in `RESEARCH_DECISION_LOG.jsonl` +
   `EXPERIMENT_MANIFEST.json` BEFORE results; commit predeclarations
   separately; `--smoke` then full run; **path-scoped `git commit --
   <files>`** (a parallel operator session keeps WIP staged);
   `data/*.json` is gitignored.
5. Env-seeding gotcha fixed at `3553124`: `WarehouseConfig(seed=None)`
   is unseeded — `collect_warehouse_records` seeds the env rng from
   the collection seed. Any new probe must go through that collector
   or replicate the seeding.

## Open flags

- `ops/kernel.py:1024` calls `authorize_commercial_offer` WITHOUT
  `actor=agent_id` (signature accepts it; `authorize_manual_trial`
  threads it) — merge-resolution asymmetry flagged in ADR-010
  known-risks; operator decides whether to restore attribution.
- `batch_tx`/`_tx_depth` is absent from this lineage — if it merges
  in later it needs its own re-pin review (ADR-010 covers only
  `620205b`).
- Constitution reconciled 2026-12-10 (`e40032e`): ADR-010 written,
  8 drifted pins reviewed + re-pinned, `validate_contract` valid.

## Operator-gated (no autonomous path — verified 2026-12-10)

| item | state |
|---|---|
| mail_poll | item #36 queued (7-day TTL); approve in cockpit for the Dec-11/12 window — transient-retry sends resolve there |
| reply_rate | CLOSED 0/25 falsification (result `132fa327828553a3`) |
| problem_confirm / pilot_optin / signup | n=0, mature Dec-22/31 only if a conversation happens |
| review-gap coding | operator desktop coding (their metro, their eyes); bridge verified `ok:true` dry-run |
| E-1 sibling reviews | 2 commands, unblocks 3 metrics |
| Gate-A intake | 46 operator facts, `/gate-a/intake` |
| reviewers | independent + Kenyan DP professional needed |
| venture economics | `record_operator_time.py` needs operator minutes |
| corpus re-review | `corpus_review_refresh.py --attest` after operator reads the file |

## Next autonomous candidates (if a fresh cycle finds them still open)

- Nothing named. Remaining ideas would be new predeclarations —
  candidates ranked by information value: (a) mechanism detection
  on a THIRD ontology (none exists in-repo — would need a new env,
  medium yield); (b) decision-value replication of the full
  classifier (v11 measured detection only), high yield but needs a
  decision task per mechanism class — `env/warehouse.py` decisions
  are compose-level only.
