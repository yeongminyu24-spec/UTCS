"""Time the three existing searches on the same static Country Road grids."""
import math
import statistics
import time

from compare_wall_planners import search as grid_search
from drive_country_road import ROAD_START, centerline, detour_corridor, planning_grid
from hybrid_astar import search as hybrid_search


def search_once(planner, points, free):
    start, goal = points[0], points[-1]
    if planner == "hybrid_astar":
        first = math.atan2(points[1][1] - start[1], points[1][0] - start[0])
        last = math.atan2(goal[1] - points[-2][1], goal[0] - points[-2][0])
        result = hybrid_search(start, goal, free, heading=first, goal_heading=last)
        return result.points, result.expanded

    _, count, path = grid_search(free, tuple(map(round, start)), tuple(map(round, goal)),
                                 use_heuristic=planner == "astar")
    if not path:
        raise ValueError("No grid path")
    return path, count


def benchmark(repeats):
    """Measure only search, excluding map I/O, smoothing and simulator time."""
    results = []
    for route in (1, 2, 3):
        points, free = detour_corridor(centerline(route, ROAD_START))
        grid = planning_grid(points, free)
        for planner in ("dijkstra", "astar", "hybrid_astar"):
            durations = []
            result = dict(route=route, planner=planner, repeats=repeats, status="OK")
            try:
                for _ in range(repeats):
                    start = time.perf_counter()
                    path, count = search_once(planner, points, grid)
                    durations.append(time.perf_counter() - start)
                length = sum(math.dist(a, b) for a, b in zip(path, path[1:]))
                result.update(search_ms=statistics.median(durations) * 1000,
                              length_m=length, expanded=count)
            except ValueError as exc:
                result.update(status=str(exc), repeats=len(durations))
            results.append(result)
            print(f"Route {route} / {planner} / {result['status']}", flush=True)
    return results
