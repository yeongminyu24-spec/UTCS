"""Execute and record a Pure Pursuit experiment through the local game bridge."""
import csv
import json
import math
import time
from datetime import datetime
from pathlib import Path

from drive_astar_route import server, pose, line_clear
from path_follower import ReferencePath, FollowerConfig
from path_recovery import make_recovery, wait_until_slow


def run(points, free, config, folder, *, label=None, arrivals=None, stage=1, goal=None, recovery='auto'):
    status=server()
    start=pose(status)
    if status["phase"] not in ("idle","stopped"):
        raise RuntimeError("A run is already active")
    xy=[(start[1],start[0])]+[(x,z) for z,x in points]
    reference=ReferencePath(xy)
    if not all(line_clear(a,b,free) for a,b in zip([start]+points,points)):
        raise ValueError("Reference path crosses blocked cells")
    folder.mkdir(parents=True,exist_ok=True)
    suffix=f"_{label}" if label else ""
    base=folder/f"pursuit_{config.target_speed:g}mps_{datetime.now():%Y%m%d_%H%M%S_%f}{suffix}"
    base.with_suffix('.json').write_text(json.dumps({"config":vars(config),"path_min_radius_m":reference.minimum_radius(),
        "recovery_policy":recovery,"recovery_max_attempts":3,
        "reference_waypoints_xz":xy,
        "radius_method":"Three-point circumcircle at 2 m offsets; polyline corner diagnostic, not a curvature guarantee",
        "world_coordinates":"X,Z metres; heading clockwise from +Z; vehicle centre assumed",
        "calibration":"Yaw rate gain and vehicle radius are provisional"},indent=2),encoding='utf8')
    with base.with_name(base.name+'_reference.csv').open('x',newline='') as stream:
        writer=csv.writer(stream);writer.writerow(['x_m','z_m']);writer.writerows(reference.samples)
    settings=vars(config).copy();settings.pop('steering_sign')
    payload={"control_profile":"pure_pursuit","steering_sign":config.steering_sign,"follower_config":settings,
             "waypoints":[{"x":x,"y":status['latest_position']['y'],"z":z} for z,x in points]}
    print(f"Tracking experiment log: {base.with_suffix('.csv')}")
    armed=False
    try:
        stage_started=arrivals.start_stage() if arrivals is not None else time.monotonic()
        reply=server('/drive_route',payload);armed=True
        if reply.get('control_profile')!='pure_pursuit':
            raise RuntimeError('Restart simulator_movement_test.py to load Pure Pursuit support')
        began=time.monotonic();last_count=status['action_requests'];last_action=began
        recovery_count=0;recovery_mode='tracking';original_progress=0.0;pending_resume=[];recovery_until=0.0
        fields=['elapsed_s','x_m','z_m','speed_mps','target_speed_mps','cte_m','progress_m','remaining_m',
                'curvature','command','weight','steering','heading_degrees','phase','reason','recovery_count','recovery_mode']
        with base.with_suffix('.csv').open('x',newline='',encoding='utf8') as stream:
            writer=csv.DictWriter(stream,fieldnames=fields);writer.writeheader()
            while True:
                time.sleep(.2)
                status=server();now=time.monotonic();t=status.get('tracking') or {}
                if recovery_mode=='rejoin_road' and t.get('progress_m',0)>=recovery_until:
                    recovery_mode='tracking'
                position=status.get('latest_position') or {}
                writer.writerow(dict({key:t.get(key,'') for key in fields},elapsed_s=now-began,
                    x_m=position.get('x'),z_m=position.get('z'),heading_degrees=status.get('body_heading_degrees'),
                    phase=status['phase'],reason=status['reason'],recovery_count=recovery_count,recovery_mode=recovery_mode))
                stream.flush()
                if position:
                    original_progress,_=reference.project((position['x'],position['z']),original_progress)
                outside=position and (round(position['z']),round(position['x'])) not in free
                off_path=status['phase']=='stopped' and status['reason']=='cross-track error exceeds 3 m'
                if recovery!='off' and (off_path or (outside and status['phase']=='moving')):
                    if recovery_count>=3:raise RuntimeError('Recovery limit reached (3 attempts)')
                    server('/stop',{'recovery':True})
                    armed=False
                    event_path=base.with_name(base.name+'_recovery.jsonl')
                    try:
                        slow_status,measured_speed=wait_until_slow(server)
                        current=slow_status['latest_position']
                        plan=make_recovery(reference,(current['x'],current['z']),free,measured_speed,original_progress,recovery)
                    except (ValueError,RuntimeError) as error:
                        with event_path.open('a',encoding='utf8') as event:
                            event.write(json.dumps({'elapsed_s':time.monotonic()-began,'event':'recovery_failed','reason':str(error)})+'\n')
                        writer.writerow({'elapsed_s':time.monotonic()-began,'phase':'stopped','reason':str(error),
                                         'recovery_count':recovery_count,'recovery_mode':'failed'})
                        stream.flush()
                        raise
                    recovery_count+=1;recovery_mode=plan['mode'];original_progress=plan['original_progress_m']
                    recovery_until=plan['recovery_until_m']
                    pending_resume=plan['resume_path']
                    with event_path.open('a',encoding='utf8') as event:
                        event.write(json.dumps({'elapsed_s':time.monotonic()-began,'count':recovery_count,
                            'mode':recovery_mode,'measured_speed_mps':measured_speed,'x':current['x'],'z':current['z'],
                            'recovery_until_m':plan['recovery_until_m'],
                            'reference_xz':[(x,z) for z,x in plan['path']]})+'\n')
                    payload['waypoints']=[{'x':x,'y':current['y'],'z':z} for z,x in plan['path']]
                    payload['recovery_until_m']=plan['recovery_until_m']
                    reply=server('/drive_route',payload);armed=True
                    if reply.get('control_profile')!='pure_pursuit':raise RuntimeError('Updated tracker server required')
                    print(f"Recovery {recovery_count}: {recovery_mode}; connector speed <= {config.recovery_speed:g} m/s")
                    last_count=slow_status['action_requests'];last_action=time.monotonic()
                    continue
                if status['phase']=='stopped':
                    armed=False
                    if status['reason']!='destination reached':raise RuntimeError(status['reason'])
                    if pending_resume:
                        settled,_=wait_until_slow(server,expected_reason='destination reached')
                        payload['waypoints']=[{'x':x,'y':settled['latest_position']['y'],'z':z} for z,x in pending_resume]
                        payload['recovery_until_m']=0
                        reply=server('/drive_route',payload);armed=True
                        if reply.get('control_profile')!='pure_pursuit':raise RuntimeError('Updated tracker server required')
                        pending_resume=[];recovery_mode='resumed_from_start';original_progress=0
                        last_count=settled['action_requests'];last_action=time.monotonic()
                        print('Start position reached. Resuming the original goal without resetting the timer.')
                        continue
                    if arrivals is not None:
                        arrivals.record(stage,goal,stage_started,config.target_speed,points[-1],status,base.with_suffix('.csv'))
                    print('Route complete.');break
                if status['phase'] not in ('armed','moving'):raise RuntimeError('Game reset during run')
                if not status['heading_fresh']:raise RuntimeError('Heading telemetry stale')
                if position and (round(position['z']),round(position['x'])) not in free:
                    raise RuntimeError('Vehicle outside allowed corridor')
                if status['action_requests']!=last_count:
                    last_count=status['action_requests'];last_action=now
                if now-last_action>5:raise RuntimeError('Movement requests stopped')
    finally:
        if armed:server('/stop',{})
