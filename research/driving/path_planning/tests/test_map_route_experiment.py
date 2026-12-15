import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "code"))
import map_route_experiment as experiment
from analyze_tracking import count_slowdowns, load, summarize
from path_follower import ReferencePath


def status(x, z, phase="moving", reason=None, start=(10, 10)):
    return {"latest_position": {"x": x, "y": 9, "z": z}, "heading_fresh": True, "phase": phase,
            "reason": reason, "route_index": 0, "body_heading_degrees": 0.0,
            "start_position": {"x": start[0], "y": 9, "z": start[1]}, "action_requests": 1}


class FakeClock:
    def __init__(self):
        self.now = 0.0

    def __call__(self):
        self.now += 1.0
        return self.now


class LegacyLoggerTests(unittest.TestCase):
    def test_logs_signed_cross_track_error_speed_and_replans(self):
        stream = io.StringIO()
        logger = experiment.LegacyLogger(stream, ReferencePath([(0, 0), (0, 100)]), clock=FakeClock())
        logger(status(0, 0))
        logger(status(2, 3))
        logger(status(-1, 5, start=(-1, 5)))
        rows = list(__import__("csv").DictReader(io.StringIO(stream.getvalue())))
        self.assertEqual([float(r["cte_m"]) for r in rows], [0.0, 2.0, -1.0])
        self.assertAlmostEqual(float(rows[1]["speed_mps"]), (4 + 9) ** .5)
        self.assertEqual([r["replans"] for r in rows], ["0", "0", "1"])
        self.assertEqual(rows[0]["target_speed_mps"], "")

    def test_repeated_position_keeps_speed_until_it_changes(self):
        stream = io.StringIO()
        logger = experiment.LegacyLogger(stream, ReferencePath([(0, 0), (0, 100)]), clock=FakeClock())
        for z in (0, 0, 4, 4, 8, 8, 8, 8):
            logger(status(0, z))
        rows = list(__import__("csv").DictReader(io.StringIO(stream.getvalue())))
        self.assertEqual([float(r["speed_mps"]) for r in rows], [0, 0, 2, 2, 2, 2, 2, 0])


class TrackingSummaryTests(unittest.TestCase):
    def test_summary_accepts_rows_without_target_speed(self):
        rows = [dict(cte_m="1", speed_mps="2", target_speed_mps="", elapsed_s="1", reason="destination reached")]
        summary = summarize(rows)
        self.assertIsNone(summary["speed_rmse_mps"])
        self.assertTrue(summary["completed"])

    def test_counts_drops_from_moving_to_nearly_stopped(self):
        self.assertEqual(count_slowdowns([0, 2, 2, .1, .5, 1.5, .2, 0, 3]), 2)
        self.assertEqual(count_slowdowns([0, .5, .8, .1]), 0)


class MapRouteExperimentTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.map = self.folder / "Edge Test.map"
        tank = {"prefabName": "Tank002_1", "position": {"x": 150, "y": 9, "z": 150},
                "rotation": {"x": 0, "y": 0, "z": 0, "w": 1}}
        self.map.write_text(json.dumps({"obstacles": [tank]}), encoding="utf8")

    def argv(self, *extra):
        return ["--map", str(self.map), "--goal", "10", "290", "--logs", str(self.folder / "logs"), *extra]

    def test_legacy_run_writes_log_reference_and_settings_that_analyze(self):
        def fake_drive(start, waypoints, allowed, *, planning, observer):
            self.assertEqual(start, (10, 10))
            for x, z, phase, reason in [(10, 10, "armed", None), (10, 150, "moving", None),
                                        (10, 290, "stopped", "destination reached")]:
                observer(status(x, z, phase, reason))
        with patch.object(experiment, "server", return_value=status(10, 10, "idle")), \
                patch.object(experiment, "drive", side_effect=fake_drive), redirect_stdout(io.StringIO()):
            experiment.main(self.argv("--controller", "legacy", "--clearance", "2"))
        log, = (self.folder / "logs").glob("legacy_*_EdgeTest_x10_z290_c2.csv")
        self.assertTrue(log.with_name(log.stem + "_reference.csv").exists())
        settings = json.loads(log.with_suffix(".json").read_text(encoding="utf8"))
        self.assertEqual((settings["controller"], settings["clearance_m"]), ("legacy", 2))
        summary = summarize(load(log))
        self.assertTrue(summary["completed"])
        self.assertAlmostEqual(summary["cte_max_m"], 0, places=6)

    def test_pure_pursuit_uses_allowed_grid_follower_config_and_label(self):
        with patch.object(experiment, "server", return_value=status(10, 10, "idle")), \
                patch.object(experiment, "run_pursuit") as run, redirect_stdout(io.StringIO()):
            experiment.main(self.argv("--target-speed", "4", "--recovery", "rejoin"))
        points, allowed, config, folder = run.call_args.args
        self.assertEqual(points[-1], (290, 10))
        self.assertIn((290, 10), allowed)
        self.assertEqual((config.target_speed, folder), (4, self.folder / "logs"))
        self.assertEqual(run.call_args.kwargs, {"label": "EdgeTest_x10_z290_c6", "recovery": "rejoin"})

    def test_plan_only_needs_start_and_never_contacts_server(self):
        with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            experiment.parse_args(self.argv("--plan-only"))
        output = io.StringIO()
        with patch.object(experiment, "server") as server, redirect_stdout(output):
            experiment.main(self.argv("--plan-only", "--start", "10", "10"))
        server.assert_not_called()
        self.assertIn("A* route 280.0 m", output.getvalue())

    def test_rejects_invalid_speed_and_negative_clearance(self):
        for extra in (["--target-speed", "11"], ["--clearance", "-1"]):
            with self.subTest(extra=extra), redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                experiment.parse_args(self.argv(*extra))


if __name__ == "__main__":
    unittest.main()
