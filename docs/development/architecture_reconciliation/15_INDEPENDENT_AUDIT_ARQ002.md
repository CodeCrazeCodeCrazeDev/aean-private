# Independent audit — ARQ-002 implementation (2026-12-03)

Reviewer caveat: same-agent audit; independence limited by construction.
Compensation: every material finding reproduced from artifacts/code, with
commands. Audited revisions: integration-v1 @ 92f0f20, pinned @ bd8c4f7.

## Confirmed defects (reproduced)

**D1 — HEADS continual-learning run methodologically INVALID [critical].**
data/phase7_HEADS.json: param hash constant (10c9fc17) across cycles 1-3
despite per-cycle training, no heads_trainable_params logged → proves the
run executed the PRE-FIX script whose collect_cycle_data never wrote
transitions (run_episode does not write core.buffer — defect found and
fixed in bd8c4f7 AFTER the chain launched). HEADS therefore trained on a
static buffer repeatedly — not continual learning. Reproduce:
`python -c "import json; d=json.load(open('data/phase7_HEADS.json'));
print([c['param_hash'] for c in d['cycles']], 'heads_trainable_params' in d)"`
Secondary signal (still real but confounded): shifted survival collapsed
to 0.0 by cycle 2-3, inD to 0.44 — training on stale data is destructive.
HEADS verdict: measurement INVALID, must re-run under fixed harness.

**D2 — rollback decision-equivalence never executed in practice.** All
four completed arms report only hash equality; the 10-state decision
probe exists only in the post-hoc fixed script. Contract execution gap.

**D3 — checkpoint deserialization weights_only=False** confirmed in all
harnesses (scripts/phase4_abcomparison.py, phase7_continual.py). Whole-
object pickle loading: code-execution surface if artifacts are ever
externally sourced. Mitigation today: self-produced + sha256 manifest.

**D4 — business-state semantic conflict confirmed** by inspection:
ops/business_state.py union contains megaplan "ownership service" AND
ucr section whose header still claims canonical status for projection
snapshots — contradicting docs/90 contract's derived-view-only rule.
State ownership NOT qualifiable until amended.

**D5 — cognitive_runtime integration absent**: integration-v1 still runs
the ucr runtime unmerged; no qualification re-execution has occurred.
Any integration qualification claim would currently be fabricated.

## Rejected findings (reviewed, not confirmed as defects)

- memory-veto null result: NOT a harness bug — veto logic inspection
  shows correct nearest-neighbor mechanics; veto genuinely never fires
  because neighbor mean-rewards rarely go negative in surviving episodes.
  Memory-only adaptation stands as a legitimate negative result.
- union resolution of canonical_ownership: verified conservative-safe
  direction (union of blockers — more declared, never fewer).

## Unresolved blockers

16-stage runner NOT_RUN; document-contract regression debt untouched;
weights_only migration; powered Phase-7 replication (n=9 probes noise-
dominated — FROZEN inD swings 1.00/0.56/0.89 across cycles at identical
parameters prove it); REPLAY arm still executing at audit time.

## Repository-reported vs independently reproduced

Repo-reported and audit-reproduced AGREE on: spine test counts (re-ran
store/consistency subset: pass), FROZEN hash stability, rollback hash
exactness. Audit-NEW findings: D1 (invalid HEADS), D2 (probe gap) —
both invisible in the implementation reports' framing.

## Verdicts per audit item

1 integration completeness: PARTIAL — spine yes, runtime no
2 ownership conflict: CONFIRMED OPEN (D4)
3 lifecycle fidelity: 12-stage qualified, 16-stage NOT_RUN
4 security/regression: classified accurately in 02B; D3 adds checkpoint item
5 phase7 collection: DEFECT confirmed+fixed post-hoc (D1)
6 provenance: latent hazard correctly characterized by implementer
7 trainable-param identity: contract-correct in fixed script only
8 checkpoint security: DEFECT open (D3)
9 replay-buffer correctness: unauditable until REPLAY completes
10 statistical baseline: ridge strength confirmed by implementer's data
11 leakage/sample: seed discipline sound; n=9 inadequate — confirmed
12 rollback: hash yes, decision-equivalence unexecuted (D2)

## FINAL VERDICT: NO_ADVANCE

No neural promotion, no state-ownership qualification, no integration
qualification. The integration spine work itself is sound and honestly
tested; the continual-learning evidence is invalid-pending-rerun.
Next eligible: re-run HEADS/REPLAY under fixed harness; cognitive_runtime
merge + requalification; W1/W2 contract amendment with independent review.
