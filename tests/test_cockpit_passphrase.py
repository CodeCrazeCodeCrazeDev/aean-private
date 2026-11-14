"""Passphrase recovery is local, recoverable and session-revoking."""
import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from cockpit import (CockpitSettings, create_app,
                     rotate_console_passphrase)


def _setup_client(tmp_path: Path):
    ventures = tmp_path / "ventures"
    private = tmp_path / "private"
    ventures.mkdir()
    settings = CockpitSettings(
        ventures_dir=str(ventures), private_dir=str(private))
    client = TestClient(create_app(settings))
    response = client.post(
        "/login", data={"passphrase": "old passphrase",
                        "passphrase2": "old passphrase"})
    assert response.status_code == 200
    return settings, client


def test_rotation_backs_up_hash_and_revokes_existing_session(tmp_path):
    settings, client = _setup_client(tmp_path)
    original = Path(settings.console_file).read_bytes()
    original_state = json.loads(original)

    backup = rotate_console_passphrase(settings, "new passphrase")

    assert backup is not None
    assert Path(backup).read_bytes() == original
    current = json.loads(Path(settings.console_file).read_text("utf-8"))
    assert current["session_secret"] != original_state["session_secret"]
    assert current["passphrase_pbkdf2"] != original_state["passphrase_pbkdf2"]
    assert "new passphrase" not in json.dumps(current)
    assert client.get("/", follow_redirects=False).status_code == 303
    assert client.post(
        "/login", data={"passphrase": "old passphrase"},
        follow_redirects=False).status_code == 403
    assert client.post(
        "/login", data={"passphrase": "new passphrase"}).status_code == 200


def test_short_passphrase_refused_without_modifying_state(tmp_path):
    settings, _ = _setup_client(tmp_path)
    before = Path(settings.console_file).read_bytes()

    with pytest.raises(ValueError, match="at least 8"):
        rotate_console_passphrase(settings, "short")

    assert Path(settings.console_file).read_bytes() == before
    assert not list(Path(settings.private_dir).glob("*.backup-*"))


def test_rotation_can_initialize_missing_console(tmp_path):
    private = tmp_path / "private"
    settings = CockpitSettings(private_dir=str(private))

    backup = rotate_console_passphrase(settings, "first passphrase")

    assert backup is None
    state = json.loads(Path(settings.console_file).read_text("utf-8"))
    assert state["passphrase_pbkdf2"]
    assert state["session_secret"]
