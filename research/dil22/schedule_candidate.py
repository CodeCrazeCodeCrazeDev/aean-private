"""Research-only deterministic complete-coverage batch schedule; no authority."""
import random

def schedule(lengths, epoch, seed=0):
    n=lengths[0]
    if n<=0: raise ValueError("primary empty")
    batches=(n+63)//64
    perms=[]
    for k,m in enumerate(lengths):
        ids=list(range(m))
        random.Random(seed+1000003*epoch+1009*k).shuffle(ids)
        perms.append(ids)
    return [[perms[0][i*64:(i+1)*64], *[q[i*len(q)//batches:(i+1)*len(q)//batches] for q in perms[1:]]] for i in range(batches)]

# Integration must separately freeze loss normalizations, empty-stream handling,
# compute budgets and reward target semantics. This is not a production patch.
