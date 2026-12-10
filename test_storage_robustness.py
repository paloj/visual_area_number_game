import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from game_core import load_session
from previous_runs import saved_runs
from player_settings import save_monitor_exposure,load_exposure_profiles


class StorageRobustnessTests(unittest.TestCase):
    def test_writer_lock_blocks_other_process_and_releases(self):
        import subprocess,sys
        from session_lock import session_writer_scope,acquire_session_path
        code="from session_lock import session_writer_scope,acquire_session_path; import sys; scope=session_writer_scope(); scope.__enter__(); acquire_session_path(sys.argv[1])"
        with TemporaryDirectory() as directory:
            path=Path(directory)/'run.json'
            def child():return subprocess.run([sys.executable,'-c',code,str(path)],capture_output=True,text=True,timeout=10)
            with session_writer_scope():
                acquire_session_path(path)
                acquire_session_path(path)
                blocked=child()
                self.assertNotEqual(blocked.returncode,0)
                self.assertIn('Another game',blocked.stderr)
            self.assertEqual(child().returncode,0)
            # The child's exit also releases its lock without requiring deletion of the sidecar.
            with session_writer_scope():acquire_session_path(path)

    def test_csv_failure_keeps_json_and_retries_next_save(self):
        import game_core
        with TemporaryDirectory() as directory:
            path=Path(directory)/'run.json';s=dict(schema_version=1,trials=[])
            replace=game_core.replace_file
            def fail_csv(source,target):
                if target.suffix=='.csv':raise PermissionError('CSV open elsewhere')
                return replace(source,target)
            with patch('game_core.replace_file',side_effect=fail_csv),patch('builtins.print') as report:
                self.assertIn('Progress saved',game_core.save_session(path,s))
                game_core.save_session(path,s)
                report.assert_called_once()
            self.assertEqual(load_session(path),s)
            self.assertEqual(list(Path(directory).glob('*.tmp')),[])
            self.assertIsNone(game_core.save_session(path,s))
            self.assertTrue(path.with_suffix('.csv').exists())

    def test_json_failure_preserves_previous_save(self):
        import game_core
        with TemporaryDirectory() as directory:
            path=Path(directory)/'run.json';s=dict(schema_version=1,trials=[])
            game_core.save_session(path,s)
            with patch('game_core.replace_file',side_effect=PermissionError('locked')):
                with self.assertRaises(PermissionError):game_core.save_session(path,{**s,'status':'paused'})
            self.assertEqual(load_session(path),s)
            self.assertEqual(list(Path(directory).glob('*.tmp')),[])

    def test_invalid_structure_reports_filename(self):
        base=dict(schema_version=1,width=800,height=600,trials=[],schedule=[])
        with TemporaryDirectory() as directory:
            path=Path(directory)/'broken.json'
            for changes in (dict(width=0),dict(height=float('nan')),dict(columns=True),
                            dict(trials={}),dict(schedule=[None]),dict(advanced=[]),
                            dict(trials=[dict(cell=-1)]),dict(trials=[dict(correct='false')])):
                path.write_text(json.dumps({**base,**changes}),encoding='utf-8')
                original=path.read_bytes()
                with self.assertRaisesRegex(ValueError,'broken.json'):load_session(path)
                self.assertEqual(path.read_bytes(),original)

    def test_disappearing_run_does_not_break_listing(self):
        with TemporaryDirectory() as directory:
            path=Path(directory)/'run.json'
            path.write_text(json.dumps(dict(schema_version=1,trials=[],schedule=[])))
            original_stat=Path.stat
            def disappearing(candidate,*args,**kwargs):
                if candidate==path:raise FileNotFoundError
                return original_stat(candidate,*args,**kwargs)
            with patch.object(Path,'stat',disappearing):
                self.assertEqual(saved_runs(directory),[])

    def test_bad_preferences_do_not_prevent_remembering_calibration(self):
        with TemporaryDirectory() as directory:
            path=Path(directory)/'player_settings.json'
            for content in ('{broken','[]','null'):
                path.write_text(content,encoding='utf-8')
                self.assertTrue(save_monitor_exposure(path,'screen','calibrated_ms',200))
                self.assertEqual(load_exposure_profiles(path),{'screen':{'calibrated_ms':200}})
