"""Prepare, freeze and compare two offline AEAN structured workflows on 20 synthetic tasks."""
import argparse
import csv
from datetime import datetime,timezone
import json
from pathlib import Path
import secrets
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from eval.aean_taskset import build_cases
from eval.workflow_pilot import dump,digest,run_tasks,score,make_review_pack,review_html

PINNED=('ops/evidence_review.py','ops/intake.py','ops/verifier.py','ops/kernel.py','ops/__init__.py',
        'eval/aean_taskset.py','eval/workflow_pilot.py','scripts/evaluate_workflows.py','tests/test_workflow_pilot.py')


def now():return datetime.now(timezone.utc).isoformat()


def fingerprints():return {f:digest(ROOT/f) for f in PINNED}


def write_csv(path,rows):
    keys=['task_id','family','operation','arm','correct','unsupported_claims','claim_count','necessary_abstention',
        'excessive_abstention','answerable','completion_ms','timing_repetitions','reference_links_to_inspect',
        'required_corrections_proxy','human_review_seconds','new_spending']
    with path.open('w',newline='',encoding='utf-8') as f:
        w=csv.DictWriter(f,fieldnames=keys,extrasaction='ignore');w.writeheader();w.writerows(rows)


def write_task_cards(path,tasks,gold):
    lookup={x['id']:x for x in gold}
    lines=['# Twenty synthetic AEAN tasks','',
        'Every business, value, source and draft is fictional. Held-out cases were generated only after code and scoring were frozen. They are released here after scoring; these cases are now spent holdouts.','']
    for task in tasks:
        lines.extend([f"## {task['id']} — {task['business']}",'',task['request']['question'],''])
        for s in task['sources']:lines.append(f"- {s['id']} ({s['provenance']}; venture {s['venture_id']}): {s['text']}")
        if task.get('draft'):lines.extend(['','Provisional synthetic operator draft: `'+json.dumps(task['draft']['claim'],ensure_ascii=False)+'`'])
        lines.extend(['','Expected decision: `'+json.dumps(lookup[task['id']]['expected'],ensure_ascii=False)+'`','',lookup[task['id']]['rationale'],''])
    path.write_text('\n'.join(lines),encoding='utf-8')


def write_report(out,summary):
    lines=['# AEAN zero-spending workflow pilot','',
        '**Scope:** a local, deterministic comparison of existing intake parsing and reference-only draft review against a proposed typed-evidence wrapper. No language model was generated, trained, downloaded or called. This is not an evaluation of all AEAN workflows.','',
        'The baseline calls the unchanged `ops.intake.parse_answer` (its USD default) and `ops.verifier.Verifier.audit_claims`. The draft-review tasks contain clearly labelled synthetic operator drafts, including deliberate mistakes. AEAN’s full research synthesis has additional verification gates and is not represented by this reference-only baseline.','',
        'Both arms received identical task inputs. Structured evidence annotations were available to both, and are not the private answer key. This pilot does not test automatic interpretation of arbitrary web prose. The human cost of preparing those annotations is excluded and must be measured before claiming a net labour saving.','',
        '## Held-out comparison','',
        '| Measure | Existing intake/reference review | Proposed evidence-first |',
        '|---|---:|---:|']
    h=summary['holdout'];a=h['current'];b=h['evidence_first']
    measures=[('Correct tasks',f"{a['correct']}/10",f"{b['correct']}/10"),
        ('Unsupported claims',a['unsupported_claims'],b['unsupported_claims']),
        ('Abstentions',a['abstentions'],b['abstentions']),
        ('Necessary abstentions',a['necessary_abstentions'],b['necessary_abstentions']),
        ('Excessive abstentions',a['excessive_abstentions'],b['excessive_abstentions']),
        ('Coverage of answerable tasks',f"{a['answerable_coverage']:.0%}",f"{b['answerable_coverage']:.0%}"),
        ('Median completion time per task (milliseconds)',f"{a['median_completion_ms']:.4f}",f"{b['median_completion_ms']:.4f}"),
        ('Citation links for a reviewer to inspect',a['reference_links_to_inspect'],b['reference_links_to_inspect']),
        ('Required corrections (automated proxy)',a['required_corrections_proxy'],b['required_corrections_proxy']),
        ('Human review time','Not measured','Not measured'),('New spending',0,0)]
    lines += [f'| {label} | {left} | {right} |' for label,left,right in measures]
    lines+=['','## Development comparison','',
        f"Ten development cases: current {summary['development']['current']['correct']}/10 correct; evidence-first {summary['development']['evidence_first']['correct']}/10 correct.",'',
        '## Interpretation','',summary['decision']['conclusion'],'',
        'Correctness requires the right answer or the right clarification, including amount, currency, period, provenance and an in-scope citation. An unsupported claim is an emitted structured factual assertion not established by the independent synthetic answer key. A necessary abstention handles an unanswerable task; an excessive abstention withholds an answer the evidence supplies.','',
        'Citation counts and corrections are **review-effort proxies**, not measured human labour. Runtime is warm local rule execution, excluding process startup and human work. Repetitions stabilize timing; they do not create independent observations.','',
        '## Holdout integrity','',
        'Ten development cases were inspected before freezing. Code, generator, evaluator, baseline dependencies, scoring rules and decision thresholds were hashed before a fresh random seed generated the ten held-out instances. Neither arm received the answer key. Both arms’ outputs were saved before scoring. No changes were made in response to held-out results.','',
        'The developer authored the case families and scoring rules. The held-out instances are procedurally withheld within known families, not an independently authored blind benchmark. All 20 cases and keys are released after scoring; a future development cycle needs new holdouts.','',
        'The suite deliberately overrepresents difficult inputs and draft mistakes. These percentages are not estimates of the frequency of errors in real customer traffic. Ten cases per split are too few to establish broad model capability or production readiness.','',
        '## Review files','',
        '- `20_tasks.md`: all fictional tasks, evidence and expected decisions, released after scoring.',
        '- `results.csv`: per-case correctness, unsupported claims, abstentions, runtime and review proxies.',
        '- `outputs.json`: the two arms’ actual responses, saved before grading.',
        '- `summary.json`: metrics and preregistered decision gates.',
        '- `freeze.json`: pre-holdout source hashes, scoring rules and timestamps.',
        '- `event_log.json`: development → freeze → holdout generation → output save → scoring sequence.',
        '- `blind_review.html`: optional local timer and anonymous response review; open it and export the measured reviews.',
        '- `review_map.json`: unblinding key; keep it away from a reviewer until they finish.','',
        'No real customer data, production database, model checkpoint, external API or paid service was used. Network calls are blocked in the runner.','']
    (out/'Report.md').write_text('\n'.join(lines),encoding='utf-8')


def development(out,repetitions):
    if (out/'freeze.json').exists():raise ValueError('This pilot is frozen; do not develop against the released holdout.')
    tasks,gold=build_cases('dev',20261025)
    dump(out/'development_tasks.json',tasks);dump(out/'development_key.json',gold)
    rows=run_tasks(tasks,repetitions);graded,metrics=score(rows,gold)
    dump(out/'development_outputs.json',rows);dump(out/'development_scores.json',graded);dump(out/'development_summary.json',metrics)
    dump(out/'development_code_hashes.json',fingerprints())
    dump(out/'event_log.json',[dict(stage='development_scored',at=now(),tasks=10)])
    print(json.dumps(dict(stage='development',metrics=metrics),indent=2))


def evaluate(out,repetitions):
    if (out/'freeze.json').exists():raise ValueError('This pilot has already been frozen; preserve its original result and use a new directory for a new pilot.')
    if not (out/'development_summary.json').exists():raise ValueError('Run --stage dev first.')
    hashes=fingerprints()
    if hashes!=json.loads((out/'development_code_hashes.json').read_text(encoding='utf-8')):
        raise ValueError('Code changed since development checks. Rerun dev before freezing.')
    events=json.loads((out/'event_log.json').read_text(encoding='utf-8'))
    freeze=dict(frozen_at=now(),source_sha256=hashes,development_tasks_sha256=digest(out/'development_tasks.json'),
        decision_thresholds=dict(min_correctness_gain=.10,max_unsupported_claim_increase=0,max_answerable_coverage_drop=.10,max_excessive_abstention_increase=0,new_spending_cap=0),
        scoring='Exact structured answer or justified abstention; tuple includes key/value/currency/period/provenance and valid citation.',
        review_effort='Automated correction/citation proxies; actual human seconds pending.',timing_repetitions=repetitions)
    dump(out/'freeze.json',freeze);events.append(dict(stage='code_and_scoring_frozen',at=now()))
    seed=secrets.randbits(64);tasks,key=build_cases('holdout',seed)
    dump(out/'holdout_tasks.json',tasks);dump(out/'holdout_key.json',key)
    events.append(dict(stage='holdout_generated_after_freeze',at=now(),seed=seed,tasks=10,
        inputs_sha256=digest(out/'holdout_tasks.json'),key_sha256=digest(out/'holdout_key.json')))
    dump(out/'event_log.json',events)
    devtasks=json.loads((out/'development_tasks.json').read_text(encoding='utf-8'))
    devkey=json.loads((out/'development_key.json').read_text(encoding='utf-8'))
    # Gold is held by this orchestrator, never passed into run_tasks or an arm.
    rows=run_tasks(tasks,repetitions)
    dump(out/'holdout_outputs.json',rows)
    events.append(dict(stage='both_arms_outputs_saved_before_scoring',at=now(),outputs_sha256=digest(out/'holdout_outputs.json')))
    if fingerprints()!=hashes:raise RuntimeError('Frozen implementation changed during holdout; result is invalid.')
    graded,holdout=score(rows,key)
    devrows=json.loads((out/'development_outputs.json').read_text(encoding='utf-8'));devgraded,devsummary=score(devrows,devkey)
    a=holdout['current'];b=holdout['evidence_first'];f=freeze['decision_thresholds']
    gates=dict(correctness_gain=b['correctness']-a['correctness']>=f['min_correctness_gain'],
        unsupported_claims=b['unsupported_claims']<=a['unsupported_claims'],
        answerable_coverage=b['answerable_coverage']>=a['answerable_coverage']-f['max_answerable_coverage_drop'],
        excessive_abstentions=b['excessive_abstentions']<=a['excessive_abstentions'],zero_new_spending=True)
    summary=dict(scope='Structured deterministic intake/draft-review pilot; not a generative-model benchmark',
        development=devsummary,holdout=holdout,all_tasks=score(devrows+rows,devkey+key)[1],
        decision=dict(technical_gates=gates,human_review_gate='pending: actual review effort has not been measured',
            conclusion='Technical gates passed on this small challenge set; actual human review effort and real-world benefit remain unestablished.' if all(gates.values()) else 'At least one technical gate failed; do not claim the proposed workflow is an improvement.'),
        network_calls=0,new_spending=0,holdout_policy='Fresh instances of known authored families, generated after code freeze; now released and retired.')
    dump(out/'summary.json',summary);dump(out/'outputs.json',devrows+rows);dump(out/'scores.json',devgraded+graded)
    write_csv(out/'results.csv',devgraded+graded);write_task_cards(out/'20_tasks.md',devtasks+tasks,devkey+key)
    pack,mapping=make_review_pack(devtasks+tasks,devrows+rows)
    dump(out/'blind_review_pack.json',pack);dump(out/'review_map.json',mapping)
    (out/'blind_review.html').write_text(review_html(pack),encoding='utf-8')
    write_report(out,summary)
    events.append(dict(stage='scoring_complete_and_holdout_released',at=now(),code_hashes_unchanged=fingerprints()==hashes))
    dump(out/'event_log.json',events)
    print(json.dumps(summary,indent=2))


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--stage',choices=['dev','evaluate'],required=True)
    p.add_argument('--output',type=Path,required=True)
    p.add_argument('--timing-repetitions',type=int,default=25)
    a=p.parse_args();a.output.mkdir(parents=True,exist_ok=True)
    try:
        (development if a.stage=='dev' else evaluate)(a.output,a.timing_repetitions)
    except (ValueError,RuntimeError) as exc:p.exit(2,str(exc)+'\n')


if __name__=='__main__':main()
