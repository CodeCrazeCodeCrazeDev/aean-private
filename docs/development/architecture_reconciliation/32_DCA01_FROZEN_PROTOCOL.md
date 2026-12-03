# DCA-01 FROZEN PROTOCOL v1 (2026-12-04 — immutable; for independent
Codex review BEFORE any confirmation measurement)

contract-id: dca01-protocol-v1
source: devin/pinned-candidate-v1 at the commit introducing this file
checkpoint: audit/ens_core_6003_export_v1.pt sha256 6836a60b79a902a3...
(manifest audit/ens_core_6003_export_manifest_v1.json); original
pickle provenance sha256 4691373ac7a849cc92280bb0c1741345f7b81c58f4
aec121e64a8d7a482c0457 preserved; restricted loading only.

## Configuration (exact)
- planner: puct_plan selection="eligibility_v1", edge_semantics declared
  per experiment cell (deterministic unless sampling declared)
- decision contract: decide_eligible typed result; deferred/invalid
  never execute; fallback = rules (decision-independent by construction)
- substrate: tokens (historical default); continuous as separate cell
- history conditioning: as in decide() — reset month 0, execution
  actions only; recorded per episode
- action menu: env/trace.action_grid exactly (11 payloads, 9 types,
  BUY/KILL excluded — coverage bound declared)
- candidate eligibility: only successful-backup candidates selectable;
  canonical tie handling (action_idx, normalized params); permutation
  invariance required for resolved decisions; unresolved ties defer
- escalation: enforced by contract wrapper, original reason recorded

## Experiments and separation
diagnostic (cheap, first): transition sensitivity, coverage stats,
one-step vs tree comparison on stratified probes — mechanism only.
confirmation (second, only after Codex protocol acceptance):
- arms: rules / ridge-MPC / one-step exhaustive / corrected PUCT-8 /
  corrected PUCT-32 / coverage-first selective
- fresh paired environments: seed family 9600+ (unused anywhere before),
  paired axes, horizon 24, regimes in_dist + citizens64
- randomness: torch.manual_seed per episode derived from master seed
  960000 + arm_index*1000 + ep_index; planner draws recorded via
  edge_stats; training not involved anywhere in this protocol
- metrics: survival, return, regret vs oracle-diagnostic (labelled),
  downside min-cash, defer frequency, fallback frequency, unique
  candidates, forward calls, median/P95 latency, peak RAM

## Thresholds (frozen)
- primary effect: candidate must exceed the BEST baseline arm survival
  by >= 0.10 paired in at least one regime with non-inferiority
  (margin -0.05) in the other — at n justified by measured noise floor
- noise floor measured first: 5 repetitions of rules+reference neural on
  identical envs; variance decomposition env/planner reported
- any candidate with defer rate > 50% is not viable operationally
- resource ceiling: median latency <= 2s/decision, peak RAM <= 6 GB,
  total confirmation CPU <= 8h
- multiplicity: only the primary survival comparison is confirmatory;
  all else descriptive

## Termination
if no neural arm beats the stronger of rules/ridge: suspend neural
planning. if one-step matches PUCT: retain simpler. no capacity
increases. continual learning unaffected: remains suspended regardless.
