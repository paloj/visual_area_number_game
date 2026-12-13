"""Check actual rendered label bounds, not only control rectangles."""
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from test_screen_sizes import args_for, rectangles
from test_screen_matrix import SIZES
from visual_game import Display
from start_menu import StartMenu
from advanced_settings import AdvancedMenu, KeyMappingMenu, DEFAULTS, DEFAULT_KEY_BINDINGS
from previous_runs import PreviousRuns
from starting_points import StartingPointMenu
from pause_menu import PauseMenu, TimingWarningMenu
from calibration_ui import FineCalibrationMenu, ExposureChoiceMenu
from controller_settings import ControllerBindingsMenu
from input_actions import DEFAULT_CONTROLLER_BINDINGS
from help_menu import HelpMenu, TOPICS
from experience_menu import ExperienceMenu
from interface_settings import select_experience_profile
from test_wall_break import session

class RecordingFont:
    def __init__(self,font,seen):self.font=font;self.seen=seen
    def __getattr__(self,key):return getattr(self.font,key)
    def render(self,text,*args):
        surface=self.font.render(text,*args)
        self.seen[id(surface)]=(surface,text)
        return surface

class MenuTextLayoutTests(unittest.TestCase):
    def test_text_fits_controls_and_screen(self):
        for size in SIZES.values():
            with self.subTest(size=size),TemporaryDirectory() as directory:
                d=Display(windowed=True,size=size);pg=d.pg;seen={};records=[]
                class RecordingSurface(pg.Surface):
                    def blit(self,source,dest,*args,**kwargs):
                        result=super().blit(source,dest,*args,**kwargs)
                        if id(source) in seen:
                            point=dest.topleft if isinstance(dest,pg.Rect) else dest
                            records.append((pg.Rect(point,source.get_size()),seen[id(source)][1]))
                        return result
                try:
                    d.screen=RecordingSurface(size)
                    for key in ('ui_font','small_font','title_font'):
                        setattr(d,key,RecordingFont(getattr(d,key),seen))
                    menus=[]
                    start=StartMenu(d,args_for(directory,name='W'*40))
                    for screen in ('landing','modes','setup'):
                        start.screen=screen;menus.append((start,{'screen':screen}))
                    for mode in ('adaptive','wall_break','whole_screen'):
                        menus.append((start,{'screen':'setup','mode':mode,'advanced_open':True}))
                    welcome=ExperienceMenu(d)
                    for profile in ('gamer','research'):menus.append((welcome,{'selected':profile}))
                    quick=StartMenu(d,args_for(directory))
                    quick.app_settings=select_experience_profile({},'gamer')
                    quick.continue_run=(Path(directory)/'resume.json',dict(session(),player='W'*40))
                    menus.append((quick,{'screen':'landing'}))
                    help_menu=HelpMenu(d)
                    for topic in range(len(TOPICS)):
                        for offset in (0,10000):
                            menus.append((help_menu,{'topic':topic,'offset':offset}))
                    advanced=AdvancedMenu(d,DEFAULTS,app_settings={'interface_preset':'research'})
                    for tab in advanced.tabs:menus.append((advanced,{'tab':tab}))
                    for profile in ('gamer','research'):
                        menus.append((AdvancedMenu(d,DEFAULTS,app_settings=select_experience_profile({},profile)),{'tab':'Interface'}))
                    menus += [(m,{}) for m in (
                        KeyMappingMenu(d,DEFAULT_KEY_BINDINGS),ControllerBindingsMenu(d,DEFAULT_CONTROLLER_BINDINGS),PreviousRuns(d,directory),StartingPointMenu(d,directory),
                        PauseMenu(d,dict(trials=[],schedule=[],trial_budget=480),'unused.json'),
                        FineCalibrationMenu(d,200,190,dict(frame_ms=5)),
                        TimingWarningMenu(d,dict(pending_timing_warning=dict(count=20,requested_ms=170,planned_ms=170,actual_ms=200)),'unused.json'),
                        ExposureChoiceMenu(d,172,dict(lower=170,upper=175,planned=170),dict(frame_ms=5,refresh_hz=200)))]
                    previous=PreviousRuns(d,directory);previous.runs=[(Path(directory)/'very_long_saved_run_name.json',dict(session(),player='W'*40))];previous.select_run(0)
                    menus.append((previous,{}))
                    advanced.tabs=(*advanced.tabs,'History');advanced.tab_fields={**advanced.tab_fields,'History':[]};advanced.history_trials=[dict(a=3,b=4,response=6,correct=False,kind='peripheral',phase='measurement')]*30
                    menus.append((advanced,{'tab':'History'}))
                    for menu,state in menus:
                        for k,v in state.items():setattr(menu,k,v)
                        records.clear();seen.clear();menu.draw()
                        for i,(rect,text) in enumerate(records):
                            for other,other_text in records[i+1:]:
                                self.assertFalse(rect.colliderect(other),(size,type(menu).__name__,state,'overlap',text,other_text))
                            self.assertTrue(d.screen.get_rect().contains(rect),(size,type(menu).__name__,state,'screen',text,rect))
                            for box in rectangles(menu):
                                if box.collidepoint(rect.topleft):
                                    self.assertTrue(box.contains(rect),(size,type(menu).__name__,state,'button',text,rect,box))
                finally:d.close()
