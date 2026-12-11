"""substrate-upgrade-v5 — independent carve replication on fresh seeds.

Predeclared before any result (2026-12-07): substrate-upgrade-v4 measured
BORROW-SUPPORTED for the Model Carving structural arm on seeds 11/23/37.
That result is not independent confirmation because it used the same small
seed panel as the original search. This experiment reruns only control vs
carve on untouched seeds 101/103/107 with unchanged training constants,
batch stream construction, corpus, metric, pairing, and 0.02-nat floor.

Decision rule: carve is REPLICATED iff control-carve paired final heldout
CE delta is positive on every fresh seed with mean >= 0.02 nats. Otherwise
the carve branch remains EXPERIMENTALLY_PROMISING at most and is not
adopted. A replication positive at tiny scale still does not validate the
donor's topology-removal claim, entrepreneurial decision utility, or any
production use.

Runner: python -B scripts/substrate_upgrade_v5.py [--smoke] [--resume]
"""
import argparse
import json
import os
import sys
import time

sys.path.insert(0, '.')
from eval import substrate_upgrade_v4 as su

OUT = 'data/substrate_upgrade_v5_carve_replication.json'
PARTIAL = OUT + '.partial'
PROTOCOL_ID = 'substrate-upgrade-v5-carve-replication'
SEEDS = (101, 103, 107)
ARMS = ('control', 'carve')


def write_partial_windows_retry(rows, path=PARTIAL, attempts=20):
    """Windows can transiently refuse os.replace over a just-read file.
    Retry with a process-unique temp name; experiment rows are expensive."""
    import json as _json
    for attempt in range(attempts):
        tmp = f'{path}.{os.getpid()}.{attempt}.tmp'
        try:
            with open(tmp, 'w') as f:
                _json.dump(dict(runs=rows, protocol_id=PROTOCOL_ID), f)
            os.replace(tmp, path)
            return
        except PermissionError:
            try:
                if os.path.exists(tmp):
                    os.unlink(tmp)
            except OSError:
                pass
            time.sleep(0.25 * (attempt + 1))
    raise PermissionError(f'could not replace {path} after {attempts} attempts')


def run_with_resilient_partial(seeds, arms, progress=None, resume_rows=None):
    """Copy eval.substrate_upgrade_v4.run's arm ordering exactly, but use
    the retrying partial writer. The training and summary code are unchanged."""
    from eval.loop_ablation_v2 import load_corpus
    train, heldout, digest = load_corpus()
    runs = list(resume_rows or [])
    done = {(r['arm'], r['seed']) for r in runs}
    for seed in seeds:
        for arm in arms:
            if (arm, seed) in done:
                continue
            row = su.train_arm(seed, arm, train, heldout, progress=progress)
            runs.append(row)
            write_partial_windows_retry(runs)
    return su.summarize(runs, seeds=seeds, arms=arms)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--smoke', action='store_true',
                    help='plumbing probe: 1 seed, 2 arms, 3 steps — '
                         'verdict meaningless, output not written')
    ap.add_argument('--resume', action='store_true',
                    help='replay completed arm-seeds from the .partial file')
    args = ap.parse_args()

    if args.smoke:
        t0 = time.perf_counter()
        result = su.run(seeds=(101,), arms=ARMS, steps=3,
                        eval_every=1, n_eval=2)
        print('SMOKE plumbing only — numbers meaningless')
        print('  elapsed', round(time.perf_counter() - t0, 1), 's')
        print('  arms run:', sorted({r['arm'] for r in result['runs']}))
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

    result = run_with_resilient_partial(
        seeds=SEEDS, arms=ARMS, progress=progress, resume_rows=resume_rows)
    result['protocol_id'] = PROTOCOL_ID
    result['replication_of'] = 'substrate-upgrade-v4 carve arm'
    result['predeclared_decision_rule'] = (
        'REPLICATED iff control-carve paired final heldout CE delta is '
        'positive on every fresh seed with mean >= 0.02 nats')
    result['fresh_seeds'] = list(SEEDS)
    carve = result.get('borrows', {}).get('carve', {})
    if carve:
        replicated = (all(v > 0 for v in carve['deltas_per_seed'].values())
                      and carve['mean_delta'] >= result.get('floor', 0.02))
        result['replication_verdict'] = (
            'REPLICATED' if replicated else 'NOT_REPLICATED')
    tmp = OUT + '.tmp'
    with open(tmp, 'w') as f:
        json.dump(result, f, indent=1)
    os.replace(tmp, OUT)
    print('replication_verdict:', result.get('replication_verdict'), flush=True)
    print('carve:', json.dumps(carve), flush=True)
    print('wall_hours:', round(result['wall_hours'], 3), flush=True)


if __name__ == '__main__':
    main()
