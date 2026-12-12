import sys
import time
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "code"))
from simulator_movement_test import action, app, follow_clicked_goal, state


class CloseGoalSteeringTests(unittest.TestCase):
    def test_forward_command_doubles_weight_up_to_one(self):
        with app.app_context():
            self.assertEqual(action("W", 0.35).get_json()["moveWS"]["weight"], 0.70)
            self.assertEqual(action("W", 0.65).get_json()["moveWS"]["weight"], 1.0)
            self.assertEqual(action("STOP").get_json()["moveWS"]["weight"], 1.0)

    def test_close_turn_uses_stronger_steering_without_forward_motion(self):
        with app.app_context(), patch.dict(
            state,
            heading=0.0,
            heading_at=time.monotonic(),
            started_at=time.monotonic(),
            brake_next=False,
            turn_sample=None,
        ):
            result = follow_clicked_goal({"x": 0, "z": 0}, {"x": 3, "z": 0})
        action = result.get_json()
        self.assertEqual(action["moveWS"]["command"], "STOP")
        self.assertEqual(action["moveAD"], {"command": "D", "weight": 1.0})


if __name__ == "__main__":
    unittest.main()
