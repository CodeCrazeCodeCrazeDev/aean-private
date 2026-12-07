# AEAN Neural Architecture Blueprint

Status: research blueprint only; no qualified entrepreneurial neural architecture.

## Scientifically defensible direction

AEAN should remain a **governed hybrid evidence-decision system**:

1. append-only evidence ledger with provenance and `known_at` semantics;
2. typed venture/customer/market/finance/task records;
3. statistical belief state and calibrated uncertainty;
4. deterministic operating rules and explicit defer gates;
5. shallow validated simulation for hypotheses;
6. narrow learned modules only where they beat statistical baselines in decision utility;
7. operator review and scoped permissions for external actions.

## Neural substrate role

The neural substrate is replaceable and currently unproven. Carve replication succeeded at tiny byte-LM CE scale. Ordering screens isolated the mechanism, and a fresh transfer screen then showed recurrent gated writes can improve the competitive GRU at head level: +0.0521 (zero-init) and +0.0660 (0.1-init) mean sign accuracy, with one negative fresh seed each. The provisional learned module is therefore the GRU-plus-gated-write candidate pending independent replication; it must pass paired decision-level evaluation before entering the founder loop.

## Explicitly rejected architecture assumptions

- Do not reduce AEAN to an LLM plus tools.
- Do not assume a universal world model is causal because it has `do()` notation.
- Do not train on simulated outcomes as observed facts.
- Do not share weights with AlphaAlgo merely because both involve markets.
- Do not scale parameters before evidence, state, planning, tools, and governance gates justify scale.

## Next design checkpoint

After the GRU gated-write transfer screen: keep the ordinary GRU as the operating baseline, but treat the recurrent gated-write GRU as the provisional head-level challenger. The next step is a fresh independent replication protocol with new train/eval seeds; if it confirms, run paired closed-loop decision evaluation before any ranker replacement. Dense connections are positive but weaker and do not add to gates under the ordering endpoint; another CE-only expansion or non-competitive LoopTF variant is not warranted.
