"""Bridge: VentureWorkspace audit events -> evidence-review sources.

Only evidence, result, outcomes and correction events become review
sources. Proposals, reviews and artifacts are the decision under review,
not evidence — a draft prediction or an approved plan can never ground a
claim about the world.

Mapping, preserving the workspace's own labels:

- evidence  -> one source; its typed `fields` become facts with the
               field's own basis as epistemic (reported_by_source ->
               'reported'; simulated/counterfactual fields stay labeled
               and are excluded from grounding downstream).
- result / outcomes -> facts keyed by the proposal's metric name.
- correction -> a source carrying `supersedes=[evidence_id]`. A
               replacement_claim is free text, not a typed fact, so a
               correction that replaces nothing typed leaves the question
               honestly unanswered.
- stale/withdrawn: the workspace has no delete; corrections supersede
               instead of rewriting, and known_at/as_of gating handles
               recency.
"""
from aean.memory import VentureWorkspace

_FIELD_EPISTEMIC = {'reported_by_source': 'reported',
                    'operator_input': 'reported'}


def _epistemic(basis: str) -> str:
    return _FIELD_EPISTEMIC.get(basis, basis)


def _fact(key, value, basis, **extra):
    return dict(key=key, value=value, currency=None, period=None,
                epistemic=_epistemic(basis), **extra)


def workspace_sources(ws: VentureWorkspace) -> list:
    """VentureWorkspace events -> sources for evidence_first_workflow."""
    sources = []
    for ev in ws.events:
        kind = ev.get('kind')
        if kind == 'evidence':
            sources.append(dict(
                id=ev['id'], venture_id=ws.venture_id,
                known_at=ev.get('known_at') or ev['created_at'][:10],
                observed_at=ev.get('observed_at'),
                status='active',
                provenance=f"workspace:{ev['basis']}",
                text=ev['claim'],
                facts={name: _fact(name, f['value'], f['basis'],
                                   known_at=f.get('known_at'),
                                   source_id=f.get('source_id'))
                       for name, f in (ev.get('fields') or {}).items()}))
        elif kind in ('result', 'outcomes'):
            metrics = (ev.get('metrics')
                       or {ev['metric']: ev['metric_value']})
            sources.append(dict(
                id=ev['id'], venture_id=ws.venture_id,
                known_at=ev.get('known_at') or ev['created_at'][:10],
                observed_at=ev.get('observed_at'),
                status='active', provenance='owner_report',
                text=f"recorded outcome for proposal "
                     f"{ev['proposal_id']}: {metrics}",
                facts={m: _fact(m, v, 'reported_by_source')
                       for m, v in metrics.items()}))
        elif kind == 'correction':
            sources.append(dict(
                id=ev['id'], venture_id=ws.venture_id,
                known_at=ev['created_at'][:10],
                status='active', provenance='operator_report',
                text=f"correction ({ev['corrected_by']}): {ev['reason']}",
                facts={}, supersedes=[ev['evidence_id']]))
    return sources


def workspace_task(ws: VentureWorkspace, field: str, question: str,
                   as_of: str | None = None) -> dict:
    """One decision question against the venture's real audit log."""
    import datetime
    return dict(
        id=f"{ws.venture_id}-{field}", synthetic=False,
        family='workspace_review', operation='draft_review',
        business=ws.business_type,
        context=dict(venture_id=ws.venture_id,
                     as_of=as_of or datetime.date.today().isoformat(),
                     explicit_currency=None),
        request=dict(field=field, question=question),
        sources=workspace_sources(ws))
