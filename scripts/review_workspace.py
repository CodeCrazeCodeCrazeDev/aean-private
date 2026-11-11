"""Ask one typed question of a VentureWorkspace's real audit log.

Loads the hash-chained workspace, converts evidence/result/correction
events into review sources and runs evidence_first_workflow. Real claims
come back with their citations; anything the log cannot establish
returns an abstention with a reason. No network, no model, no writes.

    PYTHONPATH=. python scripts/review_workspace.py \
        --workspace data/ventures/reply-time.jsonl \
        --field responsiveness_mention_rate

    PYTHONPATH=. python scripts/review_workspace.py \
        --workspace data/ventures/reply-time.jsonl --list
"""
import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from aean.memory import VentureWorkspace
from ops.evidence_review import evidence_first_workflow
from ops.workspace_review import workspace_sources, workspace_task


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--workspace', type=Path, required=True,
                   help='path to a VentureWorkspace .jsonl audit log')
    p.add_argument('--field', help='typed field/metric name to review')
    p.add_argument('--question', default='What does the record establish?')
    p.add_argument('--as-of', default=None, help='ISO decision date')
    p.add_argument('--list', action='store_true',
                   help='list the typed facts the log can ground')
    a = p.parse_args()

    first = json.loads(a.workspace.open(encoding='utf-8').readline())
    ws = VentureWorkspace(str(a.workspace),
                          venture_id=first['venture_id'])
    sources = workspace_sources(ws)

    if a.list or not a.field:
        print(json.dumps(dict(
            venture=ws.venture_id, sources=len(sources),
            facts=sorted({name for s in sources
                          for name in s['facts']}),
            superseded=sorted({old for s in sources
                               for old in s.get('supersedes', [])})),
            indent=2))
        if not a.field:
            return 0

    task = workspace_task(ws, a.field, a.question, as_of=a.as_of)
    print(json.dumps(evidence_first_workflow(task), indent=2))
    return 0


if __name__ == '__main__':
    sys.exit(main())
