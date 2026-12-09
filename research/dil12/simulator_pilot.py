"""Fresh paired diagnostic on pinned v3 checkpoint. No training or production writes."""
from pathlib import Path
import hashlib, json, math, sys, time
import torch
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from aean.ranker import make_ranker
from belief import PersistTransition
from env.economy import EconomyEnv, EconomyConfig
import eval.baselines as base
from lifecycle_probe import extract

def main():
    torch.set_num_threads(1)
    ckpath=ROOT/"data/ranker_v3.pt"
    data=ckpath.read_bytes()
    blob=hashlib.sha1(("blob "+str(len(data))+"\0").encode()+data).hexdigest()
    if blob!="eb3170215d0a880039c2d3f3f88db8c48f7e1b29": raise ValueError("checkpoint identity")
    ck=torch.load(ckpath,map_location="cpu",weights_only=True)
    rk=make_ranker("gru")
    sd=ck["ranker_state"]; expected=rk.state_dict()
    if set(sd)!=set(expected): raise ValueError("tensor keys")
    for k,t in sd.items():
        if not isinstance(t,torch.Tensor) or t.shape!=expected[k].shape or t.dtype!=expected[k].dtype or not torch.isfinite(t).all(): raise ValueError("invalid tensor "+k)
    rk.load_state_dict(sd,strict=True);rk.eval()
    lo=float(ck["unc_lo"]);hi=float(ck["unc_hi"]);window=int(ck["window"])
    if window!=4 or not (0<=lo<hi and math.isfinite(hi)): raise ValueError("metadata")
    source=extract(ROOT)
    if hashlib.sha256(source.encode()).hexdigest()!="0436b4579b5a6c0dc05e48f267f16670d5c5c59771c912bb30b91d3df76e2623": raise ValueError("source identity")
    old="        seq = torch.cat(list(hist)).unsqueeze(0)     # (1, k*19) flat"
    new="        frames = list(hist)\n        seq = torch.cat([frames[0]] * (window-len(frames)) + frames).unsqueeze(0)"
    if source.count(old)!=1: raise ValueError("patch anchor")
    ns=dict(vars(base));exec(compile(source.replace(old,new),"isolated_pad_variant","exec"),ns)
    padded=ns["puct_guarded_v3"]
    transition=PersistTransition()
    kwargs=dict(n_sims=16,depth=2,unc_lo=lo,unc_hi=hi,window=window)
    shared=base.puct_guarded_v3(rk,transition,**kwargs)
    regimes=[("in_distribution",{}),("shifted_tom",{"tom_competitors":2}),("shifted_citizens",{"citizen_population":64}),("shifted_both",{"tom_competitors":2,"citizen_population":64})]
    rows=[]
    for j,(name,regime) in enumerate(regimes):
        seed=1212001+1000*j
        axes=base.draw_axes(4,seed)
        for i,ax in enumerate(axes):
            for arm,policy in [("rules",base.rules_policy),("original_shared",shared),("reset_only",base.puct_guarded_v3(rk,transition,**kwargs)),("reset_pad",padded(rk,transition,**kwargs))]:
                env=EconomyEnv(EconomyConfig(seed=seed+i,horizon_months=24,**regime))
                t=time.perf_counter()
                out=base.run_episode(env,ax,policy,24)
                row=dict(regime=name,world=i,seed=seed+i,arm=arm,survival=int(not out.died),death=out.death,total_reward=out.total_reward,months=out.months,valuation=out.final_valuation,min_cash=min([v["obs"]["cash"] for v in env.trace] or [env.cfg.starting_cash]),decision_ms=out.decision_seconds*1000,wall_s=time.perf_counter()-t)
                rows.append(row);print(json.dumps(row,allow_nan=False),flush=True)
    print(json.dumps({"protocol":"dil12-history-pilot-v1","rows":rows},allow_nan=False),flush=True)
if __name__=="__main__":main()
