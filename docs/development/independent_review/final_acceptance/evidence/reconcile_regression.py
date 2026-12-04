"""Compare raw pytest summaries from the old and final qualification."""
import re
import sys
import json
from pathlib import Path

def issues(path):
    tail = Path(path).read_text().split("short test summary info")[-1]
    return {item: status for status, item in re.findall(r"^(FAILED|ERROR) (tests/[^ \n]+)", tail, re.M)}

old, new = map(issues, sys.argv[1:])
classify = {
    "test_ucr16_contract.py": "portable reporter repaired",
    "test_selection_pilot_protocol.py": "canonical content pin verified",
    "test_marketplace_brain_failure_drill.py": "re-pinned receipt validates and replays",
    "test_manifest_reproducibility.py": "new mandatory manifest hash failure",
    "test_batched_sft.py": "research numerical assertion",
    "test_core_components.py": "research ranker output assertion",
    "test_looptf_cache.py": "research cache parity assertion",
    "test_indexer_gate.py": "research cache parity assertion",
    "test_forgetting_regression.py": "missing research checkpoint",
    "test_nanbeige_backbone.py": "missing research snapshot or tokenizer",
    "test_typed_s1_falsification.py": "missing frozen research result",
    "test_local_model_battery.py": "missing research corpus documents",
    "test_aean.py": "missing EDGAR corpus",
    "test_aean_eb.py": "missing benchmark artifacts / reference validation",
    "test_ai_research_strategy.py": "research strategy references missing artifact",
    "test_business_strategy.py": "economic receipt pin mismatch",
    "test_economic_model.py": "missing frozen economic model or receipt",
    "test_goal_directives.py": "historical directive artifact missing",
    "test_master_mandate_completion.py": "historical contract or evidence unresolved",
}
assert len(old) == 37 and len(new) == 34
assert all(Path(n.split("::")[0]).name in classify for n in set(old) | set(new))
print(json.dumps([
    {"test": n, "original": old.get(n), "candidate": new.get(n),
     "disposition": classify[Path(n.split("::")[0]).name]}
    for n in sorted(set(old) | set(new))
], indent=2))
