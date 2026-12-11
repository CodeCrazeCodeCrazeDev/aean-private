"""indexer-quality-v1 — predeclared validity probe.

Load-bearing question under ALL loop-transformer evidence: the indexer
trains only through the auxiliary distillation loss (selection is
discrete). If the trained indexer selects positions no better than
random, the DSA sparse attention in the v1/v2 experiment arms was
functionally degenerate and every verdict rests on a mechanism that
was never active. This probe measures selection quality directly on
the loop-ablation-v2 convert_loop2 checkpoints (no new training).

Method (frozen before measurement):
  - same 8 fixed eval windows as v2 (rng 77777);
  - per indexer-bearing block, pass-1 inputs captured by hook:
      coverage(t) = attention softmax mass (the distill target itself,
      head-summed) falling on the positions the indexer selected;
  - baselines per query: random-selection coverage (mean of 16 fixed-rng
    draws of the same number of valid positions) and oracle coverage
    (top-k by true attention mass);
  - aggregate: mean coverage over queries/windows per block, ratios
    trained/random and trained/oracle;
  - interpretation frozen: trained/random clearly above 1 uniformly
    across blocks and seeds = selection is functionally selective
    (mechanism active); ratios near 1 = degenerate, and the v1/v2
    verdicts must be re-read as testing a mechanism that was off.
"""
import json
import os
import random

PROTOCOL_ID = 'indexer-quality-v1'
SEEDS = (11, 23, 37)
CKPT_TEMPLATE = 'data/loopv2_checkpoints/loopv2_convert_loop2_s{}.pt'


def coverage_stats(indexer_scores, target, indices, valid, n_draws=16, rng_seed=5):
    """Per-query coverage of true attention mass by selected positions,
    vs random-draw and oracle baselines. indexer_scores/target (T,S)
    causal; indices/valid (T,K) selection. Returns mean coverages."""
    import torch
    T, S = target.shape
    K = indices.shape[1]
    rng = random.Random(rng_seed)
    cov_trained, cov_random, cov_oracle, n_q = 0.0, 0.0, 0.0, 0
    for t in range(T):
        n_causal = t + 1
        if n_causal < 2:
            continue
        k_eff = min(K, n_causal)
        mass = target[t]                                # (S,) sums to ~1 over causal
        sel = [indices[t, j].item() for j in range(K)
               if valid[t, j].item() and indices[t, j].item() <= t]
        if sel:
            cov_trained += sum(mass[s].item() for s in sel)
        # random baseline: mean over draws of k_eff distinct causal positions
        rc = 0.0
        for _ in range(n_draws):
            draw = rng.sample(range(n_causal), k_eff)
            rc += sum(mass[s].item() for s in draw)
        cov_random += rc / n_draws
        # oracle: top-k_eff causal positions by true mass
        top = sorted(range(n_causal), key=lambda s: -mass[s].item())[:k_eff]
        cov_oracle += sum(mass[s].item() for s in top)
        n_q += 1
    return dict(trained=cov_trained / n_q, random=cov_random / n_q,
                oracle=cov_oracle / n_q, queries=n_q)


def measure_seed(seed, train, heldout, evaloffs, t=48, ckpt_template=CKPT_TEMPLATE):
    """Run eval windows through one checkpoint, capturing pass-1 inputs of
    every indexer-bearing block; return per-block coverage stats."""
    import torch
    from aean.loop_transformer import LoopTransformer, LoopTFConfig

    path = ckpt_template.format(seed)
    ck = torch.load(path, map_location='cpu', weights_only=False)
    cfg = LoopTFConfig(**ck['cfg']) if isinstance(ck['cfg'], dict) else ck['cfg']
    model = LoopTransformer(cfg).eval()
    # strict=False: embedding_norm/mtp_proj are always constructed since the
    # donor-borrow rollout but are functionally inert with the flags off —
    # pre-borrow checkpoints simply lack those keys.
    model.load_state_dict(ck['state'], strict=False)

    xeval = torch.tensor([[b for b in heldout[o:o + t]] for o in evaloffs],
                         dtype=torch.long)
    captured = {}

    def make_hook(name, block):
        def hook(mod, args):
            if name not in captured:      # first invocation = pass 1 for loop blocks
                captured[name] = args[0].detach()
        return hook

    hooks = []
    for section in ('prelude', 'loop', 'coda'):
        for i, block in enumerate(getattr(model, section)):
            if block.indexer is not None:
                hooks.append(block.register_forward_pre_hook(
                    make_hook(f'{section}{i}', block)))
    with torch.no_grad():
        model(xeval[:, :-1])
    for h in hooks:
        h.remove()

    out = {}
    with torch.no_grad():
        for section in ('prelude', 'loop', 'coda'):
            for i, block in enumerate(getattr(model, section)):
                if block.indexer is None:
                    continue
                name = f'{section}{i}'
                x = captured[name]                       # (W,T-1,D)
                h = block.norm1(x)
                indices, valid, _vals = block.indexer(h)
                dense = block.attn.dense_scores(h, 0)    # (W,T-1,H,S) causal-masked
                target = torch.softmax(dense.sum(dim=2), dim=-1)
                # mean coverage across the batch of windows
                agg = dict(trained=0.0, random=0.0, oracle=0.0, queries=0)
                W = x.shape[0]
                for w in range(W):
                    st = coverage_stats(None, target[w], indices[w], valid[w])
                    for k in ('trained', 'random', 'oracle'):
                        agg[k] += st[k] / W
                    agg['queries'] += st['queries']
                agg['trained_over_random'] = (agg['trained'] / agg['random']
                                              if agg['random'] else float('nan'))
                agg['trained_over_oracle'] = (agg['trained'] / agg['oracle']
                                              if agg['oracle'] else float('nan'))
                headroom = agg['oracle'] - agg['random']
                agg['headroom_normalized'] = ((agg['trained'] - agg['random']) / headroom
                                              if headroom > 1e-9 else float('nan'))
                out[name] = agg
    return out


def summarize(per_seed):
    blocks = sorted(next(iter(per_seed.values())).keys())
    rows = {}
    ratios = []
    for b in blocks:
        rows[b] = {s: dict(trained=per_seed[s][b]['trained'],
                           random=per_seed[s][b]['random'],
                           oracle=per_seed[s][b]['oracle'],
                           trained_over_random=per_seed[s][b]['trained_over_random'],
                           trained_over_oracle=per_seed[s][b]['trained_over_oracle'],
                           headroom_normalized=per_seed[s][b]['headroom_normalized'])
                   for s in sorted(per_seed)}
        ratios.extend(per_seed[s][b]['trained_over_random'] for s in sorted(per_seed))
    return dict(per_block=rows,
                min_trained_over_random=min(ratios),
                mean_trained_over_random=sum(ratios) / len(ratios),
                selective_everywhere=all(r > 1.5 for r in ratios),
                note='validity probe: if ratios ~1 the v1/v2 sparse-attention '
                     'mechanism was degenerate in training')


def run(seeds=SEEDS, out_path=None):
    from eval.loop_ablation_v2 import load_corpus, _eval_windows, T, EVAL_WINDOWS
    train, heldout, _digest = load_corpus()
    evaloffs = _eval_windows(len(heldout), T, EVAL_WINDOWS)
    per_seed = {}
    for seed in seeds:
        per_seed[seed] = measure_seed(seed, train, heldout, evaloffs, t=T)
    result = dict(protocol_id=PROTOCOL_ID, seeds=list(seeds), **summarize(per_seed))
    if out_path:
        tmp = out_path + '.tmp'
        with open(tmp, 'w') as f:
            json.dump(result, f, indent=1)
        os.replace(tmp, out_path)
    return result
