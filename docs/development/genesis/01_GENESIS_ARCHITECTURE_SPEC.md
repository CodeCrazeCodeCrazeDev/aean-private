# GENESIS architecture

The implemented change sits in the existing advisory Decision Spine. It stages each scorer's output until iteration completes. Other scorers and deterministic arms remain available after a provider failure. Registration remains an in-process research interface behind the existing corpus gate. GENESIS adds no neural model provider, tools, runtime scheduler, or data store.

```mermaid
flowchart TD
  Input["Operator objective and venture evidence"] --> Context["Decision Spine context and verified ledger"]
  Context --> Rules["Founder Tick, dated evidence and statistical beliefs"]
  Context --> Gate["Existing corpus gate"]
  Gate --> Scorer["Optional registered advisory scorer"]
  Scorer --> Staging["Stage complete scorer output"]
  Staging --> Report["Advisory report"]
  Rules --> Report
  Report --> Executive["Optional scoped Executive review"]
  Executive -. operator-mediated .-> Approval["Approvals and independent kernel"]
  Approval -. separate path .-> Receipt["Execution receipt"]
  Receipt -. separate read-only trace .-> Outcome["Venture outcome and attribution"]
  Outcome -. offline .-> Learning["Consolidation and experimental training"]
```

The six responsibilities differ in readiness. Recurrent neural reasoning exists only in the separate Loop model. Economic world modelling and entrepreneurial interaction have simulation and advisory implementations respectively. Continual optimization has offline stages. Recursive improvement has capability records and isolated experiments. Independent governance has existing kernel entry points. No end-to-end GENESIS lifecycle trace has been verified.
