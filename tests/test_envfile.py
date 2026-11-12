"""envfile: dotenv defaults without overrides."""
import os

from ops import envfile


def test_missing_file_is_noop(tmp_path, monkeypatch):
    monkeypatch.delenv("AEAN_NOPE", raising=False)
    assert envfile.load(str(tmp_path / "absent.env")) == []
    assert "AEAN_NOPE" not in os.environ


def test_loads_unset_vars_and_skips_comments(tmp_path, monkeypatch):
    p = tmp_path / ".env"
    p.write_text("# comment\n\nAEAN_A=one\nAEAN_B='two'\n"
                 "bad line\nAEAN_C=\n", encoding="utf-8")
    monkeypatch.delenv("AEAN_A", raising=False)
    monkeypatch.delenv("AEAN_B", raising=False)
    monkeypatch.delenv("AEAN_C", raising=False)
    assert envfile.load(str(p)) == ["AEAN_A", "AEAN_B", "AEAN_C"]
    assert os.environ["AEAN_A"] == "one"
    assert os.environ["AEAN_B"] == "two"
    assert os.environ["AEAN_C"] == ""


def test_existing_env_wins(tmp_path, monkeypatch):
    monkeypatch.setenv("AEAN_KEEP", "real")
    p = tmp_path / ".env"
    p.write_text("AEAN_KEEP=file\n", encoding="utf-8")
    assert envfile.load(str(p)) == []
    assert os.environ["AEAN_KEEP"] == "real"
