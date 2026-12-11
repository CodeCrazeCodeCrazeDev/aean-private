# Disk inventory (disk-report-v1)

Generated: 2026-11-11 22:33 — read-only; no deletions performed. Each proposed action needs explicit operator approval.

- Free space: **9.07 GB**
- `.git` size: 6.1 MB
- HF cache (`~/.cache/huggingface`): 1272.6 MB

## Files >= 8 MB (largest first)

| MB | path | tracked | proposed action |
|---:|---|---|---|
| 894.7 | `data/moonvit_v2.safetensors` | no | ~~delete~~ RESOLVED 2026-11-12 — converted in place to `data/moonvit_v2_int8.safetensors` (432 MB); original removed |
| 59.8 | `.tmp/k3_index.json` | no | delete — needs approval (scratch index) |
| 9.4 | `data/lm_sft_v6_factonly.pt` | no | review — needs approval (checkpoint; check docs/CHECKPOINT_INVENTORY.md first) |
| 9.4 | `data/lm_sft_v5_bpe_ftw.pt` | no | review — needs approval (checkpoint; check docs/CHECKPOINT_INVENTORY.md first) |
| 9.4 | `data/lm_tool_sft_v4_kw.pt` | no | review — needs approval (checkpoint; check docs/CHECKPOINT_INVENTORY.md first) |
| 9.4 | `data/lm_tool_sft_smoke.pt` | no | review — needs approval (checkpoint; check docs/CHECKPOINT_INVENTORY.md first) |
| 9.4 | `data/lm_sft_v7_160d.pt` | no | review — needs approval (checkpoint; check docs/CHECKPOINT_INVENTORY.md first) |
| 9.4 | `data/lm_tool_sft_v2.pt` | no | review — needs approval (checkpoint; check docs/CHECKPOINT_INVENTORY.md first) |
| 9.4 | `data/lm_tool_sft_v3.pt` | no | review — needs approval (checkpoint; check docs/CHECKPOINT_INVENTORY.md first) |
| 9.4 | `data/lm_tool_sft_v5.pt` | no | review — needs approval (checkpoint; check docs/CHECKPOINT_INVENTORY.md first) |
| 9.4 | `data/lm_tool_sft_v6.pt` | no | review — needs approval (checkpoint; check docs/CHECKPOINT_INVENTORY.md first) |
| 9.4 | `data/lm_tool_sft_v1.pt` | no | review — needs approval (checkpoint; check docs/CHECKPOINT_INVENTORY.md first) |
| 9.4 | `data/lm_sft_v4_bpe.pt` | no | review — needs approval (checkpoint; check docs/CHECKPOINT_INVENTORY.md first) |
| 9.4 | `data/lm_bpe/stage0.pt` | no | review — needs approval (checkpoint; check docs/CHECKPOINT_INVENTORY.md first) |
| 9.2 | `data/lm_sft_smoke_eos.pt` | no | review — needs approval (checkpoint; check docs/CHECKPOINT_INVENTORY.md first) |
| 9.2 | `data/text_lm_v0.pt` | no | review — needs approval (checkpoint; check docs/CHECKPOINT_INVENTORY.md first) |
| 9.1 | `data/lm_sft_smoke.pt` | no | review — needs approval (checkpoint; check docs/CHECKPOINT_INVENTORY.md first) |
| 9.1 | `data/lm_sft_v3.pt` | no | review — needs approval (checkpoint; check docs/CHECKPOINT_INVENTORY.md first) |
| 9.1 | `data/lm_sft_v1.pt` | no | review — needs approval (checkpoint; check docs/CHECKPOINT_INVENTORY.md first) |
| 9.1 | `data/lm_sft_v2.pt` | no | review — needs approval (checkpoint; check docs/CHECKPOINT_INVENTORY.md first) |
| 9.1 | `data/lm_byte/stage0.pt` | no | review — needs approval (checkpoint; check docs/CHECKPOINT_INVENTORY.md first) |
| 9.1 | `data/lm_baseline/stage0.pt` | no | review — needs approval (checkpoint; check docs/CHECKPOINT_INVENTORY.md first) |
| 9.1 | `data/lm_ft/stage-1.pt` | no | review — needs approval (checkpoint; check docs/CHECKPOINT_INVENTORY.md first) |
| 9.1 | `data/lm_ft/stage0.pt` | no | review — needs approval (checkpoint; check docs/CHECKPOINT_INVENTORY.md first) |
| 8.8 | `data/jepa_temporal_experiment.json.base.pt` | no | review — needs approval (checkpoint; check docs/CHECKPOINT_INVENTORY.md first) |
| 8.8 | `data/align_experiment.json.base.pt` | no | review — needs approval (checkpoint; check docs/CHECKPOINT_INVENTORY.md first) |
| 8.8 | `data/jepa_experiment.json.base.pt` | no | review — needs approval (checkpoint; check docs/CHECKPOINT_INVENTORY.md first) |
| 8.8 | `data/bakeoff_ckpt_19f_ws.pt` | no | review — needs approval (checkpoint; check docs/CHECKPOINT_INVENTORY.md first) |
| 8.8 | `data/k3_canonical_ckpt.pt` | no | review — needs approval (checkpoint; check docs/CHECKPOINT_INVENTORY.md first) |
| 8.8 | `data/bakeoff_ckpt_19f.pt` | no | review — needs approval (checkpoint; check docs/CHECKPOINT_INVENTORY.md first) |
| 8.8 | `data/align_ckpt.pt` | no | review — needs approval (checkpoint; check docs/CHECKPOINT_INVENTORY.md first) |
| 8.8 | `data/ckpt_19f.pt` | no | review — needs approval (checkpoint; check docs/CHECKPOINT_INVENTORY.md first) |
| 8.7 | `data/bakeoff_ckpt.pt` | no | review — needs approval (checkpoint; check docs/CHECKPOINT_INVENTORY.md first) |

## Small files & stale results (added 2026-11-13; all untracked)

| size | path | proposed action |
|---:|---|---|
| ~1 KB | `nul` | delete — artifact of a bad shell redirect (needs `del "\\?\...\nul"`) |
| 396 KB | `traces.jsonl` | review — stale trace log (Oct 8); delete if no run references it |
| 484 KB | `datademo-research.db` | review — demo research db (Oct 26); delete if superseded |
| 4 KB | `_battery2.log` | delete — ad-hoc run log |
| 1 KB | `_vision_watch.log` | delete — ad-hoc run log |
| 0 | `tmpydvmme_0/` | delete — empty temp dir |
| 4.3 MB | `.tmp/fashion-mnist/` | delete — re-downloadable dataset cache |
| 1.8 MB | `.tmp/k3_tech_report.pdf` | delete — reference doc, re-downloadable |
| 100 KB | `.tmp/kernel-beliefs.sqlite` | review — scratch kernel db; delete if no open workstream references it |
| ~300 KB | `.tmp/k3pkg`, `.tmp/modeling_kimi_*.py`, `.tmp/k3config.json`, `.tmp/k3_modelinfo.json`, `.tmp/configuration_kimi_k3.py`, `.tmp/mvtest`, `.tmp/pytest-software-selection-*` | delete — K3 experiment scratch |
| varies | `data/*.partial` (10+ stale run fragments) | review — interrupted-run outputs; delete unless a workstream resumes them |

## Agent reference-check (2026-11-14)

Every `data/*.pt` on disk was grepped against live code + docs:

- **No reference anywhere** — strongest delete candidates (~53 MB):
  `ranker_ordering_trt_s{5101,5202,5303}_cf{8,12}.pt` (6 files).
- **Verdict preserved in docs; file only enables re-runs**:
  `bakeoff_ckpt{,_19f,_19f_ws}.pt`, `ckpt_19f.pt`, `k3_canonical_ckpt.pt`,
  `align_ckpt.pt`, `{align,jepa,jepa_temporal}_experiment*.base.pt`
  (~115 MB total). Deleting loses reproducibility, not evidence.
- **Explicitly preserved by a frozen protocol — recommend keep**:
  `canonical_ranker_{gru,mlp}_s{4101,4202,4303,4404}.pt` (canonical-verdict-v1),
  `ranker_v2/v3/defer_frozen.pt` (eval protocols reference them),
  `text_lm_v0.pt` (cited as the K3 replication checkpoint).
- **Scratch, re-derivable — safe deletes** (~62 MB):
  `.tmp/k3_index.json` (57 MB), `.tmp/fashion-mnist/` (4.3 MB),
  `.tmp/k3pkg` + `modeling_kimi_*.py` + `k3config.json` +
  `k3_modelinfo.json` + `configuration_kimi_k3.py` +
  `k3_tech_report.pdf` + `.tmp/mvtest` + `.tmp/pytest-*` (~4 MB),
  `nul`, `_battery2.log`, `_vision_watch.log`, `tmpydvmme_0/`,
  `.tmp/vision_probe_feats/` (9 MB — the probe re-extracts without them).

## Operator dispositions

For each `needs approval` row: reply keep / delete. Approved deletions land in a separate commit — the agent never bulk-deletes.

**2026-11-19 disposition: keep all — delete nothing.** Free space
measured 0.22 GB (was 9.07 GB on 2026-11-11). Largest reclaimable
item if disk-full errors appear:
`data/qwen3_5_2b/model.safetensors-00001-of-00001.safetensors`
(4,548 MB, untracked, sha256 `aa33250c…d680b1` recorded in
`docs/PLAN_STATUS.md`, re-downloadable from HF, locally unusable —
RAM < bf16 requirement; all real-weight work runs on Colab). The Qwen
snapshot named above was later removed with the retired Qwen program on
2026-11-26; this note remains only as the historical 2026-11-19 disposition.
The `scratch` list below is already gone from disk (`.tmp/k3_index.json`
et al. removed before this disposition).
