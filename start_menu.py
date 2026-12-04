"""Mouse and keyboard setup for a new game; no session is written until Start."""
from pathlib import Path
from app_version import VERSION, BUILD_DATE
from interface_settings import interface_features
from game_core import adaptive_layout, question_text, stimulus_sizes
from sampling_modes import PREFERENCE_LABELS, PACE_LABELS, plan_summary, whole_screen_plan
from advanced_settings import AdvancedMenu, DEFAULTS, DEFAULT_KEY_BINDINGS
from wall_break import DIFFICULTIES, rule_summary
from player_settings import load_preferences,save_preferences,load_app_settings,ADVANCED_FIELDS

MODES = {'adaptive':'Expand from center', 'whole_screen':'Whole screen', 'refine':'Refine previous map', 'wall_break':'Wall Break'}
NEW_RUN_MODES = ('adaptive','whole_screen','wall_break')
MODE_DESCRIPTIONS = {
    'adaptive': 'Build a map outward from successful regions.',
    'whole_screen': 'Distribute measurements across the entire screen.',
    'wall_break': 'Clear a visible board by answering correctly.',
}


def validate_settings(values, skip_practice, timeout_ms, width, height, text_size, adaptive=True):
    name = values['name'].strip() or 'player'
    try:
        exposure = int(values['exposure'])
        questions = int(values['questions'])
        spacing = int(values['spacing'])
    except ValueError:
        raise ValueError('Exposure, question budget, and spacing must be whole numbers.')
    if not 1 <= exposure <= timeout_ms:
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
        self.display.key_bindings=self.key_bindings
        self.values = dict(name=args.name, exposure=str(args.exposure_ms or 200),
                           questions=str(args.questions), spacing=str(args.spacing))
        self.skip_practice = args.skip_practice
        self.advanced={**DEFAULTS,**getattr(args,'advanced',{})}
        if args.name in ('player','',None):self.values['name']=remembered.get('name','player')
        for key in ADVANCED_FIELDS:
            if key in remembered:self.advanced[key]=remembered[key]
        self.mode = getattr(args,'sampling','adaptive')
        if self.mode == 'uniform': self.mode = 'whole_screen'
        self.preference = getattr(args,'sampling_preference','balanced')
        self.pace = getattr(args,'expansion_pace','balanced')
        self.wall_difficulty = getattr(args,'wall_difficulty','easy')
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
        self.landing_actions = ('new','previous','advanced','results','quit')
        self.landing_selected = 0

    def draw_landing(self):
        d, pg = self.display, self.display.pg
        d.screen.fill((12,18,28))
        width=min(720,d.width-40)
        left=(d.width-width)//2
        top=max(40,(d.height-610)//2)

        def label(text,x,y,color=(225,232,243),small=False):
            font=d.ui_font if small else d.font
            d.screen.blit(font.render(text,True,color),(x,y))

        label('VISUAL AREA NUMBER GAME',left,top)
        label('Measure peripheral visual performance with brief arithmetic tasks.',
              left,top+48,(160,178,200),True)
        label('Interface: '+self.app_settings['interface_preset'].title()+'  ·  Change in Customize > Interface',
              left,top+78,(160,178,200),True)
        self.landing_buttons={}
        items=[
            ('new','Start a new run','Choose a mode, exposure, and question budget.'),
            ('previous','Continue a saved run','Resume, extend, or fill gaps in a previous session.'),
            ('advanced','Customize','Change timing, appearance, and physical-display notes.'),
            ('results','Results & analysis' if interface_features(self.app_settings)['analysis'] else 'Results',
             'Review saved results and heatmaps.'),
            ('quit','Exit','Close the application.'),
        ]
        for index,(key,title,description) in enumerate(items):
            y=top+112+index*82
            box=pg.Rect(left,y,width,66);self.landing_buttons[key]=box
            primary=index==self.landing_selected
            pg.draw.rect(d.screen,(38,121,111) if primary else (29,42,60),box,border_radius=7)
            pg.draw.rect(d.screen,(130,220,240) if primary else (66,82,102),box,2,border_radius=7)
            label(title,left+18,y+10)
            label(description,left+18,y+39,(185,202,216),True)
        label('Keyboard: Up/Down selects  •  Enter opens  •  P = previous runs  •  Esc = exit',
              left,top+540,(160,178,200),True)
        version_font=pg.font.Font(None,20)
        version=version_font.render(f'v{VERSION}  |  {BUILD_DATE}',True,(115,133,153))
        d.screen.blit(version,version.get_rect(bottomright=(d.width-20,d.height-16)))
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
        d.screen.fill((12,18,28))
        width = min(820, d.width-40)
        left = (d.width-width)//2
        top = max(10, (d.height-690)//2)

        def label(text, x, y, color=(225,232,243)):
            d.screen.blit(d.ui_font.render(text, True, color), (x,y))

        label('NEW RUN SETUP', left, top)
        label('1  Choose a mode and strategy', left, top+35, (160,178,200))
        self.controls = {}
        mode_name=MODES[self.mode]
        if not interface_features(self.app_settings)['play' if self.mode=='wall_break' else 'measurement']:
            mode_name+=' (current selection retained)'
        if self.mode not in NEW_RUN_MODES:
            mode_name='Expand from center'
        preference_enabled=self.mode in ('adaptive','whole_screen')
        pace_enabled=self.mode=='adaptive'
        wall=self.mode=='wall_break'
        for key,text,x,y,w,enabled in [
            ('mode',mode_name+'  v',left,top+67,width,True),
            ('wall_difficulty' if wall else 'preference',
             'Difficulty: '+self.wall_difficulty.title()+'  v' if wall else
             'Coverage: '+PREFERENCE_LABELS[self.preference]+'  v'
             if preference_enabled else 'Coverage: selected by mode',left,top+113,(width-20)//2,preference_enabled or wall),
            ('pace','Expansion: '+PACE_LABELS[self.pace]+'  v'
             if pace_enabled else 'Expansion: not applicable',left+(width+20)//2,top+113,(width-20)//2,pace_enabled)
        ]:
            box=pg.Rect(x,y,w,40); self.controls[key]=box
            pg.draw.rect(d.screen,(35,75,100) if enabled else (24,34,47),box,border_radius=7)
            label(text,x+12,y+10,(225,232,243) if enabled else (110,124,140))
        label(rule_summary(self.wall_difficulty) if wall else MODE_DESCRIPTIONS.get(self.mode,'Build a map between saved measurements.'),
              left,top+158,(160,210,200))
        label('2  Choose how exposure is set',left,top+189,(160,178,200))
        self.toggle = pg.Rect(left, top+218, width-210, 40)
        pg.draw.rect(d.screen, (35,75,100), self.toggle, border_radius=7)
        label(('Fixed exposure  [selected]' if self.skip_practice else
               'Calibrate exposure  [selected — recommended]'),left+16,top+228)
        label('Click to switch',left+width-330,top+228,(160,178,200))
        self.advanced_button=pg.Rect(left+width-195,top+218,195,40)
        pg.draw.rect(d.screen,(35,75,100),self.advanced_button,border_radius=7)
        label('Customize',self.advanced_button.x+12,top+228)
        label('3  Run details',left,top+273,(160,178,200))
        titles=['Player name','Exposure (milliseconds)','Measured questions','Square size (pixels, minimum)' if self.mode=='wall_break' else 'Neighbor spacing (pixels)']
        self.boxes={}
        if wall and self.active=='questions':self.active='spacing'
        for i,(key,title) in enumerate(self.visible_fields()):
            y = top+300+(i//2)*78
            x = left+(i%2)*((width+20)//2)
            label(titles[[key for key,_ in self.fields].index(key)], x, y)
            box = pg.Rect(x, y+27, (width-20)//2, 40)
            self.boxes[key] = box
            pg.draw.rect(d.screen, (29,42,60), box, border_radius=5)
            pg.draw.rect(d.screen, (90,185,215) if self.active == key else (66,82,102), box, 2, border_radius=5)
            label(self.values[key], x+12, y+36)
        note = ('Fixed exposure stays unchanged for the entire run.' if self.skip_practice else
                'Calibration tests center and peripheral performance; the fixed value is unused.')
        if self.mode=='refine': note='Saved exposure and question settings are preserved.'
        label(note, left, top+463, (160,178,200))
        try:
            preview=plan_summary(self.mode,d.width,d.height,self.text_size,int(self.values['questions']),self.preference,self.pace)
        except ValueError:
            preview=('Enter a valid even question budget to preview coverage.','')
        if wall:
            preview=(f'{self.wall_difficulty.title()}: '+rule_summary(self.wall_difficulty),
                     'No question limit. Clear the board to finish; pause and continue anytime.')
        label('REVIEW',left,top+496,(160,178,200))
        for i,line in enumerate(preview):label(line,left,top+524+i*26,(160,210,200))
        if self.error:
            label(self.error, left, top+581, (255,160,140))
        else:
            label('Z means zero. No Z+Z questions; answer with 1-9.',left,top+581,(160,178,200))
        self.start = pg.Rect(left, top+615, width-150, 48)
        self.quit = pg.Rect(left+width-130, top+615, 130, 48)
        pg.draw.rect(d.screen,(38,121,111),self.start,border_radius=7)
        pg.draw.rect(d.screen,(66,55,65),self.quit,border_radius=7)
        label('Start run',self.start.x+18,self.start.y+14)
        label('Back',self.quit.x+18,self.quit.y+14)
        self.history = pg.Rect(left,top+615,width,0)
        label('Click to edit. Tab switches fields. Enter starts. Esc returns to the main menu.',
              left,top+676,(160,178,200))
        pg.display.flip()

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
                if settings['spacing']<1:raise ValueError('Square size must be positive.')
                board_layout(self.display.width,self.display.height,*self.text_size,settings['spacing'])
            settings.update(sampling=self.mode,sampling_preference=self.preference,expansion_pace=self.pace,advanced=self.advanced.copy())
            if self.mode=='wall_break':
                settings['wall_difficulty']=self.wall_difficulty
                settings.pop('questions',None)
            save_preferences(self.preferences_path,settings['name'],self.advanced,self.key_bindings)
            self.result=settings
        except ValueError as error:
            self.error = str(error)

    def open_history(self,extra=None):
        from previous_runs import PreviousRuns
        history=PreviousRuns(self.display,getattr(self.args,'output',Path(__file__).parent/'saves'))
        if extra is not None:history.extra=str(extra)
        self.result=history.show()
        self.cancelled=history.closed

    def open_advanced(self):
        from advanced_settings import AdvancedMenu
        menu=AdvancedMenu(self.display,self.advanced,self.key_bindings,self.app_settings)
        result=menu.show()
        self.cancelled=menu.closed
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
            if self.history.collidepoint(event.pos):
                self.open_history()
            elif self.advanced_button.collidepoint(event.pos):
                self.open_advanced()
            elif any(box.collidepoint(event.pos) for box in self.controls.values()):
                for key,box in self.controls.items():
                    if not box.collidepoint(event.pos):continue
                    if key=='pace' and self.mode!='adaptive':continue
                    if key=='preference' and self.mode in ('refine','wall_break'):continue
                    options=(list(DIFFICULTIES) if key=='wall_difficulty' else self.visible_modes() if key=='mode' else
                             list({'preference':PREFERENCE_LABELS,'pace':PACE_LABELS}[key]))
                    setattr(self,key,options[(options.index(getattr(self,key))+1)%len(options)])
                    self.error=''
            elif self.toggle.collidepoint(event.pos):
                self.skip_practice = not self.skip_practice
                self.error = ''
            elif self.start.collidepoint(event.pos):
                self.submit()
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
            elif event.key == pg.K_a and getattr(event,'mod',0) & pg.KMOD_CTRL:
                self.replace = True
            elif event.key == pg.K_BACKSPACE:
                self.values[self.active] = '' if self.replace else self.values[self.active][:-1]
                self.replace = False
            else:
                text = getattr(event,'unicode','')
                if text and text.isprintable() and (self.active == 'name' or text.isascii() and text.isdigit()):
                    base = '' if self.replace else self.values[self.active]
                    self.values[self.active] = (base+text)[:40 if self.active == 'name' else 6]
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
