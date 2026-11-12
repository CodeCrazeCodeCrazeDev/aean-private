"""Shared audit emit — registries optionally bound to an Operator
write every mutation into the kernel's hash-chained event log.

op=None (unbound registries) is a no-op, preserving the file-backed
standalone mode. entity_id accepts the registries' string ids —
sqlite stores them under INTEGER affinity without error and the
event hash covers them like any other row content.
"""


def emit(op, kind: str, entity: str, entity_id, by: str,
         **data) -> None:
    if op is None:
        return
    op._log_only(kind, entity, entity_id, by, **data)
