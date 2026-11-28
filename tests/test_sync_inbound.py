"""sync_inbound: channel failures must report, never crash the weekly
run — one dead channel leaves the rest polling."""
import json

import pytest

import scripts.sync_inbound as si
from ops.providers import mailbox_imap


def _args(tmp_path, extra=()):
    private = tmp_path / "private"
    private.mkdir(exist_ok=True)
    return (["--venture", "v", "--db", str(tmp_path / "k.sqlite"),
             "--ventures-dir", str(tmp_path / "ventures"),
             "--private", str(private),
             "--env", str(tmp_path / "no.env")]
            + list(extra))


def _no_network(monkeypatch):
    for key in ("AEAN_IMAP_HOST", "NETLIFY_AUTH_TOKEN",
                "NETLIFY_SITE_ID"):
        monkeypatch.delenv(key, raising=False)


def test_channel_errors_report_not_crash(tmp_path, monkeypatch, capsys):
    (tmp_path / "ventures").mkdir()
    _no_network(monkeypatch)
    monkeypatch.setattr(
        si, "poll_dropdir",
        lambda ctx: (_ for _ in ()).throw(OSError("io gone")))
    monkeypatch.setattr(mailbox_imap, "imap_config_from_env",
                        lambda: {"host": "h", "port": 993,
                                 "user": "", "password": ""})
    monkeypatch.setattr(
        si, "poll_imap",
        lambda ctx: (_ for _ in ()).throw(ConnectionError("imap down")))
    monkeypatch.setattr(
        si, "import_csv",
        lambda path, ctx: (_ for _ in ()).throw(ValueError("bad csv")))

    rc = si.main(_args(tmp_path, ["--csv", "x.csv"]))
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["drop"]["error"].startswith("OSError")
    assert out["imap"]["error"].startswith("ConnectionError")
    assert out["netlify"]["skipped"]
    assert out["csv"]["error"].startswith("ValueError")


def test_malformed_imap_env_reports_not_crashes(tmp_path, monkeypatch,
                                              capsys):
    """A non-numeric AEAN_IMAP_PORT made imap_config_from_env raise
    ValueError outside any try — killing the whole run before the other
    channels reported. It must now surface as a channel error."""
    (tmp_path / "ventures").mkdir()
    _no_network(monkeypatch)
    monkeypatch.setenv("AEAN_IMAP_HOST", "mail.x.com")
    monkeypatch.setenv("AEAN_IMAP_PORT", "not-a-port")
    monkeypatch.setattr(si, "poll_dropdir", lambda ctx: [])
    rc = si.main(_args(tmp_path))
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["drop"] == []
    assert out["imap"]["error"].startswith("config: ValueError")
    assert out["netlify"]["skipped"]


def test_happy_path_channels_report(tmp_path, monkeypatch, capsys):
    (tmp_path / "ventures").mkdir()
    _no_network(monkeypatch)
    monkeypatch.setattr(si, "poll_dropdir", lambda ctx: [])
    monkeypatch.setattr(mailbox_imap, "imap_config_from_env",
                        lambda: None)
    rc = si.main(_args(tmp_path))
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["drop"] == []
    assert out["imap"]["skipped"]
    assert out["netlify"]["skipped"]
    assert out["csv"] is None
