"""Tests for belief/summary.py — the typed statistical belief layer.

Covers estimator correctness (persistence, EWMA, ridge delta), the
residual-CUSUM shift flag, staleness against an injected `today`,
provenance preservation, and the venture-ledger extraction path.
"""
import unittest
from datetime import date
from types import SimpleNamespace

from belief.summary import ALPHA, Obs, metric_stream, summarize
from scripts.sleep_cycle import stage_beliefs


def _series(field, values, start="2026-01-01", step_days=7,
            basis="observed"):
    from datetime import timedelta
    d0 = date.fromisoformat(start)
    return [Obs(field=field,
                observed_at=(d0 + timedelta(days=step_days * i))
                .isoformat(),
                value=v, basis=basis, source_id="s1", seq=i)
            for i, v in enumerate(values)]


class SummarizeTest(unittest.TestCase):

    def test_constant_series(self):
        t = summarize(_series("m", [0.5] * 6))
        s = t["m"]
        self.assertEqual(s.persist, 0.5)
        self.assertAlmostEqual(s.ewma, 0.5, places=5)
        self.assertAlmostEqual(s.delta_per_day, 0.0, places=6)
        self.assertEqual(s.residual_std, 0.0)
        self.assertFalse(s.shifted)
        self.assertEqual(s.n, 6)

    def test_linear_series_recovers_slope(self):
        # +0.01/day over weekly observations
        t = summarize(_series("m", [0.1 + 0.07 * i for i in range(10)]))
        self.assertAlmostEqual(t["m"].delta_per_day, 0.01, places=5)
        self.assertAlmostEqual(t["m"].persist, 0.73, places=5)

    def test_ewma_tracks_recent_level(self):
        # long plateau then a new plateau: ewma sits between, below last
        t = summarize(_series("m", [0.2] * 10 + [0.8] * 10))
        s = t["m"]
        self.assertGreater(s.ewma, 0.5)
        self.assertLess(s.ewma, s.persist)
        # alpha-weighted: after 10 steps at 0.8, residual is (1-a)^10
        self.assertAlmostEqual(s.ewma,
                               0.8 - 0.6 * (1 - ALPHA) ** 10, places=5)

    def test_step_shift_fires_cusum(self):
        t = summarize(_series("m", [0.2] * 8 + [0.9] * 6))
        self.assertTrue(t["m"].shifted)

    def test_alternating_noise_does_not_fire(self):
        vals = [0.5 + (0.05 if i % 2 else -0.05) for i in range(20)]
        t = summarize(_series("m", vals))
        self.assertFalse(t["m"].shifted)

    def test_single_observation(self):
        t = summarize(_series("m", [0.42]))
        s = t["m"]
        self.assertEqual(s.n, 1)
        self.assertEqual(s.persist, 0.42)
        self.assertEqual(s.delta_per_day, 0.0)
        self.assertEqual(s.residual_std, 0.0)
        self.assertFalse(s.shifted)

    def test_staleness_uses_injected_today(self):
        t = summarize(_series("m", [0.5], start="2026-01-01"),
                      today=date(2026, 3, 1))
        s = t["m"]
        self.assertEqual(s.stale_days, 59)
        self.assertTrue(s.stale)

    def test_no_today_means_no_staleness_claim(self):
        t = summarize(_series("m", [0.5]))
        self.assertIsNone(t["m"].stale_days)
        self.assertFalse(t["m"].stale)

    def test_bases_preserved_and_mixed(self):
        obs = (_series("m", [0.5, 0.5], basis="observed")
               + _series("m", [0.6], basis="simulated", start="2026-02-01"))
        t = summarize(obs)
        s = t["m"]
        self.assertEqual(s.basis, "mixed")
        self.assertEqual(s.bases, {"observed": 2, "simulated": 1})

    def test_simulated_only_stays_labeled(self):
        t = summarize(_series("m", [0.5, 0.6], basis="simulated"))
        self.assertEqual(t["m"].basis, "simulated")

    def test_out_of_order_observations_sorted_by_date(self):
        obs = _series("m", [0.9], start="2026-03-01")
        obs += _series("m", [0.1], start="2026-01-01", basis="observed")
        obs[1].seq, obs[0].seq = obs[0].seq, obs[1].seq  # ledger order flipped
        t = summarize(obs)
        self.assertEqual(t["m"].persist, 0.9)
        self.assertEqual(t["m"].last_observed_at, "2026-03-01")


class MetricStreamTest(unittest.TestCase):

    def _events(self):
        return [
            {"kind": "evidence", "id": "e1",
             "observed_at": "2026-01-05", "known_at": "2026-01-06",
             "fields": {"reply_rate": {"value": 0.2, "basis": "observed",
                                      "known_at": "2026-01-06",
                                      "source_id": "src-a"}}},
            {"kind": "result", "id": "r1", "metric": "reply_rate",
             "metric_value": 0.25, "observed_at": "2026-02-01",
             "source_id": "src-b", "basis": "reported_by_source"},
            {"kind": "outcomes", "id": "o1",
             "metrics": {"bookings": 3.0, "complaint": 0.0},
             "observed_at": "2026-02-10", "source_id": "src-c"},
            {"kind": "review", "id": "v1"},      # non-numeric: skipped
        ]

    def test_extracts_all_numeric_sources(self):
        stream = metric_stream(self._events())
        by = {}
        for o in stream:
            by.setdefault(o.field, []).append(o)
        self.assertEqual([o.value for o in by["reply_rate"]],
                         [0.2, 0.25])
        self.assertEqual(by["reply_rate"][0].observed_at, "2026-01-05")
        self.assertEqual(by["reply_rate"][1].basis,
                         "reported_by_source")
        self.assertEqual(by["bookings"][0].value, 3.0)
        self.assertIn("complaint", by)

    def test_non_numeric_evidence_field_raises(self):
        events = [{"kind": "evidence", "id": "e1",
                   "observed_at": "2026-01-05",
                   "fields": {"note": {"value": "hi", "basis": "observed",
                                       "known_at": "2026-01-06",
                                       "source_id": "src-a"}}}]
        with self.assertRaises(ValueError):
            metric_stream(events)

    def test_metric_names_skips_payload_fields(self):
        events = [{"kind": "evidence", "id": "e1",
                   "observed_at": "2026-01-05",
                   "fields": {
                       "text": {"value": "loved it", "basis": "observed",
                                "known_at": "2026-01-05",
                                "source_id": "src-a"},
                       "reply_rate": {"value": 0.2, "basis": "observed",
                                      "known_at": "2026-01-05",
                                      "source_id": "src-a"}}}]
        stream = metric_stream(events, {"reply_rate"})
        self.assertEqual([o.value for o in stream], [0.2])
        # declared metric carrying a non-numeric value still raises
        events[0]["fields"]["reply_rate"]["value"] = "oops"
        with self.assertRaises(ValueError):
            metric_stream(events, {"reply_rate"})


class SleepStageTest(unittest.TestCase):

    def test_stage_beliefs_read_only_summary(self):
        ws = SimpleNamespace(events=[
            {"kind": "evidence", "id": "e1",
             "observed_at": "2026-01-05", "known_at": "2026-01-06",
             "fields": {"reply_rate": {"value": 0.2, "basis": "observed",
                                      "known_at": "2026-01-06",
                                      "source_id": "src-a"}}},
            {"kind": "result", "id": "r1", "metric": "reply_rate",
             "metric_value": 0.25, "observed_at": "2026-02-01",
             "source_id": "src-b"},
        ])
        out = stage_beliefs(ws, date(2026, 4, 1))
        s = out["fields"]["reply_rate"]
        self.assertEqual(s["n"], 2)
        self.assertEqual(s["persist"], 0.25)
        self.assertEqual(s["sources"], 2)
        self.assertEqual(out["shifted"], [])
        self.assertIn("reply_rate", out["stale"])

    def test_stage_beliefs_skips_non_numeric_payload_fields(self):
        # Coded reply ledgers legitimately mix numeric metrics with
        # string payload (author refs, 'unclear' codings, supersedes);
        # the strict metric_stream default would raise, the stage must
        # skip and report the payload names instead of crashing.
        ws = SimpleNamespace(events=[
            {"kind": "evidence", "id": "e1",
             "observed_at": "2026-01-05", "known_at": "2026-01-06",
             "fields": {"reply_rate": {"value": 0.2, "basis": "observed",
                                      "known_at": "2026-01-06",
                                      "source_id": "src-a"},
                        "text": {"value": "loved it", "basis": "observed",
                                 "known_at": "2026-01-06",
                                 "source_id": "src-a"},
                        "problem_confirmed": {"value": "unclear",
                                              "basis": "inferred",
                                              "known_at": "2026-01-06",
                                              "source_id": "src-a"}}},
        ])
        out = stage_beliefs(ws, date(2026, 4, 1))
        self.assertEqual(out["fields"]["reply_rate"]["n"], 1)
        self.assertEqual(out["non_numeric_fields_skipped"],
                         ["problem_confirmed", "text"])

    def test_stage_beliefs_skips_without_workspace(self):
        self.assertIn("skipped", stage_beliefs(None, None))


if __name__ == "__main__":
    unittest.main()
