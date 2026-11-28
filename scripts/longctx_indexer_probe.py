"""longctx-indexer-probe-v1 — predeclared descriptive measurement.

The indexer-quality-v1 probe was near-vacuous because at T=47 with the
tiny config's topk fraction, random selection already captures ~69% of
attention mass. This probe re-measures selectivity at T=512 on the SAME
v2 convert_loop2 checkpoints, where random coverage drops to ~3-6% and
selection quality becomes non-vacuous by construction.

Frozen interpretation caveats (predeclared):
  - the indexer is content-only (no positional encoding), so its learned
    behavior transfers across lengths by construction;
  - but the ATTENTION side uses RoPE — positions beyond 48 are out-of-
    distribution for these checkpoints, so the attention-mass target is
    measured in OOD territory. A positive result is meaningful evidence
    of content-selective indexing; a null is uninformative (OOD noise),
    and this asymmetry is part of the frozen interpretation.
"""
import sys
import time

sys.path.insert(0, '.')


def run_probe(seeds=(11, 23, 37), t=512, n_windows=4):
    import torch
    from aean.loop_transformer import LoopTransformer, LoopTFConfig
    from eval.loop_ablation_v2 import load_corpus
    from eval.indexer_quality import coverage_stats, CKPT_TEMPLATE

    train, heldout, _ = load_corpus()
    # fixed long windows, non-overlapping, deterministic
    offs = [i * (t + 1) for i in range(n_windows)]
    per_seed = {}
    for seed in seeds:
        ck = torch.load(CKPT_TEMPLATE.format(seed), map_location='cpu',
                        weights_only=False)
        cfg = LoopTFConfig(**ck['cfg']) if isinstance(ck['cfg'], dict) else ck['cfg']
        model = LoopTransformer(cfg).eval()
        model.load_state_dict(ck['state'], strict=False)

        xeval = torch.tensor([[b for b in heldout[o:o + t]] for o in offs],
                             dtype=torch.long)
        captured = {}

        def make_hook(name):
            def hook(mod, args):
                if name not in captured:
                    captured[name] = args[0].detach()
            return hook

        hooks = []
        blocks = {}
        for section in ('prelude', 'loop', 'coda'):
            for i, block in enumerate(getattr(model, section)):
                if block.indexer is not None:
                    name = f'{section}{i}'
                    blocks[name] = block
                    hooks.append(block.register_forward_pre_hook(make_hook(name)))
        with torch.no_grad():
            model(xeval[:, :-1])
        for h in hooks:
            h.remove()

        rows = {}
        with torch.no_grad():
            for name, block in blocks.items():
                x = captured[name]
                h = block.norm1(x)
                indices, valid, _vals = block.indexer(h)
                dense = block.attn.dense_scores(h, 0)
                target = torch.softmax(dense.sum(dim=2), dim=-1)
                agg = dict(trained=0.0, random=0.0, oracle=0.0)
                W = x.shape[0]
                for w in range(W):
                    st = coverage_stats(None, target[w], indices[w], valid[w])
                    for k in agg:
                        agg[k] += st[k] / W
                headroom = agg['oracle'] - agg['random']
                agg['headroom_normalized'] = ((agg['trained'] - agg['random']) / headroom
                                              if headroom > 1e-9 else float('nan'))
                agg['trained_over_random'] = (agg['trained'] / agg['random']
                                              if agg['random'] else float('nan'))
                rows[name] = agg
        per_seed[seed] = rows
        print(f'seed {seed} measured', flush=True)
    return per_seed


if __name__ == '__main__':
    import json
    import os
    t0 = time.perf_counter()
    per_seed = run_probe()
    out = dict(protocol_id='longctx-indexer-probe-v1', t=512, per_seed={
        str(s): per_seed[s] for s in per_seed},
        caveat='T=512 eval on T=48-trained checkpoints: indexer is content-'
               'only so selection transfers, but attention targets are RoPE-OOD; '
               'positive result meaningful, null uninformative')
    tmp = 'data/longctx_indexer_probe.json.tmp'
    with open(tmp, 'w') as f:
        json.dump(out, f, indent=1)
    os.replace(tmp, 'data/longctx_indexer_probe.json')
    print('trained/random and headroom-normalized per block:')
    for b in sorted(next(iter(per_seed.values()))):
        tr = [round(per_seed[s][b]['trained_over_random'], 2) for s in sorted(per_seed)]
        hn = [round(per_seed[s][b]['headroom_normalized'], 2) for s in sorted(per_seed)]
        print(f'  {b}: t/r {tr}  norm-sel {hn}')
    print('elapsed', round(time.perf_counter() - t0, 1), 's')
