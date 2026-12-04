"""Task 2 verification — portable memory reporting semantics."""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def test_peak_memory_bytes_returns_label_and_int():
    import psutil
    from scripts.ucr16_lifecycle_runner import peak_memory_bytes
    value, label = peak_memory_bytes(psutil.Process())
    assert isinstance(value, int) and value > 0
    assert label in ("peak_working_set_bytes", "peak_resident_set_bytes",
                     "current_rss_bytes_fallback")


def test_platform_semantics_documented():
    """On Windows the working-set metric is used; POSIX would report
    resident-set. The label makes artifacts self-describing."""
    import sys as s, psutil
    from scripts.ucr_lifecycle_qualification import peak_memory_bytes
    value, label = peak_memory_bytes(psutil.Process())
    if s.platform.startswith("win"):
        assert label == "peak_working_set_bytes"
    elif s.platform.startswith(("linux", "darwin")):
        assert label == "peak_resident_set_bytes"


def test_no_windows_only_field_references():
    for path in ("scripts/ucr16_lifecycle_runner.py",
                 "scripts/ucr_lifecycle_qualification.py"):
        src = open(path, encoding="utf-8").read()
        # direct attribute access outside the portable helper is prohibited
        body = src.replace('peak = getattr(info, "peak_wset", None)', "")
        assert ".peak_wset" not in body, path


def test_posix_path_semantics_simulated(monkeypatch):
    """The POSIX branch is verifiable without a Linux host: force the
    platform and a fake resource module, verify unit handling per OS."""
    import sys as s
    import scripts.ucr16_lifecycle_runner as runner
    import types

    class FakeInfo:
        rss = 1000  # no peak_wset attribute -> POSIX path

    class FakeProc:
        def memory_info(self):
            return FakeInfo()

    fake_resource = types.SimpleNamespace(
        RUSAGE_SELF=0,
        getrusage=lambda who: types.SimpleNamespace(ru_maxrss=2048))
    monkeypatch.setitem(__import__("sys").modules, "resource", fake_resource)

    monkeypatch.setattr(s, "platform", "linux")
    value, label = runner.peak_memory_bytes(FakeProc())
    assert label == "peak_resident_set_bytes"
    assert value == 2048 * 1024, "linux ru_maxrss is kilobytes"

    monkeypatch.setattr(s, "platform", "darwin")
    value, label = runner.peak_memory_bytes(FakeProc())
    assert value == 2048, "macOS ru_maxrss is already bytes"
