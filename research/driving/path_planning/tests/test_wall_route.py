import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "code"))
from plan_wall_route import build_grid, search, turning_points


class WallRouteTests(unittest.TestCase):
    def test_route_detours_and_does_not_cut_blocked_corners(self):
        free = build_grid(4.0)
        start, goal = (27, 60), (217, 30)
        self.assertFalse((154, 40) in free)
        direct_cost, _, _ = search(
            {(z, x) for z in range(27, 218) for x in range(30, 61)},
            start, goal, use_heuristic=True,
        )
        cost, _, path = search(free, start, goal, use_heuristic=True)
        self.assertGreater(cost, direct_cost)
        self.assertEqual((path[0], path[-1]), (start, goal))
        self.assertTrue(all(cell in free for cell in path))
        for (z0, x0), (z1, x1) in zip(path, path[1:]):
            if z0 != z1 and x0 != x1:
                self.assertTrue((z0, x1) in free)
                self.assertTrue((z1, x0) in free)
        self.assertEqual(turning_points(path)[-1], {"x": 30, "z": 217})


if __name__ == "__main__":
    unittest.main()
