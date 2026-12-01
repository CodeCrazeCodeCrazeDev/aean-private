# Forward, cache and integration graphs

Solid lines are instantiated paths exercised by source or smoke tests. Dashed lines show future experimental boundaries.

```mermaid
flowchart LR
  ids[Token IDs] --> emb[Embedding]
  econ[Numeric state B T F] --> typed[Value plus field and type embeddings]
  typed --> pool[Field attention pooling]
  pool --> stream[Appended economic tokens]
  emb --> stream
  stream --> k[Kimi hybrid blocks]
  k --> n[RMSNorm hidden sequence]
  n --> lm[LM logits]
  n --> last[Final decision representation]
  last --> heads[Belief action value regret uncertainty death reward and world heads]
  last --> typedh[ModelV1 typed decision head]
```

```mermaid
flowchart LR
  ids[Text or vision tokens] --> pre[Prelude]
  pre --> l1[Loop pass 1]
  l1 --> g1[Damp gate 1]
  g1 --> l2[Loop pass 2 over same weights]
  l2 --> g2[Damp gate 2]
  g2 --> c[Coda and norm]
  c --> lm[Language logits]
  l1 --> a[Bank A and causal shortlist]
  a --> l2
  l2 --> b[Fresh local Bank B]
  b --> l2
```

```mermaid
flowchart LR
  t0[KDA prefix state] --> t1[Update at sequence position t]
  t1 --> t2[State at t plus 1]
  conv[Causal convolution tail] --> t1
  mla[MLA latents and rotary keys] --> decode[Layer-specific decode]
  loop[Loop execution and layer] --> sparse[Separate KV and index history]
  r[Router] --> exp[Top-k latent experts]
  exp --> combine[Weighted output plus shared branch]
  train[Offline stage losses] --> grad[Backpropagation]
  grad --> weights[Candidate checkpoint]
  weights --> adv[Advisory inference]
  common[Versioned economic interface] -.-> pass[Proposed shared Kimi depth]
  pass -.-> p1[Pass 1 temporal state]
  pass -.-> p2[Pass 2 temporal state]
  pass -.-> readout[Existing decision heads]
```
