import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "code"))
from drive_astar_route import RouteDeviation, drive, line_clear, load_walls, plan_waypoints, smooth_corners
from plan_wall_route import build_grid, reached_waypoint
from simulator_movement_test import app, route_speed_limit, state, upcoming_turn_angle


def status(x, z, phase, reason=None, index=0):
    return {
        "latest_position": {"x": x, "y": 8, "z": z},
        "heading_fresh": True,
        "phase": phase,
        "reason": reason,
        "route_index": index,
        "route_size": 2,
        "action_requests": index + 1,
    }


class AutomaticRouteTests(unittest.TestCase):
    def test_loaded_walls_detour_and_waypoints_stay_clear(self):
        map_file = Path(__file__).resolve().parents[1] / "maps" / "NewMaptest_wall.map"
        walls = load_walls(map_file, 40)
        self.assertTrue(walls)
        free = build_grid(8, walls, edge_clearance=4)
        start, goal = (27.23, 60), (296, 296)
        self.assertFalse(line_clear(start, goal, free))
        path = plan_waypoints(start, goal, free)
        self.assertEqual(path[-1], goal)
        self.assertTrue(all(line_clear(a, b, free) for a, b in zip([start, *path], path)))

    def test_braking_looks_across_short_curve_segments(self):
        start, corner, goal = (10, 10), (25, 10), (25, 30)
        curve = smooth_corners(start, [corner, goal], build_grid(0, []))
        route = [{"x": x, "z": z} for z, x in curve]
        turn = upcoming_turn_angle({"x": start[1], "z": start[0]}, route, 0)
        self.assertGreater(turn, 75)
        self.assertLess(route_speed_limit(20, turn), 0.35)

    def test_rounds_open_corner_without_crossing_blocked_cells(self):
        start, corner, goal = (10, 10), (25, 10), (25, 30)
        open_grid = {(z, x) for z in range(10, 26) for x in range(10, 31)}
        curved = smooth_corners(start, [corner, goal], open_grid)
        self.assertNotIn(corner, curved)
        self.assertTrue(any(10 < x < 30 and 10 < z < 25 for z, x in curved))
        self.assertTrue(all(line_clear(a, b, open_grid) for a, b in zip([start, *curved], curved)))
        corridor = {(z, 10) for z in range(10, 26)} | {(25, x) for x in range(10, 31)}
        self.assertEqual(smooth_corners(start, [corner, goal], corridor), [corner, goal])

    @patch("drive_astar_route.time.sleep")
    @patch("drive_astar_route.server")
    def test_drive_submits_all_waypoints_once(self, server, _sleep):
        server.side_effect = [
            status(10, 10, "idle"),
            {"route_size": 2},
            status(11, 10, "moving"),
            status(12, 12, "stopped", "destination reached", index=1),
        ]
        drive((10, 10), [(10, 12), (12, 12)], build_grid(0, []))
        commands = [call.args for call in server.call_args_list if call.args]
        self.assertEqual(commands, [
            ("/drive_route", {"waypoints": [{"x": 12, "y": 8, "z": 10}, {"x": 12, "y": 8, "z": 12}]}),
        ])

    @patch("drive_astar_route.time.sleep")
    @patch("drive_astar_route.server")
    def test_drive_stops_after_collision(self, server, _sleep):
        server.side_effect = [
            status(10, 10, "idle"),
            {"route_size": 2},
            status(11, 10, "stopped", "collision reported by simulator"),
            {},
        ]
        with self.assertRaisesRegex(RuntimeError, "collision"):
            drive((10, 10), [(10, 12), (12, 12)], build_grid(0, []))
        self.assertEqual(server.call_args.args[0], "/stop")

    def test_reported_waypoint_overshoot_can_advance(self):
        start, waypoint = (60, 27.23), (181, 90)
        self.assertTrue(reached_waypoint((183.47, 91.88), start, waypoint))
        self.assertFalse(reached_waypoint((184, 88), start, waypoint))
        self.assertFalse(reached_waypoint((186.83, 93.18), start, waypoint))

    @patch("drive_astar_route.time.sleep")
    @patch("drive_astar_route.server")
    @patch("drive_astar_route.follow_waypoints")
    def test_replans_from_reported_stop_to_same_goal(self, follow, server, _sleep):
        follow.side_effect = [RouteDeviation("Vehicle left the route"), None]
        server.return_value = status(181.93, 132.5, "stopped", "manual stop")
        map_file = Path(__file__).resolve().parents[1] / "maps" / "NewMaptest_wall.map"
        walls = load_walls(map_file, 40)
        free = build_grid(6, walls, edge_clearance=4)
        planning = build_grid(8, walls, edge_clearance=4)
        goal = (250, 60)
        drive((27.23, 60), [(128, 182), goal], free, planning=planning)
        self.assertEqual(follow.call_args.args, ((132.5, 181.93), [goal], free))

    @patch("drive_astar_route.server")
    @patch("drive_astar_route.follow_waypoints")
    def test_blocked_area_does_not_replan(self, follow, server):
        follow.side_effect = RuntimeError("Vehicle entered a blocked area")
        with self.assertRaisesRegex(RuntimeError, "blocked area"):
            drive((10, 10), [(20, 20)], build_grid(0, []))
        self.assertEqual(follow.call_count, 1)
        server.assert_not_called()

    @patch.dict(state, requests=0)
    def test_server_advances_after_waypoint_overshoot(self):
        client = app.test_client()
        client.get("/init")
        client.post("/info", json={"playerBodyX": 34})
        start = {"x": 60, "y": 8, "z": 27.23}
        client.post("/get_action", json={"position": start})
        route = [{"x": 181, "y": 8, "z": 90}, {"x": 189, "y": 8, "z": 100}]
        self.assertEqual(client.post("/drive_route", json={"waypoints": route}).status_code, 200)
        client.post("/get_action", json={"position": start})
        position = {"x": 183.47, "y": 8, "z": 91.88}
        client.post("/get_action", json={"position": position})
        status = client.get("/").get_json()
        self.assertEqual((status["phase"], status["route_index"]), ("moving", 1))

    @patch.dict(state, requests=0)
    def test_slows_before_sharp_turn_and_steers_while_moving_when_aligned(self):
        client = app.test_client()
        client.get("/init")
        client.post("/info", json={"playerBodyX": 0})

        def move_at(x, z):
            response = client.post("/get_action", json={"position": {"x": x, "y": 8, "z": z}})
            return response.get_json()

        move_at(10, 10)
        route = [{"x": 10, "y": 8, "z": 65}, {"x": 90, "y": 8, "z": 65}]
        self.assertEqual(client.post("/drive_route", json={"waypoints": route}).status_code, 200)
        self.assertEqual(move_at(10, 10)["moveWS"]["weight"], 1.0)
        approaching = move_at(10, 40)["moveWS"]["weight"]
        near = move_at(10, 61)["moveWS"]["weight"]
        self.assertLess(approaching, 0.7)
        self.assertLess(near, approaching)

        turning = move_at(10, 64.5)
        self.assertEqual(turning["moveWS"]["command"], "STOP")
        self.assertEqual(turning["moveAD"]["command"], "D")
        self.assertEqual(client.get("/").get_json()["phase"], "moving")
        client.post("/info", json={"playerBodyX": 80})
        moving_turn = move_at(10, 65)
        self.assertEqual(moving_turn["moveWS"]["command"], "W")
        self.assertEqual(moving_turn["moveAD"]["command"], "D")
        self.assertLess(moving_turn["moveWS"]["weight"], 1.0)
        client.post("/info", json={"playerBodyX": 90})
        self.assertEqual(move_at(10, 65)["moveWS"]["weight"], 1.0)

    @patch.dict(state, requests=0)
    def test_looks_past_the_waypoint_and_steers_before_reaching_it(self):
        client = app.test_client()
        client.get("/init")
        client.post("/info", json={"playerBodyX": 0})
        client.post("/get_action", json={"position": {"x": 10, "y": 8, "z": 10}})
        route = [{"x": 10, "y": 8, "z": 20}, {"x": 20, "y": 8, "z": 25}]
        self.assertEqual(client.post("/drive_route", json={"waypoints": route}).status_code, 200)
        client.post("/get_action", json={"position": {"x": 10, "y": 8, "z": 10}})
        response = client.post("/get_action", json={"position": {"x": 10, "y": 8, "z": 18}}).get_json()
        self.assertEqual(response["moveWS"]["command"], "W")
        self.assertEqual(response["moveAD"]["command"], "D")
        self.assertEqual(client.get("/").get_json()["route_index"], 0)

    @patch.dict(state, requests=0)
    def test_server_advances_through_waypoint_without_braking(self):
        client = app.test_client()
        client.get("/init")
        client.post("/info", json={"playerBodyX": 0})

        def action_at(z):
            reply = client.post("/get_action", json={"position": {"x": 10, "y": 8, "z": z}})
            return reply.get_json()["moveWS"]["command"]

        self.assertEqual(action_at(10), "STOP")
        route = [{"x": 10, "y": 8, "z": 15}, {"x": 10, "y": 8, "z": 30}]
        self.assertEqual(client.post("/drive_route", json={"waypoints": route}).status_code, 200)
        self.assertEqual(action_at(10), "W")
        straight = client.post("/get_action", json={"position": {"x": 10, "y": 8, "z": 13}})
        self.assertEqual(straight.get_json()["moveWS"]["weight"], 1.0)
        self.assertEqual(action_at(14), "W")
        status = client.get("/").get_json()
        self.assertEqual((status["phase"], status["route_index"]), ("moving", 1))
        self.assertEqual(action_at(30), "STOP")
        self.assertEqual(client.get("/").get_json()["reason"], "destination reached")


if __name__ == "__main__":
    unittest.main()
