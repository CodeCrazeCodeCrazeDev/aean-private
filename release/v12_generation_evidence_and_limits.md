# V1.2/V1.3 generation intelligence — evidence package and honest limitations [2026-12-05]

Status: implementation-verified. Independent verification NOT yet performed — this
document is the review package for it. Nothing here claims generation quality beyond
what is measured.

## What was built

1. `ops/objective_pipeline.py` — transforms a natural-language entrepreneurial
   objective into ten structured artifacts (problem frame, research questions,
   evidence requirements, falsifiable hypotheses, economic assumptions, competing
   alternatives, financial assessment, experiment drafts, risk-adjusted
   recommendation, operator approval request).
2. Cognitive-runtime integration — `generate_alternatives` generates candidates from
   the objective when the operator supplies none (`generate_candidates`); provenance
   receipted per-stage; replay-equivalent; frozen operator-candidate path unchanged.
3. Operator-surface integration — `venture_cycle.py objective` and
   `propose-generated` connect generation to the hash-chained founder loop with
   falsifiability and approval discipline intact.

## Measured evidence [MEASURED synthetic-local]

- `tests/test_objective_pipeline.py` 10/10: artifact completeness, falsifier presence,
  provenance honesty (nothing labelled observed), abstention correctness, runtime
  integration with replay equivalence, backward compatibility, fail-closed rejection.
- `tests/test_objective_workflow_cli.py` 2/2: full operator workflow
  objective → analysis → evidence → generated proposal → human approval → outcome →
  report, with generation provenance persisted in the ledger.
- Regression: frozen 20/20 lifecycle scenarios requalified; ucr16 contract 20/20;
  34/34 runtime-adjacent tests; 15/15 workflow tests — all after the changes.

## What the evidence proves — and what it does not

**Proven at implementation level**: AEAN now *generates* hypotheses, research
questions, alternatives and experiment structure from natural-language input rather
than merely processing operator-supplied candidates. The generation is receipted,
provenance-honest, falsifiability-disciplined, and abstains correctly on insufficient
input. The operator cannot be bypassed: approvals remain human, external actions zero.

**NOT proven** — the honest limitations independent review must weigh:

1. **Extraction is a deterministic lexicon baseline, not language understanding.**
   Sector/segment extraction matches a small keyword list. Paraphrased or unusual
   objectives degrade gracefully to 'unknown' (which correctly generates research
   questions rather than confabulation) — but the pipeline does not *understand* the
   objective in any deep sense. The semantic-provider upgrade (V1.1, blocked on
   operator authorization) is the path to genuine comprehension.
2. **Hypotheses are template instantiations, not novel insights.** The three
   hypothesis templates (pain frequency, competitive gap, measurable validation
   signal) are the correct *class* of hypotheses for early validation, but the
   pipeline cannot originate venture-specific causal mechanisms. 'Usefulness' in the
   strong sense — hypotheses a competent founder would not already have considered —
   is unmeasured and honestly unlikely at this fidelity.
3. **Numeric estimates are unvalidated priors.** Lever-space cost/risk/progress
   estimates are fixed template values labelled `basis=assumed`. They encode
   reasonable relative ordering (investigate before act, defer always available) but
   carry no calibration evidence. Phase-5 controlled economic learning is the
   mechanism for replacing them with calibrated values — blocked on genuine outcomes.
4. **The lever space is small and fixed.** Five lever templates cover the early
   validation decision adequately but do not represent the true strategy space of any
   specific venture. Expansion should follow evidence of inadequacy, not speculation.
5. **Generation quality evaluation is structural, not outcome-based.** Tests verify
   falsifiers exist, provenance is honest, abstention is correct, and the lifecycle
   completes — not that following the recommendations produces better real outcomes.
   That evidence class requires Gate-A real-world validation and cannot be fabricated.

## Recommended independent-review questions for Codex

1. Is the compression of generation provenance into the generate_alternatives receipt
   sufficient for audit, or should generated candidates carry per-candidate lineage
   into the evaluate/challenge stages?
2. Is deterministic-template generation an acceptable V1.2 operating mode given the
   semantic-provider blocker, or does it constitute a capability claim risk even with
   honest labelling?
3. Does the abstention boundary (objective <20 chars / unknown sector+segment) match
   the intended operator experience, or should partial extraction abstain more often?
