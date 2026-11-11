"""Synthetic data-use reviews; none are real owner consent or teacher validation."""
import json
import hashlib
from pathlib import Path
import pytest
from test_corpus_gate import fixture,write_review
from training.structured_gate import load_reviewed_records,recheck_review


def record(ident='one',purpose='advisor'):
    r=dict(id=ident,venture_id='fixture',status='active',training_use_allowed=True,
           consent_status='public_licensed',observed_at='2026-01-01T00:00:00+00:00',
           valid_until='2099-01-01T00:00:00+00:00',basis='simulated',source='SYNTHETIC TEST ONLY')
    if purpose=='advisor':
        r.update(state=[0.]*19,report='Synthetic report',teacher_id='fixture-teacher',
                 independent_review=dict(reviewer='fixture-checker',verdict='supported',source='SYNTHETIC CHECK',
                     evidence_ids=['fictional-evidence'],reviewed_at=r['observed_at'],valid_until=r['valid_until']))
    else:
        r['episode']={'meta':{'source':'synthetic'},'steps':[
            dict(obs={'cash':100,'revenue':None},action=0,params=[.2]*4,reward=0),
            dict(obs={'cash':90,'revenue':None},action=0,params=[.2]*4,reward=0)]}
    return r


def reviewed_records(tmp_path,rows,purpose):
    path,data=fixture(tmp_path)
    source=tmp_path/'train.txt';source.write_text('\n'.join(json.dumps(r,ensure_ascii=False) for r in rows),encoding='utf-8')
    data['purposes']=[purpose];data['files'][0]['sha256']=hashlib.sha256(source.read_bytes()).hexdigest()
    write_review(path,data)
    return path,source


@pytest.mark.parametrize('purpose',['advisor','trajectory'])
def test_snapshot_admission_and_change_recheck(tmp_path,purpose):
    path,source=reviewed_records(tmp_path,[record(purpose=purpose)],purpose)
    rows,receipt=load_reviewed_records(path,purpose=purpose)
    assert len(rows)==1 and receipt['basis_counts']=={'simulated':1}
    source.write_text('changed')
    with pytest.raises(PermissionError):recheck_review(path,purpose=purpose,receipt=receipt)
    assert rows[0]['source']=='SYNTHETIC TEST ONLY'


@pytest.mark.parametrize('change',[{'venture_id':'other'},{'training_use_allowed':False},
    {'status':'withdrawn'},{'valid_until':'2020-01-01T00:00:00+00:00'}, {'consent_status':'revoked'}])
def test_record_level_rejection_even_if_file_review_claims_allowed(tmp_path,change):
    r=record();r.update(change);path,_=reviewed_records(tmp_path,[r],'advisor')
    with pytest.raises(PermissionError):load_reviewed_records(path,purpose='advisor')


@pytest.mark.parametrize('mode',['self','missing','expired','protected'])
def test_teacher_output_needs_independent_review_and_no_answer_contamination(tmp_path,mode):
    r=record()
    if mode=='self':r['independent_review']['reviewer']=r['teacher_id']
    elif mode=='missing':r.pop('independent_review')
    elif mode=='expired':r['independent_review']['valid_until']='2020-01-01T00:00:00+00:00'
    else:r['report']='Unseen protected evaluation text never belongs in the training material.'
    path,_=reviewed_records(tmp_path,[r],'advisor')
    with pytest.raises(PermissionError):load_reviewed_records(path,purpose='advisor')


def test_duplicate_targets_excluded_and_invalid_state_rejected(tmp_path):
    a=record();b=record('two');path,_=reviewed_records(tmp_path,[a,b],'advisor')
    rows,receipt=load_reviewed_records(path,purpose='advisor')
    assert len(rows)==1 and receipt['duplicate_record_ids']==['two']
    a['state']=[float('nan')]*19;reviewed_records(tmp_path,[a],'advisor')
    with pytest.raises(ValueError):load_reviewed_records(path,purpose='advisor')


def test_training_paths_block_before_model_access(tmp_path):
    from training.pipeline import stage3_advisor,stage4_refresh
    class Untouched:
        def to(self,*a,**k):raise AssertionError('rejected data touched model')
    with pytest.raises(PermissionError):stage3_advisor(Untouched(),pairs=[])
    with pytest.raises(PermissionError):stage4_refresh(Untouched(),'missing.jsonl',.5)
    path,_=reviewed_records(tmp_path,[record()],'advisor')
    with pytest.raises(PermissionError):stage3_advisor(Untouched(),pairs=[],corpus_manifest=path)


def test_trajectory_snapshot_preserves_unknown_masks(tmp_path):
    from training.wm_pretrain import pairs_from_episode_records
    path,_=reviewed_records(tmp_path,[record(purpose='trajectory')],'trajectory')
    rows,_=load_reviewed_records(path,purpose='trajectory')
    pairs=pairs_from_episode_records([r['content'] for r in rows])
    assert len(pairs)==1 and pairs[0][6][0] and not pairs[0][6][6]


def test_revocation_during_forward_blocks_first_optimizer_update(tmp_path,monkeypatch):
    import torch
    from types import SimpleNamespace
    from training.pipeline import stage3_advisor
    from aean.tokenizer import ByteBPE
    path,source=reviewed_records(tmp_path,[record()],'advisor')
    class TinyFixture(torch.nn.Module):
        def __init__(self):
            super().__init__();self.logits=torch.nn.Parameter(torch.zeros(260));self.cfg=SimpleNamespace(max_seq_len=64)
        def new_cache(self,*a):return {}
        def forward(self,ids,**kw):
            source.write_text('revoked during forward',encoding='utf-8')
            return {'logits':self.logits.expand(1,ids.shape[1],260)}
    def forbidden_step(*a,**k):raise AssertionError('optimizer updated after data changed')
    monkeypatch.setattr(torch.optim.AdamW,'step',forbidden_step)
    model=TinyFixture()
    with pytest.raises(PermissionError):stage3_advisor(model,tokenizer=ByteBPE(),corpus_manifest=path)
    assert torch.count_nonzero(model.logits).item()==0


@pytest.mark.parametrize('obs',[{'cash':[1,2]},{'customers':[1,None]}])
def test_bad_trajectory_shapes_rejected_before_conversion(tmp_path,obs):
    r=record(purpose='trajectory');r['episode']['steps'][0]['obs']=obs
    path,_=reviewed_records(tmp_path,[r],'trajectory')
    with pytest.raises(ValueError):load_reviewed_records(path,purpose='trajectory')
