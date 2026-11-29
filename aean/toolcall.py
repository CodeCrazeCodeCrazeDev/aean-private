"""Tool-calling layer for the agent loop.

The model emits calls as fenced blocks:

    ```tool
    {"name": "safe_calc", "args": {"expr": "2+2"}}
    ```

parse_tool_calls() extracts them; a ToolRegistry maps names to bounded
callables (the ops.adapters tools by default). run_calls() executes ONLY
tools the caller marks approved -- everything else comes back
status='needs_approval'. Real external side effects still go through the
kernel's execute_tool() permission gate; this layer decides nothing about
permissions itself.
"""

import json
import re

import torch

TOOL_RE = re.compile(r"```tool\s*\n(.*?)```", re.S)


def parse_tool_calls(text: str) -> list:
    """Extract tool calls from model text. Malformed blocks are reported,
    not silently dropped -- a bad call is evidence about the model."""
    calls = []
    for m in TOOL_RE.finditer(text):
        try:
            c = json.loads(m.group(1))
            calls.append({"name": str(c["name"]),
                          "args": dict(c.get("args", {}))})
        except (json.JSONDecodeError, KeyError, TypeError) as e:
            calls.append({"name": None, "args": {},
                          "error": f"malformed tool call: {e}"})
    return calls


class ToolRegistry:
    """name -> callable(args:dict)->dict. `side_effect` flags tools that
    must never run without an explicit approval path."""

    def __init__(self):
        self.tools = {}

    def register(self, name: str, fn, side_effect: bool = False):
        self.tools[name] = {"fn": fn, "side_effect": side_effect}
        return self

    def names(self) -> list:
        return sorted(self.tools)


def default_registry(root: str) -> ToolRegistry:
    """Wire the bounded ops adapters under an approved filesystem root.
    All are draft/read-only; nothing sends, spends or touches the network.
    """
    from ops.adapters import (safe_calc, make_file_read, make_draft_write,
                              make_run_python)
    return (ToolRegistry()
            .register("safe_calc", safe_calc)
            .register("file_read", make_file_read(root))
            .register("draft_write", make_draft_write(root))
            .register("run_python", make_run_python(root),
                      side_effect=True))


def gate2_registry(root: str, operator=None,
                   ledger: str | None = None,
                   venture_id: int | None = None) -> ToolRegistry:
    """Gate-2 draft-only adapters: analytics/finance READS over the
    local kernel store / venture JSONL, plus consent-gated CRM and
    support DRAFTS. No providers are wired -- every tool is read or
    draft-only by construction, and live actions still need a named
    provider plus per-action operator approval."""
    from ops.adapters import (make_analytics_snapshot, make_crm_draft,
                              make_support_draft, make_finance_snapshot)
    reg = ToolRegistry()
    if operator is not None:
        reg.register("analytics_snapshot",
                     make_analytics_snapshot(operator, venture_id))
    reg.register("crm_draft", make_crm_draft(root))
    reg.register("support_draft", make_support_draft(root))
    if ledger is not None:
        reg.register("finance_snapshot", make_finance_snapshot(ledger))
    return reg


def run_calls(calls: list, registry: ToolRegistry,
              approved: tuple = ()) -> list:
    """Execute non-side-effect tools plus anything named in `approved`.
    `approved` is the caller's record that a permission gate passed -- this
    function does not grant authority, it consumes it."""
    results = []
    for c in calls:
        if c.get("error"):
            results.append({**c, "status": "rejected"})
            continue
        t = registry.tools.get(c.get("name"))
        if t is None:
            results.append({**c, "status": "unknown_tool"})
            continue
        if t["side_effect"] and c.get("name") not in approved:
            results.append({**c, "status": "needs_approval"})
            continue
        try:
            results.append({**c, "status": "executed",
                            "result": t["fn"](c["args"])})
        except Exception as e:                           # tool boundary
            results.append({**c, "status": "error", "error": str(e)})
    return results


def agent_step(model, tokenizer, prompt_ids: torch.Tensor,
               registry: ToolRegistry, approved: tuple = (),
               max_new: int = 64, temperature: float = 0.0,
               call_limit: int | None = None) -> dict:
    """One agent turn: generate -> parse tool calls -> execute approved.
    Returns the raw text plus structured results; the caller decides
    whether a second turn feeds tool outputs back."""
    ids = model.generate(prompt_ids, max_new, temperature)
    text = tokenizer.decode(ids[0].tolist()) \
        if hasattr(tokenizer, "decode") else str(ids[0].tolist())
    calls = parse_tool_calls(text)
    if call_limit is not None:
        skipped = calls[call_limit:]
        calls = calls[:call_limit]
    else:
        skipped = []
    results = run_calls(calls, registry, approved)
    results += [{"name": c.get("name"), "status": "skipped_limit",
                 "error": "tool_call_limit reached"} for c in skipped]
    return {"text": text, "calls": calls, "results": results}


def run_workflow(model, tokenizer, prompt_ids: torch.Tensor,
                 registry: ToolRegistry, approved: tuple = (),
                 max_turns: int = 4, max_new: int = 64,
                 tool_call_limit: int = 8) -> dict:
    """Long-running tool workflow: loop generate -> execute approved
    tools -> feed results back, until the model emits no calls, the turn
    cap or the tool-call limit hits. `max_turns`/`tool_call_limit` are the
    local 'reasoning effort' knobs -- bounded work, honest accounting."""
    ids, turns, calls_used, stopped = prompt_ids, [], 0, "no_more_calls"
    for _ in range(max_turns):
        remaining = tool_call_limit - calls_used
        if remaining <= 0:
            stopped = "limit"
            break
        step = agent_step(model, tokenizer, ids, registry, approved,
                          max_new=max_new, temperature=0.0,
                          call_limit=remaining)
        turns.append(step)
        done = [r for r in step["results"]
                if r["status"] in ("executed", "error")]
        calls_used += len(step["calls"])
        if not done or calls_used >= tool_call_limit:
            stopped = "limit" if calls_used >= tool_call_limit \
                else "no_more_calls"
            break
        feedback = "\n".join(
            f"[tool {r['name']} {r['status']}] {str(r.get('result') or r.get('error'))[:300]}"
            for r in done)
        fb_ids = tokenizer.encode(feedback) if hasattr(tokenizer, "encode") \
            else None
        if fb_ids is None:
            stopped = "no_tokenizer_feedback"
            break
        ids = torch.cat([ids, torch.tensor([fb_ids])], dim=1)
    return {"turns": turns, "tool_calls": calls_used,
            "stopped": stopped, "effort": {"max_turns": max_turns,
                                           "max_new": max_new,
                                           "tool_call_limit": tool_call_limit}}
