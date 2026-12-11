"""Runner for loop-ablation-v1: the predeclared paired CPU-scale
comparison of the loop transformer's two-pass mechanism against its
ablations. Protocol constants live in eval/loop_ablation.py — do not
tune them against results; a variant is a new PROTOCOL_ID.

  python -B scripts/loop_ablation.py           # full run (~hours on this box)
  python -B scripts/loop_ablation.py --smoke   # plumbing probe only, no verdict

Output: data/loop_ablation.json (full run) — append-never-overwrite is
NOT required here because the protocol is frozen and reruns are exact
replications; the file records its own protocol id and corpus hash.
"""

import argparse
import json
import os
import sys
import time


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--smoke', action='store_true',
                    help='plumbing probe: 1 seed, 2 arms, 3 steps — '
                         'verdict meaningless, output not written')
    ap.add_argument('--out', default='data/loop_ablation.json')
    ap.add_argument('--arms', nargs='+', default=None,
                    help='restrict arms (exploratory only, no verdict)')
    ap.add_argument('--resume', action='store_true',
                    help='replay completed arm-seeds from the .partial file '
                         'instead of retraining them; exact replication '
                         'because pairing/training are deterministic per '
                         '(arm, seed) — plumbing only, protocol untouched')
    args = ap.parse_args()

    sys.path.insert(0, '.')
    from eval import loop_ablation as la

    if args.smoke:
        t0 = time.perf_counter()
        result = la.run(seeds=(11,), arms=('loop2', 'loop1'), steps=3,
                        eval_every=2, n_eval=2)
        print('SMOKE plumbing only — numbers meaningless')
        print('  elapsed', round(time.perf_counter() - t0, 1), 's')
        print('  arms run:', sorted({r['arm'] for r in result['runs']}))
        print('  trace steps loop2/seed11:',
              [t['step'] for t in result['runs'][0]['trace']])
        print('  verdict key present:', 'verdict' in result['primary'])
        return

    def progress(arm, seed, step, steps):
        print(f'  {arm} seed{seed} step {step}/{steps}', flush=True)

    # incremental persistence: each arm-seed result lands on disk as it
    # completes, so a dead process loses at most the in-flight run.
    # Plumbing only — the frozen protocol constants are untouched.
    partial = args.out + '.partial'
    collected = []
    replayed = {}
    if args.resume and os.path.exists(partial):
        with open(partial) as f:
            prior = json.load(f)
        if prior.get('protocol_id') != la.PROTOCOL_ID:
            raise SystemExit(f'{partial} protocol mismatch — refusing resume')
        for r in prior.get('completed_runs', []):
            replayed[(r['arm'], r['seed'])] = r
        collected.extend(prior.get('completed_runs', []))
        print(f'  resume: {len(replayed)} completed arm-seeds replayed '
              'from partial (deterministic replication)', flush=True)

    orig_train_arm = la.train_arm
    def persisting_train_arm(*a, **kw):
        r = orig_train_arm(*a, **kw)
        collected.append({k: v for k, v in r.items()})
        with open(partial, 'w') as f:
            json.dump(dict(protocol_id=la.PROTOCOL_ID,
                           completed_runs=collected), f)
        print(f'  done {r["arm"]} seed{r["seed"]}: final CE '
              f'{r["final_heldout_ce"]:.4f} ({r["wall_seconds"]/60:.0f} min)',
              flush=True)
        return r

    def resuming_train_arm(arm, seed, *a, **kw):
        key = (arm, seed)
        if key in replayed:
            print(f'  skip {arm} seed{seed}: replayed from partial',
                  flush=True)
            return replayed.pop(key)
        return persisting_train_arm(arm, seed, *a, **kw)

    la.train_arm = resuming_train_arm if replayed else persisting_train_arm

    t0 = time.perf_counter()
    result = la.run(progress=progress,
                    arms=tuple(args.arms) if args.arms else la.ARMS)
    result['wall_hours'] = round((time.perf_counter() - t0) / 3600, 3)
    if args.arms:
        result['primary']['verdict'] = 'INVALID-partial-arms'
    with open(args.out, 'w') as f:
        json.dump(result, f, indent=2)
    print(f"wrote {args.out}")
    print('verdict:', result['primary']['verdict'])
    print('deltas per seed:', result['primary']['deltas_per_seed'])
    print('mean delta:', round(result['primary']['mean_delta'], 4), 'nats')
    for ab, d in result['ablations'].items():
        print(f'ablation {ab}: CE(ab) - CE(loop2) per seed =',
              {k: round(v, 4) for k, v in d.items()})
    for r in result['runs']:
        print(f"  {r['arm']:12s} seed{r['seed']}: final CE "
              f"{r['final_heldout_ce']:.4f}, {r['steps_per_second']:.2f} steps/s")


if __name__ == '__main__':
    main()
