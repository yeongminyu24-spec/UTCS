import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "code"))
import drive_country_road as road
from drive_astar_route import line_clear


class CountryRoadTests(unittest.TestCase):
    def test_road_spawn_joins_forward_without_old_entry(self):
        for number in (1, 2, 3):
            points, free = road.detour_corridor(road.centerline(number, road.ROAD_START))
            self.assertEqual(points[0], road.ROAD_START)
            self.assertGreater(points[1][0], road.ROAD_START[0])
            self.assertNotIn((40, 20), points)
            path, _ = road.route_plan(points, free)
            self.assertTrue(all(line_clear(a, b, free) for a, b in zip([points[0]] + path, path)))

    def test_configured_reset_spawn(self):
        from simulator_movement_test import app
        with patch.dict(app.config, SPAWN_XZ=(35, 80)):
            data = app.test_client().get("/init").get_json()
            self.assertEqual((data["blStartX"], data["blStartZ"]), (35, 80))

    def test_detour_clearance(self):
        for number in (1, 2, 3):
            for start in (road.REFERENCE, (27.23, 60)):
                points, free = road.detour_corridor(road.centerline(number, start))
                path, _ = road.route_plan(points, free)
                self.assertEqual(path[-1], points[-1])
                for a, b in zip([start] + path, path):
                    self.assertTrue(line_clear(a, b, free))
                    self.assertGreater(road.segment_distance((57.37, 33.09), a, b), 9)

    def test_each_exit(self):
        for i, axis, edge in [(1, 0, 296), (2, 1, 296), (3, 0, 4)]:
            pts = road.centerline(i, road.REFERENCE)
            free = road.corridor(pts)
            path, _ = road.route_plan(pts, free)
            self.assertEqual(path[-1], pts[-1])
            self.assertAlmostEqual(path[-1][axis], edge)
            self.assertTrue(all(line_clear(a, b, free) for a, b in zip([pts[0]] + path, path)))

    def test_spawn(self):
        with self.assertRaises(ValueError):
            road.centerline(1, (100, 100))

    def test_preview_is_offline(self):
        with patch.object(sys, "argv", ["preview", "--route", "2"]), patch.object(road, "server") as server:
            road.main()
            server.assert_not_called()
