"""Slow-storage integration checks with real pygame trial logic and atomic files."""
import os
os.environ['SDL_VIDEODRIVER']='dummy'
os.environ['SDL_AUDIODRIVER']='dummy'
import json
import time
import threading
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch,Mock
from background_save import saving_scope,enqueue_session
from session_lock import session_writer_scope
from game_core import _write_session
from visual_game import Display,finish_run
from wall_break import board_layout
from pause_menu import pause_session,PauseMenu

class SlowDiskTests(unittest.TestCase):
    def test_blocked_disk_does_not_change_feedback_or_exposure(self):
        for synced in (False,True):
            results=[]
            for blocked in (False,True):
                with self.subTest(synced=synced,blocked=blocked),TemporaryDirectory() as folder,session_writer_scope():
                    entered=threading.Event();release=threading.Event()
                    if not blocked:release.set()
                    def slow_write(path,s):
                        entered.set()
                        if not release.wait(5):raise OSError('Test disk was not released')
                        return _write_session(path,s)
                    d=Display(windowed=True,size=(800,600));pg=d.pg
                    now=[0.0];sent=[False];feedback=[];flips=[]
                    class Clock:
                        def tick(self,hz):now[0]+=1/hz
                    d.clock=Clock();d.timing=dict(sync_verified=synced,frame_ms=5)
                    d.advanced.update(delay_mode='fixed',delay_ms=0)
                    d.wall_session=dict(grid=9,sampling='wall_break',trials=[],schedule=[],**board_layout(800,600,40,24,56))
                    cell=d.wall_session['rows']//2*d.wall_session['columns']+d.wall_session['columns']//2+1
                    target=dict(kind='peripheral',cell=cell,x=456,y=300,a=2,b=3)
                    onset=[None]
                    def flip():
                        if synced:now[0]+=.005
                        flips.append(now[0])
                        if len(flips)==(4 if synced else 2):onset[0]=now[0]
                    def events():
                        if onset[0] is not None and now[0]-onset[0]>=.020 and not sent[0]:
                            sent[0]=True;return [pg.event.Event(pg.KEYDOWN,key=pg.K_5)]
                        return []
                    draw=d.draw_wall_feedback
                    def animate(*args,**kwargs):feedback.append(now[0]);draw(*args,**kwargs)
                    try:
                        with patch('game_core._write_session',side_effect=slow_write),saving_scope():
                            enqueue_session(Path(folder)/'run.json',{'trials':[]})
                            self.assertTrue(entered.wait(2))
                            enqueue_session(Path(folder)/'run.json',{'trials':[],'latest':True})
                            try:
                                started=time.monotonic()
                                with patch('visual_game.time.perf_counter',side_effect=lambda:now[0]),patch.object(pg.display,'flip',flip),patch.object(d,'release_keys'),patch.object(d,'events',side_effect=events),patch.object(d,'draw_wall_feedback',side_effect=animate):
                                    row=d.trial(target,175 if synced else 173,1000,'measurement',1)
                                self.assertLess(time.monotonic()-started,1)
                                if blocked:self.assertFalse(release.is_set())
                                latency=(feedback[0]-onset[0])*1000-row['response_ms']
                                self.assertLessEqual(abs(latency),.01)
                                results.append((row['actual_exposure_ms'],row['response_ms'],row['exposure_frames'],latency))
                            finally:release.set()
                        self.assertTrue(json.loads((Path(folder)/'run.json').read_text())['latest'])
                    finally:release.set();d.close()
            self.assertEqual(results[0],results[1])
            self.assertLessEqual(abs(results[1][0]-(175 if synced else 173)),1)
            print('Slow disk trial:', 'frame-counted' if synced else 'software',results[1])

    def _boundary(self,exit_game):
        with TemporaryDirectory() as folder,session_writer_scope():
            path=Path(folder)/'run.json';entered=threading.Event();release=threading.Event();commits=[]
            def write(path,s):
                entered.set()
                if not release.wait(5):raise OSError('Test disk was not released')
                result=_write_session(path,s);commits.append(len(s['trials']));return result
            s={'status':'measurement','trials':[]}
            display=Mock();display.app_settings={}
            def show(*args):
                saved=json.loads(path.read_text())
                self.assertEqual(saved['status'],'paused');self.assertEqual(len(saved['trials']),10)
                return 'quit' if exit_game else 'resume'
            with patch('game_core._write_session',side_effect=write),saving_scope() as worker:
                enqueue_session(path,s);self.assertTrue(entered.wait(2))
                for i in range(10):
                    s['trials'].append(dict(phase='measurement',kind='center',a=2,b=3,response=5,correct=True))
                    enqueue_session(path,s)
                timer=threading.Timer(.15,release.set);timer.start()
                started=time.monotonic()
                try:
                    with patch.object(PauseMenu,'show',side_effect=show):
                        if exit_game=='direct':
                            def closed():self.assertEqual(len(json.loads(path.read_text())['trials']),10)
                            display.close.side_effect=closed
                            with patch('builtins.print'):finish_run(display,s,path,None,None)
                            display.close.assert_called_once()
                        elif exit_game:
                            from game_core import QuitGame
                            with self.assertRaises(QuitGame):pause_session(display,s,path)
                            with patch('builtins.print'):finish_run(display,s,path,None,None)
                            display.close.assert_called_once()
                        else:pause_session(display,s,path)
                    self.assertGreaterEqual(time.monotonic()-started,.1)
                    self.assertEqual(len(json.loads(path.read_text())['trials']),10)
                    import csv
                    with path.with_suffix('.csv').open(newline='',encoding='utf-8') as stream:
                        rows=list(csv.DictReader(stream))
                    self.assertEqual(len(rows),10)
                    self.assertTrue(all(row['response']=='5' for row in rows))
                    self.assertEqual(commits[:2],[0,10])
                finally:release.set();timer.join()
            self.assertFalse(worker.thread.is_alive())

    def test_pause_waits_and_commits_every_answer(self):self._boundary(False)
    def test_exit_waits_and_commits_every_answer(self):self._boundary(True)

    def test_direct_shutdown_drains_before_closing_display(self):self._boundary('direct')
