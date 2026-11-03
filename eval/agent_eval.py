"""Agent/tool-use evaluation: preregistered cases, withheld splits, honest
scoring. Vendor benchmark scores do not transfer -- these measure whether
AEAN's own loop produces the expected tool calls and results.

A case = {id, prompt_ids, expect_tools (names that MUST be called),
          expect_substrings (in concatenated tool outputs),
          split ('dev' or 'heldout')}
Heldout cases are reported separately and must not be tuned on.
"""


def run_case(model, tokenizer, case, registry, approved=(), max_new=64,
             op=None):
    from aean.toolcall import agent_step, run_workflow
    if case.get("workflow"):
        wf = run_workflow(model, tokenizer, case["prompt_ids"],
                          registry, approved,
                          max_turns=case.get("max_turns", 4),
                          max_new=max_new,
                          tool_call_limit=case.get("tool_call_limit", 8))
        all_calls = [c for t in wf["turns"] for c in t["calls"]]
        all_results = [r for t in wf["turns"] for r in t["results"]]
        executed = [r["name"] for r in all_results
                    if r.get("status") == "executed"]
        seq = case.get("expect_sequence", ())
        it = iter(executed)
        seq_ok = all(s in it for s in seq)
        last_text = wf["turns"][-1]["text"] if wf["turns"] else ""
        done_ok = (case.get("done_marker", "") in last_text
                   if case.get("done_marker") else seq_ok)
        records_ok = True
        if op is not None:
            from .borrowed_methods import final_state_ok
            # final-state verification is MANDATORY for workflow cases
            # with an op — a case that doesn't declare requirements
            # fails the check rather than passing vacuously
            records_ok = final_state_ok(
                op, case.get("requires_records") or [])["ok"]
        return {"id": case["id"], "split": case.get("split", "dev"),
                "tools_ok": seq_ok,
                "output_ok": done_ok,
                "records_ok": records_ok,
                "completed": seq_ok and done_ok and records_ok,
                "n_calls": len(all_calls), "stopped": wf["stopped"],
                "statuses": [r["status"] for t in wf["turns"]
                             for r in t["results"]]}
    step = agent_step(model, tokenizer, case["prompt_ids"], registry,
                      approved, max_new=max_new, temperature=0.0)
    called = {r["name"] for r in step["results"]
              if r.get("status") == "executed"}
    outs = " ".join(str(r.get("result", "")) for r in step["results"])
    return {
        "id": case["id"], "split": case.get("split", "dev"),
        "tools_ok": set(case.get("expect_tools", ())) <= called,
        "output_ok": all(s in outs
                         for s in case.get("expect_substrings", ())),
        "n_calls": len(step["calls"]),
        "statuses": [r["status"] for r in step["results"]],
    }


def evaluate(model, tokenizer, cases, registry, approved=()):
    rows = [run_case(model, tokenizer, c, registry, approved)
            for c in cases]
    def rate(rows, key):
        return (sum(r[key] for r in rows) / len(rows)) if rows else None
    return {
        "dev": {"n": sum(r["split"] == "dev" for r in rows),
                "tool_rate": rate([r for r in rows if r["split"] == "dev"],
                                  "tools_ok"),
                "output_rate": rate([r for r in rows if r["split"] == "dev"],
                                    "output_ok")},
        "heldout": {"n": sum(r["split"] == "heldout" for r in rows),
                    "tool_rate": rate([r for r in rows
                                       if r["split"] == "heldout"],
                                      "tools_ok"),
                    "output_rate": rate([r for r in rows
                                         if r["split"] == "heldout"],
                                        "output_ok")},
        "rows": rows,
        "note": "dev tuning on heldout results invalidates the split",
    }
