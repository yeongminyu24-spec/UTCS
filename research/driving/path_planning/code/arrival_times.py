"""Append successful goal arrival timings to one CSV across experiments."""
import csv
import math
import time
import uuid
from datetime import datetime, timedelta, timezone

FIELDS = ['run_id', 'arrived_at_kst', 'route', 'stage', 'goal', 'target_speed_mps',
          'stage_elapsed_s', 'total_elapsed_s', 'goal_x_m', 'goal_z_m',
          'arrival_x_m', 'arrival_z_m', 'goal_error_m', 'telemetry_csv']


def initialize(path):
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.exists() or path.stat().st_size == 0:
        with path.open('a', newline='', encoding='utf-8') as stream:
            csv.writer(stream).writerow(FIELDS)


class ArrivalRecorder:
    def __init__(self, path, route):
        self.path = path
        self.route = route
        self.run_id = uuid.uuid4().hex
        self.began = None
        self.recorded = set()

    def start_stage(self):
        now = time.monotonic()
        if self.began is None:
            self.began = now
        return now

    def record(self, stage, goal, started, speed, target, status, telemetry):
        if status['phase'] != 'stopped' or status['reason'] != 'destination reached':
            return False
        if stage in self.recorded:
            return False
        point = status['latest_position']
        error = math.hypot(point['x']-target[1], point['z']-target[0])
        if error > .85:
            raise ValueError('Arrival reported outside goal tolerance')
        now = time.monotonic()
        if self.began is None:
            raise ValueError('Timer was not started')
        initialize(self.path)
        row = dict(zip(FIELDS, [self.run_id, datetime.now(timezone(timedelta(hours=9))).isoformat(timespec='milliseconds'),
            self.route, stage, goal, speed, round(now-started,3), round(now-self.began,3),
            target[1], target[0], point['x'], point['z'], round(error,4), str(telemetry)]))
        with self.path.open('a', newline='', encoding='utf-8') as stream:
            csv.DictWriter(stream, fieldnames=FIELDS).writerow(row)
            stream.flush()
        self.recorded.add(stage)
        print(f"Goal {goal} arrived: stage {row['stage_elapsed_s']:.3f} s / total {row['total_elapsed_s']:.3f} s -> {self.path}")
        return True
