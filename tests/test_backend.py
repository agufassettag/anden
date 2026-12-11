import json
import tempfile
import threading
import unittest
from collections import deque
from datetime import date, timedelta
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import ProxyHandler, Request, build_opener

from anden.model import Ridge, features
from anden.replay import (
    DAY, TEST_START, Observation, Prediction, Replay, interval_radius,
    read_observations, summarize,
)
from anden.server import ROOT, make_server


class DataAndModelTests(unittest.TestCase):
    def test_only_observation_date_and_total_are_input(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "day.csv"
            path.write_text("dteday,cnt,weathersit,casual\n2011-01-01,3,?,INVALID\n")
            self.assertEqual(read_observations(path), [Observation(date(2011, 1, 1), 3)])

    def test_csv_rejects_invalid_observations(self):
        samples = (
            ("date,count\n", "columnas"),
            ("dteday,cnt\n2011-01-01,-1\n", "fila 2"),
            ("dteday,cnt\n2011-02-29,10\n", "fila 2"),
            ("dteday,cnt\n2011-01-02,2.3\n", "fila 2"),
        )
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "day.csv"
            for content, message in samples:
                with self.subTest(content=content):
                    path.write_text(content)
                    with self.assertRaisesRegex(ValueError, message):
                        read_observations(path)

    def test_features_ignore_current_and_future_counts(self):
        counts = list(range(31))
        day = date(2012, 4, 1)
        row = features(day, counts, 28)
        self.assertEqual(row[:5], (27, 21, 24, 13.5, 10.5))
        self.assertEqual(row, features(day, counts[:28] + [10**8, 0, 0], 28))

    def test_ridge_handles_constant_features_and_is_reproducible(self):
        rows = [(0, i) for i in range(100)]
        targets = [10 * i + 20 for i in range(100)]
        model = Ridge.fit(rows, targets)
        self.assertEqual(model, Ridge.fit(rows, targets))
        self.assertEqual(model.predict((0, 50)), 519)
        self.assertEqual(model.predict((0, -1000)), 0)
        self.assertEqual(Ridge.fit([(1,), (1,)], [3, 3]).predict((1,)), 3)

    def test_radius_uses_ceiling_finite_sample_rank(self):
        self.assertEqual(interval_radius(deque(range(1, 11))), 9)

    def test_metrics_weight_by_volume_and_ignore_unobserved(self):
        def record(point, actual, baseline):
            return Prediction(date(2012, 4, 1), point, 0, 10, baseline, actual,
                              date(2012, 3, 31), 90)
        result = summarize([record(0, 2, 1), record(14, 18, 9), record(8, None, 0)])
        self.assertEqual(result, dict(count=2, mae=3, baseline_mae=5, wape=.30,
                                      baseline_wape=.50, coverage=.50, mean_width=10))
        self.assertIsNone(summarize([record(1, 0, 2)])["wape"])


class ReplayTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = read_observations(ROOT / "data" / "day.csv")
        cls.replay = Replay(cls.data)

    def test_series_rejects_gaps_and_duplicates(self):
        for second in (self.data[0], self.data[2]):
            with self.subTest(day=second.day):
                with self.assertRaisesRegex(ValueError, "huecos ni duplicados"):
                    Replay([self.data[0], second])

    def test_forecast_at_refit_date_matches_training_with_future_removed(self):
        cutoff = date(2012, 10, 6)
        past = [r for r in self.data if r.day <= cutoff]
        expected = Replay(past).forecast(cutoff, 2500)
        retrospective = self.replay.forecast(cutoff, 2500)
        self.assertEqual(expected["trained_through"], cutoff.isoformat())
        for key in ("point", "lower", "upper", "baseline", "trained_through",
                    "calibration_count", "date", "history"):
            self.assertEqual(expected[key], retrospective[key], key)
        self.assertIsNone(expected["actual"])
        self.assertIsNotNone(retrospective["actual"])

    def test_each_cutoff_precedes_target_and_has_correct_baseline(self):
        lookup = {r.day: r.count for r in self.data}
        for p in self.replay.predictions.values():
            self.assertLess(p.trained_through, p.day)
            self.assertEqual(p.baseline, lookup[p.day - timedelta(days=7)])
            self.assertEqual(p.calibration_count, 90)
            self.assertLessEqual(0, p.lower)
            self.assertLessEqual(p.lower, p.point)
            self.assertLessEqual(p.point, p.upper)

    def test_historical_scenario_and_unknown_next_day(self):
        cutoff = date(2012, 10, 28)
        high = self.replay.forecast(cutoff, 5000)
        low = self.replay.forecast(cutoff, 0)
        self.assertEqual(high["actual"], 22)
        self.assertEqual(high["decision"]["unused"], 4978)
        self.assertEqual(low["decision"]["shortage"], 22)
        self.assertEqual(low["point"], high["point"])
        self.assertEqual(low["history"][-1]["date"], cutoff.isoformat())
        last = self.replay.forecast(self.replay.last)
        self.assertIsNone(last["actual"])
        self.assertIsNone(last["decision"]["shortage"])
        self.assertIsNone(last["decision"]["unused"])

    def test_all_observed_test_days_contribute_once(self):
        report = self.replay.evaluation
        self.assertEqual((self.replay.last - TEST_START + DAY).days, 275)
        self.assertEqual(report["metrics"]["count"], 275)
        self.assertEqual(len(report["monthly"]), 9)
        self.assertEqual(sum(m["count"] for m in report["monthly"]), 275)
        self.assertAlmostEqual(report["metrics"]["coverage"], 220 / 275)
        self.assertAlmostEqual(report["metrics"]["mae"], 214549 / 275)


class HTTPTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = make_server(Replay(read_observations(ROOT / "data" / "day.csv")), 0)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.address = f"http://127.0.0.1:{cls.server.server_port}"
        cls.client = build_opener(ProxyHandler({}))

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.thread.join(timeout=5)
        cls.server.server_close()

    def get(self, path):
        with self.client.open(self.address + path, timeout=5) as response:
            self.assertEqual(response.headers.get_content_type(), "application/json")
            return json.load(response)

    def test_evaluation_to_forecast(self):
        self.assertEqual(self.get("/api/health"), {"status": "ok"})
        report = self.get("/api/evaluation")
        cutoff = report["bounds"]["first_cutoff"]
        row = self.get("/api/forecast?cutoff=" + cutoff + "&capacity=0")
        self.assertEqual(row["decision"]["shortage"], row["actual"])
        self.assertEqual(row["date"], report["split"]["test_start"])
        self.assertIsNone(self.get("/api/forecast")["actual"])

    def test_head_response_matches_get_without_body(self):
        req = Request(self.address + "/api/health", method="HEAD")
        with self.client.open(req, timeout=5) as response:
            self.assertGreater(int(response.headers["Content-Length"]), 0)
            self.assertEqual(response.read(), b"")

    def test_invalid_input_returns_json_error(self):
        for query in ("cutoff=2012-02-30", "cutoff=20120401", "cutoff=2013-01-01",
                      "capacity=-1", "capacity=100001", "capacity=", "capacity=1.4",
                      "capacity=2&capacity=3", "secret=5"):
            with self.subTest(query=query):
                with self.assertRaises(HTTPError) as error:
                    self.get("/api/forecast?" + query)
                with error.exception as response:
                    self.assertEqual(response.code, 400)
                    self.assertTrue(json.load(response)["error"])

    def test_source_files_are_outside_static_routes(self):
        for path in ("/data/day.csv", "/%2e%2e/anden/model.py", "/api/missing"):
            with self.assertRaises(HTTPError) as error:
                self.get(path)
            with error.exception as response:
                self.assertEqual(response.code, 404)


if __name__ == "__main__":
    unittest.main()
