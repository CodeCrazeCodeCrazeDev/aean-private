# Public research engine

AEAN's existing research contracts, hypotheses and evidence graph now connect to a public web acquisition layer. This is a local, no-key research workflow. It searches, reads allowed public pages, preserves evidence snapshots, and produces a cited brief. Retrieved text is not automatically accepted as truth.

## Run it

From `C:\Users\peterson\aean`:

```powershell
python scripts/research_web.py --question "What evidence links response speed to customer bookings?" --decision "Choose a callback experiment" --query "customer response time service bookings" --max-sources 4
```

Defaults: Wikipedia background search plus Crossref publication discovery, up to 4 sources, 20 HTTP requests including robots/redirects, 512 KB per response, a 10-second per-request setting and a 90-second run setting. Run limits are checked before requests and during response reads; OS DNS resolution and individual blocking operations can delay a wall-clock stop. Policy values have hard configuration ceilings.

No paid API, subscription, model service or new dependency is required. Existing internet access still has its normal costs. The CLI invocation authorizes only `tool:public_web` at level 1 for the named local venture. It grants no messaging, spending, deployment or account access. Kernel budget cap zero remains uncapped; the public client is bounded by explicit request/byte/time/source limits and cannot call paid authenticated APIs.

For supplied sources only, without a search:

```powershell
python scripts/research_web.py --question "How should a crawler respect robots rules?" --url https://docs.python.org/3.11/library/urllib.robotparser.html --url https://www.rfc-editor.org/rfc/rfc9309.html --max-sources 2
```

Use `--allow-domain example.org` repeatedly to narrow page sources. The allowed list is also saved on new research contracts, and subsequent runs cannot widen a structured contract domain list. Search API endpoints are separately fixed; an allowed-page-domain restriction does not disable discovery APIs. Existing free-text contract scope/stop-rule prose is retained for human review, not interpreted as executable policy.

Available discovery providers:

- `--provider wikipedia`: encyclopedia/background leads, not independent primary proof.
- `--provider crossref`: bibliographic metadata and DOI leads, not guaranteed open full text or study quality.
- `--provider bing-rss`: optional general-web RSS discovery. Its availability and robots rules can change; blocked/invalid results are reported, never fabricated.
- `--provider github`, `--provider arxiv`, `--provider huggingface`: public repository README, versioned paper-abstract, and model-metadata discovery. See [research intelligence](RESEARCH_INTELLIGENCE.md) for public design dossiers, model-card/config reading and weakness inversion.

Repeat `--query` for up to three explicit queries, including counterevidence. Without explicit queries, the engine plans the contract question and a limitations/counterevidence query. Explicit URLs take priority in the acquisition queue. Discovery providers are interleaved rather than allowing one index to consume every source slot; identical extracted content is deduplicated within a run. Different domains are not assumed independent.

## How I designed the engine

```text
decision + question + falsifiers + allowed sources + limits
                       |
              bounded query plan
                       |
       search leads / operator-supplied URLs
                       |
       public GET + robots + redirect checks
                       |
        visible text + source metadata
                       |
    dated, hashed body and text snapshots
                       |
       unverified source-linked reports
                       |
 cited brief + unknowns + opposing-evidence work
                       |
 independent review -> explicit evidence graph links
                       |
     existing ResearchEngine synthesis / decision
```

I separate discovering a link, retrieving a document, confirming what the document says, and verifying a real-world claim. A search snippet is only a lead. A successful GET does not prove relevance, correctness, independence, causality or current applicability. The source report remains `reported_by_source` and `draft`; its legacy numeric confidence is zero as an unassessed placeholder, not a calibrated probability.

The initial brief is deterministic, with short topic-related source quotations, dates, links, hashes, report states, gaps and next steps. It does not use a hidden LLM/API to invent a synthesis. The existing hypothesis engine can synthesize supported, refuted and contested positions after independent evidence review. Both default mechanical and local lexical verifiers defer new `web:` artifacts; a matching quote or checksum alone cannot automatically verify a factual web claim. The user/operator may separately verify a claim using the existing registered independent-verifier protocol, and link it as supporting or opposing a hypothesis.

## Storage and inspection

Default database: `data/public-research.db`. Briefs: `data/research-output/research-N.json` and `.md`. Use `--db` and `--output` to choose locations.

- `web_runs`: contract, task, queries, providers, policy, request count, completion/failure state.
- `web_hits`: unverified discovered links and snippets.
- `web_sources`: requested/final URL, HTTP status, body/text snapshot, SHA-256 hashes, source date if present, retrieval time, flags, cached-source reference, artifact and report IDs.
- Existing `artifacts`, `reports`, `events`, `tasks`, and `tool_receipts` retain the ordinary operator audit trail.

`known_at` is the time this copy was retrieved, not the date the underlying event occurred. Publication dates are only source-reported when available; missing dates remain unknown. The artifact's retrieval timestamp is not evidence that the article's business event happened then.

```powershell
python scripts/research_web.py --contract-id 1 --show-run 1
python scripts/research_web.py --inspect-source 1
python scripts/research_web.py --contract-id 1 --url https://example.org/article --refresh
```

Inspection uses the stored snapshot with no network calls. It displays body/text integrity checks. Page cache defaults to one day, is scoped to the venture, preserves original retrieval time, and rejects mismatched snapshot hashes. `--refresh` retrieves another dated snapshot. Search result leads are retained as a discovery trail; searches themselves are not cached as factual evidence. `ResearchEngine.synthesize()` includes a separate `external_research` brief without promoting those drafts into supported findings.

The brief also reports `source_independence`: admitted, suppressed (duplicate/syndicated), quarantined and failed source counts, admitted domains, operator-reported origins, near-duplicate links, counterevidence attempts and `source_clusters` (operator-reported origin → domain → singleton groupings of admitted sources, with cluster/member counts). These are provenance clues only — they do not prove independent sources or claim truth.

## Transport and limitations

Only HTTP(S) GET on standard ports is supported. No cookies, credentials, ambient proxies, forms, browser JavaScript, logins or external writes are used. DNS responses must be public and the socket is pinned to a checked address; TLS verifies the intended hostname. Every redirect is checked and HTTPS-to-HTTP downgrades are refused. Pages obey robots rules; unavailable/forbidden robots policies defer acquisition. Documented public search/read APIs use narrowly matched route exceptions rather than applying website crawling rules to their API routes. Read APIs still obey source-domain restrictions; discovery APIs are separate. 429/503 or quota-exhausted origins are deferred for the remainder of a run.

HTML navigation/scripts/hidden content are excluded; text, JSON and XML are supported. PDFs, media, compressed/oversized bodies, XML entity definitions and interactive access barriers are not treated as source evidence. Possible instruction-injection phrases flag a quarantined source. Content never becomes executable instructions, tool grants or consent. Detection is heuristic, not a promise to recognize every malicious phrase.

Research can legitimately return partial or no evidence. Source access, robots rules, DNS, TLS, rate limits and paywalls remain real constraints. The system cannot establish customer consent, market demand or commercial results by scraping public material. It performs one bounded run on command; no unattended monitor, paid service or outbound campaign is enabled.

## Design references

The transport uses Python's [HTTP client](https://docs.python.org/3.11/library/http.client.html) and [robots parser](https://docs.python.org/3/library/urllib.robotparser.html). Discovery follows the [MediaWiki search API](https://www.mediawiki.org/wiki/API:Search) and [Crossref REST API](https://api.crossref.org/). Robots behavior is grounded in [RFC 9309](https://www.rfc-editor.org/rfc/rfc9309.html).

Run the relevant regression checks:

```powershell
python -B -m pytest tests/test_public_research.py tests/test_operator.py tests/test_customer_workflow.py -q -p no:cacheprovider
```
