"""Country Road game map only. Preview by default, using the local simulator bridge."""
import argparse
import csv
import json
import math
import time
from pathlib import Path
from path_follower import FollowerConfig, ReferencePath
from tracking_experiment import run as run_tracking
from route_mission import stages as mission_stages, wait_for_stop
from arrival_times import ArrivalRecorder
from hybrid_astar import search as hybrid_search

from drive_astar_route import EDGE_MARGIN, line_clear, plan_waypoints, pose, segment_distance, server
from plan_wall_route import MAP_SIZE

MAP = Path(__file__).resolve().parents[1] / "maps" / "Country-Road-editable-structures.map"
REFERENCE = (27.23, 59.35)  # Internal coordinates are (Z, X).
ROAD_START = (80, 35)


def centerline(number, start):
    on_road = math.dist(start, ROAD_START) <= 2
    if not on_road and math.dist(start, REFERENCE) > 2:
        raise ValueError("Unexpected spawn. Check the Country Road map and reset the game.")
    roads = []
    for i in range(1, number + 1):
        path = MAP.with_suffix("") / "route_study" / f"route_{i:02}.csv"
        with path.open(encoding="utf-8-sig", newline="") as source:
            roads.append([(float(p["z_m"]), float(p["x_m"])) for p in csv.DictReader(source)])
    points = [start, (57, 29), (69, 24), (76, 26), *roads[0][3:]]
    if on_road:
        points = [start, *roads[0][4:]]
    for branch in roads[1:]:
        points = points[:points.index(branch[0])] + branch
    a, b = points[-2:]
    fraction = min([1.0] + [(MAP_SIZE - EDGE_MARGIN - u)/(v-u) if v > u
                            else (EDGE_MARGIN - u)/(v-u) for u, v in zip(a, b) if u != v])
    points[-1] = tuple(u + fraction*(v-u) for u, v in zip(a, b))
    return points


def corridor(points):
    cells = set()
    for a, b in zip(points, points[1:]):
        ranges = [range(max(EDGE_MARGIN, math.floor(min(u, v))-4),
                        min(MAP_SIZE-EDGE_MARGIN, math.ceil(max(u, v))+4)+1)
                  for u, v in zip(a, b)]
        for z in ranges[0]:
            for x in ranges[1]:
                if segment_distance((z, x), a, b) <= 4:
                    cells.add((z, x))
    data = json.loads(MAP.read_text(encoding="utf-8-sig"))
    for obj in data["obstacles"]:
        p = obj["position"]
        for z in range(round(p["z"])-4, round(p["z"])+5):
            for x in range(round(p["x"])-4, round(p["x"])+5):
                if math.hypot(z-p["z"], x-p["x"]) <= 3 + math.sqrt(.5):
                    cells.discard((z, x))
    return cells


def planning_grid(points, free):
    interior = {(z, x) for z, x in free
                if all((z+dz, x+dx) in free for dz, dx in ((0, 1), (0, -1), (1, 0), (-1, 0)))}
    # Permit arrival/departure at map-edge goals without opening new free cells.
    interior.update(cell for cell in free if min(math.dist(cell,points[0]),math.dist(cell,points[-1]))<=1.5)
    return interior


def route_plan(points, free):
    interior=planning_grid(points,free)
    path = plan_waypoints(points[0], points[-1], interior)
    if not all(line_clear(a, b, free) for a, b in zip([points[0]] + path, path)):
        raise ValueError("Smoothed route outside the estimated corridor")
    return path, interior


def detour_corridor(points):
    config = json.loads((MAP.with_suffix("") / "rock_detour" / "assumptions.json").read_text(encoding="utf-8"))
    entry = [(float(z), float(x)) for x, z in config["entry_xz"]]
    center = (float(config["blocked_z"]), float(config["blocked_x"]))
    radius = float(config["radius_m"])
    if not math.isfinite(radius) or radius <= 0 or not all(
        math.isfinite(v) for p in [center, *entry] for v in p
    ):
        raise ValueError("Invalid detour configuration")
    if math.dist(points[0], ROAD_START) > 2:
        points = [points[0], *entry, *points[4:]]
    free = {cell for cell in corridor(points) if math.dist(cell, center) > radius}
    return points, free


def selected_plan(points, free, args, heading=None):
    if getattr(args,"planner","astar") == "astar":
        return route_plan(points,free)
    if heading is None:
        heading=math.atan2(points[1][1]-points[0][1],points[1][0]-points[0][0])
    goal_heading=math.atan2(points[-1][1]-points[-2][1],points[-1][0]-points[-2][0])
    interior=planning_grid(points,free)
    result=hybrid_search(points[0],points[-1],interior,args.min_turn_radius,
                         heading=heading,goal_heading=goal_heading)
    # Preserve arc samples. Coarser chords can cut into a blocked grid corner.
    path=result.points[1:]
    if not all(line_clear(a,b,free) for a,b in zip([points[0]]+path,path)):
        raise ValueError("Hybrid reference chord crosses blocked cells")
    print(f"Hybrid A*: expanded {result.expanded} poses, minimum primitive radius {args.min_turn_radius:g} m")
    return path,interior


def run_mission(args, start, heading=None, *, command_started=None):
    planning_started=time.monotonic()
    if args.controller != "pure_pursuit":
        raise ValueError("Route 4 requires --controller pure_pursuit")
    config=FollowerConfig(target_speed=args.target_speed,yaw_rate_gain=args.yaw_rate_gain,
                          min_radius=args.min_turn_radius,steering_sign=args.steering_sign)
    references=mission_stages([centerline(i,start) for i in (1,2,3)])
    plans=[];stage_planning={}
    for index,points in enumerate(references):
        stage_started=time.monotonic()
        if args.detour and index==0:
            points,free=detour_corridor(points)
        else:
            free=corridor(points)
        path,_=selected_plan(points,free,args,heading if index==0 else None)
        ref=ReferencePath([(x,z) for z,x in [points[0]]+path])
        radius=ref.minimum_radius()
        print(f"Stage {index+1}/3: goal X={path[-1][1]:.2f} Z={path[-1][0]:.2f}; {ref.s[-1]:.1f} m; sampled radius {radius:.2f} m")
        if radius+1e-3<config.min_radius:
            print("Tight reference bend: turn-radius feasibility is unverified.")
            if args.strict_radius:raise ValueError("Mission stage below configured minimum turn radius")
        plans.append((path,free))
        stage_planning[index+1]=time.monotonic()-stage_started
    planning_elapsed=time.monotonic()-planning_started
    if not args.play:
        print("Mission preview only: north -> east -> south. No game connection.")
        return
    arrivals=ArrivalRecorder(MAP.parents[1]/"driving_logs"/"arrival_times.csv",4,
        command_started=command_started,planning_elapsed_s=planning_elapsed,
        stage_planning_s=stage_planning,planner=getattr(args,'planner','astar'))
    for index,(path,free) in enumerate(plans):
        print(f"Starting mission stage {index+1}/3")
        label=f"mission4_stage{index+1}"
        if getattr(args,"planner","astar")=="hybrid_astar":label="hybrid_astar_"+label
        run_tracking(path,free,config,MAP.parents[1]/"driving_logs",label=label,
                     arrivals=arrivals,stage=index+1,goal=index+1,recovery=getattr(args,"recovery","auto"))
        wait_for_stop(server)
    print("Mission 4 complete: all three destinations reached and stopped.")


def main():
    command_started=time.monotonic()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--route", type=int, choices=(1, 2, 3, 4), required=True)
    parser.add_argument("--play", action="store_true", help="Run in the local game session")
    parser.add_argument("--detour", action="store_true", help="Avoid the provisional rock exclusion area")
    parser.add_argument("--steering-sign", type=int, choices=(-1, 1), default=1)
    parser.add_argument("--start", nargs=2, type=float, metavar=("X", "Z"), help="Preview start only; live mode uses received position")
    parser.add_argument("--controller", choices=("pure_pursuit",), default="pure_pursuit")
    parser.add_argument("--target-speed", type=float, default=5.0, help="m/s; curve/braking limits may reduce actual target")
    parser.add_argument("--yaw-rate-gain", type=float, default=.8, help="Provisional rad/s per unit steering weight")
    parser.add_argument("--min-turn-radius", type=float, default=8.0, help="Provisional metres; requires measurement")
    parser.add_argument("--strict-radius", action="store_true", help="Reject reference with radius below configured minimum")
    parser.add_argument("--planner", choices=("astar","hybrid_astar"), default="astar")
    parser.add_argument("--recovery", choices=("auto","off","start","rejoin"), default="auto")
    args = parser.parse_args()
    try:
        live_status=server() if args.play else None
        start = pose(live_status) if args.play else tuple(reversed(args.start)) if args.start else REFERENCE
        if args.route==4:
            run_mission(args,start,math.radians(live_status["body_heading_degrees"]) if live_status else None,command_started=command_started)
            return
        planning_started=time.monotonic()
        points = centerline(args.route, start)
        if args.detour:
            points, free = detour_corridor(points)
            print("Using provisional rock detour (unverified terrain boundaries).")
        else:
            free = corridor(points)
        heading=math.radians(live_status["body_heading_degrees"]) if live_status else None
        path, interior = selected_plan(points, free, args, heading)
        z, x = path[-1]
        print(f"Route {args.route}: {len(path)} waypoints, goal X={x:.2f} Z={z:.2f}")
        if args.controller == "pure_pursuit":
            config=FollowerConfig(target_speed=args.target_speed, yaw_rate_gain=args.yaw_rate_gain,
                                  min_radius=args.min_turn_radius, steering_sign=args.steering_sign)
            reference=ReferencePath([(x,z) for z,x in [start]+path])
            radius=reference.minimum_radius()
            print(f"Pure Pursuit: {args.target_speed:g} m/s requested; 1 m reference spacing; minimum sampled path radius {radius:.2f} m")
            if radius+1e-3<config.min_radius:
                print("Reference has tight bends. LPP smoothing and collision checks are required for radius feasibility.")
                if args.strict_radius:
                    raise ValueError("Reference below configured minimum turn radius")
            if args.play:
                planning_elapsed=time.monotonic()-planning_started
                arrivals=ArrivalRecorder(MAP.parents[1]/"driving_logs"/"arrival_times.csv",args.route,
                    command_started=command_started,planning_elapsed_s=planning_elapsed,
                    stage_planning_s={1:planning_elapsed},planner=args.planner)
                label="hybrid_astar" if args.planner=="hybrid_astar" else None
                run_tracking(path, free, config, MAP.parents[1]/"driving_logs",arrivals=arrivals,goal=args.route,label=label,recovery=args.recovery)
            else:
                print("Preview only. No game connection.")
            return
    except (OSError, RuntimeError, ValueError, KeyError) as exc:
        parser.exit(1, f"Route halted: {exc}\n")


if __name__ == "__main__":
    main()
