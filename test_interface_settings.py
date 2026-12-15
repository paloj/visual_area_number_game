import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

from interface_settings import (APP_DEFAULTS,INTERFACE_PRESETS,interface_features,
    live_features_active,select_interface_preset,validate_app_settings)


class InterfaceSettingsTests(unittest.TestCase):
    def test_sharing_tools_default_on_but_explicit_off_is_preserved(self):
        self.assertTrue(validate_app_settings({})['streaming_tools'])
        self.assertFalse(validate_app_settings({'streaming_tools':False})['streaming_tools'])

    def test_presets_overrides_and_live_updates_are_independent(self):
        for preset in INTERFACE_PRESETS:
            for live in ('auto','on','off'):
                for share in (False,True):
                    with self.subTest(preset=preset,live=live,share=share):
                        app=select_interface_preset(dict(live_features=live,streaming_tools=share),preset)
                        self.assertEqual(interface_features(app),INTERFACE_PRESETS[preset])
                        self.assertEqual((app['live_features'],app['streaming_tools']),(live,share))
                        self.assertEqual(live_features_active(app),live!='off')
                        app['feature_overrides']={k:not v for k,v in INTERFACE_PRESETS[preset].items()}
                        self.assertEqual(interface_features(app),app['feature_overrides'])
                        self.assertEqual(live_features_active(app),live!='off')

    def test_invalid_overrides_are_ignored_and_default_dicts_are_not_shared(self):
        app=validate_app_settings(dict(interface_preset='missing',feature_overrides={'play':False,'technical':'yes','unknown':True}))
        self.assertEqual(app['interface_preset'],'standard')
        self.assertEqual(app['feature_overrides'],{'play':False})
        app['feature_overrides']['analysis']=False
        self.assertEqual(APP_DEFAULTS['feature_overrides'],{})
        self.assertEqual(validate_app_settings(None)['feature_overrides'],{})

    def test_legacy_research_preferences_preserve_effective_live_choice_once(self):
        from player_settings import load_app_settings,save_preferences
        from advanced_settings import DEFAULTS
        with TemporaryDirectory() as directory:
            path=Path(directory)/'player_settings.json'
            path.write_text(json.dumps(dict(live_features='auto',detail_level='research',streaming_tools=False)))
            app=load_app_settings(path)
            self.assertEqual(app['interface_preset'],'standard')
            self.assertFalse(live_features_active(app))
            self.assertTrue(interface_features(app)['technical'])
            app=select_interface_preset(app,'play')
            save_preferences(path,'Test',DEFAULTS,app=app)
            self.assertEqual(load_app_settings(path),app)
            app['live_features']='auto'
            save_preferences(path,'Test',DEFAULTS,app=select_interface_preset(app,'research'))
            self.assertTrue(live_features_active(load_app_settings(path)))

    def test_interface_presets_do_not_change_test_settings_questions_or_records(self):
        from advanced_settings import DEFAULTS
        from player_settings import save_preferences
        from test_continuation import FakeDisplay
        from visual_game import run
        from game_core import load_session
        snapshots=[]
        for preset in INTERFACE_PRESETS:
            with self.subTest(preset=preset),TemporaryDirectory() as directory:
                app=select_interface_preset(dict(live_features='off',streaming_tools=True),preset)
                app['feature_overrides']={k:False for k in INTERFACE_PRESETS[preset]}
                save_preferences(Path(directory)/'player_settings.json','Interface',DEFAULTS,app=app)
                args=SimpleNamespace(resume=None,windowed=True,seed=42,repeats=1,grid=9,name='Interface',timeout=5,
                    output=directory,sampling='adaptive',spacing=32,questions=8,skip_practice=True,exposure_ms=200,no_menu=True)
                with patch('visual_game.Display',FakeDisplay),patch('builtins.print'):
                    run(args)
                session=load_session(next(Path(directory).glob('Interface_*.json')))
                self.assertTrue(set(APP_DEFAULTS).isdisjoint(session))
                self.assertTrue(set(APP_DEFAULTS).isdisjoint(session['advanced']))
                snapshots.append((session['advanced'],session['schedule'],session['trials'],session['exposure_ms']))
        self.assertEqual(snapshots[0],snapshots[1])
        self.assertEqual(snapshots[0],snapshots[2])


if __name__=='__main__':unittest.main()
