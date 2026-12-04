# Frozen candidate identity

| Item | Identity |
|---|---|
| Integration candidate | `25fe0304d11a083c833aa4526170c2c552a1afb7` |
| Git tree | `96830e66766e4b7754fe6b1cd89801d87df7b3aa` |
| Independently reviewed original source | `3378d54f5fe0bea7300877697b5904ede6d1fe23` |
| Original review | `bf0780c3b9f989b4a2bb40dd7fa0c8243738834b` |
| Runtime requirements SHA-256 | `cdd90ab847c03c2ee3a9f9db0083b959389f18871464467f22454a606ba6c27f` |

Fetched the integration branch and verified that GitHub advertised the requested candidate. Used a clean detached worktree. Preserved the original independent review unchanged and verified all 32 original evidence hashes. The final review branch extends that evidence branch.

Compared the implementation test revision `e54e87a` and manifest source `a44e37d` with the exact frozen candidate. The former differs only in `release/remediation_register_v1.json`. The latter differs in that register, the manifest and the draft acceptance assessment. No executable source or requirement changed across those three revisions. The executable identity is therefore identifiable. The manifest's stale document pin and absence of a complete artifact-bound final attestation remain separate defects.

Verification ran in a fresh Python 3.11.15 venv on CPU Linux with Torch, MKL and OpenBLAS thread limits of one. Five logical CPUs were visible and the host cgroup memory limit was 32 GiB. The new venv occupied about 1001 MiB. This Linux environment does not independently qualify the 8 GB Windows target. [Identity, platform and dependencies](evidence/identity_and_behavior.json) · [Install log](evidence/install.log)
