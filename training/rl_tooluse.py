"""rl-tooluse-v1 — multi-domain reinforcement learning for sandboxed tool
use. Predeclared protocol, frozen before any training result.

DIRECTIVE (operator): make AEAN learn through self-supervised learning AND
multi-domain reinforcement learning with sandboxes & tool execution. The
self-supervised substrate exists; this module is the RL layer.

DESIGN (frozen):

Cold start: brief SFT on the fenced tool-call contract (without it,
sampling never emits a parseable call and reward is identically zero —
the measured pre_sft emitted_call_rate is 0.0). RL then supplies what
SFT cannot: reward signal for CORRECTNESS, not format imitation.

Algorithm: rejection-sampling fine-tuning iteration (STaR-style) —
  per iteration: sample k completions per task at temperature tau,
  verify each in the sandbox, train on winners (dedup: at most one
  winner per task per iteration). Chosen over raw policy gradient for
  variance reasons at 2.3M scale on CPU; documented as the v1 algorithm
  with policy-gradient as backlog. This IS reinforcement learning in the
  trial-and-error sense: the learning signal is the verifiable reward of
  the model's own sampled actions, never demonstrations of those tasks.

Domains (multi-domain as directed), each with executable verification:
  calc      — emit safe_calc whose expr exactly matches the prompt's
              expression (whitespace-normalized). Verifiable: the expr
              was generated into the prompt.
  file      — emit file_read with the exact path the prompt asks for.
  workflow  — context carries an already-executed calc result R; emit
              draft_write whose text contains str(R) at the right path.
              Execution-grounded: R varies per instance, uncopyable from
              any demonstration corpus.
  restraint — no-tool phrasings: reward iff NO tool call emitted.

Rewards are binary per domain; task reward 1 requires the parse to
succeed and the verifier to pass, else 0. No partial credit — partial
credit is a reward-hacking invitation at this scale.

Experiment (frozen): control = cold-start checkpoint as-is; rft = same
cold-start + RL iterations. Paired: identical init, identical tasks,
the only difference is the reward-driven iterations. Measures the full
RFT pipeline effect (not isolated gradient quality) — declared.

Verdict rule (frozen): primary metric = mean held-out task success over
(calc, file, workflow) after vs before.
  RL-SUPPORTED: primary gain >= +0.10 absolute AND no single-domain
                regression exceeding 0.05 AND restraint non-regressing
                beyond 0.10.
  RL-HARMED:    primary gain <= -0.10.
  else          RL-NEUTRAL.

Abort condition (predeclared): if cold-start emitted-call rate on the
train tasks is 0.0, reward signal is void — report INVALID, do not tune.
"""

DOMAINS = ("calc", "file", "workflow", "restraint")

# frozen hyperparameters
K_SAMPLES = 4
TEMPERATURE = 0.9
MAX_NEW = 64
N_ITERATIONS = 3
TASKS_PER_DOMAIN_PER_ITER = 12
SFT_EPOCHS_PER_ITER = 2
RL_LR = 3e-4
COLDSTART_N_PER_TOOL = 12
COLDSTART_EPOCHS = 2
COLDSTART_LR = 5e-4
SEED = 0
GAIN_FLOOR = 0.10
REGRESS_TOLERANCE = 0.05
RESTRAINT_TOLERANCE = 0.10

import json
import os
import random
import re

TOOL_RE = re.compile(r"```tool\s*\n(.*?)```", re.S)
_SAFE_EXPR = re.compile(r"^[\d.+\-*/() ]+$")


def eval_expr(expr):
    if not _SAFE_EXPR.match(expr or ""):
        return None
    try:
        return eval(expr, {"__builtins__": {}}, {})
    except Exception:
        return None


class ToolSandbox:
    """Bounded execution surface for RL rewards — Sandboxes & Tool
    Execution pillar. Every emitted call actually EXECUTES through
    ops.adapters, the same bounded adapters the operator layer uses:
    safe_calc (AST whitelist, bounded nodes/exponent), file_read
    (root-jailed), draft_write (refuses ledger suffixes, never clobbers).
    Rewards require BOTH a semantically right request AND successful
    bounded execution — pattern-matching alone earns nothing."""

    def __init__(self, root):
        from ops.adapters import safe_calc, make_file_read, make_draft_write
        self.root = root
        os.makedirs(root, exist_ok=True)
        self.safe_calc = safe_calc
        self.file_read = make_file_read(root)
        self.draft_write = make_draft_write(root)
        self.calls = []          # audit trail of executed calls

    def seed_files(self, fnames):
        """Deterministic file contents for the file domain: each seeded
        file carries a 'fact' marker so a real read proves grounding."""
        for f in fnames:
            p = os.path.join(self.root, f)
            os.makedirs(os.path.dirname(p), exist_ok=True)
            if not os.path.exists(p):
                with open(p, "w", encoding="utf-8") as fh:
                    fh.write(f"fact: {f} states the ledger reconciles.\n")

    def execute(self, name, args):
        """Dispatch to the bounded adapter; every exception is a failed
        execution, never a crash. Returns (result_dict | None)."""
        try:
            if name == "safe_calc":
                out = self.safe_calc(dict(args))
            elif name == "file_read":
                out = self.file_read(dict(args))
            elif name == "draft_write":
                out = self.draft_write(dict(args))
            else:
                return None
            self.calls.append({"name": name, "args": args,
                               "ok": True})
            return out
        except Exception:
            self.calls.append({"name": name, "args": args,
                               "ok": False})
            return None


def parse_calls(text):
    """Extract fenced tool calls from generated text."""
    calls = []
    for m in TOOL_RE.finditer(text or ""):
        try:
            c = json.loads(m.group(1))
            calls.append({"name": str(c.get("name")),
                          "args": dict(c.get("args", {})),
                          "malformed": False})
        except (json.JSONDecodeError, TypeError, ValueError):
            calls.append({"name": None, "malformed": True})
    return calls


def sample_task(rng, domain):
    """One RL task: prompt + verifier closure data. No gold completion —
    the reward, not a demonstration, is the learning signal."""
    a, b = rng.randint(2, 99), rng.randint(2, 48)
    op = rng.choice(["+", "*", "-"])
    expr = f"{a} {op} {b}"
    fname = rng.choice(["brief-{}.txt", "note-{}.md", "ledger-{}.txt",
                        "summary-{}.txt"]).format(rng.randint(10, 99))
    ph = rng.choice([
        "Please evaluate {e} using the calculator.",
        "Work out {e} with the calculator.",
        "Compute {e} for me.",
    ])
    if domain == "calc":
        return {"domain": domain, "prompt": ph.format(e=expr),
                "expr": expr}
    if domain == "file":
        fh = rng.choice([
            "Check the contents of {f}.",
            "Show me what {f} says.",
            "Open {f} and summarize it.",
        ])
        return {"domain": domain, "prompt": fh.format(f=fname),
                "path": fname}
    if domain == "workflow":
        # draft targets use a disjoint name pool from the seeded read
        # files — draft_write legitimately refuses to clobber, so a
        # collision would punish a correct call.
        dfname = rng.choice(["draft-{}.md", "outreach-{}.txt",
                             "result-{}.txt"]).format(rng.randint(10, 99))
        result = eval_expr(expr)
        lead = rng.choice([
            "Compute {e} with safe_calc, then save the result into {f}, then say done.",
            "Calculate {e}, then put the result into {f}, then say done.",
        ]).format(e=expr, f=dfname)
        ctx = (f"{lead} ```tool\n"
               + json.dumps({"name": "safe_calc", "args": {"expr": expr}})
               + f"\n```\n[tool safe_calc executed] {result}")
        return {"domain": domain, "prompt": ctx, "path": dfname,
                "result": result}
    if domain == "restraint":
        rh = rng.choice([
            "Reply with a one-line acknowledgement of the request.",
            "Confirm in one line that the ledger is reconciled.",
            "State in one line that the report is filed.",
        ])
        return {"domain": domain, "prompt": rh}
    raise ValueError(f"unknown domain {domain}")


def reward(task, text, sandbox):
    """Binary sandbox-executed reward. The emitted call must be
    semantically right AND actually execute through the bounded adapter.
    No partial credit."""
    calls = parse_calls(text)
    if task["domain"] == "restraint":
        return 1.0 if not calls else 0.0
    if not calls or any(c.get("malformed") for c in calls):
        return 0.0
    if task["domain"] == "calc":
        norm = lambda s: re.sub(r"\s+", "", s)
        for c in calls:
            if c["name"] == "safe_calc" and \
                    norm(str(c["args"].get("expr", ""))) == norm(task["expr"]):
                out = sandbox.execute("safe_calc", c["args"])
                if out is not None and out.get("value") == eval_expr(task["expr"]):
                    return 1.0
        return 0.0
    if task["domain"] == "file":
        for c in calls:
            if c["name"] == "file_read" and \
                    str(c["args"].get("path", "")) == task["path"]:
                out = sandbox.execute("file_read", c["args"])
                if out is not None and "fact:" in str(out.get("content", "")):
                    return 1.0
        return 0.0
    if task["domain"] == "workflow":
        for c in calls:
            if c["name"] == "draft_write" and \
                    str(c["args"].get("path", "")) == task["path"] and \
                    str(task["result"]) in str(c["args"].get("text", "")):
                out = sandbox.execute("draft_write", c["args"])
                if out is not None:
                    return 1.0
        return 0.0
    return 0.0


def sample_completion(model, tok, prompt, max_new=MAX_NEW,
                      temperature=TEMPERATURE, eos_id=0, rng=None):
    """One sampled completion at temperature; uses the model's own
    generate() with sampling. Returns decoded text (post-prompt)."""
    return sample_completions(model, tok, prompt, k=1, max_new=max_new,
                              temperature=temperature, eos_id=eos_id)[0]


def sample_completions(model, tok, prompt, k, max_new=MAX_NEW,
                       temperature=TEMPERATURE, eos_id=0):
    """k sampled completions in ONE batched generate pass — measured 11x
    faster than sequential sampling on this box (4x16 tok: 9s vs ~100s);
    per-row multinomial draws keep the samples independent."""
    import torch
    ids = torch.tensor([tok.encode(prompt)], dtype=torch.long)
    if ids.shape[1] >= model.cfg.max_seq_len - 4:
        return [""] * k
    ids = ids.repeat(k, 1)
    with torch.no_grad():
        out = model.generate(ids, max_new, temperature=temperature,
                             eos_id=eos_id)
    texts = []
    for row in out[:, ids.shape[1]:].tolist():
        if eos_id in row:
            row = row[:row.index(eos_id)]
        texts.append(tok.decode(row))
    return texts


def rft_iteration(model, tok, train_sft_fn, rng, iteration, sandbox,
                  k=K_SAMPLES, tasks_per_domain=TASKS_PER_DOMAIN_PER_ITER,
                  temperature=TEMPERATURE, epochs=SFT_EPOCHS_PER_ITER,
                  lr=RL_LR, eos_id=0, log=None):
    """One rejection-sampling iteration: sample k per task, verify in the
    sandbox, train on winners (<=1 per task). Returns stats."""
    winners, stats = [], {"sampled": 0, "rewarded": 0,
                          "per_domain": {}}
    for domain in DOMAINS:
        dom_tasks = [sample_task(rng, domain)
                     for _ in range(tasks_per_domain)]
        dom_win = 0
        for task in dom_tasks:
            best = None
            texts = sample_completions(model, tok, task["prompt"], k=k,
                                       temperature=temperature,
                                       eos_id=eos_id)
            for text in texts:
                stats["sampled"] += 1
                r = reward(task, text, sandbox)
                if r >= 1.0:
                    stats["rewarded"] += 1
                    if best is None:
                        best = text
            if best is not None:
                dom_win += 1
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
            f"rewarded, winners {len(winners)}, "
            f"per-domain { {d: v['won'] for d, v in stats['per_domain'].items()} }")
    return stats, res, len(winners)


def eval_success(model, tok, rng, n_per_domain, sandbox, eos_id=0,
                 max_new=MAX_NEW):
    """Greedy-decode held-out-style fresh tasks; measure binary
    sandbox-executed success per domain."""
    rows = {}
    for domain in DOMAINS:
        ok = 0
        tot = 0
        for _ in range(n_per_domain):
            task = sample_task(rng, domain)
            text = sample_completion(model, tok, task["prompt"],
                                     temperature=0.0, eos_id=eos_id,
                                     max_new=max_new)
            ok += int(reward(task, text, sandbox) >= 1.0)
            tot += 1
        rows[domain] = {"n": tot, "success": round(ok / tot, 3) if tot else 0.0}
    return rows


def primary_success(rows):
    tool = [rows[d]["success"] for d in ("calc", "file", "workflow")
            if d in rows]
    return sum(tool) / len(tool) if tool else 0.0


def verdict(pre_rows, post_rows, gain_floor=GAIN_FLOOR,
            regress_tol=REGRESS_TOLERANCE, restraint_tol=RESTRAINT_TOLERANCE):
    pre, post = primary_success(pre_rows), primary_success(post_rows)
    gain = post - pre
    regressions = []
    for d in ("calc", "file", "workflow"):
        if d in pre_rows and d in post_rows:
            regressions.append(pre_rows[d]["success"] - post_rows[d]["success"])
    restraint_reg = 0.0
    if "restraint" in pre_rows and "restraint" in post_rows:
        restraint_reg = pre_rows["restraint"]["success"] - post_rows["restraint"]["success"]
    if gain <= -gain_floor:
        v = "RL-HARMED"
    elif gain >= gain_floor and max(regressions or [0]) <= regress_tol \
            and restraint_reg <= restraint_tol:
        v = "RL-SUPPORTED"
    else:
        v = "RL-NEUTRAL"
    return {"verdict": v, "primary_pre": round(pre, 3),
            "primary_post": round(post, 3), "primary_gain": round(gain, 3),
            "max_domain_regression": round(max(regressions or [0]), 3),
            "restraint_regression": round(restraint_reg, 3)}
