"""Freeze a local review release. Reserved files are copied as opaque bytes.

Freezing does not establish independent authorship, authentic human identity,
successful outcomes, or permission to act. No training or network use.
"""
import argparse
from datetime import datetime,timezone
import hashlib,json,platform,shutil
from pathlib import Path

from eval.review_contract import validate_protocol
from scripts.staged_workflow_eval import implementation_hash


ROOT=Path(__file__).resolve().parents[1]
DIRECTORIES=('aean','belief','env','eval','ops','training','scripts')


def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()


def freeze(suite,out,test_result):
    suite,out,test_result=map(Path,(suite,out,test_result))
    protocol=json.loads((suite/'protocol.json').read_text(encoding='utf-8'));validate_protocol(protocol)
    if protocol['implementation_hash']!=implementation_hash():raise ValueError('suite implementation changed; refreeze a new task protocol')
    if (suite/'reserved-exposure.json').exists():raise ValueError('these reserved tasks have already been exposed')
    declared=json.loads((suite/'manifest.json').read_text(encoding='utf-8'))['files']
    for name in ('dev-tasks.json','dev-gold.json','reserved-tasks.json','reserved-gold.json'):
        if sha(suite/name)!=declared[name]:raise ValueError('task file changed: '+name)
    import xml.etree.ElementTree as ET
    test_suites=ET.parse(test_result).getroot().findall('.//testsuite')
    if not test_suites or any(int(s.get('failures',0))+int(s.get('errors',0)) for s in test_suites):
        raise ValueError('passing test result required before freezing')
    out.mkdir(parents=True,exist_ok=False)
    for name in ('dev-tasks.json','dev-gold.json','reserved-tasks.json','reserved-gold.json','protocol.json','manifest.json'):
        (out/'suite').mkdir(exist_ok=True);shutil.copyfile(suite/name,out/'suite'/name)
    sources={}
    for directory in DIRECTORIES:
        for path in sorted((ROOT/directory).rglob('*.py')):
            if '__pycache__' in path.parts:continue
            rel=path.relative_to(ROOT).as_posix();dest=out/'source'/rel
            dest.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(path,dest);sources[rel]=sha(dest)
    shutil.copyfile(test_result,out/'tests.xml')
    receipt=dict(schema='aean-review-release-v1',created_at=datetime.now(timezone.utc).isoformat(),
        python=platform.python_version(),platform=platform.platform(),source_hashes=sources,
        suite_hashes={p.name:sha(p) for p in (out/'suite').iterdir()},test_result_sha256=sha(out/'tests.xml'),
        protocol_hash=protocol['protocol_hash'],reserved='closed; copied and hashed without parsing',
        independent_challenges='not supplied; existing cases share developer-authored families',
        new_spending=0,scope='synthetic structured review and manual pilot tooling; no general capability claim')
    receipt['release_id']=hashlib.sha256(json.dumps(receipt,sort_keys=True).encode()).hexdigest()
    (out/'release.json').write_text(json.dumps(receipt,indent=2),encoding='utf-8')
    return receipt


def verify(out):
    out=Path(out);r=json.loads((out/'release.json').read_text(encoding='utf-8'))
    unsigned={k:v for k,v in r.items() if k!='release_id'}
    if hashlib.sha256(json.dumps(unsigned,sort_keys=True).encode()).hexdigest()!=r['release_id']:raise ValueError('release receipt changed')
    for directory,hashes in [('source',r['source_hashes']),('suite',r['suite_hashes'])]:
        for name,expected in hashes.items():
            path=(out/directory/name).resolve()
            if (out/directory).resolve() not in path.parents or sha(path)!=expected:raise ValueError('frozen file changed: '+name)
    if sha(out/'tests.xml')!=r['test_result_sha256']:raise ValueError('frozen tests changed')
    return dict(verified=True,release_id=r['release_id'],reserved_exposure_recorded=(out/'suite'/'reserved-exposure.json').exists(),
                limitation='hash verification cannot prove that nobody has viewed a file')


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('command',choices=['freeze','verify'])
    p.add_argument('--suite',type=Path);p.add_argument('--tests',type=Path);p.add_argument('--out',type=Path,required=True)
    a=p.parse_args()
    if a.command=='freeze':
        if not a.suite or not a.tests:p.error('--suite and --tests required')
        result=freeze(a.suite,a.out,a.tests)
        print(json.dumps({k:result[k] for k in ('release_id','reserved','independent_challenges')}))
    else:print(json.dumps(verify(a.out)))


if __name__=='__main__':main()
