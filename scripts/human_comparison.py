"""Prepare or score actual human comparison records. No synthetic human times."""
import argparse,json,hashlib
from pathlib import Path
from eval.human_station import make_station,station_html,score_export


def read(path):return json.loads(Path(path).read_text(encoding='utf-8'))


def verify_suite_file(path,protocol_path):
    path=Path(path).resolve();suite=Path(protocol_path).resolve().parent
    files=read(suite/'manifest.json')['files']
    if path.parent!=suite or hashlib.sha256(path.read_bytes()).hexdigest()!=files.get(path.name):
        raise ValueError('task or gold file differs from the frozen suite')
    if path.name.startswith('reserved-') and not (suite/'reserved-exposure.json').exists():
        raise PermissionError('reserved review requires an explicit recorded evaluation handoff')


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('command',choices=['prepare','score'])
    p.add_argument('--protocol',type=Path,required=True);p.add_argument('--out',type=Path,required=True)
    p.add_argument('--tasks',type=Path);p.add_argument('--pack',type=Path);p.add_argument('--records',type=Path);p.add_argument('--gold',type=Path)
    a=p.parse_args();protocol=read(a.protocol)
    from scripts.staged_workflow_eval import implementation_hash
    if implementation_hash()!=protocol['implementation_hash']:p.error('evaluated implementation changed; create a new frozen version before review')
    if a.command=='prepare':
        if a.tasks is None:p.error('--tasks required')
        verify_suite_file(a.tasks,a.protocol)
        pack=make_station(read(a.tasks),protocol);a.out.mkdir(parents=True,exist_ok=False)
        (a.out/'pack.json').write_text(json.dumps(pack,indent=2),encoding='utf-8')
        (a.out/'review.html').write_text(station_html(pack),encoding='utf-8')
        (a.out/'assisted-review.html').write_text(station_html(pack,'assisted'),encoding='utf-8')
        print('Human review page prepared; no human measurements collected.')
    else:
        if not all((a.pack,a.records,a.gold)):p.error('--pack, --records and --gold required')
        verify_suite_file(a.gold,a.protocol)
        report=score_export(read(a.pack),protocol,read(a.records),read(a.gold))
        with a.out.open('x',encoding='utf-8') as f:json.dump(report,f,indent=2)
        print(report['measurement_integrity'])


if __name__=='__main__':main()
