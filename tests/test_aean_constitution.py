"""aean-constitution-v1: review gates and contract integrity."""
import copy
import subprocess

import pytest

from scripts.aean_constitution import (
    ADR_DOC, ROOT, evaluate_diff, load_contract, validate_contract,
    changed_files)


def _data():
    return copy.deepcopy(load_contract())


def _cap(data, cid):
    return next(c for c in data["capabilities"] if c["id"] == cid)


def _errs(data):
    res = validate_contract(data)
    assert not res["valid"]
    return " | ".join(res["errors"])


def test_contract_valid():
    res = validate_contract(_data())
    assert res["valid"], res["errors"]
    assert res["capabilities"] >= 12 and res["protected_paths"] >= 9


def test_no_claim_of_mission_or_authority():
    data = _data()
    assert not any(data["claims"].values())
    assert not any(data["authority"].values())
    data["claims"]["mission_achieved"] = True
    assert "mission_achieved" in _errs(data)
    data = _data()
    data["authority"]["authorizes_trading"] = True
    assert "authorizes_trading" in _errs(data)


def test_twelve_domains_required():
    data = _data()
    data["domains"] = data["domains"][:-1]
    assert "D-I..D-XII" in _errs(data)


def test_validated_needs_measured_artifact():
    data = _data()
    c = _cap(data, "C11")
    c["artifacts"] = []
    assert "measured artifact" in _errs(data)


def test_gitignored_data_artifact_does_not_validate():
    data = _data()
    c = _cap(data, "C17")
    c["maturity"] = "VALIDATED"
    c["artifacts"] = ["data/llm_prices.yaml"]
    c["scope"], c["adr"] = "x", "ADR-002"
    assert "measured artifact" in _errs(data)


def test_production_eligible_refused():
    data = _data()
    _cap(data, "C11")["maturity"] = "PRODUCTION-ELIGIBLE"
    assert "PRODUCTION-ELIGIBLE refused" in _errs(data)


def test_implemented_needs_code_and_tests():
    data = _data()
    _cap(data, "C17")["tests"] = []
    assert "needs code and test" in _errs(data)


def test_missing_evidence_path_fails():
    data = _data()
    _cap(data, "C01")["code"].append("ops/does_not_exist.py")
    assert "evidence path missing" in _errs(data)


def test_registry_doc_must_match_contract():
    data = _data()
    _cap(data, "C17")["maturity"] = "EXPERIMENTAL"
    assert "registry doc row disagrees" in _errs(data)


def test_real_world_evidence_must_exist():
    data = _data()
    _cap(data, "C11")["real_world_evidence"] = "data/ventures/nope.jsonl"
    assert "real_world_evidence" in _errs(data)


def test_rejected_needs_adr():
    data = _data()
    _cap(data, "C26")["adr"] = None
    assert "needs a doc/artifact and an ADR" in _errs(data)


def test_adr_fields_required():
    data = _data()
    data["decisions"][0]["reversal_criteria"] = ""
    assert "reversal_criteria empty" in _errs(data)


def test_gap_register_ordered():
    data = _data()
    data["gaps"].append(dict(data["gaps"][0], id="G99"))
    assert "not ordered" in _errs(data)


def test_experiment_preregistration_integrity():
    data = _data()
    data["reference_experiment"]["status"] = "preregistered_not_run"
    data["reference_experiment"]["results"] = {"ai_wins": True}
    assert "results present while not run" in _errs(data)
    data = _data()
    data["reference_experiment"]["arms"] = ["ai_assisted_design"]
    assert "arms must be" in _errs(data)
    data = _data()
    e = data["reference_experiment"]
    e["heldout_scenario_families"].append(e["dev_scenario_families"][0])
    assert "overlap" in _errs(data)
    data = _data()
    data["reference_experiment"]["shared_conditions"]["same_information"] = False
    assert "same_information" in _errs(data)
    data = _data()
    data["reference_experiment"]["simulation_counts_as_real_outcome"] = True
    assert "real outcome" in _errs(data)


def test_protected_path_drift_detected():
    data = _data()
    key = "ops/kernel.py"
    data["protected_paths"][key] = "0" * 64
    assert "protected_path_drift: ops/kernel.py" in _errs(data)


def test_agent_instructions_reference_constitution():
    text = (ROOT / "AGENTS.md").read_text(encoding="utf-8")
    assert "docs/AEAN_CONSTITUTION.md" in text
    assert "docs/AEAN_DEVELOPMENT_PROTOCOL.md" in text


def test_diff_source_without_tests_fails():
    head = _data()
    res = evaluate_diff(["ops/economic_model.py"], head, head)
    assert not res["valid"] and "source_changed_without_tests" in res["errors"][0]
    res = evaluate_diff(["ops/economic_model.py", "tests/test_economic_model.py"],
                        head, head)
    assert res["valid"], res["errors"]


def test_diff_protected_change_needs_adr():
    head = _data()
    res = evaluate_diff(["ops/kernel.py", "tests/test_operator.py"], head, head)
    assert any("protected_change_without_adr" in e for e in res["errors"])
    res = evaluate_diff(["ops/kernel.py", "tests/test_operator.py", ADR_DOC],
                        head, head)
    assert res["valid"], res["errors"]


def test_diff_repin_needs_adr():
    base, head = _data(), _data()
    head["protected_paths"]["ops/kernel.py"] = "f" * 64
    res = evaluate_diff(["audit/aean_constitution_v1.json"], base, head)
    assert any("protected_change_without_adr" in e for e in res["errors"])


def test_diff_promotion_needs_adr():
    base, head = _data(), _data()
    _cap(base, "C14")["maturity"] = "PROPOSED"
    _cap(head, "C14")["maturity"] = "EXPERIMENTAL"
    res = evaluate_diff(["audit/aean_constitution_v1.json"], base, head)
    assert any("promotion_without_adr: C14" in e for e in res["errors"])
    _cap(head, "C14")["adr"] = "ADR-006"
    res = evaluate_diff(["audit/aean_constitution_v1.json", ADR_DOC], base, head)
    assert res["valid"], res["errors"]
    assert res["promoted"] == ["C14"]


def test_diff_demotion_is_not_promotion():
    base, head = _data(), _data()
    _cap(head, "C11")["maturity"] = "IMPLEMENTED"
    res = evaluate_diff(["audit/aean_constitution_v1.json"], base, head)
    assert res["valid"] and res["promoted"] == []


def test_changed_files_reads_git(tmp_path):
    def git(*a):
        subprocess.run(["git", *a], cwd=tmp_path, check=True,
                       capture_output=True)
    git("init", "-q")
    git("-c", "user.email=t@t", "-c", "user.name=t", "commit", "-q",
        "--allow-empty", "-m", "base")
    (tmp_path / "ops").mkdir()
    (tmp_path / "ops" / "x.py").write_text("x = 1\n")
    assert changed_files("HEAD", tmp_path) == ["ops/x.py"]


def test_pin_digest_ignores_crlf(tmp_path):
    from scripts.aean_constitution import sha256_file
    lf, crlf = tmp_path / "lf.py", tmp_path / "crlf.py"
    lf.write_bytes(b"a = 1\nb = 2\n")
    crlf.write_bytes(b"a = 1\r\nb = 2\r\n")
    assert sha256_file(lf) == sha256_file(crlf)


def test_validated_needs_results_not_just_protocol():
    data = _data()
    c = _cap(data, "C11")
    c["artifacts"] = [a for a in c["artifacts"] if "results" not in a]
    assert c["artifacts"]
    assert "measured artifact" in _errs(data)


def test_synthetic_receipt_is_not_real_world_evidence():
    data = _data()
    _cap(data, "C11")["real_world_evidence"] = (
        "evaluation/software_selection_v1/run-20261112/results.json")
    assert "real_world_evidence" in _errs(data)


def test_changed_files_ignores_upstream_only_changes(tmp_path):
    def git(*a):
        return subprocess.run(["git", "-c", "user.email=t@t", "-c",
                               "user.name=t", *a], cwd=tmp_path, check=True,
                              capture_output=True, text=True).stdout.strip()
    git("init", "-q", "-b", "main")
    git("commit", "-q", "--allow-empty", "-m", "base")
    git("checkout", "-q", "-b", "feature")
    (tmp_path / "ops").mkdir()
    (tmp_path / "ops" / "x.py").write_text("x = 1\n")
    git("add", "."); git("commit", "-q", "-m", "src")
    git("checkout", "-q", "main")
    (tmp_path / "tests").mkdir()
    (tmp_path / "tests" / "test_y.py").write_text("def test_y(): pass\n")
    git("add", "."); git("commit", "-q", "-m", "upstream test")
    git("checkout", "-q", "feature")
    assert changed_files("main", tmp_path) == ["ops/x.py"]


def test_git_output_decoded_as_utf8_regardless_of_locale(monkeypatch):
    import scripts.aean_constitution as ac
    seen = {}

    def fake_run(cmd, **kw):
        seen.update(kw)
        return subprocess.CompletedProcess(cmd, 0, stdout="\u2192", stderr="")
    monkeypatch.setattr(ac.subprocess, "run", fake_run)
    assert ac._git(ac.ROOT, "show", "HEAD:x") == "\u2192"
    assert seen.get("encoding") == "utf-8"
