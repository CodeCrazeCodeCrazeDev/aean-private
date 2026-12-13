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

## Exact storage-recovery approval list (2026-12-13)

This section is a read-only approval list prepared from checkpoint
`6026c5cbcf206e226618f06c5bbfaef799655b45`. **Nothing listed here has
been deleted.** The agent must not delete any row unless the operator
explicitly approves that row by ID, and even then only after the row's
preconditions are rechecked. Reply in the form `APPROVE SR-001` or
`KEEP SR-001`; unmentioned rows mean keep.

Sizes below are exact byte counts measured on 2026-12-13. "Reversible"
means re-downloadable or rebuildable; deletion itself is not undoable.
Browser user data, Devin session history, OS files, source code, raw
datasets, checkpoints, research evidence, private communications and
AlphaAlgo/AEAN evidence are deliberately excluded.

Unless the row names a package-manager cache-cleaning command, the
space-recovery action is operator-approved manual removal of only the exact
path in that row after its preconditions are rechecked. The method column
also states how the item can be restored or rebuilt because deletion itself
is irreversible. No deletion command is pre-authorized by this document.

### Tier A — lowest-risk disposable or verified redundant artifacts

Combined maximum recovery if every Tier A row is approved:
**3,266,073,318 bytes** (about 3.27 GB decimal / 3.04 GiB).

| ID | exact path and measured size | verification and dependencies | space-recovery action / restoration method | deletion risk / required precondition |
|---|---|---|---|---|
| SR-001 | `C:/Users/peterson/AppData/Local/Temp/windsurf-stable-user-x64` — **334,134,320 bytes**, 1 file | contains only `WindsurfSetup-stable-fd34b432f577cc995a45a16b9f07301b287dc589.exe`, an update installer downloaded 2026-12-10 | let the Windsurf updater download the installer again, or download Windsurf manually | may cancel or force re-download of a pending Windsurf update; approve only when no Windsurf installer/update is running |
| SR-002 | `C:/Users/peterson/AppData/Local/Temp/vscode-stable-user-x64` — **260,070,947 bytes**, 3 files | contains `CodeSetup-stable-c1c08d4bc39acf595a956a93846b9cd257d466af.exe`, `.flag` and `update-metadata.json`; metadata identifies VS Code 1.150.0 and sha256 `1161ab3a843639b8551f28cd0b2c054dbb8da76efcb19dc313f01aa6485fc105`; installed `Code.exe` already reports ProductVersion 1.150.0, so this is post-update installer residue rather than the active application | let the VS Code updater download the installer again using the preserved public update metadata, or download VS Code manually | low; removes a redundant installer and forces re-download only if VS Code must be reinstalled, but still approve only when no VS Code installer/update is running |
| SR-003 | `C:/Users/peterson/AppData/Local/Programs/Microsoft VS Code/661626d0e7` — **886,127,691 bytes**, 3,291 files | previous VS Code 1.148.0 application-resource tree; current update tree `c1c08d4bc3` is version 1.150.0, matches the downloaded update commit prefix, and current `Code.exe` reports ProductVersion 1.150.0 | reinstall or repair VS Code; the current version remains in `c1c08d4bc3` and the installer can be re-downloaded | removes the prior version rollback copy; manual deletion while VS Code or its installer is active can break the install, so close VS Code and verify `c1c08d4bc3` still exists first |
| SR-004 | `C:/Users/peterson/AppData/Local/Programs/Microsoft VS Code/old_Code.exe` — **236,933,952 bytes**; `old_Code.VisualElementsManifest.xml` — **398 bytes** | explicitly renamed prior outer executable/manifest; `old_Code.exe` reports ProductVersion 1.148.0 while current outer `Code.exe` reports ProductVersion 1.150.0 | reinstall or repair VS Code if rollback is ever needed | removes prior-version rollback launcher; close VS Code/installer and verify current `Code.exe` exists first |
| SR-005 | `C:/Users/peterson/.local/bin/claude.exe.old.1781621730603` — **245,856,928 bytes** | updater backup; sha256 `408ddf27d45fc6b6516843c0513072bc0f474d7bface60ae8bbbc633bef9feb2`, byte-identical to archived version 2.1.177; current `claude.exe` sha256 `8e82516a82511cb321f3aabe696e5fa6a318c43c2a74d657b867d70adf5e699b` and is byte-identical to version 2.1.178 | reinstall or update the Claude CLI; 2.1.177 remains unless SR-006 is also approved | removes one rollback copy of Claude 2.1.177; verify current Claude CLI starts before deletion |
| SR-006 | `C:/Users/peterson/.local/share/claude/versions/2.1.177` — **245,856,928 bytes** | archived prior Claude version; sha256 is identical to SR-005 and differs from current 2.1.178 | reinstall Claude CLI or re-download that version if rollback is required | removes the other rollback copy of Claude 2.1.177; do not approve together with SR-005 unless losing 2.1.177 rollback is acceptable |
| SR-007 | `C:/Users/peterson/.local/share/claude/versions/2.1.150` — **234,248,864 bytes** | older archived Claude version; sha256 `904de86d9f93b753fb00c7536b36fa47e552a18832471b40ad3193b49a878df8`; current verified version is 2.1.178 | reinstall Claude CLI or re-download the older version if ever required | removes rollback to a much older CLI version; verify current Claude CLI starts before deletion |
| SR-008 | `C:/Users/peterson/.windsurf/extensions/ms-vscode.powershell-2025.2.0-universal` — **315,808,549 bytes**, 288 files | duplicate older PowerShell extension; newer `ms-vscode.powershell-2025.4.0-universal` exists and `extensions.json` marks 2025.4.0 as updated | reinstall the PowerShell extension from the marketplace; Windsurf can also regenerate extension metadata | may remove rollback/fallback extension version and can require restarting/reinstalling the extension; close Windsurf first |
| SR-009 | five stale Devin VSIX download files in `C:/Users/peterson/AppData/Roaming/devin/CachedExtensionVSIXs`: `.1f908aca-98e2-4d8d-91b6-a145fa5adef3` **8,898,865 bytes**, `.4c688fb8-8c1b-4dea-8afc-50466b38a7c9` **11,525,303 bytes**, `.76100ae6-ff6b-4f4c-a467-23d40be06ade` **64,260,544 bytes**, `.8816c0a2-835b-4c6b-8362-64ad6eba9c82` **22,257,848 bytes**, `.ea663a3a-4dda-4e8e-80e3-33d1639f13c9` **71,011,968 bytes** — combined **177,954,528 bytes** | dot-prefixed UUID files with mtimes from 2026-08 through 2026-10; each starts with ZIP magic but fails `zipfile.is_zipfile`, verifying incomplete VSIX downloads rather than usable extension archives or session history | Devin/VS Code can re-download extensions from the marketplace | may force extension re-download; close Devin before deletion and do not touch `sessions.db` or other Devin state |
| SR-010 | `C:/Users/peterson/AppData/Roaming/devin/CachedExtensionVSIXs/.trash/ms-python.python-2026.14.0-win32-x64` — **9,195,399 bytes** | already inside Devin's `.trash` cache location; cached extension installer, not session history | Devin/VS Code can re-download the extension | low, but still application-managed; close Devin before deletion |
| SR-011 | four old files under `C:/Users/peterson/.codeium/windsurf/implicit`: `2ae4f2e1-db05-46ed-81d6-7e143cc7dc83.f7b2d79d-1aa8-4e28-86ff-d41984a5f00e.tmp` **21,377,017 bytes**, `9b9cd995-4555-4d8c-bfe2-42e29ed354c8.0300297f-cdec-44fd-9ae8-aaa829f45e79.tmp` **49,951,958 bytes**, `9b9cd995-4555-4d8c-bfe2-42e29ed354c8.9e4eb713-94e7-4b10-8e87-7a067d566c25.tmp` **49,953,012 bytes**, `becaf1c3-80f8-4a1e-9614-e03373aac86d.33621ad0-74ea-49f4-8438-67a4ef564328.tmp` **2,204,849 bytes** — combined **123,486,836 bytes** | explicit `.tmp` files last modified 2025-09-25 through 2026-02-09 | Windsurf/Codeium can recreate temporary data; no user document recovery is expected | possible loss of stale autocomplete/upload temporary state; contents were not inspected for privacy, so the operator must accept unknown temporary-content loss; close Windsurf before deletion |
| SR-012 | four pip interrupted-install residue directories in shared Python `site-packages`: `~gboost` **83,091,968 bytes** containing only `lib/xgboost.dll`; `~rch` **382,976 bytes** containing only `univariate/recursions.cp313-win_amd64.pyd`; `~aml` **263,680 bytes** containing only `_yaml.cp313-win_amd64.pyd`; `~ebsockets` **11,776 bytes** containing only `speedups.cp313-win_amd64.pyd` — combined **83,750,400 bytes** | tilde-prefixed names are not importable Python package names; canonical `xgboost`, `arch` and `websockets` files exist; PyYAML is installed and the residue is optional accelerator residue | reinstall the affected packages (`xgboost`, `arch`, `PyYAML`, `websockets`) if a package-manager verification later reports damage | low, but removal is manual site-packages surgery; approve only when no pip/python package operation is active |
| SR-013 | `C:/Users/peterson/AppData/Local/pip/cache` — **14,150,630 bytes**, 44 files | pip download/cache directory | space recovery: `python -m pip cache purge`; restoration: pip re-downloads packages as needed | no dependency loss, but future installs may need network/time; no pip operation may be active |
| SR-014 | `C:/Users/peterson/AppData/Local/npm-cache` — **18,105,305 bytes**, 75 files | npm cache directory | space recovery: `npm cache clean --force`; restoration: npm re-downloads packages as needed | no dependency loss, but future installs may need network/time; no npm operation may be active |
| SR-015 | `C:/Users/peterson/AppData/Local/Temp/pytest-of-peterson` — **68,684,717 bytes**, 1,460 files | pytest temporary directory | pytest recreates it on future runs | deleting during a test run can fail tests or lose diagnostic artifacts; approve only when no pytest/python test process is active |
| SR-016 | `C:/Users/peterson/AppData/Local/Temp/devin.exe-overflows` — **11,706,926 bytes**, 8,766 files | transient terminal-output overflow directory, currently active because this Devin session is running | Devin CLI recreates it as needed | deleting during this active session can lose current command-output diagnostics and is not safe until Devin CLI is closed |


Highest-confidence first approval subset: **SR-002, SR-003, SR-004,
SR-005, SR-006, SR-007, SR-009, SR-012, SR-013 and SR-014**. These are
post-update installer/application residue, hash-verified redundant Claude
binaries, verified incomplete VSIX downloads, pip residue, and package
caches. Combined measured recovery: **2,403,056,571 bytes** (about 2.40 GB
decimal / 2.24 GiB). SR-001 and SR-010 are also strong candidates but are
left outside the first subset because the Windsurf installer's current
update state is less completely verified and Devin should be closed before
cache-trash removal.

### Tier B — larger rebuildable dependency environments, conditional rather than lowest-risk

These are not recommended for the first cleanup batch even though they are
largely rebuildable. They can break working applications until recreated,
and exact recovery depends on package locks or a freeze export. Combined
maximum recovery if every Tier B row is approved: **6,530,625,488 bytes**
(about 6.53 GB decimal / 6.08 GiB).

| ID | exact path and measured size | verification and dependencies | space-recovery action / restoration method | deletion risk / required precondition |
|---|---|---|---|---|
| SR-101 | `C:/Users/peterson/aean-v1-venvtest` — **896,346,187 bytes**, 31,001 files | standalone virtualenv with only `Include`, `Lib`, `Scripts`, `share`, `pyvenv.cfg`; no source checkout; no checkpoint/research evidence found in a read-only scan beyond normal package test fixtures | before deletion, export `Scripts/python.exe -m pip freeze` outside the venv; recreate a Python 3.11 venv and install that freeze or the authoritative project requirements | medium: no authoritative requirements file was found inside the standalone venv, so exact recreation requires a freeze export; operator must confirm this test environment is unused |
| SR-102 | `C:/Users/peterson/aean-clean-checkout/.venv` — **688,402,616 bytes**, 21,809 files | virtualenv inside a source checkout; top level is standard venv material; checkout contains `requirements.lock.txt`; no research evidence found beyond normal package fixtures | close processes using it; recreate a Python 3.11 virtualenv and run `python -m pip install -r requirements.lock.txt` from `aean-clean-checkout` after reviewing its editable git dependencies | medium: breaks that checkout until rebuilt; do not delete the checkout itself because it has untracked material |
| SR-103 | `C:/Users/peterson/trading bot-merge-six/.venv` — **1,505,385,227 bytes**, 42,255 files | virtualenv only; project has `requirements.txt`, `pyproject.toml` and `poetry.lock`; scan found package fixtures, not separate research evidence, but manual packages may exist | before deletion, export pip freeze; README recovery path is `python -m venv .venv` then `pip install -r requirements.txt` in `trading bot-merge-six`, with `poetry.lock` available for review | medium-high: breaks the trading project until rebuilt; never delete `var`, `alphaalgo_data`, source, logs or research evidence |
| SR-104 | `C:/Users/peterson/AppData/Local/hermes/hermes-agent/venv` — **3,191,712,401 bytes**, 89,355 files | Hermes dependency environment; `pyproject.toml` and `uv.lock` exist; scan found only package fixture-like data files, but also editable-install links for Hermes/trading tooling | documented recovery path in `hermes-agent/README.md` is `uv pip install -e ".[all,dev]"` after recreating/entering the venv; verify Hermes before deletion | high operational impact: breaks Hermes and dependent editable tooling until rebuilt; do not delete Hermes auth/config/state/history |
| SR-105 | `C:/Users/peterson/AppData/Local/hermes/hermes-agent/node_modules` — **248,779,057 bytes**, 19,520 files | Node dependency tree; `package-lock.json` exists | run the Hermes project's documented npm workspace install workflow, or `npm ci` where appropriate, after verifying the correct Node version | medium-high: breaks Hermes Node components until reinstalled; requires network and correct Node version |

### Explicitly excluded from this approval list

- `C:/Users/peterson/AppData/Roaming/devin/cli/sessions.db`, its WAL/SHM
  files, Devin summaries/logs and session locks.
- `C:/Users/peterson/AppData/Roaming/devin/CachedData` for now: it may be
  cache-like, but it is active application-managed state and needs separate
  verification while Devin is closed.
- All Chrome/Edge/Firefox profile data, including cache directories in this
  cleanup round, because the operator instruction says to preserve browser
  user data.
- AEAN and AlphaAlgo source, raw datasets, research evidence, checkpoints,
  evaluation artifacts, venture ledgers, private communications and Git
  history.
- Windows, Program Files, pagefile, hibernation, Recycle Bin and installed
  global Python packages such as TensorFlow. Those require separate operator
  decisions and are not represented as low-risk disposable cleanup.

## Controlled storage-recovery execution (2026-12-13)

Execution checkpoint: `9a0d143e1dae864c3d257ecdde2901e8dbab5278`.
The operator approved exactly **SR-002, SR-005, SR-007, SR-009, SR-013 and
SR-014**, explicitly kept **SR-006**, and left every unmentioned row in KEEP
state. No other cleanup row was executed.

### Agent-side execution result

| row | result | measured bytes removed | post-execution state |
|---|---:|---:|---|
| SR-002 | completed | 260,070,947 | exact VS Code installer-residue directory absent |
| SR-005 | completed | 245,856,928 | exact Claude updater-backup file absent |
| SR-007 | completed | 234,248,864 | exact Claude 2.1.150 archive absent |
| SR-013 | completed through `python -m pip cache purge` | 14,149,965 | pip cache reduced to 665 bytes of post-purge metadata/residue |
| SR-014 | completed through `npm cache clean --force` | 16,892,221 | npm cache reduced to 1,214,052 bytes of post-clean cache/log residue |
| SR-009 | **not removed agent-side** | 0 | all five files remain because Devin is running; see operator-only instructions below |
| SR-006 | explicitly kept | 0 | still present, 245,856,928 bytes, sha256 `408ddf27d45fc6b6516843c0513072bc0f474d7bface60ae8bbbc633bef9feb2` |

Direct measured recovery from completed rows: **771,218,925 bytes**
(about 771 MB decimal / 735.5 MiB). The approved but unexecuted SR-009 row
remains worth **177,954,528 bytes** if its preconditions still hold when
Devin is closed. The small difference from the recorded approval maximum is
post-clean package-cache residue, not an additional approved cleanup target.

Filesystem free space after the agent-side cleanup verification was
**7,682,846,720 bytes** with C: 93.97% used; RAM available was
**1,290,821,632 bytes** with RAM 84.8% used. Free-space movement on this
workstation is noisy because unrelated user/system processes were active;
therefore the direct measured bytes above, not a before/after filesystem
delta, are the reliable recovery figure.

### Operator-only SR-009 instructions

Do **not** run this while Devin is open. Closing Devin will terminate the
agent session, so this row is deliberately operator-only. After closing all
Devin windows/processes, open a separate PowerShell terminal and run the
following validation-guarded commands exactly. They verify filename, byte
length and SHA256 before removal, skip any changed file, and do not touch
`sessions.db`, `.trash`, CachedData or any other Devin state:

```powershell
if (Get-Process -Name Devin -ErrorAction SilentlyContinue) {
    throw "Devin is still running. Close all Devin processes before running SR-009 cleanup."
}

$base = Join-Path $env:APPDATA 'devin\CachedExtensionVSIXs'
$expected = @{
    '.1f908aca-98e2-4d8d-91b6-a145fa5adef3' = @{ Bytes = 8898865;  Sha256 = 'faa6cce3d7fe170aeb36f29230cc52aba4084ba55346e586779bdaf0632ae579' }
    '.4c688fb8-8c1b-4dea-8afc-50466b38a7c9' = @{ Bytes = 11525303; Sha256 = 'cadea400bc05ae99e045a1aa3773a6d66a82d1f74866b308471ec6667d2b2c8e' }
    '.76100ae6-ff6b-4f4c-a467-23d40be06ade' = @{ Bytes = 64260544; Sha256 = '9ad79d59bd3742be6602e1e4b6716721e6d827b616782e0e0341dbd9001dc308' }
    '.8816c0a2-835b-4c6b-8362-64ad6eba9c82' = @{ Bytes = 22257848; Sha256 = '96d23d7c0ece4724ea749047d9a7aa7aec6a988bd6d92ba7b787402356e5c351' }
    '.ea663a3a-4dda-4e8e-80e3-33d1639f13c9' = @{ Bytes = 71011968; Sha256 = '4b850680c7e2d6d61d92f8ecc11d8c8f235c94e99a765c33308c180351b1d559' }
}

$recovered = 0
foreach ($entry in $expected.GetEnumerator()) {
    $path = Join-Path $base $entry.Key
    if (-not (Test-Path -LiteralPath $path -PathType Leaf)) {
        Write-Host "SKIP missing: $path"
        continue
    }
    $file = Get-Item -LiteralPath $path
    if ($file.Length -ne $entry.Value.Bytes) {
        Write-Warning "SKIP changed size: $path"
        continue
    }
    $actual = (Get-FileHash -LiteralPath $path -Algorithm SHA256).Hash.ToLowerInvariant()
    if ($actual -ne $entry.Value.Sha256) {
        Write-Warning "SKIP changed hash: $path"
        continue
    }
    Remove-Item -LiteralPath $path -ErrorAction Stop
    if (-not (Test-Path -LiteralPath $path)) {
        $recovered += $entry.Value.Bytes
        Write-Host "REMOVED $($entry.Key) ($($entry.Value.Bytes) bytes)"
    }
}
Write-Host "SR-009 recovered bytes: $recovered"
```

If any row reports changed size/hash, leave it in place and re-inventory
rather than forcing deletion. Extensions can be re-downloaded; the deletion
itself is not undoable.

### Post-cleanup verification

Measured after the completed rows:

- AEAN Git object check: `git fsck --full --no-dangling` exited 0.
- Focused activation/research-registry regression: **36 passed in 19.60s**
  using `tests/test_activation_review_packages.py`,
  `tests/test_research_dependency_graph.py`,
  `tests/test_research_swarm_registry.py`,
  `tests/test_bottleneck_architecture_registry.py`,
  `tests/test_neural_research_program_specs.py` and
  `tests/test_prospective_activation_controls.py`.
- AEAN constitution verifier exited 0; `scripts/program_status.py` exited 0.
- Protected artifact hashes were unchanged for the neural checkpoint,
  external-clarification communication file, reviewer-recruitment file,
  neural activation cycle report, independent-review package, CAUSEE public
  copy, canonical verdict and evaluation baselines.
- Python 3.11.15 and pip 24.0 remained functional; imports passed for
  `numpy`, `yaml`, `websockets`, `arch` and `xgboost`.
- Claude CLI remained functional: `2.1.178 (Claude Code)`, exit 0.
- VS Code remained functional through `bin/code.cmd --version`: `1.150.0`,
  commit `c1c08d4bc39acf595a956a93846b9cd257d466af`, `x64`, exit 0.
- Governance state remains `NO_QUALIFIED_ARCHITECTURE` and
  `BLOCKED_EXTERNAL_EVIDENCE_AND_AUTHORIZATION`; the frozen gate remains 0
  verified eligible decisions and 0 verified eligible ventures toward 500/20.
- Neural training remained inactive, production remained unchanged, no
  external communications were sent and additional spending remained $0.

The full repository test suite was not run; no full-suite pass is claimed.
