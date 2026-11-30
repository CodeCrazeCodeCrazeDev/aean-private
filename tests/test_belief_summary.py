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

    def test_structurally_malformed_rows_raise_bounded_value_errors(self):
        malformed = [
            ["not", "an", "event"],
            {"kind": "evidence", "id": "e1", "fields": []},
            {"kind": "evidence", "id": "e1",
             "observed_at": "2026-01-05",
             "fields": {"reply_rate": "bad"}},
            {"kind": "result", "id": "r1", "metric_value": 0.2,
             "observed_at": "2026-01-05"},
            {"kind": "outcomes", "id": "o1", "metrics": [],
             "observed_at": "2026-01-05"},
        ]
        for event in malformed:
            with self.assertRaises(ValueError):
                metric_stream([event])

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

    def test_stage_beliefs_reports_malformed_fields_without_crashing(self):
        ws = SimpleNamespace(events=[
            {"kind": "evidence", "id": "bad-fields", "fields": []},
            {"kind": "evidence", "id": "e1",
             "observed_at": "2026-01-05", "known_at": "2026-01-06",
             "fields": {"reply_rate": {"value": 0.2, "basis": "observed",
                                      "known_at": "2026-01-06",
                                      "source_id": "src-a"}}},
        ])
        out = stage_beliefs(ws, date(2026, 4, 1))
        self.assertEqual(out["malformed_field_events"], ["bad-fields"])
        self.assertEqual(out["fields"]["reply_rate"]["n"], 1)
        self.assertNotIn("error", out)

    def test_stage_beliefs_bounds_other_stream_errors(self):
        ws = SimpleNamespace(events=[
            {"kind": "result", "id": "r1", "metric": "reply_rate",
             "metric_value": 0.2},
        ])
        out = stage_beliefs(ws, date(2026, 4, 1))
        self.assertIn("metric stream failed", out["error"])
        self.assertEqual(out["fields"], {})

    def test_stage_beliefs_skips_without_workspace(self):
        self.assertIn("skipped", stage_beliefs(None, None))


if __name__ == "__main__":
    unittest.main()


class NonFiniteGuardTest(unittest.TestCase):
    """A NaN/inf observation is a corrupted measurement, not a value:
    it poisons EWMA/slope forever and copysign() in the CUSUM fires a
    FABRICATED shift flag. The stream layer must reject it on declared
    metrics, skip it in payload fields, and summarize() must drop
    direct-Obs NaNs rather than poison the estimators."""

    def _ev(self, fields, kind="evidence", metric="m"):
        if kind == "evidence":
            return {"kind": "evidence", "id": "e1",
                    "observed_at": "2026-01-01",
                    "fields": {n: {"value": v, "basis": "observed",
                                   "known_at": "2026-01-02",
                                   "source_id": "s"}
                               for n, v in fields.items()}}
        if kind == "result":
            return {"kind": "result", "id": "r1", "metric": metric,
                    "metric_value": fields,
                    "observed_at": "2026-01-01", "basis": "observed"}
        return {"kind": "outcomes", "id": "o1", "metrics": fields,
                "observed_at": "2026-01-01", "basis": "observed"}

    def test_nan_declared_metric_raises(self):
        for bad in (float("nan"), float("inf"), -float("inf"), True):
            with self.assertRaises(ValueError):
                metric_stream([self._ev({"m": bad})],
                              metric_names={"m"})

    def test_nan_strict_mode_raises(self):
        with self.assertRaises(ValueError):
            metric_stream([self._ev({"any_field": float("nan")})])

    def test_nan_payload_field_skipped(self):
        s = metric_stream(
            [self._ev({"note": float("nan"), "m": 1.0})],
            metric_names={"m"})
        self.assertEqual([o.field for o in s], ["m"])

    def test_nan_result_and_outcome_raise(self):
        with self.assertRaises(ValueError):
            metric_stream([self._ev(float("nan"), kind="result")])
        with self.assertRaises(ValueError):
            metric_stream([self._ev({"bookings": float("inf")},
                                    kind="outcomes")])

    def test_summarize_drops_nonfinite_obs(self):
        series = _series("m", [0.5] * 5)
        series.append(Obs(field="m", observed_at="2026-02-20",
                          value=float("nan"), basis="observed",
                          source_id="bad", seq=99))
        s = summarize(series)["m"]
        self.assertEqual(s.n, 5)
        self.assertAlmostEqual(s.persist, 0.5)
        self.assertFalse(s.shifted)

    def test_all_nonfinite_field_absent(self):
        s = summarize(_series("m", [float("nan"), float("inf")]))
        self.assertNotIn("m", s)

    def test_add_evidence_rejects_nonfinite_field_value(self):
        from aean.memory import VentureWorkspace
        import tempfile, os
        d = tempfile.mkdtemp()
        ws = VentureWorkspace(os.path.join(d, "v.jsonl"), "v",
                              business_type="svc")
        bad = {"value": float("nan"), "basis": "observed",
               "known_at": "2026-01-02", "source_id": "s"}
        with self.assertRaises(ValueError):
            ws.add_evidence("c", source_id="s",
                            observed_at="2026-01-01",
                            known_at="2026-01-02", basis="observed",
                            fields={"m": bad})

    def test_workspace_write_paths_reject_nonfinite(self):
        """record_outcomes/record_result/draft_experiment are the
        write boundary for preregistered metrics — a NaN there enters
        the hash chain and provisional_error/cost gates fail open."""
        from aean.memory import VentureWorkspace
        import tempfile, os
        d = tempfile.mkdtemp()
        ws = VentureWorkspace(os.path.join(d, "w.jsonl"), "w",
                              business_type="svc")
        ev = ws.add_evidence("e", source_id="s",
                             observed_at="2026-01-01",
                             known_at="2026-01-02", basis="observed")
        # draft_experiment: NaN cost_cap must not pass — spend gates
        # compare cost > cap, and NaN fails that open
        for bad_cost in (float("nan"), -1.0, "5"):
            with self.assertRaises((ValueError, TypeError)):
                ws.draft_experiment(
                    "h", "m", 0.5, bad_cost, "stop",
                    ["alt"], [ev["id"]],
                    what_would_change="x", failure_modes=["f"],
                    permissions_needed=[])
        # bool predicted_value is a flag, not a preregistration
        with self.assertRaises((ValueError, TypeError)):
            ws.draft_experiment(
                "h", "m", True, 0.0, "stop", ["alt"], [ev["id"]],
                what_would_change="x", failure_modes=["f"],
                permissions_needed=[])
        prop = ws.draft_experiment(
            "h", "m", 0.5, 0.0, "stop", ["alt"], [ev["id"]],
            what_would_change="x", failure_modes=["f"],
            permissions_needed=[])
        # review_experiment: NaN approved_budget must not record —
        # spend gates compare against it and NaN fails open
        for bad in (float("nan"), float("inf"), -1.0, "5"):
            with self.assertRaises((ValueError, TypeError)):
                ws.review_experiment(prop["id"], "op", True,
                                     approved_budget=bad)
        ws.review_experiment(prop["id"], "op", True,
                             approved_budget=0.0)
        # record_outcomes: NaN/inf/bool metrics rejected at write
        for bad in (float("nan"), float("inf"), True):
            with self.assertRaises(ValueError):
                ws.record_outcomes(
                    prop["id"], {"bookings": bad}, source_id="s",
                    observed_at="2026-01-03", known_at="2026-01-03")
        # record_result: bool metric_value is not a result
        with self.assertRaises(ValueError):
            ws.record_result(prop["id"], True, source_id="s",
                             observed_at="2026-01-03",
                             known_at="2026-01-03")
