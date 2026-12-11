"""Read-only evidence checks shared by research and kernel execution.

Review proves neither source authenticity nor truth. These checks ensure that
the owned version being used is the version reviewed, with explicit provenance.
"""
import json
import hashlib
import math
import time


def report_content_hashes(op, claim, provenance, evidence, known_at):
    """Current canonical hashes plus legacy hashes for migrated rows."""
    evidence_variants = [evidence]
    if not evidence:
        evidence_variants.append(None)
    hashes = {
        op._hash(claim, provenance, variant, known_at)
        for variant in evidence_variants}
    hashes.update(
        op._legacy_hash(claim, provenance, variant, known_at)
        for variant in evidence_variants)
    return hashes


def artifact_content_hashes(op, content):
    return {op._hash(content), op._legacy_hash(content)}


def _require_transactional_research_read(op, venture_id, principal_id):
    """Authorize a read inside a caller-managed transaction.

    ``require_tenant_read`` appends its own audit event and commits. Stage
    transitions must not commit a read audit separately from the state
    transition they serve, so transactional callers use the authorization
    decision directly and let the transition's single audit event record
    the evidence reference.
    """
    if not op.db.in_transaction:
        raise RuntimeError('transactional evidence read requires an open transaction')
    if not op.tenant_access_decision(
            venture_id, principal_id, 'data:research:read', 0)['allowed']:
        raise PermissionError('research read denied')


def review_context(op, row, *, principal_id=None, audit_access=True):
    """Fingerprint the locally stored source versions and report metadata.

    This establishes what was reviewed, not that the source is authentic.
    No raw excerpts are duplicated into the verification log.
    """
    if audit_access:
        op.require_tenant_read(row['venture_id'], principal_id, 'research')
    else:
        _require_transactional_research_read(
            op, row['venture_id'], principal_id)
    artifacts = []
    for aid in json.loads(row['evidence']):
        artifact = op.db.execute('SELECT * FROM artifacts WHERE id=? AND venture_id=?',
                                 (aid, row['venture_id'])).fetchone()
        if not artifact:
            raise PermissionError('evidence artifact deleted or belongs to another venture')
        artifacts.append(dict(artifact))
    context = dict(venture_id=row['venture_id'], author=row['agent_id'],
                   confidence=row['confidence'], artifacts=artifacts)
    digest = hashlib.sha256(json.dumps(context, sort_keys=True, allow_nan=False).encode()).hexdigest()
    return digest, artifacts


def report_snapshot(op, report_id, venture_id, *, empirical_only=True,
                    principal_id=None, audit_access=True):
    if audit_access:
        op.require_tenant_read(venture_id, principal_id, 'research')
    else:
        _require_transactional_research_read(op, venture_id, principal_id)
    row = op.db.execute('SELECT * FROM reports WHERE id=? AND venture_id=?',
                        (report_id, venture_id)).fetchone()
    if not row or row['status'] not in ('verified', 'committed'):
        raise PermissionError('owned reviewed report required')
    if empirical_only and row['provenance'] not in ('observed', 'reported_by_source'):
        raise PermissionError('simulation and inference cannot establish observed evidence')
    evidence = json.loads(row['evidence'])
    hashes = report_content_hashes(
        op, row['claim'], row['provenance'], evidence, row['known_at'])
    if row['content_hash'] not in hashes:
        raise PermissionError('report content changed since review')
    review = op.db.execute('SELECT * FROM verifications WHERE report_id=? ORDER BY id DESC LIMIT 1',
                           (report_id,)).fetchone()
    if (not review or review['outcome'] != 'supported' or review['report_hash'] != row['content_hash']
            or review['verifier_id'] == row['agent_id'] or op.agent_role(review['verifier_id']) is None):
        raise PermissionError('current independent supported review required')
    context_hash, artifacts = review_context(
        op, row, principal_id=principal_id, audit_access=audit_access)
    if review['context_hash'] != context_hash:
        raise PermissionError('source version or report metadata changed; a fresh review is required')
    return dict(id=report_id, content_hash=row['content_hash'], provenance=row['provenance'],
                known_at=row['known_at'], artifact_ids=[a['id'] for a in artifacts], context_hash=context_hash)


def memory_snapshot(op, venture_id, ids, *, principal_id=None):
    """Freeze the full premise graph, excluding access counters and duplicate text."""
    op.require_tenant_read(venture_id, principal_id, 'research')
    if not ids:
        return []
    from .memory import MemorySystem
    memory = object.__new__(MemorySystem)
    memory.op, memory.vid = op, venture_id
    memory.principal_id = principal_id
    keys = ('id', 'venture_id', 'mclass', 'content', 'epistemic', 'confidence',
            'source', 'provenance', 'valid_from', 'valid_until', 'access_class')
    snapshots = []
    for mid in memory.require_current(ids):
        row = memory._owned_memory(mid)
        data = {key: row[key] for key in keys}
        data['premises'] = [dict(r) for r in op.db.execute(
            "SELECT dst,rel FROM memory_links WHERE src=? AND rel IN ('depends_on','derived_from','generalizes') ORDER BY dst,rel",
            (mid,))]
        snapshots.append(dict(id=mid, digest=hashlib.sha256(
            json.dumps(data, sort_keys=True, allow_nan=False).encode()).hexdigest()))
    return snapshots


def require_task_evidence(op, venture_id, binding, *, principal_id=None):
    op.require_tenant_read(venture_id, principal_id, 'research')
    expiry = binding.get('expires_at')
    if isinstance(expiry, bool) or not isinstance(expiry, (int,float)) or not math.isfinite(expiry) or expiry <= time.time():
        raise PermissionError('task evidence expired; refresh and review a new task')
    if binding.get('venture_id') != venture_id:
        raise PermissionError('evidence binding belongs to another venture')
    if binding.get('memory_snapshot') != memory_snapshot(
            op, venture_id, binding['memory_ids'],
            principal_id=principal_id):
        raise PermissionError('memory evidence or dependencies changed; review a new task')
    for frozen in binding['reports']:
        known = frozen.get('known_at')
        if isinstance(known,bool) or not isinstance(known,(int,float)) or not math.isfinite(known) or known > time.time():
            raise PermissionError('execution evidence requires an explicit nonfuture known-at time')
        if report_snapshot(
                op, frozen['id'], venture_id,
                principal_id=principal_id) != frozen:
            raise PermissionError('task evidence changed; reevaluate before execution')


def bind_task_evidence(op, task_id, venture_id, *, memory_ids=(),
                       report_ids=(), expires_at, principal_id=None):
    """Freeze dependencies without granting authority. Existing tasks are not migrated."""
    op.require_tenant_access(
        venture_id, principal_id, 'research:write', 1)
    for ids in (memory_ids, report_ids):
        if not isinstance(ids, (list,tuple)) or any(type(i) is not int or i <= 0 for i in ids):
            raise ValueError('evidence references must be positive integer IDs')
    if not memory_ids and not report_ids:
        raise ValueError('at least one evidence dependency is required')
    with op._tx('task_evidence_bound','task',task_id):
        op.db.execute('BEGIN IMMEDIATE')
        binding = dict(venture_id=venture_id, memory_ids=sorted(set(memory_ids)),
                       memory_snapshot=memory_snapshot(
                           op, venture_id, memory_ids,
                           principal_id=principal_id),
                       reports=[report_snapshot(
                           op, i, venture_id, principal_id=principal_id)
                           for i in sorted(set(report_ids))],
                       expires_at=expires_at)
        require_task_evidence(
            op, venture_id, binding, principal_id=principal_id)
        task = op.db.execute('SELECT * FROM tasks WHERE id=? AND venture_id=?', (task_id,venture_id)).fetchone()
        if not task or task['status'] not in ('queued','pending','running','claimed'):
            raise PermissionError('owned live task required')
        if op.db.execute('SELECT 1 FROM tool_receipts WHERE task_id=?', (task_id,)).fetchone():
            raise PermissionError('bind evidence before the first execution attempt')
        payload = json.loads(task['payload'])
        if 'evidence_binding' in payload:
            raise PermissionError('task evidence is frozen; create a new task after a change')
        payload['evidence_binding'] = binding
        op.db.execute('UPDATE tasks SET payload=? WHERE id=?', (json.dumps(payload,allow_nan=False),task_id))
    return binding
