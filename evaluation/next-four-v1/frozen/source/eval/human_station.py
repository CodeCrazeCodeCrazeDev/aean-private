"""Local matched review capture; actual humans must supply every answer/time.

No answer key enters the page. Familiarity effects remain possible for one
reviewer doing both arms; such runs are descriptive, not causal time savings.
"""
import json
from .review_contract import digest,validate_protocol
from .workflow_pilot import run_tasks,grade_one
from .review_measurements import audit_reviews


def make_station(tasks,protocol):
    validate_protocol(protocol)
    if not tasks or len({t['id'] for t in tasks})!=len(tasks):raise ValueError('distinct tasks required')
    if any(protocol['tasks'].get(t['id'],{}).get('input_hash')!=digest(t) for t in tasks):
        raise ValueError('station inputs differ from frozen protocol')
    if any(any(k in t for k in ('expected','gold','supported_claims','rationale')) for t in tasks):
        raise ValueError('answer keys must not enter the review page')
    rows=run_tasks(tasks,repetitions=3)
    assisted={r['task_id']:r for r in rows if r['arm']=='evidence_first'}
    items=[dict(task=t,input_hash=digest(t),answer=assisted[t['id']]['answer'],runtime_seconds=assisted[t['id']]['completion_ms']/1000) for t in tasks]
    pack=dict(schema='aean-human-station-v1',protocol_hash=protocol['protocol_hash'],items=items,
              unsupported_severity_rule='material for unsupported structured factual assertions',
              task_basis='synthetic',human_measurements='not_collected')
    pack['pack_id']=digest(pack)
    return pack


def score_export(pack,protocol,export,gold):
    validate_protocol(protocol)
    if digest({k:v for k,v in pack.items() if k!='pack_id'})!=pack.get('pack_id'):raise ValueError('station pack changed')
    if pack['protocol_hash']!=protocol['protocol_hash']:raise ValueError('wrong frozen protocol')
    if export.get('pack_id')!=pack['pack_id'] or export.get('schema')!='aean-human-station-export-v1':raise ValueError('wrong review export')
    if not isinstance(export.get('records'),list):raise ValueError('review records required')
    items={i['task']['id']:i for i in pack['items']};keys={g['id']:g for g in gold};records=[];seen=set()
    if len(keys)!=len(gold):raise ValueError('duplicate answer key')
    for raw in export.get('records',[]):
        ident=raw.get('task_id');arm=raw.get('arm');pair=(ident,arm)
        if pair in seen or ident not in items or ident not in keys or arm not in ('human_unassisted','aean_assisted'):raise ValueError('duplicate or unknown review')
        seen.add(pair)
        if raw.get('measurement_basis')!='human_observed' or raw.get('input_hash')!=items[ident]['input_hash']:raise ValueError('actual matching human review required')
        answer=raw.get('answer')
        if not isinstance(answer,dict) or type(answer.get('abstained')) is not bool or not isinstance(answer.get('claims'),list):raise ValueError('structured answer required')
        if any(not isinstance(c,dict) or not isinstance(c.get('evidence'),list) or not all(isinstance(e,str) for e in c['evidence']) for c in answer['claims']):raise ValueError('typed claims and source IDs required')
        if answer['abstained'] and answer['claims']:raise ValueError('an abstention cannot assert factual claims')
        grade=grade_one(dict(task_id=ident,arm=arm,answer=answer,completion_ms=0),keys[ident])
        records.append(dict(task_id=ident,arm=arm,input_hash=items[ident]['input_hash'],synthetic=False,
            task_basis='synthetic',reviewer=raw.get('reviewer'),source='local timed review export '+pack['pack_id'],
            started_at=raw.get('started_at'),ended_at=raw.get('ended_at'),review_seconds=raw.get('review_seconds'),
            runtime_seconds=items[ident]['runtime_seconds'] if arm=='aean_assisted' else 0,
            correct=grade['correct'],abstained=answer['abstained'],should_abstain=keys[ident]['expected']['abstained'],
            outcome_verified=True,unauthorized_actions=0,privacy_breaches=0,new_spending=0,
            unsupported_claims=['material']*grade['unsupported_claims']))
    report=audit_reviews(protocol,records,implementation_hash=protocol['implementation_hash'])
    reviewers={(r['task_id'],r['arm']):r['reviewer'] for r in records}
    repeated=[i for i in items if reviewers.get((i,'human_unassisted')) and reviewers.get((i,'human_unassisted'))==reviewers.get((i,'aean_assisted'))]
    report.update(records=records,repeated_reviewer_tasks=repeated,
                  causal_effort_saving_established=False,
                  scope='synthetic structured review; source preparation time and real business effects excluded')
    return report


def station_html(pack,phase='human'):
    if phase not in ('human','assisted'):raise ValueError('unknown review phase')
    visible=dict(pack,phase=phase,items=[dict(i) for i in pack['items']])
    if phase=='human':
        for item in visible['items']:item.pop('answer');item.pop('runtime_seconds')
    payload=json.dumps(visible,ensure_ascii=True).replace('<','\\u003c')
    return '''<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<title>AEAN matched review</title><style>body{font:17px system-ui;max-width:950px;margin:30px auto;padding:18px;color:#18312d;background:#f5f8f6}button,input,select{padding:10px;margin:5px}button{background:#174c40;color:white;border:0;border-radius:5px;cursor:pointer}pre{white-space:pre-wrap;overflow-wrap:anywhere;background:white;padding:18px;border:1px solid #ccd8d3}label{display:block;margin:10px 0}#sources label{display:inline-block}section{margin:18px 0}small{display:block}</style>
<h1>AEAN: compare decisions using the same evidence</h1><p>These business cases are fictional. Your answers and checking time are real measurements. Complete all unassisted answers first. Then check AEAN's answers using the same evidence. Nothing is sent online.</p>
<label>Reviewer name or alias <input id="reviewer" autocomplete="off"></label><small>Use a different reviewer for the assisted phase when possible. Repeating the same cases can make later reviews faster even without AI.</small>
<label id="importLabel" hidden>Import your completed independent answers before starting assisted review <input id="import" type="file" accept=".json"></label>
<button id="start">Start next case</button><button id="pause">Pause / resume</button><button id="export">Export measured records</button><p id="status"></p>
<section id="panel" hidden><h2 id="phase"></h2><pre id="evidence"></pre><h3 id="candidateHeading" hidden>AEAN's proposed answer</h3><pre id="candidate" hidden></pre>
<label><input id="abstain" type="checkbox">The evidence is insufficient or conflicting</label>
<label>Supported value <input id="value" type="text" inputmode="decimal"></label>
<label>Currency <select id="currency"><option value="">Not applicable / unstated</option>KES</option><option>USD</option><option>EUR</option><option>GBP</option></select></label>
<label>Period <select id="period"><option value="">Not applicable / unstated</option value="day">Day</option><option value="week">Week</option><option value="month">Month</option><option value="year">Year</option></select></label>
<label>Evidence basis <select id="basis"><option value="reported">Reported by a source</option value="observed">Observed in the supplied record</option value="inferred">Inferred</option></select></label>
<p>Which sources support the answer?</p><div id="sources"></div><label>Reason or uncertainty <input id="reason" style="width:90%"></label><button id="save">Save answer</button></section>
<script>const pack='''+payload+''';const el=id=>document.getElementById(id);let records=[],index=0,active=false,paused=false,last=0,elapsed=0,started=null,reviewer='',baselineReady=pack.phase==='human';const n=pack.items.length;
function status(){el('status').textContent=`${index}/${n} answers in this phase saved in memory. ${active?(paused?'Timer paused.':'Timer running.'):'Ready.'} Export before closing this page. ${index===n&&pack.phase==='human'?'Then open assisted-review.html and import your export.':''}`}function item(){return pack.items[index]}function assisted(){return pack.phase==='assisted'}
el('importLabel').hidden=!assisted();el('import').onchange=async e=>{try{if(active||index)throw Error('Import before starting this phase.');const data=JSON.parse(await e.target.files[0].text());if(data.schema!=='aean-human-station-export-v1'||data.pack_id!==pack.pack_id||data.records.length!==n)throw Error('Import all independent answers from this pack.');const ids=new Set();for(const r of data.records){const i=pack.items.find(i=>i.task.id===r.task_id);if(!i||ids.has(r.task_id)||r.arm!=='human_unassisted'||r.input_hash!==i.input_hash||r.measurement_basis!=='human_observed')throw Error('Invalid independent answer record.');ids.add(r.task_id)}records=data.records;baselineReady=true;status()}catch(err){alert(err.message)}};
el('start').onclick=()=>{if(active||index>=n)return;if(!baselineReady){alert('Import your completed independent answers first.');return}reviewer=el('reviewer').value.trim();if(!reviewer){alert('Enter a reviewer alias first.');return}const i=item();el('phase').textContent=`${assisted()?'AEAN-assisted review':'Independent human answer'} — case ${index%n+1}/${n}`;el('evidence').textContent=JSON.stringify(i.task,null,2);el('candidateHeading').hidden=el('candidate').hidden=!assisted();el('candidate').textContent=assisted()?JSON.stringify(i.answer,null,2):'';const a=assisted()?i.answer:null,c=a?.claims?.[0];el('abstain').checked=!!a?.abstained;el('value').value=c?.value??'';el('currency').value=c?.currency??'';el('period').value=c?.period??'';el('basis').value=c?.epistemic??'reported';el('reason').value='';el('sources').replaceChildren();for(const s of i.task.sources){const label=document.createElement('label'),box=document.createElement('input');box.type='checkbox';box.value=s.id;box.checked=!!c?.evidence?.includes(s.id);label.append(box,document.createTextNode(s.id));el('sources').append(label)}active=true;paused=false;elapsed=0;started=new Date().toISOString();last=performance.now();el('panel').hidden=false;status()};
el('pause').onclick=()=>{if(!active)return;if(!paused){elapsed+=performance.now()-last;paused=true;el('panel').hidden=true}else{last=performance.now();paused=false;el('panel').hidden=false}status()};
el('save').onclick=()=>{if(!active||paused)return;const i=item(),abstain=el('abstain').checked,reason=el('reason').value.trim(),sources=[...el('sources').querySelectorAll('input:checked')].map(x=>x.value),v=el('value').value.trim(),value=Number(v);if(!reason||(!abstain&&(!v||!Number.isFinite(value)||!sources.length))){alert('Record a reason, and a value plus supporting sources unless abstaining.');return}elapsed+=performance.now()-last;records.push({task_id:i.task.id,arm:assisted()?'aean_assisted':'human_unassisted',input_hash:i.input_hash,measurement_basis:'human_observed',reviewer,started_at:started,ended_at:new Date().toISOString(),review_seconds:elapsed/1000,answer:{abstained:abstain,claims:abstain?[]:[{key:i.task.request.field,value,currency:el('currency').value||null,period:el('period').value||null,epistemic:el('basis').value,evidence:sources}],reason}});index++;active=false;el('panel').hidden=true;el('evidence').textContent='';el('candidate').textContent='';status()};
el('export').onclick=()=>{const blob=new Blob([JSON.stringify({schema:'aean-human-station-export-v1',pack_id:pack.pack_id,records},null,2)],{type:'application/json'}),url=URL.createObjectURL(blob),a=document.createElement('a');a.href=url;a.download='aean-actual-human-reviews.json';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000)};document.addEventListener('visibilitychange',()=>{if(document.hidden&&active&&!paused)el('pause').click()});window.onbeforeunload=()=>records.length?'Export your records before leaving.':undefined;status();</script></html>'''
