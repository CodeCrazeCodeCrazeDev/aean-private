"""CLI for the evidence-labelled AEAN preliminary economic model."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from ops.economic_model import content_hash, evaluate_document


DEFAULT_INPUT = Path("data/economics/software_selection_economic_model_v1.json")
DEFAULT_RECEIPT = Path("evaluation/economic_model_v1/receipt.json")


def _read(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def _render(value: dict) -> str:
    return json.dumps(value, indent=2, sort_keys=True, ensure_ascii=False) + "\n"


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("assess", "freeze", "verify"))
    parser.add_argument("--input", type=Path, default=DEFAULT_INPUT)
    parser.add_argument("--receipt", type=Path, default=DEFAULT_RECEIPT)
    args = parser.parse_args(argv)
    document = _read(args.input)
    result = evaluate_document(document)
    if args.command == "assess":
        print(_render(result), end="")
        return 0
    if args.command == "freeze":
        if args.receipt.exists():
            raise SystemExit("receipt already exists; frozen results are immutable")
        args.receipt.parent.mkdir(parents=True, exist_ok=True)
        args.receipt.write_text(_render(result), encoding="utf-8")
        print(_render({"frozen": str(args.receipt),
                       "input_sha256": result["input_sha256"]}), end="")
        return 0
    receipt = _read(args.receipt)
    errors = []
    if receipt != result:
        errors.append("receipt does not replay from current input and code")
    if receipt.get("input_sha256") != content_hash(document):
        errors.append("input hash mismatch")
    verification = {"valid": not errors, "errors": errors,
                    "input_sha256": result["input_sha256"],
                    "commercially_verified_offer_count":
                        result["commercially_verified_offer_count"],
                    "program_decision": result["program_decision"],
                    "authority_granted": result["authority_granted"]}
    print(_render(verification), end="")
    return 0 if not errors else 1


if __name__ == "__main__":
    raise SystemExit(main())
