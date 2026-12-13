"""Saved stimulus settings and an editable, reversible advanced-settings panel."""
from menu_theme import BG, TEAL, MUTED, card
import re

DEFAULTS=dict(calibration_min_ms=150,minimum_frames=2,calibration_radius_px=96,
              font_size=32,fit_text_to_square=False,fit_font_min=4,fit_font_max=512,background_hex='#0C121C',text_hex='#F5F5F5',fixation_hex='#788291',
              fixation_size_px=5,
              wall_crack_hex='#56616B',wall_crack_opacity=100,viewing_distance_cm='',monitor_width_cm='',
              auto_pause_every=48,operations="+",delay_mode="auto",delay_ms=500,
              timing_check="relaxed")
FIELDS=[('calibration_min_ms','Calibration floor (ms; below 150 is opt-in)'),
        ('minimum_frames','Minimum calibration frames'),
        ('calibration_radius_px','Calibration distance (pixels)'),
        ('auto_pause_every','Auto pause every N questions (0 = never)'),
        ('font_size','Question font size (pixels)'),
        ('background_hex','Background #RRGGBB'),('text_hex','Question text #RRGGBB'),
        ('fixation_hex','Center marker #RRGGBB'),('fixation_size_px','Center marker arm length (pixels)'),
        ('wall_crack_hex','Wall break crack #RRGGBB'),
        ('wall_crack_opacity','Crack opacity % (0 hidden, 100 solid)'),
        ('viewing_distance_cm','Viewing distance (cm, optional)'),
        ('monitor_width_cm','Visible screen width (cm, optional)'),
        ('delay_ms','Fixed delay before question (ms)')]


def validate(values):
    result={**DEFAULTS,**values}
    for key,lo,hi in [('calibration_min_ms',1,150),('minimum_frames',1,10),
                       ('calibration_radius_px',16,1000),('font_size',16,256),('fixation_size_px',2,200),
                       ('wall_crack_opacity',0,100),('auto_pause_every',0,500),('delay_ms',0,5000)]:
        try:result[key]=int(result[key])
        except (ValueError,TypeError):raise ValueError(f'{dict(FIELDS)[key]} must be a whole number.')
        if not lo<=result[key]<=hi:raise ValueError(f'{dict(FIELDS)[key]}: enter {lo}-{hi}.')
    for key in ('fit_font_min','fit_font_max'):
        try:result[key]=int(result[key])
        except (ValueError,TypeError):raise ValueError('Fit font limits must be whole numbers.')
        if not 4<=result[key]<=1024:raise ValueError('Fit font limits must be 4-1024 pixels.')
    if result['fit_font_min']>result['fit_font_max']:
        raise ValueError('Minimum fit font size must not exceed maximum.')
    result['fit_text_to_square']=str(result['fit_text_to_square']).lower()=='true'
    for key in ('background_hex','text_hex','fixation_hex','wall_crack_hex'):
        color=str(result[key]).strip()
        if not re.fullmatch(r'#?[0-9a-fA-F]{6}',color):raise ValueError('Colors need six hex digits, such as #F5F5F5.')
        result[key]='#'+color.lstrip('#').upper()
    if result['background_hex'] in (result['text_hex'],result['fixation_hex']):
        raise ValueError('Text and center marker colors must differ from the background.')
    for key in ('viewing_distance_cm','monitor_width_cm'):
        value=str(result[key]).strip()
        if value:
            try:number=float(value)
            except ValueError:raise ValueError('Physical dimensions must be positive numbers or blank.')
            if not 1<=number<=500:raise ValueError('Physical dimensions must be between 1 and 500 cm.')
            result[key]=number
        else:result[key]=''
    if result['delay_mode'] not in ('auto','fixed'):
        raise ValueError('Question delay mode must be Auto or Fixed.')
    if result['timing_check'] not in ('relaxed','strict'):
        raise ValueError('Timing check must be Relaxed or Strict.')
    operations=str(result['operations']).replace(' ','')
    if not operations or any(op not in '+-*/' for op in operations):
        raise ValueError('Select at least one arithmetic operation.')
    result['operations']=''.join(op for op in '+-*/' if op in operations)
    return result


def question_delay_ms(settings, exposure_ms):
    """Auto is the default in every mode; Fixed is an explicit override."""
    return 2*exposure_ms if settings.get('delay_mode','auto')=='auto' else settings.get('delay_ms',500)


KEY_ACTIONS=[(f'answer_{n}',f'Answer {n}') for n in range(1,10)]+[('pause','Pause'),('heatmap','Heatmap')]
DEFAULT_KEY_BINDINGS={**{f'answer_{n}':letter for n,letter in zip(range(1,10),'zxcasdqwe')},'pause':'p','heatmap':'h'}


def validate_key_bindings(bindings):
    if not isinstance(bindings,dict):raise ValueError('Key mappings must be saved as an object.')
    names=dict(KEY_ACTIONS);result={}
    for action in names:
        letter=str(bindings.get(action,DEFAULT_KEY_BINDINGS[action])).strip().lower()
        if len(letter)!=1 or not 'a'<=letter<='z':raise ValueError(f'{names[action]} must be a single letter key A-Z.')
        result[action]=letter
    used={}
    for action in names:
        letter=result[action]
        if letter in used:raise ValueError(f'{letter.upper()} is already used for {names[used[letter]]}.')
        used[letter]=action
    for action in ('pause','heatmap'):
        if result[action] in ('m','q'):raise ValueError(f'{result[action].upper()} is reserved for the pause menu.')
    return result


def key_label(bindings,action):
    return bindings[action].upper()


# Re-export app preferences for existing callers; these never enter session settings.
from interface_settings import (APP_DEFAULTS,LIVE_FEATURE_CHOICES,DETAIL_LEVELS,
    FEATURE_LABELS,INTERFACE_PRESETS,validate_app_settings,interface_features,
    select_interface_preset,live_features_active,live_features_status,
    EXPERIENCE_PROFILES,QUICK_CONTINUE_CHOICES,select_experience_profile)
from ui_scale import available_scale_choices


def rgb(color):
    return tuple(int(color[i:i+2],16) for i in (1,3,5))


class AdvancedMenu:
    def __init__(self,display,settings,key_bindings=None,app_settings=None):
        self.display=display;self.values={k:str(v) for k,v in {**DEFAULTS,**settings}.items()}
        self.key_bindings=dict(DEFAULT_KEY_BINDINGS if key_bindings is None else key_bindings)
        self.app=validate_app_settings(app_settings)
        from input_actions import DEFAULT_CONTROLLER_BINDINGS
        self.controller_bindings=dict(getattr(getattr(display,"inputs",None),"bindings",DEFAULT_CONTROLLER_BINDINGS))
        self.active='font_size';self.replace=True;self.result=None;self.back=False;self.closed=False
        self.error='';self.boxes={};self.tab='Appearance'

    tabs = ('Interface','Text','Appearance','Timing','Questions','Pacing','Display','Controls','Live')
    tab_fields = {'Text': [('font_size','Fixed question font (pixels)'),('fit_font_min','Minimum fitted font (pixels)'),('fit_font_max','Maximum fitted font (pixels)')], 'Appearance': FIELDS[4:11], 'Timing': FIELDS[:4],
                  'Questions': [], 'Display': FIELDS[11:13], 'Pacing': FIELDS[13:], 'Controls': [], 'Live': [], 'Interface': []}
    app_rows = (('live_features','Live updates',LIVE_FEATURE_CHOICES,
                 'Auto / On updates live views during runs. Off stops all live workers.'),
                ('streaming_tools','Sharing tools',(False,True),
                 'Shows sharing and OBS setup. This does not enable live updates.'),
                ('detail_level','Detail level',DETAIL_LEVELS,
                 'How much analysis the results page opens with. Changeable there too.'))

    def visible_tabs(self):
        features=interface_features(self.app)
        return [tab for tab in self.tabs if features['technical'] or tab not in ('Timing','Display')]

    def cycle_override(self,key):
        overrides=self.app['feature_overrides']
        if key not in overrides:overrides[key]=True
        elif overrides[key]:overrides[key]=False
        else:del overrides[key]

    def cycle_experience(self):
        current=self.app['experience_profile']
        index=EXPERIENCE_PROFILES.index(current) if current in EXPERIENCE_PROFILES else -1
        self.app=select_experience_profile(self.app,EXPERIENCE_PROFILES[(index+1)%len(EXPERIENCE_PROFILES)])

    def cycle_quick_continue(self):
        self.app['quick_continue']=QUICK_CONTINUE_CHOICES[(QUICK_CONTINUE_CHOICES.index(self.app['quick_continue'])+1)%len(QUICK_CONTINUE_CHOICES)]

    def cycle_app(self,key):
        for name,_,choices,_ in self.app_rows:
            if name==key:
                self.app[key]=choices[(choices.index(self.app[key])+1)%len(choices)]
                if key=='detail_level':
                    self.app['feature_overrides'].update(analysis=self.app[key]!='simple',
                                                         technical=self.app[key]=='research')

    def cycle_ui_scale(self):
        choices=available_scale_choices(self.display.width,self.display.height)
        current=self.app['ui_scale']
        # A saved choice this screen cannot show (such as one from another monitor) restarts at Auto.
        self.app['ui_scale']=choices[(choices.index(current)+1)%len(choices)] if current in choices else choices[0]
        self.sync_ui_scale()

    def sync_ui_scale(self):
        # Applied immediately so the choice can be judged; the caller restores it on Cancel.
        if hasattr(self.display,'set_ui_scale'):self.display.set_ui_scale(self.app['ui_scale'])

    def select_tab(self,tab):
        self.tab=tab
        fields=self.tab_fields[tab]
        self.active=fields[0][0] if fields else None
        self.replace=True

    def draw(self):
        d,pg=self.display,self.display.pg
        s=d.px
        if self.tab not in self.visible_tabs():self.select_tab('Interface')
        d.screen.fill(BG)
        left,top=(d.width-s(900))//2,max(s(8),(d.height-s(620))//2)
        def label(text,x,y,color=(225,232,243)):
            d.screen.blit(d.ui_font.render(text,True,color),(x,y))
        d.screen.blit(d.title_font.render(getattr(self,'title','Customize'),True,TEAL),(left,top))
        label(getattr(self,'subtitle','Choose a section. Apply saves your changes; Cancel keeps your previous settings.'),left,top+s(36),(160,178,200))
        self.buttons={};self.boxes={}
        tab_width=s(900)//len(self.visible_tabs())
        for i,tab in enumerate(self.visible_tabs()):
            box=pg.Rect(left+i*tab_width,top+s(78),tab_width-s(6),s(42));self.buttons['tab:'+tab]=box
            card(d,box,selected=tab==self.tab)
            font=d.ui_font if d.ui_font.size(tab)[0]<=box.width-s(12) else d.small_font
            title=font.render(tab,True,TEAL if tab==self.tab else MUTED)
            d.screen.blit(title,title.get_rect(center=box.center))
        if self.tab=='History':
            from question_history import draw_history
            draw_history(self,left,top)
        fields=self.tab_fields[self.tab]
        if not interface_features(self.app)['play']:
            fields=[(k,t) for k,t in fields if not k.startswith('wall_crack')]
        # Seven fields would run into the preview, so the rows pack closer together.
        pitch=74 if self.tab=='Wall' else 72 if len(fields)>6 else 85
        for i,(key,title) in enumerate(fields):
            x=left+(i%2)*s(460);y=top+s(155)+(i//2)*s(pitch)
            label(title,x,y,MUTED)
            box=pg.Rect(x,y+s(28),s(440),s(38));self.boxes[key]=box
            card(d,box,selected=key==self.active,enabled=not (key=='font_size' and self.values.get('fit_text_to_square')=='True'))
            disabled=key=='font_size' and self.values.get('fit_text_to_square')=='True'
            label('Auto-fit enabled' if disabled else self.values[key],x+s(10),y+s(36),(110,124,140) if disabled else (225,232,243))
        if self.tab=='Interface':
            box=pg.Rect(left,top+s(140),s(440),s(42));self.buttons['experience']=box
            card(d,box)
            label('Experience: '+(self.app['experience_profile'].title() or 'Choose')+'   [G]',box.x+s(12),box.y+s(10))
            box=pg.Rect(left+s(460),top+s(140),s(440),s(42));self.buttons['quick_continue']=box
            card(d,box)
            value=self.app['quick_continue']
            label('Quick continue: '+('Auto (Gamer only)' if value=='auto' else value.title())+'   [C]',box.x+s(12),box.y+s(10))
            box=pg.Rect(left,top+s(196),s(440),s(42));self.buttons['preset']=box
            card(d,box)
            label('Preset: '+self.app['interface_preset'].title()+'   [P]',box.x+s(12),box.y+s(10))
            box=pg.Rect(left+s(460),top+s(196),s(440),s(42));self.buttons['ui_scale']=box
            card(d,box)
            setting=self.app['ui_scale']
            effective=f'{round(d.ui_scale*100)}%'
            label('Menu size: '+(f'Auto ({effective})' if setting=='auto' else effective)+'   [U]',box.x+s(12),box.y+s(10))
            label('Experience sets menu and new-run defaults. Overrides: keys 1-4.',left,top+s(255),(160,178,200))
            features=interface_features(self.app)
            for i,(key,title) in enumerate(FEATURE_LABELS.items()):
                x=left+(i%2)*s(460);y=top+s(290)+(i//2)*s(60)
                box=pg.Rect(x,y,s(440),s(48));self.buttons['feature:'+key]=box
                override=self.app['feature_overrides'].get(key)
                state=('Show' if override else 'Hide') if override is not None else 'Preset'
                card(d,box,selected=features[key])
                label(f'{i+1}  {title}: {state}',x+s(12),y+s(8))
                d.screen.blit(d.small_font.render('Visible' if features[key] else 'Hidden',True,MUTED),(x+s(12),y+s(28)))
            for i,(key,title) in enumerate((('all_features','Show all features'),('reset_features','Use preset defaults'))):
                box=pg.Rect(left+i*s(460),top+s(410),s(440),s(40));self.buttons[key]=box
                card(d,box);label(title,box.x+s(12),box.y+s(10))
            box=pg.Rect(left,top+s(455),s(900),s(42));self.buttons['show_intro']=box
            card(d,box)
            label(('[x] ' if self.app['show_intro'] else '[ ] ')+'Show pre-game instructions (new and continued games)   [I]',box.x+s(12),box.y+s(10))
        if self.tab=='Timing':
            box=pg.Rect(left,top+s(340),s(900),s(42));self.buttons['timing_check']=box
            card(d,box)
            label('Timing check: '+self.values['timing_check'].title()+'   [T]',box.x+s(12),box.y+s(10))
            label('Relaxed: flags only clear failures, such as a skipped refresh or an exposure over a frame off.',left,top+s(395))
            label('Strict: also flags unverified refresh sync and any jitter in the refresh cadence.',left,top+s(430))
            label('Flagged trials stay recorded; strict can flag every trial on displays that cannot verify sync.',left,top+s(465),(160,178,200))
        if self.tab=='Pacing':
            box=pg.Rect(left,top+s(255),s(900),s(42));self.buttons['delay_mode']=box
            card(d,box)
            label('Delay mode: '+self.values['delay_mode'].title()+'   [M]',box.x+s(12),box.y+s(10))
            label('Auto: twice the planned exposure (150 ms -> 300 ms; 250 ms -> 500 ms).',left,top+s(325))
            label('Fixed: use the delay above, from 0 to 5000 ms. Auto ignores this value.',left,top+s(365))
            label('Box resizing approximates cleared areas; cracks and mistake counts reset.' if 'wall_spacing' in self.values else
                  ('Exposure changes only when you apply the value above.' if 'warning_exposure' in self.values else
                   'Applies before every question, including calibration. Exposure stays unchanged.'),left,top+s(405))
            label('Key release, saving and display synchronization can add time.',left,top+s(445),(160,178,200))
        if self.tab=='Questions':
            label('Choose the operations to mix. Every answer is an integer from 1 to 9.',left,top+s(145))
            for i,(op,name) in enumerate(zip('+-*/',('Addition +','Subtraction -','Multiplication ×','Division ÷'))):
                box=pg.Rect(left,top+s(195)+i*s(55),s(440),s(42));self.buttons['op:'+op]=box
                card(d,box,selected=op in self.values['operations'])
                label(('[x] ' if op in self.values['operations'] else '[ ] ')+name,box.x+s(12),box.y+s(10))
            label('Answers are balanced first. Z means zero; Z+Z is never used.',left,top+s(435),(160,178,200))
        if self.tab=='Controls':
            box=pg.Rect(left,top+s(170),s(440),s(48));self.buttons['keys']=box
            card(d,box)
            label('Edit key mappings... [K]',box.x+s(12),box.y+s(12))
            box=pg.Rect(left,top+s(240),s(440),s(48));self.buttons['controller']=box
            card(d,box);label('Controller bindings...',box.x+s(12),box.y+s(12))
            label('Menus: D-pad / left stick, South confirms, East goes back.',left,top+s(320),MUTED)
            label('Shoulder buttons change tabs or browse saved-run pages.',left,top+s(355),MUTED)
            label('Select a field to edit it with the on-screen keyboard.',left,top+s(390),MUTED)
        if self.active not in self.boxes and self.boxes:self.active=next(iter(self.boxes))
        if self.tab=='Appearance':
            try:
                settings=validate(self.values)
                from stimulus_preview import draw_square_preview
                preview=pg.Rect(left,top+s(445 if len(fields)>6 else 425),s(900),s(60))
                draw_square_preview(d,preview,settings,int(getattr(self,'preview_spacing',32)))
            except ValueError:pass
        if self.tab in ('Text','Wall'):
            box=pg.Rect(left,top+s(380 if self.tab=='Wall' else 340),s(440),s(42));self.buttons['fit_text']=box
            card(d,box)
            label(('[x] ' if self.values.get('fit_text_to_square')=='True' else '[ ] ')+
                  'Fit text to square (Wall Break)',box.x+s(10),box.y+s(10))
            try:
                from stimulus_preview import draw_square_preview
                settings=validate(self.values)
                spacing=int(self.values.get('wall_spacing',getattr(self,'preview_spacing',32)))
                draw_square_preview(d,pg.Rect(left+s(470),top+s(330),s(420),s(170)),settings,spacing)
            except (ValueError,TypeError):pass
        if self.tab=='Live':
            label('Let a browser follow your current game, even if it was opened first.',left,top+s(140),(160,178,200))
            for i,(key,title,choices,help_text) in enumerate(self.app_rows):
                box=pg.Rect(left,top+s(185)+i*s(95),s(440),s(42));self.buttons['app:'+key]=box
                card(d,box)
                value=self.app[key];shown=('On' if value else 'Off') if isinstance(value,bool) else str(value).title()
                if key=='detail_level' and value=='research':shown='Technical'
                label(f'{title}: {shown}   (click or {title[0]} to change)',box.x+s(12),box.y+s(10))
                label(help_text,left,box.y+s(48),(160,178,200))
        label(self.error or getattr(self,'notice','') or 'Tab: next field | Ctrl+Tab / Ctrl+Shift+Tab: sections | Enter: apply | Esc: cancel',left,top+s(510),(255,160,140) if self.error else (160,178,200))
        for i,(key,title) in enumerate([('apply','Apply'),('defaults','Reset all settings'),('back','Cancel')]):
            box=pg.Rect(left+i*s(305),top+s(550),s(285),s(40));self.buttons[key]=box
            card(d,box,primary=key=='apply');label(title,box.x+s(16),box.y+s(10))
        pg.display.flip()

    def reset_all_settings(self):
        """Stage defaults for every Customize tab; Apply commits, Cancel discards."""
        self.values={k:str(v) for k,v in {**DEFAULTS,**getattr(self,'extra_defaults',{})}.items()}
        self.key_bindings=dict(DEFAULT_KEY_BINDINGS)
        from input_actions import DEFAULT_CONTROLLER_BINDINGS
        self.controller_bindings=dict(DEFAULT_CONTROLLER_BINDINGS)
        self.app=validate_app_settings({})
        self.sync_ui_scale()
        if self.tab not in self.visible_tabs():self.select_tab(self.visible_tabs()[0])
        self.replace=True
        self.error=''
        self.notice='All settings reset to defaults, including keys. Apply to save; Cancel to discard.'

    def toggle_timing_check(self):
        self.values['timing_check']='strict' if self.values['timing_check']=='relaxed' else 'relaxed'

    def apply(self):
        try:self.result=validate(self.values)
        except ValueError as error:self.error=str(error)

    def handle(self,event):
        pg=self.display.pg
        if event.type==pg.QUIT:self.closed=True;self.back=True
        elif self.tab=='History' and (event.type==pg.MOUSEWHEEL or (event.type==pg.KEYDOWN and event.key in (pg.K_UP,pg.K_DOWN,pg.K_PAGEUP,pg.K_PAGEDOWN))):
            delta=-event.y if event.type==pg.MOUSEWHEEL else (-1 if event.key in (pg.K_UP,pg.K_PAGEUP) else 1)
            self.history_offset=max(0,min(max(0,len(self.history_trials)-8),getattr(self,'history_offset',0)+delta*8))
        elif event.type==pg.MOUSEBUTTONDOWN and event.button==1:
            for key,box in self.boxes.items():
                if box.collidepoint(event.pos) and not (key=='font_size' and self.values.get('fit_text_to_square')=='True'):self.active=key;self.replace=True
            for key,box in self.buttons.items():
                if box.collidepoint(event.pos):
                    if key.startswith('tab:'):self.select_tab(key[4:])
                    elif key.startswith('op:'):
                        op=key[3:];current=self.values['operations']
                        self.values['operations']=current.replace(op,'') if op in current else current+op
                    elif key.startswith('app:'):self.cycle_app(key[4:])
                    elif key.startswith('feature:'):self.cycle_override(key[8:])
                    elif key=='preset':
                        presets=list(INTERFACE_PRESETS)
                        self.app=select_interface_preset(self.app,presets[(presets.index(self.app['interface_preset'])+1)%len(presets)])
                    elif key=='delay_mode':self.values['delay_mode']='auto' if self.values['delay_mode']=='fixed' else 'fixed'
                    elif key=='timing_check':self.toggle_timing_check()
                    elif key=='fit_text':self.values['fit_text_to_square']='False' if self.values.get('fit_text_to_square')=='True' else 'True'
                    elif key=='show_intro':self.app['show_intro']=not self.app['show_intro']
                    elif key=='experience':self.cycle_experience()
                    elif key=='quick_continue':self.cycle_quick_continue()
                    elif key=='ui_scale':self.cycle_ui_scale()
                    elif key=='all_features':self.app['feature_overrides']={k:True for k in FEATURE_LABELS}
                    elif key=='reset_features':self.app['feature_overrides']={}
                    elif key=='apply':self.apply()
                    elif key=='back':self.back=True
                    elif key=='keys':self.open_key_mappings()
                    elif key=='controller':self.open_controller_bindings()
                    elif key=='defaults':self.reset_all_settings()
        elif event.type==pg.KEYDOWN:
            if event.key==pg.K_ESCAPE:self.back=True
            elif event.key in (pg.K_RETURN,pg.K_KP_ENTER):self.apply()
            elif event.key==pg.K_TAB and getattr(event,'mod',0)&pg.KMOD_CTRL:
                tabs=self.visible_tabs()
                step=-1 if getattr(event,'mod',0)&pg.KMOD_SHIFT else 1
                self.select_tab(tabs[(tabs.index(self.tab)+step)%len(tabs)] if self.tab in tabs else tabs[0])
            elif event.key==pg.K_k:self.open_key_mappings()
            elif self.tab=='Timing' and event.key==pg.K_t:self.toggle_timing_check()
            elif self.tab=='Pacing' and event.key==pg.K_m:self.values['delay_mode']='auto' if self.values['delay_mode']=='fixed' else 'fixed'
            elif self.tab=='Interface' and event.key==pg.K_p:
                presets=list(INTERFACE_PRESETS)
                self.app=select_interface_preset(self.app,presets[(presets.index(self.app['interface_preset'])+1)%len(presets)])
            elif self.tab=='Interface' and event.key==pg.K_g:self.cycle_experience()
            elif self.tab=='Interface' and event.key==pg.K_c:self.cycle_quick_continue()
            elif self.tab=='Interface' and event.key==pg.K_i:self.app['show_intro']=not self.app['show_intro']
            elif self.tab=='Interface' and event.key==pg.K_u:self.cycle_ui_scale()
            elif self.tab=='Interface' and pg.K_1<=event.key<=pg.K_4:
                self.cycle_override(list(FEATURE_LABELS)[event.key-pg.K_1])
            elif self.tab=='Live' and event.key in (pg.K_l,pg.K_s,pg.K_d):
                self.cycle_app({pg.K_l:'live_features',pg.K_s:'streaming_tools',pg.K_d:'detail_level'}[event.key])
            elif self.active is None:return
            elif self.active=='font_size' and self.values.get('fit_text_to_square')=='True' and event.key not in (pg.K_TAB,pg.K_UP,pg.K_DOWN,pg.K_LEFT,pg.K_RIGHT):return
            elif event.key==pg.K_TAB:
                keys=list(self.boxes);step=-1 if getattr(event,'mod',0)&pg.KMOD_SHIFT else 1
                self.active=keys[(keys.index(self.active)+step)%len(keys)];self.replace=True
            elif event.key in (pg.K_UP,pg.K_DOWN,pg.K_LEFT,pg.K_RIGHT):
                keys=list(self.boxes);index=keys.index(self.active)
                if event.key==pg.K_UP:index=(index-2)%len(keys)
                elif event.key==pg.K_DOWN:index=(index+2)%len(keys)
                elif event.key==pg.K_LEFT:index=(index-1)%len(keys)
                else:index=(index+1)%len(keys)
                self.active=keys[index];self.replace=True
            elif event.key==pg.K_k:self.open_key_mappings()
            elif event.key==pg.K_a and getattr(event,'mod',0)&pg.KMOD_CTRL:self.replace=True
            elif event.key==pg.K_BACKSPACE:
                self.values[self.active]='' if self.replace else self.values[self.active][:-1];self.replace=False
            else:
                char=getattr(event,'unicode','')
                allowed='#0123456789abcdefABCDEF' if self.active.endswith('_hex') else '0123456789.'
                if char and all(c in allowed for c in char):
                    self.values[self.active]=(('' if self.replace else self.values[self.active])+char)[:12];self.replace=False

    def open_controller_bindings(self):
        from controller_settings import ControllerBindingsMenu
        menu=ControllerBindingsMenu(self.display,self.controller_bindings)
        result=menu.show()
        if menu.closed:self.closed=True;self.back=True
        elif result is not None:self.controller_bindings=result;self.error=''

    def open_key_mappings(self):
        menu=KeyMappingMenu(self.display,self.key_bindings)
        result=menu.show()
        if menu.closed:self.closed=True;self.back=True
        elif result is not None:self.key_bindings=result;self.error=''

    def show(self):
        while self.result is None and not self.back:
            self.draw()
            for event in self.display.menu_events(self):self.handle(event)
            self.display.clock.tick(60)
        return self.result


class KeyMappingMenu:
    def __init__(self,display,bindings):
        self.display=display;self.bindings=dict(bindings)
        self.selected=KEY_ACTIONS[0][0];self.result=None;self.back=False;self.closed=False
        self.error='';self.cells={};self.buttons={}

    def draw(self):
        d,pg=self.display,self.display.pg
        s=d.px
        d.screen.fill(BG)
        left,top=(d.width-s(900))//2,max(s(8),(d.height-s(560))//2)
        def label(text,x,y,color=(225,232,243)):
            d.screen.blit(d.ui_font.render(text,True,color),(x,y))
        d.screen.blit(d.title_font.render('Key mappings',True,TEAL),(left,top))
        label('Select a key, then press a letter to assign it. Number row and numpad 0-9 always answer too.',
              left,top+s(35),(160,178,200))
        self.cells={}
        for index,(action,title) in enumerate(KEY_ACTIONS):
            row,col=(index//3,index%3) if action.startswith('answer_') else (3,0 if action=='pause' else 1)
            x=left+col*s(220);y=top+s(105)+row*s(78)
            box=pg.Rect(x,y,s(200),s(64));self.cells[action]=box
            card(d,box,selected=action==self.selected)
            label(title,x+s(10),y+s(6),(160,178,200))
            label(self.bindings[action].upper(),x+s(10),y+s(30))
        self.buttons={}
        for i,(key,title) in enumerate([('apply','Apply'),('defaults','Defaults'),('back','Cancel')]):
            box=pg.Rect(left+i*s(305),top+s(425),s(285),s(40));self.buttons[key]=box
            card(d,box,primary=key=='apply');label(title,box.x+s(16),box.y+s(12))
        label(self.error or 'Defaults restores Z X C A S D Q W E for 1-9, P for pause, and H for heatmap.',
              left,top+s(480),(255,160,140) if self.error else (160,178,200))
        label('Up/Down or Tab selects. Letter keys assign. Enter applies. Esc cancels.',left,top+s(520),(160,178,200))
        pg.display.flip()

    def apply(self):
        try:self.result=validate_key_bindings(self.bindings)
        except ValueError as error:self.error=str(error)

    def assign(self,letter):
        try:
            validate_key_bindings({**self.bindings,self.selected:letter})
            self.bindings[self.selected]=letter;self.error=''
        except ValueError as error:self.error=str(error)

    def handle(self,event):
        pg=self.display.pg
        if event.type==pg.QUIT:self.closed=True;self.back=True
        elif event.type==pg.MOUSEBUTTONDOWN and event.button==1:
            for action,box in self.cells.items():
                if box.collidepoint(event.pos):self.selected=action;self.error=''
            for key,box in self.buttons.items():
                if box.collidepoint(event.pos):
                    if key=='apply':self.apply()
                    elif key=='back':self.back=True
                    else:self.bindings=dict(DEFAULT_KEY_BINDINGS);self.error=''
        elif event.type==pg.KEYDOWN:
            actions=[action for action,_ in KEY_ACTIONS];index=actions.index(self.selected)
            if event.key==pg.K_ESCAPE:self.back=True
            elif event.key in (pg.K_RETURN,pg.K_KP_ENTER):self.apply()
            elif event.key in (pg.K_UP,pg.K_LEFT) or (event.key==pg.K_TAB and getattr(event,'mod',0)&pg.KMOD_SHIFT):
                self.selected=actions[(index-1)%len(actions)];self.error=''
            elif event.key in (pg.K_DOWN,pg.K_RIGHT,pg.K_TAB):
                self.selected=actions[(index+1)%len(actions)];self.error=''
            elif pg.K_a<=event.key<=pg.K_z:self.assign(chr(event.key))

    def show(self):
        while self.result is None and not self.back:
            self.draw()
            for event in self.display.menu_events(self):self.handle(event)
            self.display.clock.tick(60)
        return self.result

