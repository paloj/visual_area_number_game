import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch
from game_core import load_session
from test_continuation import FakeDisplay
from wall_timer import WallPlayTimer,format_duration,play_stats_text


class WallTimerTests(unittest.TestCase):
    def test_timer_excludes_pauses_and_continues_without_saving_clock_anchor(self):
        now=[100.0];s=dict(trials=[],status='measurement')
        timer=WallPlayTimer(s,lambda:now[0]);timer.start()
        now[0]+=12.5;timer.checkpoint()
        now[0]+=3.5;self.assertTrue(timer.pause('pause_menu'))
        self.assertEqual(s['wall_active_play_seconds'],16)
        now[0]+=900;self.assertFalse(timer.pause('nested_menu'))
        self.assertEqual(timer.elapsed(),16);self.assertEqual(s['wall_pause_count'],1)
        timer.start();now[0]+=4;timer.stop()
        now[0]+=80000
        restored=WallPlayTimer(s.copy(),lambda:now[0]);restored.start();now[0]+=5;restored.stop()
        self.assertEqual(restored.session['wall_active_play_seconds'],25)
        self.assertEqual(restored.session['wall_pause_count'],1)
        restored.session['status']='complete';restored.start();now[0]+=500
        self.assertEqual(restored.elapsed(),25)

    def test_old_runs_are_not_given_invented_historical_time(self):
        s=dict(trials=[dict(phase='measurement')],status='paused')
        WallPlayTimer(s)
        self.assertFalse(s['wall_play_time_complete'])
        self.assertEqual(s['wall_active_play_seconds'],0)
        self.assertIn('since update',play_stats_text(s))
        self.assertEqual(format_duration(3661.9),'1:01:01')

    def test_game_counts_manual_and_scheduled_pauses_excluding_all_waiting(self):
        from visual_game import run
        now=[0.0]
        class TimedDisplay(FakeDisplay):
            width,height=320,480
            def message(self,*args):now[0]+=100
            def close(self):now[0]+=1000
            def trial(self,*args):
                now[0]+=1
                if args[-1]==3:self.on_pause()
                now[0]+=1
                return super().trial(*args)
        def paused(*args,**kwargs):now[0]+=500;return 'resume'
        def timing(*args):now[0]+=25
        with TemporaryDirectory() as directory,patch('visual_game.Display',TimedDisplay), \
             patch('wall_timer.time.perf_counter',side_effect=lambda:now[0]), \
             patch('pause_menu.PauseMenu.show',side_effect=paused), \
             patch('visual_game.record_display_check',side_effect=timing), \
             patch('start_menu.StartMenu.show',return_value=None),patch('builtins.print'):
            args=SimpleNamespace(resume=None,windowed=True,seed=42,repeats=10,grid=9,name='Timer',timeout=5,
                output=directory,sampling='wall_break',spacing=32,questions=2,skip_practice=True,exposure_ms=250,no_menu=True)
            run(args);saved=load_session(next(Path(directory).glob('*.json')))
            self.assertEqual(saved['status'],'complete')
            self.assertEqual(saved['wall_active_play_seconds'],2*len(saved['trials']))
            self.assertEqual(saved['wall_pause_count'],1+(len(saved['trials'])-1)//48)
            self.assertEqual(saved['wall_play_pauses'][0]['reason'],'pause_menu')
            self.assertTrue(saved['wall_play_time_complete'])

    def test_auto_pause_interval_controls_scheduled_breaks(self):
        from visual_game import run
        from advanced_settings import DEFAULTS
        class QuietDisplay(FakeDisplay):
            width,height=320,480
        def scheduled_breaks(interval):
            with TemporaryDirectory() as directory,patch('visual_game.Display',QuietDisplay), \
                 patch('visual_game.record_display_check'),patch('start_menu.StartMenu.show',return_value=None),\
                 patch('builtins.print'):
                args=SimpleNamespace(resume=None,windowed=True,seed=42,repeats=10,grid=9,name='Breaks',timeout=5,
                    output=directory,sampling='wall_break',spacing=32,questions=2,skip_practice=True,exposure_ms=250,
                    no_menu=True,advanced={**DEFAULTS,'auto_pause_every':interval})
                run(args);saved=load_session(next(Path(directory).glob('*.json')))
            reasons=[p['reason'] for p in saved.get('wall_play_pauses',[])]
            return len(saved['trials']),reasons.count('scheduled_break')
        trials,breaks=scheduled_breaks(4)
        self.assertGreater(trials,4)
        self.assertEqual(breaks,(trials-1)//4)
        self.assertEqual(scheduled_breaks(0)[1],0)

    def test_saved_run_retains_time_and_pause_count_on_next_launch(self):
        from visual_game import run
        now=[0.0]
        class TimedDisplay(FakeDisplay):
            width,height=320,320
            leave=True
            def message(self,*args):now[0]+=100
            def trial(self,*args):
                if self.leave and args[-1]==5:
                    now[0]+=1;self.on_pause()
                now[0]+=2
                return super().trial(*args)
        with TemporaryDirectory() as directory,patch('visual_game.Display',TimedDisplay), \
             patch('wall_timer.time.perf_counter',side_effect=lambda:now[0]), \
             patch('pause_menu.PauseMenu.show',return_value='quit'), \
             patch('start_menu.StartMenu.show',return_value=None),patch('builtins.print'):
            args=SimpleNamespace(resume=None,windowed=True,seed=42,repeats=10,grid=9,name='Timer',timeout=5,
                output=directory,sampling='wall_break',spacing=32,questions=2,skip_practice=True,exposure_ms=250,no_menu=True)
            run(args);path=next(Path(directory).glob('*.json'));saved=load_session(path)
            self.assertEqual(saved['wall_active_play_seconds'],9)
            self.assertEqual(saved['wall_pause_count'],1)
            now[0]+=86400;TimedDisplay.leave=False;args.resume=path
            run(args);finished=load_session(path)
            self.assertEqual(finished['wall_active_play_seconds'],2*len(finished['trials'])+1)
            self.assertEqual(finished['wall_pause_count'],1+(len(finished['trials'])-1)//48)
            self.assertEqual(finished['status'],'complete')
