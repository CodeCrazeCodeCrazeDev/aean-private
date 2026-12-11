"""Script-level kernel-handle cleanup (Windows handle-leak class).

Each command main() must close its Operator handle on the success
path AND on early-exit paths (ap.error / exceptions), or the kernel
db stays locked and these unlinks raise PermissionError."""
import pytest

from ops import Operator


def _kernel(tmp_path, name="k.sqlite", venture=None):
    path = str(tmp_path / name)
    op = Operator(path)
    vid = op.create_venture(venture) if venture else None
    op.db.close()
    return path, vid


def test_marketplace_tick_closes_handle(tmp_path):
    from scripts import marketplace_tick
    kdb, _ = _kernel(tmp_path, venture="v")
    rc = marketplace_tick.main([
        "--db", kdb, "--venture", "v", "--customers", "cust-1",
        "--marketplace", str(tmp_path / "absent-mkt")])
    assert rc == 0
    # unknown venture -> ap.error(SystemExit) must still close
    kdb2, _ = _kernel(tmp_path, "k2.sqlite", venture="v")
    with pytest.raises(SystemExit):
        marketplace_tick.main([
            "--db", kdb2, "--venture", "nope", "--customers", "c",
            "--marketplace", str(tmp_path / "absent-mkt")])
    for p in (tmp_path / "k.sqlite", tmp_path / "k2.sqlite"):
        p.unlink()


def test_brain_worker_once_closes_handle(tmp_path, capsys):
    from scripts import brain_worker
    kdb, _ = _kernel(tmp_path)
    assert brain_worker.main([
        "--db", kdb, "--once",
        "--env", str(tmp_path / "absent.env")]) == 0
    capsys.readouterr()
    assert brain_worker.main([
        "--db", kdb, "--env", str(tmp_path / "absent.env")]) == 1
    (tmp_path / "k.sqlite").unlink()


def test_monitor_closes_handle(tmp_path, capsys):
    from scripts import monitor
    kdb, vid = _kernel(tmp_path, venture="v")
    monitor.main(["--db", kdb, "--venture", str(vid),
                  "--run-id", "r1"])
    capsys.readouterr()
    (tmp_path / "k.sqlite").unlink()


def test_financial_journal_closes_handle(tmp_path, capsys):
    from scripts import financial_journal
    kdb, vid = _kernel(tmp_path, venture="v")
    try:
        financial_journal.main(["--db", kdb, "verify",
                                "--venture", str(vid)])
    except (Exception, SystemExit):
        pass
    capsys.readouterr()
    (tmp_path / "k.sqlite").unlink()


def test_entitlement_closes_handle(tmp_path, capsys):
    from scripts import entitlement
    kdb, vid = _kernel(tmp_path, venture="v")
    try:
        entitlement.main(["access", "--db", kdb, "--venture", str(vid),
                          "--entitlement", "e-missing"])
    except (Exception, SystemExit):
        pass
    capsys.readouterr()
    (tmp_path / "k.sqlite").unlink()


def test_outcome_order_closes_handle(tmp_path, capsys):
    from scripts import outcome_order
    kdb, vid = _kernel(tmp_path, venture="v")
    try:
        outcome_order.main(["replay", "--db", kdb,
                            "--venture", str(vid), "--order", "o-missing"])
    except (Exception, SystemExit):
        pass
    capsys.readouterr()
    (tmp_path / "k.sqlite").unlink()


def test_long_horizon_agent_closes_handle_on_bad_venture(tmp_path):
    from scripts import long_horizon_agent
    kdb, _ = _kernel(tmp_path)
    with pytest.raises(SystemExit):
        long_horizon_agent.main(["--db", kdb, "--venture", "nope"])
    (tmp_path / "k.sqlite").unlink()


def test_venture_cycle_reconcile_closes_handle(tmp_path, capsys):
    """--kernel-db reconcile opened an inline Operator that was never
    closed -- after EVERY successful venture_cycle command."""
    from scripts import venture_cycle
    kdb = str(tmp_path / "k.sqlite")
    rc = venture_cycle.main([
        "--dir", str(tmp_path / "ventures"), "--kernel-db", kdb,
        "init", "--venture", "v", "--business-type", "service"])
    assert rc == 0
    capsys.readouterr()
    (tmp_path / "k.sqlite").unlink()


def test_tenant_access_closes_handle(tmp_path, capsys):
    from scripts import tenant_access
    kdb, _ = _kernel(tmp_path)
    try:
        tenant_access.main(["--db", kdb, "verify"])
    except (Exception, SystemExit):
        pass
    capsys.readouterr()
    (tmp_path / "k.sqlite").unlink()
