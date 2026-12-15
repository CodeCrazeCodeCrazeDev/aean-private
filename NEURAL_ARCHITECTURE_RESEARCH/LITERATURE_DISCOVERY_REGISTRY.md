# AEAN Literature Discovery Registry

Initialized 2026-12-07. This registry records externally verified literature and exact local transfer status. Vendor claims never count as local evidence.

| Mechanism/paper | Verification | Primary contribution | AEAN transfer hypothesis | Local outcome |
|---|---|---|---|---|
| Model Carving, arXiv:2611.27962, Zheng & Sharma 2026 | Existence verified via arXiv/project/GitHub `[EXTERNAL]` | Learnable sublayer gates + dense connections; training discovers smaller heterogeneous topology | CPU-bounded AEAN may benefit if useful computation can be carved rather than manually designed | v4 structural arm BORROW-SUPPORTED and fresh-seed v5 replicated at tiny iso-step scale (mean +0.2253 nats); removal/efficiency and decision-utility claims untested `[MEASURED]` |
| DeepCrossAttention, arXiv:2502.06785, ICML 2025 | Existence verified via arXiv/PMLR/ICML `[EXTERNAL]` | Input-dependent weighted composition of prior layer outputs | Could improve depth use in small loop substrate | v3/v4 local ports BORROW-NEUTRAL; rejected at tested scale `[MEASURED]` |
| Inkling architecture notes, Thinking Machines/Hugging Face/implementation, 2026 | Implementation existence verified `[EXTERNAL]`; no controlled donor ablation | Short causal convolutions around attention/MoE + embedding normalization | Local mixing may help tiny models where attention is weak | short convs BORROW-SUPPORTED at tiny CE but failed ranker ordering; embedding norm +0.0476 vs identical LoopTF control but only +0.0182 vs GRU and missed the frozen threshold; combined arm failed reward-MSE guard `[MEASURED]` |
| GLM-5.4 Loop Transformer, Z.ai docs/blog 2026-11-23 | Vendor existence verified `[EXTERNAL]`; claims self-reported | Convert pretrained base to two-pass weight-shared loop; gates specialize; sparse indices reused | Tests convert-not-scratch recipe for reasoning depth at fixed parameters | AEAN loop-ablation-v2 CONVERT-NEUTRAL at tiny scale; no adoption `[MEASURED]` |
| *Looped Transformers as Programmable Computers*, arXiv:2301.13196 | Existence verified `[EXTERNAL]` | Looped transformer can emulate iterative algorithms | Iterative algorithms are relevant to planning/economic reasoning | Expressivity result only; does not establish learnability/utility here |
| *Reasoning with Latent Thoughts*, arXiv:2502.17416 | Existence verified `[EXTERNAL]` | Looped depth can substitute for parameter depth on reasoning tasks | Candidate mechanism for latent multi-step economic reasoning | Looped-deliberation GRU failed decision benchmark; transformer loop neutral at tiny LM scale `[MEASURED]` |
| MuZero, Schrittwieser et al. 2020 | Existence verified in repo references; external verification pending in this registry cycle | Learn latent model and reward/value for planning | World-model planning is directly relevant to entrepreneurship | Local fidelity weak at depth >1; PUCT advantage only under adaptive competitors; no broad qualification `[MEASURED]` |
| Generative Agents / CitySim-style agent societies | Existence partially recorded in README; needs fresh independent verification | Memory/reflection/planning agent populations | Demand/citizen modeling may benefit from high-fidelity agents at decision boundaries | Synthetic citizens are lightweight cohorts, not validated society; no scale claim `[REPO]` |

## Verification rule

A paper enters experiment design only after existence verification, mechanism extraction, limitation analysis, and a local falsifiable adaptation hypothesis. Prestige and novelty are not evidence.

## Controlled verification pass — 2026-12-07 `[EXTERNAL]`

| Item | Verified source | Relevance score (0-5) | CPU feasibility | Licensing/use posture |
|---|---|---:|---|---|
| Model Carving arXiv:2611.27962 | https://arxiv.org/abs/2611.27962, https://kadenzheng.com/model-carving/, GitHub KadenZheng/model-carving | 5 | Tiny structural proxy feasible; removal/pressure schedule not reproduced at 120 steps | Local mechanism reimplementation; no donor code copied or weights used |
| DeepCrossAttention arXiv:2502.06785 | https://arxiv.org/abs/2502.06785 and https://proceedings.mlr.press/v267/heddes25a.html | 4 | Tiny proxy feasible | Local mechanism reimplementation only |
| Inkling architecture notes | https://thinkingmachines.ai/news/introducing-inkling/ and Hugging Face implementation notes | 4 | Short convolution/embedding-norm mechanisms feasible at tiny scale | Mechanism-level reimplementation; donor release lacks controlled ablation |
| GLM-5.4 loop conversion | https://z.ai/blog/glm-5.4 and https://docs.z.ai/guides/llm/glm-5.4 | 3 | Tiny conversion proxy feasible; full model impossible | Vendor documentation; no proprietary extraction or weights |
| Looped Transformers arXiv:2301.13196 | https://arxiv.org/abs/2301.13196 and PMLR v202 | 3 | Tiny proxy feasible | Expressivity result only, not evidence of learned entrepreneurial reasoning |
| Latent Thoughts arXiv:2502.17416 | https://arxiv.org/abs/2502.17416 and ICLR paper artifacts | 4 | Tiny looped proxy feasible | Mechanism-level inspiration only |
| MuZero Nature 2020 | https://www.nature.com/articles/s41586-020-03051-4 | 4 | Full reproduction infeasible; small model-planning ablations only | Scientific mechanism reference; no code copied |
| JEPA position paper 2022 | LeCun, *A Path Towards Autonomous Machine Intelligence*, v0.9.2 | 3 | Small latent predictive proxies feasible | Conceptual architecture reference; no trained weights claimed |

Verification means existence and mechanism inspection, not local transfer. Local mechanism outcomes remain governed by frozen `[MEASURED]` AEAN protocols and negative results.

## Additional autonomous discovery pass — computational economics validation

| Item | Verified source | Relevance score (0-5) | CPU feasibility | Licensing/use posture | Research consequence |
|---|---|---:|---|---|---|
| Windrum/Fagiolo/Moneta empirical ABM validation survey lineage | LEM working paper and Handbook chapter https://doi.org/10.1016/bs.hescom.2018.02.003 | 5 | Validation methodology is compute-cheap | Scientific reference only | AEAN synthetic economies require explicit validation levels; simulated wins cannot be treated as real economic evidence |
| Barde/van der Hoog ABM validation levels | Validation of Agent Based Models in Economics and Finance working paper | 5 | Compute-cheap methodology | Scientific reference only | Classify AEAN simulator honestly: qualitative stylized agreement is not quantitative micro-validation |
| JEDC ABM calibration comparison, DOI 10.1016/j.jedc.2020.103859 | https://doi.org/10.1016/j.jedc.2020.103859 | 4 | Bayesian calibration costly but small surrogate tests feasible | Scientific reference only | Calibration method itself must be benchmarked; do not trust hand-tuned economy parameters |
| ABIDES-Economist, arXiv:2402.09563 | https://arxiv.org/html/2402.09563 | 3 | Full multi-agent RL infeasible locally; design study feasible | Research simulator reference; no code copied | Shows scale of validation/stylized-fact work required before economic-agent claims |
| *Which Policy Effects Do Causal Estimators Recover?*, arXiv:2611.38133 | https://arxiv.org/abs/2611.38133v1 | 4 | Small counterfactual market simulations feasible | Code/protocol existence claimed externally; no code copied | Reinforces AEAN rule that `do()`/counterfactual simulation is not causal proof without estimand and interference analysis |
| *DSGE as a Structured World Model*, arXiv:2607.03144 | https://arxiv.org/abs/2607.03144 | 5 | Small DSGE-style structured benchmarks feasible; ECB-scale impossible | Reproducible testbed claimed externally; no code copied | Supports hybrid structural world models: learned dynamics may match on-path but collapse under policy-induced distribution shift |

### Mechanism interpretation

The computational-economics literature shifts AEAN's bottleneck away from larger neural substrates. The central unsolved problem is empirical validation under intervention, interference, and distribution shift. Structural constraints, explicit estimands, validation levels, and calibrated uncertainty are architectural requirements. A learned world model that merely fits observational transitions is not evidence for counterfactual entrepreneurial reasoning.

## NAD competitive-architecture pass — 2026-12-15 `[EXTERNAL]`

| Item | Verified source | Relevance score (0-5) | CPU feasibility | Licensing/use posture | Research consequence |
|---|---|---:|---|---|---|
| Mamba selective state spaces, arXiv:2312.00752 | https://arxiv.org/abs/2312.00752 and state-spaces/mamba project | 4 | full selective scan costly; bounded diagonal/input-dependent recurrence micro-proxy feasible | mechanism-level inspiration only; no donor code/weights | supports NAD-B as a challenger family, but prior AEAN diagonal-SSM exact-bin results remain negative; requires mechanism-cell advantage before scaling |
| I-JEPA, arXiv:2301.08243 / CVPR 2023 | https://arxiv.org/abs/2301.08243 and CVPR open access record | 3 | tiny sequence JEPA proxy feasible; image-scale reproduction infeasible | mechanism reference only | NAD-D remains unimplemented locally; collapse controls and downstream probes are mandatory before any representation claim |
| *Reasoning with Latent Thoughts*, arXiv:2502.17416 | https://arxiv.org/abs/2502.17416 | 4 | small looped/iterative proxies feasible | mechanism reference only | motivates adaptive recurrent/iterative-refinement depth as a testable mechanism, not as a presumed advantage |
| Neural rewriting system, arXiv:2402.17407 | https://arxiv.org/abs/2402.17407 | 3 | tiny symbolic-control benchmark feasible | mechanism reference only | NAD-E must include explicit out-of-distribution rule generalization and verifiable constraints; no symbolic aura credit |
| Discrete neural algorithmic reasoning, arXiv:2402.11628 | https://arxiv.org/html/2402.11628v3 | 3 | small algorithmic-state proxy feasible | mechanism reference only | supports AEAN's bias toward verifiable/state-machine computation when exactness matters; integration requires a falsifiable economic mechanism cell |

Research-taste consequence: literature supports a portfolio of *mechanism hypotheses*, not architecture fashion. Transformer, recurrence, state-space, JEPA and neural-symbolic components all enter through small falsifiable cells with simple controls; none is presumed superior.
