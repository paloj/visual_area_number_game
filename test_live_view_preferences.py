"""Live appearance preferences persist across runs without changing player/test data."""
import json
import threading
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from live_dashboard import make_server, load_view_preferences, validate_view_preferences


class LiveViewPreferenceTests(unittest.TestCase):
    def test_settings_auth_validation_and_persistence_across_runs(self):
        with TemporaryDirectory() as folder:
            path=Path(folder)
            originals={name:'{"untouched":true}' for name in ('a.json','b.json','player_settings.json')}
            for name,content in originals.items():(path/name).write_text(content,encoding='utf-8')
            values=dict(keypad_layout='vertical',keypad_style='numbers',keypad_color='#ff00aa',keypad_ms=850,show_keypad=True,zoom=False,tools=True)
            for index in range(2):
                server=make_server(path/('a.json' if index==0 else 'b.json'),token='secret')
                threading.Thread(target=server.serve_forever,daemon=True).start()
                base=f'http://127.0.0.1:{server.server_port}/view-settings'
                try:
                    with self.assertRaises(HTTPError):urlopen(base,timeout=2)
                    with self.assertRaises(HTTPError):urlopen(Request(base,data=b'{}',headers={'Content-Type':'application/json'}),timeout=2)
                    url=base+'?token=secret'
                    with urlopen(Request(url,method='OPTIONS'),timeout=2) as response:
                        self.assertEqual(response.headers['Access-Control-Allow-Origin'],'*')
                    if index==0:
                        with urlopen(Request(url,data=json.dumps(values).encode(),headers={'Content-Type':'application/json'}),timeout=2) as response:self.assertEqual(response.status,204)
                        for bad in ({'exposure_ms':10},{'keypad_ms':0},{'keypad_ms':True},{'keypad_color':'red'},[],{'tools':1}):
                            with self.assertRaises(HTTPError) as error:urlopen(Request(url,data=json.dumps(bad).encode(),headers={'Content-Type':'application/json'}),timeout=2)
                            self.assertEqual(error.exception.code,400)
                        with patch('live_dashboard.save_view_preferences',side_effect=OSError('Read only')):
                            with self.assertRaises(HTTPError) as error:urlopen(Request(url,data=b'{}',headers={'Content-Type':'application/json'}),timeout=2)
                            self.assertEqual(error.exception.code,503)
                    with urlopen(url,timeout=2) as response:
                        self.assertEqual(json.load(response),{**values,'keypad_color':'#FF00AA'})
                finally:server.shutdown();server.server_close()
            for name,content in originals.items():self.assertEqual((path/name).read_text(encoding='utf-8'),content)
            self.assertEqual(list(path.glob('*.tmp')),[])

    def test_corrupt_storage_and_duration_bounds(self):
        with TemporaryDirectory() as folder:
            from live_dashboard import VIEW_PREFERENCES_FILE
            (Path(folder)/VIEW_PREFERENCES_FILE).write_text('{unfinished',encoding='utf-8')
            self.assertEqual(load_view_preferences(folder),{})
        for duration in (50,300,2000):self.assertEqual(validate_view_preferences({'keypad_ms':duration}),{'keypad_ms':duration})
        for duration in (-1,49,2001,3.5,float('nan')):
            with self.assertRaises(ValueError):validate_view_preferences({'keypad_ms':duration})


if __name__=='__main__':unittest.main()
