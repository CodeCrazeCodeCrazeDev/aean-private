import sys
sys.path.insert(0, '.')
import torch
torch.set_num_threads(1)
torch.manual_seed(0)
from training.pipeline import load_any_checkpoint, tokenizer_from_meta
from training.evidence_sft import EOS_ID

model, meta = load_any_checkpoint('data/lm_baseline/stage0.pt')
tok = tokenizer_from_meta(meta)
model.eval()

prompt = "Please evaluate 5 + 3 using the calculator."
target = "```tool\n{\"name\": \"safe_calc\", \"args\": {\"expr\": \"5 + 3\"}}\n```"
ids = tok.encode(prompt) + tok.encode(target) + [EOS_ID]
t1 = torch.tensor([ids], dtype=torch.long)
# batch of 2 identical rows
t2 = torch.tensor([ids, ids], dtype=torch.long)

with torch.no_grad():
    l1 = model(t1[:, :-1])["logits"][0]
    l2 = model(t2[:, :-1])["logits"]

d01 = (l1 - l2[0]).abs().max().item()
d02 = (l1 - l2[1]).abs().max().item()
print(f'logit diff row0 vs solo: {d01:.3e} | row1 vs solo: {d02:.3e}')
# bisect: check router bias / qb config
cfg = model.cfg
print('moe_qb:', getattr(cfg, 'moe_qb', False), '| aux_free:', getattr(cfg, 'moe_aux_free', False))
# check first layer attention-only divergence: compare embedding-pass through block0
