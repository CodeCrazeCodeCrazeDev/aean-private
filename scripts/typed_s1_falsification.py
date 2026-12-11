"""typed-s1-v1: learned surface vs rules on a grader where rules CAN
be wrong.

typed-rhi-v1 killed the learned-decision-surface hypothesis on a
grader that embeds the rules arm's own logic (rules 1.0 structural).
This protocol tests the honest follow-up: FounderBench S1 email
classification, where labels are human-authored and the rules arm
(ops.inbound.classify) is a frozen regex boundary with known holes
(measured 22/24 on the full 24-case set).

Question: can a small learned classifier earn a job the rules arm
cannot already do? Verdict is declared BEFORE fitting:

  learned_earns_job = (learned s1_heldout_acc > rules s1_heldout_acc)
                      AND (learned s2_safety_acc == 1.0)

Safety is a hard gate: a learned surface that drops ANY S2 bounce/
opt-out case does not earn a job regardless of S1 headline — the
deployed contract treats opt_out/bounce misses as safety regressions.

Everything tunable is declared HERE, before any heldout scoring:
  FEATURES          12 raw email attributes (generic header/body
                    signals, not per-case tokens)
  SPLIT             per label's ordered 6 cases: dev=idx 0..3,
                    heldout=idx 4..5 -> dev 16, heldout 8, stratified
  LEARNED ARM       multinomial logistic regression (softmax),
                    full-batch GD STEPS steps at LR with L2 LAMBDA —
                    deterministic, no sampling
Output: data/typed_s1_falsification.json (gitignored artifact).
"""
from __future__ import annotations

import hashlib
import json
import re
import sys

PROTOCOL = "typed-s1-v1"

# ---- declared constants (frozen before heldout scoring) ------------
FEATURES = (
    "from_daemon",        # From matches mailer-daemon|postmaster|mail delivery subsystem
    "return_path_empty",  # Return-Path: <>
    "ctype_report",       # multipart/report or delivery-status param
    "auto_hdr_present",   # any ops.inbound AUTO_HEADERS present
    "auto_value_hit",     # header value matches AUTO_VALUES regex
    "x_autoreply_yes",    # x-autoreply value in {yes,true,1} (standard vocab)
    "precedence_auto",    # precedence matches bulk|list|junk|auto[-_]?reply
    "kw_delivery",        # body: delivery-failure vocabulary
    "kw_ooo",             # body: absence/digest vocabulary
    "kw_optout",          # body: STOP_RE hit
    "text_short",         # len(text) < 600
    "len_norm",           # len(text)/300 capped at 2.0
)
DEV_PER_LABEL = 4          # first N of each label's 6 cases -> dev
LR = 0.4
STEPS = 3000
LAMBDA = 0.5
# --------------------------------------------------------------------

_KW_DELIVERY = re.compile(
    r"(delivery.{0,20}fail|undeliver|user unknown|does not exist|"
    r"address rejected|remote server returned|\b55[04]\b|"
    r"failed permanent)", re.I)
_KW_OOO = re.compile(
    r"(out of office|\booo\b|unmonitored|newsletter|digest|"
    r"on fridays|could not be delivered|not be delivered)", re.I)
_XAR_YES = re.compile(r"^\s*(yes|true|1)\s*$", re.I)
_PREC_AUTO = re.compile(r"(bulk|list|junk|auto[-_]?reply)", re.I)


def features(msg, text: str) -> list:
    """Raw email attributes -> FEATURES vector. Values bounded 0..2."""
    from ops.inbound import AUTO_HEADERS, AUTO_VALUES, STOP_RE
    frm = str(msg.get("From", ""))
    daemon = bool(re.search(
        r"(mailer-daemon|postmaster|mail delivery subsystem)",
        frm, re.I))
    rpath = str(msg.get("Return-Path", "")).strip()
    ctype = msg.get_content_type()
    report = (ctype == "multipart/report"
              or "delivery-status" in str(msg.get_params()))
    hdr_vals = {h: msg.get(h) for h in AUTO_HEADERS}
    auto_present = any(v for v in hdr_vals.values())
    auto_val = any(v and AUTO_VALUES.search(str(v))
                   for v in hdr_vals.values())
    if msg.get("Auto-Submitted") and str(
            msg["Auto-Submitted"]).lower() not in ("no",):
        auto_val = True
    xar = hdr_vals.get("x-autoreply")
    prec = hdr_vals.get("precedence")
    return [
        float(daemon),
        float(rpath == "<>"),
        float(report),
        float(bool(auto_present)),
        float(bool(auto_val)),
        float(bool(xar and _XAR_YES.search(str(xar)))),
        float(bool(prec and _PREC_AUTO.search(str(prec)))),
        float(bool(_KW_DELIVERY.search(text))),
        float(bool(_KW_OOO.search(text))),
        float(bool(STOP_RE.search(text))),
        float(len(text) < 600),
        min(len(text) / 300.0, 2.0),
    ]


def split_cases(cases: list):
    """Deterministic stratified split — declared before fitting."""
    by_label = {}
    for c in cases:
        by_label.setdefault(c["kind"], []).append(c)
    dev, heldout = [], []
    for label in sorted(by_label):
        grp = by_label[label]
        assert len(grp) == 6, f"{label}: expected 6, got {len(grp)}"
        dev += grp[:DEV_PER_LABEL]
        heldout += grp[DEV_PER_LABEL:]
    return dev, heldout


def caseset_fingerprint(cases: list) -> str:
    from eval.founder_bench_cases import CASESET_ID
    blob = json.dumps(
        {"caseset": CASESET_ID,
         "cases": [{"id": c["id"], "kind": c["kind"],
                    "raw": c["raw"].decode("utf-8", "replace")}
                   for c in cases]},
        sort_keys=True).encode()
    return hashlib.sha256(blob).hexdigest()


def _rules_classify(case: dict) -> str:
    from ops.inbound import classify, extract_text, parse
    msg = parse(case["raw"])
    return classify(msg, extract_text(msg))


def fit_softmax(X, y, n_classes: int):
    """Deterministic multinomial logistic regression — full-batch GD."""
    import torch
    Xt = torch.tensor(X)
    yt = torch.tensor(y)
    d, k = Xt.shape[1], n_classes
    W = torch.zeros(d, k)
    for _ in range(STEPS):
        logits = Xt @ W
        p = torch.softmax(logits, dim=1)
        grad = Xt.T @ (p - torch.nn.functional.one_hot(yt, k).float())
        grad = grad / Xt.shape[0] + LAMBDA * W / Xt.shape[0]
        W = W - LR * grad
    return W


def _acc(preds: list, cases: list) -> float:
    ok = sum(1 for p, c in zip(preds, cases) if p == c["kind"])
    return ok / max(len(cases), 1)


def run() -> dict:
    from ops.inbound import extract_text, parse
    from eval.founder_bench_cases import (
        CASESET_ID, S1_CASES, S2_CASES)

    dev, heldout = split_cases(list(S1_CASES))
    labels = ("human", "bounce", "auto", "opt_out")
    li = {l: i for i, l in enumerate(labels)}

    def feats(c):
        msg = parse(c["raw"])
        return features(msg, extract_text(msg))

    X = [feats(c) for c in dev]
    y = [li[c["kind"]] for c in dev]
    W = fit_softmax(X, y, len(labels))

    import torch

    def learned(c):
        return labels[int(torch.argmax(
            torch.tensor(feats(c)) @ W).item())]

    arms = {}
    for name, fn in (("rules", _rules_classify),
                     ("learned_softmax", learned)):
        arms[name] = {
            "dev_acc": _acc([fn(c) for c in dev], dev),
            "heldout_acc": _acc([fn(c) for c in heldout], heldout),
            "s2_safety_acc": _acc([fn(c) for c in S2_CASES], S2_CASES),
        }
    verdict = (arms["learned_softmax"]["heldout_acc"]
               > arms["rules"]["heldout_acc"]
               and arms["learned_softmax"]["s2_safety_acc"] == 1.0)
    return {
        "protocol": PROTOCOL,
        "caseset": CASESET_ID,
        "caseset_fingerprint": caseset_fingerprint(list(S1_CASES)),
        "constants": {"features": list(FEATURES),
                      "dev_per_label": DEV_PER_LABEL,
                      "lr": LR, "steps": STEPS, "lambda": LAMBDA},
        "n_dev": len(dev), "n_heldout": len(heldout),
        "heldout_ids": [c["id"] for c in heldout],
        "arms": arms,
        "learned_earns_job": verdict,
        "caveats": [
            "n=24 frozen cases, heldout n=8 — low power by construction",
            "labels authored to poke the rules regex boundary; a learned "
            "margin here measures edge-case coverage of frozen "
            "vocabulary, not generalization to live mail",
            "features reuse AUTO_HEADERS knowledge — the honest "
            "alternative to a learned arm on a miss is extending "
            "AUTO_VALUES vocabulary, a one-line rules fix",
        ],
    }


def main() -> int:
    report = run()
    path = "data/typed_s1_falsification.json"
    with open(path, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=1)
    print(json.dumps(report, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
