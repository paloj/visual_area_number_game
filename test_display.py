"""Exercise real Pygame rendering/input logic with SDL's headless driver."""
import os
import time
import unittest
from unittest.mock import patch
from types import SimpleNamespace


class DisplayTests(unittest.TestCase):
    def test_game_heatmap_shortcut_opens_combined_dashboard(self):
        from pause_menu import PauseMenu
        d=self.display;pg=d.pg
        menu=PauseMenu(d,dict(trials=[],schedule=[],trial_budget=480),'unused.json')
        with patch.object(menu,'open_analysis') as report,patch.object(pg.event,'get',return_value=[pg.event.Event(pg.KEYDOWN,key=pg.K_RETURN)]):
            self.assertEqual(menu.show(open_report=True),'resume')
        report.assert_called_once()

    def test_enter_continues_information_and_pause_screens(self):
        from pause_menu import PauseMenu
        d=self.display;pg=d.pg
        for key in (pg.K_SPACE,pg.K_RETURN,pg.K_KP_ENTER):
            with self.subTest(key=key),patch.object(d,'release_keys'),patch.object(d,'events',return_value=[pg.event.Event(pg.KEYDOWN,key=key)]):
                d.message(['Instructions','Continue when ready.'])
            menu=PauseMenu(d,dict(trials=[],schedule=[],trial_budget=480),'unused.json')
            menu.handle(pg.event.Event(pg.KEYDOWN,key=key))
            self.assertEqual(menu.action,'resume')

    def test_pause_has_one_results_entry_and_heatmap_shortcut_opens_it(self):
        from pause_menu import PauseMenu
        d=self.display;pg=d.pg
        menu=PauseMenu(d,dict(trials=[],schedule=[],trial_budget=480),'unused.json')
        menu.draw()
        self.assertEqual(set(menu.buttons),{'resume','analysis','debug','menu','quit'})
        with patch.object(menu,'open_analysis') as report:
            menu.handle(pg.event.Event(pg.KEYDOWN,key=getattr(pg,'K_'+d.key_bindings['heatmap'])))
            report.assert_called_once()
        self.assertIsNone(menu.action)

    def test_customize_reset_all_includes_keys_and_waits_for_apply(self):
        from advanced_settings import AdvancedMenu,DEFAULTS,DEFAULT_KEY_BINDINGS,validate_app_settings
        settings=dict(DEFAULTS,font_size=64,background_hex='#123456')
        keys=dict(DEFAULT_KEY_BINDINGS,pause='o')
        menu=AdvancedMenu(self.display,settings,keys,{'interface_preset':'research','show_intro':False})
        menu.draw()
        menu.handle(self.display.pg.event.Event(self.display.pg.MOUSEBUTTONDOWN,button=1,pos=menu.buttons['defaults'].center))
        self.assertEqual(menu.values,{k:str(v) for k,v in DEFAULTS.items()})
        self.assertEqual(menu.key_bindings,DEFAULT_KEY_BINDINGS)
        self.assertEqual(menu.app,validate_app_settings({}))
        self.assertIsNone(menu.result)
        self.assertEqual(settings['font_size'],64)
        self.assertEqual(keys['pause'],'o')
        menu.apply()
        self.assertEqual(menu.result,DEFAULTS)

    def test_intro_checkbox_persists_and_can_be_reenabled_in_customize(self):
        from tempfile import TemporaryDirectory
        from pathlib import Path
        from visual_game import show_intro
        from player_settings import load_app_settings, load_preferences, save_preferences
        from advanced_settings import DEFAULTS, AdvancedMenu
        pg=self.display.pg
        with TemporaryDirectory() as directory:
            path=Path(directory)/'player_settings.json'
            save_preferences(path,'Remember me',dict(DEFAULTS,font_size=48),spacing=48)
            self.display.app_settings=load_app_settings(path)
            self.display.intro_active=True
            click=pg.event.Event(pg.MOUSEBUTTONDOWN,button=1,pos=(self.display.px(25),self.display.height-self.display.px(45)))
            begin=pg.event.Event(pg.KEYDOWN,key=pg.K_SPACE)
            with patch.object(self.display,'release_keys'),patch.object(self.display,'events',side_effect=[[click],[begin]]):
                show_intro(self.display,['Instructions'],path)
            self.assertFalse(load_app_settings(path)['show_intro'])
            prefs=load_preferences(path)
            self.assertEqual((prefs['name'],prefs['font_size'],prefs['spacing']),('Remember me',48,48))
            # Both new and continued games use the same entry point after loading preferences.
            self.display.app_settings=load_app_settings(path)
            with patch.object(self.display,'message') as message:
                show_intro(self.display,['New game'],path)
                show_intro(self.display,['Continue game'],path)
                message.assert_not_called()
            menu=AdvancedMenu(self.display,DEFAULTS,app_settings=self.display.app_settings)
            menu.select_tab('Interface');menu.draw()
            menu.handle(pg.event.Event(pg.MOUSEBUTTONDOWN,button=1,pos=menu.buttons['show_intro'].center))
            self.assertTrue(menu.app['show_intro'])
            save_preferences(path,prefs['name'],prefs,app=menu.app)
            self.display.app_settings=load_app_settings(path)
            with patch.object(self.display,'message') as message:
                show_intro(self.display,['Instructions restored'],path)
                message.assert_called_once_with(['Instructions restored'])
            self.assertIsNone(self.display.intro_preferences_path)

    def test_timing_warning_offers_explicit_choices(self):
        from pause_menu import TimingWarningMenu
        from timing import persistent_deviation
        from test_timing_warning import trial
        pg=self.display.pg
        session=dict(trials=[trial(30)]*20,exposure_ms=170)
        session['pending_timing_warning']=persistent_deviation(session)
        menu=TimingWarningMenu(self.display,session,'unused.json')
        menu.draw()
        self.assertEqual(set(menu.buttons),{'resume','debug','menu'})
        with patch.object(menu,'open_debug') as adjust:
            menu.handle(pg.event.Event(pg.MOUSEBUTTONDOWN,button=1,pos=menu.buttons['debug'].center))
            adjust.assert_called_once()
        self.assertIsNone(menu.action)
        menu.handle(pg.event.Event(pg.KEYDOWN,key=pg.K_SPACE))
        self.assertEqual(menu.action,'resume')
        self.assertEqual(session['exposure_ms'],170)

    def test_release_waits_for_number_numpad_modifier_and_remapped_keys(self):
        pg=self.display.pg
        wrapper=type(pg.key.get_pressed())
        released=wrapper([False]*512)
        for key,scan in ((pg.K_1,30),(pg.K_KP1,89),(pg.K_KP0,98),(pg.K_KP9,97),
                         (pg.K_KP_ENTER,88),(pg.K_LSHIFT,225),(pg.K_RIGHT,79),(pg.K_z,29)):
            with self.subTest(key=pg.key.name(key)):
                values=[False]*512;values[scan]=True;held=wrapper(values)
                self.assertTrue(held[key])
                with patch.object(pg.key,'get_pressed',side_effect=[held,held,released]) as state, \
                     patch.object(self.display,'events',return_value=[]),patch.object(self.display,'clock') as clock:
                    self.display.release_keys()
                    self.assertEqual(state.call_count,3)
                    self.assertEqual(clock.tick.call_count,2)

    def test_menu_remembers_player_and_physical_settings(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from start_menu import StartMenu
        with TemporaryDirectory() as directory:
            args=SimpleNamespace(name='player',exposure_ms=200,questions=40,spacing=32,
                skip_practice=True,timeout=5,sampling='wall_break',preferences_path=Path(directory)/'player_settings.json')
            first=StartMenu(self.display,args)
            first.values['name']='Janne'
            first.advanced.update(viewing_distance_cm=65,monitor_width_cm=60,wall_crack_opacity=30)
            first.submit()
            reopened=StartMenu(self.display,args)
            self.assertEqual(reopened.values['name'],'Janne')
            self.assertEqual(reopened.advanced['viewing_distance_cm'],65)
            self.assertEqual(reopened.advanced['monitor_width_cm'],60)
            self.assertEqual(reopened.advanced['wall_crack_opacity'],30)

    def test_every_new_game_mode_defaults_to_auto_pacing(self):
        import json
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from start_menu import StartMenu,NEW_RUN_MODES
        with TemporaryDirectory() as directory:
            path=Path(directory)/'player_settings.json'
            path.write_text(json.dumps(dict(delay_mode='fixed',delay_ms=500)))
            for mode in NEW_RUN_MODES:
                args=SimpleNamespace(name='player',exposure_ms=200,questions=480,spacing=96,
                    skip_practice=True,timeout=5,sampling=mode,preferences_path=path)
                menu=StartMenu(self.display,args)
                self.assertEqual(menu.advanced['delay_mode'],'auto',mode)
                menu.submit()
                self.assertEqual(menu.result['advanced']['delay_mode'],'auto',mode)

    def test_fit_text_bounds_and_disabled_fixed_size(self):
        from advanced_settings import AdvancedMenu,DEFAULTS,validate
        from stimulus_preview import fitted_font
        from game_core import stimulus_sizes
        pg=self.display.pg
        settings=validate(dict(DEFAULTS,fit_text_to_square=True,operations='+-*/'))
        font,size=fitted_font(pg,settings,16)
        self.assertGreaterEqual(size,4)
        self.assertTrue(all(w<=12 and h<=12 for w,h in stimulus_sizes(font,settings)))
        _,large=fitted_font(pg,settings,128)
        self.assertGreater(large,size)
        _,limited=fitted_font(pg,{**settings,'fit_font_max':20},128)
        self.assertEqual(limited,20)
        _,minimum=fitted_font(pg,{**settings,'fit_font_min':32},16)
        self.assertEqual(minimum,32)  # The preview warns when the minimum prevents fitting.
        menu=AdvancedMenu(self.display,settings);menu.preview_spacing=16
        menu.select_tab('Text');menu.draw()
        original=menu.values['font_size'];menu.active='font_size'
        menu.handle(pg.event.Event(pg.KEYDOWN,key=pg.K_9,unicode='9'))
        self.assertEqual(menu.values['font_size'],original)
        menu.handle(pg.event.Event(pg.MOUSEBUTTONDOWN,button=1,pos=menu.buttons['fit_text'].center))
        self.assertEqual(menu.values['fit_text_to_square'],'False')
        with self.assertRaises(ValueError):validate(dict(fit_font_min=100,fit_font_max=20))

    def test_wall_debug_accepts_16_pixels_and_saves_fit_settings(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from pause_menu import PauseMenu
        from test_wall_break import session
        from game_core import load_session
        s=session()
        with TemporaryDirectory() as directory:
            path=Path(directory)/'wall.json'
            menu=PauseMenu(self.display,s,path)
            menu.apply_debug_pacing(dict(delay_mode='auto',delay_ms=500,wall_spacing='16',
                fit_text_to_square=True,fit_font_min='4',fit_font_max='512'))
            self.assertEqual(s['spacing'],16)
            self.assertTrue(s['advanced']['fit_text_to_square'])
            self.assertEqual(self.display.wall_text_spacing,16)
            self.assertEqual(load_session(path)['advanced'],s['advanced'])
            self.assertEqual(s['trials'],[])

    def test_crack_opacity_blends_and_validates(self):
        from wall_break import draw_cracks
        from advanced_settings import validate,DEFAULTS
        pg=self.display.pg
        base=pg.Surface((64,64));base.fill((24,37,49))
        original=pg.image.tobytes(base,'RGB');differences=[]
        for opacity in (0,35,100):
            surface=base.copy()
            draw_cracks(pg,surface,pg.Rect(0,0,64,64),4,(205,226,230),opacity)
            rendered=pg.image.tobytes(surface,'RGB')
            differences.append(sum(abs(a-b) for a,b in zip(original,rendered)))
            self.assertEqual(validate({'wall_crack_opacity':opacity})['wall_crack_opacity'],opacity)
        self.assertEqual(differences[0],0)
        self.assertTrue(0<differences[1]<differences[2])
        self.assertEqual(DEFAULTS['wall_crack_hex'],'#56616B')
        for invalid in (-1,101,'no'):
            with self.assertRaises(ValueError):validate({'wall_crack_opacity':invalid})

    def test_previous_runs_requires_run_action_then_start(self):
        from tempfile import TemporaryDirectory
        from pathlib import Path
        from previous_runs import PreviousRuns
        pg=self.display.pg
        with TemporaryDirectory() as directory:
            menu=PreviousRuns(self.display,directory)
            adaptive=dict(sampling='adaptive',status='paused',trial_budget=40,
                          trials=[dict(phase='measurement',kind='center')],schedule=[])
            wall=dict(sampling='wall_break',status='paused',grid=3,columns=3,rows=3,trials=[],schedule=[])
            menu.runs=[(Path(directory)/'adaptive.json',adaptive),(Path(directory)/'wall.json',wall)]
            def click(box):menu.handle(pg.event.Event(pg.MOUSEBUTTONDOWN,button=1,pos=box.center))
            menu.draw();self.assertEqual(menu.amount.height,0);self.assertFalse(menu.can_start())
            click(menu.actions['extend']);self.assertIsNone(menu.selected_action)
            click(menu.boxes[0]);menu.draw()
            self.assertTrue(menu.run_chosen);self.assertIsNone(menu.selected_action)
            self.assertFalse(menu.can_start());self.assertEqual(menu.amount.height,0)
            click(menu.actions['continue']);menu.draw()
            self.assertIsNone(menu.result);self.assertTrue(menu.can_start());self.assertEqual(menu.amount.height,0)
            click(menu.actions['extend']);menu.draw()
            self.assertIsNone(menu.result);self.assertGreater(menu.amount.height,0)
            menu.extra='3';self.assertFalse(menu.can_start())
            click(menu.start_box);self.assertIsNone(menu.result)
            menu.extra='40';self.assertTrue(menu.can_start())
            click(menu.boxes[1]);menu.draw()
            self.assertIsNone(menu.selected_action);self.assertEqual(menu.amount.height,0)
            click(menu.actions['fill']);self.assertIsNone(menu.selected_action)
            click(menu.actions['continue']);menu.draw();click(menu.start_box)
            self.assertEqual(menu.result,dict(resume=menu.runs[1][0],extend=0,fill_gaps=None))
            menu.result=None;menu.select_run(0);menu.choose_action('fill');menu.start_selected()
            self.assertEqual(menu.result['questions'],40)
            self.assertEqual(menu.result['fill_gaps'],menu.runs[0][0])

    def test_pause_debug_pacing_preserves_trials_and_records_changes(self):
        import copy,json
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from pause_menu import PauseMenu
        from advanced_settings import DEFAULTS,AdvancedMenu
        from results_analysis import compatibility
        with TemporaryDirectory() as directory:
            path=Path(directory)/'run.json'
            session=dict(advanced=DEFAULTS.copy(),exposure_ms=170,fixation_ms=500,
                         trials=[dict(phase='measurement',kind='center',correct=True)],schedule=[],trial_budget=40)
            original=copy.deepcopy(session)
            menu=PauseMenu(self.display,session,path)
            self.assertIn('debug',dict(menu.menu_items()))
            with patch.object(AdvancedMenu,'show',return_value=None):menu.open_debug()
            self.assertEqual(session,original);self.assertFalse(path.exists())
            with patch.object(AdvancedMenu,'show',return_value=dict(DEFAULTS,delay_mode='auto',delay_ms=300)):
                menu.open_debug()
            self.assertEqual(session['trials'],original['trials'])
            self.assertEqual(session['exposure_ms'],170)
            self.assertEqual(self.display.advanced['delay_mode'],'auto')
            saved=json.loads(path.read_text())
            self.assertEqual(saved['timing_changes'][0]['after_measured_answers'],1)
            self.assertEqual(saved['timing_changes'][0]['before'],dict(delay_mode='auto',delay_ms=500))
            self.assertIsNone(saved['fixation_ms'])
            self.assertNotEqual(compatibility(saved),compatibility({**saved,'timing_changes':[]}))
            before=copy.deepcopy(session)
            with patch('pause_menu.save_session',side_effect=OSError('disk error')):
                with self.assertRaises(OSError):menu.apply_debug_pacing(dict(delay_mode='fixed',delay_ms=100))
            self.assertEqual(session,before)
            self.assertEqual(self.display.advanced['delay_mode'],'auto')
            menu.apply_debug_pacing(dict(delay_mode='fixed',delay_ms=500))
            self.assertEqual(len(session['timing_changes']),2)
            self.assertEqual(session['fixation_ms'],500)
            self.assertNotEqual(compatibility(session),compatibility(original))
            self.assertFalse((Path(directory)/'player_settings.json').exists())

    def test_wall_debug_keeps_invalid_values_visible(self):
        from tempfile import TemporaryDirectory
        from pathlib import Path
        from pause_menu import PauseMenu
        from advanced_settings import AdvancedMenu
        from test_wall_break import session
        s=session();seen=[]
        def show(menu):
            menu.draw();seen.append(menu.error)
            self.assertIn('wall_explode_radius',menu.boxes)
            if len(seen)==1:
                return dict(delay_mode='auto',delay_ms=500,wall_spacing='15')
            if len(seen)==2:
                self.assertIn('pixels for this screen and font',menu.error)
                return dict(delay_mode='auto',delay_ms=500,wall_spacing='9999')
            self.assertIn('pixels for this screen and font',menu.error)
            return None
        with TemporaryDirectory() as directory:
            with patch.object(AdvancedMenu,'show',autospec=True,side_effect=show):
                PauseMenu(self.display,s,Path(directory)/'run.json').open_debug()
        self.assertEqual(len(seen),3)
        self.assertFalse(s.get('wall_grid_changes'))

    def test_wall_debug_resize_retargets_the_paused_question(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from advanced_settings import AdvancedMenu
        from game_core import PauseGame
        from pause_menu import PauseMenu
        from test_wall_break import session
        from wall_break import next_pair,board_state
        s=session();pair=next_pair(s);s['schedule'].extend(pair)
        s['trials'].append(dict(pair[0],phase='measurement',correct=True,response_ms=500))
        target=s['schedule'][1]
        with TemporaryDirectory() as directory:
            menu=PauseMenu(self.display,s,Path(directory)/'run.json')
            def debug(advanced):
                advanced.draw()
                self.assertIn('wall_spacing',advanced.boxes)
                self.assertEqual(advanced.values['wall_spacing'],str(s['spacing']))
                return dict(delay_mode='auto',delay_ms=500,wall_spacing='72')
            self.display.wall_cache=('old',None)
            self.display.on_pause=lambda _:menu.open_debug()
            def trial(current,*args):
                self.assertIs(current,target)
                self.assertIn(current['cell'],board_state(s)[1])
                self.assertEqual(s['spacing'],72)
                return dict(current)
            calls=[]
            def paused_trial(*args):
                calls.append(1)
                if len(calls)==1:raise PauseGame(False)
                return trial(*args)
            with patch.object(AdvancedMenu,'show',autospec=True,side_effect=debug), \
                 patch.object(self.display,'_trial',side_effect=paused_trial) as attempt:
                row=self.display.trial(target,250,5000,'measurement',2)
            self.assertEqual(row['cell'],s['schedule'][1]['cell'])
            self.assertEqual(attempt.call_count,2)
            self.assertIsNone(self.display.wall_cache)

    def test_question_delay_modes_persist_and_change_trial_pacing(self):
        from tempfile import TemporaryDirectory
        from pathlib import Path
        from advanced_settings import validate,DEFAULTS,AdvancedMenu,question_delay_ms
        from player_settings import save_preferences,load_preferences
        from results_analysis import compatibility
        self.assertEqual(question_delay_ms({},170),340)
        for exposure in (150,170,250):
            self.assertEqual(question_delay_ms(dict(delay_mode='auto'),exposure),2*exposure)
        for bad in (-1,5001,'invalid'):
            with self.assertRaises(ValueError):validate(dict(delay_ms=bad))
        with self.assertRaises(ValueError):validate(dict(delay_mode='random'))
        self.assertEqual(compatibility({}),compatibility(dict(advanced=dict(delay_mode='auto',delay_ms=500))))
        self.assertNotEqual(compatibility({}),compatibility(dict(advanced=dict(delay_mode='fixed'))))
        self.assertNotEqual(compatibility({}),compatibility(dict(advanced=dict(delay_mode='fixed',delay_ms=300))))
        menu=AdvancedMenu(self.display,DEFAULTS);menu.select_tab('Pacing');menu.draw()
        pg=self.display.pg
        menu.handle(pg.event.Event(pg.MOUSEBUTTONDOWN,button=1,pos=menu.buttons['delay_mode'].center))
        menu.apply();self.assertEqual(menu.result['delay_mode'],'fixed')
        with TemporaryDirectory() as directory:
            path=Path(directory)/'settings.json'
            save_preferences(path,'Test',menu.result)
            self.assertEqual(load_preferences(path)['delay_mode'],'fixed')
        for mode,exposure,delay in [('fixed',80,40),('auto',80,160)]:
            self.display.configure(dict(DEFAULTS,delay_mode=mode,delay_ms=40))
            flips=[];flip=pg.display.flip
            def capture():
                flip();flips.append(time.perf_counter())
            with patch.object(pg.display,'flip',capture):
                row=self.run_trial([pg.K_5],exposure=exposure)
            self.assertEqual(row['pre_question_delay_ms'],delay)
            self.assertEqual(row['delay_mode'],mode)
            self.assertGreaterEqual((flips[1]-flips[0])*1000,delay)
            self.assertTrue(row['correct'])

    def test_auto_pause_accepts_zero_and_defaults_to_48(self):
        from advanced_settings import validate,DEFAULTS
        self.assertEqual(DEFAULTS['auto_pause_every'],48)
        self.assertEqual(validate({'auto_pause_every':'0'})['auto_pause_every'],0)
        for invalid in (-1,501,'often'):
            with self.assertRaises(ValueError):validate({'auto_pause_every':invalid})

    def test_fine_calibration_menu_optional_choice_and_escape(self):
        from calibration_ui import FineCalibrationMenu
        from game_core import ReturnToMenu
        pg=self.display.pg
        menu=FineCalibrationMenu(self.display,200,190,dict(frame_ms=5))
        menu.draw()
        menu.handle(pg.event.Event(pg.KEYDOWN,key=pg.K_RIGHT))
        menu.handle(pg.event.Event(pg.KEYDOWN,key=pg.K_RETURN))
        self.assertTrue(menu.result)
        unavailable=FineCalibrationMenu(self.display,200,None,{})
        unavailable.draw()
        unavailable.handle(pg.event.Event(pg.KEYDOWN,key=pg.K_RIGHT))
        unavailable.handle(pg.event.Event(pg.KEYDOWN,key=pg.K_RETURN))
        self.assertFalse(unavailable.result)
        self.display.calibration_active=True
        pg.event.post(pg.event.Event(pg.KEYDOWN,key=pg.K_ESCAPE))
        with self.assertRaises(ReturnToMenu):FineCalibrationMenu(self.display,200,190,dict(frame_ms=5)).show()

    def test_exposure_choice_menu_returns_selected_whole_frame_value(self):
        from calibration_ui import ExposureChoiceMenu
        from timing import exposure_alternatives
        timing=dict(sync_verified=True,frame_ms=1000/120,refresh_hz=120)
        pg=self.display.pg
        pg.event.clear()
        pg.event.post(pg.event.Event(pg.KEYDOWN,key=pg.K_DOWN))
        pg.event.post(pg.event.Event(pg.KEYDOWN,key=pg.K_RETURN))
        chosen=ExposureChoiceMenu(self.display,195,exposure_alternatives(195,timing),timing).show()
        self.assertAlmostEqual(chosen,24*1000/120)

    @classmethod
    def setUpClass(cls):
        os.environ['SDL_VIDEODRIVER'] = 'dummy'
        os.environ['SDL_AUDIODRIVER'] = 'dummy'
        from visual_game import Display
        cls.Display = Display

    def setUp(self):
        self.display = self.Display(windowed=True)

    def tearDown(self):
        self.display.close()

    def run_trial(self, keys, exposure=200, timeout=400, target=None):
        display = self.display
        original_flip = display.pg.display.flip
        original_events = display.events
        flips = []
        emitted = False

        def flip():
            original_flip()
            flips.append(time.perf_counter())

        def events():
            nonlocal emitted
            result = original_events()
            if len(flips) >= 2 and time.perf_counter()-flips[1] >= .04 and not emitted:
                emitted = True
                result += [display.pg.event.Event(display.pg.KEYDOWN, key=k) for k in keys]
            return result

        target = target or dict(kind='peripheral', cell=0, x=80, y=80, a=2, b=3)
        with patch.object(display.pg.display, 'flip', flip), patch.object(display, 'events', events):
            result = display.trial(target, exposure, timeout, 'measurement', 1)
        return result

    def test_trials_use_and_record_fitted_wall_font(self):
        from advanced_settings import DEFAULTS
        self.display.configure(dict(DEFAULTS,fit_text_to_square=True,operations='+-*/'))
        self.display.wall_text_spacing=16
        row=self.run_trial([self.display.pg.K_5])
        self.assertLess(row['rendered_font_size'],16)
        font=self.display._fitted_font
        second=self.run_trial([self.display.pg.K_5],target=dict(kind='peripheral',cell=1,x=96,y=80,a=45,b=9,operation='/'))
        self.assertEqual(second['rendered_font_size'],row['rendered_font_size'])
        self.assertIs(self.display._fitted_font,font)
        self.display.configure(DEFAULTS)
        fixed=self.run_trial([self.display.pg.K_5])
        self.assertEqual(fixed['rendered_font_size'],32)

    def test_first_answer_and_fixed_exposure(self):
        self.display.advanced['timing_check'] = 'strict'
        row = self.run_trial([self.display.pg.K_5, self.display.pg.K_3])
        self.assertTrue(row['correct'])
        self.assertEqual(row['response'], 5)
        self.assertLess(row['response_ms'], 200)
        self.assertGreaterEqual(row['actual_exposure_ms'], 200)
        self.assertEqual((row['x'], row['y']), (80, 80))
        self.assertFalse(row['timing_reliable'])
        self.assertIn('refresh_sync_unverified',row['timing_flags'])

    def test_wall_feedback_starts_on_early_answer_without_shortening_exposure(self):
        from wall_break import board_layout
        from advanced_settings import rgb
        d=self.display;pg=d.pg
        d.wall_session=dict(sampling='wall_break',grid=9,trials=[],schedule=[],
                            **board_layout(d.width,d.height,40,24,56))
        target=dict(kind='peripheral',cell=d.wall_session['rows']//2*d.wall_session['columns']+d.wall_session['columns']//2+1,
                    x=d.width//2+56,y=d.height//2,a=2,b=3)
        text=d.font.render('2+3',True,rgb(d.advanced['text_hex']))
        pixel=next((x,y) for y in range(text.get_height()) for x in range(text.get_width())
                   if text.get_at((x,y)).a==255)
        rect=text.get_rect(center=(target['x'],target['y']))
        position=(rect.x+pixel[0],rect.y+pixel[1])
        first_feedback=[];feedback_frames=[];flips=[];draw=d.draw_wall_feedback;flip=pg.display.flip
        def capture_draw(*args,**kwargs):
            if not first_feedback:first_feedback.append(time.perf_counter())
            draw(*args,**kwargs)
        def capture_flip():
            flips.append(time.perf_counter())
            if first_feedback:feedback_frames.append((flips[-1],d.screen.get_at(position)))
            flip()
        with patch.object(d,'draw_wall_feedback',capture_draw),patch.object(pg.display,'flip',capture_flip):
            row=self.run_trial([pg.K_5],exposure=300,target=target)
        self.assertTrue(row['correct'])
        self.assertLess(row['response_ms'],100)
        self.assertGreaterEqual(row['actual_exposure_ms'],300)
        self.assertLess(first_feedback[0]-(flips[1]+row['response_ms']/1000),.12)
        self.assertTrue(any(color[:3]==rgb(d.advanced['text_hex'])
                            for _,color in feedback_frames))

    def test_wall_animation_preserves_software_exposure_deadline(self):
        from wall_break import board_layout
        d=self.display;pg=d.pg;now=[0.0];sent=[False];feedback=[]
        d.timing=dict(sync_verified=False)
        d.advanced.update(delay_mode='fixed',delay_ms=0)
        d.wall_session=dict(sampling='wall_break',grid=9,trials=[],schedule=[],
                            **board_layout(d.width,d.height,40,24,56))
        target=dict(kind='peripheral',cell=d.wall_session['rows']//2*d.wall_session['columns']+d.wall_session['columns']//2+1,
                    x=d.width//2+56,y=d.height//2,a=2,b=3)
        class Clock:
            def tick(self,hz):now[0]+=1/hz
        d.clock=Clock()
        def events():
            if now[0]>=.020 and not sent[0]:
                sent[0]=True
                return [pg.event.Event(pg.KEYDOWN,key=pg.K_5)]
            return []
        draw=d.draw_wall_feedback
        def animate(*args,**kwargs):feedback.append(now[0]);draw(*args,**kwargs)
        with patch('visual_game.time.perf_counter',side_effect=lambda:now[0]), \
             patch.object(pg.display,'flip'),patch.object(d,'release_keys'), \
             patch.object(d,'events',side_effect=events),patch.object(d,'draw_wall_feedback',side_effect=animate):
            row=d.trial(target,173,1000,'measurement',1)
        self.assertTrue(row['correct'])
        self.assertGreaterEqual(row['actual_exposure_ms'],173)
        self.assertLessEqual(row['actual_exposure_ms'],174)
        self.assertLess(feedback[0],.022)
        self.assertGreater(now[0],.19)  # Animation continues after the question disappears.

    def test_wall_partial_hit_shows_cracks_during_early_feedback(self):
        from wall_break import board_layout,draw_cracks
        d=self.display;pg=d.pg
        d.wall_session=dict(sampling='wall_break',grid=9,trials=[],schedule=[],
                            wall_rules=dict(hits_to_break=2,revival_misses=3),
                            **board_layout(d.width,d.height,40,24,56))
        target=dict(kind='peripheral',cell=d.wall_session['rows']//2*d.wall_session['columns']+d.wall_session['columns']//2+1,
                    x=d.width//2+56,y=d.height//2,a=2,b=3)
        with patch('wall_break.draw_cracks',wraps=draw_cracks) as cracks:
            row=self.run_trial([pg.K_5],exposure=300,target=target)
        self.assertTrue(row['correct'])
        self.assertGreater(cracks.call_count,0)
        self.assertEqual(cracks.call_args.args[3],1)

    def test_frame_counted_wall_feedback_keeps_exposure_frames(self):
        from wall_break import board_layout
        d=self.display;pg=d.pg
        d.wall_session=dict(sampling='wall_break',grid=9,trials=[],schedule=[],
                            **board_layout(d.width,d.height,40,24,56))
        target=dict(kind='peripheral',cell=d.wall_session['rows']//2*d.wall_session['columns']+d.wall_session['columns']//2+1,
                    x=d.width//2+56,y=d.height//2,a=2,b=3)
        d.timing=dict(sync_verified=True,frame_ms=10)
        flip=pg.display.flip
        def frame():
            time.sleep(.01)
            flip()
        with patch.object(pg.display,'flip',frame):
            row=self.run_trial([pg.K_5],exposure=80,target=target)
        self.assertTrue(row['correct'])
        self.assertLess(row['response_ms'],80)
        self.assertEqual(row['exposure_frames'],8)
        self.assertEqual(len(row['present_intervals_ms']),8)
        self.assertGreaterEqual(row['actual_exposure_ms'],80)

    def test_wrong_wall_answers_show_feedback_during_exposure(self):
        from wall_break import board_layout
        d=self.display;pg=d.pg
        s=dict(sampling='wall_break',grid=9,trials=[],schedule=[],wall_break_version=4,
               **board_layout(d.width,d.height,40,24,56))
        d.wall_session=s
        cell=s['rows']//2*s['columns']+s['columns']//2+1
        target=dict(kind='peripheral',cell=cell,x=d.width//2+56,y=d.height//2,a=2,b=3)
        with patch.object(d,'draw_wall_feedback',wraps=d.draw_wall_feedback) as draw:
            row=self.run_trial([pg.K_4],exposure=300,target=target)
        self.assertFalse(row['correct'])
        self.assertGreater(draw.call_count,0)
        self.assertNotIn('wall_undo_cell',draw.call_args.args[0])
        s['trials'].append(dict(target,phase='measurement',correct=True))
        center=dict(kind='center',cell=cell-1,x=d.width//2,y=d.height//2,a=2,b=3)
        with patch.object(d,'draw_wall_feedback',wraps=d.draw_wall_feedback) as draw:
            row=self.run_trial([pg.K_4],exposure=300,target=center)
        self.assertFalse(row['correct'])
        self.assertEqual(draw.call_args.args[0]['wall_undo_cell'],cell)

    def test_unknown_key_times_out(self):
        row = self.run_trial([self.display.pg.K_j])
        self.assertEqual(row['outcome'], 'timeout')
        self.assertFalse(row['correct'])
        self.assertEqual(row['response_ms'], 400)

    def test_unsure_and_numpad(self):
        row = self.run_trial([self.display.pg.K_SPACE])
        self.assertEqual(row['outcome'], 'unsure')
        self.assertFalse(row['correct'])
        row = self.run_trial([self.display.pg.K_KP5])
        self.assertTrue(row['correct'])

    def test_z_plus_z_accepts_numpad_zero(self):
        target=dict(kind='center',cell=0,x=640,y=450,a=0,b=0,zero_symbol='Z')
        row=self.run_trial([self.display.pg.K_KP0],target=target)
        self.assertEqual(row['question_text'],'Z+Z')
        self.assertEqual(row['response'],0)
        self.assertTrue(row['correct'])

    def test_escape_pauses_trial(self):
        from game_core import PauseGame
        self.display.pg.event.post(self.display.pg.event.Event(
            self.display.pg.KEYDOWN, key=self.display.pg.K_ESCAPE))
        with self.assertRaises(PauseGame):
            self.display.release_keys()

    def test_q_does_not_exit_game_but_pause_menu_can_exit(self):
        from pause_menu import PauseMenu
        d=self.display;pg=d.pg
        for calibration,intro in ((False,False),(True,False),(False,True)):
            d.calibration_active=calibration;d.intro_active=intro
            pg.event.clear();pg.event.post(pg.event.Event(pg.KEYDOWN,key=pg.K_q))
            d.events()
        menu=PauseMenu(d,dict(trials=[],schedule=[],trial_budget=40),'unused.json')
        menu.handle(pg.event.Event(pg.KEYDOWN,key=pg.K_q))
        self.assertEqual(menu.action,'quit')

    def test_window_close_opens_pause_and_timing_check_cannot_quit(self):
        from game_core import PauseGame,ReturnToMenu
        d=self.display;pg=d.pg
        pg.event.clear();pg.event.post(pg.event.Event(pg.QUIT))
        with self.assertRaises(PauseGame):d.events()
        metadata=dict(refresh_hz=60,renderer_vsync=False)
        with patch('visual_game.display_metadata',return_value=metadata):
            pg.event.post(pg.event.Event(pg.KEYDOWN,key=pg.K_q))
            d.check_timing()
            for event in (pg.event.Event(pg.QUIT),pg.event.Event(pg.KEYDOWN,key=pg.K_ESCAPE)):
                pg.event.post(event)
                with self.assertRaises(ReturnToMenu):d.check_timing()

    def test_escape_during_calibration_returns_to_menu_including_pause(self):
        from game_core import ReturnToMenu,PauseGame
        from pause_menu import PauseMenu
        d=self.display;pg=d.pg;d.calibration_active=True
        pg.event.clear();pg.event.post(pg.event.Event(pg.KEYDOWN,key=pg.K_ESCAPE))
        with self.assertRaises(ReturnToMenu):d.release_keys()
        menu=PauseMenu(d,dict(trials=[],schedule=[],trial_budget=40),'unused.json')
        menu.draw();menu.handle(pg.event.Event(pg.KEYDOWN,key=pg.K_ESCAPE))
        self.assertEqual(menu.action,'resume')
        d.calibration_active=False
        pg.event.post(pg.event.Event(pg.KEYDOWN,key=pg.K_ESCAPE))
        with self.assertRaises(PauseGame) as caught:d.events()
        self.assertNotIsInstance(caught.exception,ReturnToMenu)

    def test_escape_on_intro_returns_to_menu_without_calibration(self):
        from game_core import ReturnToMenu
        from pause_menu import PauseMenu
        d=self.display;pg=d.pg;d.intro_active=True
        pg.event.clear();pg.event.post(pg.event.Event(pg.KEYDOWN,key=pg.K_ESCAPE))
        with self.assertRaises(ReturnToMenu):d.events()
        menu=PauseMenu(d,dict(trials=[],schedule=[],trial_budget=40),'unused.json')
        menu.draw();menu.handle(pg.event.Event(pg.KEYDOWN,key=pg.K_ESCAPE))
        self.assertEqual(menu.action,'resume')

    def test_pause_keys_and_focus_loss(self):
        from game_core import PauseGame
        pg = self.display.pg
        for event, opens in ((pg.event.Event(pg.KEYDOWN,key=pg.K_p),False),
                             (pg.event.Event(pg.KEYDOWN,key=pg.K_h),True),
                             (pg.event.Event(pg.WINDOWFOCUSLOST),False)):
            pg.event.clear()
            pg.event.post(event)
            with self.assertRaises(PauseGame) as caught:
                self.display.events()
            self.assertEqual(caught.exception.open_report,opens)

    def test_pause_retries_same_trial_with_fresh_timing(self):
        from game_core import PauseGame
        target = dict(kind='peripheral',cell=0,x=80,y=80,a=2,b=3)
        response = dict(response_ms=123,correct=True)
        with patch.object(self.display,'_trial',side_effect=[PauseGame(True),response]) as trial:
            with patch.object(self.display,'on_pause') as paused:
                result = self.display.trial(target,150,5000,'measurement',7)
        self.assertEqual(result,response)
        self.assertEqual(trial.call_count,2)
        self.assertEqual(trial.call_args_list[0],trial.call_args_list[1])
        paused.assert_called_once_with(True)

    def pause_after_onset(self,kind):
        from game_core import PauseGame
        d=self.display;original_flip=d.pg.display.flip;original_events=d.events
        flips=[];raised=[]
        def flip():
            original_flip();flips.append(time.perf_counter())
        def events():
            result=original_events()
            if len(flips)>=2 and time.perf_counter()-flips[1]>=.04 and not raised:
                raised.append(1);raise PauseGame(True)
            return result
        target=dict(kind=kind,cell=0,x=80,y=80,a=2,b=3)
        with patch.object(d,'events',events),patch.object(d.pg.display,'flip',flip),patch.object(d,'on_pause') as paused:
            return d.trial(target,300,2000,'measurement',1),paused
    def test_peripheral_pause_after_onset_is_recorded_as_miss(self):
        row,paused=self.pause_after_onset('peripheral')
        d=self.display
        self.assertEqual(row['outcome'],'paused')
        self.assertFalse(row['correct'])
        paused.assert_not_called()
        with patch.object(d,'on_pause') as later:
            d.flush_deferred_pause()
        later.assert_called_once_with(True)
        self.assertIsNone(d.deferred_pause)

    def test_peripheral_pause_before_onset_restarts_question(self):
        from game_core import PauseGame
        target=dict(kind='peripheral',cell=0,x=80,y=80,a=2,b=3)
        row=dict(outcome='answer',correct=True)
        with patch.object(self.display,'_trial',side_effect=[PauseGame(False),row]):
            with patch.object(self.display,'on_pause') as paused:
                self.assertEqual(self.display.trial(target,150,5000,'measurement',1),row)
        paused.assert_called_once_with(False)

    def test_remapped_answer_and_pause_keys(self):
        from game_core import PauseGame
        from advanced_settings import DEFAULT_KEY_BINDINGS
        pg = self.display.pg
        self.display.key_bindings = {**DEFAULT_KEY_BINDINGS,'answer_1':'j','pause':'o','heatmap':'k'}
        row = self.run_trial([pg.K_j])
        self.assertEqual(row['response'], 1)
        self.assertEqual(self.run_trial([pg.K_z])['outcome'], 'timeout')
        self.assertEqual(self.run_trial([pg.K_KP5])['response'], 5)
        for key, opens in ((pg.K_o, False), (pg.K_k, True)):
            pg.event.clear()
            pg.event.post(pg.event.Event(pg.KEYDOWN, key=key))
            with self.assertRaises(PauseGame) as caught:
                self.display.events()
            self.assertEqual(caught.exception.open_report, opens)
        pg.event.clear()
        pg.event.post(pg.event.Event(pg.KEYDOWN, key=pg.K_p))
        self.display.events()

    def test_key_mapping_menu_rejects_conflicts_and_reserved_keys(self):
        from advanced_settings import KeyMappingMenu, DEFAULT_KEY_BINDINGS
        pg = self.display.pg
        menu = KeyMappingMenu(self.display, DEFAULT_KEY_BINDINGS)
        menu.handle(pg.event.Event(pg.KEYDOWN, key=pg.K_x))
        self.assertEqual(menu.bindings['answer_1'], 'z')
        self.assertIn('already used', menu.error)
        menu.selected = 'pause'
        menu.handle(pg.event.Event(pg.KEYDOWN, key=pg.K_m))
        self.assertEqual(menu.bindings['pause'], 'p')
        self.assertIn('reserved', menu.error)
        menu.handle(pg.event.Event(pg.KEYDOWN, key=pg.K_j))
        menu.apply()
        self.assertEqual(menu.result['pause'], 'j')

    def test_pause_menu_report_keeps_paused_and_buttons_work(self):
        from pause_menu import PauseMenu
        pg = self.display.pg
        menu = PauseMenu(self.display,dict(trials=[],schedule=[],trial_budget=480),'unused.json')
        menu.draw()
        with patch.object(menu,'open_analysis') as generate:
            menu.handle(pg.event.Event(pg.MOUSEBUTTONDOWN,button=1,pos=menu.buttons['analysis'].center))
            generate.assert_called_once()
            self.assertIsNone(menu.action)
            menu.handle(pg.event.Event(pg.WINDOWFOCUSLOST))
            self.assertIsNone(menu.action)
            menu.handle(pg.event.Event(pg.MOUSEBUTTONDOWN,button=1,pos=menu.buttons['resume'].center))
            self.assertEqual(menu.action,'resume')

    def test_pause_analysis_saves_current_run_and_stays_paused(self):
        from pathlib import Path
        from pause_menu import PauseMenu
        pg=self.display.pg
        path=Path('saves/current.json')
        session=dict(trials=[],schedule=[],trial_budget=480)
        menu=PauseMenu(self.display,session,path)
        menu.draw()
        with patch('pause_menu.save_session') as save, \
             patch('pause_menu.write_dashboard',return_value=Path('saves/results_analysis.html')) as report, \
             patch('pause_menu.webbrowser.open',return_value=True) as browser, \
             patch.object(pg.display,'iconify'):
            menu.handle(pg.event.Event(pg.MOUSEBUTTONDOWN,button=1,pos=menu.buttons['analysis'].center))
            save.assert_called_once_with(path,session)
            report.assert_called_once_with(path.parent,selected_run=path)
            browser.assert_called_once()
            self.assertIsNone(menu.action)
            menu.handle(pg.event.Event(pg.WINDOWFOCUSLOST))
            self.assertIsNone(menu.action)

    def test_pause_menu_return_button_and_shortcut(self):
        from pause_menu import PauseMenu
        pg=self.display.pg
        for shortcut in (False,True):
            menu=PauseMenu(self.display,dict(trials=[],schedule=[],trial_budget=480),'unused.json')
            menu.draw()
            event=(pg.event.Event(pg.KEYDOWN,key=pg.K_m) if shortcut else
                   pg.event.Event(pg.MOUSEBUTTONDOWN,button=1,pos=menu.buttons['menu'].center))
            menu.handle(event)
            self.assertEqual(menu.action,'menu')

    def test_menu_mouse_toggle_and_keyboard_entry(self):
        from start_menu import StartMenu
        pg = self.display.pg
        args = SimpleNamespace(name='player',exposure_ms=None,questions=480,spacing=32,
                               skip_practice=False,timeout=5,sampling='adaptive')
        menu = StartMenu(self.display,args)
        menu.draw()
        self.assertTrue(menu.skip_practice)
        menu.handle(pg.event.Event(pg.MOUSEBUTTONDOWN,button=1,pos=menu.boxes['exposure'].center))
        for digit in '500':
            menu.handle(pg.event.Event(pg.KEYDOWN,key=getattr(pg,'K_'+digit),unicode=digit))
        menu.handle(pg.event.Event(pg.MOUSEBUTTONDOWN,button=1,pos=menu.start.center))
        self.assertEqual(menu.result['exposure_ms'],500)
        self.assertTrue(menu.result['skip_practice'])
        self.assertEqual(menu.result['questions'],480)

    def test_exposure_defaults_and_manual_value_are_per_monitor(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from start_menu import StartMenu
        from player_settings import load_exposure_profiles
        pg=self.display.pg
        with TemporaryDirectory() as directory:
            path=Path(directory)/'player_settings.json'
            args=SimpleNamespace(name='player',exposure_ms=None,questions=40,spacing=32,
                                 skip_practice=False,timeout=5,sampling='adaptive',preferences_path=path)
            self.display.timing=dict(sync_verified=True,frame_ms=1000/120,monitor_id='monitor-A')
            menu=StartMenu(self.display,args);menu.draw()
            self.assertTrue(menu.skip_practice)
            self.assertAlmostEqual(float(menu.values['exposure']),1000/120*22,places=4)
            menu.values['exposure']='225.75';menu.submit()
            self.assertEqual(load_exposure_profiles(path)['monitor-A']['manual_ms'],225.75)
            other=StartMenu(self.display,args)
            other.set_display_timing(dict(sync_verified=True,frame_ms=1000/60,monitor_id='monitor-B'))
            self.assertAlmostEqual(float(other.values['exposure']),1000/60*11,places=4)
            reopened=StartMenu(self.display,args);reopened.advanced_open=True;reopened.draw()
            self.assertEqual(reopened.values['exposure'],'225.75')
            reopened.handle(pg.event.Event(pg.MOUSEBUTTONDOWN,button=1,pos=reopened.reset_exposure.center))
            self.assertAlmostEqual(float(reopened.values['exposure']),1000/120*22,places=4)
            reopened.submit()
            self.assertNotIn('manual_ms',load_exposure_profiles(path).get('monitor-A',{}))
            unknown=StartMenu(self.display,args)
            unknown.set_display_timing(dict(sync_verified=False,frame_ms=None,monitor_id=None))
            unknown.values['exposure']='230';unknown.submit()
            self.assertNotIn(None,load_exposure_profiles(path))

    def test_exposure_default_uses_nearest_frame_or_software_fallback(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from start_menu import StartMenu
        from player_settings import save_monitor_exposure
        with TemporaryDirectory() as directory:
            path=Path(directory)/'player_settings.json'
            args=SimpleNamespace(name='player',exposure_ms=None,questions=40,spacing=32,
                                 skip_practice=False,timeout=5,sampling='adaptive',preferences_path=path)
            menu=StartMenu(self.display,args)
            for rate,frames in ((60,11),(100,18),(120,22),(144,26)):
                with self.subTest(rate=rate):
                    menu.set_display_timing(dict(sync_verified=True,frame_ms=1000/rate,monitor_id='A'))
                    self.assertAlmostEqual(float(menu.values['exposure']),frames*1000/rate,places=4)
            menu.set_display_timing(dict(sync_verified=False,frame_ms=1000/120,monitor_id=None))
            self.assertEqual(float(menu.values['exposure']),180)
            save_monitor_exposure(path,'A','calibrated_ms',210)
            save_monitor_exposure(path,'A','manual_ms',250)
            menu.set_display_timing(dict(sync_verified=True,frame_ms=10,monitor_id='A'))
            self.assertEqual(float(menu.values['exposure']),250)
            menu.advanced_open=True;menu.draw()
            menu.handle(self.display.pg.event.Event(self.display.pg.MOUSEBUTTONDOWN,button=1,
                                                    pos=menu.reset_exposure.center))
            self.assertEqual(float(menu.values['exposure']),210)

    def test_menu_arrow_navigation_selects_landing_items_and_fields(self):
        from start_menu import StartMenu
        pg=self.display.pg
        args=SimpleNamespace(name='player',exposure_ms=250,questions=400,spacing=32,
                             skip_practice=True,timeout=5,sampling='adaptive')
        menu=StartMenu(self.display,args);menu.draw_landing()
        menu.handle_landing(pg.event.Event(pg.KEYDOWN,key=pg.K_DOWN))
        self.assertEqual(menu.landing_selected,1)
        with patch.object(menu,'open_history') as history:
            menu.handle_landing(pg.event.Event(pg.KEYDOWN,key=pg.K_RETURN))
            history.assert_called_once_with()
        menu.screen='setup';menu.advanced_open=True;menu.draw()
        menu.handle(pg.event.Event(pg.KEYDOWN,key=pg.K_RIGHT))
        self.assertEqual(menu.active,'exposure')
        menu.handle(pg.event.Event(pg.KEYDOWN,key=pg.K_DOWN))
        self.assertEqual(menu.active,'questions')
        menu.handle(pg.event.Event(pg.KEYDOWN,key=pg.K_DOWN))
        self.assertEqual(menu.active,'spacing')
        menu.handle(pg.event.Event(pg.KEYDOWN,key=pg.K_UP))
        self.assertEqual(menu.active,'questions')

    def test_menu_invalid_values_and_quit(self):
        from start_menu import StartMenu
        pg = self.display.pg
        args = SimpleNamespace(name='player',exposure_ms=None,questions=481,spacing=32,
                               skip_practice=False,timeout=5,sampling='adaptive')
        menu = StartMenu(self.display,args)
        menu.draw()
        menu.handle(pg.event.Event(pg.KEYDOWN,key=pg.K_RETURN))
        self.assertIsNone(menu.result)
        self.assertIn('even',menu.error)
        menu.handle(pg.event.Event(pg.KEYDOWN,key=pg.K_ESCAPE))
        self.assertEqual(menu.screen,'modes')
        self.assertFalse(menu.cancelled)
        menu.screen='setup'
        menu.handle(pg.event.Event(pg.QUIT))
        self.assertTrue(menu.cancelled)

    def test_customize_live_tab_cycles_settings_without_changing_test_defaults(self):
        from advanced_settings import AdvancedMenu,DEFAULTS
        pg=self.display.pg
        menu=AdvancedMenu(self.display,DEFAULTS);menu.draw()
        self.assertEqual(menu.app['live_features'],'auto')
        self.assertTrue(menu.app['streaming_tools'])
        menu.handle(pg.event.Event(pg.MOUSEBUTTONDOWN,button=1,pos=menu.buttons['tab:Live'].center));menu.draw()
        menu.handle(pg.event.Event(pg.MOUSEBUTTONDOWN,button=1,pos=menu.buttons['app:live_features'].center))
        self.assertEqual(menu.app['live_features'],'on')
        menu.handle(pg.event.Event(pg.KEYDOWN,key=pg.K_l))
        self.assertEqual(menu.app['live_features'],'off')
        menu.handle(pg.event.Event(pg.KEYDOWN,key=pg.K_d))
        self.assertEqual(menu.app['detail_level'],'research')
        menu.handle(pg.event.Event(pg.KEYDOWN,key=pg.K_s))
        self.assertFalse(menu.app['streaming_tools'])
        menu.handle(pg.event.Event(pg.KEYDOWN,key=pg.K_RETURN))
        self.assertNotIn('live_features',menu.result)

    def test_customize_defaults_resets_live_settings_and_apply_preserves_them(self):
        from advanced_settings import AdvancedMenu,DEFAULTS,APP_DEFAULTS
        from player_settings import save_preferences,load_app_settings
        from pathlib import Path
        from tempfile import TemporaryDirectory
        pg=self.display.pg
        original=dict(live_features='off',streaming_tools=True,detail_level='research')
        menu=AdvancedMenu(self.display,{**DEFAULTS,'font_size':48},app_settings=original)
        menu.select_tab('Live');menu.draw()
        menu.handle(pg.event.Event(pg.MOUSEBUTTONDOWN,button=1,pos=menu.buttons['defaults'].center))
        menu.handle(pg.event.Event(pg.KEYDOWN,key=pg.K_RETURN))
        self.assertEqual(menu.app,APP_DEFAULTS)
        self.assertEqual(menu.result,DEFAULTS)
        self.assertEqual(original,dict(live_features='off',streaming_tools=True,detail_level='research'))
        with TemporaryDirectory() as directory:
            path=Path(directory)/'player_settings.json'
            save_preferences(path,'Test',menu.result,menu.key_bindings,menu.app)
            self.assertEqual(load_app_settings(path),APP_DEFAULTS)

    def test_applying_live_off_stops_existing_workers_immediately(self):
        from start_menu import StartMenu
        from advanced_settings import AdvancedMenu
        args=SimpleNamespace(name='player',exposure_ms=200,questions=40,spacing=32,
                             skip_practice=True,timeout=5,sampling='adaptive')
        menu=StartMenu(self.display,args)
        self.display.live_dashboard_url='http://127.0.0.1:12345/'
        def apply_off(panel):
            panel.app['live_features']='off'
            panel.apply()
            return panel.result
        with patch.object(AdvancedMenu,'show',apply_off),patch('live_dashboard.stop_live_dashboards') as stop:
            menu.open_advanced()
            stop.assert_called_once_with()
        self.assertIsNone(self.display.live_dashboard_url)
        self.assertEqual(menu.app_settings['live_features'],'off')

    def test_customize_tabs_and_operation_selection(self):
        from advanced_settings import AdvancedMenu,DEFAULTS
        pg=self.display.pg
        menu=AdvancedMenu(self.display,DEFAULTS);menu.draw()
        menu.handle(pg.event.Event(pg.MOUSEBUTTONDOWN,button=1,pos=menu.buttons['tab:Questions'].center))
        menu.draw()
        self.assertEqual(menu.boxes,{})
        for op in '-*/':
            menu.handle(pg.event.Event(pg.MOUSEBUTTONDOWN,button=1,pos=menu.buttons['op:'+op].center))
        menu.handle(pg.event.Event(pg.KEYDOWN,key=pg.K_RETURN))
        self.assertEqual(menu.result['operations'],'+-*/')
        menu=AdvancedMenu(self.display,DEFAULTS);menu.draw()
        menu.handle(pg.event.Event(pg.KEYDOWN,key=pg.K_TAB,mod=pg.KMOD_CTRL))
        self.assertEqual(menu.tab,'Questions')  # Standard hides technical tabs.

    def test_interface_menu_preserves_test_values_and_overrides_restore_tabs(self):
        from copy import deepcopy
        from advanced_settings import AdvancedMenu,DEFAULTS
        from interface_settings import interface_features
        pg=self.display.pg
        settings={**DEFAULTS,'font_size':40,'operations':'-*/','calibration_min_ms':25}
        menu=AdvancedMenu(self.display,settings,app_settings=dict(live_features='off',streaming_tools=True))
        original=deepcopy(menu.values)
        menu.select_tab('Interface');menu.draw()
        for preset in ('play','research','standard'):
            menu.handle(pg.event.Event(pg.KEYDOWN,key=pg.K_p))
            self.assertEqual(menu.app['interface_preset'],preset)
            self.assertEqual(menu.values,original)
            self.assertEqual(menu.app['live_features'],'off')
            self.assertTrue(menu.app['streaming_tools'])
        menu.handle(pg.event.Event(pg.KEYDOWN,key=pg.K_4))
        self.assertTrue(interface_features(menu.app)['technical'])
        self.assertIn('Timing',menu.visible_tabs())
        menu.select_tab('Timing');menu.draw()
        menu.handle(pg.event.Event(pg.MOUSEBUTTONDOWN,button=1,pos=menu.buttons['defaults'].center))
        menu.draw()  # Defaults can hide the currently open technical tab safely.
        self.assertEqual(menu.tab,'Interface')
        menu.handle(pg.event.Event(pg.MOUSEBUTTONDOWN,button=1,pos=menu.buttons['all_features'].center))
        self.assertTrue(all(interface_features(menu.app).values()))

    def test_preset_keeps_selected_mode_and_common_navigation_accessible(self):
        from start_menu import StartMenu
        from interface_settings import select_interface_preset
        from pause_menu import PauseMenu
        args=SimpleNamespace(name='player',exposure_ms=200,questions=40,spacing=32,
                             skip_practice=True,timeout=5,sampling='adaptive')
        menu=StartMenu(self.display,args)
        original=dict(menu.values)
        menu.app_settings=select_interface_preset(dict(live_features='off'),'play')
        self.assertEqual(menu.visible_modes(),['adaptive','wall_break'])
        menu.draw()
        self.assertEqual(menu.mode,'adaptive')
        self.assertEqual(menu.values,original)
        menu.screen='modes';menu.draw()
        self.assertEqual(set(menu.mode_buttons),{'adaptive','wall_break','whole_screen'})
        menu.handle(self.display.pg.event.Event(self.display.pg.MOUSEBUTTONDOWN,button=1,
                                                pos=menu.mode_buttons['whole_screen'].center))
        self.assertEqual(menu.mode,'adaptive')
        self.assertIn('hidden',menu.error)
        menu.screen='landing';menu.draw()
        self.assertTrue({'previous','advanced','results','quit'}<=set(menu.landing_buttons))
        self.display.app_settings=menu.app_settings
        pause=PauseMenu(self.display,dict(trials=[],schedule=[],trial_budget=40),'unused.json')
        pause.draw()
        self.assertNotIn('live',pause.buttons)
        self.assertNotIn('heatmap',pause.buttons)
        self.assertIn('analysis',pause.buttons)
        pause.app['streaming_tools']=True
        pause.draw()
        self.assertNotIn('live',pause.buttons)
        self.assertIn('analysis',pause.buttons)
        with patch.object(pause,'open_analysis') as analysis,patch('pause_menu.start_live_dashboard') as start:
            pause.open_live()
            analysis.assert_called_once_with('live')
            start.assert_not_called()

    def test_advanced_hex_edit_apply_and_cancel(self):
        from advanced_settings import AdvancedMenu,DEFAULTS
        pg=self.display.pg
        menu=AdvancedMenu(self.display,DEFAULTS);menu.draw()
        menu.handle(pg.event.Event(pg.MOUSEBUTTONDOWN,button=1,pos=menu.boxes['text_hex'].center))
        for digit in 'aabbcc':menu.handle(pg.event.Event(pg.KEYDOWN,key=pg.K_a,unicode=digit))
        menu.handle(pg.event.Event(pg.KEYDOWN,key=pg.K_RETURN))
        self.assertEqual(menu.result['text_hex'],'#AABBCC')
        self.assertEqual(DEFAULTS['text_hex'],'#F5F5F5')
        menu=AdvancedMenu(self.display,DEFAULTS);menu.draw()
        menu.handle(pg.event.Event(pg.KEYDOWN,key=pg.K_ESCAPE))
        self.assertTrue(menu.back);self.assertIsNone(menu.result)

    def test_custom_stimulus_colors_and_font(self):
        from advanced_settings import DEFAULTS
        d=self.display
        original_height=d.font.get_height()
        d.configure(dict(DEFAULTS,background_hex='#112233',fixation_hex='#FF00AA',font_size=48))
        d.clear();d.fixation()
        self.assertEqual(tuple(d.screen.get_at((0,0)))[:3],(17,34,51))
        self.assertEqual(tuple(d.screen.get_at((d.width//2,d.height//2)))[:3],(255,0,170))
        self.assertGreater(d.font.get_height(),original_height)

    def test_wall_board_clears_square_and_menu_selects_mode(self):
        from start_menu import StartMenu
        from wall_break import board_layout,next_pair
        from test_wall_break import answer
        pg=self.display.pg;d=self.display
        args=SimpleNamespace(name='player',exposure_ms=250,questions=40,spacing=32,skip_practice=True,timeout=5,sampling='adaptive')
        menu=StartMenu(d,args);menu.screen='modes';menu.draw()
        menu.handle(pg.event.Event(pg.MOUSEBUTTONDOWN,button=1,pos=menu.mode_buttons['wall_break'].center))
        self.assertEqual(menu.mode,'wall_break');menu.submit()
        self.assertEqual(menu.result['sampling'],'wall_break')
        s=dict(seed=42,grid=9,width=d.width,height=d.height,trials=[],schedule=[],question_pool='answer_balanced_z_v2',
               **board_layout(d.width,d.height,60,32,32))
        d.wall_session=s;pair=next_pair(s);point=(pair[1]['x'],pair[1]['y'])
        d.trial_background('measurement')
        before=d.screen.get_at(point)
        answer(s,pair,True);d.trial_background('measurement')
        self.assertNotEqual(d.screen.get_at(point),before)
        self.assertEqual(d.screen.get_at(point),d.screen.get_at((0,0)))

    def test_wall_difficulty_menu_keeps_exposure_and_cracks_progress(self):
        from start_menu import StartMenu
        from wall_break import draw_cracks
        pg=self.display.pg;d=self.display
        args=SimpleNamespace(name='player',exposure_ms=250,questions=40,spacing=32,
                             skip_practice=True,timeout=5,sampling='wall_break')
        menu=StartMenu(d,args)
        menu.values['questions']='not a budget'
        menu.active='questions'
        for difficulty in ('easy','medium','hard','easy'):
            menu.draw();menu.submit()
            self.assertNotIn('questions',menu.boxes)
            self.assertNotIn('questions',dict(menu.visible_fields()))
            self.assertNotIn('questions',menu.result)
            self.assertNotEqual(menu.active,'questions')
            self.assertEqual(menu.result['wall_difficulty'],difficulty)
            self.assertEqual(menu.result['exposure_ms'],250)
            menu.result=None
            menu.handle(pg.event.Event(pg.MOUSEBUTTONDOWN,button=1,pos=menu.controls['wall_difficulty'].center))
        pictures=[]
        for hits in range(5):
            surface=pg.Surface((64,64));surface.fill((24,37,49))
            draw_cracks(pg,surface,pg.Rect(0,0,64,64),hits)
            pictures.append(pg.image.tobytes(surface,'RGB'))
        self.assertEqual(len(set(pictures)),5)

    def test_synced_trial_holds_exact_number_of_frames(self):
        pg=self.display.pg
        # Deterministic virtual refresh clock, exercising the real trial loop.
        now=[0.0];flips=[]
        def flip():
            now[0]+=.01
            flips.append(now[0])
        class Clock:
            def tick(self,hz):now[0]+=1/hz
        self.display.clock=Clock()
        self.display.timing=dict(sync_verified=True,frame_ms=10)
        target=dict(kind='peripheral',cell=0,x=80,y=80,a=2,b=3)
        with patch('visual_game.time.perf_counter',side_effect=lambda:now[0]), \
             patch.object(pg.display,'flip',flip),patch.object(self.display,'release_keys'), \
             patch.object(self.display,'events',return_value=[]):
            result=self.display.trial(target,20,50,'measurement',1)
        self.assertEqual(result['exposure_frames'],2)
        self.assertEqual(len(result['present_intervals_ms']),2)
        self.assertAlmostEqual(result['software_exposure_ms'],20)
        self.assertTrue(result['timing_reliable'])
        self.assertEqual(result['outcome'],'timeout')

    def test_two_step_setup_preserves_settings_and_collapses_advanced(self):
        from start_menu import StartMenu
        pg=self.display.pg
        args=SimpleNamespace(name='Janne',exposure_ms=170,questions=1600,spacing=54,
                             skip_practice=True,timeout=5,sampling='adaptive')
        menu=StartMenu(self.display,args)
        menu.activate_landing('new');menu.draw()
        self.assertEqual(menu.screen,'modes')
        self.assertEqual(set(menu.mode_buttons),{'adaptive','wall_break','whole_screen'})
        self.assertEqual(menu.boxes,{})
        menu.handle(pg.event.Event(pg.KEYDOWN,key=pg.K_RETURN));menu.draw()
        self.assertEqual(menu.screen,'setup');self.assertIsNone(menu.result)
        self.assertEqual(set(menu.boxes),{'name','exposure','questions'})
        self.assertFalse(menu.advanced_open)
        menu.values['questions']='800'
        menu.handle(pg.event.Event(pg.KEYDOWN,key=pg.K_g,mod=pg.KMOD_CTRL));menu.draw()
        self.assertIn('spacing',menu.boxes)
        self.assertIn('pace',menu.controls)
        menu.values['spacing']='64'
        menu.handle(pg.event.Event(pg.KEYDOWN,key=pg.K_ESCAPE));menu.draw()
        self.assertEqual(menu.screen,'modes')
        menu.select_mode('wall_break');menu.enter_setup();menu.draw()
        self.assertNotIn('questions',menu.boxes)
        self.assertIn('wall_difficulty',menu.controls)
        menu.select_mode('adaptive');menu.draw()
        self.assertEqual(menu.values['questions'],'800')
        self.assertEqual(menu.values['spacing'],'64')
        menu.handle(pg.event.Event(pg.KEYDOWN,key=pg.K_g,mod=pg.KMOD_CTRL));menu.draw()
        self.assertNotIn('spacing',menu.boxes)
        menu.handle(pg.event.Event(pg.KEYDOWN,key=pg.K_RETURN))
        self.assertEqual(menu.result['sampling'],'adaptive')
        self.assertEqual(menu.result['spacing'],64)
        self.assertEqual(menu.result['exposure_ms'],170)

    def test_menu_mode_preference_and_pace(self):
        from start_menu import StartMenu
        pg=self.display.pg
        args=SimpleNamespace(name='player',exposure_ms=350,questions=400,spacing=32,
                             skip_practice=True,timeout=5,sampling='adaptive')
        menu=StartMenu(self.display,args);menu.advanced_open=True;menu.draw()
        def click(key):
            menu.screen='modes' if key in ('adaptive','wall_break','whole_screen') else 'setup'
            menu.draw()
            box=menu.mode_buttons[key] if key in menu.mode_buttons else menu.controls[key]
            menu.handle(pg.event.Event(pg.MOUSEBUTTONDOWN,button=1,pos=box.center))
        click('pace');self.assertEqual(menu.pace,'fast')
        click('whole_screen');self.assertEqual(menu.mode,'whole_screen')
        menu.screen='setup';menu.draw();self.assertNotIn('pace',menu.controls)
        click('preference');self.assertEqual(menu.preference,'repeats')
        menu.draw();menu.submit()
        self.assertEqual(menu.result['sampling'],'whole_screen')
        self.assertEqual(menu.result['sampling_preference'],'repeats')
        self.assertEqual(menu.result['exposure_ms'],350)
        menu.result=None;menu.values['questions']='2';menu.submit()
        self.assertIsNone(menu.result);self.assertIn('16',menu.error)
        click('wall_break');self.assertEqual(menu.mode,'wall_break')
        with patch.object(menu,'open_history') as history:
            menu.screen='landing';menu.landing_buttons={'previous':pg.Rect(0,0,10,10)}
            menu.handle(pg.event.Event(pg.MOUSEBUTTONDOWN,button=1,pos=(5,5)))
            history.assert_called_once_with()

    def test_menu_name_q_is_text_and_practice_keeps_calibration(self):
        from start_menu import StartMenu
        pg = self.display.pg
        args = SimpleNamespace(name='player',exposure_ms=None,questions=480,spacing=32,
                               skip_practice=False,timeout=5,sampling='adaptive')
        menu = StartMenu(self.display,args)
        menu.draw()
        menu.handle(pg.event.Event(pg.MOUSEBUTTONDOWN,button=1,pos=menu.toggle.center))
        menu.handle(pg.event.Event(pg.KEYDOWN,key=pg.K_q,unicode='q'))
        menu.handle(pg.event.Event(pg.KEYDOWN,key=pg.K_RETURN))
        self.assertEqual(menu.result['name'],'q')
        self.assertIsNone(menu.result['exposure_ms'])
        self.assertFalse(menu.cancelled)
