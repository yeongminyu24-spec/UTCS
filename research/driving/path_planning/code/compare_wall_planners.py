"""Compare Dijkstra and A* on an image-space reconstruction of the wall test.

The screenshot supplies approximate boundaries and positions. The grid uses
pixels and cells; it is not calibrated to world coordinates or colliders.
"""
import argparse
import heapq
import itertools
import math
import statistics
import time
from pathlib import Path

CELL_PIXELS = 20
LEFT, TOP = 220, 80
ROWS = COLS = 27
START_PIXEL = (269, 573)
GOAL_PIXEL = (694, 121)
WALL_START, WALL_END = (491, 317), (594, 361)
FLOOR_CORNER = (590, 46)
FLOOR_LEFT = (37, 555)
FLOOR_TOP = (990, 169)
STEPS = (
    (-1, 0), (0, 1), (1, 0), (0, -1),
    (-1, 1), (1, 1), (1, -1), (-1, -1),
)


def cell_at(point):
    x, y = point
    return (y - TOP) // CELL_PIXELS, (x - LEFT) // CELL_PIXELS


def center_of(cell):
    row, col = cell
    return LEFT + (col + 0.5) * CELL_PIXELS, TOP + (row + 0.5) * CELL_PIXELS


def cross(origin, end, point):
    ax, ay = origin
    bx, by = end
    px, py = point
    return (bx - ax) * (py - ay) - (by - ay) * (px - ax)


def wall_distance(point):
    ax, ay = WALL_START
    bx, by = WALL_END
    px, py = point
    dx, dy = bx - ax, by - ay
    fraction = ((px - ax) * dx + (py - ay) * dy) / (dx * dx + dy * dy)
    fraction = max(0.0, min(1.0, fraction))
    return math.hypot(px - ax - fraction * dx, py - ay - fraction * dy)


def grids():
    floor = set()
    wall = set()
    for cell in itertools.product(range(ROWS), range(COLS)):
        point = center_of(cell)
        if cross(FLOOR_CORNER, FLOOR_LEFT, point) >= 0:
            continue
        if cross(FLOOR_CORNER, FLOOR_TOP, point) < 0:
            continue
        floor.add(cell)
        # Half a cell diagonal conservatively covers the sketched wall line.
        if wall_distance(point) <= CELL_PIXELS / math.sqrt(2) + 2:
            wall.add(cell)
    return floor, wall


def estimate(cell, goal):
    dr = abs(cell[0] - goal[0])
    dc = abs(cell[1] - goal[1])
    return max(dr, dc) + (math.sqrt(2) - 1) * min(dr, dc)


def search(free, start, goal, use_heuristic):
    order = itertools.count()
    best = {start: 0.0}
    parent = {}
    expanded = set()
    h = estimate(start, goal) if use_heuristic else 0.0
    queue = [(h, h, next(order), start)]

    while queue:
        _, _, _, cell = heapq.heappop(queue)
        if cell in expanded:
            continue
        expanded.add(cell)
        if cell == goal:
            path = [goal]
            while path[-1] != start:
                path.append(parent[path[-1]])
            return best[goal], len(expanded), list(reversed(path))

        row, col = cell
        for dr, dc in STEPS:
            neighbor = row + dr, col + dc
            if neighbor not in free or neighbor in expanded:
                continue
            if dr and dc and ((row + dr, col) not in free or (row, col + dc) not in free):
                continue
            cost = best[cell] + (math.sqrt(2) if dr and dc else 1.0)
            if cost >= best.get(neighbor, math.inf):
                continue
            best[neighbor] = cost
            parent[neighbor] = cell
            h = estimate(neighbor, goal) if use_heuristic else 0.0
            heapq.heappush(queue, (cost + h, h, next(order), neighbor))
    return math.inf, len(expanded), []


def plot_results(output, floor, wall, start, goal, results):
    import matplotlib.pyplot as plt
    from matplotlib.colors import ListedColormap

    fig, axes = plt.subplots(2, 2, figsize=(10, 9), layout="constrained")
    colormap = ListedColormap(["#e0e5eb", "#f7f9fc", "#253141"])
    for ax, (map_label, name, blocks, cost, count, _, path) in zip(axes.flat, results):
        cells = [
            [2 if (r, c) in blocks else int((r, c) in floor) for c in range(COLS)]
            for r in range(ROWS)
        ]
        ax.imshow(cells, cmap=colormap, vmin=0, vmax=2, interpolation="nearest")
        if path:
            ax.plot([p[1] for p in path], [p[0] for p in path], color="#1976d2", linewidth=2)
        for marker, cell, color in (("S", start, "#18654d"), ("G", goal, "#a42235")):
            ax.scatter(cell[1], cell[0], s=115, color=color, zorder=3)
            ax.text(cell[1], cell[0], marker, va="center", ha="center", color="white", zorder=4)
        ax.set_title(f"{map_label} | {name}\nCost {cost:.2f} cells | {count} selected cells")
        ax.set_xticks([])
        ax.set_yticks([])
    fig.suptitle("Screenshot-based grid comparison", fontweight="bold", fontsize=17)
    fig.supxlabel("Dark = wall  /  grey = outside visible floor  /  blue = computed path")
    fig.savefig(output, dpi=150, facecolor="white")
    plt.close(fig)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plot", type=Path, help="Optional output PNG")
    args = parser.parse_args()
    floor, wall = grids()
    start, goal = cell_at(START_PIXEL), cell_at(GOAL_PIXEL)
    assert {start, goal} <= floor - wall

    results = []
    print(f"Grid: {ROWS} x {COLS}; start {start}; goal {goal}; wall cells {len(wall)}")
    print("map,algorithm,success,cost_cells,selected_cells,median_ms")
    for label, blocks in (("Empty", set()), ("Wall", wall)):
        free = floor - blocks
        for name, informed in (("Dijkstra", False), ("A*", True)):
            cost, count, path = search(free, start, goal, informed)
            timings = []
            for _ in range(101):
                tick = time.perf_counter_ns()
                search(free, start, goal, informed)
                timings.append((time.perf_counter_ns() - tick) / 1_000_000)
            elapsed = statistics.median(timings)
            results.append((label, name, blocks, cost, count, elapsed, path))
            print(f"{label},{name},{bool(path)},{cost:.3f},{count},{elapsed:.3f}")
    assert math.isclose(results[0][3], results[1][3])
    assert math.isclose(results[2][3], results[3][3])
    assert results[2][3] > results[0][3]
    if args.plot:
        plot_results(args.plot, floor, wall, start, goal, results)


if __name__ == "__main__":
    main()

