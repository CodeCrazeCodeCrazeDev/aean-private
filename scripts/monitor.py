"""Run one AgentOS monitor tick and print the alerts.

Nothing schedules the watchers inside the repo — this is the entry
point a cron/Task Scheduler job calls. Exits 1 when alerts exist so
a scheduler can notify, 0 when clean. Read-only; never acts.

    PYTHONPATH=. python scripts/monitor.py --db data/ops.db \
        --venture 1 --run-id monitor
"""
import argparse, json, sys

sys.path.insert(0, __import__('os').path.dirname(
    __import__('os').path.dirname(__import__('os').path.abspath(__file__))))

from ops.kernel import Operator
from ops.agentos import AgentOS


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('--db', default=':memory:')
    ap.add_argument('--venture', type=int, default=None)
    ap.add_argument('--run-id', default='monitor')
    ap.add_argument('--max-claim-age', type=float, default=86400.0)
    a = ap.parse_args(argv)
    op = Operator(a.db)
    try:
        aos = AgentOS(op, a.venture)
        rep = aos.monitor_tick(a.run_id,
                               max_claim_age=a.max_claim_age)
        print(json.dumps(rep, indent=2, default=str))
        return 1 if rep['alerts'] else 0
    finally:
        op.db.close()


if __name__ == '__main__':
    raise SystemExit(main())
