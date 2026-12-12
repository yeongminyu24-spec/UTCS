import math
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'code'))
from path_follower import ReferencePath, FollowerConfig, PurePursuit
from simulator_movement_test import app, state


class PathFollowerTests(unittest.TestCase):
    def test_metre_reference_duplicates_and_projection(self):
        path=ReferencePath([(0,0),(0,0),(0,9),(3,9)])
        self.assertEqual(path.at(10),(1,9))
        self.assertEqual(path.samples[-1],(3,9))
        self.assertTrue(all(math.dist(a,b)<=1.00001 for a,b in zip(path.samples,path.samples[1:])))
        progress,cte=path.project((1,5),0)
        self.assertAlmostEqual(progress,5)
        self.assertAlmostEqual(cte,1)
        self.assertEqual(path.project((0,3),5)[0],5)

    def test_straight_sign_braking_and_end(self):
        follower=PurePursuit([(0,0),(0,100)],FollowerConfig())
        output=follower.update((1,0),0,2,.1)
        self.assertLess(output['steering'],0)
        self.assertGreaterEqual(output['weight'],0)
        self.assertLessEqual(output['weight'],.8)
        follower.progress=95
        self.assertEqual(follower.update((0,99),0,5,.1)['command'],'STOP')
        self.assertTrue(follower.update((0,99.5),0,.1,.1)['done'])

    def test_crossing_does_not_jump_ahead(self):
        path=ReferencePath([(0,0),(0,100),(10,100),(10,0),(0,0),(0,100)])
        progress,_=path.project((0,3),0)
        self.assertLess(progress,10)

    def test_invalid_settings(self):
        for value in (0,11,math.nan):
            with self.assertRaises(ValueError):FollowerConfig(target_speed=value)
        with self.assertRaises(ValueError):ReferencePath([(0,0),(0,0)])

    def test_curvature_diagnostic(self):
        self.assertEqual(ReferencePath([(0,0),(0,20)]).minimum_radius(),math.inf)
        self.assertLess(ReferencePath([(0,0),(0,10),(10,10)]).minimum_radius(),3)

    def test_ideal_model_at_five_and_ten(self):
        # Numerical controller test only. This is not the game's physics model.
        for requested in (5,10):
            cfg=FollowerConfig(target_speed=requested)
            tracker=PurePursuit([(0,0),(0,180)],cfg)
            x,z,heading,speed=1,0,0,0
            errors=[]
            for _ in range(4000):
                output=tracker.update((x,z),heading,speed,.05)
                errors.append(abs(output['cte_m']))
                if output['done']:break
                acceleration=output['weight']*3-.15*speed if output['command']=='W' else -2
                speed=max(0,speed+acceleration*.05)
                heading+=output['steering']*cfg.yaw_rate_gain*.05
                x+=speed*math.sin(heading)*.05
                z+=speed*math.cos(heading)*.05
            self.assertTrue(output['done'], (requested,x,z))
            self.assertLess(max(errors),1.1)

    def test_game_adapter_no_double_weight_and_reset(self):
        with patch.dict(state):
            client=app.test_client();client.get('/init')
            client.post('/info',json={'playerBodyX':0})
            client.post('/get_action',json={'position':{'x':10,'y':8,'z':10}})
            response=client.post('/drive_route',json={'control_profile':'pure_pursuit',
                'follower_config':{'target_speed':5},'waypoints':[{'x':10,'y':8,'z':100}]})
            self.assertEqual(response.status_code,200)
            result=client.post('/get_action',json={'position':{'x':10,'y':8,'z':10}}).get_json()
            self.assertLessEqual(result['moveWS']['weight'],.8)
            self.assertAlmostEqual(result['moveWS']['weight'],state['tracking']['weight'])
            client.get('/init')
            self.assertIsNone(state['tracker'])

    def test_ideal_model_curve_at_both_requested_speeds(self):
        points=[(0,0),(0,40)]+[(30*(1-math.cos(i*math.pi/60)),40+30*math.sin(i*math.pi/60))
                               for i in range(1,31)]+[(80,70)]
        for requested in (5,10):
            cfg=FollowerConfig(target_speed=requested)
            follower=PurePursuit(points,cfg)
            x=z=heading=speed=0
            errors=[]
            for _ in range(6000):
                output=follower.update((x,z),heading,speed,.05)
                errors.append(abs(output['cte_m']))
                if output['done']:break
                speed=max(0,speed+((output['weight']*3-.15*speed) if output['command']=='W' else -2)*.05)
                heading+=output['steering']*cfg.yaw_rate_gain*.05
                x+=speed*math.sin(heading)*.05
                z+=speed*math.cos(heading)*.05
            self.assertTrue(output['done'])
            self.assertLess(max(errors),.5)
