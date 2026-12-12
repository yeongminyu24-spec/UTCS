"""Automatically follow an A* route for a saved simulator wall map."""

import argparse
import json
import math
import time
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from plan_wall_route import MAP_SIZE, build_grid, reached_waypoint, search

URL = "http://127.0.0.1:5000"
EDGE_MARGIN = 4
WALL_BUFFER = 6
TRACKING_TOLERANCE = 3
ARRIVAL_RADIUS = 0.85
MAX_REPLANS = 2


class RouteDeviation(RuntimeError):
    pass


def load_walls(map_path, wall_length):
    saved = json.loads(map_path.read_text(encoding="utf-8-sig"))
    walls = []
    for obstacle in saved["obstacles"]:
        name = obstacle["prefabName"]
        if not name.startswith("Wall001x10"):
            raise ValueError(f"Unknown obstacle footprint: {name}")
        x = obstacle["position"]["x"]
        z = obstacle["position"]["z"]
        rotation = obstacle["rotation"]
        if not all(math.isfinite(value) for value in (x, z, *rotation.values())):
            raise ValueError(f"Invalid wall transform: {name}")
        if abs(rotation["x"]) > 1e-4 or abs(rotation["z"]) > 1e-4:
            raise ValueError(f"Unsupported tilted wall: {name}")
        yaw = 2 * math.atan2(rotation["y"], rotation["w"])
        dx, dz = math.cos(yaw) * wall_length / 2, -math.sin(yaw) * wall_length / 2
        walls.append(((x - dx, z - dz), (x + dx, z + dz)))
    return walls


def cell_at(point):
    return tuple(map(round, point))


def line_clear(start, end, free):
    steps = max(1, math.ceil(math.dist(start, end) * 5))
    previous = cell_at(start)
    for step in range(steps + 1):
        cell = cell_at(tuple(a + (b - a) * step / steps for a, b in zip(start, end)))
        if cell not in free or (previous[0], cell[1]) not in free or (cell[0], previous[1]) not in free:
            return False
        previous = cell
    return True


def interpolate(start, end, fraction):
    return tuple(a + (b - a) * fraction for a, b in zip(start, end))


def smooth_corners(start, waypoints, free):
    points = [start, *waypoints]
    result = []
    for before, corner, after in zip(points, points[1:], points[2:]):
        incoming = math.dist(before, corner)
        outgoing = math.dist(corner, after)
        trim = min(4.5, incoming * 0.35, outgoing * 0.35)
        while trim >= 1.5:
            entry = interpolate(corner, before, trim / incoming)
            exit_point = interpolate(corner, after, trim / outgoing)
            curve = [
                interpolate(interpolate(entry, corner, i / 5),
                            interpolate(corner, exit_point, i / 5), i / 5)
                for i in range(6)
            ]
            if all(line_clear(a, b, free) for a, b in zip(curve, curve[1:])):
                result.extend(curve)
                break
            trim /= 2
        else:
            result.append(corner)
    return [*result, waypoints[-1]] if waypoints else []


def plan_waypoints(start, goal, free):
    start_cell, goal_cell = cell_at(start), cell_at(goal)
    if start_cell not in free or goal_cell not in free:
        raise ValueError("Start or goal is in a blocked cell.")
    _, _, path = search(free, start_cell, goal_cell, use_heuristic=True)
    if not path:
        raise ValueError("A* found no traversable path.")

    candidates = [*path, goal]
    initial_position = start
    waypoints = []
    while candidates:
        for index in range(len(candidates) - 1, -1, -1):
            target = candidates[index]
            if line_clear(start, target, free):
                if target != start:
                    waypoints.append(target)
                start = target
                candidates = candidates[index + 1:]
                break
        else:
            raise ValueError("Could not join the input coordinates to the route.")
    return smooth_corners(initial_position, waypoints, free)


def server(endpoint="/", payload=None):
    data = json.dumps(payload).encode() if payload is not None else None
    request = Request(URL + endpoint, data=data, headers={"Content-Type": "application/json"})
    try:
        with urlopen(request, timeout=4) as response:
            return json.load(response)
    except HTTPError as error:
        raise RuntimeError(f"{endpoint}: {error.read().decode().strip()}") from error


def pose(status):
    p = status["latest_position"]
    if p is None or not status["heading_fresh"]:
        raise RuntimeError("Enable Tracking Mode and Log Mode, then start the simulator.")
    return (p["z"], p["x"])


def segment_distance(point, start, end):
    delta = tuple(b - a for a, b in zip(start, end))
    squared_length = sum(d * d for d in delta)
    if not squared_length:
        return math.dist(point, start)
    fraction = sum((p - a) * d for p, a, d in zip(point, start, delta)) / squared_length
    fraction = min(1.0, max(0.0, fraction))
    return math.dist(point, tuple(a + fraction * d for a, d in zip(start, delta)))


def follow_waypoints(start, waypoints, free, *, control_profile=None, steering_sign=1, observer=None):
    status = server()
    current = pose(status)
    if status["phase"] not in {"idle", "stopped"}:
        raise RuntimeError("A drive is already active.")
    if math.dist(start, current) > 0.85:
        raise RuntimeError(f"Start must match the vehicle position X={current[1]}, Z={current[0]}")

    if not waypoints:
        print("Route complete.", flush=True)
        return
    if not line_clear(current, waypoints[0], free):
        raise RuntimeError("The first segment is blocked from the current position.")

    height = status["latest_position"]["y"]
    payload = {"waypoints": [{"x": x, "y": height, "z": z} for z, x in waypoints]}
    if control_profile is not None:
        payload.update(control_profile=control_profile, steering_sign=steering_sign)
    armed = False
    try:
        response = server("/drive_route", payload)
        armed = True
        if control_profile is not None and response.get("control_profile") != control_profile:
            raise RuntimeError("Restart simulator_movement_test.py to load the updated road controller.")
        if response.get("route_size") != len(waypoints):
            raise RuntimeError("Server did not accept the entire route.")

        previous_index = None
        last_request_count = status["action_requests"]
        last_action = time.monotonic()
        while True:
            time.sleep(0.3)
            status = server()
            if observer is not None:
                observer(status)
            if status["phase"] == "stopped" and status["reason"] != "destination reached":
                raise RuntimeError(status["reason"])
            if status["phase"] not in {"armed", "moving", "stopped"}:
                raise RuntimeError("Simulator reset during the route.")

            index = status["route_index"]
            if not 0 <= index < len(waypoints) or status["route_size"] != len(waypoints):
                raise RuntimeError("Server route changed during the drive.")
            point = pose(status)
            origin = current if index == 0 else waypoints[index - 1]
            target = waypoints[index]
            switching = index != previous_index
            approaching_next = (
                index + 1 < len(waypoints)
                and reached_waypoint(point, origin, target)
                and line_clear(point, waypoints[index + 1], free)
            )
            if cell_at(point) not in free:
                raise RuntimeError(f"Vehicle entered a blocked area at X={point[1]}, Z={point[0]}.")
            if (switching and not line_clear(point, target, free)) or (
                segment_distance(point, origin, target) > TRACKING_TOLERANCE and not approaching_next
            ):
                raise RouteDeviation(f"Vehicle left the route at X={point[1]}, Z={point[0]}.")
            if switching:
                print(f"Leg {index + 1}/{len(waypoints)}: X={target[1]}, Z={target[0]}", flush=True)
                previous_index = index
            if status["phase"] == "stopped":
                if index != len(waypoints) - 1 or math.dist(point, waypoints[-1]) > ARRIVAL_RADIUS:
                    raise RuntimeError("Vehicle stopped before reaching the final destination.")
                armed = False
                break
            if status["action_requests"] != last_request_count:
                last_action = time.monotonic()
                last_request_count = status["action_requests"]
            if time.monotonic() - last_action > 5:
                raise RuntimeError("Simulator stopped requesting movement commands.")
    finally:
        if armed:
            try:
                server("/stop", {})
            except (OSError, RuntimeError) as error:
                print(f"Could not confirm stop: {error}", flush=True)
    print("Route complete.", flush=True)


def drive(start, waypoints, free, *, planning=None, control_profile=None, steering_sign=1, observer=None):
    planning = free if planning is None else planning
    for attempt in range(MAX_REPLANS + 1):
        try:
            if control_profile is None:
                follow_waypoints(start, waypoints, free)
            else:
                follow_waypoints(start, waypoints, free, control_profile=control_profile, steering_sign=steering_sign, observer=observer)
        except RouteDeviation as error:
            if attempt == MAX_REPLANS:
                raise RuntimeError(f"{error} Automatic replanning limit reached.") from error
            time.sleep(1.0)
            status = server()
            if status["phase"] != "stopped":
                raise RuntimeError("Cannot confirm the vehicle stopped before replanning.") from error
            start = pose(status)
            goal = waypoints[-1]
            waypoints = plan_waypoints(start, goal, planning)
            print(
                f"{error} Replanning from X={start[1]}, Z={start[0]} "
                f"({attempt + 1}/{MAX_REPLANS}).",
                flush=True,
            )
        else:
            return


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--map", required=True, type=Path, help="Saved map loaded in the simulator")
    parser.add_argument("--start", required=True, type=float, nargs=2, metavar=("X", "Z"))
    parser.add_argument("--goal", required=True, type=float, nargs=2, metavar=("X", "Z"))
    parser.add_argument("--wall-length", type=float, default=40.0, help="Estimated wall length in metres")
    parser.add_argument("--plan-only", action="store_true")
    args = parser.parse_args()
    coords = (*args.start, *args.goal)
    if any(not EDGE_MARGIN <= value <= MAP_SIZE - EDGE_MARGIN for value in coords):
        parser.error("Start and goal X/Z must each be between 4 and 296 m.")
    if not math.isfinite(args.wall_length) or args.wall_length <= 0:
        parser.error("Wall length must be finite and positive.")
    start, goal = tuple(reversed(args.start)), tuple(reversed(args.goal))

    try:
        walls = load_walls(args.map, args.wall_length)
        planning = build_grid(WALL_BUFFER + 2, walls, edge_clearance=EDGE_MARGIN)
        waypoints = plan_waypoints(start, goal, planning)
        print("A* waypoints (X, Z):", [(round(x, 2), round(z, 2)) for z, x in waypoints], flush=True)
        if not args.plan_only:
            allowed = build_grid(WALL_BUFFER, walls, edge_clearance=EDGE_MARGIN)
            drive(start, waypoints, allowed, planning=planning)
    except (OSError, KeyError, TypeError, ValueError, RuntimeError) as error:
        parser.exit(1, f"Route halted: {error}\n")


if __name__ == "__main__":
    main()
