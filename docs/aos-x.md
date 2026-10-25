# AOS-X — the architecture as implemented

The Principal-Architect spec asked for a full design with sections
A–AH. Rather than produce another aspirational document, this maps
every spec requirement to **the code that implements it** — and says
honestly what's [REPO]-verified, what's [MEASURED], and what's still
[NOT RUN].

## A. Executive summary

AOS-X is an 8-layer cognitive operating system where each subsystem
owns one concern and no subsystem can reach across another's
authority. The perpendicular trust plane (kernel) is reachable only
by the operator. Everything cognition does — propose, test, promote,
believe — is a *request*; everything governance does — grant,
execute, verify — is a *decision*.

## B. First-principles decomposition

| subsystem | problem it solves | math object | repo |
|---|---|---|---|
| perception | reality → obs | `O_t ~ P(O|W)` | `ops/sensing.py` |
| state | "what is" | `S_t` (world+self+task) | `ops/agent_loop.py` |
| memory | "what's worth keeping" | admission gate | `ops/memory.py` |
| belief | "what's true" | `P(H|E)` posterior | `ops/hypotheses.py` |
| world model | `P(S_{t+1}\|S_t,A_t)` | transition | `env/economy.py` + `PersistTransition` |
| self model | `P(success\|agent,task)` | calibration | `agent_loop.self_model()` |
| hypothesis | "what explains it" | competitive set | `ops/hypotheses.py` |
| search | "what to do" | `argmax_a EU(a)` | `aean/planner.py` |
| simulation | "what if" | rollouts | `eval/baselines.py` PUCT |
| adversary | "how it fails" | independent critic | `executive.adversarial_review()` |
| verification | "is it real" | independent check | `ops/agents.py` Verifier |
| decision | act/search/ask/test/delegate/wait/abstain | `EU - risk - cost` | `agent_loop.choose()` |
| governance | "what's allowed" | perpendicular plane | `ops/kernel.py` |
| execution | tools/APIs | bounded tools | `ops/adapters.py` |
| outcome | "what happened" | prediction vs reality | `executive.attribute()` |
| learning | "what to update" | `e = y - ŷ` | `agent_loop.observe_result()` |
| meta | "how to organize" | team selection | `hive.meta_coordinate()` |
| self-improve | "should I change" | gated promotion | `ops/self_improve.py` |

## C. Mathematical foundation

State: `X_t = (W,S,T,M,C,Π,R,G)` — world, self, task, memory,
capability, policy, resource, governance.

Belief: `B_t = P(X_t | O_{1:t}, A_{1:t-1})` — implemented as the
hypothesis posterior + belief_ledger + memory epistemic status.

Self-model error: `e^self = y - ŷ` → calibration update — in
`AgentLoop.observe_result()` → `self_model()` returns per-domain
error history that feeds `_uncertainty_penalty()`.

Team selection (should_spawn):
```
value = (info_gain + quality_gain + risk_reduction)
        / (compute + latency + coordination)
spawn iff value > 1
```
in `Hive.should_spawn()` — not "add agents when unsure".

EVI: `agent_loop.choose()` scores `info_gain` vs `cost` — the
decision equation already prices investigation vs action.

Hypothesis competition (multi-objective, not max-posterior):
`hypothesis_value() = falsifiability × relevance × uncertainty_reduction`
— a high-posterior boring hypothesis loses to a testable one.

Self-improvement promotion constraint:
```
promote iff canary_measured
         AND primary_delta >= locked_min_delta
         AND every regression measured
         AND no contract amendment after lock
```
in `SelfImproveLoop.promote()` — a vector constraint, not a score.

## D. Formal state-space

Implemented across the tables: `phenomena`, `hypotheses2`,
`capability_gaps`, `eval_contracts`, `hive_agents`,
`hive_blackboard` (versioned), `memories`, `objectives`,
`constraints`, `belief_ledger`, `outcome_attributions`,
`research_questions`, `discriminating_tests`.

## E. World model `[MEASURED]`

`env/economy.py` — a procedural entrepreneurial economy with
competitors, citizens, macro regimes. Honest status: the
transition model (`persist_step`) is a frozen-state rollout —
correct in-distribution, wrong under citizens/ToM. This is the
#1 measured gap: `env_oracle` (true transitions) hits .94–1.00
everywhere, learned policies don't.

## F. Self model `[MEASURED]`

`AgentLoop.predict()`/`observe_result()`/`self_model()` —
per-domain prediction-error history; a domain with bad calibration
gets an uncertainty penalty that makes ASK beat ACT. The test
proves bad self-model → more questions, not more confidence.

## G. Multi-agent `[MEASURED]`

`ops/hive.py` — capability tokens, lifecycle, versioned blackboard,
task DAG, referee, spawn economics. Not a swarm — a society with
authority envelopes.

## H. Agent lifecycle

`spawned → assigned → executing → reported → verified → evaluated
→ terminated` — termination recorded, no zombies.

## I. Cognitive blackboard

`hive_blackboard` — versioned writes, superseded rows retained,
provenance per write. Agents cannot silently overwrite reality.

## J. Hypothesis engine `[REPO]` + `[MEASURED]`

`ops/hypotheses.py` — phenomena, 8 explanation classes, steelman,
discriminator, posterior, lineage, cemetery, H0 (unknown). The
contradiction→lineage mechanism is implemented and tested.

## K. Planning/search `[MEASURED]`

`aean/planner.py` — PUCT with Q-mean selection (the visit-count bug
was real and fixed); `compute_budget()` in executive adaptively
scales sims by risk×uncertainty×irreversibility×impact.

## L. Simulation engine `[MEASURED]`

`eval/baselines.py` — PUCT rollouts via step_fn (persist by default,
env_oracle for the true-transition bound). Frozen in the recent
experiments: `ranker_v2`/`v3` runs measured .81/.33 ToM.

## M. Adversarial architecture

`executive.adversarial_review()` — independent critique before
`decide`, never after; objective is "find how this fails".

## N. Verification

`ops/agents.py` Verifier + `hive.referee()` — contaminated
independence is rejected; `discovery.integrity_check()` counts the
search process.

## O. Decision architecture `[MEASURED]`

`agent_loop.choose()` — the full action space including ABSTAIN;
score = progress + info + option + learning − cost − risk −
irreversibility − uncertainty_penalty. Abstention is a capability,
not a failure.

## P. Memory `[REPO]` + `[MEASURED]`

`ops/memory.py` — admission gate, 6 classes, graph relations,
belief ≠ memory (promote requires epistemic ≥ supported), temporal
validity, consolidation, decay, integrity audit, epistemic time
travel, monotonic write clock.

## Q. Governance `[REPO]`

Perpendicular: `op.grant()` has no path through `execute_tool` —
the only execution entry point is the kernel itself. The
auditor (`ops/invariants.py`) *proves* this: no agent's token can
contain a self-grant, no subsystem can reach the grant surface.

## R. Self-improvement `[REPO]` + `[MEASURED]`

`ops/self_improve.py` — capability gaps → competing hypotheses →
locked eval contract → sandboxed candidate → delta vector +
collateral → canary → promote/rollback. `report_delta()` evaluates
against the locked contract; `promote()` requires measured canary.

## S. Meta-coordination

`hive.meta_coordinate()` — contributors, message-type profile,
bottleneck notes; `discovery.meta_research()` — which generation
modes produce supported vs rejected hypotheses.

## T. Learning `[MEASURED]`

`agent_loop.observe_result()` → prediction errors → self-model;
`ranker_pretrain`/`wm_pretrain` train the learned pieces on
collected trajectories.

## U. Evaluation `[MEASURED]`

`eval/baselines.py` — paired worlds, survival/return/death modes,
SEs; `self_improve.required_n()` for power analysis; 4-regime
tables in `improvement_experiment.py`/`ranker_v3.py`.

## V. Failure/recovery

`memory.record_failure()` (boosted retrieval), `research_debt()`,
rollback in `self_improve`, escalation queue in `venture`.

## W. Resource allocation

`compute_budget()` — sims scale with stakes; Hive spawn economics
prices new agents; `required_n()` prices the eval before it's run.

## X. Communication

`hive.post()` — 9 typed messages + confidence + deadline;
`inbox()` by recipient+type. Not a conversation — a bus.

## Y. Implementation architecture

```
kernel (identity, permissions, artifacts, audit — PERPENDICULAR)
  ├── sensing.py        — filesystem → events
  ├── memory.py         — MEM-X: admission → classes → graph → decay
  ├── discovery.py      — questions → integrity → portfolio → frontier
  ├── hypotheses.py     — phenomena → competing → posterior → lineage
  ├── hive.py           — agents: tokens, DAG, referee, reputation
  ├── executive.py      — goals → constraints → compute → decide
  ├── agent_loop.py     — the individual's six loops
  ├── self_improve.py   — gaps → evals → canary → promote/rollback
  ├── research.py       — contracts, evidence graph, VoI
  ├── founder.py        — retrieve→verify→commit→propose
  ├── venture.py        — domain records, cash, outcomes
  └── adapters.py       — bounded tools (file_read/draft/calc)

Models underneath: aean/ranker.py (GRU/MLP/cont), planner.py (PUCT)
Environments: env/economy.py (procedural economy)
Eval: eval/baselines.py, eval/harness.py
```

## Z. Equations

- Belief: `B_t = P(X_t | O_{1:t}, A_{1:t-1})`
- Self error: `e = y - ŷ` → per-domain calibration
- Team value: `(info+quality+risk)/(compute+latency+coord) > 1`
- Hypothesis value: `falsifiability × relevance × unc_reduction`
- Promotion: `canary_measured ∧ delta ≥ locked ∧ regressions_ok`
- Retention: `access + importance + validation + failure`, not age

## AA. Invariants — executable

`ops/invariants.py::InvariantAuditor` runs the 8 checks (I1–I10,
minus two that are structural-not-checkable). Each returns holds +
evidence + violators — safety is *audited*, not asserted.

## AB–AD. Benchmark/ablation/red-team `[NOT RUN]`

Honest status: the toy-env evals exist and are measured; the full
benchmark suite, ablation grid, and red-team plan are the next
gates — not claimed complete.

## AE–AF. Deployment/migration

Deployment is gated by the kernel's permission ladder; migration
is schema-migration-per-table (the `eval_contracts` columns added
by `self_improve` are the working pattern).

## AG–AH. Known limitations + open problems

- The transition model is the #1 measured gap (`persist_step` is
  wrong under citizens/ToM)
- Eval throughput is ~1 eval/8min on this machine — the bottleneck
  for iterating
- Gate 1 (real venture outreach) still needs an operator to send
- The claim-evidence graph is verified for grounding, not external
  truth

## The self-critique (section 32's demand)

What this architecture does NOT solve:

- **Orchestration collapse** — Hive can spawn agents but nothing
  limits cascade depth; a degenerate recursive spawn is possible
- **OOD detection** — the unc head fires under citizens *because*
  rewards are unpredictable there; that's correlation not design
- **The reward→survival mismatch** — the metrics optimize survival,
  the venture needs revenue
- **Bootstrapping** — everything is *tested* but the test suite is
  synthetic; the first real-world outcome is still Gate 1

## What would make me remove components

- `RankerCont` if continuous obs doesn't actually help on eval
- `puct_guarded_v3` if the window/mask/gate don't beat rules on 4+
  seeds
- `Hive` if the meta-coordination overhead exceeds its measured
  contribution (it hasn't been measured against single-agent)
- `DiscoveryEngine` if research debt doesn't correlate with
  discovery velocity

## Cost & timeline estimates (added per operator critique)

Estimates for THIS machine (Yoga 11e, 8GB, no GPU) — not hosted infra:

| Phase | Scope | Est. effort | Est. $ cost |
|---|---|---|---|
| Gate 0 done | evidence ledger, attribution | done | $0 (local) |
| Gate 1 | one venture, one outreach loop | 1-2 wk | <$20 (one sending acct) |
| Gate 2 | typed adapters, campaign w/ budget | 3-6 wk | $50-200 (domain, ads min) |
| Gate 3 | planning evals vs baselines | 4-8 wk | ~$0 (local CPU, slow) |
| Gate 4 | second market, higher-fidelity pop | months | $100s+ |

Caveats: local eval throughput ~1 eval/8min is the real constraint,
not dollars. GPU work is out of scope on this hardware [EST].
