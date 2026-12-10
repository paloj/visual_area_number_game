import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import Mock, patch

from advanced_settings import DEFAULTS, validate, rgb
from timing import assess_refresh, exposure_plan, exposure_alternatives, trial_quality, calibration_durations
from visual_game import record_display_check
from test_calibration import CalibrationDisplay, session
from calibration import calibrate


class TimingTests(unittest.TestCase):
    def test_windows_monitor_identity_requires_one_active_interface(self):
        import hashlib
        import timing
        pg=SimpleNamespace(display=SimpleNamespace(get_wm_info=lambda:{'window':123}),error=Exception)
        user32=SimpleNamespace(MonitorFromWindow=Mock(return_value=1),
                               GetMonitorInfoW=Mock(),EnumDisplayDevicesW=Mock())
        def monitor_info(handle,info):
            info._obj.device='display'
            return True
        def enumerate_devices(name,index,device,flags):
            if index>=len(identities):return False
            device._obj.flags,device._obj.device_id=identities[index]
            return True
        user32.GetMonitorInfoW.side_effect=monitor_info
        user32.EnumDisplayDevicesW.side_effect=enumerate_devices
        with patch.object(timing.os,'name','nt'),patch.object(timing.ctypes,'windll',
                                                              SimpleNamespace(user32=user32),create=True):
            identities=[(1,'DISPLAY\\Example'),(0,'inactive')]
            self.assertEqual(timing.monitor_identity(pg),hashlib.sha256(b'display\\example').hexdigest())
            identities=[(1,'first'),(1,'second')]
            self.assertIsNone(timing.monitor_identity(pg))
            identities=[(1,'')]
            self.assertIsNone(timing.monitor_identity(pg))
            user32.MonitorFromWindow.return_value=0
            self.assertIsNone(timing.monitor_identity(pg))

    def test_sync_requires_cadence_and_renderer_agreement(self):
        self.assertTrue(assess_refresh([10]*60,100,True,True)['sync_verified'])
        for intervals,rate,requested,renderer in [([6.94]*60,100,True,True),
                ([10]*59+[20],100,True,True),([10]*60,None,True,True),
                ([10]*60,100,False,True),([10]*60,100,True,False)]:
            self.assertFalse(assess_refresh(intervals,rate,requested,renderer,strict=True)['sync_verified'])
        for intervals,rate,requested,renderer in [([6.94]*60,100,True,True),([10]*60,None,True,True),
                ([10]*60,100,False,True),([10]*60,100,True,False)]:
            self.assertFalse(assess_refresh(intervals,rate,requested,renderer)['sync_verified'])

    def test_relaxed_sync_tolerates_late_early_timestamp_pairs(self):
        jittery=([8.33]*10+[10.8,5.9])*5
        self.assertFalse(assess_refresh(jittery,120,True,True,strict=True)['sync_verified'])
        self.assertTrue(assess_refresh(jittery,120,True,True)['sync_verified'])

    def test_inaccurate_fixed_exposure_offers_whole_frame_alternatives(self):
        timing=dict(sync_verified=True,frame_ms=1000/120)
        self.assertIsNone(exposure_alternatives(200,timing))
        found=exposure_alternatives(195,timing)
        self.assertAlmostEqual(found['lower'],23*1000/120)
        self.assertAlmostEqual(found['upper'],24*1000/120)
        self.assertIsNone(exposure_alternatives(5,dict(sync_verified=True,frame_ms=10))['lower'])
        self.assertIsNone(exposure_alternatives(195,dict(sync_verified=False,frame_ms=1000/120)))

    def test_calibration_only_offers_whole_frame_exposures(self):
        frame=1000/120
        durations=calibration_durations(dict(sync_verified=True,frame_ms=frame))
        self.assertTrue(durations and all(abs(v/frame-round(v/frame))<1e-8 for v in durations))

    def test_frame_rounding_and_minimum(self):
        timing=dict(sync_verified=True,frame_ms=1000/60)
        self.assertEqual(exposure_plan(20,timing)['exposure_frames'],1)
        self.assertAlmostEqual(exposure_plan(20,timing)['planned_exposure_ms'],1000/60)
        self.assertEqual(exposure_plan(1,timing)['exposure_frames'],1)
        self.assertEqual(exposure_plan(150,timing)['exposure_frames'],9)
        self.assertIsNone(exposure_plan(20,dict(sync_verified=False))['exposure_frames'])

    def test_flags_for_delays_and_missing_sync(self):
        timing=dict(sync_verified=True,frame_ms=10)
        good=trial_quality(timing,[10,10],2,20,20,10,strict=True)
        self.assertTrue(good['timing_reliable'])
        bad=trial_quality(timing,[10,20],2,30,20,20,strict=True)
        self.assertEqual(set(bad['timing_flags']),{'missed_refresh','exposure_duration_mismatch','onset_interval_unstable'})
        self.assertIn('presentation_not_refresh_aligned',trial_quality(timing,[1,1],2,2,20,strict=True)['timing_flags'])
        self.assertFalse(trial_quality({},[],None,150,150,strict=True)['timing_reliable'])

    def test_relaxed_default_tolerates_jitter_and_unverified_sync(self):
        timing=dict(sync_verified=False,frame_ms=1000/120)
        self.assertTrue(trial_quality(timing,[],None,207.1,200)['timing_reliable'])
        self.assertIn('software_timer_overrun',trial_quality(timing,[],None,230,200)['timing_flags'])
        self.assertIn('refresh_sync_unverified',trial_quality(timing,[],None,207.1,200,strict=True)['timing_flags'])
        verified=dict(sync_verified=True,frame_ms=10)
        self.assertTrue(trial_quality(verified,[6,14],2,20,20,15)['timing_reliable'])
        self.assertIn('missed_refresh',trial_quality(verified,[10,30],2,40,20)['timing_flags'])

    def test_short_calibration_is_opt_in_and_monitor_limited(self):
        timing=dict(sync_verified=True,frame_ms=10)
        self.assertEqual(min(calibration_durations(timing)),150)
        self.assertEqual(min(calibration_durations(timing,1,2)),20)
        self.assertAlmostEqual(min(calibration_durations(dict(sync_verified=True,frame_ms=1000/60),1,2)),1000/30)
        self.assertEqual(min(calibration_durations({},1,1)),150)
        self.assertTrue(all(abs(v/10-round(v/10))<1e-8 for v in calibration_durations(timing,1,2)))

    def test_calibration_reaches_short_floor_when_enabled(self):
        with TemporaryDirectory() as directory:
            s=session();s.update(calibration_version=3,advanced={**DEFAULTS,'calibration_min_ms':10},
                                 display_settings=dict(sync_verified=True,frame_ms=10))
            self.assertTrue(calibrate(CalibrationDisplay(20),s,Path(directory)/'test.json'))
            self.assertEqual(s['exposure_ms'],20)
            self.assertEqual(s['calibration']['durations'][0],20)

    def test_flags_alone_do_not_interrupt_calibration(self):
        class BadDisplay(CalibrationDisplay):
            def trial(self,*args):return dict(super().trial(*args),timing_reliable=False)
        with TemporaryDirectory() as directory:
            s=session();s.update(calibration_version=3,display_settings=dict(sync_verified=True,frame_ms=10))
            self.assertTrue(calibrate(BadDisplay(1),s,Path(directory)/'test.json'))
            self.assertEqual(s['exposure_ms'],150)
            self.assertTrue(all('calibration_accepted' not in r for r in s['trials']))

    def test_isolated_flags_retain_answers_and_directions(self):
        class SpikeDisplay(CalibrationDisplay):
            def trial(self,*args):
                row=super().trial(*args)
                row['timing_reliable']=row['trial'] not in (1,6)
                if not row['timing_reliable']:row['correct']=False
                return row
        with TemporaryDirectory() as directory:
            s=session();s.update(calibration_version=3,display_settings=dict(sync_verified=True,frame_ms=10))
            self.assertTrue(calibrate(SpikeDisplay(350),s,Path(directory)/'test.json'))
            self.assertEqual(s['exposure_ms'],350)
            block=[r for r in s['trials'] if r['calibration_block']==0]
            self.assertEqual(len(block),16)
            accepted=block
            self.assertEqual(len(accepted),16)
            self.assertEqual(sum(not r['correct'] for r in accepted),2)
            self.assertEqual(len({(r['x'],r['y']) for r in accepted if r['kind']=='peripheral'}),8)
            self.assertEqual([r['kind'] for r in s['trials']],['center','peripheral']*(len(s['trials'])//2))
            self.assertNotIn('rejected_pairs',s['calibration']['blocks'][0])

    def test_old_timing_failure_can_resume_and_retain_clean_answers(self):
        from calibration import block_progress
        from previous_runs import PreviousRuns
        from game_core import QuitGame
        with TemporaryDirectory() as directory:
            s=session();s.update(calibration_version=3,trial_budget=160,
                                 display_settings=dict(sync_verified=True,frame_ms=10))
            path=Path(directory)/'test.json'
            with self.assertRaises(QuitGame):calibrate(CalibrationDisplay(350,stop=16),s,path)
            s['trials'][0]['timing_reliable']=False
            s['calibration'].update(stage='failed',duration=500,last_pass=None,blocks=[],failure_reason='unstable_trial_timing')
            s['status']='practice_incomplete'
            original=[(r['a'],r['b'],r['correct']) for r in s['trials']]
            menu=PreviousRuns(None,directory);menu.runs=[(path,s)];menu.activate('continue')
            self.assertEqual(menu.result['resume'],path)
            self.assertTrue(calibrate(CalibrationDisplay(350),s,path))
            self.assertEqual([(r['a'],r['b'],r['correct']) for r in s['trials'][:16]],original)
            clean,_=block_progress(s,0)
            self.assertEqual(len(clean),16)
            self.assertEqual(len({r['calibration_slot'] for r in clean}),8)
            self.assertEqual(s['exposure_ms'],350)

    def test_retry_pair_survives_interruption_after_center(self):
        from game_core import QuitGame,load_session
        class SpikeDisplay(CalibrationDisplay):
            def trial(self,*args):
                row=super().trial(*args)
                row['timing_reliable']=row['trial']!=1
                return row
        with TemporaryDirectory() as directory:
            s=session();s.update(calibration_version=3,display_settings=dict(sync_verified=True,frame_ms=10))
            path=Path(directory)/'test.json'
            with self.assertRaises(QuitGame):calibrate(SpikeDisplay(350,stop=3),s,path)
            resumed=load_session(path)
            calibrate(SpikeDisplay(350),resumed,path)
            baseline=session();baseline.update(calibration_version=3,display_settings=dict(sync_verified=True,frame_ms=10))
            calibrate(SpikeDisplay(350),baseline,Path(directory)/'baseline.json')
            self.assertEqual(resumed['trials'],baseline['trials'])
            self.assertEqual(resumed['calibration'],baseline['calibration'])

    def test_pair_progress_preserves_historical_timing_annotations(self):
        from calibration import block_progress
        rows=[dict(calibration_block=0,kind=kind,calibration_accepted=False,
                   calibration_exclusion='timing_fault_in_pair') for kind in ('center','peripheral')]
        accepted,pending=block_progress(dict(trials=rows),0)
        self.assertEqual(len(accepted),2)
        self.assertEqual(pending,[])
        self.assertTrue(all(r['calibration_accepted'] is False for r in rows))
        self.assertTrue(all(r['calibration_exclusion']=='timing_fault_in_pair' for r in rows))

    def test_resume_checks_display_and_keeps_history(self):
        check=dict(sync_verified=True,refresh_hz=100,monitor_name='test',window_size=[1920,1080])
        d=SimpleNamespace(check_timing=lambda:check)
        s={}
        with patch('visual_game.save_session'):
            record_display_check(d,s,'unused');record_display_check(d,s,'unused')
            self.assertEqual(len(s['display_checks']),2)
            self.assertEqual(d.timing_history_index,1)
            d.check_timing=lambda:dict(check,refresh_hz=144)
            with self.assertRaises(ValueError):record_display_check(d,s,'unused')

    def test_jitter_does_not_change_plan_or_block_resume(self):
        original=dict(sync_verified=True,frame_ms=10,refresh_hz=100,monitor_id='A',
                      monitor_name='same model',window_size=[1920,1080],renderer_vsync=True)
        d=SimpleNamespace(check_timing=lambda:dict(original))
        s={}
        with patch('visual_game.save_session'):
            record_display_check(d,s,'unused')
            plan=exposure_plan(175,d.timing)
            d.check_timing=lambda:dict(original,sync_verified=False,timing_status='unverified')
            record_display_check(d,s,'unused')
            self.assertEqual(exposure_plan(175,d.timing),plan)
            self.assertFalse(s['display_checks'][-1]['sync_verified'])
            self.assertTrue(s['display_settings']['sync_verified'])
            for field,value in [('monitor_id','B'),('window_size',[1280,720]),
                                ('refresh_hz',144),('renderer_vsync',False)]:
                d.check_timing=lambda:dict(original,**{field:value})
                with self.assertRaises(ValueError):record_display_check(d,s,'unused')

    def test_new_verification_does_not_switch_software_run_to_frames(self):
        initial=dict(sync_verified=False,frame_ms=10,refresh_hz=100)
        s={};d=SimpleNamespace(check_timing=lambda:dict(initial))
        with patch('visual_game.save_session'):
            record_display_check(d,s,'unused')
            d.check_timing=lambda:dict(initial,sync_verified=True)
            record_display_check(d,s,'unused')
        self.assertTrue(d.timing['sync_verified'])
        self.assertIsNone(exposure_plan(175,d.timing)['exposure_frames'])
        self.assertEqual(exposure_plan(175,d.timing)['planned_exposure_ms'],175)


class AdvancedSettingsTests(unittest.TestCase):
    def test_hex_normalization_and_range_validation(self):
        settings=validate(dict(DEFAULTS,text_hex='aabbcc',viewing_distance_cm='60'))
        self.assertEqual(settings['text_hex'],'#AABBCC')
        self.assertEqual(rgb(settings['text_hex']),(170,187,204))
        self.assertEqual(settings['viewing_distance_cm'],60)
        for key,value in [('font_size',0),('minimum_frames',0),('calibration_min_ms',0),
                          ('text_hex','#FF'),('fixation_hex',DEFAULTS['background_hex']),
                          ('monitor_width_cm','nan')]:
            with self.subTest(key=key),self.assertRaises(ValueError):validate(dict(DEFAULTS,**{key:value}))
