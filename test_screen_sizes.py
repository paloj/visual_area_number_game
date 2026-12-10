import os
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

os.environ['SDL_VIDEODRIVER']='dummy'
os.environ['SDL_AUDIODRIVER']='dummy'
from advanced_settings import AdvancedMenu, DEFAULTS
from game_core import stimulus_sizes, adaptive_layout
from player_settings import load_app_settings, load_preferences
from start_menu import StartMenu
from visual_game import Display


def args_for(directory,**extra):
    values=dict(name='player',exposure_ms=250,questions=400,spacing=32,skip_practice=True,timeout=5,
                sampling='adaptive',output=directory,preferences_path=Path(directory)/'player_settings.json')
    return SimpleNamespace(**{**values,**extra})


def rectangles(menu):
    found=[]
    for name in ('landing_buttons','controls','mode_buttons','boxes','buttons','cells','actions','suggestion_boxes'):
        value=getattr(menu,name,None)
        if isinstance(value,dict):found+=list(value.values())
        elif isinstance(value,list):found+=value
    return found+[getattr(menu,name) for name in ('toggle','advanced_button','start','load_point','quit','back_box','reset_exposure')
                  if getattr(menu,name,None) is not None]


class ScreenSizeTests(unittest.TestCase):
    current=None

    def display(self,width,height):
        # pygame.quit() is global, so only one Display can be alive at a time.
        self.close_current()
        self.current=Display(windowed=True,size=(width,height))
        self.addCleanup(self.close_current)
        return self.current

    def close_current(self):
        if self.current is not None:
            self.current.close()
            self.current=None

    def test_legacy_screens_keep_original_menu_pixels(self):
        with TemporaryDirectory() as directory:
            for (width,height),expected in (((1920,1080),(600,347,720,66)),((2560,1440),(920,527,720,66))):
                display=self.display(width,height);pg=display.pg
                self.assertEqual(display.ui_scale,1.0)
                self.assertEqual(display.ui_font.get_height(),pg.font.Font(None,26).get_height())
                menu=StartMenu(display,args_for(directory));menu.draw_landing()
                self.assertEqual(menu.landing_buttons['new'],pg.Rect(*expected))
            menu.screen='setup';menu.advanced_open=True;menu.draw()
            self.assertTrue(display.screen.get_rect().contains(menu.start))
            self.assertGreater(menu.start.x,menu.quit.x)
            self.assertTrue(display.screen.get_rect().contains(menu.load_point))
            self.assertIsNone(menu.size_suggestion())

    def test_load_starting_point_button_and_shortcut(self):
        with TemporaryDirectory() as directory:
            display=self.display(1920,1080);pg=display.pg
            menu=StartMenu(display,args_for(directory))
            menu.screen='setup';menu.advanced_open=True;menu.draw()
            with patch.object(menu,'open_starting_points') as load:
                menu.handle(pg.event.Event(pg.MOUSEBUTTONDOWN,button=1,pos=menu.load_point.center))
                menu.handle(pg.event.Event(pg.KEYDOWN,key=pg.K_l,mod=pg.KMOD_CTRL))
                self.assertEqual(load.call_count,2)

    def test_4k_menus_and_text_are_one_and_a_half_times_as_large(self):
        with TemporaryDirectory() as directory:
            display=self.display(3840,2160);pg=display.pg
            self.assertEqual(display.ui_scale,1.5)
            self.assertEqual(display.ui_font.get_height(),pg.font.Font(None,39).get_height())
            menu=StartMenu(display,args_for(directory));menu.draw_landing()
            self.assertEqual(menu.landing_buttons['new'].size,(1080,99))

    def test_question_size_is_a_stimulus_setting_and_does_not_follow_menu_size(self):
        with TemporaryDirectory() as directory:
            display=self.display(3840,2160)
            before=display.font.get_height()
            StartMenu(display,args_for(directory))
            self.assertEqual(display.font.get_height(),before)
            display.configure(dict(DEFAULTS,font_size=40))
            menu=StartMenu(display,args_for(directory));menu.draw_landing()
            self.assertEqual(display.title_font.get_height(),display.pg.font.Font(None,48).get_height())

    def test_size_suggestion_is_applied_once_and_remembered(self):
        with TemporaryDirectory() as directory:
            display=self.display(3840,2160);pg=display.pg
            menu=StartMenu(display,args_for(directory))
            self.assertIsNotNone(menu.size_suggestion())
            menu.screen='setup';menu.advanced_open=True;menu.draw()
            menu.handle(pg.event.Event(pg.MOUSEBUTTONDOWN,button=1,pos=menu.suggestion_boxes['apply'].center))
            self.assertEqual({k:menu.advanced[k] for k in ('font_size','calibration_radius_px','fixation_size_px')},
                             dict(font_size=48,calibration_radius_px=144,fixation_size_px=8))
            self.assertEqual(menu.values['spacing'],'48')
            self.assertEqual(display.advanced['font_size'],48)
            self.assertEqual(menu.text_size,tuple(max(v) for v in zip(*stimulus_sizes(display.font,menu.advanced))))
            self.assertEqual(load_app_settings(Path(directory)/'player_settings.json')['size_suggestion_seen'],'3840x2160')
            self.assertEqual(load_preferences(Path(directory)/'player_settings.json')['font_size'],48)
            self.assertIsNone(StartMenu(display,args_for(directory)).size_suggestion())

    def test_4k_recommended_sizes_survive_a_fresh_display_and_start(self):
        with TemporaryDirectory() as directory:
            menu=StartMenu(self.display(3840,2160),args_for(directory))
            menu.answer_size_suggestion(True)
            # Recreate Display as on application restart: its initial font is 32 px.
            display=self.display(3840,2160)
            menu=StartMenu(display,args_for(directory))
            self.assertEqual(menu.advanced['font_size'],48)
            self.assertEqual(menu.values['spacing'],'48')
            self.assertEqual(display.advanced['font_size'],48)
            self.assertEqual(menu.text_size,tuple(max(v) for v in zip(*stimulus_sizes(display.font,menu.advanced))))
            self.assertIsNone(menu.size_suggestion())
            menu.submit()
            self.assertEqual(menu.error,'')
            self.assertIsNotNone(menu.result)
            # Exercise the actual post-menu geometry calculation, not just validation.
            display.configure(menu.result['advanced'])
            sizes=stimulus_sizes(display.font,menu.result['advanced'])
            geometry=adaptive_layout(display.width,display.height,
                                    max(w for w,h in sizes),max(h for w,h in sizes),menu.result['spacing'])
            self.assertGreaterEqual(min(geometry['columns'],geometry['rows']),3)

    def test_saved_large_font_rejects_too_small_spacing_in_menu(self):
        from player_settings import save_preferences
        with TemporaryDirectory() as directory:
            args=args_for(directory)
            # Old preferences have no spacing; validation must still use the real font.
            save_preferences(args.preferences_path,'player',dict(DEFAULTS,font_size=48))
            menu=StartMenu(self.display(3840,2160),args)
            menu.submit()
            self.assertIsNone(menu.result)
            self.assertIn('Spacing is too small',menu.error)

    def test_keeping_current_sizes_is_remembered_and_changes_nothing(self):
        with TemporaryDirectory() as directory:
            display=self.display(3840,2160);pg=display.pg
            menu=StartMenu(display,args_for(directory));menu.screen='setup';menu.advanced_open=True;menu.draw()
            menu.handle(pg.event.Event(pg.MOUSEBUTTONDOWN,button=1,pos=menu.suggestion_boxes['keep'].center))
            self.assertEqual(menu.advanced['font_size'],DEFAULTS['font_size'])
            self.assertEqual(menu.values['spacing'],'32')
            self.assertIsNone(StartMenu(display,args_for(directory)).size_suggestion())

    def test_no_suggestion_for_legacy_screens_or_customized_sizes(self):
        with TemporaryDirectory() as directory:
            self.assertIsNone(StartMenu(self.display(1920,1080),args_for(directory)).size_suggestion())
            customized=args_for(directory,advanced={**DEFAULTS,'font_size':40})
            self.assertIsNone(StartMenu(self.display(3840,2160),customized).size_suggestion())

    def test_small_wall_boxes_allow_small_screens_but_still_need_three_rows(self):
        with TemporaryDirectory() as directory:
            display=self.display(320,240)
            menu=StartMenu(display,args_for(directory,sampling='wall_break'))
            self.assertEqual(menu.mode,'wall_break')
            self.assertEqual(menu.mode_problem('wall_break'),'')
            self.assertIn('wall_break',menu.selectable_modes())
            display=self.display(320,120)
            menu=StartMenu(display,args_for(directory,sampling='wall_break'))
            self.assertNotEqual(menu.mode,'wall_break')
            self.assertTrue(menu.mode_problem('wall_break'))
            self.assertNotIn('wall_break',menu.selectable_modes())

    def test_fixation_cross_length_is_a_saved_setting_with_the_legacy_default(self):
        display=self.display(400,300);pg=display.pg
        cx,cy=display.width//2,display.height//2
        display.configure(dict(DEFAULTS,fixation_hex='#FF00AA'))
        display.clear();display.fixation()
        paint=lambda dx:tuple(display.screen.get_at((cx+dx,cy)))[:3]
        self.assertEqual((paint(5),paint(6)),((255,0,170),(12,18,28)))
        display.configure(dict(DEFAULTS,fixation_hex='#FF00AA',fixation_size_px=12))
        display.clear();display.fixation()
        self.assertEqual((paint(12),paint(13)),((255,0,170),(12,18,28)))

    def test_menu_size_choice_applies_immediately_and_can_be_restored(self):
        display=self.display(3840,2160)
        menu=AdvancedMenu(display,DEFAULTS)
        menu.cycle_ui_scale()
        self.assertEqual((menu.app['ui_scale'],display.ui_scale),('50',.5))
        menu.cycle_ui_scale()
        self.assertEqual(display.ui_scale,.75)
        display.apply_app_settings(dict(ui_scale='auto'))
        self.assertEqual(display.ui_scale,1.5)

    def test_every_click_on_menu_size_changes_the_size_until_it_wraps_to_auto(self):
        display=self.display(2560,1440)
        menu=AdvancedMenu(display,DEFAULTS)
        seen=[]
        for _ in range(8):
            menu.cycle_ui_scale()
            seen.append((menu.app['ui_scale'],display.ui_scale))
        self.assertEqual(seen,[('50',.5),('75',.75),('100',1.0),('125',1.25),('150',1.5),('175',1.75),
                               ('200',2.0),('auto',1.0)])
        # A choice saved on a bigger monitor restarts at Auto instead of getting stuck.
        menu.app['ui_scale']='400'
        menu.cycle_ui_scale()
        self.assertEqual(menu.app['ui_scale'],'auto')


if __name__=='__main__':unittest.main()
