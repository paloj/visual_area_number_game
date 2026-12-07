import unittest
from unittest.mock import patch
from types import SimpleNamespace
from timing import persistent_deviation, check_persistent_timing
from pause_menu import TimingWarningMenu


def trial(error=0,planned=200):
    return dict(phase='measurement',planned_exposure_ms=planned,
                actual_exposure_ms=planned+error,exposure_ms=170,timing_reliable=False)


class TimingWarningTests(unittest.TestCase):
    def test_only_persistent_large_deviations_warn(self):
        for rows in ([trial(5)]*100,[trial(30)]*19,[trial(40)]*9+[trial()]*11,
                     [trial(20)]*20):
            self.assertIsNone(persistent_deviation(dict(trials=rows)))
        warning=persistent_deviation(dict(trials=[trial(30)]*10+[trial()]*10))
        self.assertEqual(warning['count'],10)
        self.assertEqual(warning['planned_ms'],200)
        self.assertIsNotNone(persistent_deviation(dict(trials=[trial(-30)]*20)))
        self.assertIsNotNone(persistent_deviation(dict(trials=[trial(20,100)]*20)))

    @patch('game_core.save_session')
    def test_continue_preserves_exposure_and_suppresses_until_worse(self,save):
        s=dict(trials=[trial(30)]*20,exposure_ms=170)
        calls=[]
        d=SimpleNamespace(on_pause=lambda:calls.append(s['pending_timing_warning']))
        check_persistent_timing(d,s,'unused')
        self.assertEqual(len(calls),1)
        self.assertEqual(s['exposure_ms'],170)
        self.assertNotIn('pending_timing_warning',s)
        s['trials'] += [trial(30)]*40
        check_persistent_timing(d,s,'unused')
        self.assertEqual(len(calls),1)
        s['trials'] += [trial(60)]*20
        check_persistent_timing(d,s,'unused')
        self.assertEqual(len(calls),2)

    @patch('pause_menu.save_session')
    def test_explicit_adjustment_records_history(self,save):
        s=dict(trials=[trial()]*20,exposure_ms=170)
        d=SimpleNamespace(timing=dict(sync_verified=True,frame_ms=10))
        menu=TimingWarningMenu(d,s,'unused')
        with patch.object(menu,'apply_debug_pacing'):
            menu.apply_timing_settings(dict(warning_exposure='210'))
        self.assertEqual(s['exposure_ms'],210)
        self.assertEqual(s['exposure_plan']['planned_exposure_ms'],210)
        self.assertEqual(s['exposure_changes'][0]['before'],170)
        self.assertEqual(s['exposure_changes'][0]['after_trial'],20)
        self.assertEqual(s['trials'][0]['exposure_ms'],170)
        with self.assertRaises(ValueError):
            menu.apply_timing_settings(dict(warning_exposure='nan'))

    @patch('pause_menu.save_session')
    def test_warning_pause_is_recorded_and_resumes_original_status(self,save):
        from pause_menu import pause_session
        s=dict(trials=[trial(30)]*20,status='measurement')
        s['pending_timing_warning']=persistent_deviation(s)
        with patch.object(TimingWarningMenu,'show',return_value='resume'):
            pause_session(SimpleNamespace(),s,'unused')
        self.assertEqual(s['status'],'measurement')
        self.assertEqual(s['pauses'][0]['timing_warning']['count'],20)
        self.assertIn('resumed_at',s['pauses'][0])
