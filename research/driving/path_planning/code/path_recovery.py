"""Rejoin only inside the caller's already allowed, obstacle-filtered road grid."""
import math
import time

from drive_astar_route import plan_waypoints, line_clear
from path_follower import ReferencePath


def make_recovery(reference, position, free, speed, progress, policy='auto'):
    if speed>.35:
        raise ValueError('Recovery planning requires measured speed below 0.35 m/s')
    start=(position[1],position[0])
    if tuple(map(round,start)) not in free:
        raise ValueError('Current position is outside the known drivable grid; recovery stopped')
    if policy not in ('auto','rejoin','start'):
        raise ValueError('Unknown recovery policy')
    return_start=policy=='start' or (policy=='auto' and progress<35 and math.dist(position,reference.points[0])<25)
    projection,_=reference.project(position,progress)
    candidates=[0] if return_start else [min(reference.s[-1],projection+d) for d in (4,8,12,20)]
    for target_s in candidates:
        target=reference.at(target_s)
        try:
            connector=plan_waypoints(start,(target[1],target[0]),free)
        except ValueError:
            continue
        tail=[(z,x) for (x,z),s in zip(reference.points,reference.s) if s>target_s+1e-5]
        path=connector+tail
        if not path:
            continue
        if not all(line_clear(a,b,free) for a,b in zip([start]+path,path)):
            continue
        connector_length=ReferencePath([position]+[(x,z) for z,x in connector]).s[-1] if connector else 0
        return {'mode':'return_start' if return_start else 'rejoin_road',
                'path':connector if return_start and connector else path,
                'resume_path':tail if return_start and connector else [],
                'recovery_until_m':connector_length,'original_progress_m':target_s}
    raise ValueError('No collision-checked recovery connection inside the allowed road grid')


def wait_until_slow(read_status, timeout=12, expected_reason='recovery brake'):
    previous=None
    settled=0
    deadline=time.monotonic()+timeout
    while time.monotonic()<deadline:
        status=read_status()
        if status['phase']!='stopped' or status['reason']!=expected_reason or not status['heading_fresh']:
            raise RuntimeError('Recovery interrupted or heading telemetry stale')
        point=status['latest_position'];now=time.monotonic()
        if previous:
            before,p,count=previous
            if status['action_requests']<=count:
                # Polling is faster than game telemetry. Ignore repeated snapshots.
                time.sleep(.3)
                continue
            speed=math.hypot(point['x']-p['x'],point['z']-p['z'])/max(now-before,.001)
            settled=settled+1 if speed<.35 else 0
            if settled>=3:return status,speed
        previous=now,point,status['action_requests']
        time.sleep(.3)
    raise RuntimeError('Vehicle did not slow enough for recovery')
