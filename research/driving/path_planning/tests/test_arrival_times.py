import csv
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'code'))
from arrival_times import ArrivalRecorder, initialize, OLD_FIELDS, FIELDS


class ArrivalTests(unittest.TestCase):
    def test_planning_and_command_timers(self):
        with TemporaryDirectory() as directory:
            path=Path(directory)/'arrivals.csv'
            recorder=ArrivalRecorder(path,4,command_started=10,planning_elapsed_s=4,
                                    stage_planning_s={1:1.5},planner='hybrid_astar')
            with patch('arrival_times.time.monotonic',side_effect=[16,26]):
                start=recorder.start_stage()
                recorder.record(1,1,start,5,(80,35),self.arrived(),'trace.csv')
            import io
            row=list(csv.DictReader(io.StringIO(path.read_text())))[0]
            self.assertEqual(float(row['planning_elapsed_s']),4)
            self.assertEqual(float(row['stage_planning_elapsed_s']),1.5)
            self.assertEqual(float(row['stage_elapsed_s']),10)
            self.assertEqual(float(row['command_to_arrival_s']),16)
            self.assertEqual(row['planner'],'hybrid_astar')

    def test_old_csv_migration_preserves_records_and_backup(self):
        with TemporaryDirectory() as directory:
            path=Path(directory)/'arrivals.csv'
            with path.open('w',newline='') as stream:
                writer=csv.DictWriter(stream,fieldnames=OLD_FIELDS)
                writer.writeheader();writer.writerow({'run_id':'old-run','stage_elapsed_s':'86.644'})
            original=path.read_bytes()
            initialize(path)
            import io
            reader=csv.DictReader(io.StringIO(path.read_text()))
            self.assertEqual(reader.fieldnames,FIELDS)
            row=list(reader)[0]
            self.assertEqual(row['stage_elapsed_s'],'86.644')
            self.assertEqual(row['planning_elapsed_s'],'')
            backups=list(path.parent.glob('*.before_planning_*.csv'))
            self.assertEqual(len(backups),1)
            self.assertEqual(backups[0].read_bytes(),original)
            initialize(path)
            self.assertEqual(len(list(path.parent.glob('*.before_planning_*.csv'))),1)

    def arrived(self):
        return {'phase':'stopped','reason':'destination reached','latest_position':{'x':35,'z':80}}

    def test_three_goals_append_and_cumulative_time(self):
        with TemporaryDirectory() as directory:
            path=Path(directory)/'arrival_times.csv'
            recorder=ArrivalRecorder(path,4)
            with patch('arrival_times.time.monotonic',side_effect=[10,20,23,40,43,60]):
                for stage in (1,2,3):
                    start=recorder.start_stage()
                    recorder.record(stage,stage,start,5,(80,35),self.arrived(),'telemetry.csv')
            rows=list(csv.DictReader(path.open()))
            self.assertEqual(len(rows),3)
            self.assertEqual([float(r['stage_elapsed_s']) for r in rows],[10,17,17])
            self.assertEqual([float(r['total_elapsed_s']) for r in rows],[10,30,50])
            self.assertEqual(len({r['run_id'] for r in rows}),1)
            recorder.record(3,3,43,5,(80,35),self.arrived(),'telemetry.csv')
            other=ArrivalRecorder(path,1)
            start=other.start_stage()
            other.record(1,1,start,10,(80,35),self.arrived(),'next.csv')
            rows=list(csv.DictReader(path.open()))
            self.assertEqual(len(rows),4)
            self.assertNotEqual(rows[0]['run_id'],rows[-1]['run_id'])

    def test_failure_does_not_create_arrival_and_invalid_goal_rejected(self):
        with TemporaryDirectory() as directory:
            path=Path(directory)/'arrival_times.csv'
            initialize(path)
            recorder=ArrivalRecorder(path,2)
            start=recorder.start_stage()
            status=self.arrived();status['reason']='collision reported by simulator'
            self.assertFalse(recorder.record(1,2,start,5,(80,35),status,'t.csv'))
            with self.assertRaises(ValueError):
                recorder.record(1,2,start,5,(100,35),self.arrived(),'t.csv')
            self.assertEqual(list(csv.DictReader(path.open())),[])
