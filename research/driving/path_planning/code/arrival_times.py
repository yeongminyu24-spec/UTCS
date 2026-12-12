"""Append successful goal arrival timings to one CSV across experiments."""
import csv
import math
import time
import uuid
import os
import shutil
import tempfile
from datetime import datetime, timedelta, timezone

OLD_FIELDS = ['run_id', 'arrived_at_kst', 'route', 'stage', 'goal', 'target_speed_mps',
          'stage_elapsed_s', 'total_elapsed_s', 'goal_x_m', 'goal_z_m',
          'arrival_x_m', 'arrival_z_m', 'goal_error_m', 'telemetry_csv']
FIELDS = OLD_FIELDS + ['planner', 'planning_elapsed_s', 'stage_planning_elapsed_s', 'command_to_arrival_s']


def initialize(path):
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.exists() or path.stat().st_size == 0:
        with path.open('a', newline='', encoding='utf-8') as stream:
            csv.writer(stream).writerow(FIELDS)
        return
    with path.open(encoding='utf-8-sig', newline='') as stream:
        reader=csv.DictReader(stream)
        if reader.fieldnames == FIELDS:
            return
        if reader.fieldnames != OLD_FIELDS:
            raise ValueError('Unexpected arrival CSV schema; original file was left unchanged')
        rows=list(reader)
    if any(None in row for row in rows):
        raise ValueError('Arrival CSV has malformed rows; original file was left unchanged')
    backup=path.with_name(path.stem+'.before_planning_'+uuid.uuid4().hex[:8]+path.suffix)
    shutil.copy2(path,backup)
    temporary=None
    try:
        with tempfile.NamedTemporaryFile(mode='w',newline='',encoding='utf-8',dir=path.parent,delete=False) as stream:
            temporary=stream.name
            writer=csv.DictWriter(stream,fieldnames=FIELDS)
            writer.writeheader();writer.writerows(rows)
        os.replace(temporary,path)
    finally:
        if temporary and os.path.exists(temporary):os.unlink(temporary)
    print(f'Arrival CSV schema updated; previous records backed up to {backup}')


class ArrivalRecorder:
    def __init__(self, path, route, *, command_started=None, planning_elapsed_s=None, stage_planning_s=None, planner=''):
        self.path = path
        self.route = route
        self.run_id = uuid.uuid4().hex
        self.began = None
        self.recorded = set()
        self.command_started=command_started
        self.planning_elapsed_s=planning_elapsed_s
        self.stage_planning_s=stage_planning_s or {}
        self.planner=planner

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
        row = dict(zip(OLD_FIELDS, [self.run_id, datetime.now(timezone(timedelta(hours=9))).isoformat(timespec='milliseconds'),
            self.route, stage, goal, speed, round(now-started,3), round(now-self.began,3),
            target[1], target[0], point['x'], point['z'], round(error,4), str(telemetry)]))
        row.update(planner=self.planner,
                   planning_elapsed_s=round(self.planning_elapsed_s,3) if self.planning_elapsed_s is not None else '',
                   stage_planning_elapsed_s=round(self.stage_planning_s[stage],3) if stage in self.stage_planning_s else '',
                   command_to_arrival_s=round(now-self.command_started,3) if self.command_started is not None else '')
        with self.path.open('a', newline='', encoding='utf-8') as stream:
            csv.DictWriter(stream, fieldnames=FIELDS).writerow(row)
            stream.flush()
        self.recorded.add(stage)
        print(f"Goal {goal} arrived: stage {row['stage_elapsed_s']:.3f} s / total {row['total_elapsed_s']:.3f} s -> {self.path}")
        return True
