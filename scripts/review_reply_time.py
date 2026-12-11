"""Run the bounded reply-time evidence-review cases through both workflow arms.

Zero-spending and local-only: run_tasks blocks network calls; no model is
generated, trained or called. The evidence-first arm is the proposed wrapper;
the current arm is the unchanged parse_answer + reference-audit baseline.

Outputs land in --output: summary.json, results.csv, outputs.json,
scores.json, Report.md and operator_log_template.json. Operator work is a
separate, human-measured gate: pass --operator-log <file.json> with
{"preparation_seconds": ..., "review_seconds": ...,
"correction_seconds": ..., "corrections_made": ...} filled in by the person
who ran the review, and the values land in summary.json under
"operator_work". Without it those fields are null — runtime is not a proxy
for human effort.
"""
import argparse
import csv
import math
from datetime import datetime, timezone
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from eval.reply_time_cases import build_cases
from eval.workflow_pilot import run_tasks, score

OPERATOR_FIELDS = ('preparation_seconds', 'review_seconds',
                   'correction_seconds', 'corrections_made')


def _operator_log(path):
    if path is None:
        return {f: None for f in OPERATOR_FIELDS} | {
            'measured': False,
            'note': 'Human work not timed; runtime is not a proxy for it.'}
    data = json.loads(Path(path).read_text(encoding='utf-8'))
    out = {f: data.get(f) for f in OPERATOR_FIELDS}
    for k in ('preparation_seconds', 'review_seconds',
              'correction_seconds'):
        if out[k] is not None and (not isinstance(out[k], (int, float))
                or not math.isfinite(out[k])):
            raise ValueError(f'operator log {k} must be a finite '
                             'number or null')
    if (out['corrections_made'] is not None
            and not isinstance(out['corrections_made'], int)):
        raise ValueError('operator log corrections_made must be an int or null')
    out['measured'] = any(v is not None for v in out.values())
    out['note'] = 'Operator-reported seconds from a real review pass.'
    return out


def _write_csv(path, rows):
    keys = ['task_id', 'family', 'operation', 'arm', 'correct',
            'unsupported_claims', 'claim_count', 'necessary_abstention',
            'excessive_abstention', 'answerable', 'completion_ms',
            'timing_repetitions', 'reference_links_to_inspect',
            'required_corrections_proxy', 'human_review_seconds',
            'new_spending']
    with path.open('w', newline='', encoding='utf-8') as f:
        w = csv.DictWriter(f, fieldnames=keys, extrasaction='ignore')
        w.writeheader()
        w.writerows(rows)


def _write_report(out, summary, graded, gold):
    notes = {g['id']: g['rationale'] for g in gold}
    lines = ['# Reply-time evidence-review report', '',
        'Twelve synthetic cases for the `reply-time` venture check that a '
        'claim reaches a recommendation only with an in-scope, in-date, '
        'unsuperseded citation — otherwise the arm must abstain. Fictional '
        'records only; this is a mechanism check, not evidence of '
        'entrepreneurial ability.', '',
        '| Case | Family | Expected | Existing arm | Evidence-first |', '|---|---|---|---|---|']
    for r in [x for x in graded if x['arm'] == 'evidence_first']:
        cur = next(x for x in graded if x['arm'] == 'current'
                   and x['task_id'] == r['task_id'])
        expected = 'abstain' if not r['answerable'] else 'answer'
        lines.append(f"| {r['task_id']} | {r['family']} | {expected} | "
                     f"{'correct' if cur['correct'] else 'WRONG'} | "
                     f"{'correct' if r['correct'] else 'WRONG'} |")
        lines.append(f"| | _{notes[r['task_id']]}_ | | |")
    a, b = summary['current'], summary['evidence_first']
    lines += ['', '## Summary', '',
        '| Measure | Existing arm | Evidence-first |', '|---|---:|---:|',
        f"| Correct | {a['correct']}/{a['tasks']} | {b['correct']}/{b['tasks']} |",
        f"| Unsupported claims | {a['unsupported_claims']} | {b['unsupported_claims']} |",
        f"| Necessary abstentions | {a['necessary_abstentions']} | {b['necessary_abstentions']} |",
        f"| Excessive abstentions | {a['excessive_abstentions']} | {b['excessive_abstentions']} |",
        f"| Median completion (ms) | {a['median_completion_ms']:.4f} | {b['median_completion_ms']:.4f} |",
        f"| New spending | 0 | 0 |", '',
        '## Operator work (separate gate)', '']
    op = summary['operator_work']
    for f in OPERATOR_FIELDS:
        lines.append(f"- {f}: {'not measured' if op[f] is None else op[f]}")
    lines += ['', op['note'], '']
    (out / 'Report.md').write_text('\n'.join(lines), encoding='utf-8')


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--output', type=Path, required=True)
    p.add_argument('--timing-repetitions', type=int, default=3)
    p.add_argument('--operator-log', type=Path, default=None,
                   help='JSON with measured operator work fields; see '
                        'operator_log_template.json')
    a = p.parse_args()
    a.output.mkdir(parents=True, exist_ok=True)
    tasks, gold = build_cases()
    rows = run_tasks(tasks, a.timing_repetitions)
    graded, metrics = score(rows, gold)
    metrics['operator_work'] = _operator_log(a.operator_log)
    metrics['scope'] = ('Synthetic reply-time evidence-review cases; '
                        'no real customer data, network or model calls')
    metrics['run_at'] = datetime.now(timezone.utc).isoformat()

    def dump(name, data):
        (a.output / name).write_text(json.dumps(data, indent=2),
                                    encoding='utf-8')
    dump('summary.json', metrics)
    dump('outputs.json', rows)
    dump('scores.json', graded)
    _write_csv(a.output / 'results.csv', graded)
    _write_report(a.output, metrics, graded, gold)
    dump('operator_log_template.json',
         {f: None for f in OPERATOR_FIELDS} | {
             '_note': 'Fill in from a real review pass, then rerun with '
                      '--operator-log. Seconds are wall-clock time the '
                      'operator measured; corrections_made counts edits '
                      'the operator had to make to reach the final answer.'})
    ef = metrics['evidence_first']
    print(json.dumps(dict(correct=ef['correct'], tasks=ef['tasks'],
                          unsupported=ef['unsupported_claims'],
                          output=str(a.output)), indent=2))


if __name__ == '__main__':
    main()
