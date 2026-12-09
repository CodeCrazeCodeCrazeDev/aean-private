"""Research-only graph-preserving snapshot mechanism, tested on a minimal method harness.
NOT a drop-in EconomyEnv patch. Must audit all mutable fields, callers, trace semantics,
checkpoint-backed agents, caches, initial state, and serialization before integration.
"""
import copy
FIELDS=('state','spec','regime','segments','competitors','customers','pending',
        '_recv','_price_pending','marketing','rng','investor','trajectory',
        'population','_citizen_events','_shocked','_whale_loss')
def snapshot(env):
    return copy.deepcopy({k:getattr(env,k) for k in FIELDS})
def restore(env,snap):
    if set(snap)!=set(FIELDS): raise ValueError('snapshot schema')
    graph=copy.deepcopy(snap)
    for k,v in graph.items(): setattr(env,k,v)
# Preserves the original master convention of not managing trace here.
# Parallel branch includes trace and _competitor_pull; audit separately.
# No authority granted, no production integration.
