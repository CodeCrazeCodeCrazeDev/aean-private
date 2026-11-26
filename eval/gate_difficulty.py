"""gate-difficulty-v1 — predeclared descriptive measurement probe.

Question (the diagram's last untested annotation): "harder tokens raise
beta1 — step size adapts to per-token difficulty." loop-ablation-v2
measured only MEAN beta1/beta2 (the division-of-labor means replicated);
the per-token adaptation claim is orthogonal and untested until now.

Method (frozen before any measurement):
  - load the three convert_loop2 checkpoints (seeds 11/23/37) trained in
    loop-ablation-v2 — no new training, measurement only;
  - the SAME 8 fixed eval windows as v2 (rng 77777);
  - per position t: beta1(t), beta2(t) from forward detail;
  - difficulty of the prediction at position t = surprisal of target
    token x[t+1] under two measures:
      PRIMARY  — bigram surprisal -ln P(x[t+1] | x[t]) with add-1
                 smoothing, statistics from the TRAIN split only.
                 Causally upstream of the model: static corpus difficulty,
                 no reverse-causation confound.
      SECONDARY — the model's own per-token CE at position t. Direct
                 reading of "harder tokens" but circular (beta1 could
                 cause as well as reflect high CE); descriptive only.
  - correlations per seed, Spearman:
      (a) pooled over all positions/windows;
      (b) position-controlled: values demeaned within each position
          index across the 8 windows first — removes the context-length
          confound (predictions get easier deeper into a window for
          reasons unrelated to adaptation).
  - interpretation frozen: uniform positive sign of the position-
    controlled bigram correlation across seeds = evidence consistent
    with the difficulty-adaptive annotation at tiny scale; anything
    else = no evidence. Descriptive probe — no architecture decision
    hangs on it; post-hoc caveats documented in the artifact.
"""
import json
import math
import os

PROTOCOL_ID = 'gate-difficulty-v1'
SEEDS = (11, 23, 37)
CKPT_TEMPLATE = 'data/loopv2_checkpoints/loopv2_convert_loop2_s{}.pt'


def bigram_surprisal_table(train_bytes, vocab=256):
    """Add-1-smoothed bigram surprisal -ln P(next|prev) from train split."""
    counts = [[1.0] * vocab for _ in range(vocab)]  # add-1 prior
    for a, b in zip(train_bytes[:-1], train_bytes[1:]):
        counts[a][b] += 1.0
    table = []
    for row in counts:
        tot = sum(row)
        table.append([-math.log(c / tot) for c in row])
    return table


def rankdata(xs):
    """Average-rank implementation (ties share ranks), no scipy needed."""
    order = sorted(range(len(xs)), key=lambda i: xs[i])
    ranks = [0.0] * len(xs)
    i = 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and xs[order[j + 1]] == xs[order[i]]:
            j += 1
        mean_rank = (i + j) / 2.0 + 1.0
        for k in range(i, j + 1):
            ranks[order[k]] = mean_rank
        i = j + 1
    return ranks


def spearman(xs, ys):
    rx, ry = rankdata(xs), rankdata(ys)
    n = len(rx)
    mx, my = sum(rx) / n, sum(ry) / n
    cov = sum((a - mx) * (b - my) for a, b in zip(rx, ry))
    vx = sum((a - mx) ** 2 for a in rx)
    vy = sum((b - my) ** 2 for b in ry)
    if vx == 0 or vy == 0:
        return 0.0
    return cov / math.sqrt(vx * vy)


def position_demean(values, n_positions):
    """Demean pooled per-position values within each position index.
    `values` is a list of rows (one per window), each row n_positions long;
    returns a flat list of residuals in row-major order."""
    means = [sum(row[p] for row in values) / len(values)
             for p in range(n_positions)]
    return [v - means[p] for row in values for p, v in enumerate(row)]


def measure_seed(seed, train, heldout, evaloffs, t=48, ckpt_template=CKPT_TEMPLATE):
    """Load one convert_loop2 checkpoint, return per-position beta1/beta2,
    bigram surprisal and model CE rows (one row per eval window)."""
    import torch
    import torch.nn.functional as F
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
    table = bigram_surprisal_table(train)
    rows = dict(beta1=[], beta2=[], bigram=[], model_ce=[])
    with torch.no_grad():
        logits, detail = model(xeval[:, :-1], return_detail=True)
        per_tok_ce = F.cross_entropy(
            logits.reshape(-1, logits.shape[-1]), xeval[:, 1:].reshape(-1),
            reduction='none').reshape(xeval.shape[0], -1)
        b1 = detail['beta1'].squeeze(-1)   # (W, T-1)
        b2 = detail['beta2'].squeeze(-1)
        for w in range(xeval.shape[0]):
            rows['beta1'].append(b1[w].tolist())
            rows['beta2'].append(b2[w].tolist())
            rows['model_ce'].append(per_tok_ce[w].tolist())
            rows['bigram'].append([
                table[xeval[w, p].item()][xeval[w, p + 1].item()]
                for p in range(xeval.shape[1] - 1)])
    return rows


def analyze_rows(rows):
    """Pooled + position-controlled Spearman for beta1/beta2 vs each
    difficulty measure, from one seed's measurement rows."""
    out = {}
    n_pos = len(rows['beta1'][0])
    for gate in ('beta1', 'beta2'):
        for diff in ('bigram', 'model_ce'):
            pooled_g = [v for row in rows[gate] for v in row]
            pooled_d = [v for row in rows[diff] for v in row]
            ctrl_g = position_demean(rows[gate], n_pos)
            ctrl_d = position_demean(rows[diff], n_pos)
            out[f'{gate}_vs_{diff}'] = dict(
                pooled=spearman(pooled_g, pooled_d),
                position_controlled=spearman(ctrl_g, ctrl_d))
    return out


def summarize(per_seed):
    """Frozen interpretation: uniform positive sign of the position-
    controlled beta1-vs-bigram correlation across seeds."""
    key = 'beta1_vs_bigram'
    signs = [per_seed[s][key]['position_controlled'] for s in sorted(per_seed)]
    uniform_pos = all(v > 0 for v in signs)
    return dict(correlations=per_seed,
                beta1_bigram_posctrl_per_seed=dict(zip(sorted(per_seed), signs)),
                consistent_with_annotation=uniform_pos,
                note='descriptive probe — no architecture decision hangs on it')


def run(seeds=SEEDS, out_path=None):
    from eval.loop_ablation_v2 import (load_corpus,
                                       _eval_windows, T, EVAL_WINDOWS)
    train, heldout, _digest = load_corpus()
    evaloffs = _eval_windows(len(heldout), T, EVAL_WINDOWS)
    per_seed = {}
    for seed in seeds:
        rows = measure_seed(seed, train, heldout, evaloffs, t=T)
        per_seed[seed] = analyze_rows(rows)
    result = dict(protocol_id=PROTOCOL_ID, seeds=list(seeds),
                  **summarize(per_seed))
    if out_path:
        tmp = out_path + '.tmp'
        with open(tmp, 'w') as f:
            json.dump(result, f, indent=1)
        os.replace(tmp, out_path)
    return result
