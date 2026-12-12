import sys
import unittest
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'code'))
from analyze_tracking import summarize


class TrackingReportTests(unittest.TestCase):
    def test_known_errors_and_collision_status(self):
        rows=[dict(cte_m=str(e),speed_mps='3',target_speed_mps='5',elapsed_s=str(i),reason=reason)
              for i,(e,reason) in enumerate([(0,''),(3,'collision reported by simulator')])]
        summary=summarize(rows)
        self.assertAlmostEqual(summary['cte_rmse_m'],(4.5)**.5)
        self.assertEqual(summary['speed_rmse_mps'],2)
        self.assertEqual(summary['cte_p95_m'],3)
        self.assertTrue(summary['collision_reported'])
        self.assertFalse(summary['completed'])
