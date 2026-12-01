# Neural architecture reconstruction

Review baseline `943e8eb5ac822e21d342b4c86d9260e309074557`, master `d59412b7f539b69845e685332a513acc19bbb973`, Devin comparison `5222bb5e0d4f59343960b4aabf30b8f7a48b2ea8`. The selected baseline already contains the sparse-indexer parity correction. Linux CPU measurements are reproducible on the recorded environment. Windows target sizing is unmeasured.

## Kimi route

`aean/model.py:build_model` dispatches the compact Kimi configuration to `AEANModel`. HF names go through `aean/hf_route.py` to a local-snapshot loader. `AEANModelV1` adds typed decision heads and has its own constructor. The factory does not route requests through Loop Transformer.

`aean/backbone.py:KimiK3Backbone.backbone` embeds token IDs, appends pooled economic state and optional modality embeddings, runs the configured hybrid blocks, and applies RMSNorm. `aean/state_encoder.py:TypedStateEncoder` maps each numeric field through value projection, field identity, and stock, flow or context type. `TypedStatePool` learns attention over fields once per state step. The current encoder clamps indices past the nominal field count to the last identity. The proposed comparison must validate an exact field ordering and missingness before encoding.

`aean/blocks.py:Block` chooses KDA or Gated MLA according to the layer schedule and dense FFN or LatentMoE according to configuration. `kimi_k3_compact` enables per-channel KDA decay and convolution, K3 attention residual source mixing, SiTU-GLU, sigmoid expert routing, and quantile balancing. The router selects top-k latent experts with shared FFN capacity. Training updates router balancing state. On the Kimi route, depth residual sources come from current-forward block histories. The cache has separate physical layer entries. KDA retains a causal convolution tail and temporal state matrix. MLA retains projected KV latents and rotary keys. None of that state represents a second execution of the same block.

`AEANModel.forward` reads the last position for beliefs, action logits and parameters, value, regret, uncertainty, death, reward and binned world prediction with optional ensemble members. The LM head reads the sequence. `AEANModelV1.forward` feeds last hidden state to `TypedDecisionHead` for catalog actions and typed fields. The existing `training/pipeline.py` supplies five offline stages for language, simulated world prediction, policy, advisory generation and refresh. The profile exercises inference with random weights. Head presence conveys no tested decision value.

## Loop Transformer route

`aean/loop_transformer.py:LoopTransformer.forward` embeds IDs and optionally prepends vision tokens. Prelude and Coda execute once. Four middle modules are instantiated once in the tiny configuration and executed twice. Per-token damp gates mix each pass output with its input. The sparse Lightning Indexer selects causal positions for each leader group. Pass 2 reuses pass-1 indices and attends with one normalization over pass-1 global selections and a rolling fresh local window. Its cache keys are execution-specific, so sharing block weights does not share every cache entry. Prefill captures tensors from full forward, and step maintains per-execution state. The ordinary API emits language logits. It does not accept the Kimi typed economic state or expose economic heads. Tied embeddings, sparse MLA, Loop MoEFFN and optional depth residual mechanisms are independent implementations.

## Downstream boundaries

`worldstate.py` represents entities and economic state. `worldsystem.py`, `worldsim.py`, `planner.py` and `ensemble.py` consume model and/or rule predictions for simulation, uncertainty and plan search. `causal.py` changes input conditions in a model-based counterfactual. That does not identify a causal effect from business data. JEPA and representation alignment are offline research. Weight loading and optimizer functions are in `weights.py` and `optim.py`. Experience in `memory.py` and the advisory and outcome code in `ops` stay outside the differentiable backbone. `ops/cognitive_runtime.py` exists on Devin's tip. Neither reviewed neural graph forms a confirmed production path through it or the independent kernel.

## Checkpoints and benchmark history

The baseline tracks `data/ranker_v2.pt` and `data/ranker_v3.pt`. They are ranker artifacts. Searches in the active review checkout and existing operator checkout found no compatible trained Kimi or Loop checkpoint. Required historical stage-0 and bakeoff files remain absent. See the regression recovery register for provenance requirements. Tiny initializations in this work do not stand in for historical evidence.

`docs/LOOP_TRANSFORMER.md` records LOOP-NEUTRAL in v1. The conversion experiment v2 reported CE improvements of 0.0179, 0.0032 and 0.0090, below the preregistered 0.02-nat threshold. The indexer gate auxiliary was harmed under the documented protocol. Input-dependent depth mixing was neutral in v3 and v4. The model-carving result identifies a small language-training result and does not establish economic value. The GRU deliberation null result exercises a separate model.

## CPU smoke measurement

Batch 1, 32 tokens, seed 71, float32 and one thread. Peak process RSS includes Python and PyTorch. Timings are descriptive and were collected in a shared cloud environment. The two default configurations differ in width, components and parameter counts.

| Route | Parameters | Median / P95 forward | Peak RSS | Cache tensor bytes | Max decode / causal-prefix delta |
| --- | ---: | ---: | ---: | ---: | ---: |
| Kimi tiny | 2,237,393 | 24.44 / 26.39 ms | 261,246,976 B | 147,456 | 2.289e-5 / 1.526e-5 |
| Loop tiny | 1,479,542 | 16.74 / 18.68 ms | 251,342,848 B | 91,136 | 4.172e-7 / 3.874e-7 |

Initialization timing, token shapes and individual resource values are in [the raw results](EXPERIMENT_RESULTS.json). Active parameters per token, training RSS, production latency, matched compute and economic quality are unmeasured. Output agreement is reported numerically. The focused 115-test run uses the repository's existing assertions.

[Graphs](diagrams/forward_paths.md) · [Failure register](09_FAILURE_AND_REMEDIATION_REGISTER.md)
