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

The neural substrate is replaceable and currently unproven. Carve replication succeeded at tiny byte-LM CE scale, and a follow-up head-level screen showed carve=True improves an identical LoopTF action-ranking control (+0.0543 mean sign accuracy). That carved substrate still loses to the token-sequence GRU (-0.0734), so the provisional learned module remains the GRU for counterfactual action ordering; it must pass paired decision-level evaluation before entering the founder loop.

## Explicitly rejected architecture assumptions

- Do not reduce AEAN to an LLM plus tools.
- Do not assume a universal world model is causal because it has `do()` notation.
- Do not train on simulated outcomes as observed facts.
- Do not share weights with AlphaAlgo merely because both involve markets.
- Do not scale parameters before evidence, state, planning, tools, and governance gates justify scale.

## Next design checkpoint

After carve replication and the ordering screens: keep the GRU ranker as the provisional head-level ordering baseline. The next mechanism test should isolate gates-only versus dense-connections-only or port carving into a GRU-compatible recurrent substrate; another CE-only expansion or a non-competitive LoopTF variant is not warranted.
