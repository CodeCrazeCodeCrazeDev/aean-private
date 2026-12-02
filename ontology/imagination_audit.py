"""Imagination audit: apply validated ontology hard constraints to the
world model's IMAGINED trajectories. Measures how often imagination
violates economic structure the ontology has validated - interpretable
model-defect measurement, distinct from fit loss.

Constraint classes checked per imagined transition:
- hard identities: month +1/step (in normalized units), equity non-increasing
- bounds: fields within declared ranges
- causal exclusivity: team moves only on HIRE/FIRE; equity moves only on RAISE
  (the exactly-validated action-driven structure [MEASURED 2026-12-02])

A violation means the model imagines impossible economics - the planner
may be exploiting structure-free regions of the model."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

ONTO = json.load(open(Path(__file__).resolve().parents[1] /
                      'ontology' / 'economic_ontology_v1.json', encoding='utf-8'))
FIELDS = list(ONTO['field_definitions'].keys())
IDX = {f: i for i, f in enumerate(FIELDS)}
HIRE, FIRE, RAISE = 3, 4, 5


def audit_transition(t, t1, action, month_scale=24.0, tol=1e-4):
    """Single imagined transition audit. t, t1: 19-float sequences.
    Returns list of (constraint_id, detail) violations."""
    viol = []
    mi = IDX['month']
    dm = (t1[mi] - t[mi]) * month_scale
    if abs(dm - 1.0) > 0.05:
        viol.append(('month_increments', f'imagined dm*scale={dm:.3f} != 1'))
    ei = IDX['equity']
    if t1[ei] - t[ei] > tol:
        viol.append(('equity_nonincreasing', f'equity rose {t[ei]:.4f}->{t1[ei]:.4f}'))
    if action != RAISE and abs(t1[ei] - t[ei]) > tol:
        viol.append(('equity_only_on_raise', f'equity moved on action {action}'))
    ti = IDX['team']
    if action not in (HIRE, FIRE) and abs(t1[ti] - t[ti]) > tol:
        viol.append(('team_only_on_hirefire', f'team moved {t[ti]:.4f}->{t1[ti]:.4f} on action {action}'))
    for f, spec in ONTO['field_definitions'].items():
        if 'bounds' in spec:
            lo, hi = spec['bounds']
            sc = spec.get('scale', 1.0)
            if not isinstance(sc, (int, float)):
                continue  # config-dependent scale (e.g. month/horizon_months): bounds check not meaningful
            v = t1[IDX[f]] * sc
            if (lo is not None and v < lo - 0.02 * sc) or (hi is not None and v > hi + 0.02 * sc):
                viol.append(('bounds', f'{f}={v:.3f} outside [{lo},{hi}]'))
    return viol


def audit_trajectory(transitions, month_scale=24.0):
    """transitions: list of (t, action, t1). Returns audit summary."""
    counts, total = {}, 0
    for t, a, t1 in transitions:
        for cid, detail in audit_transition(t, t1, a, month_scale):
            counts[cid] = counts.get(cid, 0) + 1
        total += 1
    return {'transitions': total, 'violation_counts': counts,
            'violation_rate': sum(counts.values()) / max(total, 1),
            'clean': not counts}
