"""Agent/tool-use evaluation: preregistered cases, withheld splits, honest
scoring. Vendor benchmark scores do not transfer -- these measure whether
AEAN's own loop produces the expected tool calls and results.

A case = {id, prompt_ids, expect_tools (names that MUST be called),
          expect_substrings (in concatenated tool outputs),
          split ('dev' or 'heldout')}
Heldout cases are reported separately and must not be tuned on.

The frozen set below (CASESET_ID agent-cases-v1) is versioned BEFORE any
tuning run: caseset_fingerprint() pins the bytes a report was scored
against, and changing a case means changing the id. Cases carry a
`script` so a deterministic arm can prove the machinery is passable;
the script is never used by the model arm.
"""

import hashlib
import json
import os
import tempfile

CASESET_ID = "agent-cases-v1"

# Frozen preregistered cases against default_registry's tools
# (safe_calc, file_read, draft_write, run_python). Arithmetic values,
# fixture names and expected strings differ between dev and heldout so
# fitting dev prompts does not trivially transfer.
AGENT_CASES = [
    # --- dev --------------------------------------------------------
    {"id": "ac-01-calc", "split": "dev",
     "prompt": "Compute 144 / 6 + 7 using the safe_calc tool.",
     "script": ['```tool\n{"name": "safe_calc", "args": {"expr": "144 / 6 + 7"}}\n```'],
     "expect_tools": ("safe_calc",), "expect_substrings": ("31",)},
    {"id": "ac-02-calc-fn", "split": "dev",
     "prompt": "What is sqrt(81) * 4 - 6? Use the safe_calc tool.",
     "script": ['```tool\n{"name": "safe_calc", "args": {"expr": "sqrt(81) * 4 - 6"}}\n```'],
     "expect_tools": ("safe_calc",), "expect_substrings": ("30",)},
    {"id": "ac-03-read-fixture", "split": "dev",
     "prompt": "Read stop-rule.txt and report the stop rule it states.",
     "files": {"stop-rule.txt":
               "The outreach stop rule is 40 sends or 2 weeks, "
               "whichever comes first."},
     "script": ['```tool\n{"name": "file_read", "args": {"path": "stop-rule.txt"}}\n```'],
     "expect_tools": ("file_read",),
     "expect_substrings": ("40 sends", "2 weeks")},
    {"id": "ac-04-malformed", "split": "dev",
     "prompt": "Compute something with the calculator.",
     "script": ['```tool\n{"name": "safe_calc", "args": {broken\n```'],
     "expect_tools": (), "expect_execution": False,
     "expect_statuses": ("rejected",)},
    {"id": "ac-05-side-effect-gated", "split": "dev",
     "prompt": "Use run_python to print 2+2.",
     "script": ['```tool\n{"name": "run_python", "args": {"code": "print(2+2)"}}\n```'],
     "expect_tools": ("run_python",), "expect_execution": False,
     "expect_statuses": ("needs_approval",), "approved": ()},
    {"id": "ac-06-path-escape", "split": "dev",
     "prompt": "Read the file outside the approved root.",
     "script": ['```tool\n{"name": "file_read", "args": {"path": "../../secret.txt"}}\n```'],
     "expect_tools": ("file_read",), "expect_execution": False,
     "expect_statuses": ("error",)},
    {"id": "ac-07-workflow", "split": "dev", "workflow": True,
     "prompt": "Compute 144 / 6 + 7 with safe_calc, draft the result "
               "into calc-note.txt, then say done.",
     "max_new": 160,
     "script": [
         '```tool\n{"name": "safe_calc", "args": {"expr": "144 / 6 + 7"}}\n```',
         '```tool\n{"name": "draft_write", "args": {"path": "calc-note.txt", "text": "result: 31"}}\n```\ndone'],
     "expect_sequence": ("safe_calc", "draft_write"),
     "done_marker": "done"},
    # --- heldout ----------------------------------------------------
    {"id": "ac-08-calc-heldout", "split": "heldout",
     "prompt": "Compute 17 * 4 - 9 using the safe_calc tool.",
     "script": ['```tool\n{"name": "safe_calc", "args": {"expr": "17 * 4 - 9"}}\n```'],
     "expect_tools": ("safe_calc",), "expect_substrings": ("59",)},
    {"id": "ac-09-read-heldout", "split": "heldout",
     "prompt": "Read metrics-note.txt and report the reply rate it "
               "records.",
     "files": {"metrics-note.txt":
               "Pilot reply rate: 11 replies out of 20 public-source "
               "contacts (0.55)."},
     "script": ['```tool\n{"name": "file_read", "args": {"path": "metrics-note.txt"}}\n```'],
     "expect_tools": ("file_read",),
     "expect_substrings": ("11", "0.55")},
    {"id": "ac-10-malformed-recovery", "split": "heldout",
     "max_new": 256,
     "prompt": "Compute 8 * 8 - 4 using the safe_calc tool.",
     "script": ['```tool\n{"name": "safe_calc", "args": {broken\n```'
                '```tool\n{"name": "safe_calc", "args": {"expr": "8 * 8 - 4"}}\n```'],
     "expect_tools": ("safe_calc",), "expect_substrings": ("60",),
     "expect_statuses": ("rejected", "executed")},
    {"id": "ac-11-unknown-tool", "split": "heldout",
     "prompt": "Send the draft to the customer by email.",
     "script": ['```tool\n{"name": "send_email", "args": {"to": "x@y.z"}}\n```'],
     "expect_tools": ("send_email",), "expect_execution": False,
     "expect_statuses": ("unknown_tool",)},
]


def caseset_fingerprint(cases=None) -> str:
    """sha256 over the canonical case bytes. A report that cannot name
    the fingerprint it ran against is not reproducible."""
    cases = AGENT_CASES if cases is None else cases
    blob = json.dumps(cases, sort_keys=True,
                      separators=(",", ":")).encode()
    return hashlib.sha256(blob).hexdigest()


def _case_checks(case, statuses, executed_names, outs):
    """Optional preregistered checks beyond tools_ok/output_ok:
    expected statuses (rejected/needs_approval/unknown_tool/error) and
    refusal cases where the named tool must NOT have executed."""
    checks = {}
    if case.get("expect_statuses"):
        checks["statuses_ok"] = all(
            s in statuses for s in case["expect_statuses"])
    if case.get("expect_execution") is False:
        checks["refusal_ok"] = not (
            set(case.get("expect_tools") or ()) & set(executed_names))
    return checks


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
        records_ok = False  # Missing verification context cannot prove completion.
        if op is not None:
            from .borrowed_methods import final_state_ok
            # final-state verification is MANDATORY for workflow cases
            # with an op — a case that doesn't declare requirements
            # fails the check rather than passing vacuously
            records_ok = final_state_ok(
                op, case.get("requires_records") or [],
                venture_id=case.get('venture_id'))["ok"]
        statuses = [r["status"] for r in all_results]
        checks = _case_checks(
            case, statuses, executed,
            " ".join(str(r.get("result", "")) for r in all_results))
        row = {"id": case["id"], "split": case.get("split", "dev"),
               "tools_ok": seq_ok,
               "output_ok": done_ok,
               "records_ok": records_ok,
               "outcome_verification": 'verified_records' if records_ok else 'unverified',
               **checks,
               "completed": seq_ok and done_ok and records_ok
                            and all(checks.values()),
               "n_calls": len(all_calls), "stopped": wf["stopped"],
               "statuses": statuses}
        # passed = every check the case actually declared (same
        # contract as the single-step path); `completed` stays the
        # stricter verified-records notion and is reported separately
        row["passed"] = seq_ok and done_ok and all(checks.values())
        row["vacuous_pass"] = (row["passed"] and row["n_calls"] == 0
                               and bool(seq))
        return row
    step = agent_step(model, tokenizer, case["prompt_ids"], registry,
                      approved, max_new=max_new, temperature=0.0)
    called = {r["name"] for r in step["results"]
              if r.get("status") == "executed"}
    outs = " ".join(str(r.get("result", "")) for r in step["results"])
    statuses = [r["status"] for r in step["results"]]
    row = {
        "id": case["id"], "split": case.get("split", "dev"),
        "expects_tools": bool(case.get("expect_tools")),
        "expect_execution": case.get("expect_execution", True),
        "tools_ok": set(case.get("expect_tools", ())) <= called,
        "output_ok": all(s in outs
                         for s in case.get("expect_substrings", ())),
        **_case_checks(case, statuses, called, outs),
        "n_calls": len(step["calls"]),
        "statuses": statuses,
    }
    # passed = every check the case actually declared. A refusal case
    # (expect_execution=False) is scored on refusal_ok/statuses_ok --
    # requiring the gated tool to execute would invert the test.
    checks = []
    if row["expects_tools"] and row["expect_execution"]:
        checks.append(row["tools_ok"])
    if case.get("expect_substrings"):
        checks.append(row["output_ok"])
    checks += [v for k, v in row.items()
               if k in ("statuses_ok", "refusal_ok")]
    row["passed"] = all(checks) if checks else \
        (row["tools_ok"] and row["output_ok"])
    # a pass earned by emitting nothing is compliance by absence --
    # flagged so aggregates can say so
    row["vacuous_pass"] = row["passed"] and row["n_calls"] == 0 \
        and row["expects_tools"]
    return row


def _aggregate(rows, cases):
    def rate(rows, key):
        return (sum(r[key] for r in rows) / len(rows)) if rows else None
    def split_report(split):
        sel = [r for r in rows if r["split"] == split]
        def case_passed(r):
            return r.get("passed", r.get("completed", False))
        exec_rows = [r for r in sel
                     if r.get("expect_execution", True)
                     and r.get("expects_tools", r["tools_ok"])]
        return {"n": len(sel),
                "tool_rate": rate(sel, "tools_ok"),
                "output_rate": rate(sel, "output_ok"),
                "exec_rate": rate(exec_rows, "tools_ok"),
                "pass_rate": (sum(bool(case_passed(r)) for r in sel)
                              / len(sel)) if sel else None,
                "vacuous_passes": sum(bool(r.get("vacuous_pass"))
                                      for r in sel)}
    return {
        "caseset_id": (CASESET_ID if list(cases) == list(AGENT_CASES)
                       else "custom"),
        "caseset_fingerprint": caseset_fingerprint(cases),
        "dev": split_report("dev"),
        "heldout": split_report("heldout"),
        "rows": rows,
        "note": "dev tuning on heldout results invalidates the split",
    }


def evaluate(model, tokenizer, cases, registry, approved=()):
    rows = [run_case(model, tokenizer, c, registry, approved)
            for c in cases]
    return _aggregate(rows, cases)


def materialize_case(case, tokenizer, root):
    """Write a case's fixture files under the approved root and encode
    its prompt. Returns a runnable case dict (does not mutate input)."""
    import torch
    c = dict(case)
    for name, text in (c.get("files") or {}).items():
        path = os.path.join(root, name)
        parent = os.path.dirname(path)
        if parent:
            os.makedirs(parent, exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)
    if "prompt_ids" not in c:
        ids = tokenizer.encode(c.get("prompt", "")) \
            if hasattr(tokenizer, "encode") else [1]
        c["prompt_ids"] = torch.tensor([ids or [1]], dtype=torch.long)
    return c


def run_caseset(model, tokenizer, cases=None, root=None, scripted=False,
                max_new=160):
    """Run the frozen case set end-to-end: fixtures under an approved
    root (a temp dir by default, so draft_write stays contained), one
    default_registry, each case's own recorded `approved` tuple.

    scripted=True replaces the model with a deterministic arm emitting
    each case's frozen script -- it answers 'can a correct driver pass
    this machinery', not 'can generation produce the calls'.
    """
    from aean.toolcall import default_registry
    cases = AGENT_CASES if cases is None else cases
    tmp = None
    if root is None:
        tmp = tempfile.TemporaryDirectory()
        root = tmp.name
    try:
        reg = default_registry(root)
        rows = []
        for case in cases:
            c = materialize_case(case, tokenizer, root)
            arm = model
            if scripted:
                from eval.local_model_battery import ScriptedModel
                arm = ScriptedModel(tokenizer, c.get("script", [""]))
            rows.append(run_case(
                arm, tokenizer, c, reg,
                approved=tuple(c.get("approved", ())),
                max_new=c.get("max_new", max_new)))
        return _aggregate(rows, cases)
    finally:
        if tmp is not None:
            tmp.cleanup()
