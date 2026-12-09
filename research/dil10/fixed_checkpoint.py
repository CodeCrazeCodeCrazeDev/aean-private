"""DIL11 frozen checkpoint planning; exact paired iid world probabilities."""
from pathlib import Path
import json, numpy as np
from scipy.stats import binom
ALPHA=.05/16
res=[]
for n in (32,64,128,256,512,1024):
    # Rejection and effect thresholds calculated conditional on discordant count m.
    m=np.arange(n+1)[:,None]; w=np.arange(n+1)[None,:]
    valid=w<=m
    p=np.minimum(1,2*binom.cdf(np.minimum(w,m-w),m,.5))
    reject=valid & (p<=ALPHA)
    positive=(2*w-m)>0
    effect_gate=(2*w-m)/n>=.15
    for d in (.2,.4,.6,.8):
        marginal=binom.pmf(m,n,d)
        for delta in (0,.2):
            prob=marginal*binom.pmf(w,m,(1+delta/d)/2)
            assert abs(prob.sum()-1)<1e-10
            res.append(dict(n=n,discordance=d,delta=delta,reject=float(prob[reject].sum()),positive_detection=float(prob[reject & positive].sum()),effect_gate=float(prob[reject & effect_gate].sum())))
summary={}
for n in (32,64,128,256,512,1024):
    null=[r for r in res if r['n']==n and r['delta']==0]; alt=[r for r in res if r['n']==n and r['delta']>0]
    a=max(x['reject'] for x in null);b=min(x['positive_detection'] for x in alt);c=min(x['effect_gate'] for x in alt)
    summary[n]=dict(max_null=a,min_power=b,min_effect_gate=c,passes=bool(a<=ALPHA and c>=.8))
result=dict(alpha=ALPHA,summary=summary,results=res)
Path(__file__).with_name('fixed_checkpoint_result.json').write_text(json.dumps(result,indent=2))
print(json.dumps(summary,indent=2))
