import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from advanced_settings import DEFAULTS, DEFAULT_KEY_BINDINGS
from player_settings import load_preferences,save_preferences,load_key_bindings


class PlayerSettingsTests(unittest.TestCase):
    def test_key_bindings_persist_and_invalid_saved_bindings_fall_back(self):
        with TemporaryDirectory() as directory:
            path=Path(directory)/'player_settings.json'
            self.assertEqual(load_key_bindings(path),DEFAULT_KEY_BINDINGS)
            custom={**DEFAULT_KEY_BINDINGS,'answer_1':'j','pause':'o'}
            save_preferences(path,'Janne',DEFAULTS,custom)
            self.assertEqual(load_key_bindings(path),custom)
            save_preferences(path,'Janne',DEFAULTS)
            self.assertEqual(load_key_bindings(path),DEFAULT_KEY_BINDINGS)
            path.write_text(json.dumps(dict(key_bindings={**DEFAULT_KEY_BINDINGS,'answer_2':'z'})))
            self.assertEqual(load_key_bindings(path),DEFAULT_KEY_BINDINGS)
            path.write_text(json.dumps(dict(key_bindings=['z'])))
            self.assertEqual(load_key_bindings(path),DEFAULT_KEY_BINDINGS)

    def test_name_physical_details_and_crack_preferences_round_trip(self):
        with TemporaryDirectory() as directory:
            path=Path(directory)/'player_settings.json'
            values={**DEFAULTS,'viewing_distance_cm':60,'monitor_width_cm':59.7,
                    'wall_crack_hex':'#445566','wall_crack_opacity':35}
            save_preferences(path,'Janne',values)
            loaded=load_preferences(path)
            self.assertEqual(loaded['name'],'Janne')
            for key in values:self.assertEqual(loaded[key],values[key])
            save_preferences(path,'Another player',{**values,'viewing_distance_cm':''})
            self.assertEqual(load_preferences(path)['viewing_distance_cm'],'')
            self.assertEqual(load_preferences(path)['name'],'Another player')

    def test_missing_or_corrupt_preferences_do_not_prevent_launch(self):
        with TemporaryDirectory() as directory:
            path=Path(directory)/'player_settings.json'
            self.assertEqual(load_preferences(path),{})
            for text in ('broken JSON','[]','null'):
                path.write_text(text)
                self.assertEqual(load_preferences(path),{})
            path.write_text(json.dumps(dict(name='Player',viewing_distance_cm=-5,wall_crack_opacity=999)))
            self.assertEqual(load_preferences(path),{'name':'Player'})
