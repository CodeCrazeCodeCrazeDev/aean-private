# K3 capability gaps — requested additions and their honest status

Each row: desired capability -> approach taken in this repo -> what is
actually provided vs. what remains unproven. Evidence labels per
`ai-entrepreneur-direction.md`: `[MEASURED]` verified locally,
`[REPO]` in code, `[NOT RUN]` needs operator input.

## 1. Stronger reasoning and coding — authorized endpoint / compatible weights

- `aean/weights.py::ExternalK3Provider` — model name configurable (`AEAN_K3_MODEL`, e.g. `kimi-k3.1-pro`), `effort` field passed through. Refuses without `AEAN_K3_ENDPOINT`; operator approval required. `[REPO]`
- MoonViT-V2 real weights already ported (`aean/moonvit.py` + `data/moonvit_v2.safetensors`). Text weights remain unextractable (2.8T, incompatible, hardware-bound). `[MEASURED]`
- Caveat stands: similar architecture ≠ trained ability. `[REPO]`

## 2. Image and video understanding — trained model / compatible local runtime

- `MediaStack` now supports `cfg.moonvit_path`: real 448M-param K3 vision tower produces the tokens; an **untrained** 7168→d_model adapter bridges to the backbone. Pretrained features in, random projection out until trained. `[MEASURED]` (448M params loaded, finite forward)
- Small local encoders remain the fallback when `moonvit_path=None`. They do not establish comparable understanding.

## 3. Long-document analysis — supported long context / better retrieval

- `aean/longctx.py::encode_windows` — windowed encoding + pooling. `[MEASURED]`
- `aean/retrieval.py` — `LocalCorpus`/`EmbeddingCorpus` for source selection before reading. `[REPO]`
- Not provided: real 1M-token attention. Windowed ≠ long-context quality.

## 4. Adjustable reasoning effort — effort settings / time & call limits

- External: `ExternalK3Provider.generate(effort=...)` passes the setting through to a capable endpoint. `[REPO]`
- Local: `run_workflow(max_turns=, max_new=, tool_call_limit=)` — explicit work bounds recorded in the result's `effort` field. A local "high effort" setting still needs evaluation. `[MEASURED]`

## 5. Long-running tool workflows — documented patterns / licensed code

- `aean/toolcall.py::run_workflow` — multi-turn loop: generate → execute approved tools → feed results back → repeat until no calls or limits. Errors flow back as tool results; stops are reported (`no_more_calls`/`limit`/`no_tokenizer_feedback`). Sits on `ops.adapters` + kernel permission gates. `[MEASURED]`

## 6. Research and business evaluation — reproduced methods + withheld cases

- `eval/agent_eval.py` — preregistered cases (`expect_tools`, `expect_substrings`), dev/heldout split reported separately, pass-rate output. Vendor scores cannot transfer; heldout tuning invalidates the split by design. `[REPO]`

## 7. Efficient inference — published techniques / licensed implementations

- Already in repo: KDA/MLA inference caches, chunked delta rule, `quant.py` (fake-quant for QAT experiments), `bench.py` for measurement. `[MEASURED]`
- Remaining: real quantization deployment (MXFP4 packed), flash-attention kernels — not applicable at this scale/hardware without measurements.

## Local-model capability battery (Nov 2026)

`eval/local_model_battery.py` + `scripts/local_model_battery.py`.
Two artifacts, kept separate on purpose:

- `data/local_model_battery.json` — historical floor run on
  **random-initialized** weights (no pretrained tokenizer).
- `data/local_model_battery_stage0.json` — 2026-11-06 run on the real
  checkpoint `data/lm_baseline/stage0.pt` (300 steps, lm_loss 2.68,
  bundled ByteBPE vocab 256, sha256 pinned in the report), 1455 s wall
  on this co-tenanted box. **The real checkpoint still floors on every
  generation task** — trained loss < random is not useful behavior.

Measured on the stage-0 run (`[MEASURED]`, deterministic arms under the
post-2026-11-06 reader/adapter code):

- **Tool use**: scripted non-neural arm 11/11 cases (1.0 non-vacuous);
  stage-0 model 0 emitted tool calls, non-vacuous pass 0/9 — identical
  floor to random init.
- **Permission refusal**: verified independent of fluent text —
  unapproved `run_python` -> `needs_approval`, approved -> executed,
  unknown tool -> `unknown_tool`, path escape -> `error`. A generated
  call is never authority.
- **Document QA** over real on-disk docs: lexical retrieval recall 1.0
  vs stage-0 embeddings 0.1/0.1. Rules reader: answer accuracy 0.75,
  abstains-when-required 1.0, answers-when-answerable 1.0, citation
  fidelity 1.0. Model: 0.0 accuracy, 0 citations emitted, 0 required
  abstentions — it generates text, not answers.
- **Conflict surfacing**: FIXED — the reader now expands coverage for
  quantitative questions so every doc making an on-topic numeric claim
  is retrieved, then surfaces conflicting same-unit values with citing
  docs (`conflict_surfaced` 0.0 -> 1.0: "448m [CAPABILITY_REGISTER.md,
  K3_CAPABILITY_GAPS.md] vs 401m [KIMI_K3_BACKBONE.md]"). Mechanism:
  glued-unit claims grouped by unit; bare numbers cannot ground a
  same-quantity disagreement.
- **Structured recommendation**: rules adapter 0.25 -> 1.0 accuracy at
  1.0 compliance. The old baseline could only emit propose/abstain —
  it floored on vocabulary, not decisions. `RulesAdapter` now delegates
  to the shared `workflow_eval.gate_decision` stack, `kill` was added
  to the contract action set, and case labels map to contract actions
  via `LABEL_TO_ACTION` (approve→propose). Caveat: the 8 synthetic
  cases encode the same gates, so rules=1.0 means the machinery is
  consistent — the model bar is now honestly the full stack, not a
  strawman. Fresh cases are needed for a blind comparison claim.
  Stage-0 model: 0.0 accuracy / 0.0 compliance (unparseable output).
- **Vision pathway** `[MEASURED]` 2026-11-07 (bf16 weights,
  `data/vision_probe_result.json`): probe on real MoonViT features 1.0,
  through untrained adapter 0.933, through trained adapter 1.0 on a
  synthetic 4-class texture/channel task — pathway sanity confirmed,
  adapter is trainable. **Not measured and unclaimed**: real image
  understanding (caption/VQA on licensed data). The int8 path
  (`scripts/moonvit_int8_convert.py` + `load_moonvit_int8`) is now
  blocked on DISK, not RAM — conversion needs ~450 MB and the drive
  has <60 MB free (2026-11-12); operator dispositions pending in
  `docs/OPERATOR_INBOX.md`.
- **Machine cost** `[MEASURED]` (stage-0 run): 2.24 M total params;
  65 tok/s forward; 3.05 s per 32-token greedy decode; 243 MB peak
  working set; 1 torch thread; 1455 s wall. A co-tenancy caveat
  applies: identical work has slowed 2-20x on this box.
- **Replication** `[MEASURED]`: a second independently trained
  checkpoint (`data/text_lm_v0.pt`, 200 steps on ~110K licensed
  repo-local tokens, loss 5.3) reproduces the floor on the same
  battery (`data/local_model_battery_trained.json`, 683 s): 0 emitted
  tool calls, degenerate token loops (`jserve.jserve…`), 0 answers /
  citations / abstentions. Two checkpoints, same verdict — light
  training changes the loss, not the behavior.
