# Branch reconciliation

The remote refs were refreshed on 2026-11-29. Master was `d59412b7f539b69845e685332a513acc19bbb973`. Feature was `91a115320864af0857b5e7578bfd7ec5ece8121a`. Review base was `1223cdc63cd8f7bb771b0c1a9f163d156df1f6f7`. The master and feature merge base remains `2a270f7066497fa639061367c53eb9c48b4c5ba1`. The two-sided count remains **20 master-only / 233 feature-only**.

The dedicated branch `codex/mdp-remediation` starts at the published review base. Integration commit `90d1562b674e8d03b9fe142583246a2996ab4ffb` selected the final master versions of the Constitution, governance CI and tests, read-only store bridge, supply-network experiment, and compatible lazy environment exports. It retains the feature decision spine, trace checkpoint, independent kernel, self-improvement code and Qwen retirement. The selected ecosystem result is byte-identical to master. Feature frozen evaluation directories stayed in place.

The first combined governance run reported two failures. The Constitution required explicit references in AGENTS and detected that the feature Megaplan guardrail file had diverged from master's protected hash. Reconciliation restored the master-pinned file without changing its hash or contract and explicitly carried the feature sequencing and later-stage requirements into AGENTS. The rerun passed **88 tests**. Constitution verify and diff check passed. Existing shared README and contract-index wording were kept in place while the new integration is indexed from the development reports.

The branches were reconciled by selected content, so Git ancestry still records the original divergence. No automatic merge, deploy, or protected ref update is part of this work.
