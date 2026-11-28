"""noise-aware interleaved throughput comparison: serial sft_step vs
sft_step_batched on identical data. Interleaves rounds to cancel machine-
load drift; reports per-round ratios, min ratio as robust statistic."""
import sys, time
sys.path.insert(0, '.')
import torch

from training.evidence_sft import sft_step, EOS_ID
from training.batched_sft import sft_step_batched
from training.pipeline import load_any_checkpoint, tokenizer_from_meta


def make_pairs(n, seed=0):
    import random
    rng = random.Random(seed)
    pairs = []
    for i in range(n):
        a, op, b = rng.randint(2, 98), rng.choice(['+', '-', '*']), rng.randint(2, 98)
        e = f"{a} {op} {b}"
        ph = rng.choice(["Please evaluate {e} using the calculator.",
                         "Work out {e} with the calculator.",
                         "Compute {e} for me."])
        pairs.append({"prompt": ph.format(e=e),
                      "target": "```tool\n{\"name\": \"safe_calc\", \"args\": {\"expr\": \"" + e + "\"}}\n```",
                      "weight_strings": []})
    return pairs


def main():
    torch.set_num_threads(1)
    torch.manual_seed(0)
    model, meta = load_any_checkpoint('data/lm_baseline/stage0.pt')
    tok = tokenizer_from_meta(meta)
    model.train()
    pairs = make_pairs(8)
    bs = 8

    # AdamW state pollutes comparability across arms; use zero-lr SGD so
    # weights never move and both arms measure pure step cost
    def fresh_opt():
        return torch.optim.SGD(model.parameters(), lr=0.0)

    rounds = []
    for r in range(3):
        # serial arm: 8 individual steps
        opt = fresh_opt()
        t0 = time.time()
        for p in pairs:
            sft_step(model, tok, p, opt)
        serial_t = time.time() - t0
        # batched arm: 1 step of 8
        opt = fresh_opt()
        t0 = time.time()
        for b0 in range(0, len(pairs), bs):
            sft_step_batched(model, tok, pairs[b0:b0 + bs], opt)
        batch_t = time.time() - t0
        rounds.append({"serial": serial_t, "batched": batch_t,
                       "ratio": serial_t / batch_t})
        print(f"round {r}: serial {serial_t:.1f}s batched {batch_t:.1f}s "
              f"speedup {serial_t / batch_t:.2f}x", flush=True)
    best = max(r["ratio"] for r in rounds)
    worst = min(r["ratio"] for r in rounds)
    print(f"speedup range {worst:.2f}x..{best:.2f}x over {len(rounds)} rounds")


if __name__ == "__main__":
    main()
