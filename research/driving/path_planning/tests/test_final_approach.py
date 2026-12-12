import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "code"))
from simulator_movement_test import app, state


class FinalApproachTests(unittest.TestCase):
    def run_sample(self, client, z, stamp):
        client.post("/info", json={"playerBodyX": 0, "playerSpeed": 8})
        with patch("simulator_movement_test.time.monotonic", return_value=stamp):
            return client.post("/get_action", json={"position": {"x": 10, "y": 8, "z": z}}).get_json()

    def prepare_route(self):
        client = app.test_client()
        client.get("/init")
        self.run_sample(client, 10, 100)
        with patch("simulator_movement_test.time.monotonic", return_value=100):
            client.post("/info", json={"playerBodyX": 0})
            response = client.post("/drive_route", json={"waypoints": [{"x": 10, "y": 8, "z": 30}]})
        self.assertEqual(response.status_code, 200)
        return client

    @patch.dict(state, requests=0)
    @patch("simulator_movement_test.heading_fresh", return_value=True)
    def test_brakes_using_estimated_velocity_before_goal(self, _heading):
        client = self.prepare_route()
        self.run_sample(client, 10, 100)
        moving = self.run_sample(client, 14, 100.5)
        self.assertEqual(moving["moveWS"]["command"], "STOP")
        status = client.get("/").get_json()
        self.assertEqual(status["phase"], "moving")
        self.assertEqual(status["final_approach"]["speed_mps"], 8)
        self.assertEqual(status["final_approach"]["decision"], "brake")
        self.assertEqual(status["final_approach"]["remaining_m"], 16)
        self.assertEqual(self.run_sample(client, 14, 101)["moveWS"]["command"], "W")

    @patch.dict(state, requests=0)
    @patch("simulator_movement_test.heading_fresh", return_value=True)
    def test_does_not_turn_back_after_passing_goal(self, _heading):
        client = self.prepare_route()
        self.run_sample(client, 28, 100)
        braking = self.run_sample(client, 31.1, 100.5)
        self.assertEqual(braking["moveWS"]["command"], "STOP")
        self.assertEqual(braking["moveAD"]["command"], "")
        self.assertEqual(self.run_sample(client, 31.1, 101)["moveWS"]["command"], "STOP")
        self.assertEqual(client.get("/").get_json()["reason"], "passed destination")

    @patch.dict(state, requests=0)
    @patch("simulator_movement_test.heading_fresh", return_value=True)
    def test_confirms_arrival_after_vehicle_stops(self, _heading):
        client = self.prepare_route()
        self.run_sample(client, 26, 100)
        self.run_sample(client, 29.5, 100.5)
        self.assertEqual(client.get("/").get_json()["phase"], "moving")
        self.run_sample(client, 29.5, 101)
        self.assertEqual(client.get("/").get_json()["reason"], "destination reached")


if __name__ == "__main__":
    unittest.main()
