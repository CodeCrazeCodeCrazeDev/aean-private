"""Fictional measurement records test the scorer, not human performance."""
import copy,json,random,re
import pytest
from eval.human_station import make_station,station_html,score_export
from eval.review_contract import freeze_protocol
from scripts.staged_workflow_eval import case


def station():
    pairs=[case(i,s,random.Random(31+i)) for s in ('dev','reserved') for i in range(10)]
    protocol=freeze_protocol([dict(id=t['id'],split=t['id'].split('-')[0],input=t) for t,g in pairs],implementation_hash='a'*64)
    tasks=[t for t,g in pairs[:10]];gold=[g for t,g in pairs[:10]]
    return make_station(tasks,protocol),protocol,gold


def test_independent_page_contains_no_aean_answers_or_runtime():
    pack,p,g=station();html=station_html(pack)
    payload=json.loads(re.search(r'<script>const pack=(.*?);const el=',html).group(1))
    assert all('answer' not in i and 'runtime_seconds' not in i for i in payload['items'])
    assert payload['phase']=='human'
    assert 'Import your completed independent answers first.' in station_html(pack,'assisted')
    assert all('expected' not in i['task'] for i in pack['items'])


def test_no_reviews_means_no_measured_quality_or_time():
    pack,p,g=station()
    export=dict(schema='aean-human-station-export-v1',pack_id=pack['pack_id'],records=[])
    result=score_export(pack,p,export,g)
    assert result['measurement_integrity']=='incomplete'
    assert result['by_split']['dev']['human_unassisted']['actual_review_seconds'] is None


def test_actual_export_grading_and_integrity_checks():
    pack,p,g=station();records=[]
    for arm,minute in [('human_unassisted','00'),('aean_assisted','01')]:
        records.append(dict(task_id=g[0]['id'],arm=arm,input_hash=pack['items'][0]['input_hash'],measurement_basis='human_observed',
            reviewer='SYNTHETIC TEST FIXTURE',started_at=f'2026-11-09T10:{minute}:00+00:00',ended_at=f'2026-11-09T10:{minute}:10+00:00',
            review_seconds=10,answer=copy.deepcopy(g[0]['expected'])))
    export=dict(schema='aean-human-station-export-v1',pack_id=pack['pack_id'],records=records)
    result=score_export(pack,p,export,g)
    assert all(r['correct'] for r in result['records'])
    assert not result['causal_effort_saving_established'] and not result['ready_for_acceptance']
    records[1]['review_seconds']=100
    assert score_export(pack,p,export,g)['measurement_integrity']=='invalid'
    records[1]['input_hash']='wrong'
    with pytest.raises(ValueError):score_export(pack,p,export,g)


def test_pack_and_input_tampering_rejected():
    pack,p,g=station();pack['items'][0]['task']['request']['field']='changed'
    with pytest.raises(ValueError):score_export(pack,p,{},g)
    with pytest.raises(ValueError):make_station([pack['items'][0]['task']],p)


def test_cli_rejects_changed_gold_and_accidental_reserved_open(tmp_path):
    import hashlib
    from scripts.human_comparison import verify_suite_file
    path=tmp_path/'dev-gold.json';path.write_text('[]')
    reserved=tmp_path/'reserved-gold.json';reserved.write_text('opaque')
    hashes={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in (path,reserved)}
    (tmp_path/'manifest.json').write_text(json.dumps({'files':hashes}))
    verify_suite_file(path,tmp_path/'protocol.json')
    with pytest.raises(PermissionError):verify_suite_file(reserved,tmp_path/'protocol.json')
    path.write_text('["changed"]')
    with pytest.raises(ValueError):verify_suite_file(path,tmp_path/'protocol.json')
