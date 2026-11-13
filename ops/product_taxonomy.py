"""product-taxonomy-v1 — product type/category contract layer for the
marketplace (MKT-05 next_change).

Source of truth: ``audit/marketplace_architecture_v1.json`` —
``supported_product_categories``, ``initial_launch_categories`` and
``product_type_contracts`` are read from that frozen audit artifact at
call time, never duplicated here. Packages today carry no category
field; this module is the validation surface a declaration must pass
before a type-specific schema is trusted.

Validation is advisory and read-only: ``mutates:false``,
``authorizes:false``, ``listing_grants_nothing:true`` — a valid
declaration is schema-completeness evidence, not resale rights,
fulfillment, or payment authority (commerce_invariants preserved).

Schema revision is NOT implemented here: new categories/types require
a new audit artifact (operator-gated), matching "evidence-driven
schema revisions".
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Iterable, Mapping

PROTOCOL = "product-taxonomy-v1"
DEFAULT_AUDIT = (Path(__file__).resolve().parents[1]
                 / "audit" / "marketplace_architecture_v1.json")


def load_contract(audit_path=None) -> dict:
    """Parse the frozen marketplace architecture audit. Fails closed:
    missing/unreadable artifact or missing sections raise."""
    path = Path(audit_path) if audit_path else DEFAULT_AUDIT
    doc = json.loads(path.read_text(encoding="utf-8"))
    cats = doc.get("supported_product_categories")
    launch = doc.get("initial_launch_categories")
    types = doc.get("product_type_contracts")
    if not (isinstance(cats, list) and isinstance(launch, list)
            and isinstance(types, list)):
        raise ValueError("audit artifact missing taxonomy sections")
    by_id = {}
    for t in types:
        tid = t.get("id")
        if not isinstance(tid, str) or tid in by_id:
            raise ValueError(f"bad product_type_contract id {tid!r}")
        req = t.get("required_fields")
        if not isinstance(req, list) or not all(
                isinstance(f, str) for f in req):
            raise ValueError(f"product_type_contract {tid} bad "
                             "required_fields")
        by_id[tid] = {
            "required_fields": list(req),
            "fulfillment_boundary": t.get("fulfillment_boundary"),
            "security_review": t.get("security_review"),
            "current_status": t.get("current_status"),
        }
    return {
        "supported_categories": list(cats),
        "initial_launch_categories": list(launch),
        "product_types": by_id,
        "commerce_invariants": doc.get("commerce_invariants") or {},
    }


def _present(fields: Mapping[str, Any], name: str) -> bool:
    """A required field counts as present only when the declaration
    carries a non-empty value — empty string/None/[] do not satisfy."""
    v = fields.get(name)
    if v is None:
        return False
    if isinstance(v, str) and not v.strip():
        return False
    if isinstance(v, (list, dict)) and not v:
        return False
    return True


def validate_declaration(declared: Mapping[str, Any],
                         contract: dict | None = None) -> dict:
    """Validate one product declaration against the taxonomy contract.

    ``declared`` keys: ``product_type`` (contract id, e.g. "saas"),
    ``category`` (supported-category id), ``fields`` (mapping of
    required-field name -> value). Returns a verdict dict; unknown
    type/category fail closed with ``known:false`` — never coerced.
    """
    contract = contract or load_contract()
    ptype = declared.get("product_type")
    category = declared.get("category")
    fields = declared.get("fields") or {}
    if not isinstance(fields, Mapping):
        raise ValueError("fields must be a mapping")

    type_known = ptype is None or ptype in contract["product_types"]
    cat_known = (category is None
                 or category in contract["supported_categories"])
    launch = (category in contract["initial_launch_categories"]
              if isinstance(category, str) else False)

    missing: list[str] = []
    spec = None
    if isinstance(ptype, str) and ptype in contract["product_types"]:
        spec = contract["product_types"][ptype]
        missing = [f for f in spec["required_fields"]
                   if not _present(fields, f)]

    return {
        "protocol": PROTOCOL,
        "mutates": False,
        "authorizes": False,
        "listing_grants_nothing": True,
        "product_type": ptype,
        "type_known": type_known,
        "category": category,
        "category_known": cat_known,
        "launch_category": launch,
        "fields_present": sorted(
            k for k in fields if _present(fields, k)),
        "missing_required_fields": missing,
        "schema_complete": bool(spec) and not missing,
        "fulfillment_boundary": spec["fulfillment_boundary"]
        if spec else None,
        "security_review": spec["security_review"] if spec else None,
        "current_status": spec["current_status"] if spec else None,
        "verdict": ("valid" if type_known and cat_known
                    and spec is not None and not missing
                    else "invalid"),
    }


def taxonomy_report(declarations: Iterable[Mapping[str, Any]],
                    contract: dict | None = None) -> dict:
    """Advisory coverage report over a set of declarations — counts by
    type/category, missing-field histogram. Read-only."""
    contract = contract or load_contract()
    verdicts = [validate_declaration(d, contract) for d in declarations]
    by_type: dict[str, int] = {}
    by_cat: dict[str, int] = {}
    missing_hist: dict[str, int] = {}
    invalid = 0
    for v in verdicts:
        key = v["product_type"] or "<undeclared>"
        by_type[key] = by_type.get(key, 0) + 1
        ckey = v["category"] or "<undeclared>"
        by_cat[ckey] = by_cat.get(ckey, 0) + 1
        for f in v["missing_required_fields"]:
            missing_hist[f] = missing_hist.get(f, 0) + 1
        if v["verdict"] != "valid":
            invalid += 1
    return {
        "protocol": PROTOCOL,
        "mutates": False,
        "authorizes": False,
        "declarations": len(verdicts),
        "valid": len(verdicts) - invalid,
        "invalid": invalid,
        "by_type": by_type,
        "by_category": by_cat,
        "missing_field_histogram": dict(
            sorted(missing_hist.items(),
                   key=lambda kv: -kv[1])),
        "launch_categories": contract["initial_launch_categories"],
        "verdicts": verdicts,
    }
