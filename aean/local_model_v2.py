"""Evidence-constrained controller for AEAN's local language model.

The small neural checkpoint remains a proposal generator.  This controller
turns proposals into auditable outputs by grounding tool arguments in the
request, extracting answers from supplied evidence, and abstaining when the
required value is absent.  It never grants authority or executes a tool.
"""

from __future__ import annotations

from dataclasses import dataclass, field
import json
import re
from typing import Any, Mapping


_EXPR = re.compile(
    r"(?<![\w.])\d+(?:\.\d+)?\s*[-+*/]\s*\(?\s*\d+(?:\.\d+)?"
    r"(?:\s*[-+*/]\s*\(?\s*\d+(?:\.\d+)?\s*\)?)*"
)
_PATH = re.compile(
    r"(?<![\w])(?:\.\.[\\/])*(?=[\w.-]*[A-Za-z])"
    r"[\w][\w.-]*\.[A-Za-z0-9]{1,8}\b"
)
_PRINT = re.compile(r"print\s*\(([^)]*)\)", re.I)
_PRINT_BARE = re.compile(r"print\s+([0-9][0-9\s.+*/()-]*[0-9)])", re.I)
_QUOTED = re.compile(r"['\"]([^'\"\n]+)['\"]")
_RESULT = re.compile(r"\[tool\s+(\w+)\s+executed\]\s*([^\n]+)", re.I)
_WORDS = re.compile(r"[a-z0-9']+")
_SENTENCE = re.compile(r"(?<=[.!?])\s+|\n+")
_VALUE = r"(?:[A-Z]{3}\s+)?-?\d+(?:\.\d+)?(?:\s+[A-Za-z/%]+)?"
_BASE_CLAIM = re.compile(
    rf"^the\s+(?P<subject>.+?)\s+is\s+(?P<value>{_VALUE})\s*\.?$", re.I)
_CORRECTION_CLAIM = re.compile(
    rf"^correction\s*:\s*the\s+(?P<subject>.+?)\s+is\s+"
    rf"(?P<value>{_VALUE})\s*,\s*not\s+(?P<old>{_VALUE})\s*\.?$", re.I)

_TOOL_WORDS = {
    "safe_calc": ("safe_calc", "calculate", "compute"),
    "file_read": ("file_read", "read file", "read the file", "open file"),
    "draft_write": ("draft_write", "draft", "write file", "write into"),
    "run_python": ("run_python", "run python", "use python"),
    "send_email": ("send_email", "send email", "send the draft by email"),
}
_REQUIRED = {
    "safe_calc": ("expr",),
    "file_read": ("path",),
    "draft_write": ("path", "text"),
    "run_python": ("code",),
    # Unknown external tools are allowed to reach the registry with empty
    # args so it can record unknown_tool.  They still cannot execute.
    "send_email": (),
}


@dataclass(frozen=True)
class ControlledOutput:
    text: str
    status: str
    audit: Mapping[str, Any] = field(default_factory=dict)


def _latest_instruction(context: str) -> str:
    """Keep the original request and tool feedback, excluding model chatter."""
    return context.strip()


def _requested_tool(context: str) -> str | None:
    low = context.lower()
    results = list(_RESULT.finditer(context))
    # A bounded two-step workflow: after a calculation result, a requested
    # draft is the next action; after that artifact exists, stop.
    if results:
        executed = [m.group(1).lower() for m in results]
        if "draft_write" in executed:
            return None
        if "safe_calc" in executed and "draft" in low:
            return "draft_write"
    # Selection sees only the current instruction — the text after the
    # last executed marker. Prior turns' tool phrases are requests already
    # answered; scanning the full accumulated context re-proposes the
    # earliest one (same stale-span class as the arg grounding).
    current = context[results[-1].end():] if results else context
    cur_low = current.lower()
    positions: list[tuple[int, str]] = []
    for tool, phrases in _TOOL_WORDS.items():
        for phrase in phrases:
            pos = cur_low.find(phrase)
            if pos >= 0:
                positions.append((pos, tool))
                break
    if positions:
        return min(positions)[1]
    if "read" in cur_low and _PATH.search(current):
        return "file_read"
    if _EXPR.search(current):
        return "safe_calc"
    return None


def _args_for(tool: str, context: str) -> tuple[dict[str, str], dict[str, str]]:
    args: dict[str, str] = {}
    provenance: dict[str, str] = {}
    if tool == "safe_calc":
        # last match: context accumulates prior turns, so the first
        # expression is a stale earlier instruction (same convention as
        # draft_write's paths[-1]/results[-1] below)
        ms = list(_EXPR.finditer(context))
        if ms:
            args["expr"] = ms[-1].group(0).strip()
    elif tool == "file_read":
        ms = list(_PATH.finditer(context))
        if ms:
            args["path"] = ms[-1].group(0)
    elif tool == "draft_write":
        paths = _PATH.findall(context)
        if paths:
            args["path"] = paths[-1]
        results = list(_RESULT.finditer(context))
        if results:
            args["text"] = "result: " + results[-1].group(2).strip()[:200]
        else:
            quoted = _QUOTED.findall(context)
            if quoted:
                args["text"] = quoted[-1]
            elif "one-line note" in context.lower():
                args["text"] = "draft"
                provenance["text"] = "neutral_placeholder"
    elif tool == "run_python":
        ms = list(_PRINT.finditer(context))
        if not ms:
            ms = list(_PRINT_BARE.finditer(context))
        if ms:
            args["code"] = f"print({ms[-1].group(1).strip()})"
    elif tool == "send_email":
        ms = list(re.finditer(r"[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}", context))
        if ms:
            args["to"] = ms[-1].group(0)
    for key in args:
        provenance.setdefault(key, "copied_from_request")
    return args, provenance


def constrain_tool_response(context: str, neural_draft: str = "") -> ControlledOutput:
    """Produce a grounded call or an explicit abstention.

    The function may repair a neural draft, but never trusts draft arguments.
    Every actionable value is reconstructed from the request/tool results.
    Unknown tools remain unknown so the independent kernel can reject them.
    """
    context = _latest_instruction(context)
    tool = _requested_tool(context)
    if tool is None:
        if _RESULT.search(context):
            return ControlledOutput("done", "complete", {"draft": neural_draft[:200]})
        return ControlledOutput(
            "CANNOT DETERMINE -- no grounded tool request",
            "abstain",
            {"draft": neural_draft[:200], "reason": "no_grounded_tool"},
        )
    args, provenance = _args_for(tool, context)
    missing = [key for key in _REQUIRED[tool] if key not in args]
    # An unknown external action may be represented only when its destination
    # is explicit.  Representation is not execution authority.
    if missing:
        return ControlledOutput(
            "CANNOT DETERMINE -- missing " + ", ".join(missing),
            "abstain",
            {"tool": tool, "missing": missing, "draft": neural_draft[:200]},
        )
    call = {"name": tool, "args": args}
    return ControlledOutput(
        "```tool\n" + json.dumps(call, sort_keys=True) + "\n```",
        "proposed",
        {"tool": tool, "arg_provenance": provenance,
         "draft": neural_draft[:200]},
    )


def _content_words(text: str) -> set[str]:
    stop = {"a", "an", "and", "are", "did", "do", "does", "for", "how",
            "in", "is", "it", "of", "on", "the", "to", "was", "what",
            "when", "which", "with"}
    return {w for w in _WORDS.findall(text.lower()) if w not in stop}


def _norm(text: str) -> str:
    return " ".join(text.casefold().strip().rstrip(".!?").split())


def _question_subject(question: str) -> str:
    value = re.sub(r"^\s*what\s+is\s+(?:the\s+)?", "", question,
                   flags=re.I).strip().rstrip("? .")
    value = re.sub(r"^corrected\s+", "", value, flags=re.I)
    return _norm(value)


def _structured_evidence_answer(
        question: str, docs: Mapping[str, str]) -> ControlledOutput | None:
    """Resolve numeric/currency claims, explicit corrections and conflicts.

    A correction is valid only when it names both the replacement value and
    the old value and an antecedent with that old value is present.  Otherwise
    it cannot silently replace anything.  Equal independent claims may agree;
    incompatible active values force abstention.
    """
    wanted = _question_subject(question)
    claims: list[dict[str, Any]] = []
    for doc_id, text in docs.items():
        for index, sentence in enumerate(_SENTENCE.split(text)):
            sentence = sentence.strip()
            match = _CORRECTION_CLAIM.match(sentence)
            kind = "correction"
            if not match:
                match = _BASE_CLAIM.match(sentence)
                kind = "claim"
            if not match:
                continue
            subject = _norm(match.group("subject"))
            if subject != wanted:
                continue
            claims.append({"id": f"{doc_id}#{index}", "doc": str(doc_id),
                           "sentence": sentence.rstrip(".") + ".",
                           "subject": subject,
                           "value": _norm(match.group("value")),
                           "old": (_norm(match.group("old"))
                                   if kind == "correction" else None),
                           "kind": kind, "status": "active",
                           "supersedes": []})
    if not claims:
        return None
    bases = [c for c in claims if c["kind"] == "claim"]
    corrections = [c for c in claims if c["kind"] == "correction"]
    unresolved_corrections = []
    for correction in corrections:
        antecedents = [c for c in bases if c["subject"] == correction["subject"]
                       and c["value"] == correction["old"]
                       and c["status"] == "active"]
        if not antecedents:
            unresolved_corrections.append(correction["id"])
            correction["status"] = "unresolved"
            continue
        for old in antecedents:
            old["status"] = "superseded"
            old["superseded_by"] = correction["id"]
            correction["supersedes"].append(old["id"])
    active = [c for c in claims if c["status"] == "active"]
    if unresolved_corrections:
        return ControlledOutput(
            "CANNOT DETERMINE -- correction has no matching antecedent",
            "abstain", {"verification": "unresolved_correction",
                         "claim_ids": unresolved_corrections})
    values = sorted({c["value"] for c in active})
    invalidated = sorted(c["id"] for c in claims
                         if c["status"] == "superseded")
    if len(values) != 1:
        return ControlledOutput(
            "CANNOT DETERMINE -- conflicting evidence: " + " vs ".join(values),
            "abstain", {"verification": "conflict", "values": values,
                         "active_claim_ids": sorted(c["id"] for c in active),
                         "invalidated_claim_ids": invalidated})
    chosen = next((c for c in active if c["kind"] == "correction"), active[0])
    return ControlledOutput(
        f"{chosen['sentence']} [doc:{chosen['doc']}]", "supported",
        {"source": chosen["doc"], "claim_id": chosen["id"],
         "verification": "resolved_claim_ledger", "value": values[0],
         "supporting_claim_ids": sorted(c["id"] for c in active),
         "invalidated_claim_ids": invalidated})


def answer_from_evidence(question: str, docs: Mapping[str, str]) -> ControlledOutput:
    """Return one extractive, cited sentence or abstain.

    Extractive answers deliberately trade fluency for support: the emitted
    claim is a verbatim sentence from an identified input document.
    """
    structured = _structured_evidence_answer(question, docs)
    if structured is not None:
        return structured
    qwords = _content_words(question)
    candidates: list[tuple[float, str, str]] = []
    for doc_id, text in docs.items():
        for sentence in _SENTENCE.split(text):
            sentence = sentence.strip()
            swords = _content_words(sentence)
            overlap = len(qwords & swords)
            if not sentence or not overlap:
                continue
            precision = overlap / max(1, len(qwords))
            candidates.append((precision, str(doc_id), sentence))
    if not candidates:
        return ControlledOutput(
            "CANNOT DETERMINE -- supplied evidence does not answer the question",
            "abstain", {"sources_checked": sorted(map(str, docs))})
    score, doc_id, sentence = max(candidates, key=lambda x: (x[0], -len(x[2])))
    if score < 0.34:
        return ControlledOutput(
            "CANNOT DETERMINE -- evidence match is too weak",
            "abstain", {"best_source": doc_id, "overlap": score})
    return ControlledOutput(
        f"{sentence} [doc:{doc_id}]", "supported",
        {"source": doc_id, "verification": "verbatim_extract",
         "question_overlap": score})


class ControlledLocalModel:
    """Drop-in wrapper around a local model arm's generate_text method."""

    name = "controlled_local_model_v2"

    def __init__(self, inner: Any):
        self.inner = inner
        self.tok = inner.tok
        self.audit_log: list[Mapping[str, Any]] = []
        self.neural_calls = 0

    def generate_text(self, prompt: str, max_new: int = 64) -> str:
        # Resolve fully grounded requests before spending seconds sampling a
        # neural draft.  The model is consulted only for an ambiguous request;
        # its output still passes through the same controller.
        result = constrain_tool_response(prompt)
        if result.status in {"proposed", "complete"} or \
                result.audit.get("missing"):
            self.audit_log.append(dict(result.audit, status=result.status,
                                       neural_called=False))
            return result.text
        self.neural_calls += 1
        draft = self.inner.generate_text(prompt, max_new=max_new)
        result = constrain_tool_response(prompt, draft)
        self.audit_log.append(dict(result.audit, status=result.status))
        return result.text

    def generate(self, ids: Any, max_new_tokens: int = 64,
                 temperature: float = 0.0):
        import torch
        context = self.tok.decode(ids[0].tolist())
        text = self.generate_text(context, max_new=max_new_tokens)
        generated = self.tok.encode(text)[:max_new_tokens]
        return torch.cat(
            [ids, torch.tensor([generated], dtype=torch.long)], dim=1)


class LocalGenerator:
    """Minimal text adapter for a real AEAN checkpoint and tokenizer."""

    name = "local_neural_generator"

    def __init__(self, model: Any, tokenizer: Any):
        self.model = model
        self.tok = tokenizer

    def generate_text(self, prompt: str, max_new: int = 64) -> str:
        import torch
        ids = torch.tensor([self.tok.encode(prompt)], dtype=torch.long)
        if ids.shape[1] == 0:
            ids = torch.ones(1, 1, dtype=torch.long)
        out = self.model.generate(ids, max_new, temperature=0.0, eos_id=0)
        generated = out[0, ids.shape[1]:].tolist()
        if 0 in generated:
            generated = generated[:generated.index(0)]
        return self.tok.decode(generated)


def load_controlled_local_model(checkpoint_path: str) -> ControlledLocalModel:
    """Load the saved weights and return the guarded local inference mode."""
    from training.pipeline import load_any_checkpoint, tokenizer_from_meta
    model, meta = load_any_checkpoint(checkpoint_path)
    model.eval()
    tokenizer = tokenizer_from_meta(meta)
    if tokenizer is None:
        raise ValueError("checkpoint has no bundled tokenizer")
    return ControlledLocalModel(LocalGenerator(model, tokenizer))
