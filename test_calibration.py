from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from calibration import calibrate
from game_core import QuitGame, load_session, measured_trials


class CalibrationDisplay:
    width,height=1920,1080
    font=SimpleNamespace(size=lambda text:(60,32))
    def __init__(self, threshold=350, stop=None, confirm_threshold=None):
        self.threshold=threshold;self.stop=stop;self.calls=0
        self.confirm_threshold=confirm_threshold
        self.confirm=False
    def message(self, lines):
        if '(confirm)' in lines[0]: self.confirm=True
    def trial(self,target,exposure,timeout,phase,number):
        if self.calls==self.stop:raise QuitGame
        self.calls+=1
        threshold=(self.confirm_threshold if self.confirm and self.confirm_threshold else self.threshold)
        correct=target['kind']=='center' or exposure>=threshold
        return dict(target,phase=phase,trial=number,exposure_ms=exposure,correct=correct,
                    response_ms=300,response=target['a']+target['b'] if correct else None,
                    actual_exposure_ms=exposure,outcome='answer' if correct else 'unsure')


def session():
    return dict(schema_version=1,seed=42,grid=9,trials=[],schedule=[],status='practice',
                timeout_ms=5000,exposure_ms=None,question_pool='answer_balanced_z_v2',zero_symbol='Z')


class CalibrationTests(unittest.TestCase):
    def test_fine_search_tests_200_between_150_and_250(self):
        with TemporaryDirectory() as directory:
            s=session();s.update(calibration_version=4,display_settings=dict(sync_verified=True,frame_ms=10))
            self.assertTrue(calibrate(CalibrationDisplay(200),s,Path(directory)/'test.json'))
            self.assertEqual(s['exposure_ms'],200)
            tested=[b['exposure_ms'] for b in s['calibration']['blocks']]
            self.assertIn(200,tested);self.assertIn(180,tested)
            self.assertEqual(s['calibration']['blocks'][-1]['stage'],'confirm')

    def test_fine_search_resumes_with_inserted_candidates(self):
        with TemporaryDirectory() as directory:
            s=session();s.update(calibration_version=4,display_settings=dict(sync_verified=True,frame_ms=10))
            path=Path(directory)/'test.json'
            with self.assertRaises(QuitGame):calibrate(CalibrationDisplay(200,stop=70),s,path)
            resumed=load_session(path)
            self.assertEqual(resumed['calibration']['duration'],200)
            self.assertTrue(calibrate(CalibrationDisplay(200),resumed,path))
            baseline=session();baseline.update(calibration_version=4,display_settings=dict(sync_verified=True,frame_ms=10))
            calibrate(CalibrationDisplay(200),baseline,Path(directory)/'base.json')
            self.assertEqual(resumed['trials'],baseline['trials'])
            self.assertEqual(resumed['calibration'],baseline['calibration'])

    def test_peripheral_failures_control_speed_despite_perfect_center(self):
        with TemporaryDirectory() as directory:
            s=session();path=Path(directory)/'test.json'
            self.assertTrue(calibrate(CalibrationDisplay(350),s,path))
            self.assertEqual(s['exposure_ms'],350)
            self.assertEqual([b['exposure_ms'] for b in s['calibration']['blocks']],[500,350,250,350])
            self.assertEqual(len(s['trials']),80)
            self.assertEqual(measured_trials(s),[])
            for start in range(0,80,16):
                rows=s['trials'][start:start+16]
                self.assertEqual([r['kind'] for r in rows],['center','peripheral']*8)
                self.assertEqual(len({(r['x'],r['y']) for r in rows[1::2]}),8)

    def test_lengthens_and_confirms(self):
        with TemporaryDirectory() as directory:
            s=session()
            self.assertTrue(calibrate(CalibrationDisplay(750),s,Path(directory)/'test.json'))
            self.assertEqual(s['exposure_ms'],750)
            self.assertEqual([b['exposure_ms'] for b in s['calibration']['blocks']],[500,750,750])

    def test_failed_confirmation_lengthens(self):
        with TemporaryDirectory() as directory:
            s=session()
            self.assertTrue(calibrate(CalibrationDisplay(350,confirm_threshold=500),s,Path(directory)/'test.json'))
            self.assertEqual(s['exposure_ms'],500)
            self.assertEqual(s['calibration']['blocks'][-2]['stage'],'confirm')
            self.assertFalse(s['calibration']['blocks'][-2]['passed'])

    def test_no_success_does_not_start_measurement(self):
        with TemporaryDirectory() as directory:
            s=session()
            self.assertFalse(calibrate(CalibrationDisplay(2000),s,Path(directory)/'test.json'))
            self.assertIsNone(s['exposure_ms'])
            self.assertEqual(s['status'],'practice_incomplete')

    def test_resume_mid_search_and_confirmation_matches_uninterrupted(self):
        for stop in (9,55):
            with self.subTest(stop=stop), TemporaryDirectory() as directory:
                s=session();path=Path(directory)/'test.json'
                with self.assertRaises(QuitGame):calibrate(CalibrationDisplay(350,stop=stop),s,path)
                resumed=load_session(path)
                calibrate(CalibrationDisplay(350),resumed,path)
                baseline=session();calibrate(CalibrationDisplay(350),baseline,Path(directory)/'base.json')
                self.assertEqual(resumed['trials'],baseline['trials'])
                self.assertEqual(resumed['calibration'],baseline['calibration'])
                self.assertEqual(resumed['exposure_ms'],350)
