import unittest
import json
import socket
from tempfile import TemporaryDirectory
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from urllib.error import URLError
from urllib.request import urlopen
from game_core import ReturnToMenu,load_session
from pause_menu import pause_session
from visual_game import run
from test_continuation import FakeDisplay
from wall_break import board_state


class MainMenuTests(unittest.TestCase):
    def test_disabled_live_features_stop_existing_servers_before_next_run(self):
        from live_dashboard import start_live_dashboard,restore_live_dashboard,stop_live_dashboards,_workers
        from player_settings import save_preferences
        from advanced_settings import DEFAULTS
        for app in (dict(live_features='off'),
                    dict(live_features='off',detail_level='research',streaming_tools=True)):
            with self.subTest(app=app),TemporaryDirectory() as directory:
                path=Path(directory)/'previous.json'
                path.write_text(json.dumps(dict(trials=[],width=1920,height=1080)),encoding='utf-8')
                url=start_live_dashboard(path)
                worker=_workers[str(path.resolve())][0]
                try:
                    save_preferences(Path(directory)/'player_settings.json','Quiet',DEFAULTS,app=app)
                    self_test=self
                    class IntroExit(FakeDisplay):
                        def message(self,lines):
                            self_test.assertFalse(self.live_features_enabled)
                            self_test.assertFalse(worker.is_alive())
                            with self_test.assertRaises((URLError,ConnectionResetError)):
                                urlopen(url+'snapshot',timeout=2)
                            raise ReturnToMenu
                    args=SimpleNamespace(resume=None,windowed=True,seed=42,repeats=1,grid=9,name='Quiet',timeout=5,
                        output=directory,sampling='adaptive',spacing=32,questions=2,skip_practice=True,exposure_ms=200,no_menu=True)
                    with patch('visual_game.Display',IntroExit),patch('builtins.print'), \
                         patch('start_menu.StartMenu.show',return_value=None):
                        run(args)
                    self.assertNotIn(str(path.resolve()),_workers)
                    # Disabling the service must not lose the saved reconnect address.
                    self.assertEqual(restore_live_dashboard(path),url)
                    with urlopen(url+'snapshot',timeout=2) as response:self.assertEqual(response.status,200)
                finally:stop_live_dashboards()

    def test_current_live_server_starts_with_run_and_stops_on_return_to_menu(self):
        from live_dashboard import current_token
        with socket.socket() as sock:
            sock.bind(('127.0.0.1', 0))
            port=sock.getsockname()[1]
        with TemporaryDirectory() as directory:
            class IntroExit(FakeDisplay):
                def message(self,lines):
                    token=current_token(directory)
                    with urlopen(f'http://127.0.0.1:{port}/snapshot?token={token}') as response:
                        self_player=json.load(response)['player']
                    if self_player!='Live test':raise AssertionError(self_player)
                    raise ReturnToMenu
            with patch('live_dashboard.CURRENT_PORT',port),patch('visual_game.Display',IntroExit), \
                 patch('builtins.print'),patch('start_menu.StartMenu.show',return_value=None):
                args=SimpleNamespace(resume=None,windowed=True,seed=42,repeats=10,grid=9,name='Live test',timeout=5,
                    output=directory,sampling='adaptive',spacing=32,questions=40,skip_practice=True,exposure_ms=250,no_menu=True)
                run(args)
            with self.assertRaises(URLError):
                urlopen(f'http://127.0.0.1:{port}/snapshot',timeout=2)

    def test_live_off_starts_no_server_and_summary_shows_the_status(self):
        from player_settings import save_preferences
        from advanced_settings import DEFAULTS
        with socket.socket() as sock:
            sock.bind(('127.0.0.1', 0))
            port=sock.getsockname()[1]
        with TemporaryDirectory() as directory:
            save_preferences(Path(directory)/'player_settings.json','Quiet',DEFAULTS,None,dict(live_features='off'))
            shown=[]
            class IntroExit(FakeDisplay):
                def message(self,lines):
                    shown.extend(lines)
                    with self_test.assertRaises(URLError):
                        urlopen(f'http://127.0.0.1:{port}/snapshot',timeout=2)
                    raise ReturnToMenu
            self_test=self
            with patch('live_dashboard.CURRENT_PORT',port),patch('visual_game.Display',IntroExit), \
                 patch('builtins.print'),patch('start_menu.StartMenu.show',return_value=None):
                args=SimpleNamespace(resume=None,windowed=True,seed=42,repeats=10,grid=9,name='Quiet',timeout=5,
                    output=directory,sampling='adaptive',spacing=32,questions=40,skip_practice=True,exposure_ms=250,no_menu=True)
                run(args)
            self.assertTrue(any(line.startswith('Live updates: Off') for line in shown))

    def test_intro_screen_returns_to_menu_before_any_answers(self):
        class IntroExit(FakeDisplay):
            def message(self,lines):
                assert self.intro_active and not self.calibration_active
                raise ReturnToMenu
        with TemporaryDirectory() as directory, \
             patch('visual_game.Display',IntroExit),patch('builtins.print'), \
             patch('start_menu.StartMenu.show',return_value=None) as menu:
            args=SimpleNamespace(resume=None,windowed=True,seed=42,repeats=10,grid=9,name='Intro',timeout=5,
                output=directory,sampling='wall_break',spacing=32,questions=40,skip_practice=True,exposure_ms=250,no_menu=True)
            run(args)
            saved=load_session(next(Path(directory).glob('*.json')))
            self.assertEqual(saved['status'],'paused')
            self.assertEqual(saved['trials'],[])
            menu.assert_called_once()

    def test_calibration_escape_preserves_completed_answers_and_opens_menu(self):
        class CalibrationExit(FakeDisplay):
            def trial(self,target,exposure,timeout,phase,number):
                if number==3:
                    assert self.calibration_active
                    raise ReturnToMenu
                return super().trial(target,exposure,timeout,phase,number)
        with TemporaryDirectory() as directory,patch('visual_game.Display',CalibrationExit),patch('builtins.print'), \
             patch('start_menu.StartMenu.show',return_value=None) as menu:
            args=SimpleNamespace(resume=None,windowed=True,seed=42,repeats=10,grid=9,name='Calibration',timeout=5,
                output=directory,sampling='adaptive',spacing=32,questions=40,skip_practice=False,exposure_ms=None,no_menu=True)
            run(args)
            saved=load_session(next(Path(directory).glob('*.json')))
            self.assertEqual(saved['status'],'paused')
            self.assertIsNone(saved['exposure_ms'])
            self.assertEqual(len(saved['trials']),2)
            self.assertTrue(all(r['phase']=='practice' for r in saved['trials']))
            menu.assert_called_once()

    def test_pause_menu_saves_without_marking_resumed(self):
        with TemporaryDirectory() as directory,patch('pause_menu.PauseMenu.show',return_value='menu'):
            path=Path(directory)/'session.json'
            s=dict(schema_version=1,status='practice',trials=[],schedule=[])
            with self.assertRaises(ReturnToMenu):pause_session(None,s,path)
            saved=load_session(path)
            self.assertEqual(saved['status'],'paused')
            self.assertEqual(saved['pauses'][-1]['action'],'menu')
            self.assertNotIn('resumed_at',saved['pauses'][-1])

    def test_returns_to_setup_without_losing_wall_progress_or_pending_pair(self):
        class MenuDisplay(FakeDisplay):
            closed=0
            def trial(self,target,exposure,timeout,phase,number):
                if number==3:raise ReturnToMenu
                return super().trial(target,exposure,timeout,phase,number)
            def close(self):type(self).closed+=1
        with TemporaryDirectory() as directory,patch('visual_game.Display',MenuDisplay),patch('builtins.print'), \
             patch('start_menu.StartMenu.show',return_value=None) as menu:
            args=SimpleNamespace(resume=None,windowed=True,seed=42,repeats=10,grid=9,name='Wall',timeout=5,
                 output=directory,sampling='wall_break',spacing=32,questions=8,skip_practice=True,exposure_ms=250,no_menu=True)
            run(args)
            files=list(Path(directory).glob('*.json'));self.assertEqual(len(files),1)
            saved=load_session(files[0])
            self.assertEqual(saved['status'],'paused')
            self.assertEqual(len(saved['trials']),2)
            self.assertEqual(len(saved['schedule']),4)
            self.assertEqual(len(board_state(saved)[0]),2)
            self.assertEqual(MenuDisplay.closed,1)  # Only app exit closes the shared window.
            menu.assert_called_once()
            self.assertFalse(args.no_menu);self.assertIsNone(args.resume)
