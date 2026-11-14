"""entrepreneur_capabilities catalog honesty invariants.

The catalog maps 20 entrepreneurial capabilities to implementing
modules and coverage classes. Coverage is not skill — the catalog must
never cite phantom implementations or imply measured real ability.
"""

import re
from pathlib import Path

from ops.entrepreneur_capabilities import capability_catalog

ROOT = Path(__file__).resolve().parents[1]
COVERAGE_CLASSES = {
    "existing_workflow", "bounded_workflow", "partial_workflow",
    "human_dependent_unimplemented",
}
# ops/ and aean/ sources the catalog's implementation names may cite
SOURCES = [p for d in ("ops", "aean")
           for p in (ROOT / d).rglob("*.py")]
MODULE_STEMS = {p.stem for p in SOURCES}
CORPUS = "\n".join(p.read_text(encoding="utf-8", errors="replace")
                   for p in SOURCES)


def _names(entry):
    """Cited identifiers: CamelCase tokens and ops//aean/ module stems.

    Entries may be descriptive ('CommercialCycle offer versions') — only
    tokens that look like code names must resolve; prose words are skipped.
    """
    impl = entry["implementation"] or ""
    return [t for t in re.findall(r"[A-Za-z_][A-Za-z0-9_]*", impl)
            if t in MODULE_STEMS or t[:1].isupper()]


def test_exactly_20_unique_capabilities():
    rows = capability_catalog()
    assert len(rows) == 20
    assert len({r["capability"] for r in rows}) == 20


def test_coverage_vocabulary_and_structure():
    for r in capability_catalog():
        assert r["coverage"] in COVERAGE_CLASSES
        assert r["real_ability"] == "unmeasured"
        assert isinstance(r["required_field_evidence"], str)
        assert r["required_field_evidence"]
        # unimplemented rows must not cite a module, and vice versa
        if r["coverage"] == "human_dependent_unimplemented":
            assert r["implementation"] is None
        else:
            assert r["implementation"] is not None


def test_every_cited_implementation_resolves():
    """Each named implementation must appear in real ops//aean/ code."""
    for r in capability_catalog():
        for name in _names(r):
            assert re.search(r"\b" + re.escape(name) + r"\b", CORPUS), \
                f"{r['capability']} cites missing implementation {name}"


def test_catalog_admits_unimplemented_coverage():
    """Honesty anchor: catalog cannot claim workflow for all 20."""
    classes = {r["coverage"] for r in capability_catalog()}
    assert "human_dependent_unimplemented" in classes
    assert "partial_workflow" in classes
