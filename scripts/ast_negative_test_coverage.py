"""Statically measure negative-test coverage per protected class.

Methodology v2 (assertion-level): parse every tests/test_*.py file, slice it
into test-function bodies, and count ``pytest.raises`` assertions whose
enclosing test body references the protected surface.  This is still static
analysis — it proves tests exist and assert denials, not runtime enforcement —
but it no longer undercounts files like test_tenant_research.py where one test
function carries many negative assertions.
"""
from __future__ import annotations

import json
import re
import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TESTS = ROOT / "tests"

# surface keyword -> protected class.  A test body belongs to a class when it
# mentions the surface AND asserts at least one pytest.raises denial.
SURFACES = {
    "tool_execution": ["execute_tool", "execute(", "grant(", "reservation"],
    "tenant_data_read": ["retrieve(", "read_pool", "get_artifacts", "tenant"],
    "research_write": [
        "store_artifact", "submit_report", "correct(", "delete(",
        "link_evidence", "resolve_attack", "record_decision_outcome",
        "research:write", "research:correct", "research:delete",
        "ResearchEngine", "MemorySystem",
    ],
    "approval_execution": ["approve", "decide(", "approval", "unapproved"],
    "customer_consent": ["consent", "customer", "outreach", "contact"],
    "cross_venture": [
        "foreign", "cross", "venture_b", "other_venture", "principal_not_member",
        "unknown or foreign",
    ],
    "permission_expiry": ["expir", "revok", "inactive", "suspension"],
}


def split_test_bodies(text: str):
    """Yield (test_name, body) pairs using indentation-based slicing."""
    lines = text.splitlines()
    starts = [
        (i, m.group(1))
        for i, ln in enumerate(lines)
        if (m := re.match(r"^def (test_\w+)\(", ln))
    ]
    for idx, (start, name) in enumerate(starts):
        end = starts[idx + 1][0] if idx + 1 < len(starts) else len(lines)
        yield name, "\n".join(lines[start:end])


def main() -> int:
    families = {}
    total_assertions = 0
    for cls, keywords in SURFACES.items():
        count = 0
        examples = []
        contributing_tests = set()
        for path in sorted(TESTS.glob("test_*.py")):
            text = path.read_text(encoding="utf-8", errors="replace")
            for name, body in split_test_bodies(text):
                if not any(k in body for k in keywords):
                    continue
                raises = len(re.findall(r"pytest\.raises", body))
                if raises:
                    count += raises
                    contributing_tests.add(f"{path.name}::{name}")
        for test_id in sorted(contributing_tests)[:5]:
            examples.append(test_id)
        families[cls] = {
            "negative_assertion_count": count,
            "contributing_test_count": len(contributing_tests),
            "examples": examples,
        }
        total_assertions += count

    artifact = {
        "artifact_id": "ast-negative-test-coverage-v2",
        "supersedes": "ast-negative-test-coverage-v1",
        "generated_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "evidence_label": "[MEASURED static-analysis]",
        "method": (
            "assertion-level static analysis: test-function bodies sliced by "
            "indentation; count of pytest.raises assertions in bodies "
            "referencing each protected surface. Proves existence of negative "
            "assertions, not runtime enforcement. Surface membership is "
            "keyword-based and a test may count in multiple families."
        ),
        "families": families,
        "total_negative_assertions": total_assertions,
    }
    out = ROOT / "audit" / "ast_negative_test_coverage_v2.json"
    out.write_text(json.dumps(artifact, indent=1) + "\n", encoding="utf-8")
    print(json.dumps({k: v["negative_assertion_count"] for k, v in families.items()}, indent=1))
    print("total", total_assertions)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
