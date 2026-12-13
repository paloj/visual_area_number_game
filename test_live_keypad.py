"""Transient input delivery must not depend on saving or alter test inputs."""
import json
import socket
import threading
import time
import unittest
from pathlib import Path
from queue import Queue
from tempfile import TemporaryDirectory
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import urlopen

from test_screen_sizes import args_for  # Headless SDL configuration.
from visual_game import Display
from live_keypad import KeypadEvents, publisher, register_channel, release_channel
from live_dashboard import make_server, start_current_dashboard, start_live_dashboard, stop_live_dashboards, current_token


class KeypadEventsTests(unittest.TestCase):
    def test_ephemeral_events_have_cursors_and_do_not_replay_on_connect(self):
        state=KeypadEvents();state.push(5,time.time())
        initial=state.read()
        self.assertEqual(initial['sequence'],1);self.assertEqual(initial['events'],[])
        state.push(5,time.time());state.push(0,time.time())
        packet=state.read(initial['sequence'],initial['stream'])
        self.assertEqual([e['number'] for e in packet['events']],[5,0])
        self.assertEqual(state.read(packet['sequence'],packet['stream'])['events'],[])
        self.assertEqual(state.read(0,'different-run')['events'],[])
        state.push(11,time.time());state.push(True,time.time());state.push(3,time.time()-5)
        self.assertEqual(state.sequence,3)
        for i in range(100):state.push(i%10,time.time())
        self.assertEqual(len(state.read(0,state.stream)['events']),64)

    def test_full_channel_drops_input_without_blocking_and_is_run_specific(self):
        class Channel(Queue):
            def close(self):self.closed=True
        class Process:
            def is_alive(self):return True
        with TemporaryDirectory() as folder:
            a,b=Path(folder)/'a.json',Path(folder)/'b.json'
            process1,process2=Process(),Process();queue1,queue2=Channel(1),Channel(1)
            register_channel(a,process1,queue1);register_channel(b,process2,queue2)
            try:
                send=publisher(a);send(2)
                started=time.monotonic()
                for _ in range(1000):send(5)
                self.assertLess(time.monotonic()-started,.5)
                self.assertEqual(queue1.get_nowait()[0],2);self.assertTrue(queue2.empty())
                self.assertEqual(list(Path(folder).iterdir()),[])
            finally:release_channel(process1);release_channel(process2)
            self.assertTrue(queue1.closed and queue2.closed)

    def test_routes_push_numbers_without_waiting_for_a_valid_save(self):
        with TemporaryDirectory() as folder:
            path=Path(folder)/'run.json';path.write_text('{unfinished',encoding='utf-8')
            server=make_server(path,token='test-token')
            threading.Thread(target=server.serve_forever,daemon=True).start()
            base=f'http://127.0.0.1:{server.server_port}'
            try:
                with self.assertRaises(HTTPError):urlopen(base+'/keypad-events',timeout=2)
                with self.assertRaises(HTTPError):urlopen(base+'/snapshot?token=test-token',timeout=2)
                with urlopen(base+'/events?token=test-token',timeout=2) as stream:
                    def packet():
                        kind=None
                        while True:
                            line=stream.readline()
                            if not line:self.fail('SSE ended')
                            if line.startswith(b'event:'):kind=line.split(b':',1)[1].strip()
                            if line.startswith(b'data:') and kind==b'keypad':return json.loads(line[5:])
                            if line==b'\n':kind=None
                    initial=packet();self.assertEqual(initial['events'],[])
                    started=time.monotonic();server.keypad.push(8,time.time())
                    event=packet();self.assertLess(time.monotonic()-started,1)
                    self.assertEqual(event['events'][0]['number'],8)
                    with urlopen(base+f'/keypad-events?token=test-token&since=0&stream={initial["stream"]}',timeout=2) as response:
                        data=json.load(response);self.assertEqual(data['events'][0]['number'],8)
                    self.assertEqual(path.read_text(encoding='utf-8'),'{unfinished')
            finally:server.shutdown();server.server_close()

    def test_spawned_workers_both_receive_inputs_and_restart_with_a_fresh_stream(self):
        with TemporaryDirectory() as folder:
            path=Path(folder)/'run.json';path.write_text(json.dumps(dict(trials=[],width=800,height=600)),encoding='utf-8')
            token=current_token(folder)
            with socket.socket() as sock:
                sock.bind(('127.0.0.1',0));port=sock.getsockname()[1]
            with patch('live_dashboard.CURRENT_PORT',port):
                worker=start_current_dashboard(path)
                try:
                    run_url=start_live_dashboard(path)
                    urls=[f'http://127.0.0.1:{port}/keypad-events?token={token}',run_url+'keypad-events?unused=1']
                    initial=[]
                    for url in urls:
                        with urlopen(url,timeout=2) as response:initial.append(json.load(response))
                    publisher(path)(7)
                    for url,old in zip(urls,initial):
                        deadline=time.monotonic()+2;data=None
                        while time.monotonic()<deadline:
                            with urlopen(url+f'&since={old["sequence"]}&stream={old["stream"]}',timeout=2) as response:data=json.load(response)
                            if data['events']:break
                            time.sleep(.01)
                        self.assertEqual(data['events'][0]['number'],7)
                    worker.terminate();worker.join(5);release_channel(worker)
                    worker=start_current_dashboard(path)
                    with urlopen(urls[0],timeout=2) as response:new=json.load(response)
                    self.assertNotEqual(new['stream'],initial[0]['stream']);self.assertEqual(new['events'],[])
                finally:
                    worker.terminate();worker.join(5);release_channel(worker);stop_live_dashboards()


class KeypadCaptureTests(unittest.TestCase):
    def setUp(self):
        self.d=Display(windowed=True,size=(800,600));self.addCleanup(self.d.close)

    def test_only_game_digits_are_observed_with_keyboard_and_controller_mappings(self):
        d=self.d;pg=d.pg;seen=[];d.keypad_publish=seen.append;d.input_context='game'
        events=[pg.event.Event(pg.KEYDOWN,key=pg.K_KP7),pg.event.Event(pg.KEYDOWN,key=pg.K_0),
                pg.event.Event(pg.KEYDOWN,key=pg.K_z),pg.event.Event(pg.KEYDOWN,key=pg.K_SPACE),
                pg.event.Event(pg.KEYDOWN,key=pg.K_8,repeat=True)]
        with patch.object(pg.event,'get',return_value=events):returned=d.events()
        self.assertEqual(seen,[7,0,1]);self.assertEqual(len(returned),5)
        # Native controllers produce the same answer actions after normalization.
        event=d.inputs.action_event('answer_9','leftstick')
        with patch.object(d.inputs,'events',return_value=[event]):d.events()
        self.assertEqual(seen[-1],9)
        with patch.object(pg.event,'get',return_value=[pg.event.Event(pg.KEYDOWN,key=pg.K_4)]):d.events(context='info')
        self.assertEqual(seen,[7,0,1,9])
        d.prepare_menu();self.assertIsNone(d.keypad_publish)

    def test_busy_input_channel_does_not_change_exposure_or_answer(self):
        class Channel(Queue):
            def close(self):pass
        class Process:
            def is_alive(self):return True
        d=self.d;pg=d.pg;process=Process();queue=Channel(1)
        with TemporaryDirectory() as folder:
            path=Path(folder)/'run.json';register_channel(path,process,queue)
            try:
                d.keypad_publish=publisher(path);d.keypad_publish(1)  # Simulate a blocked consumer.
                d.advanced.update(delay_mode='fixed',delay_ms=0)
                for synced in (False,True):
                    now=[0.0];sent=[False];d.timing=dict(sync_verified=synced,frame_ms=5)
                    class Clock:
                        def tick(self,hz):now[0]+=1/hz
                    d.clock=Clock()
                    def events():
                        if now[0]>=.04 and not sent[0]:sent[0]=True;return [pg.event.Event(pg.KEYDOWN,key=pg.K_5)]
                        return []
                    def flip():
                        if synced:now[0]+=.005
                    with patch('visual_game.time.perf_counter',side_effect=lambda:now[0]),patch.object(pg.event,'get',side_effect=events),patch.object(pg.display,'flip',side_effect=flip):
                        row=d.trial(dict(kind='peripheral',cell=0,x=80,y=80,a=2,b=3),175 if synced else 173,1000,'measurement',1)
                    self.assertEqual(row['response'],5);self.assertTrue(row['correct'])
                    self.assertLessEqual(abs(row['actual_exposure_ms']-(175 if synced else 173)),1)
            finally:release_channel(process)


if __name__=='__main__':unittest.main()
