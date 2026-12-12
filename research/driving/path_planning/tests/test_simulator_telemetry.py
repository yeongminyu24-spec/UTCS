import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "code"))
from simulator_movement_test import app


class SimulatorTelemetryTests(unittest.TestCase):
    def setUp(self):
        self.client = app.test_client()
        self.client.get("/init")

    def test_info_exposes_position_without_action_request(self):
        position = {"x": 12, "y": 3, "z": 45}
        self.client.post("/info", json={"playerPos": position, "playerBodyX": 0})
        status = self.client.get("/").get_json()
        self.assertEqual(status["latest_position"], position)
        self.assertEqual(status["action_requests"], 0)
        self.assertEqual(self.client.post("/arm").status_code, 409)

    def test_init_clears_telemetry_position(self):
        self.client.post("/info", json={"playerPos": {"x": 1, "y": 2, "z": 3}})
        self.client.get("/init")
        self.assertIsNone(self.client.get("/").get_json()["latest_position"])


if __name__ == "__main__":
    unittest.main()
