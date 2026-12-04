"""Observe a normal synthetic run and replay without mutating its state."""
import json
import tempfile
from pathlib import Path
from scripts.ucr_lifecycle_qualification import _env, _spec

with tempfile.TemporaryDirectory() as folder:
    _, _, rt = _env(Path(folder))
    spec = _spec()
    out = rt.run(spec)
    repeated = rt.run(spec)
    stages = out["stages"]
    assert not stages["execute"].get("skipped")
    assert stages["observe_outcomes"]["realized"] == spec["measurement"]["value"]
    assert out["replay_valid"] and repeated["replay_valid"]
    review_id = stages["authorize"]["review_id"]
    review = next(e for e in rt._ws().events if e.get("id") == review_id)
    task_id = stages["authorize"]["task_id"]
    task = rt.op.db.execute("SELECT payload FROM tasks WHERE id=?", (task_id,)).fetchone()
    receipts = rt.op.db.execute(
        "SELECT status, request_hash FROM tool_receipts WHERE task_id=?", (task_id,)
    ).fetchall()
    assert len(receipts) == 1
    print(json.dumps({
        "selected": stages["evaluate"]["choice"]["action"],
        "candidate_sha256": stages["challenge"]["candidate_sha256"],
        "review_fields": sorted(review),
        "task_payload": json.loads(task["payload"]),
        "tool": stages["execute"]["tool"],
        "measurement": stages["observe_outcomes"]["realized"],
        "result_record": stages["observe_outcomes"],
        "replay_valid": repeated["replay_valid"],
        "effect_receipts_after_replay": [dict(row) for row in receipts],
    }, indent=2))
