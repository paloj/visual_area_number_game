import json
import threading
import unittest
from tempfile import TemporaryDirectory
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import urlopen

from live_dashboard import make_server


class LiveDashboardRouteTests(unittest.TestCase):
    def test_widget_routes_serve_the_dashboard_page(self):
        with TemporaryDirectory() as folder:
            session = Path(folder) / 'session.json'
            session.write_text(json.dumps(dict(trials=[], width=1280, height=720)), encoding='utf-8')
            server = make_server(session)
            threading.Thread(target=server.serve_forever, daemon=True).start()
            try:
                base = f'http://127.0.0.1:{server.server_address[1]}'
                page = urlopen(f'{base}/').read()
                for route in ('/heatmap', '/stats'):
                    with urlopen(f'{base}{route}') as response:
                        self.assertEqual(response.read(), page)
                        self.assertIn('text/html', response.headers['Content-Type'])
                with self.assertRaises(HTTPError) as missing:
                    urlopen(f'{base}/unknown')
                self.assertEqual(missing.exception.code, 404)
            finally:
                server.shutdown()
                server.server_close()


if __name__ == '__main__':
    unittest.main()
