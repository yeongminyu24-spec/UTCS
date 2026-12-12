import math
import sys
import unittest
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'code'))
from hybrid_astar import search, integrate, angle_error
from drive_astar_route import line_clear


class HybridTests(unittest.TestCase):
    def test_arc_has_required_radius(self):
        point,heading=integrate((10,10),0,1/8,4)
        self.assertAlmostEqual(heading,.5)
        self.assertAlmostEqual(math.dist(point,(10,18)),8)

    def test_curved_route_continuity_collision_and_curvature(self):
        free={(z,x) for z in range(41) for x in range(41)}
        result=search((8,8),(24,24),free,8,heading=0,goal_heading=math.pi/2)
        self.assertLessEqual(math.dist(result.points[-1],(24,24)),.65)
        self.assertLessEqual(abs(angle_error(result.headings[-1],math.pi/2)),math.radians(15))
        for a,b,h1,h2,k in zip(result.points,result.points[1:],result.headings,result.headings[1:],result.curvatures[1:]):
            self.assertTrue(line_clear(a,b,free))
            self.assertAlmostEqual(math.dist(a,b),.25,delta=.0001)
            self.assertLessEqual(abs(angle_error(h2,h1))/.25,1/8+1e-8)
            self.assertLessEqual(abs(k),1/8+1e-8)

    def test_impossible_corner_has_no_astar_fallback(self):
        free={(z,10) for z in range(10,21)}|{(20,x) for x in range(10,21)}
        with self.assertRaisesRegex(ValueError,'no path|limit'):
            search((10,10),(20,20),free,8,heading=0,goal_heading=math.pi/2,max_expansions=1000)

    def test_invalid_radius(self):
        with self.assertRaises(ValueError):search((0,0),(2,2),set(),0)
