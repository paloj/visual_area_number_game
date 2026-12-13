import threading
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from background_save import SaveWorker,SaveError,saving_scope,enqueue_session
from game_core import save_session

class BackgroundSaveTests(unittest.TestCase):
    def test_coalesces_pending_and_copies_mutable_state(self):
        entered=threading.Event();release=threading.Event();written=[]
        def write(path,s):
            if not written:entered.set();release.wait(5)
            written.append(s)
        worker=SaveWorker(write)
        try:
            worker.submit('test.json',{'n':[1]});self.assertTrue(entered.wait(2))
            value={'n':[2]};worker.submit('test.json',value);value['n'][0]=99
            worker.submit('test.json',{'n':[3]})
            release.set();worker.flush()
            self.assertEqual(written,[{'n':[1]},{'n':[3]}])
            worker.submit('test.json',value);value['n'][0]=100
            worker.flush();self.assertEqual(written[-1],{'n':[99]})
        finally:release.set();worker.close()

    def test_close_waits_for_slow_writer_and_drains(self):
        entered=threading.Event();release=threading.Event();done=threading.Event();written=[]
        def write(path,s):entered.set();release.wait(5);written.append(s)
        worker=SaveWorker(write);worker.submit('test.json',1);self.assertTrue(entered.wait(2))
        closer=threading.Thread(target=lambda:(worker.close(),done.set()))
        closer.start()
        try:
            self.assertFalse(done.wait(.05));release.set();closer.join(2)
            self.assertTrue(done.is_set());self.assertEqual(written,[1]);self.assertFalse(worker.thread.is_alive())
        finally:release.set();closer.join()

    def test_failure_is_reported_by_flush_submit_and_close(self):
        def write(*args):raise OSError('disk full')
        worker=SaveWorker(write);worker.submit('test.json',{})
        with self.assertRaisesRegex(SaveError,'disk full'):worker.flush()
        with self.assertRaises(SaveError):worker.submit('test.json',{})
        with self.assertRaises(SaveError):worker.close()
        self.assertFalse(worker.thread.is_alive())

    def test_sync_save_is_a_barrier_and_uses_one_worker(self):
        calls=[]
        def write(path,s):calls.append((s['version'],threading.current_thread().name))
        with TemporaryDirectory() as folder,patch('game_core._write_session',side_effect=write):
            with saving_scope():
                path=Path(folder)/'run.json'
                enqueue_session(path,{'version':1})
                save_session(path,{'version':2})
            self.assertEqual([x[0] for x in calls],[1,2])
            self.assertEqual(calls[0][1],'session-save')
            self.assertEqual(calls[1][1],threading.current_thread().name)

    def test_scope_drains_even_when_game_raises(self):
        calls=[]
        with TemporaryDirectory() as folder,patch('game_core._write_session',side_effect=lambda p,s:calls.append(s)):
            with self.assertRaisesRegex(ValueError,'game error'):
                with saving_scope():
                    enqueue_session(Path(folder)/'run.json',{'version':1})
                    raise ValueError('game error')
        self.assertEqual(calls,[{'version':1}])

    def test_real_writer_commits_latest_snapshot_under_session_lock(self):
        import json
        from session_lock import session_writer_scope
        with TemporaryDirectory() as folder,session_writer_scope():
            path=Path(folder)/'run.json'
            with saving_scope():
                for i in range(10):enqueue_session(path,{'trials':[],'version':i})
            self.assertEqual(json.loads(path.read_text())['version'],9)
            self.assertTrue(path.with_suffix('.csv').exists())

    def test_background_failure_is_shown_before_display_closes(self):
        from visual_game import finish_run
        from unittest.mock import Mock
        events=[];display=Mock()
        display.message.side_effect=lambda lines:events.append(('message',' '.join(lines)))
        display.close.side_effect=lambda:events.append(('close',''))
        with patch('background_save.flush_saves',side_effect=SaveError('disk full')),patch('builtins.print'):
            with self.assertRaises(SaveError):finish_run(display,None,None,None,None)
        self.assertIn('disk full',events[0][1]);self.assertEqual(events[1][0],'close')

    def test_pause_menu_opens_only_after_committed_pause_snapshot(self):
        from pause_menu import pause_session,PauseMenu
        from unittest.mock import Mock
        writes=[]
        session={'status':'measurement','trials':[]}
        def write(path,s):writes.append(s['status'])
        def show(*args):
            self.assertEqual(writes,['measurement','paused'])
            return 'resume'
        with TemporaryDirectory() as folder,patch('game_core._write_session',side_effect=write),patch.object(PauseMenu,'show',side_effect=show):
            display=Mock();display.app_settings={}
            with saving_scope():
                path=Path(folder)/'run.json';enqueue_session(path,session)
                pause_session(display,session,path)
        self.assertEqual(writes,['measurement','paused','measurement'])

    def test_csv_warning_does_not_discard_successful_json_commit(self):
        worker=SaveWorker(lambda *args:'JSON saved; CSV export failed')
        try:
            worker.submit('test.json',{});worker.flush()
            self.assertIn('CSV',worker.warning)
            worker.check()
        finally:worker.close()
