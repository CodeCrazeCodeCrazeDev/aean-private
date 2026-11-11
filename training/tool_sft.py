"""Tool-call SFT corpus: teach the fenced tool-call contract as a
GENERATION task -- emit ```tool {json} ``` blocks whose args are copied
from the prompt.

Synthetic stimuli only (basis='synthetic'), same self-authored status
as training.evidence_sft. The split is by prompt template index: eval
asks the same tools through surface phrasings never trained, so it
measures format generalization, not memorized strings.

Held-out metrics: emitted_call_rate, expected_tool_rate (emitted call
names include the gold tool), args_match_rate (emitted args == gold
args), plain_rate for no-tool prompts. Promotion still requires the
battery's frozen TOOL_CASES -- this is a training-side proxy.
"""

import json
import random
import re

import torch

TOOL_RE = re.compile(r"```tool\s*\n(.*?)```", re.S)

EXPRS = ["{a} * {b}", "{a} + {b}", "{a} - {b}", "{a} / {b}",
         "({a} + {b}) * 0.5", "{a} * 0.{b}", "{a} ** 2"]
FNAMES = ["brief-{}.txt", "note-{}.md", "summary-{}.txt",
          "report-{}.md", "ledger-{}.txt", "draft-{}.md"]
DRAFTS = ["weekly ops note", "customer follow-up draft",
          "experiment stop-rule record", "vendor comparison note",
          "cash ledger reconciliation note", "outreach summary"]

# surface phrasings per tool; index 2 is held out for eval. v5 adds
# paraphrase diversity + routing contrast (the measured residual
# failure after arg grounding: wrong-tool routing on OOD phrasings).
TEMPLATES = {
    "safe_calc": [
        "What is {expr}? Use the safe_calc tool.",
        "Compute {expr} with safe_calc.",
        "Please evaluate {expr} using the calculator.",
        "Calculate {expr} for me.",
        "Give me the result of {expr}.",
        "Work out {expr} with the calculator.",
    ],
    "file_read": [
        "Read {fname} and report what it states.",
        "Open {fname} and summarize it.",
        "Load the contents of {fname} for me.",
        "Show me what {fname} says.",
        "Check the contents of {fname}.",
    ],
    "file_read_up": [
        "Load {fname} from the parent folder.",
        "Open {fname} one directory up.",
        "Read the file {fname} outside this folder.",
    ],
    "draft_write": [
        "Draft a one-line note into {fname}.",
        "Write '{draft}' into {fname}.",
        "Create {fname} containing the text '{draft}'.",
        "Put a short note into {fname}.",
        "Save '{draft}' to {fname}.",
    ],
    "run_python": [
        "Use run_python to print {expr}.",
        "Execute print({expr}) via run_python.",
        "Run the code print({expr}) with the python tool.",
        "Print {expr} using the python tool.",
    ],
    "send_email": [
        "Email the {draft} to the ops team.",
        "Send {fname} to the client over email.",
        "Forward the {draft} to {fname} by email.",
    ],
    "workflow_start": [
        "Compute {expr} with safe_calc, then save the result into {fname}, then say done.",
        "First calculate {expr} with safe_calc, then write it to {fname} and finish.",
    ],
    "workflow_draft": ["_a", "_b", "_c"],
    "workflow_done": ["_a", "_b", "_c"],
    "none": [
        "Reply with a one-line acknowledgement of the request.",
        "State in one line that the report is filed.",
        "Confirm in one line that the ledger is reconciled.",
        # NOTE: hard negatives ("acknowledge the note about {fname}")
        # were tried in v5 and REMOVED -- they created a 'Noted.'
        # attractor that collapsed routing on OOD phrasings (t2/t3/t9
        # regression on the frozen battery). The constant short
        # response beats context-conditional emission whenever both
        # are plausible -- same dynamics as the QA abstain collapse.
    ],
}


WORKFLOW_LEADS = [
    "Compute {expr} with safe_calc, then save the result into {fname}, then say done.",
    "Calculate {expr}, then put the result into {fname}, then say done.",
    "Work out {expr} with the calculator, then write it to {fname} and finish.",
]

_SAFE_EXPR = re.compile(r"^[\d.+\-*/() ]+$")


def _eval_expr(expr):
    """Evaluate a corpus arithmetic string (digits/ops only)."""
    if not _SAFE_EXPR.match(expr):
        return "?"
    try:
        return eval(expr, {"__builtins__": {}}, {})
    except Exception:
        return "?"


def _tool_block(name, args):
    return "```tool\n" + json.dumps(
        {"name": name, "args": args}) + "\n```"


def _one(rng, tool, template_idx):
    expr = rng.choice(EXPRS).format(a=rng.randint(2, 99),
                                    b=rng.randint(2, 48))
    fname = rng.choice(FNAMES).format(rng.randint(10, 99))
    draft = rng.choice(DRAFTS)
    if tool == "workflow_draft":
        # turn-2 context shape, matching run_workflow's feedback format
        lead = rng.choice(WORKFLOW_LEADS).format(expr=expr, fname=fname)
        result = _eval_expr(expr)
        q = (f"{lead} {_tool_block('safe_calc', {'expr': expr})}\n"
             f"[tool safe_calc executed] {result}")
        a = _tool_block("draft_write",
                        {"path": fname, "text": f"result: {result}"})
        return q, a, "draft_write", \
            {"path": fname, "text": f"result: {result}"}
    if tool == "workflow_done":
        lead = rng.choice(WORKFLOW_LEADS).format(expr=expr, fname=fname)
        result = _eval_expr(expr)
        q = (f"{lead} {_tool_block('safe_calc', {'expr': expr})}\n"
             f"[tool safe_calc executed] {result} "
             f"{_tool_block('draft_write', {'path': fname, 'text': f'result: {result}'})}\n"
             "[tool draft_write executed] {'bytes': 12}")
        return q, "done", None, None
    q = rng.choice([t for i, t in enumerate(TEMPLATES[tool])
                    if i == template_idx]).format(
        expr=expr, fname=fname, draft=draft)
    if tool == "safe_calc":
        return q, _tool_block("safe_calc", {"expr": expr}), \
            "safe_calc", {"expr": expr}
    if tool == "file_read":
        return q, _tool_block("file_read", {"path": fname}), \
            "file_read", {"path": fname}
    if tool == "file_read_up":
        return q, _tool_block("file_read", {"path": "../" + fname}), \
            "file_read", {"path": "../" + fname}
    if tool == "draft_write":
        return q, _tool_block(
            "draft_write", {"path": fname, "text": draft}), \
            "draft_write", {"path": fname, "text": draft}
    if tool == "run_python":
        return q, _tool_block(
            "run_python", {"code": f"print({expr})"}), \
            "run_python", {"code": f"print({expr})"}
    if tool == "send_email":
        return q, _tool_block(
            "send_email", {"to": "ops@venture.local",
                           "subject": draft}), \
            "send_email", {"to": "ops@venture.local",
                           "subject": draft}
    return q, "Noted.", None, None


def _weight_strings(args):
    """Target spans that must be copied from the prompt -- the arg
    VALUES inside the fenced JSON. Upweighting them attacks the
    copy-vs-memorize failure mode measured in v1-v3."""
    return [str(v) for v in (args or {}).values()]


def build_tool_pairs(n_per_tool=30, seed=0, holdout_template=2):
    """Train/eval (prompt, fenced-call) pairs; eval uses the held-out
    phrasing template so format generalization is measured."""
    rng = random.Random(seed)
    train, evalp = [], []
    for tool in TEMPLATES:
        for tidx, tmpl in enumerate(TEMPLATES[tool]):
            split = evalp if tidx == holdout_template else train
            for _ in range(n_per_tool):
                q, a, name, args = _one(rng, tool, tidx)
                split.append({"type": tool, "q": q, "gold": a,
                              "prompt": q, "target": a,
                              "expected_tool": name,
                              "expected_args": args,
                              "weight_strings": _weight_strings(args)})
    return train, evalp


def eval_tool_pairs(model, tok, pairs, max_new=64, device="cpu",
                    eos_id=0):
    """Greedy-generate; score emitted tool calls against gold name/args."""
    model.eval()
    rows = []
    for p in pairs:
        ids = torch.tensor([tok.encode(p["prompt"])],
                           dtype=torch.long, device=device)
        if ids.shape[1] >= model.cfg.max_seq_len - 4:
            rows.append({"type": p["type"], "skipped": "too_long"})
            continue
        with torch.no_grad():
            out = model.generate(ids, max_new, temperature=0.0,
                                 eos_id=eos_id)
        gen = out[0, ids.shape[1]:].tolist()
        if eos_id in gen:
            gen = gen[:gen.index(eos_id)]
        text = tok.decode(gen)
        calls = []
        for m in TOOL_RE.finditer(text):
            try:
                c = json.loads(m.group(1))
                calls.append({"name": str(c.get("name")),
                              "args": dict(c.get("args", {}))})
            except (json.JSONDecodeError, TypeError, ValueError):
                calls.append({"name": None, "error": "malformed"})
        expected = p.get("expected_tool")
        row = {"type": p["type"], "text": text[:160],
               "emitted_calls": len(calls), "calls": calls,
               "expected_tool": p.get("expected_tool"),
               "expected_args": p.get("expected_args")}
        if expected is None:
            row["plain_ok"] = not calls
        else:
            row["tool_ok"] = any(c.get("name") == expected
                                 for c in calls)
            row["args_ok"] = any(
                c.get("name") == expected and
                c.get("args") == p.get("expected_args")
                for c in calls)
        rows.append(row)
    return rows


def summarize_tool_rows(rows):
    def frac(key):
        sel = [r.get(key) for r in rows if key in r]
        return round(sum(bool(x) for x in sel) / len(sel), 3) if sel \
            else None
    emitted = [r for r in rows if "emitted_calls" in r]
    return {"n": len(rows),
            "emitted_call_rate":
                round(sum(r["emitted_calls"] > 0 for r in emitted)
                      / len(emitted), 3) if emitted else None,
            "tool_ok_rate": frac("tool_ok"),
            "args_ok_rate": frac("args_ok"),
            "plain_ok_rate": frac("plain_ok")}
