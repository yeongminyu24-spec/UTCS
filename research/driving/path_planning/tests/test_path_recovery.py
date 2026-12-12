import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'code'))
from path_recovery import make_recovery, wait_until_slow
from path_follower import ReferencePath, PurePursuit, FollowerConfig
from drive_astar_route import line_clear
from tracking_experiment import run


class RecoveryTests(unittest.TestCase):
    def setUp(self):
        self.reference=ReferencePath([(10,10),(10,100)])
        self.free={(z,x) for z in range(5,106) for x in range(5,16)}

    def test_near_start_return_has_explicit_stop_then_resume(self):
        result=make_recovery(self.reference,(13,20),self.free,.1,10)
        self.assertEqual(result['mode'],'return_start')
        self.assertEqual(result['path'][-1],(10,10))
        self.assertEqual(result['resume_path'][-1],(100,10))
        self.assertTrue(all(line_clear(a,b,self.free) for a,b in zip([(20,13)]+result['path'],result['path'])))

    def test_rejoin_keeps_goal_without_returning_to_start(self):
        result=make_recovery(self.reference,(13,65),self.free,.2,55)
        self.assertEqual(result['mode'],'rejoin_road')
        self.assertEqual(result['path'][-1],(100,10))
        self.assertGreater(result['original_progress_m'],55)
        self.assertFalse(result['resume_path'])

    def test_unknown_grid_and_high_speed_are_rejected(self):
        for point,speed in [((30,20),0),((13,20),2)]:
            with self.assertRaises(ValueError):make_recovery(self.reference,point,self.free,speed,10)

    def test_manual_stop_does_not_trigger_recovery(self):
        with self.assertRaises(RuntimeError):
            wait_until_slow(lambda:{'phase':'stopped','reason':'manual stop','heading_fresh':True})

    def test_repeated_snapshots_do_not_reset_low_speed_confirmation(self):
        clock=[0.0]
        counts=iter([1,1,2,2,3,3,4])
        def read():
            return {'phase':'stopped','reason':'recovery brake','heading_fresh':True,
                    'action_requests':next(counts),'latest_position':{'x':10,'z':20}}
        with patch('path_recovery.time.monotonic',side_effect=lambda:clock[0]), \
             patch('path_recovery.time.sleep',side_effect=lambda dt:clock.__setitem__(0,clock[0]+dt)):
            status,speed=wait_until_slow(read)
        self.assertEqual(status['action_requests'],4)
        self.assertEqual(speed,0)

    def test_smoother_steering_and_coasting(self):
        tracker=PurePursuit([(10,10),(10,100)],FollowerConfig())
        first=tracker.update((11,10),0,2,.1)
        self.assertLessEqual(abs(first['steering']),.09+1e-8)
        second=tracker.update((9,11),0,2,.1)
        self.assertLessEqual(abs(second['steering']-first['steering']),.09+1e-8)
        straight=PurePursuit([(10,10),(10,100)],FollowerConfig())
        output=straight.update((10,10),0,5.4,.1)
        self.assertEqual(output['command'],'W')
        self.assertEqual(output['weight'],0)

    def test_recovery_speed_cap(self):
        tracker=PurePursuit([(10,10),(10,100)],FollowerConfig(target_speed=10))
        tracker.recovery_until=20
        self.assertLessEqual(tracker.update((10,10),0,0,.1)['target_speed_mps'],2)

    @patch('tracking_experiment.time.sleep')
    @patch('tracking_experiment.wait_until_slow')
    @patch('tracking_experiment.server')
    def test_recovery_keeps_original_timer_and_records_only_final_goal(self,server,slow,sleep):
        def status(x,z,phase,reason=None):
            return {'latest_position':{'x':x,'y':8,'z':z},'heading_fresh':True,
                    'phase':phase,'reason':reason,'action_requests':1,'tracking':{}}
        initial=status(10,10,'idle')
        deviation=status(13.2,20,'stopped','cross-track error exceeds 3 m')
        slow.return_value=(status(13.2,20,'stopped','recovery brake'),.1)
        reply={'control_profile':'pure_pursuit'}
        server.side_effect=[initial,reply,deviation,{},reply,
                            status(10,10,'stopped','destination reached'),reply,
                            status(10,100,'stopped','destination reached')]
        from unittest.mock import Mock
        arrivals=Mock();arrivals.start_stage.return_value=0
        with TemporaryDirectory() as folder:
            run([(100,10)],self.free,FollowerConfig(),Path(folder),arrivals=arrivals,goal=1)
        arrivals.start_stage.assert_called_once()
        arrivals.record.assert_called_once()
        payloads=[call.args[1] for call in server.call_args_list if call.args and call.args[0]=='/drive_route']
        self.assertEqual(len(payloads),3)
