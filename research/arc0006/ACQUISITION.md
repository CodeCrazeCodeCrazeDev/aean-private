# ARC-0006 — DIL12 acquisition
Master verified d13c1b5b4ac60c2d3623ada91315e3b1f3a19e0b. Connector recursive master tree untruncated, 1236 entries; frozen pilot base 9b1991cf9de5fa3a1f3120e36abb22a203380a1d tree untruncated, 1180 entries. Direct git ls-remote in CPU environment failed DNS. No full repository or binary checkpoint transferred. Library semantic search did not surface usable full checkout among returned results. Pinned dependency inventory (not exhaustive transitive closure):
- aean/ranker.py fee39d6befb110ff827e6c6684c74dd0a818e8eb
- env/economy.py 8cc2d43a73006605a7f193056cfcbf112610bf8f
- env/agents.py 11e61b448c3075353ac1f2d65eef75e2be79642e
- env/generation.py 2694548a1e73fd07b1b9bdf3db8abd1e8aa06196
- env/population.py 3c10ec79edcaa3321ede3605a536717581004743
- eval/baselines.py 7963f011575c51dc4ed38a5fd905da603bc8b9e3
- data/ranker_v3.pt eb3170215d0a880039c2d3f3f88db8c48f7e1b29 (427166 bytes)
- belief package and planner transitive imports still need byte verification.
Runner research/dil12/simulator_pilot.py f2beeeee102a25feb9b224526050b36ca9408cc9 on master. Frozen protocol 16 worlds x4 arms, horizon24, exact source/checkpoint schema validation and weights_only=True. No modifications to protocol, no simulation or new neural training performed. Local CPU torch2.10.0+cpu numpy2.3.5 sklearn1.8.0. Next: authorized archive or network-enabled execution environment; verify every dependency blob and checkpoint before running frozen pilot, then DIL13 separately. Do not substitute synthetic ledgers or toy training. No production changes, no spend, no independent qualification.
