# 01 — Source vision audit (AWI)

Status: **partial / blocked component**. Date: 2026-11-08. Author: Devin.

## Evidence labels used here

`[MANDATE]` stated in the master mandate text · `[UNVERIFIED-SOURCE]`
attributed to the six research documents but not directly readable ·
`[REPO]` verified by reading this repository · `[MEASURED]` run in this
workspace · `[EST]` estimate · `[NOT RUN]` proposed.

## 1. Source document status

The mandate references six attached documents covering Parts I–XI:

| # | Claimed content | Path (operator-supplied) | Status |
|---|---|---|---|
| 1 | Part I — multimodal AI and world models | `/mnt/data/Pasted text(20261108-041333).txt` | INACCESSIBLE |
| 2 | Part II — adaptive world models | `/mnt/data/Pasted text (2)(20261108-041415).txt` | INACCESSIBLE |
| 3 | Part III — causal mechanism discovery | `/mnt/data/Pasted text (3)(1).txt` | INACCESSIBLE |
| 4 | Part IV — computational intelligence core (SLDE) | `/mnt/data/Pasted text (4)(2).txt` | INACCESSIBLE |
| 5 | Part V — ontology discovery | `/mnt/data/Pasted text (5).txt` | INACCESSIBLE |
| 6 | Parts VI–XI — complete AWI architecture | `/mnt/data/Pasted text (6).txt` | INACCESSIBLE |

`/mnt/data/` is the operator's ChatGPT sandbox filesystem. Verified absent
on this machine 2026-11-08 (`ls /mnt/data`, `C:\mnt\data`, `wsl` — WSL not
installed). Drop location for the files: `docs/awi/research/`
(see `research/README.md`). **Every claim below attributed to the source
documents is reconstructed from the mandate's own summary and must be
re-audited when the files arrive.**

## 2. Reconciled component inventory (from mandate text)

The mandate (§§1–22) is internally a compressed spec of the six documents.
Component inventory after deduplication:

| ID | Component | Mandate § | Status vs. aean repo |
|---|---|---|---|
| C1 | Heterogeneous observation intake (images/video/audio/text/numeric/spatial/events/actions) | §10 | numeric+events only `[REPO]` |
| C2 | Hidden-state estimation (belief state) | §4, §12 | `obs_state` + uncertainty head `[REPO]` |
| C3 | Action-conditioned transition model | §4 | `wm_step`, `with_action` `[REPO]` |
| C4 | Multi-future simulation / branching | §2(6) | `worldsim`, `sandbox` `[REPO]` |
| C5 | Structured latent slots (entity/relation/temporal) | §4 | partially: `worldstate.py` hierarchical state; no slot attention `[REPO]` |
| C6 | Candidate mechanisms / causal proposals | §5, §6 | `causal.py`, `causal_discover.py` `[REPO]` |
| C7 | Model registry with typed contracts | §5 | absent as such; `eval/track.py` pins checkpoints `[REPO]` |
| C8 | Model lifecycle RETRIEVE→COMPOSE→SPECIALIZE→PROPOSE→TEST→PROMOTE/REJECT | §5 | **the Phase-1 experiment implements a minimal version** `[MEASURED]` |
| C9 | Hypothesis–Experiment–Evidence engine | §6 | `ops/hypotheses.py`, venture workspace; not mechanism-level `[REPO]` |
| C10 | Ontology / variable discovery | §7 | absent (this experiment probes one instance) |
| C11 | Epistemic & Computational Resource Allocator | §8 | absent (`active.py` ranks probes by EIG — related) `[REPO]` |
| C12 | Continual-learning levels 1–5 | §9 | `adapter.py` low-rank adapters + eval_track promotions `[REPO]` |
| C13 | Uncertainty estimation / defer | §2(16), §16 | `ensemble.py`, `ResidualCusum`, ranker_defer `[REPO]` |
| C14 | Evidence store (append-only, provenance) | §9, §17 | `ops/kernel.py` hash chain, venture JSONL `[REPO]` |
| C15 | Planning under uncertainty | §2(12) | `puct_plan`, `mcts_plan`, rules `[REPO]` |
| C16 | Explicit ops BIND/UPDATE/PROPAGATE/BRANCH/COMPARE/RESTRUCTURE | §4 | mandate says "investigate", do NOT pre-commit |

## 3. Overlaps, inconsistencies, disputed assumptions

Overlaps across the six-doc summary `[UNVERIFIED-SOURCE]`:

- "World model as object" appears in Parts II, IV (SLDE) and VI–XI under
  different names. Reconciled position: **one** model-lifecycle concept
  (C8); SLDE is a candidate substrate, not a second system.
- "Unified computational core" vs. "library of mechanisms": the mandate is
  ambiguous whether mechanisms are neural modules, typed equations, or
  both. Conservative resolution: typed mechanisms first (finite grammar),
  neural composition only if the grammar wins (mandate §5 forbids
  unrestricted construction anyway).
- BIND/UPDATE/PROPAGATE/BRANCH/COMPARE/RESTRUCTURE ops (C16): the mandate
  itself says "Reject explicit operator routing if it creates unnecessary
  complexity without measurable gains." Treated as an open hypothesis
  (H-OPS in doc 02), not a component.

Disputed assumptions extracted `[MANDATE]`:

- A1: "a shared computational intelligence core" is needed for
  cross-environment transfer. Untested; Architecture A/B/C bakeoff (§3)
  exists to test it.
- A2: structured latent slots improve on flat recurrent state. E1 tests.
- A3: the system can "detect an omitted state variable." The repo already
  measured that *unmarked spec-parameter shifts* leave no observable
  footprint under a deployed compensating policy (shift-stat-v1,
  `[MEASURED]`) — detection is NOT generally possible. The Phase-1
  experiment uses a mechanism that *does* leave a fingerprint
  (accounting-conservation residual), which is the weaker, testable
  version of A3.
- A4: "multimodal" is deferred per §10 — numeric/events first. Consistent
  with repo state.
- A5: resource allocation can be learned to beat a deterministic
  controller. §8 itself mandates starting deterministic.

## 4. Terminology reconciliation

| Mandate term | Repo term / decision |
|---|---|
| Adaptive World Intelligence (AWI) | project name; implementation in `awi/` |
| ACWIA | historical alias of AWI `[MANDATE]` — not a separate model |
| SLDE (Structured Latent Dynamics Engine) | candidate transition substrate inside Architecture C |
| world model contract | `awi.contract.ModelContract` (typed dict) |
| mechanism | typed parameteric transition component, e.g. `SettlementDelay(d)` |
| constructor | `awi.constructor.ModelConstructor` |
| evidence basis labels | reuse repo labels: observed/inferred/simulated/proxy/missing |

## 5. What this audit deliberately did NOT do

- Did not treat any vision claim as established. The six documents remain
  unaudited at line level; when they arrive, re-run this inventory against
  actual text and diff the component list.
- Did not adopt ACWIA/SLDE as additional models (per mandate §1).
- Did not accept the ~10M-parameter prototype table as a requirement;
  Phase-1 uses far smaller closed-form models because the repo's own
  measurements show closed-form ridge beats the neural WM on 18/19 fields
  `[MEASURED]`.
