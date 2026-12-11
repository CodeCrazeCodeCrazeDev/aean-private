"""indexer-gate diagnosis — mechanism probe, NOT a verdict experiment.

The indexer-gate-v1 verdict (data/indexer_gate.json) found gate_aux
GATE-HARMED: stacking the gradient path on distillation loses to
distillation alone on every seed. The endpoint does not say WHY. Two
hypotheses:

  H1 objective conflict — distillation trains the indexer to MATCH the
     attention distribution; the gate trains scores to RANK keys by
     logit worth. Same score parameterization, different targets.
     Signature: gate_aux imitates attention BETTER (lower distill KL)
     than gate_only but selects no better — or worse — by coverage.
     Strong form: aux-gate gradient cosine < 0 (literal opposition).
  H2 optimization interference — the objectives agree in direction but
     the aux term's magnitude swamps the thin gate gradient.
     Signature: cosine >= 0 (no opposition) with ||g_aux|| >> ||g_gate||.

Method: retrain the three frozen arms on ONE seed (seed 11 — the
maximal-contrast seed: gate_aux -0.041 while gate_only +0.072) under
the identical protocol constants, keep the models, and probe each
leader block on the same fixed eval windows:
  - distill KL     : imitation quality (indexer_distill_loss)
  - coverage       : trained/random/oracle attention mass captured by
                     the top-k set (reuses indexer_quality.coverage_stats)
  - grad geometry  : per-leader norms and cosine of the CE-through-gate
                     gradient vs the aux-distillation gradient, isolated
                     by separate backwards on a fixed batch.

Diagnosis-only: no verdicts, no frozen protocol needed; recorded
[MEASURED] in PLAN_STATUS.

Usage: python -B scripts/indexer_gate_diagnosis.py [--steps N] [--seed S]
"""
import argparse
import json
import sys

sys.path.insert(0, '.')


def train_and_keep(seed, arm, train, heldout):
    """Identical protocol constants to eval.indexer_gate.train_arm —
    duplicated only so the trained model survives for probing."""
    import torch
    import torch.nn.functional as F
    from aean.loop_transformer import LoopTransformer
    from eval.indexer_gate import arm_config, STEPS, BATCH, T, LR, \
        AUX_WEIGHT, EVAL_WINDOWS
    from eval.loop_ablation_v2 import _windows_stream, _eval_windows

    torch.manual_seed(seed)
    model = LoopTransformer(arm_config(arm)).train()
    opt = torch.optim.AdamW(model.parameters(), lr=LR)
    stream = _windows_stream(seed, STEPS, BATCH, T, len(train))
    evaloffs = _eval_windows(len(heldout), T, EVAL_WINDOWS)
    xeval = torch.tensor([[b for b in heldout[o:o + T]] for o in evaloffs],
                         dtype=torch.long)

    def heldout_ce():
        model.eval()
        with torch.no_grad():
            logits = model(xeval[:, :-1])
            loss = F.cross_entropy(logits.reshape(-1, logits.shape[-1]),
                                   xeval[:, 1:].reshape(-1))
        model.train()
        return loss.item()

    for step_i in range(STEPS):
        offs = stream[step_i]
        x = torch.tensor([[b for b in train[o:o + T]] for o in offs],
                         dtype=torch.long)
        logits = model(x[:, :-1])
        lm = F.cross_entropy(logits.reshape(-1, logits.shape[-1]),
                             x[:, 1:].reshape(-1))
        loss = lm + AUX_WEIGHT * model.indexer_aux_loss()
        opt.zero_grad()
        loss.backward()
        opt.step()
        if (step_i + 1) % 30 == 0:
            print(f'  {arm} seed{seed} step {step_i + 1}/{STEPS}',
                  flush=True)
    return model, heldout_ce()


def leaders(model):
    return [(f'{sec}{i}', b)
            for sec in ('prelude', 'loop', 'coda')
            for i, b in enumerate(getattr(model, sec))
            if b.indexer is not None]


def probe_quality(model, xeval):
    """Per-leader imitation KL + top-k coverage on the eval windows."""
    import torch
    from aean.loop_transformer import indexer_distill_loss
    from eval.indexer_quality import coverage_stats

    model.eval()
    captured = {}
    hooks = []
    for name, block in leaders(model):
        def make(nm):
            def hook(mod, args):
                if nm not in captured:
                    captured[nm] = args[0].detach()
            return hook
        hooks.append(block.register_forward_pre_hook(make(name)))
    with torch.no_grad():
        model(xeval[:, :-1])
    for h in hooks:
        h.remove()

    out = {}
    with torch.no_grad():
        for name, block in leaders(model):
            h = block.norm1(captured[name])
            indices, valid, _ = block.indexer(h)
            dense = block.attn.dense_scores(h, 0)
            target = torch.softmax(dense.sum(dim=2), dim=-1)
            kl = indexer_distill_loss(block.indexer.last_scores, dense)
            agg = dict(trained=0.0, random=0.0, oracle=0.0)
            W = captured[name].shape[0]
            for w in range(W):
                st = coverage_stats(None, target[w], indices[w], valid[w])
                for k in agg:
                    agg[k] += st[k] / W
            headroom = agg['oracle'] - agg['random']
            out[name] = dict(
                distill_kl=kl.item(),
                coverage_trained=agg['trained'],
                coverage_over_random=(agg['trained'] / agg['random']
                                      if agg['random'] else None),
                headroom_normalized=((agg['trained'] - agg['random'])
                                     / headroom if headroom > 1e-9
                                     else None))
    return out


def probe_grad_geometry(model, xprobe):
    """Per-leader gradient norms + cosine for the two indexer signals,
    isolated by separate backwards on one fixed batch."""
    import torch
    import torch.nn.functional as F

    model.train()
    logits = model(xprobe[:, :-1])
    lm = F.cross_entropy(logits.reshape(-1, logits.shape[-1]),
                         xprobe[:, 1:].reshape(-1))
    model.zero_grad()
    lm.backward()
    g_gate = {n: {pn: (p.grad.detach().clone() if p.grad is not None
                       else torch.zeros_like(p))
                  for pn, p in b.indexer.named_parameters()}
              for n, b in leaders(model)}
    model.zero_grad()
    logits = model(xprobe[:, :-1])
    aux = model.indexer_aux_loss()
    if aux.requires_grad:
        aux.backward()
    g_aux = {n: {pn: (p.grad.detach().clone() if p.grad is not None
                      else torch.zeros_like(p))
                 for pn, p in b.indexer.named_parameters()}
             for n, b in leaders(model)}
    model.zero_grad()

    out = {}
    for name, _ in leaders(model):
        gg = torch.cat([v.flatten() for v in g_gate[name].values()])
        ga = torch.cat([v.flatten() for v in g_aux[name].values()])
        ng, na = gg.norm().item(), ga.norm().item()
        denom = gg.norm() * ga.norm()
        out[name] = dict(
            gate_grad_norm=ng, aux_grad_norm=na,
            aux_over_gate=(na / ng if ng > 0 else None),
            cosine=(torch.dot(gg, ga).item() / denom.item()
                    if denom > 0 else None))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--seed', type=int, default=11)
    ap.add_argument('--out', default='data/indexer_gate_diagnosis.json')
    args = ap.parse_args()

    from eval.loop_ablation_v2 import load_corpus, _eval_windows
    from eval.indexer_gate import ARMS, T, EVAL_WINDOWS
    import torch
    import time

    train, heldout, digest = load_corpus()
    evaloffs = _eval_windows(len(heldout), T, EVAL_WINDOWS)
    xeval = torch.tensor([[b for b in heldout[o:o + T]] for o in evaloffs],
                         dtype=torch.long)
    xprobe = xeval[:2]                     # fixed batch for grad geometry

    result = dict(protocol='indexer-gate-diagnosis', seed=args.seed,
                  corpus_sha256=digest, arms={})
    for arm in ARMS:
        t0 = time.perf_counter()
        model, ce = train_and_keep(args.seed, arm, train, heldout)
        quality = probe_quality(model, xeval)
        geo = probe_grad_geometry(model, xprobe)
        result['arms'][arm] = dict(final_heldout_ce=ce, quality=quality,
                                   grad_geometry=geo,
                                   wall_seconds=time.perf_counter() - t0)
        print(f'{arm}: ce={ce:.4f} ({time.perf_counter() - t0:.0f}s)',
              flush=True)

    tmp = args.out + '.tmp'
    with open(tmp, 'w') as f:
        json.dump(result, f, indent=1)
    import os
    os.replace(tmp, args.out)

    print('\n=== per-leader summary (mean across leaders) ===')
    for arm in ARMS:
        q = result['arms'][arm]['quality']
        g = result['arms'][arm]['grad_geometry']
        kl = sum(v['distill_kl'] for v in q.values()) / len(q)
        cov = sum(v['coverage_trained'] for v in q.values()) / len(q)
        cos = [v['cosine'] for v in g.values() if v['cosine'] is not None]
        ratio = [v['aux_over_gate'] for v in g.values()
                 if v['aux_over_gate'] is not None]
        print(f"{arm:10s} ce={result['arms'][arm]['final_heldout_ce']:.4f} "
              f"kl={kl:.4f} cov={cov:.4f} "
              f"cos={sum(cos)/len(cos) if cos else float('nan'):+.3f} "
              f"||aux||/||gate||="
              f"{sum(ratio)/len(ratio) if ratio else float('nan'):.1f}")


if __name__ == '__main__':
    main()
