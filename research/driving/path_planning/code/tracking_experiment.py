"""Execute and record a Pure Pursuit experiment through the local game bridge."""
import csv
import json
import math
import time
from datetime import datetime
from pathlib import Path

from drive_astar_route import server, pose, line_clear
from path_follower import ReferencePath, FollowerConfig


def run(points, free, config, folder, *, label=None, arrivals=None, stage=1, goal=None):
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
        fields=['elapsed_s','x_m','z_m','speed_mps','target_speed_mps','cte_m','progress_m','remaining_m',
                'curvature','command','weight','steering','heading_degrees','phase','reason']
        with base.with_suffix('.csv').open('x',newline='',encoding='utf8') as stream:
            writer=csv.DictWriter(stream,fieldnames=fields);writer.writeheader()
            while True:
                time.sleep(.2)
                status=server();now=time.monotonic();t=status.get('tracking') or {}
                position=status.get('latest_position') or {}
                writer.writerow(dict({key:t.get(key,'') for key in fields},elapsed_s=now-began,
                    x_m=position.get('x'),z_m=position.get('z'),heading_degrees=status.get('body_heading_degrees'),
                    phase=status['phase'],reason=status['reason']))
                stream.flush()
                if status['phase']=='stopped':
                    armed=False
                    if status['reason']!='destination reached':raise RuntimeError(status['reason'])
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
