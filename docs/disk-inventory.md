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

## Workstation recovery inventory (2026-12-12)

Read-only audit for the external-dependency handoff. **No files were
deleted.** The repository rule remains that the agent deletes nothing it
did not just create; every row below requires an explicit operator
disposition. Sizes are apparent bytes from user-level scans with reparse
points skipped; system and Recycle Bin totals are approximate because
some entries are permission-restricted.

Measured state: C: total 127.330 GB, free **0.969 GB** (99.24% used);
RAM 8.475 GB total, 92.6% used. Chrome and Devin were running during the
scan, so their active caches were not touched.

### Largest accountable consumers

| approx. size | location | classification |
|---:|---|---|
| 14.811 GB | `C:/pagefile.sys` | OS-managed memory backing; not agent-safe to remove |
| 3.157 GB | `C:/hiberfil.sys` | OS power-state file; operator/Windows decision only |
| 21.646 GB | `C:/Windows` | protected operating system |
| 48.132 GB | `C:/Users/peterson/AppData` | mixed applications, caches, credentials and user state |
| 12.661 GB | `AppData/Roaming/devin` | mostly active Devin application state/cache |
| 9.938 GB + 0.160 GB WAL | `AppData/Roaming/devin/cli/sessions.db` + WAL | protected active session/user history; SQLite freelist count measured **0**, so compaction is not a recovery path |
| 7.214 GB | `AppData/Local/Google/Chrome/User Data` | browser profile; 4.322 GB is IndexedDB/site data, not disposable cache |
| 7.674 GB | `C:/Users/peterson/trading bot-merge-six` | separate project; `var` 3.894 GB and `alphaalgo_data` 1.283 GB are data/evidence, not cleanup candidates |
| 6.016 GB | `AppData/Local/Programs/Python/Python313` | shared Python installation; package-level review only |
| 4.147 GB | `AppData/Local/hermes` | separate agent installation/state, including auth/config |
| 2.331 GB | `C:/$Recycle.Bin` | permanent deletion only after operator review; permission-restricted estimate |
| 0.929 GB | `AppData/Local/Temp` | mixed active and stale temporary files |

### Protected — do not delete or mutate

- AEAN source, Git history, `data/private/` (9.72 MB), research reports,
  raw/source datasets, frozen evaluation outputs and checkpoints. This
  includes `data/moonvit_v2_int8.safetensors` (452.85 MB),
  `data/loopv2_checkpoints/` (63.79 MB), `data/nanbeige4_1/` (18.49 MB),
  `data/tmp_causee_docs/` (15.41 MB; treated as a raw dataset copy), all
  `.pt` checkpoints and all evidence/result JSON/JSONL files unless the
  operator explicitly overrides the prior "keep all" disposition.
- Git histories and checkouts with uncommitted or untracked state.
  Examples found during read-only inspection: `aean-review-spec`,
  `aean-integration`, `aean-ucr`, `aean-clean-checkout` and
  `aean-candidate-verify` have uncommitted/untracked material; they are
  not bulk-deletion candidates.
- `trading bot-merge-six/var`, `alphaalgo_data`, `audit_logs`, `research`
  and other observed trading/evidence data.
- Devin `sessions.db`, Hermes `.env`/auth/config/state, browser IndexedDB,
  cookies/login data, extension state and any credential-bearing file.
- Windows, Program Files, pagefile/hibernation files and all OS-managed
  storage.

### Operator-disposition candidates

None of these has been deleted. Reply **approve** or **keep** per row.
"Reversible" here means re-downloadable or rebuildable, not that deletion
itself is undoable.

| approx. recovery | candidate | evidence/classification | requested disposition |
|---:|---|---|---|
| 334 MB | `AppData/Local/Temp/windsurf-stable-user-x64` | installer/update extraction tree, mtime 2026-12-10 | approve deletion only after Windsurf/installer is closed, or keep |
| 260 MB | `AppData/Local/Temp/vscode-stable-user-x64` | installer/update extraction tree, mtime 2026-12-10 | approve deletion only after VS Code/installer is closed, or keep |
| 75 MB | `AppData/Local/Temp/pytest-of-peterson` | pytest temporary tree; currently active mtimes | approve deletion only when no pytest run is active, or keep |
| 11 MB | `AppData/Local/Temp/devin.exe-overflows` | transient CLI overflow output; active mtimes | approve deletion only when no Devin CLI command is active, or keep |
| 124 MB | `.codeium/windsurf/implicit/*.tmp` | four old `.tmp` files dated 2025-09 through 2026-02 | approve deletion after closing Windsurf, or keep |
| 84 MB | shared Python `site-packages/~gboost`, `~rch`, `~aml`, `~ebsockets` | pip interrupted-install residue naming pattern; not normal package names | approve removal after verifying no package manager operation is active, or keep |
| 14 MB | `AppData/Local/pip/cache` | package cache; rebuildable | approve `pip cache purge`, or keep |
| 18 MB | `AppData/Local/npm-cache` | npm cache; rebuildable | approve npm cache cleaning, or keep |
| 726 MB | `.local/bin/claude.exe.old.1781621730603` plus `.local/share/claude/versions/2.1.177` and `2.1.150` | older Claude binaries; current `claude.exe` matches size/mtime of 2.1.178 | approve removal of old versions only after current CLI is verified, or keep |
| 951 MB | `AppData/Roaming/devin/CachedData` | application cache; Devin was running | approve application-supported cache clearing after closing Devin, or keep |
| 178 MB | `AppData/Roaming/devin/CachedExtensionVSIXs` | downloaded extension archives; re-downloadable | approve after closing Devin, or keep |
| 105 MB | `AppData/Roaming/devin/Crashpad` | crash diagnostics; not research evidence | approve after closing Devin, or keep |
| about 350 MB | Chrome `Cache`, `Code Cache`, GPU/shader caches | browser cache only; **not** IndexedDB, cookies or site data | use Chrome's own clear-cache UI after operator review |
| 896 MB | `C:/Users/peterson/aean-v1-venvtest` | standalone virtualenv, no source checkout | approve deletion only if the test environment is no longer needed; rebuildable |
| 688 MB | `C:/Users/peterson/aean-clean-checkout/.venv` | virtualenv inside a checkout that also has untracked material | approve deletion of `.venv` only, not the checkout; rebuildable from `requirements.lock.txt` |
| 1,505 MB | `C:/Users/peterson/trading bot-merge-six/.venv` | virtualenv; project has `requirements.txt`, `pyproject.toml` and `poetry.lock` | approve deletion only if the project environment can be rebuilt; never delete `var` or `alphaalgo_data` |
| 3,192 MB + 245 MB | `AppData/Local/hermes/hermes-agent/venv` + `node_modules` | dependencies for Hermes; `pyproject.toml`, `uv.lock` and `package-lock.json` exist | approve only if Hermes is unused or can be rebuilt; do not delete auth/config/state |
| 1,367 MB | shared Python `site-packages/tensorflow` | AEAN has no `tensorflow` reference; other workstation projects may use it | approve package uninstall only after cross-project review; otherwise keep |
| 2,331 MB | Recycle Bin | already user-deleted files, but permanent emptying is irreversible | operator must inspect and explicitly approve emptying; agent will not do it |

### Feasibility of the 15 GB target

Approximate upper bound if **every** reversible/rebuildable row above is
approved, including the irreversible Recycle Bin row:

- low-risk temp/update residue: 1.65 GB
- application-managed caches: 1.59 GB
- rebuildable virtual environments/dependency trees: 6.53 GB
- TensorFlow package review: 1.37 GB
- Recycle Bin: 2.33 GB
- **total potential: about 13.46 GB**, which would raise free space from
  about 0.97 GB to only about 14.43 GB.

Therefore the 15 GB target is **not demonstrably achievable** through
safe, reversible cleanup alone on this workstation. Reaching it would
require additional operator decisions about active application/session
history, installed applications or global CLI tools, browser site data,
OS paging/hibernation settings, Windows component cleanup, or protected
project data. Those are outside the agent-safe reversible boundary.

Recommended first operator-approved batch, if immediate space is needed:
the two installer extraction directories, old `.tmp` files, pip/npm
caches, pip interrupted-install residue, old Claude versions, and —
only when the corresponding applications are closed — Devin/Chrome cache
rows. Even that batch is expected to recover only about **3.2 GB**, not
15 GB.
