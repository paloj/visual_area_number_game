"""Experience preferences must never override a continued run's protocol."""
import copy
import json
import os
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from test_screen_sizes import args_for
from test_wall_break import session
from test_continuation import FakeDisplay
from visual_game import Display, run
from game_core import load_session, ReturnToMenu
from start_menu import StartMenu
from experience_menu import ExperienceMenu
from advanced_settings import AdvancedMenu, DEFAULTS
from interface_settings import (APP_DEFAULTS,select_experience_profile,interface_features,
                                starting_mode,quick_continue_visible,validate_app_settings)
from player_settings import save_preferences,load_preferences,load_app_settings,save_monitor_exposure,load_exposure_profiles
from previous_runs import latest_continuable_run
from controller_navigation import menu_events


class ExperienceTests(unittest.TestCase):
    def setUp(self):
        self.directory=TemporaryDirectory();self.addCleanup(self.directory.cleanup)
        self.folder=Path(self.directory.name)
        self.prefs=self.folder/'player_settings.json'
        self.display=Display(windowed=True,size=(960,720));self.addCleanup(self.display.close)
        self.pg=self.display.pg

    def key(self,key,**extra):
        return self.pg.event.Event(self.pg.KEYDOWN,key=key,**extra)

    def write_run(self,name='run',mtime=100,**settings):
        path=self.folder/(name+'.json')
        path.write_text(json.dumps({**session(),**settings}),encoding='utf-8')
        os.utime(path,(mtime,mtime))
        return path

    def save_profile(self,profile,**extra):
        app={**select_experience_profile({},profile),**extra}
        save_preferences(self.prefs,'Player',DEFAULTS,app=app)
        return app

    def test_profile_defaults_only_change_menus_and_preserve_explicit_overrides(self):
        for profile,mode in (('gamer','wall_break'),('research','adaptive')):
            app=select_experience_profile(dict(live_features='off',streaming_tools=True,
                quick_continue='on',ui_scale='auto',show_intro=False),profile)
            self.assertEqual(starting_mode(app),mode)
            self.assertEqual((app['live_features'],app['streaming_tools'],app['show_intro']),('off',True,False))
            self.assertEqual(app['quick_continue'],'on')
            self.assertEqual(interface_features(app)['technical'],profile=='research')
            self.assertEqual(interface_features(app)['play'],profile=='gamer')
            self.assertEqual(interface_features(app)['measurement'],profile=='research')
        self.assertEqual(validate_app_settings({'experience_profile':False,'quick_continue':True}),APP_DEFAULTS)

    def test_first_launch_asks_once_and_persists_choice_on_restart(self):
        menu=StartMenu(self.display,args_for(self.folder))
        # Choose Research with real events, then exit the main menu.
        with patch.object(self.display,'menu_events',side_effect=[
                [self.key(self.pg.K_RIGHT),self.key(self.pg.K_RETURN)],
                [self.key(self.pg.K_ESCAPE)]]):
            self.assertIsNone(menu.show())
        self.assertEqual(load_app_settings(self.prefs)['experience_profile'],'research')
        self.assertEqual(menu.mode,'adaptive')
        second=StartMenu(self.display,args_for(self.folder))
        with patch.object(ExperienceMenu,'show',side_effect=AssertionError('Asked twice')), \
             patch.object(self.display,'menu_events',return_value=[self.key(self.pg.K_ESCAPE)]):
            self.assertIsNone(second.show())
        self.assertEqual(list(self.folder.glob('*.json')),[self.prefs])

    def test_legacy_preferences_ask_once_without_changing_test_settings_or_runs(self):
        advanced=dict(DEFAULTS,font_size=40,viewing_distance_cm=65,monitor_width_cm=60,delay_mode='fixed',delay_ms=333)
        save_preferences(self.prefs,'Remember me',advanced,spacing=48)
        save_monitor_exposure(self.prefs,'screen-A','manual_ms',177)
        path=self.write_run(exposure_ms=177,advanced=advanced)
        before=path.read_bytes();settings=load_preferences(self.prefs);profiles=load_exposure_profiles(self.prefs)
        menu=StartMenu(self.display,args_for(self.folder))
        with patch.object(ExperienceMenu,'show',return_value='gamer'):
            self.assertTrue(menu.choose_experience())
        self.assertEqual(menu.mode,'wall_break')
        self.assertEqual(load_preferences(self.prefs),settings)
        self.assertEqual(load_exposure_profiles(self.prefs),profiles)
        self.assertEqual(path.read_bytes(),before)

    def test_cancelled_onboarding_remains_pending(self):
        menu=StartMenu(self.display,args_for(self.folder))
        with patch.object(self.display,'menu_events',return_value=[self.key(self.pg.K_ESCAPE)]):
            self.assertIsNone(menu.show())
        self.assertEqual(load_app_settings(self.prefs)['experience_profile'],'')
        second=StartMenu(self.display,args_for(self.folder))
        with patch.object(ExperienceMenu,'show',return_value='research') as shown:
            self.assertTrue(second.choose_experience())
        shown.assert_called_once()

    def test_starting_default_and_explicit_command_line_mode(self):
        for profile,mode in (('gamer','wall_break'),('research','adaptive')):
            self.save_profile(profile)
            menu=StartMenu(self.display,args_for(self.folder))
            self.assertEqual(menu.mode,mode)
            menu.mode='whole_screen';menu.activate_landing('new')
            self.assertEqual(menu.mode,mode)
            explicit=StartMenu(self.display,args_for(self.folder,sampling='whole_screen',sampling_explicit=True))
            explicit.activate_landing('new')
            self.assertEqual(explicit.mode,'whole_screen')
            returning=StartMenu(self.display,args_for(self.folder,sampling='whole_screen',sampling_explicit=True,_menu_used=True))
            self.assertEqual(returning.mode,mode)

    def test_quick_continue_visibility_and_no_saves(self):
        for profile in ('gamer','research'):
            for setting in ('auto','on','off'):
                with self.subTest(profile=profile,setting=setting):
                    app=self.save_profile(profile,quick_continue=setting)
                    expected=setting=='on' or setting=='auto' and profile=='gamer'
                    self.assertEqual(quick_continue_visible(app),expected)
                    empty=StartMenu(self.display,args_for(self.folder));empty.draw_landing()
                    self.assertNotIn('continue',empty.landing_buttons)
                    path=self.write_run()
                    try:
                        menu=StartMenu(self.display,args_for(self.folder));menu.draw_landing()
                        self.assertEqual('continue' in menu.landing_buttons,expected)
                        self.assertIn('previous',menu.landing_buttons)
                    finally:path.unlink()

    def test_latest_resume_skips_completed_invalid_and_failed_runs(self):
        older=self.write_run('older',100)
        newer=self.write_run('newer',200,sampling='adaptive',status='paused',trial_budget=12)
        self.write_run('complete',300,sampling='adaptive',status='complete',trial_budget=12)
        self.write_run('failed',400,status='practice_incomplete')
        malformed=self.folder/'invalid.json';malformed.write_text('{bad json',encoding='utf-8')
        self.assertEqual(latest_continuable_run(self.folder)[0],newer)
        newer.unlink()
        self.assertEqual(latest_continuable_run(self.folder)[0],older)

    def test_direct_resume_uses_exact_file_and_does_not_inject_new_defaults(self):
        self.save_profile('gamer')
        path=self.write_run(sampling='adaptive',exposure_ms=177,advanced=dict(DEFAULTS,font_size=48),status='paused')
        before=path.read_bytes()
        menu=StartMenu(self.display,args_for(self.folder));menu.screen='landing';menu.draw()
        self.assertEqual(menu.mode,'wall_break')
        menu.handle(self.pg.event.Event(self.pg.MOUSEBUTTONDOWN,button=1,pos=menu.landing_buttons['continue'].center))
        self.assertEqual(menu.result,dict(resume=path,extend=0,fill_gaps=None))
        self.assertEqual(path.read_bytes(),before)

    def test_resume_rechecks_displayed_file_without_switching_to_another(self):
        self.save_profile('gamer')
        older=self.write_run('older',100)
        newer=self.write_run('newer',200)
        menu=StartMenu(self.display,args_for(self.folder));menu.draw_landing()
        newer.unlink();menu.activate_landing('continue')
        self.assertIsNone(menu.result);self.assertIsNone(menu.continue_run)
        self.assertIn('no longer available',menu.landing_notice)
        self.assertTrue(older.exists())
        menu.draw_landing();self.assertNotIn('continue',menu.landing_buttons)

    def test_customize_apply_and_cancel_are_separate_from_saved_protocols(self):
        self.save_profile('gamer')
        path=self.write_run();before=path.read_bytes()
        menu=StartMenu(self.display,args_for(self.folder));menu.screen='landing'
        old_advanced=copy.deepcopy(menu.advanced)
        def changes(customize,apply):
            customize.cycle_experience()  # Gamer -> Research.
            customize.cycle_quick_continue()  # Auto -> On.
            return dict(DEFAULTS) if apply else None
        with patch.object(AdvancedMenu,'show',autospec=True,side_effect=lambda m:changes(m,False)):
            menu.open_advanced()
        self.assertEqual(menu.app_settings['experience_profile'],'gamer')
        self.assertEqual(load_app_settings(self.prefs)['quick_continue'],'auto')
        with patch.object(AdvancedMenu,'show',autospec=True,side_effect=lambda m:changes(m,True)):
            menu.open_advanced()
        menu.activate_landing('new')
        self.assertEqual(menu.mode,'adaptive')
        self.assertEqual(load_app_settings(self.prefs)['experience_profile'],'research')
        self.assertEqual(load_app_settings(self.prefs)['quick_continue'],'on')
        self.assertEqual(menu.advanced,old_advanced)
        self.assertEqual(path.read_bytes(),before)

    def test_controller_can_select_experience_and_continue_directly(self):
        chooser=ExperienceMenu(self.display);chooser.draw()
        def confirm(menu):
            for event in menu_events(self.display,menu,[self.key(self.pg.K_RETURN,input_source='controller',input_action='confirm')]):
                menu.handle(event)
        chooser._controller_focus=('buttons','research');confirm(chooser)
        self.assertEqual(chooser.selected,'research')
        chooser.draw();chooser._controller_focus=('buttons','continue');confirm(chooser)
        self.assertEqual(chooser.result,'research')
        self.save_profile('gamer');path=self.write_run()
        menu=StartMenu(self.display,args_for(self.folder));menu.screen='landing';menu.draw()
        menu._controller_focus=('landing_buttons','continue');confirm(menu)
        self.assertEqual(menu.result['resume'],path)

    def test_resume_runtime_ignores_opposite_experience_defaults(self):
        for profile,mode in (('gamer','adaptive'),('research','wall_break')):
            self.save_profile(profile,live_features='off')
            original=dict(session(),sampling=mode,exposure_ms=177,status='paused',timeout_ms=5000,
                advanced=dict(DEFAULTS,font_size=40),wall_difficulty='hard',wall_break_version=4,adaptive_version=9)
            path=self.write_run(profile,**original)
            class IntroExit(FakeDisplay):
                width,height=800,600
                def message(self,lines):raise ReturnToMenu
            args=args_for(self.folder,resume=path,windowed=True,no_menu=True,seed=8,repeats=3,grid=9)
            with patch('visual_game.Display',IntroExit),patch('start_menu.StartMenu.show',return_value=None),patch('builtins.print'):
                run(args)
            saved=load_session(path)
            for key in ('sampling','exposure_ms','advanced','wall_difficulty','trials','schedule'):
                self.assertEqual(saved[key],original[key],key)
            self.assertTrue(set(APP_DEFAULTS).isdisjoint(saved))


if __name__=='__main__':unittest.main()
