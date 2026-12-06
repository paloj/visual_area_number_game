import json
import tempfile
import threading
import unittest
import urllib.request
from pathlib import Path

from results_analysis import serve


class ResultsServerTests(unittest.TestCase):
    def test_refresh_shows_runs_saved_after_start(self):
        with tempfile.TemporaryDirectory() as directory:
            server = serve(directory, 0)
            threading.Thread(target=server.serve_forever, daemon=True).start()
            url = f'http://127.0.0.1:{server.server_port}/'
            try:
                get = lambda: urllib.request.urlopen(url).read().decode('utf-8')
                self.assertNotIn('late_run.json', get())
                Path(directory, 'late_run.json').write_text(json.dumps(
                    dict(schema_version=1, player='P', created_at='2026-12-06', trials=[], schedule=[])), encoding='utf-8')
                self.assertIn('late_run.json', get())
            finally:
                server.shutdown()
                server.server_close()


if __name__ == '__main__':
    unittest.main()
