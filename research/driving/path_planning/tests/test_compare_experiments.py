import csv
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "code"))

from analyze_tracking import load
from benchmark_search import benchmark
from compare_experiments import generate
from experiment_metrics import collect_runs, group_runs, telemetry_metrics


def write_rows(path, rows):
    with path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def sample(speed, command="W", phase="moving"):
    return dict(phase=phase, command=command, speed_mps=speed, target_speed_mps=4, cte_m=-0.3)


def arrival(run_id="one", stage=1, route=1):
    return dict(run_id=run_id, arrived_at_kst="2026-12-15", stage=stage, route=route,
                planner="astar", target_speed_mps=5, planning_elapsed_s=3,
                stage_planning_elapsed_s="", stage_elapsed_s=30, goal_error_m=.25,
                command_to_arrival_s=34, telemetry_csv=r"C:\other\pursuit_1.csv")


class ExperimentComparisonTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.arrivals = self.folder / "arrival_times.csv"

    def test_stop_intervals_and_measured_speeds(self):
        result = telemetry_metrics([sample("", "", "armed"), sample(5), sample(4, "STOP"),
                                    sample(1, "STOP"), sample(2), sample(3, "STOP"),
                                    sample(0, "STOP", "stopped")])
        self.assertEqual(result["stops"], 2)
        self.assertEqual(result["mean_speed"], 3)
        self.assertEqual(result["mean_target"], 4)
        self.assertEqual(result["max_speed"], 5)
        self.assertAlmostEqual(result["cte_rmse"], .3)

    def test_separate_conditions_and_equal_weight_per_run(self):
        item = dict(route=1, stage=1, target=5, planner="astar", drive=10, mean_speed=2)
        groups = group_runs([item, dict(item, drive=14, mean_speed=4),
                             dict(item, planner="hybrid_astar"), dict(item, target=10),
                             dict(item, route=2), dict(item, stage=2)])
        self.assertEqual(len(groups), 5)
        self.assertEqual(groups[0]["drive"], 12)
        self.assertEqual(groups[0]["mean_speed"], 3)
        self.assertEqual(groups[0]["runs"], 2)

    def test_mission_uses_stage_time_and_keeps_missing_values(self):
        write_rows(self.arrivals, [dict(arrival(route=4), stage_planning_elapsed_s=.4),
                                   arrival(stage=2, route=4), arrival(stage=2, route=4)])
        runs, notes = collect_runs(self.folder)
        self.assertEqual([r["plan"] for r in runs], [.4, None])
        self.assertEqual(len(notes), 3)
        self.assertIsNone(group_runs(runs)[0]["mean_speed"])

    def test_report_joins_copied_log_and_ignores_unfinished_runs(self):
        write_rows(self.arrivals, [arrival()])
        write_rows(self.folder / "pursuit_1.csv", [sample(2), sample(4)])
        write_rows(self.folder / "pursuit_1_reference.csv", [sample(99)])
        write_rows(self.folder / "pursuit_2.csv", [sample(99)])
        report = generate(self.folder)
        rows = load(report.parent / "summary.csv")
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["평균 실측 (m/s)"], "3")
        self.assertEqual(rows[0]["설정 속도 (m/s)"], "5")
        self.assertEqual(rows[0]["계획 (초)"], "3")
        self.assertIn("연결되지 않은 로그 1개", report.read_text(encoding="utf-8"))

    def test_benchmark_cache_survives_refresh_without_live_connection(self):
        write_rows(self.arrivals, [arrival()])
        with patch("drive_country_road.server") as server, \
             patch("benchmark_search.search_once", return_value=([(0, 0), (3, 4)], 3)) as search:
            report = generate(self.folder, 3)
            self.assertEqual(search.call_count, 27)
            generate(self.folder)
            self.assertEqual(search.call_count, 27)
            server.assert_not_called()
        rows = load(report.parent / "search.csv")
        self.assertEqual(len(rows), 9)
        self.assertEqual(rows[0]["탐색 경로 길이 (m)"], "5")
        self.assertIn("Hybrid A*", report.read_text(encoding="utf-8"))

    def test_failed_search_keeps_other_planners(self):
        with patch("benchmark_search.search_once", side_effect=ValueError("no path")):
            rows = benchmark(1)
        self.assertEqual(len(rows), 9)
        self.assertNotIn("search_ms", rows[0])
        self.assertEqual(rows[0]["status"], "no path")
