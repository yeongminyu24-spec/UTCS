"""Build sequential goals using shared road prefixes, without off-road links."""
import math
import time


def shared_junction(first, second):
    common = 0
    for a, b in zip(first, second):
        if a != b:
            break
        common += 1
    if common < 2:
        raise ValueError("Routes must share an initial road section")
    return common-1


def stages(routes):
    first, second, third = routes
    west = shared_junction(first, second)
    central = shared_junction(second, third)
    return [first,
            [first[-1], *reversed(first[west:-1]), *second[west+1:]],
            [second[-1], *reversed(second[central:-1]), *third[central+1:]]]


def wait_for_stop(read_status, timeout=15):
    """Require fresh game requests and three consecutive low-motion intervals."""
    deadline = time.monotonic()+timeout
    previous = None
    settled = 0
    while time.monotonic() < deadline:
        status = read_status()
        if status['phase'] != 'stopped' or status['reason'] != 'destination reached':
            raise RuntimeError("Mission interrupted before confirmed arrival")
        if not status['heading_fresh']:
            raise RuntimeError("Heading telemetry stale between stages")
        now = time.monotonic()
        point = status['latest_position']
        if previous is not None:
            before, old_point, count = previous
            if status['action_requests'] <= count:
                time.sleep(.4)
                continue
            speed = math.hypot(point['x']-old_point['x'],point['z']-old_point['z'])/max(now-before,.001)
            settled = settled+1 if speed < .25 else 0
            if settled >= 3:
                return (point['z'],point['x'])
        previous = now, point, status['action_requests']
        time.sleep(.4)
    raise RuntimeError("Vehicle did not settle between mission stages")
