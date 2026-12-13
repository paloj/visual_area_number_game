import os
os.environ['SDL_VIDEODRIVER']='dummy';os.environ['SDL_AUDIODRIVER']='dummy'
import threading
import time
import unittest
from types import SimpleNamespace
from unittest.mock import Mock,patch
from pathlib import Path
from visual_game import Display,finish_run,run

class MenuTransitionTests(unittest.TestCase):
    def test_return_preserves_window_until_reports_finish(self):
        d=Mock();committed={'trials':[],'status':'paused'}
        with patch('visual_game.load_session',return_value=committed),patch('visual_game.export_heatmaps',return_value=(Path('run.svg'),Path('run.png'))) as export,patch('results_analysis.write_dashboard') as dashboard,patch('builtins.print'):
            finish_run(d,committed,Path('run.json'),None,None,keep_display=True)
        export.assert_called_once();dashboard.assert_called_once();d.close.assert_not_called()

    def test_loading_keeps_pygame_calls_on_main_thread_and_waits_for_work(self):
        d=Display(windowed=True,size=(800,600));main=threading.get_ident();seen=[]
        original=d.loading
        def loading(detail):seen.append(threading.get_ident());original(detail)
        def work():time.sleep(.08);return threading.get_ident()
        try:
            with patch.object(d,'loading',side_effect=loading):worker=d.loading_task('Updating results...',work)
            self.assertNotEqual(worker,main);self.assertGreater(len(seen),1)
            self.assertEqual(set(seen),{main});self.assertTrue(d.pg.display.get_init())
            d.wall_session={};d.on_pause=lambda:None;d.deferred_pause=object()
            d.prepare_menu();self.assertIsNone(d.wall_session);self.assertIsNone(d.on_pause);self.assertIsNone(d.deferred_pause)
        finally:d.close()

    def test_loading_propagates_errors_without_destroying_window(self):
        d=Display(windowed=True,size=(800,600))
        try:
            with self.assertRaisesRegex(OSError,'disk full'):
                d.loading_task('Saving...',lambda:(_ for _ in ()).throw(OSError('disk full')))
            self.assertTrue(d.pg.display.get_init())
        finally:d.close()

    def test_app_closes_cached_window_when_transition_fails(self):
        d=Mock();args=SimpleNamespace(_shared_display=d)
        with patch('visual_game._run_once',side_effect=ValueError('bad save')):
            with self.assertRaises(ValueError):run(args)
        d.close.assert_called_once();self.assertIsNone(args._shared_display)

    def test_return_to_main_menu_reuses_display_and_closes_once_on_exit(self):
        from tempfile import TemporaryDirectory
        from test_continuation import FakeDisplay
        from game_core import ReturnToMenu
        created=[];closed=[]
        class TestDisplay(FakeDisplay):
            def __init__(self,*args):created.append(self)
            def trial(self,*args):raise ReturnToMenu
            def close(self):closed.append(self)
        with TemporaryDirectory() as folder,patch('visual_game.Display',TestDisplay),patch('start_menu.StartMenu') as menu,patch('advanced_settings.live_features_active',return_value=False),patch('visual_game.export_heatmaps',return_value=(Path('run.svg'),Path('run.png'))),patch('results_analysis.write_dashboard'),patch('builtins.print'):
            menu.return_value.show.return_value=None
            args=SimpleNamespace(resume=None,windowed=True,seed=42,repeats=10,grid=9,name='Wall',timeout=5,
                 output=folder,sampling='wall_break',wall_difficulty='medium',spacing=32,questions=16,
                 skip_practice=True,exposure_ms=250,no_menu=True)
            run(args)
            self.assertEqual(len(created),1)
            self.assertEqual(closed,created)
            self.assertIs(menu.call_args.args[0],created[0])
