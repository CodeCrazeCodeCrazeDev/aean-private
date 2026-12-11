"""Runner: python -B scripts/substrate_upgrade_v2.py [--smoke] [--resume]"""
import argparse
import json
import os
import sys
import time

sys.path.insert(0, '.')
from eval import substrate_upgrade_v2 as su

OUT = 'data/substrate_upgrade_v2.json'
PARTIAL = OUT + '.partial'


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--smoke', action='store_true',
                    help='plumbing probe: 1 seed, 2 arms, 3 steps — '
                         'verdict meaningless, output not written')
    ap.add_argument('--resume', action='store_true',
                    help='replay completed arm-seeds from the .partial file; '
                         'exact replication because everything is deterministic '
                         'per (arm, seed) — plumbing only')
    args = ap.parse_args()

    if args.smoke:
        t0 = time.perf_counter()
        result = su.run(seeds=(11,), arms=('control', 'attnres'), steps=3,
                        eval_every=1, n_eval=2)
        print('SMOKE plumbing only — numbers meaningless')
        print('  elapsed', round(time.perf_counter() - t0, 1), 's')
        print('  arms run:', sorted({r['arm'] for r in result['runs']}))
        print('  borrows keys present:', sorted(result['borrows'].keys()))
        return

    def progress(arm, seed, step, steps):
        if step % 20 == 0 or step == steps:
            print(f'{arm} seed{seed} step {step}/{steps}', flush=True)

    resume_rows = None
    if args.resume and os.path.exists(PARTIAL):
        with open(PARTIAL) as f:
            resume_rows = json.load(f)['runs']
        print(f'resuming: {len(resume_rows)} arm-seeds replayed from partial',
              flush=True)

    result = su.run(progress=progress, out_partial=PARTIAL,
                    resume_rows=resume_rows)
    tmp = OUT + '.tmp'
    with open(tmp, 'w') as f:
        json.dump(result, f, indent=1)
    os.replace(tmp, OUT)
    print('verdicts:', {k: v['verdict'] for k, v in result['borrows'].items()},
          flush=True)
    print('wall_hours:', round(result['wall_hours'], 3), flush=True)


if __name__ == '__main__':
    main()
