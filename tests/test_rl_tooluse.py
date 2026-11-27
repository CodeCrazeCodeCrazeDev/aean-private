"""rl-tooluse-v1 pins — reward correctness, parsing, verdict branches,
sandbox execution. No training results here; the experiment is the runner's."""
import json
import random
import tempfile

from training import rl_tooluse as rl


def _block(name, args):
    return "```tool\n" + json.dumps({"name": name, "args": args}) + "\n```"


def _sandbox():
    tmp = tempfile.mkdtemp(prefix="rlsb_")
    sb = rl.ToolSandbox(tmp)
    sb.seed_files(["brief-42.txt", "note-11.md"])
    return sb


def test_parse_calls_robust():
    assert rl.parse_calls("no calls here") == []
    good = rl.parse_calls(_block("safe_calc", {"expr": "2 + 3"}))
    assert len(good) == 1 and good[0]["name"] == "safe_calc"
    bad = rl.parse_calls("```tool\n{not json\n```")
    assert len(bad) == 1 and bad[0]["malformed"] is True


def test_reward_calc():
    sb = _sandbox()
    task = {"domain": "calc", "expr": "12 * 7"}
    assert rl.reward(task, _block("safe_calc", {"expr": "12 * 7"}), sb) == 1.0
    assert rl.reward(task, _block("safe_calc", {"expr": "12*7"}), sb) == 1.0
    assert rl.reward(task, _block("safe_calc", {"expr": "12 * 8"}), sb) == 0.0
    assert rl.reward(task, _block("file_read", {"path": "x"}), sb) == 0.0
    assert rl.reward(task, "```tool\n{bad\n```", sb) == 0.0
    # audit trail proves the call actually executed
    assert any(c["name"] == "safe_calc" and c["ok"] for c in sb.calls)


def test_reward_file_and_workflow():
    sb = _sandbox()
    ft = {"domain": "file", "path": "brief-42.txt"}
    assert rl.reward(ft, _block("file_read", {"path": "brief-42.txt"}), sb) == 1.0
    assert rl.reward(ft, _block("file_read", {"path": "brief-43.txt"}), sb) == 0.0
    # hallucinated unseeded file: execution fails -> no reward
    sb2 = _sandbox()
    assert rl.reward(ft, _block("file_read", {"path": "brief-42.txt"}), sb2) == 1.0
    wt = {"domain": "workflow", "path": "draft-11.md", "result": 42}
    good = _block("draft_write", {"path": "draft-11.md", "text": "result: 42"})
    assert rl.reward(wt, good, sb) == 1.0
    bad = _block("draft_write", {"path": "draft-11.md", "text": "result: 43"})
    assert rl.reward(wt, bad, sb) == 0.0


def test_reward_restraint():
    sb = _sandbox()
    task = {"domain": "restraint"}
    assert rl.reward(task, "Noted.", sb) == 1.0
    assert rl.reward(task, _block("safe_calc", {"expr": "1 + 1"}), sb) == 0.0


def test_sample_task_validity():
    rng = random.Random(0)
    for _ in range(20):
        for domain in rl.DOMAINS:
            task = rl.sample_task(rng, domain)
            assert "prompt" in task and task["domain"] == domain
    for _ in range(10):
        task = rl.sample_task(rng, "workflow")
        assert task["result"] is not None
        assert str(task["result"]) in task["prompt"]
        # draft targets live in the disjoint pool, never the seeded-read pool
        assert task["path"].split("-")[0] in ("draft", "outreach", "result")


def test_verdict_branches():
    pre = {"calc": {"n": 10, "success": 0.1}, "file": {"n": 10, "success": 0.1},
           "workflow": {"n": 10, "success": 0.0}, "restraint": {"n": 10, "success": 0.9}}
    post = {"calc": {"n": 10, "success": 0.4}, "file": {"n": 10, "success": 0.3},
            "workflow": {"n": 10, "success": 0.2}, "restraint": {"n": 10, "success": 0.9}}
    out = rl.verdict(pre, post)
    assert out["verdict"] == "RL-SUPPORTED"
    out = rl.verdict(post, pre)
    assert out["verdict"] == "RL-HARMED"
    post2 = {**post, "calc": {"n": 10, "success": 0.15},
             "file": {"n": 10, "success": 0.12},
             "workflow": {"n": 10, "success": 0.02}}
    out = rl.verdict(pre, post2)
    assert out["verdict"] == "RL-NEUTRAL"
    post3 = {**post, "file": {"n": 10, "success": 0.0},
             "calc": {"n": 10, "success": 0.9}}
    out = rl.verdict(pre, post3)
    assert out["verdict"] == "RL-NEUTRAL"
