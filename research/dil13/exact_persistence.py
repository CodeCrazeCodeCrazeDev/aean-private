"""Research-only exact planner for a fixed action grid and identity transition.
No real-world authority. Requires action-independent terminal status and constant
state, rewards and candidate set at every imagined step. Not a general planner.
"""
import math

def exact_persistence_scores(rewards, value, dead, depth=2, gamma=.95):
    r=[float(x) for x in rewards]; v=float(value)
    if not r or not all(math.isfinite(x) for x in r+[v]): raise ValueError('nonfinite or empty')
    if type(depth) is not int or depth<1 or not math.isfinite(gamma) or not 0<=gamma<=1: raise ValueError('invalid horizon/discount')
    if type(dead) is not bool: raise ValueError('terminal flag')
    if dead: tail=-gamma
    else: tail=sum(gamma**k*max(r) for k in range(1,depth))+gamma**depth*v
    scores=[x+tail for x in r]
    if not all(math.isfinite(x) for x in scores): raise ValueError('nonfinite scores')
    return {'selected':max(range(len(r)),key=r.__getitem__),'scores':scores,'basis':'simulated','authorizes_execution':False}

if __name__=='__main__':
    from itertools import product
    import random,json
    rng=random.Random(1213); checks=0
    for d in range(1,5):
        for dead in (False,True):
            for _ in range(30):
                r=[rng.uniform(-2,2) for _ in range(4)];v=rng.uniform(-2,2);g=rng.choice([0,.3,.95,1])
                z=exact_persistence_scores(r,v,dead,d,g)
                brute=[x-g for x in r] if dead else [max(sum(g**k*r[j] for k,j in enumerate((i,)+seq))+g**d*v for seq in product(range(4),repeat=d-1)) for i in range(4)]
                assert max(abs(a-b) for a,b in zip(z['scores'],brute))<1e-10
                assert abs(brute[z['selected']]-max(brute))<1e-10 and not z['authorizes_execution'];checks+=1
    assert exact_persistence_scores([0,0],0,False)['selected']==0
    for args in [([],0,False),([float('nan')],0,False),([0],float('inf'),False),([0],0,False,0),([0],0,False,2,1.1),([0],0,1)]:
        try:exact_persistence_scores(*args)
        except ValueError:checks+=1
        else:raise AssertionError('invalid input accepted')
    print(json.dumps({'brute_force_cases':240,'invalid_controls':6,'tie_control':True,'passed':checks+1}))
