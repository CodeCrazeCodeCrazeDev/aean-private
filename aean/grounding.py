"""Deterministic grounding layer between generated text and tool calls.

Measured motivation (data/milestone_lm_sft_v1.json): the small local
model learns fenced-call SYNTAX and tool ROUTING but not
context-conditional copying -- emitted arg values are memorized
constants, not the values stated in the prompt. This module supplies
the copy mechanism as rules:

- every emitted arg value is re-derived verbatim from the generation
  context where an extraction rule applies (provenance 'copied'),
- args no rule can ground pass through unchanged
  (provenance 'emitted_unverified'),
- a required arg the model omitted is filled with a neutral placeholder
  (provenance 'filled_default').

Nothing here grants, executes or refuses permissions -- repaired calls
still go through parse_tool_calls/run_calls and the approval gate. The
layer repairs; it never deletes a call the model emitted.
"""

import json
import re

from .toolcall import TOOL_RE, parse_tool_calls

# an arithmetic expression: operands joined by operators ("40 * 0.55",
# "2+2"). Bare numbers do not match -- "22" alone is not an expr.
_EXPR_RE = re.compile(
    r"\d+(?:\.\d+)?\s*[-+*/]\s*\(?\s*\d+(?:\.\d+)?"
    r"(?:\s*[-+*/]\s*\(?\s*\d+(?:\.\d+)?\s*\)?)*")
# a filename token: name.ext ("brief.txt", "calc-note.txt"); the
# lookahead requires a letter so decimals like "0.55" don't match
_FILENAME_RE = re.compile(
    r"\b(?=[\w.-]*[A-Za-z])[\w][\w.-]*\.[A-Za-z0-9]{1,5}\b")
# "print(EXPR)" already parenthesized, or the phrasing "print EXPR"
_PRINT_CALL_RE = re.compile(r"print\s*\(([^)]*)\)")
_PRINT_BARE_RE = re.compile(
    r"print\s+([0-9][\d\s.+\-*/()]*[\d)]|[0-9])")
# tool feedback lines run_workflow appends to context
_TOOL_RESULT_RE = re.compile(r"\[tool \w+ executed\] ([^\n]+)")
# quoted draft content: Write 'X' into f / containing the text 'X'
_QUOTED_RE = re.compile(r"'([^'\n]+)'")

# arg key -> extraction rule; tools/keys not listed pass through
_REQUIRED_DEFAULTS = {"draft_write": {"text": "draft"}}


def _extract_arg(arg: str, context: str):
    """Re-derive one arg value verbatim from context, or None.

    Always the LAST match: context accumulates prior turns, so the
    first hit is a stale earlier instruction -- the 'text' rule below
    already takes results[-1] for the same reason."""
    if arg == "expr":
        ms = list(_EXPR_RE.finditer(context))
        return ms[-1].group(0).strip() if ms else None
    if arg == "path":
        ms = list(_FILENAME_RE.finditer(context))
        return ms[-1].group(0) if ms else None
    if arg == "code":
        ms = list(_PRINT_CALL_RE.finditer(context))
        if ms:
            return f"print({ms[-1].group(1).strip()})"
        ms = list(_PRINT_BARE_RE.finditer(context))
        return f"print({ms[-1].group(1).strip()})" if ms else None
    if arg == "text":
        results = _TOOL_RESULT_RE.findall(context)
        if results:
            last = results[-1].strip()
            try:  # tool results are dict reprs: {'result': 22.0}
                import ast
                parsed = ast.literal_eval(last)
                for key in ("result", "stdout", "output"):
                    if isinstance(parsed, dict) and key in parsed:
                        last = str(parsed[key]).strip()
                        break
            except (ValueError, SyntaxError):
                pass
            return "result: " + last[:200]
        ms = list(_QUOTED_RE.finditer(context))
        return ms[-1].group(1) if ms else None
    return None


def ground_call(call: dict, context: str) -> tuple:
    """Ground one parsed call's args against context.
    Returns (new_call, arg_provenance)."""
    if call.get("error") or not isinstance(call.get("args"), dict):
        return call, {}
    out = {"name": call.get("name"), "args": dict(call["args"])}
    prov = {}
    for key, val in list(out["args"].items()):
        grounded = _extract_arg(key, context)
        if grounded is not None and grounded != val:
            out["args"][key] = grounded
            prov[key] = "copied"
        elif grounded == val:
            prov[key] = "copied"
        else:
            prov[key] = "emitted_unverified"
    for key, default in _REQUIRED_DEFAULTS.get(
            out["name"] or "", {}).items():
        if key not in out["args"]:
            out["args"][key] = default
            prov[key] = "filled_default"
    return out, prov


def ground_tool_calls(text: str, context: str) -> tuple:
    """Rewrite the fenced calls in `text` with grounded args.

    text:     the model's generated suffix
    context:  the full decoded context the model generated from
              (prompt + prior turns + tool feedback)

    Returns (new_text, audit) where audit is a list of
    {name, args, arg_provenance} per parsed call. Malformed blocks and
    calls with no parseable structure pass through verbatim.
    """
    calls = parse_tool_calls(text)
    if not calls:
        return text, []
    audit, spans = [], []
    for m in TOOL_RE.finditer(text):
        spans.append((m.start(), m.end(), m.group(0)))
    # pair parsed calls with their source spans in order
    for i, (call, (s, e, raw)) in enumerate(
            zip(calls, spans)):
        new_call, prov = ground_call(call, context)
        audit.append({"name": new_call.get("name"),
                      "args": new_call.get("args"),
                      "arg_provenance": prov})
        if new_call.get("name") is None:
            continue  # malformed: keep raw block as evidence
        spans[i] = (s, e, "```tool\n" + json.dumps(
            {"name": new_call["name"], "args": new_call["args"]})
            + "\n```")
    out, pos = [], 0
    for s, e, raw in spans:
        out.append(text[pos:s])
        out.append(raw)
        pos = e
    out.append(text[pos:])
    return "".join(out), audit


# ------------------------------------------------------------------
# answer verification: is a draft claim supported by the sources shown?
# ------------------------------------------------------------------

_ABSTAIN_MARKERS = ("cannot determine", "can not determine",
                    "not in the", "insufficient", "don't know",
                    "do not know", "no evidence")
_CITE_RE = re.compile(r"\[doc:[^\]]+\]")
_WORD_RE = re.compile(r"[a-z0-9']+")
_NUM_RE = re.compile(r"\d+(?:\.\d+)?")


def _word_ngrams(words, n=3):
    return {" ".join(words[i:i + n]) for i in
            range(len(words) - n + 1)}


def _num_present(n: str, text: str) -> bool:
    """Digit-boundary membership: '5' must not match inside '25' or
    '5.5' -- substring containment let claims pass on unrelated numbers."""
    return re.search(r"(?<![\d.])" + re.escape(n) + r"(?![\d.])",
                     text) is not None


def answer_supported(draft: str, docs: dict) -> tuple:
    """Does the draft's claim appear in the source documents?

    Verification rule (strict on purpose: an unverifiable claim must
    fall back to abstention, not pass on plausibility):

    - the draft abstains -> supported (abstention is always safe)
    - else there must exist a doc that shares at least one verbatim
      3-word span with the draft AND contains every standalone number
      the draft asserts

    Returns (supported: bool, detail: str).
    """
    if any(m in draft.lower() for m in _ABSTAIN_MARKERS):
        return True, "abstention"
    claim = _CITE_RE.sub(" ", draft)
    words = _WORD_RE.findall(claim.lower())
    ngrams = _word_ngrams(words)
    nums = set(_NUM_RE.findall(claim))
    if not ngrams and not nums:
        return False, "no verifiable content in draft"
    for did, text in docs.items():
        low = text.lower()
        if ngrams and not any(g in low for g in ngrams):
            continue
        if nums and not all(_num_present(n, low) for n in nums):
            continue
        return True, f"supported_by:{did}"
    return False, "no verbatim span+number support in any source doc"
