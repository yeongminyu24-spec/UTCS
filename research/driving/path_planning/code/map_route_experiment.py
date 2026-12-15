"""Plan A* on a saved simulator map and drive it with the legacy or Pure Pursuit follower.

Both controllers log X/Z, speed and cross-track error against the same A* reference
under driving_logs/map_routes, so analyze_tracking.py can compare the two runs.
"""

import argparse
import csv
import json
import math
import time
from datetime import datetime
from pathlib import Path

from drive_astar_route import EDGE_MARGIN, WALL_BUFFER, drive, obstacle_grids, plan_waypoints, pose, server
from path_follower import FollowerConfig, ReferencePath
from plan_wall_route import MAP_SIZE, plot_route
from tracking_experiment import run as run_pursuit

LOG_FOLDER = Path(__file__).resolve().parents[1] / "driving_logs" / "map_routes"
LEGACY_FIELDS = ["elapsed_s", "x_m", "z_m", "speed_mps", "target_speed_mps", "cte_m", "progress_m",
                 "remaining_m", "heading_degrees", "phase", "reason", "route_index", "replans"]


class LegacyLogger:
    """drive() observer: records legacy-follower telemetry against the first planned reference."""

    def __init__(self, stream, reference, clock=time.monotonic):
        self.stream = stream
        self.writer = csv.DictWriter(stream, fieldnames=LEGACY_FIELDS)
        self.writer.writeheader()
        self.reference = reference
        self.clock = clock
        self.began = None
        self.previous = None
        self.progress = 0.0
        self.starts = []

    def __call__(self, status):
        now = self.clock()
        if self.began is None:
            self.began = now
        start = status.get("start_position")
        if start and start not in self.starts:
            self.starts.append(start)  # The server sets a new start each time a replanned route begins.
        row = {"elapsed_s": round(now - self.began, 3), "phase": status.get("phase"),
               "reason": status.get("reason"), "route_index": status.get("route_index"),
               "heading_degrees": status.get("body_heading_degrees"), "replans": max(0, len(self.starts) - 1)}
        position = status.get("latest_position") or {}
        if "x" in position and "z" in position:
            point = (position["x"], position["z"])
            self.progress, cte = self.reference.project(point, self.progress)
            # Positions refresh slower than this poll; keep the last speed until the position changes.
            if self.previous is None:
                self.previous, self.speed = (now, point), 0.0
            elif point != self.previous[1] and now > self.previous[0]:
                self.speed = math.dist(point, self.previous[1]) / (now - self.previous[0])
                self.previous = (now, point)
            elif now - self.previous[0] > 2.0:
                self.speed = 0.0  # No movement reported for 2 s.
            speed = self.speed
            row.update(x_m=point[0], z_m=point[1], speed_mps=speed, cte_m=cte, progress_m=self.progress,
                       remaining_m=self.reference.s[-1] - self.progress)
        self.writer.writerow(row)
        self.stream.flush()


def run_legacy(start, waypoints, allowed, planning, folder, label, settings):
    reference = ReferencePath([(start[1], start[0])] + [(x, z) for z, x in waypoints])
    folder.mkdir(parents=True, exist_ok=True)
    base = folder / f"legacy_{datetime.now():%Y%m%d_%H%M%S_%f}_{label}"
    base.with_suffix(".json").write_text(json.dumps(dict(settings, controller="legacy",
        reference_waypoints_xz=reference.points), indent=2), encoding="utf8")
    with base.with_name(base.name + "_reference.csv").open("x", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["x_m", "z_m"])
        writer.writerows(reference.samples)
    print(f"Tracking experiment log: {base.with_suffix('.csv')}", flush=True)
    with base.with_suffix(".csv").open("x", newline="", encoding="utf8") as stream:
        drive(start, waypoints, allowed, planning=planning, observer=LegacyLogger(stream, reference))


def run_label(map_path, goal, clearance):
    return f"{map_path.stem}_x{goal[1]:g}_z{goal[0]:g}_c{clearance:g}".replace(" ", "")


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--map", required=True, type=Path, help="Saved map loaded in the simulator")
    parser.add_argument("--goal", required=True, type=float, nargs=2, metavar=("X", "Z"))
    parser.add_argument("--controller", choices=("pure_pursuit", "legacy"), default="pure_pursuit")
    parser.add_argument("--clearance", type=float, default=WALL_BUFFER,
                        help="Allowed distance from obstacle centre lines in metres; planning adds 2 m")
    parser.add_argument("--edge-margin", type=float, default=EDGE_MARGIN, help="Blocked map border band in metres")
    parser.add_argument("--wall-length", type=float, default=40.0, help="Estimated Wall*x10 length in metres")
    parser.add_argument("--target-speed", type=float, default=5.0, help="Pure Pursuit m/s; curves may reduce it")
    parser.add_argument("--yaw-rate-gain", type=float, default=.8, help="Provisional rad/s per steering weight")
    parser.add_argument("--min-turn-radius", type=float, default=8.0, help="Provisional metres")
    parser.add_argument("--steering-sign", type=int, choices=(-1, 1), default=1)
    parser.add_argument("--recovery", choices=("auto", "off", "start", "rejoin"), default="auto")
    parser.add_argument("--logs", type=Path, default=LOG_FOLDER)
    parser.add_argument("--start", type=float, nargs=2, metavar=("X", "Z"), help="Plan-only start position")
    parser.add_argument("--plan-only", action="store_true")
    parser.add_argument("--plot", type=Path, help="Optional PNG of the planned route (plan-only)")
    args = parser.parse_args(argv)
    if args.plan_only and args.start is None:
        parser.error("--plan-only requires --start.")
    numbers = (args.clearance, args.edge_margin, args.wall_length)
    if not all(math.isfinite(v) and v >= 0 for v in numbers) or args.wall_length == 0:
        parser.error("Clearance and edge margin must be non-negative; wall length positive.")
    edge = math.ceil(args.edge_margin)
    if any(not edge <= v <= MAP_SIZE - edge for v in (*args.goal, *(args.start or ()))):
        parser.error(f"Start and goal X/Z must each be between {edge} and {MAP_SIZE - edge} m.")
    try:
        args.follower = FollowerConfig(target_speed=args.target_speed, yaw_rate_gain=args.yaw_rate_gain,
                                       min_radius=args.min_turn_radius, steering_sign=args.steering_sign)
    except ValueError as error:
        parser.error(str(error))
    return args


def main(argv=None):
    args = parse_args(argv)
    goal = tuple(reversed(args.goal))
    try:
        planning, allowed = obstacle_grids(args.map, args.wall_length, args.clearance, args.edge_margin)
        start = tuple(reversed(args.start)) if args.plan_only else pose(server())
        waypoints = plan_waypoints(start, goal, planning)
        reference = ReferencePath([(start[1], start[0])] + [(x, z) for z, x in waypoints])
        radius = reference.minimum_radius()
        print(f"A* route {reference.s[-1]:.1f} m, min corner radius {radius:.1f} m"
              f"{' (below --min-turn-radius)' if radius < args.min_turn_radius else ''},"
              f" {len(waypoints)} waypoints (X, Z):",
              [(round(x, 2), round(z, 2)) for z, x in waypoints], flush=True)
        if args.plan_only:
            if args.plot:
                plot_route(planning, [start, *waypoints], args.plot)
                print(f"Route preview: {args.plot}", flush=True)
            return
        label = run_label(args.map, goal, args.clearance)
        if args.controller == "legacy":
            settings = dict(map=str(args.map), goal_xz=args.goal, clearance_m=args.clearance,
                            edge_margin_m=args.edge_margin, wall_length_m=args.wall_length)
            run_legacy(start, waypoints, allowed, planning, args.logs, label, settings)
        else:
            run_pursuit(waypoints, allowed, args.follower, args.logs, label=label, recovery=args.recovery)
    except (OSError, KeyError, TypeError, ValueError, RuntimeError) as error:
        raise SystemExit(f"Route halted: {error}")


if __name__ == "__main__":
    main()
