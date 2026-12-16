"""Automatically follow an A* route for a saved simulator wall map."""

import argparse
import json
import math
import re
import time
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from plan_wall_route import MAP_SIZE, build_grid, plot_route, reached_waypoint, search

URL = "http://127.0.0.1:5000"
EDGE_MARGIN = 4
WALL_BUFFER = 6
TRACKING_TOLERANCE = 3
ARRIVAL_RADIUS = 0.85
MAX_REPLANS = 2
# Body extents (rear, front, half width) in metres along the prefab's local Z (forward) axis,
# measured from experiments/newmaptest1_yym/topdown.png at about 3 px/m (+-0.3 m); not colliders.
# Human002 is below one pixel, so a 1 m square is kept as a conservative placeholder.
BODY_FOOTPRINTS = {
    "Car005": (2.5, 3.8, 1.5),
    "Tank002": (3.8, 6.0, 1.85),  # front includes the gun barrel
    "Human002": (0.5, 0.5, 0.5),
}
# Walls lie along local X; the screenshot shows x5 walls 19.6 m long and about 0.7 m thick.
WALL_HALF_THICKNESS = 0.35
BODY_MAX_TILT = 0.01


class RouteDeviation(RuntimeError):
    pass


def footprint(name, wall_length):
    """Return (local axis, rear, front, half width) in metres for a saved prefab name.

    Wall<id>x10 is wall_length long along local X and x5 is half of it.
    Other prefabs use BODY_FOOTPRINTS along local Z.
    """
    family = name.rsplit("_", 1)[0]
    wall = re.fullmatch(r"Wall\d+x(\d+)", family)
    if wall:
        half = wall_length * int(wall.group(1)) / 20
        return "x", half, half, WALL_HALF_THICKNESS
    if family in BODY_FOOTPRINTS:
        return ("z", *BODY_FOOTPRINTS[family])
    raise ValueError(f"Unknown obstacle footprint: {name}")


def load_walls(map_path, wall_length):
    """Return every saved obstacle as ((x0, z0), (x1, z1), half_width); the grid adds clearance."""
    saved = json.loads(map_path.read_text(encoding="utf-8-sig"))
    walls = []
    for obstacle in saved["obstacles"]:
        name = obstacle["prefabName"]
        axis, rear, front, half_width = footprint(name, wall_length)
        x = obstacle["position"]["x"]
        z = obstacle["position"]["z"]
        rotation = obstacle["rotation"]
        if not all(math.isfinite(value) for value in (x, z, *rotation.values())):
            raise ValueError(f"Invalid wall transform: {name}")
        max_tilt = 1e-4 if name.startswith("Wall") else BODY_MAX_TILT
        if abs(rotation["x"]) > max_tilt or abs(rotation["z"]) > max_tilt:
            raise ValueError(f"Unsupported tilted obstacle: {name}")
        yaw = 2 * math.atan2(rotation["y"], rotation["w"])
        # Unity yaw maps local X to (cos, -sin) and local Z (forward) to (sin, cos) in world X-Z.
        dx, dz = (math.cos(yaw), -math.sin(yaw)) if axis == "x" else (math.sin(yaw), math.cos(yaw))
        walls.append(((x - dx * rear, z - dz * rear), (x + dx * front, z + dz * front), half_width))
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
                follow_waypoints(start, waypoints, free, observer=observer)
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


def obstacle_grids(map_path, wall_length, clearance=WALL_BUFFER, edge_margin=EDGE_MARGIN):
    """Return (planning, allowed) grids; planning keeps 2 m more clearance than driving allows."""
    walls = load_walls(map_path, wall_length)
    planning = build_grid(clearance + 2, walls, edge_clearance=edge_margin)
    allowed = build_grid(clearance, walls, edge_clearance=edge_margin)
    return planning, allowed


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--map", required=True, type=Path, help="Saved map loaded in the simulator")
    parser.add_argument("--start", type=float, nargs=2, metavar=("X", "Z"),
                        help="Required with --plan-only; live runs default to the received position")
    parser.add_argument("--goal", required=True, type=float, nargs=2, action="append", metavar=("X", "Z"),
                        help="Repeat to visit several goals in order")
    parser.add_argument("--wall-length", type=float, default=40.0, help="Estimated Wall*x10 length in metres")
    parser.add_argument("--clearance", type=float, default=WALL_BUFFER,
                        help="Allowed distance from obstacle footprints in metres; planning adds 2 m")
    parser.add_argument("--edge-margin", type=float, default=EDGE_MARGIN,
                        help="Blocked band along the map border in metres")
    parser.add_argument("--plan-only", action="store_true")
    parser.add_argument("--plot", type=Path, help="Optional PNG of the planned route (plan-only)")
    args = parser.parse_args()
    if args.plan_only and args.start is None:
        parser.error("--plan-only requires --start.")
    coords = [value for goal in args.goal for value in goal] + list(args.start or ())
    if not all(math.isfinite(v) and v >= 0 for v in (args.clearance, args.edge_margin)):
        parser.error("Clearance and edge margin must be finite and non-negative.")
    edge = math.ceil(args.edge_margin)
    if any(not edge <= value <= MAP_SIZE - edge for value in coords):
        parser.error(f"Start and goal X/Z must each be between {edge} and {MAP_SIZE - edge} m.")
    if not math.isfinite(args.wall_length) or args.wall_length <= 0:
        parser.error("Wall length must be finite and positive.")
    start = tuple(reversed(args.start)) if args.start else None
    goals = [tuple(reversed(goal)) for goal in args.goal]

    try:
        planning, allowed = obstacle_grids(args.map, args.wall_length, args.clearance, args.edge_margin)
        route = [start] if start else []
        for number, goal in enumerate(goals, 1):
            if not args.plan_only and (start is None or number > 1):
                start = pose(server())
            waypoints = plan_waypoints(start, goal, planning)
            print(f"Goal {number}/{len(goals)} A* waypoints (X, Z):",
                  [(round(x, 2), round(z, 2)) for z, x in waypoints], flush=True)
            route.extend(waypoints)
            if args.plan_only:
                start = goal
            else:
                drive(start, waypoints, allowed, planning=planning)
        if args.plot and args.plan_only:
            plot_route(planning, route, args.plot)
            print(f"Route preview: {args.plot}", flush=True)
    except (OSError, KeyError, TypeError, ValueError, RuntimeError) as error:
        parser.exit(1, f"Route halted: {error}\n")


if __name__ == "__main__":
    main()
