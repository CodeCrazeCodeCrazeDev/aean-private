# NBI — Neural Backbone Integration and Qualification

Source commit measured: `0b97296` (devin/mdp-implementation-ucr).
Verdict: **QUALIFIED (negative result for operational promotion)** —
every relevant neural route is classified per the program exit gate;
at least one reproducible intelligence-provider configuration supports
downstream research. Per the program: *"Neural research can conclude
successfully with a negative result."* No neural route is promoted
into the operational decision path.

## Weight/tokenizer integrity `[MEASURED]` — `data/nbi_inventory_v1.json`

| Artifact | Params | Finite tensors | weights_only | sha256 |
|---|---|---|---|---|
| `data/bakeoff_ckpt_19f.pt` | 2,303,067 | 0 non-finite | yes | recorded in artifact |
| `data/ranker_v2.pt` | 105,262 | 0 non-finite | yes | recorded |
| `data/ranker_v3.pt` | 105,262 | 0 non-finite | yes | recorded |

- `bakeoff_ckpt_19f.pt` is a **disclosed LM-fixture stand-in**, not the
  historical world-model checkpoint (`data/bakeoff_ckpt_19f.FIXTURE_NOTE.md`).
  WM weights used in measurement are trained fresh in-process by
  `training/wm_pretrain.py::pretrain_wm`.
- Tokenizer: **none required** — all neural routes consume
  integer-coded token ids (`aean/backbone.py` embedding over
  `vocab_size=512`; `aean/ranker.py` `VOCAB`). No tokenizer snapshot is
  a dependency of any measured route.
- Qwen retirement preserved; no committed Qwen weights.

## Resource profile `[MEASURED]` — synthetic-input forward profile only

| Route | Params | Construct | Median fwd | P95 fwd | Peak process RSS |
|---|---|---|---|---|---|
| `AEANModel(aean_tiny())` | 2,145,289 | 0.163 s | 327.4 ms | 2226.2 ms | 227.5 MB |
| `RankerGRU` (ranker_v2) | 105,262 | — | 14.3 ms | 19.8 ms | — |
| `RankerGRU` (ranker_v3) | 105,262 | — | 16.3 ms | 39.6 ms | — |

The full WM is ~20x parameters and ~23x median latency of the compact
ranker — consistent with the measured thesis that the neural
contribution lives in the shared heads, not the transition backbone.

## Per-route verdicts (evidence-linked)

| Route | Verdict | Evidence |
|---|---|---|
| Neural WM state forecasting | **REJECTED** | mean bin miss 0.30–0.49 vs persistence 0.08–0.14 on identical held-out histories (`scripts/forecast_baselines.py`, `data/forecast_calibration_v1.json`) |
| Neural WM transition inside PUCT | **REJECTED for promotion** | `puct_persist`/`puct_ridge` reproduce the ToM advantage — advantage is in heads+search, not transition (`data/ibr_oracle_*.json`, 07_WORLD_MODEL_DIAGNOSIS.md) |
| Neural value/policy under citizen demand | **NOT QUALIFIED** | value-estimation collapse, oracle gap 0.876 — largest measured decision defect (artifact 08) |
| Compact ranker heads (v2/v3) | **QUALIFIED-SCOPED: research provider** | integrity + inference verified; supports downstream diagnostic experiments (E3, puct_det arms) |
| Two-pass GRU / latent attention / MoE / JEPA | **NOT QUALIFIED — no isolated benefit evidence** | X2 measured (~1.7x CPU cost, no decision gain); no route cleared its evidence gate |
| Specialized EFM (forecast/value/risk heads) | **NOT RUN — capacity not binding** | X6 scaling (`data/ibr_scaling*.json`) shows data/capacity are not the bottleneck; program rules forbid training a larger model without that evidence |
| Statistical/deterministic providers (persistence, EWMA, ridge) | **QUALIFIED — operating baseline** | forecast_calibration_v1, small_task_battery_v1 (ridge beats trivial baselines on T1/T3/T4) |

## Reproducible provider configuration (exit-gate requirement)

`puct_det` with `PersistTransition`/`RidgeTransition` + `RankerGRU`
heads via `puct_plan(step_fn=...)`, all parameters committed, sha256
recorded — reproducible from `scripts/` with `PYTHONPATH=.`. This is a
**research/diagnostic** configuration; it is not promoted to the
operational decision path, which remains rules + statistical beliefs.

## Unresolved risks / open items

- WM forward P95 2226ms on 8×24 batch — CPU-bound spikes; acceptable
  for research scope, would not meet a latency-critical decision SLA.
- Citizen-regime value-estimation defect is a **decision/value** issue,
  not a neural-capacity issue — remediation belongs to WMI/CSI, not a
  larger model.
- No neural mechanism qualified for operational promotion. The
  historical decision baseline (rules + statistical forecasting) is
  preserved as primary, as required.

## Progression verdict

`ADVANCE` — negative result recorded; neural research direction for
the current scale is `TERMINATE_RESEARCH_DIRECTION` for operational
promotion, kept as research-provider infrastructure.
