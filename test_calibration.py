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
    def test_calibration_updates_only_the_identified_monitor_default(self):
        from player_settings import load_exposure_profiles,save_monitor_exposure
        with TemporaryDirectory() as directory:
            path=Path(directory)/'player_settings.json'
            save_monitor_exposure(path,'A','manual_ms',240)
            save_monitor_exposure(path,'B','calibrated_ms',300)
            s=session()
            s['display_settings']=dict(sync_verified=True,frame_ms=10,monitor_id='A')
            self.assertTrue(calibrate(CalibrationDisplay(200),s,Path(directory)/'run.json'))
            profiles=load_exposure_profiles(path)
            self.assertEqual(profiles['A'],{'calibrated_ms':s['exposure_ms']})
            self.assertEqual(profiles['B'],{'calibrated_ms':300})
            failed=session()
            failed['display_settings']=s['display_settings']
            self.assertFalse(calibrate(CalibrationDisplay(2000),failed,Path(directory)/'failed.json'))
            self.assertEqual(load_exposure_profiles(path),profiles)
            interrupted=session();interrupted['display_settings']=s['display_settings']
            with self.assertRaises(QuitGame):
                calibrate(CalibrationDisplay(200,stop=1),interrupted,Path(directory)/'interrupted.json')
            self.assertEqual(load_exposure_profiles(path),profiles)

    def test_unidentified_monitor_does_not_save_calibration(self):
        with TemporaryDirectory() as directory:
            s=session();s['display_settings']=dict(sync_verified=True,frame_ms=10)
            display=CalibrationDisplay(200)
            messages=[]
            original=display.message
            def message(lines):
                messages.extend(lines)
                original(lines)
            display.message=message
            self.assertTrue(calibrate(display,s,Path(directory)/'run.json'))
            self.assertTrue(any('Monitor could not be identified' in line for line in messages))
            self.assertFalse((Path(directory)/'player_settings.json').exists())

    def test_optional_fine_calibration_reaches_five_ms_resolution(self):
        class FineDisplay(CalibrationDisplay):
            def choose_fine_calibration(self,duration,candidate,timing):
                self.offered=(duration,candidate)
                return True
        for threshold in (180,195,205):
            with self.subTest(threshold=threshold),TemporaryDirectory() as directory:
                s=session();s.update(calibration_version=5,display_settings=dict(sync_verified=True,frame_ms=5))
                display=FineDisplay(threshold)
                self.assertTrue(calibrate(display,s,Path(directory)/'fine.json'))
                self.assertEqual(s['exposure_ms'],threshold)
                self.assertTrue(s['calibration']['fine_tuning'])
                self.assertLessEqual(s['calibration']['last_pass']-s['calibration']['failed_lower'],5.000001)
                self.assertEqual(s['calibration']['blocks'][-1]['stage'],'confirm')
                self.assertEqual(measured_trials(s),[])

    def test_fine_calibration_offer_can_be_declined_or_resumed(self):
        from game_core import ReturnToMenu
        class LeaveOffer(CalibrationDisplay):
            def choose_fine_calibration(self,*args):raise ReturnToMenu
        with TemporaryDirectory() as directory:
            s=session();s.update(calibration_version=5,display_settings=dict(sync_verified=True,frame_ms=5))
            path=Path(directory)/'offer.json'
            with self.assertRaises(ReturnToMenu):calibrate(LeaveOffer(195),s,path)
            restored=load_session(path)
            self.assertIsNone(restored['exposure_ms'])
            self.assertEqual(restored['calibration']['stage'],'offer_fine')
            count=len(restored['trials']);confirmed=restored['calibration']['duration']
            self.assertTrue(calibrate(CalibrationDisplay(195),restored,path))
            self.assertEqual(restored['exposure_ms'],confirmed)
            self.assertEqual(len(restored['trials']),count)

    def test_fine_calibration_resumes_mid_block_and_respects_refresh(self):
        class StopFine(CalibrationDisplay):
            def choose_fine_calibration(self,*args):
                self.stop=self.calls+3
                return True
        with TemporaryDirectory() as directory:
            s=session();s.update(calibration_version=5,display_settings=dict(sync_verified=True,frame_ms=1000/120))
            path=Path(directory)/'fine.json'
            with self.assertRaises(QuitGame):calibrate(StopFine(195),s,path)
            restored=load_session(path)
            self.assertTrue(restored['calibration']['fine_tuning'])
            self.assertTrue(calibrate(CalibrationDisplay(195),restored,path))
            for block in restored['calibration']['blocks']:
                frames=block['exposure_ms']/(1000/120)
                self.assertAlmostEqual(frames,round(frames))

    def test_unverified_timing_disables_fine_calibration(self):
        class FineDisplay(CalibrationDisplay):
            def choose_fine_calibration(self,duration,candidate,timing):
                self.candidate=candidate
                return True
        with TemporaryDirectory() as directory:
            s=session();s['calibration_version']=5
            display=FineDisplay(195)
            self.assertTrue(calibrate(display,s,Path(directory)/'unverified.json'))
            self.assertIsNone(display.candidate)
            self.assertFalse(s['calibration'].get('fine_tuning',False))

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
