"""Runner for loop-ablation-v2: the predeclared convert-then-loop
experiment mirroring the published GLM-5.4 recipe at CPU-tiny scale.
Protocol constants live in eval/loop_ablation_v2.py — do not tune them
against results; a variant is a new PROTOCOL_ID.

  python -B scripts/loop_ablation_v2.py           # full run (~hours)
  python -B scripts/loop_ablation_v2.py --smoke   # plumbing probe only
  python -B scripts/loop_ablation_v2.py --resume  # skip completed seeds

Output: data/loop_ablation_v2.json (+ .partial written per completed
seed); checkpoints data/loopv2_checkpoints/ per arm-seed. Artifacts are
local per repo data-artifact convention.
"""

import argparse
import json
import os
import sys
import time


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--smoke', action='store_true',
                    help='plumbing probe: 1 seed, 2 arms, tiny steps — '
                         'verdict meaningless, output not written')
    ap.add_argument('--resume', action='store_true',
                    help='replay completed seeds from the .partial file; '
                         'exact replication because everything is '
                         'deterministic per seed — plumbing only')
    ap.add_argument('--out', default='data/loop_ablation_v2.json')
    ap.add_argument('--ckpt-dir', default='data/loopv2_checkpoints')
    args = ap.parse_args()

    sys.path.insert(0, '.')
    from eval import loop_ablation_v2 as la

    if args.smoke:
        t0 = time.perf_counter()
        result = la.run(seeds=(11,), arms=('control_loop1', 'convert_loop2'),
                        base_steps=2, cont_steps=2, eval_every=1, n_eval=2)
        print('SMOKE plumbing only — numbers meaningless')
        print('  elapsed', round(time.perf_counter() - t0, 1), 's')
        print('  base CE recorded:', round(result['bases'][0]['base_final_heldout_ce'], 3))
        print('  arms run:', sorted({r['arm'] for r in result['runs']}))
        print('  gate keys present:', list(result['runs'][1]['gates'].keys()))
        print('  verdict key present:', 'verdict' in result['primary'])
        return

    def progress(arm, seed, step, steps):
        print(f'  {arm} seed{seed} step {step}/{steps}', flush=True)

    # per-seed incremental persistence + resume: a dead process loses at
    # most the in-flight seed. Deterministic per seed, so replay is exact
    # replication — plumbing only, frozen protocol untouched.
    partial = args.out + '.partial'
    done_seeds = {}
    if args.resume and os.path.exists(partial):
        with open(partial) as f:
            prior = json.load(f)
        if prior.get('protocol_id') != la.PROTOCOL_ID:
            raise SystemExit(f'{partial} protocol mismatch — refusing resume')
        for r in prior.get('runs', []):
            done_seeds.setdefault(r['seed'], []).append(r)
        complete = [s for s, rows in done_seeds.items()
                    if len(rows) == len(la.ARMS)]
        if complete != sorted(done_seeds):
            pass  # partial seeds are simply re-run; their rows regenerate
        print(f'  resume: seeds {sorted(complete)} complete, replaying',
              flush=True)
    seeds = tuple(s for s in la.SEEDS
                  if s not in {k for k, v in done_seeds.items()
                               if len(v) == len(la.ARMS)})
    replayed_rows = [r for rows in done_seeds.values() for r in rows
                     if len(rows) == len(la.ARMS)]
    replayed_bases = prior.get('bases', []) if done_seeds else []
    replayed_bases = [b for b in replayed_bases
                      if b['seed'] not in seeds] if done_seeds else []

    train, heldout, digest = la.load_corpus()
    runs, bases = list(replayed_rows), list(replayed_bases)
    t0 = time.perf_counter()
    for seed in seeds:
        rows, base = la.train_seed(seed, train, heldout,
                                   progress=progress, ckpt_dir=args.ckpt_dir)
        runs.extend(rows)
        bases.append(base)
        with open(partial, 'w') as f:
            json.dump(dict(protocol_id=la.PROTOCOL_ID, runs=runs,
                           bases=bases), f)
        print(f'  seed {seed} complete: ' + ' '.join(
            f"{r['arm']}={r['final_heldout_ce']:.3f}" for r in rows), flush=True)

    result = la.summarize(runs, bases, digest)
    result['wall_hours'] = round((time.perf_counter() - t0) / 3600, 3)
    verdict = result['primary']['verdict']
    deltas = result['primary']['deltas_per_seed']
    mean_delta = result['primary']['mean_delta']
    ablations = result['ablations']
    with open(args.out, 'w') as f:
        json.dump(result, f, indent=2)
    print(f"wrote {args.out}")
    print('verdict:', verdict)
    print('deltas per seed:', {k: round(v, 4) for k, v in deltas.items()})
    print('mean delta:', round(mean_delta, 4), 'nats')
    for ab, dd in ablations.items():
        print(f'ablation {ab}: per seed =',
              {k: round(v, 4) for k, v in dd.items()})
    g = result['gates'].get('convert_loop2_s11', {})
    if g:
        print('convert_loop2 seed11 gate means:',
              {k: round(v, 4) for k, v in g.items()})


if __name__ == '__main__':
    main()
