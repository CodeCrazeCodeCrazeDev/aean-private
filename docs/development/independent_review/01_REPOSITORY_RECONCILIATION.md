# Repository reconciliation

GitHub advertised `3378d54f5fe0bea7300877697b5904ede6d1fe23` as `refs/heads/devin/integration-v1`. The minimum requested revision and integration tip are identical. Verified in a detached worktree starting clean. The prior independent research tip was `ae14c0d0d5e49bb261e500f955702d9d1f7128ce`.

```sh
git ls-remote origin refs/heads/devin/integration-v1
git rev-parse HEAD
git status --short
PYTHONPATH=. python docs/development/independent_review/reproduce.py
```

The release manifest names revision `1c4ec56`. The handoff index names `1b0da40`. Only **7 of 20** document hashes matched the actual pinned tree bytes. All 13 mismatches match the pins after converting LF to CRLF in memory. The finding is a portability and manifest canonicalization defect. There is no unexplained byte drift among those 20 entries. The release must identify the exact canonical bytes and one source revision. Neither historical suite headline certifies this candidate. The later suite note explicitly says the objective pipeline changed during its run. The installation document reports a clean install after the security register still describes it as pending. [Hash comparisons](behavior.json)

Fetched and scoped the separate pinned candidate branch at `b97f026acb3210c2fe0653de4eaf7afc1a13af61` and Devin research reference at `2b5eabe4ff1881484706e9169a58d7314a20c46f`. The integration tip remains the authoritative release candidate under the directive. The pinned research branch contains remediation and an exported checkpoint reviewed separately.
