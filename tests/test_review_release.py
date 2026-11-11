"""Release integrity fixtures, separate from the real closed evaluation."""
import json,hashlib
import pytest
from scripts import freeze_review_release as release
from test_staged_measurement import protocol


def fixture(tmp_path,monkeypatch):
    source=tmp_path/'src';(source/'ops').mkdir(parents=True)
    (source/'ops'/'fixture.py').write_text('# fixture')
    monkeypatch.setattr(release,'ROOT',source);monkeypatch.setattr(release,'implementation_hash',lambda:'a'*64)
    suite=tmp_path/'suite';suite.mkdir();hashes={}
    for split in ('dev','reserved'):
        for kind in ('tasks','gold'):
            path=suite/f'{split}-{kind}.json'
            # Intentionally not parseable: freeze may hash/copy, never inspect.
            path.write_bytes(b'opaque unopened test fixture')
            hashes[path.name]=hashlib.sha256(path.read_bytes()).hexdigest()
    (suite/'manifest.json').write_text(json.dumps({'files':hashes}))
    (suite/'protocol.json').write_text(json.dumps(protocol()))
    tests=tmp_path/'tests.xml';tests.write_text('<testsuites><testsuite tests="1" failures="0" errors="0"/></testsuites>')
    return suite,tests


def test_release_copies_without_opening_reserved_and_detects_change(tmp_path,monkeypatch):
    suite,tests=fixture(tmp_path,monkeypatch);out=tmp_path/'release'
    r=release.freeze(suite,out,tests)
    assert release.verify(out)['verified']
    assert r['reserved'].startswith('closed')
    (out/'source'/'ops'/'fixture.py').write_text('changed')
    with pytest.raises(ValueError,match='changed'):release.verify(out)


def test_failed_tests_or_opened_holdout_cannot_be_frozen(tmp_path,monkeypatch):
    suite,tests=fixture(tmp_path,monkeypatch)
    tests.write_text('<testsuites><testsuite tests="1" failures="1" errors="0"/></testsuites>')
    with pytest.raises(ValueError,match='passing'):release.freeze(suite,tmp_path/'bad',tests)
    (suite/'reserved-exposure.json').write_text('{}')
    with pytest.raises(ValueError,match='exposed'):release.freeze(suite,tmp_path/'opened',tests)
