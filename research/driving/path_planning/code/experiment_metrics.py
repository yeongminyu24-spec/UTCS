"""Compare completed simulator experiments, without connecting to a simulator."""
import math
import statistics
from collections import defaultdict
from pathlib import PureWindowsPath

from analyze_tracking import load


def number(value):
    if value in ("", None):
        return None
    result = float(value)
    if not math.isfinite(result):
        raise ValueError("NaN or infinite value")
    return result


def telemetry_metrics(rows):
    """Only moving-phase samples, including braking but excluding final arrival."""
    speeds, targets, errors = [], [], []
    stops = 0
    braking = False
    for row in rows:
        if row.get("phase") != "moving":
            braking = False
            continue
        is_stop = row.get("command") == "STOP"
        if is_stop and not braking:
            stops += 1
        braking = is_stop
        for key, values in (("speed_mps", speeds), ("target_speed_mps", targets),
                            ("cte_m", errors)):
            value = number(row.get(key))
            if value is not None:
                values.append(value)
    if not speeds:
        raise ValueError("No moving speed samples")
    return dict(mean_speed=statistics.fmean(speeds), max_speed=max(speeds),
                mean_target=statistics.fmean(targets) if targets else None,
                cte_rmse=math.sqrt(statistics.fmean(e * e for e in errors)) if errors else None,
                stops=stops if any(r.get("command") for r in rows) else None)


def collect_runs(folder):
    """Join each successful stage to its local log, even after moving the folder."""
    arrivals = folder / "arrival_times.csv"
    runs, notes = [], []
    seen, linked = set(), set()
    if arrivals.is_file():
        for index, row in enumerate(load(arrivals), 2):
            try:
                name = PureWindowsPath(row.get("telemetry_csv") or "").name
                route, stage = int(row["route"]), int(row["stage"])
                run_id = row["run_id"]
                key = (run_id, stage)
                if not run_id or key in seen:
                    raise ValueError("Missing or duplicate run ID and stage")
                planning = number(row.get("stage_planning_elapsed_s"))
                if route != 4 and planning is None:
                    planning = number(row.get("planning_elapsed_s"))
                run = dict(route=route, stage=stage, planner=row.get("planner") or "unknown",
                           target=number(row["target_speed_mps"]), run_id=run_id,
                           arrived=row["arrived_at_kst"], log=name, plan=planning,
                           drive=number(row["stage_elapsed_s"]), error=number(row["goal_error_m"]),
                           total=number(row.get("command_to_arrival_s")))
                if run["target"] is None or run["drive"] is None:
                    raise ValueError("Missing speed or duration")
            except (KeyError, ValueError, TypeError) as exc:
                notes.append(f"도착 기록 {index}행 제외 · {exc}")
                continue
            seen.add(key)
            runs.append(run)
            try:
                if not name or not (folder / name).is_file():
                    raise ValueError("연결된 주행 CSV 없음")
                linked.add(name)
                run.update(telemetry_metrics(load(folder / name)))
            except (OSError, ValueError) as exc:
                notes.append(f"도착 기록 {index}행 · 속도 분석 제외 · {exc}")

    unlinked = [p for p in folder.glob("pursuit_*.csv")
                if not p.name.endswith("_reference.csv") and p.name not in linked]
    if unlinked:
        notes.append(f"도착 기록과 연결되지 않은 로그 {len(unlinked)}개는 평균에서 제외했습니다.")
    return runs, notes


METRICS = ("plan", "drive", "mean_target", "mean_speed", "max_speed", "stops",
           "cte_rmse", "error", "total")


def group_runs(runs):
    groups = defaultdict(list)
    for row in runs:
        groups[row["route"], row["stage"], row["target"], row["planner"]].append(row)
    summary = []
    for (route, stage, target, planner), items in sorted(groups.items()):
        group = dict(route=route, stage=stage, target=target, planner=planner,
                     runs=len(items), measured=sum("mean_speed" in r for r in items))
        for key in METRICS:
            values = [r[key] for r in items if r.get(key) is not None]
            group[key] = statistics.fmean(values) if values else None
        summary.append(group)
    return summary
