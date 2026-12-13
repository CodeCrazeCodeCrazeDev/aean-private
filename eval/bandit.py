"""Conservative contextual bandit controls for synthetic decision evaluation.

These are deliberately simple model-free challengers: no transition model,
no search, no sequence model and no external evidence. The main arm learns a
separate linear action-value model online from the simulator's reward while
retaining a fixed conservative logit bias toward the observable rules policy.
Safety masks are part of the predeclared algorithm, not post-hoc repairs.
"""
import random

import numpy as np

from env.trace import action_grid
from eval.baselines import rules_policy
from eval.track import citizen_shifted

SPENDY = {1, 2, 3, 6}


def bandit_features(env) -> np.ndarray:
    """Observable continuous features plus runway and bias."""
    x = env.obs_features()[0].detach().cpu().numpy().astype(float)
    s = env.state
    runway = s.cash / max(s.burn, 1e-3)
    return np.concatenate([x, [min(1.0, runway / 24.0), 1.0]])


class ConservativeLinearBandit:
    """Episodic-online linear softmax bandit with rules prior.

    Fixed hyperparameters (predeclared before evidence): learning rate 0.10,
    baseline rate 0.20, rules logit bias +2.0, advantage clip +/-1.0 and
    weight decay 1e-4. State persists across episodes inside one evaluation
    cell but is freshly initialized for each cell by the harness.
    """

    def __init__(self, seed=0, citizen_gate=True, lr=0.10,
                 baseline_lr=0.20, rules_bias=2.0, weight_decay=1e-4):
        self.rng = random.Random(seed)
        self.citizen_gate = citizen_gate
        self.lr = lr
        self.baseline_lr = baseline_lr
        self.rules_bias = rules_bias
        self.weight_decay = weight_decay
        self.grid = action_grid(None)
        self.n_actions = len(self.grid)
        self.n_features = 21
        self.w = np.zeros((self.n_actions, self.n_features), dtype=float)
        self.reward_baseline = 0.0
        self.last = None
        self.fired_last = False
        self.fires = []
        self.counts = {"bandit": 0, "rules_fallback": 0, "safety_masked": 0,
                       "citizen_fallback": 0}
        self.action_counts = {int(a): 0 for a, _ in self.grid}

    def _rules_grid_index(self, env):
        ra, rp = rules_policy(env)
        best, bd = 0, 1e9
        for i, (a, p) in enumerate(self.grid):
            d = (a != ra) + sum(abs((p + [0.0] * 4)[j] - (rp + [0.0] * 4)[j])
                                for j in range(4))
            if d < bd:
                best, bd = i, d
        return best

    def _allowed(self, env):
        s = env.state
        runway = s.cash / max(s.burn, 1e-3)
        allowed = []
        for i, (a, p) in enumerate(self.grid):
            ok = True
            if runway < 6 and a not in (5, 10):
                ok = False
            elif runway < 12 and a in SPENDY and p[0] > 0.1:
                ok = False
                self.counts["safety_masked"] += 1
            if ok:
                allowed.append(i)
        return allowed or [self.n_actions - 1]  # WAIT is the final candidate

    def __call__(self, env):
        x = bandit_features(env)
        rules_i = self._rules_grid_index(env)
        citizen = citizen_shifted(env.obs_tokens())
        self.fired_last = bool(self.citizen_gate and citizen)
        self.fires.append(self.fired_last)
        if self.fired_last:
            self.counts["citizen_fallback"] += 1
            ra, rp = rules_policy(env)
            self.action_counts[int(ra)] += 1
            # Deferred rules actions are not bandit actions and may lie
            # outside the fixed grid; do not use them as on-policy
            # bandit updates.
            self.last = None
            return ra, list(rp)
        else:
            allowed = self._allowed(env)
            z = self.w @ x
            z[rules_i] += self.rules_bias
            za = np.array([z[i] if i in allowed else -1e9
                           for i in range(self.n_actions)])
            za -= za.max()
            probs = np.exp(za) / np.exp(za).sum()
            u = self.rng.random()
            acc = 0.0
            chosen = allowed[-1]
            for i, pr in enumerate(probs):
                if pr <= 0:
                    continue
                acc += pr
                if u <= acc:
                    chosen = i
                    break
            self.counts["bandit"] += 1
        a, p = self.grid[chosen]
        self.action_counts[int(a)] += 1
        self.last = {"x": x, "chosen": chosen, "rules": rules_i,
                     "probs": probs.copy()}
        return a, list(p)

    def observe(self, reward, done=False, info=None):
        """Update the online action-value model after env.step."""
        if self.last is None:
            return
        x, chosen = self.last["x"], self.last["chosen"]
        adv_raw = reward - self.reward_baseline
        self.reward_baseline += self.baseline_lr * adv_raw
        adv = max(-1.0, min(1.0, adv_raw))
        # Use the exact behavior probabilities under the masked grid.
        # Recomputing an unmasked softmax here would make the update
        # off-policy and biased toward actions the safety mask excluded.
        probs = self.last["probs"]
        onehot = np.zeros(self.n_actions)
        onehot[chosen] = 1.0
        grad = np.outer(onehot - probs, x)
        self.w += self.lr * adv * grad - self.weight_decay * self.w
        if done:
            self.last = None

    def reset_log(self):
        self.fires = []

    def start_episode(self):
        self.last = None


def random_safe_policy(seed=0):
    """Uniform over the same safety-masked grid; no learning."""
    rng = random.Random(seed)
    probe = ConservativeLinearBandit(seed=seed, citizen_gate=False)
    def pick(env):
        allowed = probe._allowed(env)
        i = allowed[rng.randrange(len(allowed))]
        a, p = probe.grid[i]
        return a, list(p)
    return pick
