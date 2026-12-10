"""Menu and stimulus behavior across common and uncommon screen sizes."""
import os
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

os.environ['SDL_VIDEODRIVER']='dummy'
os.environ['SDL_AUDIODRIVER']='dummy'
from advanced_settings import AdvancedMenu, KeyMappingMenu, DEFAULTS, DEFAULT_KEY_BINDINGS, validate
from calibration_ui import FineCalibrationMenu
from pause_menu import PauseMenu
from previous_runs import PreviousRuns
from start_menu import StartMenu, NEW_RUN_MODES
from test_screen_sizes import args_for, rectangles
from ui_scale import (DESIGN_SIZE, MAX_SCALE, MIN_SCALE, DEFAULT_STIMULUS, auto_scale,
                      available_scale_choices, growth_scale, resolve_scale, scaled, suggested_stimulus)
from visual_game import Display

# Smallest screen the menus are designed to fit (at the minimum scale).
MIN_SUPPORTED=(480,360)

SIZES=dict(
    tiny_4_3=(480,360),vga=(640,480),svga=(800,600),netbook=(1024,600),xga=(1024,768),
    wxga_16_9=(1280,720),wxga_16_10=(1280,800),sxga=(1280,1024),hd_laptop=(1366,768),
    wxga_plus=(1440,900),hd_plus=(1600,900),uxga=(1600,1200),wsxga=(1680,1050),
    full_hd=(1920,1080),wuxga=(1920,1200),qwxga=(2048,1152),
    ultrawide_fhd=(2560,1080),qhd=(2560,1440),wqxga=(2560,1600),ultrawide_qhd=(3440,1440),
    super_ultrawide_fhd=(3840,1080),super_ultrawide_qhd=(5120,1440),ultrawide_4k_class=(3840,1600),
    dci_4k=(4096,2160),uhd_4k=(3840,2160),uhd_4k_16_10=(3840,2400),dci_4k_plus=(4096,2304),
    ultrawide_5k2k=(5120,2160),surface_3_2=(3000,2000),
    uhd_5k=(5120,2880),retina_6k=(6016,3384),uhd_8k=(7680,4320),
    portrait_hd=(720,1280),portrait_fhd=(1080,1920),portrait_qhd=(1440,2560),square=(1000,1000),
)

# Hand-checked: the largest scale the 960x720 design fits, never above the 1440p-relative growth.
EXPECTED_SCALE={
    (480,360):.5,(640,480):.65,(800,600):.8,(1024,600):.8,(720,1280):.75,
    (1024,768):1.0,(1280,720):1.0,(1280,800):1.0,(1366,768):1.0,(1440,900):1.0,(1920,1080):1.0,
    (1920,1200):1.0,(2560,1080):1.0,(2560,1440):1.0,(2560,1600):1.0,(3440,1440):1.0,
    (3840,1080):1.0,(5120,1440):1.0,(1000,1000):1.0,
    (3840,2160):1.5,(4096,2160):1.5,(4096,2304):1.5,(5120,2160):1.5,(3000,2000):1.5,
    (1080,1920):1.1,(1440,2560):1.5,(3840,2400):1.75,(5120,2880):2.0,(6016,3384):2.25,(7680,4320):3.0,
}


def border_is_clear(display):
    """True when no menu content reaches the outermost pixels, i.e. nothing is cut off."""
    pg,screen=display.pg,display.screen
    width,height=screen.get_size()
    background=display.advanced['background_hex']
    color=tuple(int(background[i:i+2],16) for i in (1,3,5))+(255,)
    for strip in (pg.Rect(0,0,width,1),pg.Rect(0,height-1,width,1),pg.Rect(0,0,1,height),pg.Rect(width-1,0,1,height)):
        surface=screen.subsurface(strip)
        if pg.mask.from_threshold(surface,color,(1,1,1,255)).count()!=strip.width*strip.height:
            return False
    return True


class PureMatrixTests(unittest.TestCase):
    def test_scale_matches_the_hand_checked_table(self):
        for size,expected in EXPECTED_SCALE.items():
            with self.subTest(size=size):
                self.assertEqual(auto_scale(*size),expected)

    def test_scale_invariants_hold_for_every_size(self):
        for name,(width,height) in SIZES.items():
            with self.subTest(name=name,size=(width,height)):
                scale=auto_scale(width,height)
                self.assertTrue(MIN_SCALE<=scale<=MAX_SCALE)
                # The design area always fits unless the screen is below the minimum scale.
                self.assertLessEqual(scale*DESIGN_SIZE[0],width)
                self.assertLessEqual(scale*DESIGN_SIZE[1],height)
                if width>=DESIGN_SIZE[0] and height>=DESIGN_SIZE[1] and height<=1440:
                    self.assertEqual(scale,1.0)
                # Never smaller than what fits, never larger than the height-based growth.
                self.assertLessEqual(scale,growth_scale(height))

    def test_taller_screens_never_get_smaller_menus(self):
        previous=0
        for height in range(720,4400,40):
            scale=auto_scale(7680,height)
            self.assertGreaterEqual(scale,previous,height)
            previous=scale

    def test_menu_size_cycle_has_no_repeats_on_any_size(self):
        for name,(width,height) in SIZES.items():
            with self.subTest(name=name):
                choices=available_scale_choices(width,height)
                self.assertEqual(choices[0],'auto')
                shown=[resolve_scale(choice,width,height) for choice in choices[1:]]
                self.assertEqual(shown,sorted(set(shown)))
                self.assertGreaterEqual(len(shown),1)
                for value in shown:
                    self.assertTrue(MIN_SCALE<=value<=MAX_SCALE)

    def test_stimulus_suggestions_follow_height_and_are_valid_settings(self):
        for name,(width,height) in SIZES.items():
            with self.subTest(name=name):
                suggestion=suggested_stimulus(width,height)
                factor=growth_scale(height)
                if factor<=1:
                    self.assertIsNone(suggestion)
                    continue
                self.assertEqual(suggestion,{k:scaled(v,factor) for k,v in DEFAULT_STIMULUS.items()})
                validate({k:v for k,v in suggestion.items() if k in DEFAULTS})
                self.assertGreater(suggestion['font_size'],DEFAULT_STIMULUS['font_size'])


class DisplayMatrixTests(unittest.TestCase):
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

    def test_every_menu_fits_and_nothing_is_cut_off_at_every_supported_size(self):
        for name,(width,height) in SIZES.items():
            if width<MIN_SUPPORTED[0] or height<MIN_SUPPORTED[1]:continue
            with self.subTest(name=name,size=(width,height)),TemporaryDirectory() as directory:
                display=self.display(width,height);screen=display.pg.Rect(0,0,width,height)
                self.assertEqual(display.ui_scale,auto_scale(width,height))
                self.assertEqual(display.ui_font.get_height(),
                                 display.pg.font.Font(None,scaled(26,display.ui_scale)).get_height())
                start=StartMenu(display,args_for(directory))
                drawn=[]
                def check(label,menu):
                    drawn.append((label,rectangles(menu)))
                    self.assertTrue(border_is_clear(display),f'{label} is cut off')
                start.screen='landing';start.draw();check('landing',start)
                start.screen='modes';start.draw();check('mode selection',start)
                start.screen='setup'
                for mode in NEW_RUN_MODES:
                    start.mode=mode;start.advanced_open=False;start.draw();check('setup '+mode,start)
                    start.advanced_open=True;start.draw();check('advanced setup '+mode,start)
                advanced=AdvancedMenu(display,DEFAULTS)
                for tab in ('Interface','Appearance','Questions','Controls','Live'):
                    advanced.select_tab(tab);advanced.draw();check('customize '+tab,advanced)
                for label,menu in (('keys',KeyMappingMenu(display,DEFAULT_KEY_BINDINGS)),
                                   ('pause',PauseMenu(display,dict(trials=[],schedule=[],trial_budget=480),'unused.json')),
                                   ('fine calibration',FineCalibrationMenu(display,200,190,dict(frame_ms=5))),
                                   ('previous runs',PreviousRuns(display,directory))):
                    menu.draw();check(label,menu)
                for label,rects in drawn:
                    for rect in rects:
                        self.assertTrue(screen.contains(rect),(label,tuple(rect)))

    def test_all_modes_can_run_before_and_after_applying_the_suggestion(self):
        for name,(width,height) in SIZES.items():
            if width<MIN_SUPPORTED[0] or height<MIN_SUPPORTED[1]:continue
            with self.subTest(name=name,size=(width,height)),TemporaryDirectory() as directory:
                display=self.display(width,height)
                menu=StartMenu(display,args_for(directory))
                self.assertEqual({mode:menu.mode_problem(mode) for mode in NEW_RUN_MODES},
                                 {mode:'' for mode in NEW_RUN_MODES})
                self.assertEqual((menu.size_suggestion() is not None),growth_scale(height)>1)
                if menu.size_suggestion() is None:continue
                menu.answer_size_suggestion(True)
                self.assertEqual({mode:menu.mode_problem(mode) for mode in NEW_RUN_MODES},
                                 {mode:'' for mode in NEW_RUN_MODES})
                self.assertIsNone(menu.size_suggestion())
                validate(menu.advanced)

    def test_below_the_minimum_size_still_draws_and_disables_what_cannot_fit(self):
        for width,height in [(320,240),(240,320),(400,300)]:
            with self.subTest(size=(width,height)),TemporaryDirectory() as directory:
                display=self.display(width,height)
                self.assertEqual(display.ui_scale,MIN_SCALE)
                menu=StartMenu(display,args_for(directory,sampling='wall_break'))
                menu.draw_landing();menu.screen='setup';menu.draw()
                self.assertIn(menu.mode,NEW_RUN_MODES)
                self.assertEqual(menu.mode_problem(menu.mode),'')


if __name__=='__main__':unittest.main()
