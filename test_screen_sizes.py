import os
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace

os.environ['SDL_VIDEODRIVER']='dummy'
os.environ['SDL_AUDIODRIVER']='dummy'
from advanced_settings import AdvancedMenu, KeyMappingMenu, DEFAULTS, DEFAULT_KEY_BINDINGS
from calibration_ui import FineCalibrationMenu
from game_core import stimulus_sizes
from pause_menu import PauseMenu
from player_settings import load_app_settings, load_preferences
from previous_runs import PreviousRuns
from start_menu import StartMenu
from visual_game import Display


def args_for(directory,**extra):
    values=dict(name='player',exposure_ms=250,questions=400,spacing=32,skip_practice=True,timeout=5,
                sampling='adaptive',output=directory,preferences_path=Path(directory)/'player_settings.json')
    return SimpleNamespace(**{**values,**extra})


def rectangles(menu):
    found=[]
    for name in ('landing_buttons','controls','boxes','buttons','cells','actions','suggestion_boxes'):
        value=getattr(menu,name,None)
        if isinstance(value,dict):found+=list(value.values())
        elif isinstance(value,list):found+=value
    return found+[getattr(menu,name) for name in ('toggle','advanced_button','start','quit','back_box')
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

    def test_every_menu_stays_on_screen_from_tiny_to_8k(self):
        for width,height in [(640,480),(1024,600),(1280,720),(1920,1080),(2560,1440),(3840,2160),(7680,4320)]:
            with self.subTest(size=(width,height)),TemporaryDirectory() as directory:
                display=self.display(width,height);screen=display.pg.Rect(0,0,width,height)
                start=StartMenu(display,args_for(directory))
                drawn=[]
                start.screen='landing';start.draw();drawn.append(rectangles(start))
                start.screen='setup';start.draw();drawn.append(rectangles(start))
                advanced=AdvancedMenu(display,DEFAULTS)
                for tab in ('Interface','Appearance','Questions','Controls','Live'):
                    advanced.select_tab(tab);advanced.draw();drawn.append(rectangles(advanced))
                for menu in (KeyMappingMenu(display,DEFAULT_KEY_BINDINGS),
                             PauseMenu(display,dict(trials=[],schedule=[],trial_budget=480),'unused.json'),
                             FineCalibrationMenu(display,200,190,dict(frame_ms=5)),
                             PreviousRuns(display,directory)):
                    menu.draw();drawn.append(rectangles(menu))
                for rects in drawn:
                    for rect in rects:
                        self.assertTrue(screen.contains(rect),tuple(rect))

    def test_legacy_screen_keeps_original_menu_pixels(self):
        with TemporaryDirectory() as directory:
            display=self.display(1920,1080);pg=display.pg
            self.assertEqual(display.ui_scale,1.0)
            self.assertEqual(display.ui_font.get_height(),pg.font.Font(None,26).get_height())
            menu=StartMenu(display,args_for(directory));menu.draw_landing()
            self.assertEqual(menu.landing_buttons['new'],pg.Rect(600,347,720,66))
            menu.screen='setup';menu.draw()
            self.assertEqual(menu.start,pg.Rect(550,810,670,48))

    def test_4k_menus_and_text_are_twice_as_large(self):
        with TemporaryDirectory() as directory:
            display=self.display(3840,2160);pg=display.pg
            self.assertEqual(display.ui_scale,2.0)
            self.assertEqual(display.ui_font.get_height(),pg.font.Font(None,52).get_height())
            menu=StartMenu(display,args_for(directory));menu.draw_landing()
            self.assertEqual(menu.landing_buttons['new'].size,(1440,132))

    def test_question_size_is_a_stimulus_setting_and_does_not_follow_menu_size(self):
        with TemporaryDirectory() as directory:
            display=self.display(3840,2160)
            before=display.font.get_height()
            StartMenu(display,args_for(directory))
            self.assertEqual(display.font.get_height(),before)
            display.configure(dict(DEFAULTS,font_size=40))
            menu=StartMenu(display,args_for(directory));menu.draw_landing()
            self.assertEqual(display.title_font.get_height(),display.pg.font.Font(None,64).get_height())

    def test_size_suggestion_is_applied_once_and_remembered(self):
        with TemporaryDirectory() as directory:
            display=self.display(3840,2160);pg=display.pg
            menu=StartMenu(display,args_for(directory))
            self.assertIsNotNone(menu.size_suggestion())
            menu.screen='setup';menu.draw()
            menu.handle(pg.event.Event(pg.MOUSEBUTTONDOWN,button=1,pos=menu.suggestion_boxes['apply'].center))
            self.assertEqual({k:menu.advanced[k] for k in ('font_size','calibration_radius_px','fixation_size_px')},
                             dict(font_size=64,calibration_radius_px=192,fixation_size_px=10))
            self.assertEqual(menu.values['spacing'],'64')
            self.assertEqual(display.advanced['font_size'],64)
            self.assertEqual(menu.text_size,tuple(max(v) for v in zip(*stimulus_sizes(display.font,menu.advanced))))
            self.assertEqual(load_app_settings(Path(directory)/'player_settings.json')['size_suggestion_seen'],'3840x2160')
            self.assertEqual(load_preferences(Path(directory)/'player_settings.json')['font_size'],64)
            self.assertIsNone(StartMenu(display,args_for(directory)).size_suggestion())

    def test_keeping_current_sizes_is_remembered_and_changes_nothing(self):
        with TemporaryDirectory() as directory:
            display=self.display(3840,2160);pg=display.pg
            menu=StartMenu(display,args_for(directory));menu.screen='setup';menu.draw()
            menu.handle(pg.event.Event(pg.MOUSEBUTTONDOWN,button=1,pos=menu.suggestion_boxes['keep'].center))
            self.assertEqual(menu.advanced['font_size'],DEFAULTS['font_size'])
            self.assertEqual(menu.values['spacing'],'32')
            self.assertIsNone(StartMenu(display,args_for(directory)).size_suggestion())

    def test_no_suggestion_for_legacy_screens_or_customized_sizes(self):
        with TemporaryDirectory() as directory:
            self.assertIsNone(StartMenu(self.display(1920,1080),args_for(directory)).size_suggestion())
            customized=args_for(directory,advanced={**DEFAULTS,'font_size':40})
            self.assertIsNone(StartMenu(self.display(3840,2160),customized).size_suggestion())

    def test_modes_that_cannot_fit_are_not_offered_on_a_tiny_screen(self):
        with TemporaryDirectory() as directory:
            display=self.display(320,240);pg=display.pg
            menu=StartMenu(display,args_for(directory,sampling='wall_break'))
            self.assertNotEqual(menu.mode,'wall_break')
            self.assertTrue(menu.mode_problem('wall_break'))
            self.assertEqual(menu.mode_problem('adaptive'),'')
            self.assertNotIn('wall_break',menu.selectable_modes())
            menu.screen='setup';menu.draw()
            for _ in range(3):
                menu.handle(pg.event.Event(pg.MOUSEBUTTONDOWN,button=1,pos=menu.controls['mode'].center))
                self.assertNotEqual(menu.mode,'wall_break')
                menu.draw()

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
        self.assertEqual(display.ui_scale,2.0)


if __name__=='__main__':unittest.main()
