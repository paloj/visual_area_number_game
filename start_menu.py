"""Mouse and keyboard setup for a new game; no session is written until Start."""
import math
from pathlib import Path
from app_version import VERSION, BUILD_DATE
from interface_settings import interface_features
from game_core import adaptive_layout, question_text, stimulus_sizes
from sampling_modes import PREFERENCE_LABELS, PACE_LABELS, plan_summary, whole_screen_plan
from advanced_settings import AdvancedMenu, DEFAULTS, DEFAULT_KEY_BINDINGS
from wall_break import DIFFICULTIES, rule_summary
from player_settings import (load_preferences,save_preferences,load_app_settings,ADVANCED_FIELDS,
                             load_exposure_profiles,save_monitor_exposure)
from timing import exposure_plan
from ui_scale import DEFAULT_STIMULUS, screen_key, suggested_stimulus

MODES = {'adaptive':'Expand from center', 'whole_screen':'Whole screen', 'refine':'Refine previous map', 'wall_break':'Wall Break'}
NEW_RUN_MODES = ('adaptive','wall_break','whole_screen')
MODE_DESCRIPTIONS = {
    'adaptive': 'Build a map outward from successful regions.',
    'whole_screen': 'Distribute measurements across the entire screen.',
    'wall_break': 'Clear a visible board by answering correctly.',
}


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
        return [(key,title) for key,title in self.fields if self.mode!='wall_break' or key!='questions']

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
        self.landing_buttons = {}
        self.suggestion_boxes = {}
        self.landing_actions = ('new','previous','advanced','results','quit')
        self.landing_selected = 0
        self.set_display_timing(getattr(display,'timing',{}))
        if self.mode in NEW_RUN_MODES and self.mode_problem(self.mode):
            # Start on a mode this screen can run instead of one that would fail at Start.
            self.mode = next((mode for mode in NEW_RUN_MODES if not self.mode_problem(mode)),self.mode)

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
            d.screen.blit(font.render(text,True,color),(x,y))

        label('VISUAL AREA NUMBER GAME',left,top)
        label('Measure peripheral visual performance with brief arithmetic tasks.',
              left,top+s(48),(160,178,200),True)
        label('Interface: '+self.app_settings['interface_preset'].title()+'  ·  Change in Customize > Interface',
              left,top+s(78),(160,178,200),True)
        self.landing_buttons={}
        items=[
            ('new','Start a new run','Choose a mode, exposure, and question budget.'),
            ('previous','Continue a saved run','Resume, extend, or save a starting point.'),
            ('advanced','Customize','Change timing, appearance, and physical-display notes.'),
            ('results','Results & analysis' if interface_features(self.app_settings)['analysis'] else 'Results',
             'Review saved results and heatmaps.'),
            ('quit','Exit','Close the application.'),
        ]
        for index,(key,title,description) in enumerate(items):
            y=top+s(112)+index*s(82)
            box=pg.Rect(left,y,width,s(66));self.landing_buttons[key]=box
            primary=index==self.landing_selected
            pg.draw.rect(d.screen,(38,121,111) if primary else (29,42,60),box,border_radius=s(7))
            pg.draw.rect(d.screen,(130,220,240) if primary else (66,82,102),box,2,border_radius=s(7))
            label(title,left+s(18),y+s(10))
            label(description,left+s(18),y+s(39),(185,202,216),True)
        label('Keyboard: Up/Down selects  •  Enter opens  •  P = previous runs  •  Esc = exit',
              left,top+s(540),(160,178,200),True)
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

    def activate_landing(self,action):
        if action=='new':
            self.screen='setup'
        elif action=='previous':
            self.open_history()
        elif action=='advanced':
            self.open_advanced()
        elif action=='results':
            from results_analysis import write_dashboard
            import webbrowser
            path=write_dashboard(getattr(self.args,'output',Path(__file__).parent/'saves'))
            if not getattr(self.args,'windowed',False):self.display.pg.display.iconify()
            webbrowser.open(path.resolve().as_uri())
        elif action=='quit':
            self.cancelled=True

    def draw(self):
        if self.screen=='landing':
            return self.draw_landing()
        d, pg = self.display, self.display.pg
        s=d.px
        d.screen.fill((12,18,28))
        width = min(s(820), d.width-s(40))
        left = (d.width-width)//2
        top = max(s(10), (d.height-s(690))//2)

        def label(text, x, y, color=(225,232,243)):
            d.screen.blit(d.ui_font.render(text, True, color), (x,y))

        label('NEW RUN SETUP', left, top)
        label('1  Choose a mode and strategy', left, top+s(35), (160,178,200))
        self.controls = {}
        problem=self.mode_problem(self.mode)
        preference_enabled=self.mode in ('adaptive','whole_screen')
        pace_enabled=self.mode=='adaptive'
        wall=self.mode=='wall_break'
        self.mode_buttons={}
        descriptions={'adaptive':('Expand from','successful regions.'),
                      'wall_break':('Clear a visible','board with answers.'),
                      'whole_screen':('Measure across','the whole screen.')}
        button_width=(width-s(20))//3
        for i,mode in enumerate(NEW_RUN_MODES):
            x=left+i*(button_width+s(10))
            box=pg.Rect(x,top+s(60),button_width,s(38));self.mode_buttons[mode]=box
            enabled=mode in self.visible_modes() and not self.mode_problem(mode)
            color=(38,121,111) if mode==self.mode else (35,75,100) if enabled else (24,34,47)
            pg.draw.rect(d.screen,color,box,border_radius=s(7))
            title=MODES[mode]
            font=d.ui_font if d.ui_font.size(title)[0]<=box.width-s(12) else d.small_font
            surface=font.render(title,True,(225,232,243) if enabled else (110,124,140))
            d.screen.blit(surface,surface.get_rect(center=box.center))
            for j,line in enumerate(descriptions[mode]):
                d.screen.blit(d.small_font.render(line,True,(160,178,200)),
                              (x+s(4),top+s(101)+j*s(17)))
        for key,text,x,y,w,enabled in [
            ('wall_difficulty' if wall else 'preference',
             'Difficulty: '+self.wall_difficulty.title()+'  v' if wall else
             'Coverage: '+PREFERENCE_LABELS[self.preference]+'  v'
             if preference_enabled else 'Coverage: selected by mode',left,top+s(143),(width-s(20))//2,preference_enabled or wall),
            ('pace','Expansion: '+PACE_LABELS[self.pace]+'  v'
             if pace_enabled else 'Expansion: not applicable',left+(width+s(20))//2,top+s(143),(width-s(20))//2,pace_enabled)
        ]:
            box=pg.Rect(x,y,w,s(40)); self.controls[key]=box
            pg.draw.rect(d.screen,(35,75,100) if enabled else (24,34,47),box,border_radius=s(7))
            label(text,x+s(12),y+s(10),(225,232,243) if enabled else (110,124,140))
        if problem:
            label('Not available on this screen. Try a smaller question size.',left,top+s(184),(255,160,140))
        else:
            label(rule_summary(self.wall_difficulty) if wall else MODE_DESCRIPTIONS.get(self.mode,'Build a map between saved measurements.'),
                  left,top+s(184),(160,210,200))
        label('2  Choose how exposure is set',left,top+s(211),(160,178,200))
        self.toggle = pg.Rect(left, top+s(238), width-s(210), s(40))
        pg.draw.rect(d.screen, (35,75,100), self.toggle, border_radius=s(7))
        label(('Fixed exposure  [selected]' if self.skip_practice else
               'Calibrate exposure  [selected — recommended]'),left+s(16),top+s(248))
        label('Click to switch',left+width-s(330),top+s(248),(160,178,200))
        self.advanced_button=pg.Rect(left+width-s(195),top+s(238),s(195),s(40))
        pg.draw.rect(d.screen,(35,75,100),self.advanced_button,border_radius=s(7))
        label('Customize',self.advanced_button.x+s(12),top+s(248))
        label('3  Run details',left,top+s(282),(160,178,200))
        titles=['Player name','Exposure (milliseconds)','Measured questions','Square size (pixels, 16 minimum)' if self.mode=='wall_break' else 'Neighbor spacing (pixels)']
        self.boxes={}
        if wall and self.active=='questions':self.active='spacing'
        for i,(key,title) in enumerate(self.visible_fields()):
            y = top+s(306)+(i//2)*s(78)
            x = left+(i%2)*((width+s(20))//2)
            label(titles[[key for key,_ in self.fields].index(key)], x, y)
            field_width=(width-s(20))//2
            box = pg.Rect(x, y+s(27), field_width-s(100) if key=='exposure' else field_width, s(40))
            self.boxes[key] = box
            pg.draw.rect(d.screen, (29,42,60), box, border_radius=s(5))
            pg.draw.rect(d.screen, (90,185,215) if self.active == key else (66,82,102), box, 2, border_radius=s(5))
            label(self.values[key], x+s(12), y+s(36))
            if key=='exposure':
                self.reset_exposure=pg.Rect(x+field_width-s(90),y+s(27),s(90),s(40))
                pg.draw.rect(d.screen,(35,75,100),self.reset_exposure,border_radius=s(5))
                label('Default',self.reset_exposure.x+s(8),y+s(36))
        if wall:
            try:
                from stimulus_preview import draw_square_preview
                draw_square_preview(d,pg.Rect(left+(width+s(20))//2,top+s(382),
                                              (width-s(20))//2,s(72)),self.advanced,int(self.values['spacing']))
            except ValueError:pass
        note = ('Fixed exposure stays unchanged for the entire run.' if self.skip_practice else
                'Calibration tests center and peripheral performance; the fixed value is unused.')
        if self.mode=='refine': note='Saved exposure and question settings are preserved.'
        if not self.monitor_id:note='Display not identified: exposure cannot be remembered for this monitor.'
        label(note, left, top+s(463), (160,178,200))
        try:
            preview=plan_summary(self.mode,d.width,d.height,self.text_size,int(self.values['questions']),self.preference,self.pace)
        except ValueError:
            preview=(problem or 'Enter a valid even question budget to preview coverage.','')
        if wall:
            preview=(f'{self.wall_difficulty.title()}: '+rule_summary(self.wall_difficulty),
                     'No question limit. Clear the board to finish; pause and continue anytime.')
        label('REVIEW',left,top+s(496),(160,178,200))
        for i,line in enumerate(preview):label(line,left,top+s(524)+i*s(26),(160,210,200))
        self.suggestion_boxes={}
        suggestion=self.size_suggestion()
        if suggestion:
            font=suggestion['font_size']
            for i,(key,text,fill) in enumerate((('apply',f'Use {font} px text',(38,121,111)),
                                                 ('keep',f'Keep {self.advanced["font_size"]} px',(36,59,83)))):
                box=pg.Rect(left+width-s(330)+i*s(170),top+s(574),s(160),s(36));self.suggestion_boxes[key]=box
                pg.draw.rect(d.screen,fill,box,border_radius=s(6))
                label(text,box.x+s(12),box.y+s(8))
        if self.error:
            label(self.error, left, top+s(581), (255,160,140))
        elif suggestion:
            label(f'Suggested for {d.width}x{d.height}:',left,top+s(581),(160,210,200))
        else:
            label('Z means zero. No Z+Z questions; answer with 1-9.',left,top+s(581),(160,178,200))
        action_width=(width-s(160))//2
        self.start = pg.Rect(left, top+s(615), action_width, s(48))
        self.load_point = pg.Rect(left+action_width+s(10),top+s(615),action_width,s(48))
        self.quit = pg.Rect(left+width-s(130), top+s(615), s(130), s(48))
        pg.draw.rect(d.screen,(38,121,111),self.start,border_radius=s(7))
        pg.draw.rect(d.screen,(35,75,100),self.load_point,border_radius=s(7))
        pg.draw.rect(d.screen,(66,55,65),self.quit,border_radius=s(7))
        label('Start run',self.start.x+s(18),self.start.y+s(14))
        load_label='Load starting point'
        if d.ui_font.size(load_label)[0]>self.load_point.width-s(24):load_label='Load point'
        label(load_label,self.load_point.x+s(12),self.load_point.y+s(14))
        label('Back',self.quit.x+s(18),self.quit.y+s(14))
        self.history = pg.Rect(left,top+s(615),width,0)
        label('Tab: fields. Enter: start. Ctrl+L: load point. Esc: main menu.',
              left,top+s(676),(160,178,200))
        pg.display.flip()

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
            save_preferences(self.preferences_path,self.values['name'],self.advanced,self.key_bindings,self.app_settings)
            from advanced_settings import live_features_active
            if not live_features_active(self.app_settings):
                from live_dashboard import stop_live_dashboards
                stop_live_dashboards()
                self.display.live_dashboard_url=None
            self.display.configure(result)
            sizes=stimulus_sizes(self.display.font,self.advanced)
            self.text_size=max(w for w,h in sizes),max(h for w,h in sizes)

    def handle(self,event):
        if self.screen=='landing':
            self.handle_landing(event)
            return
        pg = self.display.pg
        if event.type == pg.QUIT:
            self.cancelled=True
        elif event.type == pg.KEYDOWN and event.key == pg.K_ESCAPE:
            if self.screen=='setup':
                self.screen='landing'
            else:
                self.cancelled=True
        elif event.type == pg.MOUSEBUTTONDOWN and event.button == 1:
            suggestion_answer=next((key for key,box in self.suggestion_boxes.items() if box.collidepoint(event.pos)),None)
            if suggestion_answer:
                self.answer_size_suggestion(suggestion_answer=='apply')
                self.error=''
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
                self.screen='landing'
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
                if event.key==pg.K_UP: index=(index-2)%len(keys)
                elif event.key==pg.K_DOWN: index=(index+2)%len(keys)
                elif event.key==pg.K_LEFT: index=(index-1)%len(keys)
                else: index=(index+1)%len(keys)
                self.active=keys[index]
                self.replace=True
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
                self.draw()
                for event in pg.event.get():
                    self.handle(event)
                self.display.clock.tick(60)
            return self.result
        finally:
            save_preferences(self.preferences_path,self.values['name'],self.advanced,self.key_bindings)
            pg.mouse.set_visible(False)
