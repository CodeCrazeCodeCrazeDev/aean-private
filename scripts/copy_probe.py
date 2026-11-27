"""copy-emergence probe v2: instrumented adequacy curve, early stopping.

Measures exact-copy adequacy every MEASURE_EVERY epochs during cold-start,
stops early when the answer is decided either way:
  - adequacy >= 0.75 on the fixed eval set: copying emerged -> STOP (success)
  - training loss < 0.15 AND adequacy still 0 after LOSS_FLOOR_EPOCHS:
    model memorized everything without copying -> substrate ceiling (stop)
Output: data/copy_probe.json (incremental, rewritten each measurement)

    PYTHONPATH=. python scripts/copy_probe.py
"""
import json
import random
import sys
import time

sys.path.insert(0, '.')

import torch
torch.set_num_threads(1)

from training import rl_tooluse as rl1
from training import rl_tooluse_v2 as v2
from training.evidence_sft import train_sft, EOS_ID
from training.pipeline import load_any_checkpoint, tokenizer_from_meta

MAX_EPOCHS = 60
MEASURE_EVERY = 5
EVAL_TASKS = 4          # fixed eval set, small to bound measurement cost
EARLY_SUCCESS = 0.75
LOSS_FLOOR = 0.15
LOSS_FLOOR_EPOCHS = 30  # memorization complete but no copying -> ceiling


def fixed_eval_tasks():
    rng = random.Random(999)
    return [rl1.sample_task(rng, 'calc') for _ in range(EVAL_TASKS)]


def measure(model, tok, tasks, sb):
    ok = 0
    rows = []
    for t in tasks:
        txt = rl1.sample_completions(model, tok, t['prompt'], k=1,
                                     temperature=0.0, eos_id=EOS_ID,
                                     max_new=v2.MAX_NEW)[0]
        r = rl1.reward(t, txt, sb)
        rows.append({'expr': t['expr'], 'reward': r, 'raw': txt[:90]})
        ok += int(r >= 1.0)
    return ok / len(tasks), rows


def main():
    t0 = time.time()
    model, meta = load_any_checkpoint('data/lm_baseline/stage0.pt')
    tok = tokenizer_from_meta(meta)
    rng = random.Random(v2.SEED)
    pairs = v2.coldstart_pairs(rng)
    calc_pairs = [p for p in pairs if p['type'] == 'safe_calc']
    sb = rl1.ToolSandbox('data/rl_sandbox/copyprobe')
    sb.seed_files([p.format(i) for p in
                   ("brief-{}.txt", "note-{}.md", "ledger-{}.txt",
                    "summary-{}.txt") for i in range(10, 100)])
    tasks = fixed_eval_tasks()
    curve = []
    print(f'instrumented copy probe: {len(pairs)} pairs, measure every '
          f'{MEASURE_EVERY} epochs on {EVAL_TASKS} fixed tasks', flush=True)

    def writeout(stop_reason):
        out = {'protocol': 'copy-emergence-probe-v2 (informal)',
               'curve': curve, 'stop_reason': stop_reason,
               'wall_minutes': round((time.time() - t0) / 60, 1)}
        with open('data/copy_probe.json', 'w', encoding='utf-8') as f:
            json.dump(out, f, indent=2)

    # NOTE: training uses ALL pairs (calc/file/workflow/restraint) exactly
    # like v2 cold-start; measurement is calc-copying only.
    done_epochs = 0
    while done_epochs < MAX_EPOCHS:
        hist = train_sft(model, tok, pairs, epochs=MEASURE_EVERY,
                         lr=v2.COLDSTART_LR)
        done_epochs += MEASURE_EVERY
        loss = hist['sft_loss_history'][-1]
        rate, rows = measure(model, tok, tasks, sb)
        curve.append({'epoch': done_epochs, 'loss': round(loss, 4),
                      'adequacy': rate,
                      'sample_raw': rows[0]['raw'][:70]})
        print(f'epoch {done_epochs}: loss {loss:.3f} adequacy {rate:.3f} '
              f'({(time.time()-t0)/60:.0f} min)', flush=True)
        writeout('running')
        if rate >= EARLY_SUCCESS:
            writeout('copying-emerged')
            print('STOP: copying emerged', flush=True)
            return 0
        if done_epochs >= LOSS_FLOOR_EPOCHS and loss < LOSS_FLOOR and rate == 0.0:
            writeout('memorized-without-copying-substrate-ceiling')
            print('STOP: memorized without copying — substrate ceiling',
                  flush=True)
            return 0
    writeout('max-epochs-reached')
    print('reached max epochs', flush=True)
    return 0

if __name__ == '__main__':
    sys.exit(main() or 0)
