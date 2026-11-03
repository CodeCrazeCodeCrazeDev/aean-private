"""Agent/tool-use evaluation: preregistered cases, withheld splits, honest
scoring. Vendor benchmark scores do not transfer -- these measure whether
AEAN's own loop produces the expected tool calls and results.

A case = {id, prompt_ids, expect_tools (names that MUST be called),
          expect_substrings (in concatenated tool outputs),
          split ('dev' or 'heldout')}
Heldout cases are reported separately and must not be tuned on.
"""


def run_case(model, tokenizer, case, registry, approved=(), max_new=64):
    from aean.toolcall import agent_step
    step = agent_step(model, tokenizer, case["prompt_ids"], registry,
                      approved, max_new=max_new, temperature=0.0)
    called = {c["name"] for c in step["calls"] if c.get("name")}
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
