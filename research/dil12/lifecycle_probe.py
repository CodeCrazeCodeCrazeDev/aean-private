"""DIL12: execute pinned v3 controller source with test doubles; token-only history adapter."""
from pathlib import Path
import sys, types, json, hashlib
import torch
from collections import deque

def extract(repo):
    src=(repo/"eval/baselines.py").read_text(encoding="utf-8")
    return src[src.index("def puct_guarded_v3("):src.index("\ndef env_oracle(")].rstrip()+"\n"

class EpisodeHistory:
    def __init__(self,k=4):
        if not isinstance(k,int) or k<1: raise ValueError("window")
        self.k=k;self.env=None;self.last=None;self.hist=deque(maxlen=k)
    def begin_episode(self,env):
        self.env=env;self.last=None;self.hist.clear()
    def encode(self,env,obs):
        if env is not self.env or self.env is None: raise ValueError("episode lifecycle missing")
        m=env.state.month
        if not isinstance(m,int) or m<0 or (self.last is None and m!=0) or (self.last is not None and m<=self.last): raise ValueError("month lifecycle")
        if obs.ndim==1: obs=obs.unsqueeze(0)
        if obs.shape!=(1,19) or obs.dtype!=torch.long: raise ValueError("shape/dtype")
        offsets=16*torch.arange(19,device=obs.device)
        if not torch.all((obs[0]>=offsets)&(obs[0]<offsets+16)): raise ValueError("token range")
        self.hist.append(obs[0].clone());self.last=m
        frames=list(self.hist)
        return torch.cat([frames[0]]*(self.k-len(frames))+frames).unsqueeze(0)

def main():
    s=extract(Path(__file__).resolve().parents[2])
    assert hashlib.sha256(s.encode()).hexdigest()=="0436b4579b5a6c0dc05e48f267f16670d5c5c59771c912bb30b91d3df76e2623"
    planner=types.ModuleType("aean.planner")
    planner.persist_step=lambda *a,**kw:None
    planner.puct_plan=lambda *a,**kw:types.SimpleNamespace(action_idx=10,params=[0.0]*4)
    sys.modules["aean"]=types.ModuleType("aean")
    sys.modules["aean.planner"]=planner
    ns={"torch":torch,"action_grid":lambda env:[(10,[0.0]*4)],"rules_policy":lambda env:(10,[0.0]*4)}
    exec(compile(s,"pinned_guard.py","exec"),ns)
    class Env:
        def __init__(self,b): self.b=b;self.state=types.SimpleNamespace(cash=2.,burn=.05,month=0)
        def obs_tokens(self): return torch.arange(19,dtype=torch.long).reshape(1,-1)*16+self.b
    class Recorder:
        def __init__(self): self.seqs=[]
        def __call__(self,x): self.seqs.append(x.clone());return {"uncertainty":torch.tensor(.1)}
    a,b=Env(1),Env(2);r=Recorder();p=ns["puct_guarded_v3"](r,None)
    p(a);a.b=3;a.state.month=1;p(a);p(b);b.b=4;b.state.month=1;p(b);b.b=5;b.state.month=0;p(b)
    original=[{"length":int(x.numel()),"frame_bins":x[0,::19].tolist()} for x in r.seqs]
    assert original[0]["length"]==19
    assert original[2]["frame_bins"]==[1,3,2]
    assert original[4]["frame_bins"]==[3,2,4,5]
    H=EpisodeHistory();a,b=Env(1),Env(2);checks={}
    def frame(x):return x[0,::19].tolist()
    def rejected(fn):
        try:fn();return False
        except ValueError:return True
    checks["missing_begin"]=rejected(lambda:H.encode(a,a.obs_tokens()))
    H.begin_episode(a);checks["initial_padding"]=frame(H.encode(a,a.obs_tokens()))==[1]*4
    a.state.month=1;a.b=3;checks["second_step"]=frame(H.encode(a,a.obs_tokens()))==[1,1,1,3]
    checks["new_env_without_begin"]=rejected(lambda:H.encode(b,b.obs_tokens()))
    H.begin_episode(b);checks["new_env_clean"]=frame(H.encode(b,b.obs_tokens()))==[2]*4
    b.state.month=1;b.b=4;H.encode(b,b.obs_tokens());b.state.month=0;b.b=5
    checks["same_env_reset_without_begin"]=rejected(lambda:H.encode(b,b.obs_tokens()))
    H.begin_episode(b);checks["same_env_explicit_reset"]=frame(H.encode(b,b.obs_tokens()))==[5]*4
    H.begin_episode(b);checks["bad_batch"]=rejected(lambda:H.encode(b,torch.zeros(2,19,dtype=torch.long)))
    checks["bad_dtype"]=rejected(lambda:H.encode(b,torch.zeros(1,19)))
    checks["bad_token_range"]=rejected(lambda:H.encode(b,torch.zeros(1,19,dtype=torch.long)))
    checks["invalid_does_not_mutate"]=frame(H.encode(b,b.obs_tokens()))==[5]*4
    assert all(checks.values())
    print(json.dumps({"original_sequences":original,"candidate_controls":checks,"torch":torch.__version__},indent=2))
if __name__=="__main__": main()
