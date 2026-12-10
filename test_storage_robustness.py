import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from game_core import load_session
from previous_runs import saved_runs
from player_settings import save_monitor_exposure,load_exposure_profiles


class StorageRobustnessTests(unittest.TestCase):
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
