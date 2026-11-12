"""Real local subprocess termination; synthetic effects and money only."""
import json
import os
from pathlib import Path
import subprocess
import sys
import time

import pytest

from ops.kernel import Operator, PermissionDenied
from eval.borrowed_methods import final_state_ok


CHILD = r'''
import os, sys, json, types, importlib.util
from pathlib import Path
# Load ops/kernel.py standalone: `from ops.kernel import ...` would run
# ops/__init__.py's ~30 eager module imports (torch chain) and blow the
# subprocess budget on a loaded machine. A stub package keeps kernel's
# lazy relative imports resolvable without paying that cost.
_pkg = types.ModuleType('ops'); _pkg.__path__ = ['ops']
sys.modules.setdefault('ops', _pkg)
_spec = importlib.util.spec_from_file_location('ops.kernel', 'ops/kernel.py')
_km = importlib.util.module_from_spec(_spec)
sys.modules['ops.kernel'] = _km
_spec.loader.exec_module(_km)
Operator = _km.Operator
root=Path(sys.argv[1]); mode=sys.argv[2]
op=Operator(str(root/'kernel.db'))
vid=op.create_venture('fictional-restart')
tid=op.spawn_task(vid,'local',budget_cap=5)
op.grant(vid,'tool:local',1,'operator')
(root/'ids.json').write_text(json.dumps([vid,tid]))
def action(args):
    # Durable effect stands in for a remote provider, but is a local file only.
    with (root/'effects.log').open('a') as f:
        f.write('one\n'); f.flush(); os.fsync(f.fileno())
    if mode=='during': os._exit(23)
    return {'cost':2,'done':True}
op.execute_tool(tid,vid,'worker','local',{},action,est_cost=3,idempotency_key='same')
os._exit(24)
'''


@pytest.mark.parametrize('mode',['during','after'])
def test_actual_process_death_does_not_replay_effect_or_release_unknown_cost(tmp_path,mode):
    result=subprocess.run([sys.executable,'-c',CHILD,str(tmp_path),mode],
                          cwd=Path(__file__).resolve().parents[1],timeout=120,capture_output=True,text=True)
    assert result.returncode==(23 if mode=='during' else 24),result.stderr
    vid,tid=json.loads((tmp_path/'ids.json').read_text())
    op=Operator(str(tmp_path/'kernel.db'))
    try:
        receipt=op.db.execute('SELECT * FROM tool_receipts').fetchone()
        invoked=[]
        call=lambda:op.execute_tool(tid,vid,'worker','local',{},lambda _:invoked.append(1) or {'cost':2},
                                   est_cost=3,idempotency_key='same')
        if mode=='during':
            assert receipt['status']=='running'
            with pytest.raises(PermissionDenied): call()
            assert op.reconcile_receipts(0,now=time.time()+1)==[receipt['id']]
            assert op.reconcile_receipts(0,now=time.time()+2)==[]
            assert op.db.execute('SELECT budget_reserved FROM tasks WHERE id=?',(tid,)).fetchone()[0]==3
            with pytest.raises(PermissionDenied): call()
            op.reconcile_tool_receipt(receipt['id'],vid,actual_cost=2,source='fictional provider log')
            assert op.db.execute('SELECT budget_reserved FROM tasks WHERE id=?',(tid,)).fetchone()[0]==0
            with pytest.raises(PermissionDenied): call()
        else:
            assert call()=={'cost':2,'done':True}
        assert not invoked
        assert (tmp_path/'effects.log').read_text()=='one\n'
        assert op.db.execute('SELECT cost_incurred FROM tasks WHERE id=?',(tid,)).fetchone()[0]==2
        assert op.db.execute('SELECT COUNT(*) FROM tool_receipts').fetchone()[0]==1
        assert op.verify_event_chain()['ok']
    finally:op.db.close()


def test_final_outcome_requires_scope_and_resists_cross_venture_and_sql():
    op=Operator(':memory:')
    a=op.create_venture('a'); b=op.create_venture('b')
    tid=op.spawn_task(b,'foreign')
    requirement=[{'table':'tasks','id':tid,'status':'queued'}]
    assert not final_state_ok(op,requirement)['ok']
    assert not final_state_ok(op,requirement,venture_id=a)['ok']
    assert final_state_ok(op,requirement,venture_id=b)['ok']
    for bad in ([{'table':'tasks; DROP TABLE tasks','id':tid}],
                [{'table':'tasks','id':tid,'venture_id':b}],
                [{'table':'events','kind':'whatever'}], [{'table':'tasks'}]):
        assert not final_state_ok(op,bad,venture_id=a)['ok']
    op.db.close()


def test_late_completion_after_reconciliation_cannot_charge_twice():
    op=Operator(':memory:');vid=op.create_venture('fictional');tid=op.spawn_task(vid,'local',budget_cap=5)
    op.grant(vid,'tool:local',1,'operator')
    def delayed(_):
        rid=op.reconcile_receipts(0,now=time.time()+1)[0]
        op.reconcile_tool_receipt(rid,vid,actual_cost=2,source='fixture provider log')
        return {'cost':2}
    with pytest.raises(PermissionDenied,match='already reconciled'):
        op.execute_tool(tid,vid,'worker','local',{},delayed,est_cost=3,idempotency_key='late')
    assert op.db.execute('SELECT cost_incurred FROM tasks').fetchone()[0]==2
    assert op.db.execute('SELECT budget_reserved FROM tasks').fetchone()[0]==0
    assert op.verify_event_chain()['ok']
    op.db.close()
