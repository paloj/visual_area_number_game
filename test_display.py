"""Exercise real Pygame rendering/input logic with SDL's headless driver."""
import os
import time
import unittest
from unittest.mock import patch
from types import SimpleNamespace


class DisplayTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ['SDL_VIDEODRIVER'] = 'dummy'
        os.environ['SDL_AUDIODRIVER'] = 'dummy'
        from visual_game import Display
        cls.Display = Display

    def setUp(self):
        self.display = self.Display(windowed=True)

    def tearDown(self):
        self.display.close()

    def run_trial(self, keys, exposure=200, timeout=400, target=None):
        display = self.display
        original_flip = display.pg.display.flip
        original_events = display.events
        flips = []
        emitted = False

        def flip():
            original_flip()
            flips.append(time.perf_counter())

        def events():
            nonlocal emitted
            result = original_events()
            if len(flips) >= 2 and time.perf_counter()-flips[1] >= .04 and not emitted:
                emitted = True
                result += [display.pg.event.Event(display.pg.KEYDOWN, key=k) for k in keys]
            return result

        target = target or dict(kind='peripheral', cell=0, x=80, y=80, a=2, b=3)
        with patch.object(display.pg.display, 'flip', flip), patch.object(display, 'events', events):
            result = display.trial(target, exposure, timeout, 'measurement', 1)
        return result

    def test_first_answer_and_fixed_exposure(self):
        row = self.run_trial([self.display.pg.K_5, self.display.pg.K_3])
        self.assertTrue(row['correct'])
        self.assertEqual(row['response'], 5)
        self.assertLess(row['response_ms'], 200)
        self.assertGreaterEqual(row['actual_exposure_ms'], 200)
        self.assertEqual((row['x'], row['y']), (80, 80))

    def test_unknown_key_times_out(self):
        row = self.run_trial([self.display.pg.K_j])
        self.assertEqual(row['outcome'], 'timeout')
        self.assertFalse(row['correct'])
        self.assertEqual(row['response_ms'], 400)

    def test_unsure_and_numpad(self):
        row = self.run_trial([self.display.pg.K_SPACE])
        self.assertEqual(row['outcome'], 'unsure')
        self.assertFalse(row['correct'])
        row = self.run_trial([self.display.pg.K_KP5])
        self.assertTrue(row['correct'])

    def test_z_plus_z_accepts_numpad_zero(self):
        target=dict(kind='center',cell=0,x=640,y=450,a=0,b=0,zero_symbol='Z')
        row=self.run_trial([self.display.pg.K_KP0],target=target)
        self.assertEqual(row['question_text'],'Z+Z')
        self.assertEqual(row['response'],0)
        self.assertTrue(row['correct'])

    def test_quit_interrupts_trial(self):
        from visual_game import QuitGame
        self.display.pg.event.post(self.display.pg.event.Event(
            self.display.pg.KEYDOWN, key=self.display.pg.K_ESCAPE))
        with self.assertRaises(QuitGame):
            self.display.release_keys()

    def test_pause_keys_and_focus_loss(self):
        from game_core import PauseGame
        pg = self.display.pg
        for event, opens in ((pg.event.Event(pg.KEYDOWN,key=pg.K_p),False),
                             (pg.event.Event(pg.KEYDOWN,key=pg.K_h),True),
                             (pg.event.Event(pg.WINDOWFOCUSLOST),False)):
            pg.event.clear()
            pg.event.post(event)
            with self.assertRaises(PauseGame) as caught:
                self.display.events()
            self.assertEqual(caught.exception.open_report,opens)

    def test_pause_retries_same_trial_with_fresh_timing(self):
        from game_core import PauseGame
        target = dict(kind='peripheral',cell=0,x=80,y=80,a=2,b=3)
        response = dict(response_ms=123,correct=True)
        with patch.object(self.display,'_trial',side_effect=[PauseGame(True),response]) as trial:
            with patch.object(self.display,'on_pause') as paused:
                result = self.display.trial(target,150,5000,'measurement',7)
        self.assertEqual(result,response)
        self.assertEqual(trial.call_count,2)
        self.assertEqual(trial.call_args_list[0],trial.call_args_list[1])
        paused.assert_called_once_with(True)

    def test_pause_menu_report_keeps_paused_and_buttons_work(self):
        from pause_menu import PauseMenu
        pg = self.display.pg
        menu = PauseMenu(self.display,dict(trials=[],schedule=[],trial_budget=480),'unused.json')
        menu.draw()
        with patch.object(menu,'generate') as generate:
            menu.handle(pg.event.Event(pg.MOUSEBUTTONDOWN,button=1,pos=menu.buttons['heatmap'].center))
            generate.assert_called_once()
            self.assertIsNone(menu.action)
            menu.handle(pg.event.Event(pg.WINDOWFOCUSLOST))
            self.assertIsNone(menu.action)
            menu.handle(pg.event.Event(pg.MOUSEBUTTONDOWN,button=1,pos=menu.buttons['resume'].center))
            self.assertEqual(menu.action,'resume')

    def test_menu_mouse_toggle_and_keyboard_entry(self):
        from start_menu import StartMenu
        pg = self.display.pg
        args = SimpleNamespace(name='player',exposure_ms=None,questions=480,spacing=32,
                               skip_practice=False,timeout=5,sampling='adaptive')
        menu = StartMenu(self.display,args)
        menu.draw()
        menu.handle(pg.event.Event(pg.MOUSEBUTTONDOWN,button=1,pos=menu.toggle.center))
        menu.handle(pg.event.Event(pg.MOUSEBUTTONDOWN,button=1,pos=menu.boxes['exposure'].center))
        for digit in '500':
            menu.handle(pg.event.Event(pg.KEYDOWN,key=getattr(pg,'K_'+digit),unicode=digit))
        menu.handle(pg.event.Event(pg.MOUSEBUTTONDOWN,button=1,pos=menu.start.center))
        self.assertEqual(menu.result['exposure_ms'],500)
        self.assertTrue(menu.result['skip_practice'])
        self.assertEqual(menu.result['questions'],480)

    def test_menu_invalid_values_and_quit(self):
        from start_menu import StartMenu
        pg = self.display.pg
        args = SimpleNamespace(name='player',exposure_ms=None,questions=481,spacing=32,
                               skip_practice=False,timeout=5,sampling='adaptive')
        menu = StartMenu(self.display,args)
        menu.draw()
        menu.handle(pg.event.Event(pg.KEYDOWN,key=pg.K_RETURN))
        self.assertIsNone(menu.result)
        self.assertIn('even',menu.error)
        menu.handle(pg.event.Event(pg.KEYDOWN,key=pg.K_ESCAPE))
        self.assertTrue(menu.cancelled)

    def test_menu_name_q_is_text_and_practice_keeps_calibration(self):
        from start_menu import StartMenu
        pg = self.display.pg
        args = SimpleNamespace(name='player',exposure_ms=None,questions=480,spacing=32,
                               skip_practice=False,timeout=5,sampling='adaptive')
        menu = StartMenu(self.display,args)
        menu.draw()
        menu.handle(pg.event.Event(pg.KEYDOWN,key=pg.K_q,unicode='q'))
        menu.handle(pg.event.Event(pg.KEYDOWN,key=pg.K_RETURN))
        self.assertEqual(menu.result['name'],'q')
        self.assertIsNone(menu.result['exposure_ms'])
        self.assertFalse(menu.cancelled)
