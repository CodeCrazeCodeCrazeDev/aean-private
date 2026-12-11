import sys; sys.path.insert(0, '.')
import torch
torch.set_num_threads(1)
from training.pipeline import load_any_checkpoint, tokenizer_from_meta
from training.evidence_sft import EOS_ID

model, meta = load_any_checkpoint('data/lm_baseline/stage0.pt')
tok = tokenizer_from_meta(meta)
model.train()

prompt = "Please evaluate 5 + 3 using the calculator."
target = "```tool\n{\"name\": \"safe_calc\", \"args\": {\"expr\": \"5 + 3\"}}\n```"
ids = tok.encode(prompt) + tok.encode(target) + [EOS_ID]
t = torch.tensor([ids], dtype=torch.long)

# warmup
logits = model(t[:, :-1])["logits"]
loss = torch.nn.functional.cross_entropy(logits.reshape(-1, logits.shape[-1]), t[:, 1:].reshape(-1))
loss.backward()
model.zero_grad()

from torch.profiler import profile, ProfilerActivity
with profile(activities=[ProfilerActivity.CPU]) as prof:
    logits = model(t[:, :-1])["logits"]
    loss = torch.nn.functional.cross_entropy(logits.reshape(-1, logits.shape[-1]), t[:, 1:].reshape(-1))
    loss.backward()
print(prof.key_averages().table(sort_by="self_cpu_time_total", row_limit=18))
