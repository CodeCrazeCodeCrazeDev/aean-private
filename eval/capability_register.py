"""The 100-item capability checklist as a machine-checkable register.

Each entry: id, name, status (implemented/partial/missing), where it
lives, and a probe note. Status is asserted, not assumed — the test
suite exercises the probes. The register exists so 'we have X' can
be checked, not claimed.

Statuses: 'yes' = implemented + tested; 'partial' = exists but not
complete; 'no' = absent; 'gated' = deliberately deferred (hardware,
authorization, real data).
"""

REGISTER = [
    # ---- understanding inputs ----
    ("u1", "unknown vs observed zero", "yes", "ops/fact_extractor"),
    ("u2", "currency-aware parsing", "yes", "ops/fact_extractor"),
    ("u3", "period-aware quantities", "yes", "ops/fact_extractor"),
    ("u4", "correction tracking", "yes", "ops/fact_extractor.supersede"),
    ("u5", "ambiguity -> focused question", "partial", "cases ask abstain/defer not a question"),
    ("u6", "date resolution 'last Friday'", "no", "needs a real date resolver"),
    ("u7", "entity matching", "partial", "speaker field only — no NER"),
    ("u8", "table understanding", "no", "prose-only extractor"),
    ("u9", "multilingual eval", "no", "English-only fixtures"),
    ("u10", "input confidence flag", "yes", "explicit_unknown field"),
    # ---- evidence & research ----
    ("e11", "claim-level evidence links", "partial", "link_evidence is human-step by design"),
    ("e12", "original-source tracing", "partial", "syndication flags, not chains"),
    ("e13", "source independence", "yes", "near-dup syndication dedup"),
    ("e14", "counterevidence search", "yes", "counterevidence query class"),
    ("e15", "failed-search records", "yes", "logged failures are data"),
    ("e16", "evidence-support verification", "partial", "verifier exists, not auto-linked"),
    ("e17", "evidence freshness rules", "yes", "stale_sources + expire field"),
    ("e18", "coverage maps", "partial", "limitations listed, not a map"),
    ("e19", "research stopping rules", "partial", "contract caps exist"),
    ("e20", "reproducible research records", "yes", "queries+dates+snapshots logged"),
    # ---- memory & knowledge ----
    ("m21", "separate memory categories", "yes", "epistemic classes"),
    ("m22", "dependency maps", "partial", "evidence_ids link, not a graph"),
    ("m23", "correction propagation", "yes", "premise staleness + reopen"),
    ("m24", "deletion propagation", "partial", "supersede marks, not purge"),
    ("m25", "access-preserving summaries", "yes", "ACCESS ceiling enforced"),
    ("m26", "historical reconstruction", "partial", "checkpoints diff, not full replay"),
    ("m27", "contradiction storage", "yes", "contradiction questions + pairs"),
    ("m28", "consolidation checks", "partial", "stale marking, not fidelity"),
    ("m29", "retrieval relevance eval", "yes", "retrieve scored + tests"),
    ("m30", "memory usefulness tracking", "yes", "deprecate/failure boost"),
    # ---- reasoning & uncertainty ----
    ("r31", "competing explanations", "yes", "hypothesis board"),
    ("r32", "'none fits' option", "yes", "H0 no-adequate-explanation"),
    ("r33", "explicit mechanisms", "partial", "causal proposals not mechanism text"),
    ("r34", "falsifiable predictions", "yes", "preregistered falsifiers"),
    ("r35", "assumption registers", "yes", "adapter contract assumptions[]"),
    ("r36", "sensitivity analysis", "partial", "uncertainty fields not ranking"),
    ("r37", "counterfactual reasoning", "yes", "sandbox futures + worldstate.intervene"),
    ("r38", "calibrated confidence", "yes", "tier3 + uncertainty regime check"),
    ("r39", "selective abstention", "yes", "abstain + defer gates"),
    ("r40", "reasoning-effort selection", "yes", "effort_sweep measures gain"),
    # ---- neural model design ----
    ("n41", "versioned architecture profiles", "yes", "compact preset + saved cfgs"),
    ("n42", "tokenizer coverage", "partial", "BPE exists, coverage unmeasured"),
    ("n43", "structured numerical inputs", "yes", "typed state encoder"),
    ("n44", "document structure inputs", "partial", "media tokens, not section heads"),
    ("n45", "measured attention configs", "yes", "KDA=recurrent 1e-4, attn_res differs"),
    ("n46", "expert utilization monitoring", "yes", "qb bias + utilization test"),
    ("n47", "expert specialization eval", "partial", "utilization yes, specialization no"),
    ("n48", "prediction-head calibration", "yes", "uncertainty regime separation"),
    ("n49", "vision alignment eval", "partial", "signal yes, understanding no"),
    ("n50", "context degradation measure", "partial", "windowed only, not measured"),
    # ---- training (deferred) ----
    ("t51", "dataset provenance", "partial", "records exist for env data"),
    ("t52", "training dedup", "no", ""),
    ("t53", "eval contamination screening", "yes", "dev/heldout frozen at creation"),
    ("t54", "difficulty curricula", "partial", "failure-dominant episodes"),
    ("t55", "realistic tool-failure examples", "yes", "PerturbedRegistry"),
    ("t56", "abstention examples", "yes", "abstain labeled cases"),
    ("t57", "correction-following examples", "yes", "staleness/correction cases"),
    ("t58", "selective teacher distillation", "no", "no teacher chosen"),
    ("t59", "regression-aware adaptation", "yes", "falsifier demotion machinery"),
    ("t60", "reproducible training records", "yes", "seeds+cfg+ckpt history"),
    # ---- entrepreneurial decisions ----
    ("d61", "pain-frequency estimation", "yes", "pain gate freq field"),
    ("d62", "buying-behaviour vs compliments", "yes", "commitment vs praise categories"),
    ("d63", "owner-capacity checks", "yes", "capacity case + field"),
    ("d64", "opportunity-cost comparison", "partial", "alternatives field, not costed"),
    ("d65", "customer segmentation", "partial", "segment field, not tested split"),
    ("d66", "delivery feasibility checks", "partial", "manual flag, not verified"),
    ("d67", "cash-timing analysis", "partial", "cash field, no timing curve"),
    ("d68", "joint adverse scenarios", "partial", "mixed env exists"),
    ("d69", "delayed-outcome reviews", "yes", "record_outcomes + reopen"),
    ("d70", "evidence-based kill/pivot rules", "yes", "burn + sunk-cost + kill gates"),
    # ---- experiments & evaluation ----
    ("v71", "mandatory final-outcome verify", "yes", "final_state_ok mandatory"),
    ("v72", "20 complete eval tasks", "partial", "8 synthetic cases, need 20 authored"),
    ("v73", "matched rules baseline", "yes", "RulesAdapter + bakeoff"),
    ("v74", "matched human comparison", "no", "no human baseline data"),
    ("v75", "human review-time measure", "yes", "estimated field (honest: est)"),
    ("v76", "appropriate-abstention scoring", "yes", "abstain correctness measured"),
    ("v77", "unsupported-claim severity", "partial", "counts, not severity"),
    ("v78", "repeated-seed evaluation", "yes", "seeds + CI95 everywhere"),
    ("v79", "failure categorization", "partial", "statuses exist, not taxonomy"),
    ("v80", "predeclared acceptance criteria", "yes", "frozen labels/protocols"),
    # ---- execution & reliability ----
    ("x81", "authority-independent execution", "yes", "kernel gates, model can't grant"),
    ("x82", "venture isolation", "yes", "venture-scoped memory+tasks"),
    ("x83", "consent revalidation", "yes", "expired consent checked at action"),
    ("x84", "pre-action budget reservations", "yes", "BEGIN IMMEDIATE reservation"),
    ("x85", "idempotent actions", "yes", "idempotency_key + receipts"),
    ("x86", "cancellation propagation", "partial", "stalls fail, queued work stops"),
    ("x87", "interruption-restart tests", "yes", "reconcile + persistent env"),
    ("x88", "uncertain-action reconciliation", "yes", "interrupted receipts flagged"),
    ("x89", "validated tool I/O", "yes", "schema + malformed-call guard"),
    ("x90", "controlled change rollback", "partial", "supersede, not version rollback"),
    # ---- efficiency & operator experience ----
    ("o91", "task resource accounting", "yes", "receipts cost+time+scope"),
    ("o92", "bounded parallel work", "partial", "hive exists, no measured need"),
    ("o93", "source-overlap detection", "partial", "syndication not cross-worker"),
    ("o94", "safe cache invalidation", "partial", "staleness, not key-eviction"),
    ("o95", "measured low-precision inference", "yes", "timing measured, gated"),
    ("o96", "checkpoint compatibility", "yes", "saved cfg + strict/loose loads"),
    ("o97", "decision review cards", "yes", "operator-friendly report fields"),
    ("o98", "actionable failure messages", "yes", "named trigger + status fields"),
    ("o99", "capability boundaries", "yes", "this register + capability notes"),
    ("o100", "end-to-end audit replay", "yes", "hash-chained ledger replay"),
]

def status_report() -> dict:
    from collections import Counter
    counts = Counter(st for _, _, st, _ in REGISTER)
    by_status = {s: [n for i, n, st, loc in REGISTER
                     if st == s] for s in counts}
    return {"total": len(REGISTER), "counts": dict(counts),
            "by_status": by_status,
            "coverage": round(counts.get("yes", 0) / len(REGISTER), 3)}
