import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'code'))
import drive_country_road as road
from route_mission import stages, wait_for_stop
from drive_astar_route import line_clear


class MissionTests(unittest.TestCase):
    def options(self):
        return SimpleNamespace(controller='pure_pursuit',target_speed=5,yaw_rate_gain=.8,
                               min_turn_radius=8,steering_sign=1,detour=True,strict_radius=False,play=True)

    def test_three_goals_and_connected_reference(self):
        refs=[road.centerline(i,road.ROAD_START) for i in (1,2,3)]
        mission=stages(refs)
        for i,points in enumerate(mission):
            self.assertEqual(points[-1],refs[i][-1])
            if i:self.assertEqual(points[0],refs[i-1][-1])
            if i==0:points,free=road.detour_corridor(points)
            else:free=road.corridor(points)
            path,_=road.route_plan(points,free)
            self.assertTrue(all(line_clear(a,b,free) for a,b in zip([points[0]]+path,path)))

    @patch('drive_country_road.wait_for_stop')
    @patch('drive_country_road.run_tracking')
    def test_stages_run_in_order(self,run,settle):
        road.run_mission(self.options(),road.ROAD_START)
        self.assertEqual([c.kwargs['label'] for c in run.call_args_list],
                         ['mission4_stage1','mission4_stage2','mission4_stage3'])
        self.assertEqual(settle.call_count,3)

    @patch('drive_country_road.wait_for_stop')
    @patch('drive_country_road.run_tracking',side_effect=RuntimeError('collision'))
    def test_failure_prevents_next_stage(self,run,settle):
        with self.assertRaisesRegex(RuntimeError,'collision'):
            road.run_mission(self.options(),road.ROAD_START)
        self.assertEqual(run.call_count,1)
        settle.assert_not_called()

    def test_requires_arrival_before_transition(self):
        with self.assertRaisesRegex(RuntimeError,'interrupted'):
            wait_for_stop(lambda:{'phase':'stopped','reason':'manual stop'})

    def test_stage_stop_counts_only_new_samples(self):
        clock=[0.0];counts=iter([1,1,2,2,3,3,4])
        def read():
            return {'phase':'stopped','reason':'destination reached','heading_fresh':True,
                    'action_requests':next(counts),'latest_position':{'x':35,'z':80}}
        with patch('route_mission.time.monotonic',side_effect=lambda:clock[0]), \
             patch('route_mission.time.sleep',side_effect=lambda dt:clock.__setitem__(0,clock[0]+dt)):
            self.assertEqual(wait_for_stop(read),(80,35))
