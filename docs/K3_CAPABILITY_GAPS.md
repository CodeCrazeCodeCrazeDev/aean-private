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
