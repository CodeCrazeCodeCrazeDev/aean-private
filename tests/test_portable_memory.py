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
