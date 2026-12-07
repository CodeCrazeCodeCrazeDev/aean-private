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

The neural substrate is replaceable and currently unproven. Carve replication succeeded at tiny byte-LM CE scale. Ordering screens isolated the mechanism, and a fresh transfer screen then showed recurrent gated writes can improve the competitive GRU at head level: +0.0521 (zero-init) and +0.0660 (0.1-init) mean sign accuracy, with independent replication on untouched seeds (+0.0546 mean gain). The provisional learned module remains the ordinary token-sequence GRU because the replicated head-level gated-write gain failed both paired decision contexts tested: raw PUCT (-0.079 pooled survival vs GRU, plus a citizen loss vs rules) and the observable defer wrapper (-0.037 pooled survival vs GRU despite perfect defer diagnostics). A subsequent factorial Inkling screen isolated embedding RMSNorm as the only supported ordering mechanism inside LoopTF (+0.0476 mean vs identical control); short convolutions alone and the combined arm failed the fixed mechanism/risk rule, and no LoopTF arm cleared the GRU challenge.

## Explicitly rejected architecture assumptions

- Do not reduce AEAN to an LLM plus tools.
- Do not assume a universal world model is causal because it has `do()` notation.
- Do not train on simulated outcomes as observed facts.
- Do not share weights with AlphaAlgo merely because both involve markets.
- Do not scale parameters before evidence, state, planning, tools, and governance gates justify scale.

## Next design checkpoint

After the GRU gated-write transfer and two paired decision-context falsifications: keep the ordinary GRU as the head-level baseline and close gated writes as a decision mechanism unless a genuinely new mechanism hypothesis or evidence context appears. The observable defer gate restored the rules floor but did not rescue gated-write utility. Dense connections are positive but weaker and do not add to gates under the ordering endpoint. The last borrowed-mechanism candidate, Inkling embedding RMSNorm, improved the identical LoopTF ranker but transferred only +0.0182 mean sign accuracy to the competitive GRU, failing the frozen +0.05 head-level rule. No currently measured borrowed mechanism justifies a paired decision-level architecture gate; the next progress should come from the evidence/decision workflow or a genuinely new falsifiable mechanism, not another ad-hoc neural arm.
