import io
import json
import re
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "code"))
import drive_astar_route
from drive_astar_route import footprint, line_clear, load_walls, plan_waypoints
from plan_wall_route import build_grid, footprint_distance


def obstacle(name, x, z, rotation=(0.0, 0.0, 0.0, 1.0)):
    rx, ry, rz, rw = rotation
    return {"prefabName": name, "position": {"x": x, "y": 9.0, "z": z},
            "rotation": {"x": rx, "y": ry, "z": rz, "w": rw}}


class MixedObstacleMapTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)

    def write_map(self, obstacles):
        path = self.folder / "mixed.map"
        path.write_text(json.dumps({"terrainIndex": 3, "obstacles": obstacles}), encoding="utf-8")
        return path

    def test_footprints_scale_walls_and_use_measured_body_table(self):
        self.assertEqual(footprint("Wall001x10_3", 40), ("x", 20, 20, 0.35))
        self.assertEqual(footprint("Wall002x5_46", 40), ("x", 10, 10, 0.35))
        self.assertEqual(footprint("Car005_12", 40), ("z", 2.5, 3.8, 1.5))
        self.assertEqual(footprint("Tank002_52", 40), ("z", 3.8, 6.0, 1.85))
        with self.assertRaisesRegex(ValueError, "Unknown obstacle footprint"):
            footprint("Rock001_1", 40)

    def test_vehicles_extend_along_local_z_and_walls_along_local_x(self):
        car = obstacle("Car005_1", 150, 150)
        wall = obstacle("Wall001x5_1", 100, 100)
        (car_rear, car_front, car_half), (wall_left, wall_right, _) = load_walls(self.write_map([car, wall]), 40)
        self.assertEqual((car_rear, car_front, car_half), ((150, 147.5), (150, 153.8), 1.5))
        self.assertEqual((wall_left, wall_right), ((90, 100), (110, 100)))
        quarter = (0.0, 0.7071067811865476, 0.0, 0.7071067811865476)  # 90 degree yaw
        (rear, front, _), = load_walls(self.write_map([obstacle("Car005_2", 150, 150, quarter)]), 40)
        self.assertAlmostEqual(rear[0], 147.5)
        self.assertAlmostEqual(front[0], 153.8)
        self.assertAlmostEqual(front[1], 150)

    def test_rectangle_distance_counts_width_and_ends(self):
        segment = ((0, 0), (10, 0))
        self.assertEqual(footprint_distance((5, 1), segment, 1.5), 0)
        self.assertAlmostEqual(footprint_distance((5, 4), segment, 1.5), 2.5)
        self.assertAlmostEqual(footprint_distance((13, 0), segment, 1.5), 3)
        self.assertAlmostEqual(footprint_distance((13, 5.5), segment, 1.5), 5)
        self.assertAlmostEqual(footprint_distance((5, 4), segment), 4)

    def test_wider_footprint_blocks_more_cells(self):
        thin = build_grid(2, [((100, 100), (110, 100))], edge_clearance=4)
        wide = build_grid(2, [((100, 100), (110, 100), 1.85)], edge_clearance=4)
        self.assertIn((104, 105), thin)
        self.assertNotIn((104, 105), wide)
        self.assertLess(len(wide), len(thin))

    def test_slightly_tilted_vehicle_loads_but_tilted_wall_is_rejected(self):
        car = obstacle("Car005_2", 150, 150, (0.0006, 0.84, 0.0007, 0.54))
        (start, end, _), = load_walls(self.write_map([car]), 40)
        self.assertAlmostEqual(((start[0] - end[0]) ** 2 + (start[1] - end[1]) ** 2) ** 0.5, 6.3)
        wall = obstacle("Wall001x5_1", 150, 150, (0.0006, 0.0, 0.0, 1.0))
        with self.assertRaisesRegex(ValueError, "tilted"):
            load_walls(self.write_map([wall]), 40)

    def test_route_detours_around_vehicle_row(self):
        row = [obstacle(f"Tank002_{i}", x, 150) for i, x in enumerate(range(10, 200, 8))]
        free = build_grid(8, load_walls(self.write_map(row), 40), edge_clearance=4)
        start, goal = (20, 100), (280, 100)
        self.assertFalse(line_clear(start, goal, free))
        path = plan_waypoints(start, goal, free)
        self.assertEqual(path[-1], goal)
        self.assertTrue(all(line_clear(a, b, free) for a, b in zip([start, *path], path)))

    def test_plan_only_chains_goals_in_order(self):
        map_file = self.write_map([obstacle("Wall001x5_1", 150, 150)])
        argv = ["drive_astar_route.py", "--map", str(map_file), "--start", "10", "10",
                "--goal", "10", "290", "--goal", "290", "290", "--plan-only"]
        output = io.StringIO()
        with patch.object(sys, "argv", argv), patch.object(drive_astar_route, "server") as server, \
                redirect_stdout(output):
            drive_astar_route.main()
        server.assert_not_called()
        lines = output.getvalue().splitlines()
        self.assertTrue(lines[0].startswith("Goal 1/2") and lines[0].endswith("(10.0, 290.0)]"))
        self.assertTrue(lines[1].startswith("Goal 2/2") and lines[1].endswith("(290.0, 290.0)]"))

    def plan_lines(self, extra):
        row = [obstacle(f"Tank002_{i}", x, 150) for i, x in enumerate(range(12, 200, 8))]
        argv = ["drive_astar_route.py", "--map", str(self.write_map(row)), "--start", "10", "10",
                "--goal", "10", "290", "--plan-only", *extra]
        output = io.StringIO()
        with patch.object(sys, "argv", argv), redirect_stdout(output):
            drive_astar_route.main()
        return output.getvalue()

    def test_smaller_clearance_and_edge_margin_open_narrow_edge_gap(self):
        default = self.plan_lines([])
        narrow = self.plan_lines(["--clearance", "2", "--edge-margin", "2"])
        west_x = lambda text: min(float(x) for x, z in re.findall(r"\(([\d.]+), ([\d.]+)\)", text)
                                  if 130 <= float(z) <= 170)
        self.assertGreater(west_x(default), 190)
        self.assertLess(west_x(narrow), 8)

    def test_negative_clearance_is_rejected(self):
        with self.assertRaises(SystemExit), redirect_stderr(io.StringIO()):
            self.plan_lines(["--clearance", "-1"])

    def test_live_run_plans_each_goal_from_received_position(self):
        map_file = self.write_map([obstacle("Wall001x5_1", 150, 150)])
        argv = ["drive_astar_route.py", "--map", str(map_file), "--goal", "10", "290", "--goal", "290", "290"]
        positions = iter([{"x": 10, "y": 9, "z": 10}, {"x": 10.4, "y": 9, "z": 289.7}])
        status = lambda *_: {"latest_position": next(positions), "heading_fresh": True}
        with patch.object(sys, "argv", argv), patch.object(drive_astar_route, "server", side_effect=status), \
                patch.object(drive_astar_route, "drive") as drive, redirect_stdout(io.StringIO()):
            drive_astar_route.main()
        starts = [call.args[0] for call in drive.call_args_list]
        self.assertEqual(starts, [(10, 10), (289.7, 10.4)])
        self.assertEqual([call.args[1][-1] for call in drive.call_args_list], [(290, 10), (290, 290)])


if __name__ == "__main__":
    unittest.main()
