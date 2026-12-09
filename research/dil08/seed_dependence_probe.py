"""Synthetic adversarial diagnostic of canonical_verdict.py inference.
Not an evaluation of AEAN's actual learned candidate. No promotion authority.
"""
import math, statistics, json
from pathlib import Path
# Reproduce pinned source's standard error, normal p and Holm helper.
def norm_p_two_sided(mean,se):
    if se is None or math.isnan(se) or se <= 0: return float('nan')
    return math.erfc(abs(mean)/se/math.sqrt(2))
def holm_adjust(pvals):
    n=len(pvals); order=sorted(range(n),key=lambda i:(math.isnan(pvals[i]),pvals[i])); adj=[float('nan')]*n; best=0.
    for rank,i in enumerate(order):
        if math.isnan(pvals[i]):break
        best=max(best,(n-rank)*pvals[i]);adj[i]=min(1.,best)
    return adj
# Six episodes per eval seed, valid survival differences in sixths.
# Four identical training seeds are deliberately perfectly correlated.
row=[0,1/6,2/6,3/6]
flat=row*4

def stats(x):
    m=statistics.mean(x);se=statistics.stdev(x)/math.sqrt(len(x));p=norm_p_two_sided(m,se)
    return dict(n=len(x),mean=m,se=se,p=p,holm16=holm_adjust([p]+[1.]*15)[0])
a,b=stats(flat),stats(row)
# Negative controls: duplicating train-seed results cannot add independent eval evidence.
assert a['holm16']<.05 and a['mean']>=.15 and b['holm16']>=.05
out={'synthetic_eval_seed_deltas':row,'training_seed_rows':4,'flat_cell_inference':a,'eval_seed_cluster_diagnostic':b,'flat_win':True,'cluster_diagnostic_win':False,'scope':'synthetic counterexample, not actual historical verdict or replacement qualified test'}
Path(__file__).with_name('seed_dependence_result.json').write_text(json.dumps(out,indent=2)+'\n')
print(json.dumps(out,indent=2))
