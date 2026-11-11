"""Synthetic files and declared fixture reviews only. No training is performed."""
import hashlib
import importlib.util
import json
from pathlib import Path

import pytest

from training.corpus_gate import load_reviewed_corpus,protected_text_fingerprints,digest,SCHEMA


def fixture(tmp_path):
    text='A synthetic training text about repairing equipment in a small workshop.'
    f=tmp_path/'train.txt';f.write_text(text,encoding='utf-8')
    data=dict(schema=SCHEMA,venture_id='fixture',purposes=['language','tokenizer'],
              protected_evaluation=protected_text_fingerprints(['Unseen protected evaluation text never belongs in the training material.']),
              files=[dict(id='one',path='train.txt',sha256=hashlib.sha256(f.read_bytes()).hexdigest(),
                          source='authored unit fixture',license='synthetic fixture only',transformations=[],
                          retrieved_at='2026-01-01T00:00:00+00:00',valid_until='2099-01-01T00:00:00+00:00',
                          venture_id='fixture',training_use_allowed=True,consent_status='public_licensed',status='active')])
    path=tmp_path/'review.json'
    return path,data


def write_review(path,data):
    # Test attestation only: never emitted as a review of real customer data.
    data={k:v for k,v in data.items() if k!='review'}
    data['review']=dict(by='operator',approved=True,source='TEST FIXTURE ONLY',
                        reviewed_at='2026-01-01T00:00:00+00:00',valid_until='2099-01-01T00:00:00+00:00',
                        payload_sha256=digest(data))
    path.write_text(json.dumps(data),encoding='utf-8')
    return data


def module(name):
    path=Path(__file__).resolve().parents[1]/'scripts'/f'{name}.py'
    spec=importlib.util.spec_from_file_location(name,path)
    mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)
    return mod


def test_admitted_snapshot_has_receipt_but_no_training_authority(tmp_path):
    path,data=fixture(tmp_path);write_review(path,data)
    texts,r=load_reviewed_corpus(path,purpose='language')
    assert texts==[(tmp_path/'train.txt').read_text()]
    assert r['source_files'][0]['sha256']==data['files'][0]['sha256']
    assert not r['training_authorized'] and 'text' not in r


@pytest.mark.parametrize('change',[
    {'venture_id':'other'}, {'training_use_allowed':False}, {'consent_status':'withdrawn'},
    {'status':'deleted'}, {'valid_until':'2020-01-01T00:00:00+00:00'}, {'license':''},
    {'retrieved_at':'2026-01-01'}, {'path':'../outside.txt'},
])
def test_invalid_current_metadata_blocks_admission(tmp_path,change):
    path,data=fixture(tmp_path);data['files'][0].update(change);write_review(path,data)
    with pytest.raises((PermissionError,ValueError)):load_reviewed_corpus(path,purpose='language')


def test_source_change_missing_file_and_unreviewed_manifest_block(tmp_path):
    path,data=fixture(tmp_path);data=write_review(path,data)
    (tmp_path/'train.txt').write_text('changed after review')
    with pytest.raises(PermissionError,match='source changed'):load_reviewed_corpus(path,purpose='language')
    data['files'][0]['path']='missing.txt';path.write_text(json.dumps(data))
    with pytest.raises(PermissionError,match='does not match'):load_reviewed_corpus(path,purpose='language')
    with pytest.raises(PermissionError):load_reviewed_corpus(None,purpose='language')


def test_protected_answers_and_phrases_block_without_reading_answer_files(tmp_path):
    path,data=fixture(tmp_path)
    text='Prefix. Unseen protected evaluation text never belongs in the training material. Suffix.'
    p=tmp_path/'train.txt';p.write_text(text)
    data['files'][0]['sha256']=hashlib.sha256(p.read_bytes()).hexdigest();write_review(path,data)
    with pytest.raises(PermissionError,match='protected_evaluation_overlap'):load_reviewed_corpus(path,purpose='language')


def test_duplicates_do_not_dominate_and_foreign_path_cannot_be_selected(tmp_path):
    path,data=fixture(tmp_path);raw=(tmp_path/'train.txt').read_bytes()
    (tmp_path/'duplicate.txt').write_bytes(raw)
    data['files'].append(dict(data['files'][0],id='two',path='duplicate.txt'));write_review(path,data)
    texts,r=load_reviewed_corpus(path,purpose='tokenizer')
    assert len(texts)==1 and r['duplicate_ids']==['two']
    with pytest.raises(PermissionError):load_reviewed_corpus(path,purpose='language',only_path=tmp_path/'foreign.txt')


def test_all_text_collectors_require_review_and_exclude_venture_globs(tmp_path):
    path,data=fixture(tmp_path);write_review(path,data)
    secret=tmp_path/'data'/'ventures';secret.mkdir(parents=True);(secret/'private.md').write_text('DO NOT TRAIN ON THIS')
    for script in ('train_tokenizer','train_text_lm'):
        mod=module(script)
        with pytest.raises(PermissionError):mod.build_corpus(str(tmp_path))
        result=mod.build_corpus(str(tmp_path),str(path))
        texts=result[0] if script=='train_tokenizer' else result
        assert all('DO NOT TRAIN' not in t for t in texts)
    mod=module('train_lm_baseline');out=tmp_path/'export.txt'
    with pytest.raises(PermissionError):mod.build_corpus(str(tmp_path),out)
    assert not out.exists()
    assert mod.build_corpus(str(tmp_path),out,str(path))==1


def test_stage0_rejects_external_text_before_touching_model(tmp_path):
    from training.pipeline import stage0_language
    class Untouched:
        def to(self,*a,**k):raise AssertionError('invalid data reached model mutation')
    with pytest.raises(PermissionError):stage0_language(Untouched(),corpus_path=str(tmp_path/'missing.txt'))
    path,data=fixture(tmp_path);write_review(path,data)
    (tmp_path/'train.txt').write_text('changed')
    with pytest.raises(PermissionError):stage0_language(Untouched(),corpus_manifest=path)


def test_expired_or_wrong_purpose_review_is_not_usable(tmp_path):
    path,data=fixture(tmp_path);data=write_review(path,data)
    data['review']['valid_until']='2020-01-01T00:00:00+00:00';path.write_text(json.dumps(data))
    with pytest.raises(PermissionError):load_reviewed_corpus(path,purpose='language')
    data['purposes']=['tokenizer'];write_review(path,data)
    with pytest.raises(PermissionError):load_reviewed_corpus(path,purpose='language')


def test_stage0_zero_steps_attaches_admission_without_optimizer_or_fake_loss(tmp_path):
    from training.pipeline import stage0_language
    from aean.tokenizer import ByteBPE
    from types import SimpleNamespace
    path,data=fixture(tmp_path);write_review(path,data)
    class Model:
        cfg=SimpleNamespace(vocab_size=1024,max_seq_len=64)
        def to(self,*args):return self
        def train(self):return self
        def parameters(self):raise AssertionError('zero-step validation must not build an optimizer')
    r=stage0_language(Model(),corpus_manifest=path,tokenizer=ByteBPE(),steps=0)
    assert r['steps']==0 and r['lm_loss_final'] is None
    assert r['data_admission']['source_files'][0]['id']=='one'


def test_language_cli_preserves_vocab_option_and_forwards_review(tmp_path,monkeypatch):
    import sys
    import training.pipeline as pipeline
    from types import SimpleNamespace
    path,data=fixture(tmp_path);write_review(path,data);calls=[]
    def no_training(stage,**kwargs):
        calls.append(kwargs)
        return SimpleNamespace(stage=stage,name='fixture',metrics={'steps':0},checkpoint='not-created')
    monkeypatch.setattr(pipeline,'run_stage',no_training)
    monkeypatch.setattr(sys,'argv',['train_lm_baseline.py','--corpus-review',str(path),'--vocab-size','1024'])
    module('train_lm_baseline').main()
    assert calls[0]['cfg'].vocab_size==1024 and calls[0]['corpus_manifest']==str(path)
