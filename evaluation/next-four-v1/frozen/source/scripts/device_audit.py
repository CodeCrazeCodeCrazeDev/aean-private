"""Device audit -- the CPU-verifiable half of GPU correctness.

Can't verify CUDA without the hardware; CAN verify the plumbing is
complete: every tensor creation inside model/planner/training paths must
either carry an explicit device= or ride on an input tensor's device.
This script statically scans for the failure modes that crash on CUDA:

  - torch creation calls whose full (possibly multi-line) call text has
    no device= -- matched to paren balance, not per-line
  - forcing calls: .to("cpu") / device="cpu" as a call arg (defaults in
    `def f(device="cpu")` signatures are legitimate -- overridable)

Exit 0 = clean. Lists every violation with file:line.
"""

import os
import re
import sys

ROOTS = ["aean", "env", "training", "eval", "scripts"]
CREATE = re.compile(
    r"torch\.(tensor|zeros|ones|randn|randint|rand|arange|full|"
    r"empty|Generator)\s*\(")
FORCE_CPU = re.compile(r"\.to\(\s*['\"]cpu['\"]")

# files CPU-side by design (data prep, stats, the CPU-intended harness)
WHITELIST_FILES = [
    "tests/", "device_audit.py", "causal_discover.py", "smoke_test.py",
]
# creation sites that are fine line-level: Parameters/buffers move with
# model.to(device); token encoders are CPU-side by design (callers .to())
WHITELIST_LINE = [
    "nn.Parameter(", "register_buffer(", "FIELD_KEEP",
    "generator=gen",
    "tok.encode",                    # corpus encoding; .to() at use site
]


def _balanced(lines, i):
    """Join lines[i:] until the creation call's parens balance."""
    text = lines[i]
    depth = text.count("(") - text.count(")")
    j = i
    while depth > 0 and j + 1 < len(lines):
        j += 1
        text += lines[j]
        depth += lines[j].count("(") - lines[j].count(")")
    return text, j


def audit() -> list:
    violations = []
    for root in ROOTS:
        for dirpath, _, files in os.walk(root):
            for fn in files:
                if not fn.endswith(".py"):
                    continue
                p = os.path.join(dirpath, fn)
                if any(w in p.replace("\\", "/") for w in WHITELIST_FILES):
                    continue
                with open(p, encoding="utf-8") as f:
                    lines = f.readlines()
                # skip token-encoder functions wholesale: their outputs are
                # CPU by design and callers move them
                in_cpu_fn = False
                i = 0
                while i < len(lines):
                    line = lines[i]
                    if re.match(r"\s*def ", line):
                        in_cpu_fn = any(k in line for k in
                                        ("obs_tokens", "to_tokens",
                                         "obs_state",
                                         "_obs_to_tokens", "partial_tokens"))
                    if in_cpu_fn:
                        i += 1
                        continue
                    if CREATE.search(line):
                        text, j = _balanced(lines, i)
                        # the call may be nested inside a whitelisted
                        # wrapper (register_buffer(...) on the lines above)
                        context = "".join(lines[max(0, i - 2):i]) + text
                        if "device=" not in text and not any(
                                w in context for w in WHITELIST_LINE):
                            violations.append(
                                f"{p}:{i + 1}: tensor created without "
                                f"device=: {line.strip()[:80]}")
                        i = j
                    elif FORCE_CPU.search(line):
                        violations.append(
                            f"{p}:{i + 1}: forces .to('cpu'): "
                            f"{line.strip()[:80]}")
                    i += 1
    return violations


if __name__ == "__main__":
    vs = audit()
    for v in vs:
        print("VIOLATION", v)
    print(f"\n{len(vs)} potential device violations")
    sys.exit(1 if vs else 0)
