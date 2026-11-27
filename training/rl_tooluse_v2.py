"""rl-tooluse-v2 — corrected multi-domain RL for sandboxed tool use.
Predeclared protocol, frozen before any training result. v1 stays frozen
untouched; this module is the reactivation-gate-compliant successor under
the operator decision recorded in docs/DECISIONS.md (2026-11-27).

MEASURED DEFECTS IN V1 (data/rl_tooluse_v1.json + run log), each with its fix:

D1. Train/eval prompt-distribution mismatch [MEASURED]. v1 cold-start pairs
    use phrasings that NAME the tool ("Use the safe_calc tool"); v1 RL/eval
    tasks use paraphrases that mostly do not ("Please evaluate {e} using the
    calculator."). A 2M model cannot paraphrase-generalize from 56 pairs —
    pre-RL greedy success was 0.0 on every tool domain. The v1 abort
    condition checked emission on TRAIN-like tasks, so it never fired while
    reward was void on the real distribution.
    FIX: cold-start pairs are generated over the SAME phrasing family the RL
    tasks use (the exact templates of sample_task). Two paraphrase templates
    are reserved as held-out generalization probes — declared here:
    "Tell me what {e} is." and "I need {e} worked out." Cold-start is format
    teaching (SFT explicitly allowed in v1 design); RL supplies correctness.

D2. Degenerate restraint reward [MEASURED]. In v1 iter0 all 48 winners were
    restraint non-calls; winners-only RFT trained exclusively toward silence.
    FIX: restraint is measurement-only. Restraint winners are NEVER added to
    the RFT training set. Declared and frozen.

D3. No adequacy gate on the RL distribution [MEASURED]. v1 had no checkpoint
    that the cold-start can actually score reward on RL-distribution tasks.
    FIX: predeclared adequacy gate — after cold-start, greedy correct-call
    rate on fresh calc tasks (RL distribution) must be >= 0.5 before any RL
    iteration. If unmet: report COLDSTART-INSUFFICIENT as the experiment's
    verdict and stop. That outcome is a valid measured result.

EXPERIMENT (frozen): identical init checkpoint for control and rft arms.
control = cold-started model as-is; rft = same cold-start + N RFT iterations.
Measures the full RFT pipeline effect — declared, same as v1.

VERDICT RULE (frozen, same shape as v1):
  primary metric = mean greedy held-out success over (calc, file, workflow).
  RL-SUPPORTED: primary gain >= +0.10 AND no single-domain regression > 0.05
                AND restraint non-regression > 0.10.
  RL-HARMED:    primary gain <= -0.10.
  COLDSTART-INSUFFICIENT: adequacy gate unmet (no RL run at all).
  else          RL-NEUTRAL.
Secondary (declared): held-out paraphrase generalization success, reported
separately — never part of the primary verdict.
"""

import json

from training.rl_tooluse import (reward, sample_completions, sample_task)

# frozen hyperparameters
K_SAMPLES = 4
TEMPERATURE = 0.9
N_ITERATIONS = 3
TASKS_PER_DOMAIN_PER_ITER = 12
SFT_EPOCHS_PER_ITER = 1
RL_LR = 1e-4
COLDSTART_LR = 3e-4
COLDSTART_EPOCHS = 6
COLDSTART_PAIRS_PER_DOMAIN = 24
MAX_NEW = 96
SEED = 20260711
ADEQUACY_GATE = 0.5
ADEQUACY_N = 12
GAIN_FLOOR = 0.10
REGRESS_TOLERANCE = 0.05
RESTRAINT_TOLERANCE = 0.10

HELD_OUT_PARAPHRASES = ("Tell me what {e} is.",
                        "I need {e} worked out.")

NL = chr(10)


def gold_call(name, args):
    return "```tool" + NL + json.dumps({"name": name, "args": args}) + NL + "```"


def coldstart_pairs(rng):
    """SFT format pairs spanning the SAME phrasing family as the RL tasks
    (fix D1). Held-out paraphrases are never used here."""
    pairs = []
    for _ in range(COLDSTART_PAIRS_PER_DOMAIN):
        task = sample_task(rng, "calc")
        pairs.append({"type": "safe_calc", "q": task["prompt"],
                      "prompt": task["prompt"],
                      "target": gold_call("safe_calc", {"expr": task["expr"]}),
                      "gold": None, "expected_tool": None,
                      "expected_args": None, "weight_strings": []})
        task = sample_task(rng, "file")
        pairs.append({"type": "file_read", "q": task["prompt"],
                      "prompt": task["prompt"],
                      "target": gold_call("file_read", {"path": task["path"]}),
                      "gold": None, "expected_tool": None,
                      "expected_args": None, "weight_strings": []})
        task = sample_task(rng, "workflow")
        pairs.append({"type": "draft_write", "q": task["prompt"],
                      "prompt": task["prompt"],
                      "target": gold_call(
                          "draft_write",
                          {"path": task["path"],
                           "text": str(task["result"])}) + NL + "done",
                      "gold": None, "expected_tool": None,
                      "expected_args": None, "weight_strings": []})
        task = sample_task(rng, "restraint")
        pairs.append({"type": "restraint", "q": task["prompt"],
                      "prompt": task["prompt"],
                      "target": "Done.",
                      "gold": None, "expected_tool": None,
                      "expected_args": None, "weight_strings": []})
    rng.shuffle(pairs)
    return pairs


def adequacy_check(model, tok, sandbox, rng, eos_id=0):
    """D3 gate: greedy correct-call rate on fresh RL-distribution calc
    tasks. Returns (rate, rows)."""
    ok, rows = 0, []
    for _ in range(ADEQUACY_N):
        task = sample_task(rng, "calc")
        text = sample_completions(model, tok, task["prompt"], k=1,
                                  temperature=0.0, eos_id=eos_id,
                                  max_new=MAX_NEW)[0]
        r = reward(task, text, sandbox)
        rows.append({"expr": task["expr"], "reward": r,
                     "raw": text[:120]})
        ok += int(r >= 1.0)
    return ok / ADEQUACY_N, rows


def rft_iteration_v2(model, tok, train_sft_fn, rng, iteration, sandbox,
                     k=K_SAMPLES, tasks_per_domain=TASKS_PER_DOMAIN_PER_ITER,
                     temperature=TEMPERATURE, epochs=SFT_EPOCHS_PER_ITER,
                     lr=RL_LR, eos_id=0, log=None):
    """v1 iteration with fix D2: restraint never contributes training
    winners. Everything else identical in structure."""
    winners, stats = [], {"sampled": 0, "rewarded": 0, "per_domain": {}}
    for domain in ("calc", "file", "workflow", "restraint"):
        dom_tasks = [sample_task(rng, domain)
                     for _ in range(tasks_per_domain)]
        dom_win = 0
        for task in dom_tasks:
            best = None
            texts = sample_completions(model, tok, task["prompt"], k=k,
                                       temperature=temperature,
                                       eos_id=eos_id, max_new=MAX_NEW)
            for text in texts:
                stats["sampled"] += 1
                r = reward(task, text, sandbox)
                if r >= 1.0:
                    stats["rewarded"] += 1
                    if best is None:
                        best = text
            if best is not None:
                dom_win += 1
                # D2: restraint winners are measurement-only, never trained
                if domain != "restraint":
                    winners.append({
                        "type": domain, "q": task["prompt"],
                        "prompt": task["prompt"], "target": best,
                        "gold": best, "expected_tool": None,
                        "expected_args": None, "weight_strings": []})
        stats["per_domain"][domain] = {
            "tasks": len(dom_tasks), "won": dom_win}
    res = None
    if winners:
        res = train_sft_fn(model, tok, winners, epochs=epochs, lr=lr)
    if log:
        log(f"iter{iteration}: {stats['rewarded']}/{stats['sampled']} "
            f"rewarded, train-winners {len(winners)}, per-domain "
            f"{ {d: v['won'] for d, v in stats['per_domain'].items()} }")
    return stats, res, len(winners)


def generalization_probe(model, tok, sandbox, rng, eos_id=0, n=8):
    """Declared secondary: greedy correct-rate on the two held-out
    paraphrase templates the cold-start never saw."""
    ok = 0
    for _ in range(n):
        a, b = rng.randint(2, 99), rng.randint(2, 48)
        op = rng.choice(["+", "*", "-"])
        expr = f"{a} {op} {b}"
        ph = rng.choice(HELD_OUT_PARAPHRASES)
        task = {"domain": "calc", "prompt": ph.format(e=expr), "expr": expr}
        text = sample_completions(model, tok, task["prompt"], k=1,
                                  temperature=0.0, eos_id=eos_id,
                                  max_new=MAX_NEW)[0]
        ok += int(reward(task, text, sandbox) >= 1.0)
    return round(ok / n, 3)


def eval_success_v2(model, tok, rng, n_per_domain, sandbox, eos_id=0):
    """Greedy-decode fresh tasks; binary sandbox-executed success per
    domain. Same measurement shape as v1 eval_success."""
    rows = {}
    for domain in ("calc", "file", "workflow", "restraint"):
        ok, tot = 0, 0
        for _ in range(n_per_domain):
            task = sample_task(rng, domain)
            text = sample_completions(model, tok, task["prompt"], k=1,
                                      temperature=0.0, eos_id=eos_id,
                                      max_new=MAX_NEW)[0]
            ok += int(reward(task, text, sandbox) >= 1.0)
            tot += 1
        rows[domain] = {"n": tot,
                        "success": round(ok / tot, 3) if tot else 0.0}
    return rows


def primary_success(rows):
    tool = [rows[d]["success"] for d in ("calc", "file", "workflow")
            if d in rows]
    return sum(tool) / len(tool) if tool else 0.0


def verdict_v2(pre_rows, post_rows, adequacy_rate):
    """Frozen verdict rule. adequacy gate evaluated FIRST — if unmet, no
    RL was run and the verdict is COLDSTART-INSUFFICIENT."""
    if adequacy_rate < ADEQUACY_GATE:
        return {"verdict": "COLDSTART-INSUFFICIENT",
                "adequacy_rate": round(adequacy_rate, 3)}
    pre, post = primary_success(pre_rows), primary_success(post_rows)
    gain = post - pre
    regressions = []
    for d in ("calc", "file", "workflow"):
        if d in pre_rows and d in post_rows:
            regressions.append(
                pre_rows[d]["success"] - post_rows[d]["success"])
    restraint_reg = 0.0
    if "restraint" in pre_rows and "restraint" in post_rows:
        restraint_reg = (pre_rows["restraint"]["success"]
                         - post_rows["restraint"]["success"])
    if gain <= -GAIN_FLOOR:
        v = "RL-HARMED"
    elif gain >= GAIN_FLOOR and max(regressions or [0]) <= REGRESS_TOLERANCE \
            and restraint_reg <= RESTRAINT_TOLERANCE:
        v = "RL-SUPPORTED"
    else:
        v = "RL-NEUTRAL"
    return {"verdict": v, "adequacy_rate": round(adequacy_rate, 3),
            "primary_pre": round(pre, 3), "primary_post": round(post, 3),
            "primary_gain": round(gain, 3),
            "max_domain_regression": round(max(regressions or [0]), 3),
            "restraint_regression": round(restraint_reg, 3)}
