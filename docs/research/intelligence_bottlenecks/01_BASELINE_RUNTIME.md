# IBR-1 Phase 1 — baseline runtime reconstruction

Evidence labels: `[MEASURED]` run in this workspace · `[REPO]` verified by reading code · `[NOT RUN]` proposed only.

Source commits: branch `devin/mdp-implementation-ucr`, UCR implementation `20565dd`, AST/matrix `34c738d`, regression baseline `d18aa23`.

## 0. The central structural fact

AEAN contains **two disjoint decision planes** that share almost no cognitive machinery:

| | Plane 1 — operator workflow control plane | Plane 2 — synthetic economic decision core |
|---|---|---|
| Entry point | `ops/cognitive_runtime.py` (protocol `ucr-1`) | `eval/baselines.py` policies over `env/economy.py` |
| What it does | Validates, gates, records, and attributes decisions whose *content* arrives from outside | Actually *computes* economic action choices (rules, search, learned heads) in a simulated economy |
| Decision influence | utility numbers arrive **declared on input candidates** | utility estimated by rollout/search/heuristic inside the plane |
| Qualification | QUALIFIED synthetic-local (UCR 20/20) [MEASURED] | measured in bakeoffs E1–E4; never qualified as a decision product |
| Real-world coupling | operator review is the only real-world input | none — purely synthetic |

**No path exists by which the plane-2 cognitive machinery (world model, search, ranker heads, VoI) produces a candidate or a utility estimate inside the plane-1 lifecycle.** Conversely the plane-1 gates (evidence, authorization, tenancy) do not protect the plane-2 evaluation pipeline because that pipeline executes nothing real. The integration hypothesis H11 is therefore not a subtle defect — it is the dominant structural fact of the baseline. `[REPO]`

## 1. Execution graph trace — plane 1 (UCR lifecycle)

Stage-by-stage trace of `UnifiedCognitiveRuntime.run()` with the influence verdict for each component: does the component's output alter which candidate is selected or whether it proceeds?

| # | Stage | Implementation | Connected | Influences selection | Evidence |
|---|---|---|---|---|---|
| 1 | observe | `VentureWorkspace` evidence read | yes | **No** — evidence feeds grounding, not scoring | `[REPO]` |
| 2 | ground (evidence validation) | kernel artifact/report verification | yes | **Veto only** — uncommitted evidence blocks proceed; never ranks | `[REPO]` |
| 3 | understand (hypothesis) | `ResearchEngine` contract + `HypothesisEngine` board | yes | **No** — hypothesis state is written but never read by evaluate/challenge | `[REPO]` |
| 4 | state construction | workspace events + kernel rows | yes | indirect — supplies IDs, not values | `[REPO]` |
| 5 | knowledge retrieval | none in lifecycle | **absent** | — | `[REPO]` |
| 6 | belief updating (forward) | none before choice | **absent at decision time** — beliefs computed post-outcome only | — | `[REPO]` |
| 7 | forecast | preregistered prediction row | yes | **No** — prediction is recorded for closure, never consulted by `choose()` | `[REPO]` |
| 8 | hypothesis generation | none generative | **absent** — hypothesis text arrives in the spec | — | `[REPO]` |
| 9 | candidate generation | counts/validates `spec["candidates"]` | nominal | **No generation exists** — candidates arrive fully formed, with utility fields already attached | `[REPO]` |
| 10 | candidate evaluation | `AgentLoop.score_action`: linear rule over declared [EST] fields | yes | **Yes — sole selection mechanism** | `[REPO]` |
| 11 | selected-action challenge | `ExecutiveCore.adversarial_review` + executive tick | yes | **Veto only** — can block proceed, never re-ranks or substitutes | `[REPO]` |
| 12 | executive decision | verdict in challenge stage | yes | veto only | `[REPO]` |
| 13 | authorization | operator review + kernel task | yes | **Gate** — the only real authority | `[REPO]` |
| 14 | execution receipt | `TrustedToolRegistry` → kernel `execute_tool` | yes | n/a (post-decision) | `[REPO]` |
| 15 | outcome attribution | prediction closure, error recording | yes | feeds #16 | `[REPO]` |
| 16 | experience consolidation | belief summary, hypothesis posterior (synthetic, quality 0.2) | yes | **No forward path within or across runs** — written, never read by scoring | `[REPO]` |
| 17 | policy/skill improvement | `SelfImproveLoop` measurement | yes | **No** — promotion forbidden by design; no policy update path exists | `[REPO]` |
| — | *the one feedback channel* | `_uncertainty_penalty`: domain mean-abs-prediction-error ×2, capped 1.0, subtracted in scoring | yes | **Yes** — the sole experience→selection channel in the entire plane | `[REPO]` |

### Plane-1 findings

- **P1-F1.** The economically meaningful computation — estimating the value, cost, risk, and irreversibility of an action — is performed by *whatever writes the spec*, outside the system boundary. `score_action` validates arithmetic and applies one crude penalty; it does not estimate. `[REPO]`
- **P1-F2.** There is no candidate generation, no hypothesis generation, no retrieval, and no decision-time belief state. Of the 16 lifecycle stages in the IBR mandate, 4 are entirely absent and 6 more are record-keeping that never influences selection. `[REPO]`
- **P1-F3.** Learning is write-only. Prediction errors do feed back, but only through a single scalar per domain. Hypothesis posteriors, belief summaries, attribution records, and self-improvement measurements have **zero downstream consumers** in the decision path. `[REPO]`
- **P1-F4.** This is not accidental complexity — it is the qualified control plane doing exactly what it was hardened to do: validate, gate, record. But it means **plane-1 "decisions" cannot be economically intelligent in any measurable sense today**, because no economic estimation happens inside it. `[REPO]`

## 2. Execution graph trace — plane 2 (synthetic economic core)

Policies in `eval/baselines.py` over `env/economy.py` (paired worlds, survival/return metrics). This is where economic decisions are actually computed and where all existing cognitive-quality evidence lives.

| Component | Implementation | Influence on chosen action | Prior measurement |
|---|---|---|---|
| state observation | direct env observation vector | total — env is fully observed in-sim | — |
| transition/forecast model | neural WM, `PersistTransition`, `RidgeTransition`, `NoiseTransition` | influences search-based policies only | E1: neural > ridge > persist on ToM (0.75/0.62/0.50); all collapse to ~0.06 under citizens `[MEASURED data/e1_merged.json]` |
| reward/value heads | neural heads or learned ranker (GRU/MLP) | direct | E3: 105k GRU ties 2.15M PUCT on ToM at ~20× fewer params `[MEASURED data/e3_results.json]` |
| candidate generation | fixed small action set enumerated | trivially complete in-sim | — |
| action selection | rules / greedy / flat search / PUCT / VoI | direct | bakeoffs E1–E4 `[MEASURED]` |
| uncertainty/shift detection | uncertainty head; observable citizen field-presence | gates PUCT (`puct_defer`) | E2: unc head lags 1–4 steps; field-presence is a zero-cost perfect detector `[MEASURED, corrected]` |
| causal estimation | none — no do()-validated causal component | absent | — |
| retrieval | none in decision path | absent | — |
| learning from outcomes | offline pretraining only; no within-episode policy learning | none online | — |

### Plane-2 findings

- **P2-F1.** `env_oracle` (perfect-information reference action selection) scores 0.94–1.00 survival across regimes while the best learned policy reaches 0.75 on ToM and ~0.38–0.50 elsewhere — **large uncaptured headroom exists in the action-selection/estimation layer**, not the environment. `[MEASURED]`
- **P2-F2.** Under citizen-driven demand, *every* transition model collapses to ~0.06 survival — the bottleneck there is in the action-ranking/heads layer, not forecasting (E1 decomposition). `[MEASURED]`
- **P2-F3.** Capacity is not the binding constraint at this scale: the 105k-parameter GRU ranker ties the 2.15M-parameter model where it matters (E3). `[MEASURED]`
- **P2-F4.** VoI-based probing is citizens-safe where PUCT is not (E4) — information-value awareness is a real, separable component with measurable benefit. `[MEASURED]`

## 3. Component-influence measurement method

Influence verdicts above derive from **dependency tracing**: for each component, every consumer of its outputs was enumerated in code. A component "influences selection" only if a read path exists from its output to the scoring or veto computation executed before selection. Runtime confirmation of the write-only channels: the UCR qualification harness passes 20/20 scenarios [MEASURED `audit/ucr_lifecycle_qualification_results_v1.json`] with hypothesis posteriors, belief summaries, and self-improvement measurements present in receipts yet absent from every subsequent stage input — their removal would change no decision, only the record.

A formal deletion-ablation of plane-1 components is unnecessary: the read-path analysis is definitive for absence of influence (you cannot influence through a channel that is never read). The reverse direction (measuring the strength of channels that *do* exist) is the oracle-substitution program of Phase 3.

## 4. Outstanding UCR confirmation work

UCR qualification is complete within its defined synthetic-local scope [MEASURED]. No outstanding UCR confirmation work blocks this investigation. The gates that remain closed (ECA, live providers) block *real-world* coupling, not synthetic bottleneck measurement.

## 5. Baseline verdict for IBR-1

The baseline has exactly **one** place where economic decision quality can currently be measured — plane 2 — and exactly **one** feedback channel from experience to selection in plane 1 (the crude domain uncertainty penalty). The question "what prevents AEAN from making better economic decisions" decomposes into:

1. plane 2: why does the decision core capture only part of the oracle headroom? (Phases 3–6 measure this.)
2. plane 1: the integration gap — none of plane 2's estimation capability reaches an operator-facing decision. (Structural, verified above, zero measurement cost.)
