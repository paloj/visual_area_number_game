import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from advanced_settings import DEFAULTS, DEFAULT_KEY_BINDINGS
from player_settings import load_preferences,save_preferences,load_key_bindings


class PlayerSettingsTests(unittest.TestCase):
    def test_old_fixed_default_migrates_but_new_explicit_fixed_persists(self):
        with TemporaryDirectory() as directory:
            path=Path(directory)/'player_settings.json'
            path.write_text(json.dumps(dict(delay_mode='fixed',delay_ms=500)))
            self.assertEqual(load_preferences(path)['delay_mode'],'auto')
            save_preferences(path,'Player',dict(DEFAULTS,delay_mode='fixed'))
            self.assertEqual(load_preferences(path)['delay_mode'],'fixed')
            self.assertEqual(DEFAULTS['delay_mode'],'auto')

    def test_exposure_profiles_survive_other_preference_saves(self):
        from player_settings import load_exposure_profiles,save_monitor_exposure
        with TemporaryDirectory() as directory:
            path=Path(directory)/'player_settings.json'
            save_monitor_exposure(path,'monitor-A','manual_ms',183.3333)
            save_preferences(path,'Player',DEFAULTS)
            self.assertEqual(load_exposure_profiles(path),{'monitor-A':{'manual_ms':183.3333}})
            save_monitor_exposure(path,'monitor-A','calibrated_ms',200)
            self.assertEqual(load_exposure_profiles(path),{'monitor-A':{'calibrated_ms':200}})
            self.assertFalse(save_monitor_exposure(path,None,'manual_ms',300))
            self.assertEqual(load_exposure_profiles(path),{'monitor-A':{'calibrated_ms':200}})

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

    def test_app_preferences_default_validate_and_survive_other_saves(self):
        from player_settings import load_app_settings
        from advanced_settings import live_features_active,live_features_status,APP_DEFAULTS
        with TemporaryDirectory() as directory:
            path=Path(directory)/'player_settings.json'
            self.assertEqual(load_app_settings(path),APP_DEFAULTS)
            save_preferences(path,'Janne',DEFAULTS,None,dict(live_features='off',streaming_tools=True,detail_level='research'))
            save_preferences(path,'Janne',DEFAULTS)
            saved=load_app_settings(path)
            self.assertEqual((saved['live_features'],saved['streaming_tools'],saved['detail_level']),('off',True,'research'))
            path.write_text(json.dumps(dict(live_features='sometimes',streaming_tools='yes',detail_level=3)))
            self.assertEqual(load_app_settings(path)['live_features'],'auto')
            self.assertFalse(load_app_settings(path)['streaming_tools'])
        self.assertTrue(live_features_active(dict(live_features='auto',detail_level='detailed')))
        self.assertTrue(live_features_active(dict(live_features='auto',detail_level='research')))
        self.assertTrue(live_features_active(dict(live_features='auto',detail_level='research',streaming_tools=True)))
        self.assertFalse(live_features_active(dict(live_features='off',streaming_tools=True)))
        self.assertTrue(live_features_active(dict(live_features='on',detail_level='research')))
        self.assertIn('Customize',live_features_status(dict(live_features='off')))

    def test_missing_or_corrupt_preferences_do_not_prevent_launch(self):
        with TemporaryDirectory() as directory:
            path=Path(directory)/'player_settings.json'
            self.assertEqual(load_preferences(path),{})
            for text in ('broken JSON','[]','null'):
                path.write_text(text)
                self.assertEqual(load_preferences(path),{})
            path.write_text(json.dumps(dict(name='Player',viewing_distance_cm=-5,wall_crack_opacity=999)))
            self.assertEqual(load_preferences(path),{'name':'Player'})
