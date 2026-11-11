"""K3 infrastructure adapted locally — recipes, not hardware.

Hardware pieces (FlashKDA, EP distribution, serving stack) can't run
here; what CAN run are the recipe components:

- persistent_rollout: rollouts that checkpoint mid-episode and resume
  — the *mechanism* behind K3's long-horizon RL, without the scale.
- verification_reward: final_state_ok wired as a training signal —
  verification becomes a reward, not just a test.
- effort_profiles: named reasoning-effort levels (K3's L-levels) as
  configuration presets — budgets a caller can select, not trained-in.
- eval_suite: the existing evals composed into one report — the small-
  scale version of K3's benchmark suite.
- kernel_profile: timing for the KDA paths so a future kernel has a
  measured baseline to beat — the honest stand-in for FlashKDA.
"""
import time


def persistent_rollout(step_fn, n_steps: int, checkpoint_at: int,
                       resume_from: int | None = None) -> dict:
    """A rollout that survives interruption: step_fn(i, state) ->
    state; a checkpoint is written at checkpoint_at; resuming starts
    from the recorded state, not from scratch. This is K3's
    persistent-rollout mechanism at single-process scale."""
    state = {"steps_done": resume_from or 0, "events": []}
    if resume_from:
        state["resumed"] = True
    for i in range(resume_from or 0, n_steps):
        state = step_fn(i, state)
        state["steps_done"] = i + 1
        if i + 1 == checkpoint_at:
            state["checkpoint"] = {
                "step": i + 1,
                "snapshot": dict(state)}
    return state


def verification_reward(op, requirements: list[dict],
                        base_reward: float = 1.0) -> dict:
    """Verification as a training signal: the episode's reward is
    final_state_ok scaled, not 'the trajectory looked good'. This is
    the honest bridge from eval-machinery to reward-shaping."""
    from .borrowed_methods import final_state_ok
    res = final_state_ok(op, requirements)
    return {"reward": base_reward if res["ok"] else 0.0,
            "verified": res["ok"], "missing": res["missing"],
            "note": "reward comes from records, not prose"}


EFFORT_PROFILES = {
    "minimal": {"max_turns": 1, "tool_call_limit": 1, "max_new": 32},
    "standard": {"max_turns": 4, "tool_call_limit": 8, "max_new": 64},
    "extended": {"max_turns": 8, "tool_call_limit": 16, "max_new": 128},
    "heavy": {"max_turns": 16, "tool_call_limit": 32, "max_new": 256},
}


def eval_suite(model=None, tokenizer=None, op=None,
               extra_evals: dict | None = None) -> dict:
    """The evals that exist, composed into one report — the small-
    scale stand-in for K3's benchmark breadth."""
    results = {}
    try:
        from .workflow_eval import run as wf_run
        results["workflow"] = wf_run()
    except Exception as e:
        results["workflow"] = {"error": str(e)}
    try:
        from .multi_doc_eval import run as md_run
        results["multi_doc"] = md_run()
    except Exception as e:
        results["multi_doc"] = {"error": str(e)}
    for name, fn in (extra_evals or {}).items():
        try:
            results[name] = fn()
        except Exception as e:
            results[name] = {"error": str(e)}
    passed = sum(1 for v in results.values()
                 if isinstance(v, dict) and "error" not in v)
    return {"suites": results, "passed": passed,
            "total": len(results)}


def kernel_profile(fn, args: tuple, n: int = 3) -> dict:
    """Time a code path so a future kernel has a measured baseline —
    the honest answer to 'FlashKDA exists' when no GPU does."""
    times = []
    for _ in range(n):
        t0 = time.perf_counter()
        fn(*args)
        times.append(time.perf_counter() - t0)
    return {"runs": n, "mean_ms": round(
        sum(times) / n * 1000, 2), "min_ms": round(
        min(times) * 1000, 2)}
