# AEAN research intelligence

The engine now has three connected jobs: find outside evidence, reconstruct the **publicly described** design of a selected target, and turn a reported weakness into a falsifiable improvement proposal. It does not claim to recover undisclosed model internals or to improve a model merely by reading about it.

## Workflow

```mermaid
flowchart LR
    Q[Question and falsifier] --> S[Search public sources]
    S --> R[Retrieve dated text snapshots]
    R --> D[Public design dossier]
    D --> C[Reported claims / inferences / unknowns]
    C --> W[Review a reported weakness]
    W --> I[Propose an inversion]
    I --> E[Baseline and locked evaluation plan]
    E --> O[Operator review]
    O --> T[Separate experiment and independent evidence review]
```

This implementation performs the public read and proposal stages. Experiment execution, weight downloads, training, account access, creator contact and paid model calls are not enabled by it. The current proposal budget is zero new spending.

## Search

From `C:\Users\peterson\aean`:

```powershell
python -B scripts/research_web.py --question "What public evidence explains SmolLM2 and its limitations?" --query SmolLM2 --provider github --provider arxiv --provider huggingface --max-sources 6 --max-seconds 150
```

| Source | Discovery and reading | Evidence boundary |
|---|---|---|
| GitHub | Public repository search, decoded README, Git blob SHA | README claims, not executed code or replicated results |
| arXiv | Atom search, versioned abstract, authors and publication date | Abstract only; no claim of full-paper review |
| Papers | Existing Crossref bibliographic discovery, supplied public HTML/text articles | Metadata and full text are different; PDF extraction is not implemented |
| Hugging Face | Public model search and metadata; targeted README/config reads | Version and license when available; no weights or inference |
| Creators | Supplied public articles, project pages and release notes | Observe published work; no private accounts or contact |
| Frontier models | Operator-selected public model/developer pages and papers | “Frontier” is a target label, not a verified ranking |

Existing Wikipedia and optional Bing RSS discovery remain available. Use explicit URLs for a particular developer or creator; general-web RSS availability is not guaranteed. No new source is inferred to be independent merely because its domain differs.

Search follows the [GitHub repository-search API](https://docs.github.com/en/rest/search/search#search-repositories), [arXiv API manual](https://info.arxiv.org/help/api/user-manual.html), and [Hugging Face Hub API](https://huggingface.co/docs/hub/api). README decoding follows [GitHub's contents API](https://docs.github.com/en/rest/repos/contents#get-a-repository-readme). GitHub reads are spaced by at least 6.1 seconds per client; arXiv by 3.1 seconds. These are per-client controls: operators running multiple processes or machines must coordinate the shared limits in the [arXiv API terms](https://info.arxiv.org/help/api/tou.html). Rate-limit/exhaustion responses defer the origin; no automatic retry loop is used.

## Observe and reconstruct the public design

```powershell
python -B scripts/research_observe.py --kind model --target HuggingFaceTB/SmolLM2-135M
python -B scripts/research_observe.py --kind repository --target huggingface/smollm
python -B scripts/research_observe.py --kind paper --target 2502.02737
python -B scripts/research_observe.py --kind creator --target https://huggingface.co/blog/smollm
python -B scripts/research_observe.py --kind frontier-model --target https://www.anthropic.com/research/constitutional-ai-harmlessness-from-ai-feedback
```

Each command opens a contract unless `--contract-id` is supplied. Additional `--url`, `--provider` and `--query` arguments can add corroborating or opposing material within the same request/source/time limits. Source-domain restrictions on an existing contract remain binding. `--refresh` creates fresh source snapshots.

The model observation plan reads only metadata, README and config. Hugging Face resolve-cache redirects retain the model-card/config classification and commit identifier. Mutable URLs without a version remain explicitly version-unknown. A repository's README SHA is a **blob SHA**, not a claim that a complete repository commit was inspected. Licenses remain unknown unless supplied in retrieved metadata; a model license does not automatically cover every linked dataset or dependency.

The dossier provides:

- Source inventory with coverage, dates, versions, hashes, report states and retrieval failures.
- Source-reported configuration fields, such as architecture and context configuration, where a config/metadata document actually supplies them.
- A design map covering purpose, architecture, training, data, evaluation, deployment and limitations.
- Explicit `reported`, `inferred` and `unknown` claims. Inferences require a rationale and alternatives; every reported/inferred claim requires an exact quotation from an intact, in-scope snapshot.
- Limitation-section excerpts as review candidates. A heading match is not a measured failure.
- Weakness-inversion proposals with no fabricated outcome.

No hidden LLM or paid API writes these conclusions. The dossier extracts public configuration and evidence candidates deterministically; a reviewer records substantive claims and proposed mechanisms. All ordinary web reports remain draft until the existing independent-verification workflow evaluates them. A dossier's source snapshot can be intact while its factual claim remains unverified.

## Weakness inversion

The reasoning pattern is:

**Reported weakness → possible cause and alternatives → proposed intervention → useful benefit → matched baseline → held-out test → falsifier → tradeoffs and stop rule.**

Example: a creator reports unsupported answers. Hypothesis: grounding answers in supplied evidence and abstaining when evidence is missing could improve support. The experiment compares the original workflow and the proposed workflow on identical held-out questions, scoring supported answers, false claims and abstentions. The source report is not a measurement of your deployment; the baseline still must be collected. A gain in factual support may also reduce answer coverage.

To record reviewed analysis, create a JSON file containing `claims` and/or `weakness_inversions`, then reopen the existing dossier:

```powershell
python -B scripts/research_observe.py --target-id 1 --spec reviewed-analysis.json
python -B scripts/research_observe.py --target-id 1
```

Both commands are offline. Use the same `--db` and `--venture` as the original observation if they were overridden. A claim object contains `aspect`, `status`, `statement`, `citations` and optional `rationale`. Each citation contains `source_id`, an exact `quote` of at most 25 words, and optional `relation` (`supports`, `opposes`, `context`). Use short quotations and your own paraphrases.

A weakness-inversion object requires `weakness`, `citations`, `mechanism`, `intervention`, `benefit`, `baseline`, `metric`, `success_rule`, `falsifier`, `evaluation_set`, `holdout_rule`, `stop_rule`, `tradeoffs`, and optional `budget_cap` (only zero accepted). Proposed mechanisms remain hypotheses. Baseline text may explicitly say a measurement is pending; the proposal cannot represent that as an observed result.

All proposals stay `proposed`, with `result: null` and `execution: requires_operator_review`. No transition to success is implemented here. If a source is quarantined, rejected, changed or corrupted, its dependent claims/proposals become `needs_review` on reopening. Ownership and contract checks prevent cross-venture/run citations and edits to closed contracts. JSON specs are operator input, not executable commands; each record commits separately, so inspect CLI errors before retrying an entire batch.

## Files and integration

- `ops/research_sources.py`: provider parsing, API route boundaries, public target plans.
- `ops/research_observer.py`: persistent targets, design claims, configuration map and inversion proposals.
- `ops/web_research.py`, `ops/public_web.py`: common acquisition, snapshots, cache, robots and transport limits.
- `scripts/research_web.py`, `scripts/research_observe.py`: local entry points.
- `ResearchEngine.observer()`: Python integration; `observe`, `create`, `record_claim`, `invert_weakness`, `dossier`.
- New SQLite tables: `research_targets`, `design_claims`, `weakness_inversions`; additive `web_sources.metadata_json` migration preserves existing snapshots.

Defaults remain `data/public-research.db` and `data/research-output`; use `--db` and `--output` for isolated runs. `dossier-N.json` and `.md` reopen without network requests.

```powershell
python -B -m pytest tests/test_research_observer.py tests/test_public_research.py tests/test_operator.py tests/test_customer_workflow.py -q -p no:cacheprovider
```
