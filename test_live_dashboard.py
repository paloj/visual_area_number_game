import json
import socket
import threading
import unittest
from tempfile import TemporaryDirectory
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from unittest.mock import patch

import live_dashboard
from live_dashboard import make_server


class LiveDashboardRouteTests(unittest.TestCase):
    def test_saved_events_are_authenticated_and_do_not_block_snapshots(self):
        with TemporaryDirectory() as folder:
            path=Path(folder)/'run.json'
            data=dict(trials=[],width=800,height=600)
            path.write_text(json.dumps(data))
            server=make_server(path,token='test-token')
            threading.Thread(target=server.serve_forever,daemon=True).start()
            base=f'http://127.0.0.1:{server.server_port}'
            try:
                with self.assertRaises(HTTPError):urlopen(base+'/events',timeout=2)
                with urlopen(base+'/events?token=test-token',timeout=2) as events:
                    self.assertEqual(events.headers['Content-Type'],'text/event-stream')
                    def saved_event():
                        kind='message'
                        while True:
                            line=events.readline()
                            if line.startswith(b'event:'):kind=line.decode().split(':',1)[1].strip()
                            if line==b'\n':kind='message'
                            if line.startswith(b'data:') and kind=='message':return line
                            if not line:self.fail('Event stream ended')
                    self.assertEqual(saved_event(),b'data: saved\n')
                    with urlopen(base+'/snapshot?token=test-token',timeout=2) as response:
                        self.assertEqual(json.load(response)['recorded'],0)
                    path.write_text(json.dumps({**data,'status':'paused'}))
                    self.assertEqual(saved_event(),b'data: saved\n')
            finally:server.shutdown();server.server_close()

    def test_game_results_endpoint_is_authenticated_and_refreshes_svg_metadata(self):
        with TemporaryDirectory() as folder:
            path=Path(folder)/'run.json'
            path.write_text(json.dumps(dict(schema_version=1,trials=[],schedule=[],width=800,height=600)),encoding='utf-8')
            server=make_server(path,token='test-token')
            threading.Thread(target=server.serve_forever,daemon=True).start()
            base=f'http://127.0.0.1:{server.server_port}'
            try:
                for route in ('/results','/result-svg?file=run.json'):
                    with self.assertRaises(HTTPError) as error:urlopen(base+route)
                    self.assertEqual(error.exception.code,403)
                with urlopen(base+'/results?token=test-token') as response:
                    data=json.load(response)
                    self.assertEqual(response.headers['Access-Control-Allow-Origin'],'*')
                self.assertEqual(data['runs'][0]['file'],'run.json')
                self.assertIsNone(data['runs'][0]['svg_content'])
                with urlopen(base+'/results?token=test-token&since='+data['version']) as response:
                    self.assertTrue(json.load(response)['unchanged'])
                path.with_suffix('.svg').write_text('<svg xmlns="http://www.w3.org/2000/svg"/>')
                with urlopen(base+'/results?token=test-token&since='+data['version']) as response:
                    updated=json.load(response)
                self.assertNotEqual(data['version'],updated['version'])
                self.assertIsNotNone(updated['runs'][0]['svg_version'])
                with urlopen(base+'/result-svg?token=test-token&file=run.json') as response:
                    self.assertIn(b'<svg',response.read())
                with self.assertRaises(HTTPError) as error:
                    urlopen(base+'/result-svg?token=test-token&file=../outside.json')
                self.assertEqual(error.exception.code,400)
            finally:server.shutdown();server.server_close()

    def test_current_endpoint_restarts_for_a_different_run(self):
        with TemporaryDirectory() as folder:
            directory = Path(folder)
            first = directory / 'first.json'
            second = directory / 'second.json'
            for path, player in ((first, 'First'), (second, 'Second')):
                path.write_text(json.dumps(dict(trials=[], width=800, height=600, player=player)), encoding='utf-8')
            token = live_dashboard.current_token(directory)
            with socket.socket() as sock:
                sock.bind(('127.0.0.1', 0))
                port = sock.getsockname()[1]
            with patch.object(live_dashboard, 'CURRENT_PORT', port):
                for path, player in ((first, 'First'), (second, 'Second')):
                    worker = live_dashboard.start_current_dashboard(path)
                    try:
                        with urlopen(f'http://127.0.0.1:{port}/snapshot?token={token}') as response:
                            self.assertEqual(json.load(response)['player'], player)
                    finally:
                        worker.terminate()
                        worker.join(timeout=5)

    def test_current_game_endpoint_requires_the_local_view_token(self):
        with TemporaryDirectory() as folder:
            session = Path(folder) / 'session.json'
            session.write_text(json.dumps(dict(trials=[], width=1280, height=720)), encoding='utf-8')
            server = make_server(session, token='test-token')
            threading.Thread(target=server.serve_forever, daemon=True).start()
            try:
                base = f'http://127.0.0.1:{server.server_address[1]}'
                with self.assertRaises(HTTPError) as denied:
                    urlopen(f'{base}/snapshot')
                self.assertEqual(denied.exception.code, 403)
                request = Request(f'{base}/snapshot?token=test-token', headers={'Origin': 'null'})
                with urlopen(request) as response:
                    self.assertEqual(json.load(response)['recorded'], 0)
                    self.assertEqual(response.headers['Access-Control-Allow-Origin'], '*')
            finally:
                server.shutdown()
                server.server_close()

    def test_widget_routes_serve_the_dashboard_page(self):
        with TemporaryDirectory() as folder:
            session = Path(folder) / 'session.json'
            session.write_text(json.dumps(dict(trials=[], width=1280, height=720)), encoding='utf-8')
            server = make_server(session)
            threading.Thread(target=server.serve_forever, daemon=True).start()
            try:
                base = f'http://127.0.0.1:{server.server_address[1]}'
                page = urlopen(f'{base}/').read()
                for route in ('/heatmap', '/stats', '/keypad'):
                    with urlopen(f'{base}{route}') as response:
                        self.assertEqual(response.read(), page)
                        self.assertIn('text/html', response.headers['Content-Type'])
                with self.assertRaises(HTTPError) as missing:
                    urlopen(f'{base}/unknown')
                self.assertEqual(missing.exception.code, 404)
            finally:
                server.shutdown()
                server.server_close()

    def test_restore_reuses_the_port_after_the_game_restarts(self):
        with TemporaryDirectory() as folder:
            session = Path(folder) / 'run.json'
            session.write_text(json.dumps(dict(trials=[], width=1280, height=720)), encoding='utf-8')
            self.assertIsNone(live_dashboard.restore_live_dashboard(session))
            url = live_dashboard.start_live_dashboard(session)
            key = str(session.resolve())
            try:
                # Simulate the game quitting: the daemon server process goes away.
                process = live_dashboard._workers.pop(key)[0]
                process.terminate()
                process.join(timeout=5)
                restored = live_dashboard.restore_live_dashboard(session)
                self.assertEqual(restored, url)
                with urlopen(restored) as response:
                    self.assertEqual(response.status, 200)
            finally:
                worker = live_dashboard._workers.pop(key, None)
                if worker:
                    worker[0].terminate()
                    worker[0].join(timeout=5)


if __name__ == '__main__':
    unittest.main()
