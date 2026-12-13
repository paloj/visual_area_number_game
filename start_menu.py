"""Mouse and keyboard setup for a new game; no session is written until Start."""
import math
from menu_theme import BG, TEAL, card
from pathlib import Path
from app_version import VERSION, BUILD_DATE
from interface_settings import (interface_features,select_experience_profile,
                                starting_mode,quick_continue_visible)
from game_core import adaptive_layout, stimulus_sizes
from sampling_modes import PREFERENCE_LABELS, PACE_LABELS, whole_screen_plan
from advanced_settings import DEFAULTS, DEFAULT_KEY_BINDINGS
from wall_break import DIFFICULTIES
from player_settings import (load_preferences,save_preferences,load_app_settings,ADVANCED_FIELDS,
                             load_exposure_profiles,save_monitor_exposure)
from timing import exposure_plan
from ui_scale import DEFAULT_STIMULUS, screen_key, suggested_stimulus

MODES = {'adaptive':'Visual Area Benchmark', 'whole_screen':'Whole screen', 'refine':'Refine previous map', 'wall_break':'Wall Break'}
NEW_RUN_MODES = ('adaptive','wall_break','whole_screen')


def validate_settings(values, skip_practice, timeout_ms, width, height, text_size, adaptive=True):
    name = values['name'].strip() or 'player'
    try:
        exposure = float(values['exposure'])
        questions = int(values['questions'])
        spacing = int(values['spacing'])
    except ValueError:
        raise ValueError('Enter a number for exposure and whole numbers for question budget and spacing.')
    if not math.isfinite(exposure) or not 1 <= exposure <= timeout_ms:
        raise ValueError('Exposure must be positive and no longer than the response timeout.')
    if questions < 2 or questions % 2:
        raise ValueError('Question budget must be an even number, at least 2.')
    if adaptive:
        adaptive_layout(width, height, *text_size, spacing)
    return dict(name=name, skip_practice=skip_practice,
                exposure_ms=exposure if skip_practice else None,
                questions=questions, spacing=spacing)


class StartMenu:
    fields = [('name', 'Player name'), ('exposure', 'Fixed exposure (milliseconds)'),
              ('questions', 'Question budget (including center trials)'),
              ('spacing', 'Distance between neighboring locations (pixels)')]

    def visible_fields(self):
        return [(key,title) for key,title in self.fields
                if (self.mode!='wall_break' or key!='questions') and (key!='spacing' or self.advanced_open)]

    def visible_modes(self):
        features=interface_features(self.app_settings)
        # Never silently change the current test when an interface group is hidden.
        return [mode for mode in NEW_RUN_MODES if mode==self.mode or
                features['play' if mode=='wall_break' else 'measurement']]

    def __init__(self, display, args):
        self.display, self.args = display, args
        self.preferences_path=getattr(args,'preferences_path',None)
        remembered=load_preferences(self.preferences_path)
        self.key_bindings=remembered.get('key_bindings',dict(DEFAULT_KEY_BINDINGS))
        self.app_settings=load_app_settings(self.preferences_path)
        self.display.app_settings=self.app_settings
        if hasattr(self.display,'apply_app_settings'):self.display.apply_app_settings(self.app_settings)
        self.display.key_bindings=self.key_bindings
        self.explicit_exposure=args.exposure_ms
        self.monitor_id=None
        self.default_exposure=180.0
        self.values = dict(name=args.name, exposure='180',
                           questions=str(args.questions), spacing=str(args.spacing))
        if args.spacing==DEFAULT_STIMULUS['spacing'] and 'spacing' in remembered:
            self.values['spacing']=str(remembered['spacing'])
        self.skip_practice = args.skip_practice if args.exposure_ms is not None else True
        self.advanced={**DEFAULTS,**getattr(args,'advanced',{})}
        if args.name in ('player','',None):self.values['name']=remembered.get('name','player')
        for key in ADVANCED_FIELDS:
            if key in remembered:self.advanced[key]=remembered[key]
        self.mode = getattr(args,'sampling','adaptive')
        if self.app_settings['experience_profile'] and not self.explicit_sampling():
            self.mode=starting_mode(self.app_settings)
        if self.mode == 'uniform': self.mode = 'whole_screen'
        self.preference = getattr(args,'sampling_preference','balanced')
        self.pace = getattr(args,'expansion_pace','balanced')
        self.wall_difficulty = getattr(args,'wall_difficulty','easy')
        # Geometry validation must use the same saved stimulus font as the game.
        if hasattr(display,'configure'):display.configure(self.advanced)
        sizes = stimulus_sizes(display.font,self.advanced)
        self.text_size = max(w for w,h in sizes), max(h for w,h in sizes)
        self.active = 'name'
        self.replace = True
        self.error = ''
        self.result = None
        self.cancelled = False
        self.boxes = {}
        self.toggle = None
        self.start = None
        self.quit = None
        self.screen = 'setup'
        self.advanced_open=False
        self.landing_buttons = {}
        self.suggestion_boxes = {}
        self.landing_actions = ('new','previous','advanced','results','help','quit')
        self.landing_selected = 0
        self.continue_run=None
        self.landing_notice=''
        self.refresh_continue_run()
        self.set_display_timing(getattr(display,'timing',{}))
        if self.mode in NEW_RUN_MODES and self.mode_problem(self.mode):
            # Start on a mode this screen can run instead of one that would fail at Start.
            self.mode = next((mode for mode in NEW_RUN_MODES if not self.mode_problem(mode)),self.mode)

    def explicit_sampling(self):
        return getattr(self.args,'sampling_explicit',False) and not getattr(self.args,'_menu_used',False)

    def choose_experience(self):
        from experience_menu import ExperienceMenu
        chooser=ExperienceMenu(self.display)
        while True:
            profile=chooser.show()
            if profile is None:
                self.cancelled=True
                return False
            app=select_experience_profile(self.app_settings,profile)
            try:save_preferences(self.preferences_path,self.values['name'],self.advanced,self.key_bindings,app)
            except OSError:
                chooser.error='Could not save your choice. Check the saves folder and try again.'
                chooser.result=None
                continue
            self.app_settings=app
            self.display.app_settings=app
            if not self.explicit_sampling():self.mode=starting_mode(app)
            self.refresh_continue_run()
            return True

    def refresh_continue_run(self):
        from previous_runs import latest_continuable_run
        self.continue_run=None
        if quick_continue_visible(self.app_settings):
            try:self.continue_run=latest_continuable_run(getattr(self.args,'output',Path(__file__).parent/'saves'))
            except OSError:
                self.landing_notice='Could not read saved runs. Check access to the saves folder.'

    def continue_previous_run(self):
        """Recheck the displayed file; never silently resume a different run."""
        if not self.continue_run or not quick_continue_visible(self.app_settings):return
        from previous_runs import PreviousRuns
        from game_core import load_session
        path,_=self.continue_run
        try:
            available,reason=PreviousRuns.availability(load_session(path),'continue')
            if not available:raise ValueError(reason)
        except (OSError,ValueError,KeyError,TypeError,IndexError,OverflowError):
            self.continue_run=None
            self.landing_notice='That run is no longer available. Open Saved runs to choose another.'
            return
        self.result=dict(resume=path,extend=0,fill_gaps=None)

    @staticmethod
    def exposure_text(value):
        return f'{value:.4f}'.rstrip('0').rstrip('.')

    def set_display_timing(self,timing):
        self.monitor_id=timing.get('monitor_id')
        profile=load_exposure_profiles(self.preferences_path).get(self.monitor_id,{})
        default=profile.get('calibrated_ms',180.0)
        self.default_exposure=exposure_plan(default,timing)['planned_exposure_ms']
        chosen=self.explicit_exposure if self.explicit_exposure is not None else profile.get('manual_ms',self.default_exposure)
        self.values['exposure']=self.exposure_text(chosen)

    def select_mode(self,mode):
        if mode not in self.visible_modes():
            self.error='This mode is hidden by the current interface settings.'
        elif self.mode_problem(mode):
            self.error=self.mode_problem(mode)
        else:
            self.mode=mode
            self.error=''

    def draw_landing(self):
        d, pg = self.display, self.display.pg
        s=d.px
        d.screen.fill((12,18,28))
        width=min(s(720),d.width-s(40))
        left=(d.width-width)//2
        top=max(s(40),(d.height-s(610))//2)

        def label(text,x,y,color=(225,232,243),small=False):
            font=d.ui_font if small else d.title_font
            if font.size(text)[0]>width-s(36):
                while text and font.size(text+'...')[0]>width-s(36):text=text[:-1]
                text+='...'
            d.screen.blit(font.render(text,True,color),(x,y))

        label('Visual Area Number Game',left,top,TEAL)
        label('Map your performance across the screen with brief arithmetic tasks.',
              left,top+s(48),(160,178,200),True)
        experience=self.app_settings['experience_profile']
        label(('Experience: '+experience.title() if experience else 'Interface: '+self.app_settings['interface_preset'].title())+'  |  Customize to change',
              left,top+s(78),(160,178,200),True)
        self.landing_buttons={}
        items=[
            ('new','Start a new run','Choose your mode, then set up your run.'),
            ('previous','Saved runs','Browse, resume, extend, or save a starting point.'),
            ('advanced','Customize','Change timing, appearance, and physical-display notes.'),
            ('results','Results & analysis' if interface_features(self.app_settings)['analysis'] else 'Results',
             'Review saved results and heatmaps.'),
            ('help','Help','Learn how to play and interpret your results.'),
            ('quit','Exit','Close the application.'),
        ]
        if self.continue_run and quick_continue_visible(self.app_settings):
            from previous_runs import PreviousRuns
            from game_core import progress_text
            _,session=self.continue_run
            detail=f'{session.get("player","player")} | {PreviousRuns.mode_name(session)} | {progress_text(session)}'
            items.insert(0,('continue','Continue previous run',detail))
        self.landing_actions=tuple(key for key,_,_ in items)
        self.landing_selected=min(self.landing_selected,len(items)-1)
        compact=len(items)>6
        for index,(key,title,description) in enumerate(items):
            y=top+s(112)+index*s(64 if compact else 74)
            box=pg.Rect(left,y,width,s(58 if compact else 66));self.landing_buttons[key]=box
            primary=index==self.landing_selected
            card(d,box,selected=primary)
            label(title,left+s(18),y+s(8 if compact else 10))
            label(description,left+s(18),y+s(34 if compact else 39),(185,202,216),True)
        label(self.landing_notice or 'Up/Down: select | Enter: open | P: saved runs | Esc: exit',
              left,top+s(578),(160,178,200),True)
        version=d.small_font.render(f'v{VERSION}  |  {BUILD_DATE}',True,(115,133,153))
        d.screen.blit(version,version.get_rect(bottomright=(d.width-s(20),d.height-s(16))))
        pg.display.flip()

    def handle_landing(self,event):
        pg=self.display.pg
        if event.type==pg.QUIT or (event.type==pg.KEYDOWN and event.key==pg.K_ESCAPE):
            self.cancelled=True
        elif event.type==pg.MOUSEBUTTONDOWN and event.button==1:
            action=next((key for key,box in self.landing_buttons.items()
                         if box.collidepoint(event.pos)),None)
            if action:
                self.landing_selected=self.landing_actions.index(action)
            self.activate_landing(action)
        elif event.type==pg.KEYDOWN:
            if event.key in (pg.K_UP,pg.K_DOWN):
                step=-1 if event.key==pg.K_UP else 1
                self.landing_selected=(self.landing_selected+step)%len(self.landing_actions)
            elif event.key in (pg.K_RETURN,pg.K_KP_ENTER):
                self.activate_landing(self.landing_actions[self.landing_selected])
            elif event.key==pg.K_n:self.activate_landing('new')
            elif event.key==pg.K_p:self.activate_landing('previous')
            elif event.key==pg.K_s:self.activate_landing('advanced')
            elif event.key==pg.K_F1:self.activate_landing('help')

    def activate_landing(self,action):
        if action=='new':
            if self.app_settings['experience_profile'] and not self.explicit_sampling():
                self.mode=starting_mode(self.app_settings)
            self.screen='modes'
        elif action=='continue':
            self.continue_previous_run()
        elif action=='previous':
            self.open_history()
        elif action=='advanced':
            self.open_advanced()
        elif action=='help':
            from help_menu import HelpMenu
            if HelpMenu(self.display).show():self.cancelled=True
        elif action=='results':
            from results_analysis import write_dashboard
            import webbrowser
            path=write_dashboard(getattr(self.args,'output',Path(__file__).parent/'saves'))
            if not getattr(self.args,'windowed',False):self.display.pg.display.iconify()
            webbrowser.open(path.resolve().as_uri())
        elif action=='quit':
            self.cancelled=True

    def draw(self):
        if self.screen=='landing':return self.draw_landing()
        from setup_views import draw_setup
        draw_setup(self)

    def handle_modes(self,event):
        pg=self.display.pg
        if event.type==pg.QUIT:self.cancelled=True
        elif event.type==pg.KEYDOWN:
            if event.key==pg.K_ESCAPE:self.screen='landing'
            elif event.key in (pg.K_LEFT,pg.K_RIGHT,pg.K_UP,pg.K_DOWN):
                modes=self.selectable_modes()
                if modes:
                    index=modes.index(self.mode) if self.mode in modes else 0
                    self.select_mode(modes[(index+(-1 if event.key in (pg.K_LEFT,pg.K_UP) else 1))%len(modes)])
            elif event.key in (pg.K_RETURN,pg.K_KP_ENTER):self.enter_setup()
        elif event.type==pg.MOUSEBUTTONDOWN and event.button==1:
            if self.quit.collidepoint(event.pos):self.screen='landing'
            elif self.start.collidepoint(event.pos):self.enter_setup()
            else:
                for mode,box in self.mode_buttons.items():
                    if box.collidepoint(event.pos):self.select_mode(mode);break

    def enter_setup(self):
        self.select_mode(self.mode)
        if not self.error:
            self.screen='setup';self.active='name';self.replace=True

    def mode_problem(self,mode):
        """Why this screen cannot run the mode with the current question size, or ''."""
        d,(text_width,text_height)=self.display,self.text_size
        try:
            if mode=='adaptive':
                adaptive_layout(d.width,d.height,text_width,text_height,
                                math.ceil(max(text_width,text_height)/2)+8)
            elif mode=='whole_screen':
                whole_screen_plan(d.width,d.height,text_width,text_height,16)
            elif mode=='wall_break':
                from wall_break import board_layout
                board_layout(d.width,d.height,text_width,text_height,1)
        except ValueError as error:
            return str(error)+'.' if not str(error).endswith('.') else str(error)
        return ''

    def selectable_modes(self):
        """Visible modes this screen can run; the current one stays so it can be left."""
        return [mode for mode in self.visible_modes() if mode==self.mode or not self.mode_problem(mode)]

    def size_suggestion(self):
        """Larger stimulus sizes for big screens, only while every size is still a default."""
        d=self.display
        suggestion=suggested_stimulus(d.width,d.height)
        if (suggestion is None or self.app_settings['size_suggestion_seen']==screen_key(d.width,d.height)
                or any(self.advanced[key]!=DEFAULTS[key] for key in ('font_size','calibration_radius_px','fixation_size_px'))):
            return None
        return suggestion

    def answer_size_suggestion(self,accept):
        suggestion=self.size_suggestion()
        if suggestion is None:return
        if accept:
            self.advanced.update({key:suggestion[key] for key in ('font_size','calibration_radius_px','fixation_size_px')})
            if self.values['spacing']==str(DEFAULT_STIMULUS['spacing']):self.values['spacing']=str(suggestion['spacing'])
            self.display.configure(self.advanced)
            sizes=stimulus_sizes(self.display.font,self.advanced)
            self.text_size=max(w for w,h in sizes),max(h for w,h in sizes)
        d=self.display
        self.app_settings={**self.app_settings,'size_suggestion_seen':screen_key(d.width,d.height)}
        d.app_settings=self.app_settings
        save_preferences(self.preferences_path,self.values['name'],self.advanced,self.key_bindings,self.app_settings,
                         spacing=int(self.values['spacing']) if self.values['spacing'].isdigit() else None)

    def submit(self):
        try:
            if self.mode=='refine':
                count=int(self.values['questions'])
                if count<2 or count%2:raise ValueError('Additional questions must be even and at least 2.')
                self.open_history(count)
                return
            values={**self.values,'questions':'2'} if self.mode=='wall_break' else self.values
            settings = validate_settings(values,self.skip_practice,self.args.timeout*1000,
                                            self.display.width,self.display.height,
                                            self.text_size,self.mode == 'adaptive')
            if self.mode=='whole_screen':
                whole_screen_plan(self.display.width,self.display.height,*self.text_size,settings['questions'],self.preference)
            if self.mode=='wall_break':
                from wall_break import board_layout
                if settings['spacing']<16:raise ValueError('Wall square size must be at least 16 pixels.')
                board_layout(self.display.width,self.display.height,*self.text_size,settings['spacing'])
            settings.update(sampling=self.mode,sampling_preference=self.preference,expansion_pace=self.pace,advanced=self.advanced.copy())
            if self.mode=='wall_break':
                settings['wall_difficulty']=self.wall_difficulty
                settings.pop('questions',None)
            save_preferences(self.preferences_path,settings['name'],self.advanced,self.key_bindings,spacing=settings['spacing'])
            if self.skip_practice:
                manual=None if abs(settings['exposure_ms']-self.default_exposure)<.0001 else settings['exposure_ms']
                save_monitor_exposure(self.preferences_path,self.monitor_id,'manual_ms',manual)
            self.result=settings
        except (ValueError,OSError) as error:
            self.error = str(error)

    def open_history(self,extra=None):
        from previous_runs import PreviousRuns
        history=PreviousRuns(self.display,getattr(self.args,'output',Path(__file__).parent/'saves'))
        if extra is not None:history.extra=str(extra)
        self.result=history.show()
        self.cancelled=history.closed
        self.refresh_continue_run()

    def open_starting_points(self):
        from starting_points import StartingPointMenu
        menu=StartingPointMenu(self.display,getattr(self.args,'output',Path(__file__).parent/'saves'))
        self.result=menu.show()
        self.cancelled=menu.closed

    def open_advanced(self):
        from advanced_settings import AdvancedMenu
        menu=AdvancedMenu(self.display,self.advanced,self.key_bindings,self.app_settings)
        try:menu.preview_spacing=int(self.values['spacing'])
        except ValueError:menu.preview_spacing=32
        result=menu.show()
        self.cancelled=menu.closed
        # The menu previews its menu-size choice live; Cancel restores the saved one.
        if hasattr(self.display,'apply_app_settings'):
            self.display.apply_app_settings(menu.app if result is not None else self.app_settings)
        if result is not None:
            self.advanced=result
            self.key_bindings=menu.key_bindings
            self.app_settings=menu.app
            self.display.app_settings=self.app_settings
            self.display.key_bindings=self.key_bindings
            if hasattr(self.display,'inputs'):self.display.inputs.bindings=dict(menu.controller_bindings)
            save_preferences(self.preferences_path,self.values['name'],self.advanced,self.key_bindings,self.app_settings,controller_bindings=menu.controller_bindings)
            from advanced_settings import live_features_active
            if not live_features_active(self.app_settings):
                from live_dashboard import stop_live_dashboards
                stop_live_dashboards()
                self.display.live_dashboard_url=None
            self.display.configure(result)
            sizes=stimulus_sizes(self.display.font,self.advanced)
            self.text_size=max(w for w,h in sizes),max(h for w,h in sizes)
            self.refresh_continue_run()

    def handle(self,event):
        if self.screen=='landing':
            self.handle_landing(event)
            return
        if self.screen=='modes':
            self.handle_modes(event);return
        pg = self.display.pg
        if event.type == pg.QUIT:
            self.cancelled=True
        elif event.type == pg.KEYDOWN and event.key == pg.K_ESCAPE:
            if self.screen=='setup':
                self.screen='modes'
            else:
                self.cancelled=True
        elif event.type == pg.MOUSEBUTTONDOWN and event.button == 1:
            suggestion_answer=next((key for key,box in self.suggestion_boxes.items() if box.collidepoint(event.pos)),None)
            if suggestion_answer:
                self.answer_size_suggestion(suggestion_answer=='apply')
                self.error=''
            elif self.advanced_toggle.collidepoint(event.pos):
                self.advanced_open=not self.advanced_open
                if self.active=='spacing' and not self.advanced_open:self.active='name'
            elif self.history.collidepoint(event.pos):
                self.open_history()
            elif self.advanced_button.collidepoint(event.pos):
                self.open_advanced()
            elif self.reset_exposure.collidepoint(event.pos):
                self.values['exposure']=self.exposure_text(self.default_exposure)
                self.active,self.replace='exposure',True
                self.error=''
            elif any(box.collidepoint(event.pos) for box in self.mode_buttons.values()):
                for mode,box in self.mode_buttons.items():
                    if box.collidepoint(event.pos):self.select_mode(mode);break
            elif any(box.collidepoint(event.pos) for box in self.controls.values()):
                for key,box in self.controls.items():
                    if not box.collidepoint(event.pos):continue
                    if key=='pace' and self.mode!='adaptive':continue
                    if key=='preference' and self.mode in ('refine','wall_break'):continue
                    options=(list(DIFFICULTIES) if key=='wall_difficulty' else
                             list({'preference':PREFERENCE_LABELS,'pace':PACE_LABELS}[key]))
                    setattr(self,key,options[(options.index(getattr(self,key))+1)%len(options)])
                    self.error=''
            elif self.toggle.collidepoint(event.pos):
                self.skip_practice = not self.skip_practice
                self.error = ''
            elif self.start.collidepoint(event.pos):
                self.submit()
            elif self.load_point.collidepoint(event.pos):
                self.open_starting_points()
            elif self.quit.collidepoint(event.pos):
                self.screen='modes'
            else:
                for key,box in self.boxes.items():
                    if box.collidepoint(event.pos):
                        self.active, self.replace = key, True
        elif event.type == pg.KEYDOWN:
            if event.key in (pg.K_RETURN, pg.K_KP_ENTER):
                self.submit()
            elif event.key == pg.K_TAB:
                keys = [key for key,_ in self.visible_fields()]
                if self.active not in keys:self.active=keys[0]
                direction = -1 if getattr(event,'mod',0) & pg.KMOD_SHIFT else 1
                self.active = keys[(keys.index(self.active)+direction)%len(keys)]
                self.replace = True
            elif event.key in (pg.K_UP,pg.K_DOWN,pg.K_LEFT,pg.K_RIGHT):
                keys=[key for key,_ in self.visible_fields()]
                if self.active not in keys:self.active=keys[0]
                index=keys.index(self.active)
                direction=-1 if event.key in (pg.K_UP,pg.K_LEFT) else 1
                index=(index+direction)%len(keys)
                self.active=keys[index]
                self.replace=True
            elif event.key == pg.K_g and getattr(event,'mod',0) & pg.KMOD_CTRL:
                self.advanced_open=not self.advanced_open
                if self.active=='spacing' and not self.advanced_open:self.active='name'
            elif event.key == pg.K_p and getattr(event,'mod',0) & pg.KMOD_CTRL:
                self.skip_practice = not self.skip_practice
            elif event.key == pg.K_u and getattr(event,'mod',0) & pg.KMOD_CTRL:
                self.answer_size_suggestion(True)
            elif event.key == pg.K_l and getattr(event,'mod',0) & pg.KMOD_CTRL:
                self.open_starting_points()
            elif event.key in (pg.K_1,pg.K_2,pg.K_3) and getattr(event,'mod',0) & pg.KMOD_CTRL:
                self.select_mode(NEW_RUN_MODES[event.key-pg.K_1])
            elif event.key == pg.K_a and getattr(event,'mod',0) & pg.KMOD_CTRL:
                self.replace = True
            elif event.key == pg.K_BACKSPACE:
                self.values[self.active] = '' if self.replace else self.values[self.active][:-1]
                self.replace = False
            else:
                text = getattr(event,'unicode','')
                if text and text.isprintable() and (self.active == 'name' or text.isascii() and
                        (text.isdigit() or self.active=='exposure' and text=='.' and
                         (self.replace or '.' not in self.values[self.active]))):
                    base = '' if self.replace else self.values[self.active]
                    self.values[self.active] = (base+text)[:40 if self.active == 'name' else 10 if self.active=='exposure' else 6]
                    self.replace = False
            self.error = '' if self.result else self.error

    def show(self):
        pg = self.display.pg
        pg.mouse.set_visible(True)
        try:
            self.screen='landing'
            while not self.cancelled and self.result is None:
                if not self.app_settings['experience_profile'] and not self.choose_experience():break
                self.draw()
                for event in self.display.menu_events(self):
                    self.handle(event)
                    if self.cancelled or self.result is not None:break
                self.display.clock.tick(60)
            return self.result
        finally:
            save_preferences(self.preferences_path,self.values['name'],self.advanced,self.key_bindings)
            pg.mouse.set_visible(False)
