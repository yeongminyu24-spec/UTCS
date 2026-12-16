"""Plan an X-Z grid route around the walls traced in the current test screenshot."""

import argparse
import json
import math
from pathlib import Path

from compare_wall_planners import search

MAP_SIZE = 300
WAYPOINT_RADIUS = 1.75
WAYPOINT_OVERSHOOT = 4.0
PIXEL_ORIGIN = (10, 911)
PIXELS_PER_METRE = 901 / MAP_SIZE
WALL_TRACES = (
    ((1, 350), (121, 350)),
    ((109, 338), (110, 494)),
    ((110, 448), (232, 448)),
    ((207, 448), (207, 567)),
    ((209, 513), (331, 513)),
    ((331, 502), (331, 623)),
    ((312, 621), (432, 621)),
    ((417, 619), (537, 619)),
)


def world_point(pixel):
    return (
        (pixel[0] - PIXEL_ORIGIN[0]) / PIXELS_PER_METRE,
        (PIXEL_ORIGIN[1] - pixel[1]) / PIXELS_PER_METRE,
    )


def footprint_distance(point, segment, half_width=0.0):
    """Distance from an X-Z point to a rectangle spanning segment with the given half width."""
    (x0, z0), (x1, z1) = segment
    dx, dz = x1 - x0, z1 - z0
    length = math.hypot(dx, dz)
    px, pz = point[0] - (x0 + x1) / 2, point[1] - (z0 + z1) / 2
    if not length:
        along, across = 0.0, math.hypot(px, pz)
    else:
        along = abs(px * dx + pz * dz) / length - length / 2
        across = abs(px * dz - pz * dx) / length - half_width
    return math.hypot(max(along, 0.0), max(across, 0.0))


def build_grid(clearance, wall_segments=None, *, edge_clearance=None):
    """Return traversable (z, x) cells at one-metre spacing.

    Each obstacle is ((x0, z0), (x1, z1)) or ((x0, z0), (x1, z1), half_width).
    """
    margin = math.ceil(clearance if edge_clearance is None else edge_clearance)
    free = {
        (z, x)
        for z in range(margin, MAP_SIZE - margin + 1)
        for x in range(margin, MAP_SIZE - margin + 1)
    }
    radius = clearance + math.sqrt(0.5)
    if wall_segments is None:
        wall_segments = (tuple(map(world_point, trace)) for trace in WALL_TRACES)
    for start, end, *rest in wall_segments:
        half_width = rest[0] if rest else 0.0
        reach = radius + half_width
        (x0, z0), (x1, z1) = start, end
        for z in range(math.floor(min(z0, z1) - reach), math.ceil(max(z0, z1) + reach) + 1):
            for x in range(math.floor(min(x0, x1) - reach), math.ceil(max(x0, x1) + reach) + 1):
                if footprint_distance((x, z), (start, end), half_width) <= radius:
                    free.discard((z, x))
    return free


def reached_waypoint(point, origin, target):
    if math.dist(point, target) <= WAYPOINT_RADIUS:
        return True
    dx, dz = target[0] - origin[0], target[1] - origin[1]
    length = math.hypot(dx, dz)
    if not length:
        return False
    offset_x, offset_z = point[0] - target[0], point[1] - target[1]
    ahead = (offset_x * dx + offset_z * dz) / length
    sideways = abs(offset_x * dz - offset_z * dx) / length
    return 0 <= ahead <= WAYPOINT_OVERSHOOT and sideways <= WAYPOINT_RADIUS


def turning_points(path):
    points = path[:1]
    previous_direction = None
    for first, second in zip(path, path[1:]):
        direction = (second[0] - first[0], second[1] - first[1])
        if previous_direction is not None and direction != previous_direction:
            points.append(first)
        previous_direction = direction
    if len(path) > 1:
        points.append(path[-1])
    return [{"x": x, "z": z} for z, x in points]


def plot_route(free, path, output):
    import matplotlib.pyplot as plt
    from matplotlib.colors import ListedColormap

    grid = [[int((z, x) in free) for x in range(MAP_SIZE + 1)] for z in range(MAP_SIZE + 1)]
    fig, ax = plt.subplots(figsize=(7.5, 7.5), layout="constrained")
    ax.imshow(grid, origin="lower", extent=(-0.5, 300.5, -0.5, 300.5),
              cmap=ListedColormap(["#374151", "#f4f6f8"]), interpolation="nearest")
    z, x = zip(*path)
    ax.plot([x[0], x[-1]], [z[0], z[-1]], "--", color="#a84d1c", label="Direct line")
    ax.plot(x, z, color="#1768b1", linewidth=2.4, label="A* route")
    ax.scatter([x[0], x[-1]], [z[0], z[-1]], color=["#168351", "#87246d"], zorder=3)
    ax.annotate("Start", (x[0], z[0]), xytext=(6, 6), textcoords="offset points")
    ax.annotate("Goal", (x[-1], z[-1]), xytext=(6, 6), textcoords="offset points")
    ax.set(xlim=(0, MAP_SIZE), ylim=(0, MAP_SIZE), xlabel="X (m)", ylabel="Z (m)",
           title="A* route on the traced obstacle grid")
    ax.legend(loc="upper right")
    fig.savefig(output, dpi=150)
    plt.close(fig)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--start", type=float, nargs=2, metavar=("X", "Z"), required=True)
    parser.add_argument("--goal", type=float, nargs=2, metavar=("X", "Z"), required=True)
    parser.add_argument("--clearance", type=float, default=4.0, help="Buffer from wall trace in metres")
    parser.add_argument("--plot", type=Path, help="Optional route preview PNG")
    args = parser.parse_args()
    if not math.isfinite(args.clearance) or args.clearance < 0:
        parser.error("--clearance must be finite and nonnegative")
    free = build_grid(args.clearance)
    cells = []
    for label, (x, z) in (("start", args.start), ("goal", args.goal)):
        if not (0 <= x <= MAP_SIZE and 0 <= z <= MAP_SIZE):
            parser.error(f"{label} is outside the map")
        cell = (round(z), round(x))
        if cell not in free:
            parser.error(f"{label} is on a blocked cell")
        cells.append(cell)
    distance, expanded, path = search(free, *cells, use_heuristic=True)
    if not path:
        parser.exit(1, "No traversable grid route found.\n")
    if args.plot:
        plot_route(free, path, args.plot)
    print(json.dumps({"distance_m": round(distance, 2), "expanded_cells": expanded,
                      "waypoints": turning_points(path)}, indent=2))


if __name__ == "__main__":
    main()
