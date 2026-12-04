"""Saved stimulus settings and an editable, reversible advanced-settings panel."""
import re

DEFAULTS=dict(calibration_min_ms=150,minimum_frames=2,calibration_radius_px=96,
              font_size=32,background_hex='#0C121C',text_hex='#F5F5F5',fixation_hex='#788291',
              wall_crack_hex='#56616B',wall_crack_opacity=100,viewing_distance_cm='',monitor_width_cm='',
              auto_pause_every=48,operations="+")
FIELDS=[('calibration_min_ms','Calibration floor (ms; below 150 is opt-in)'),
        ('minimum_frames','Minimum calibration frames'),
        ('calibration_radius_px','Calibration distance (pixels)'),
        ('auto_pause_every','Auto pause every N questions (0 = never)'),
        ('font_size','Question font size (pixels)'),
        ('background_hex','Background #RRGGBB'),('text_hex','Question text #RRGGBB'),
        ('fixation_hex','Fixation cross #RRGGBB'),('wall_crack_hex','Wall break crack #RRGGBB'),
        ('wall_crack_opacity','Crack opacity % (0 hidden, 100 solid)'),
        ('viewing_distance_cm','Viewing distance (cm, optional)'),
        ('monitor_width_cm','Visible screen width (cm, optional)')]


def validate(values):
    result={**DEFAULTS,**values}
    for key,lo,hi in [('calibration_min_ms',1,150),('minimum_frames',1,10),
                       ('calibration_radius_px',16,500),('font_size',16,96),('wall_crack_opacity',0,100),
                       ('auto_pause_every',0,500)]:
        try:result[key]=int(result[key])
        except (ValueError,TypeError):raise ValueError(f'{dict(FIELDS)[key]} must be a whole number.')
        if not lo<=result[key]<=hi:raise ValueError(f'{dict(FIELDS)[key]}: enter {lo}-{hi}.')
    for key in ('background_hex','text_hex','fixation_hex','wall_crack_hex'):
        color=str(result[key]).strip()
        if not re.fullmatch(r'#?[0-9a-fA-F]{6}',color):raise ValueError('Colors need six hex digits, such as #F5F5F5.')
        result[key]='#'+color.lstrip('#').upper()
    if result['background_hex'] in (result['text_hex'],result['fixation_hex']):
        raise ValueError('Text and fixation colors must differ from the background.')
    for key in ('viewing_distance_cm','monitor_width_cm'):
        value=str(result[key]).strip()
        if value:
            try:number=float(value)
            except ValueError:raise ValueError('Physical dimensions must be positive numbers or blank.')
            if not 1<=number<=500:raise ValueError('Physical dimensions must be between 1 and 500 cm.')
            result[key]=number
        else:result[key]=''
    operations=str(result['operations']).replace(' ','')
    if not operations or any(op not in '+-*/' for op in operations):
        raise ValueError('Select at least one arithmetic operation.')
    result['operations']=''.join(op for op in '+-*/' if op in operations)
    return result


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


# Local application preferences. They never change a test and are not saved in sessions.
APP_DEFAULTS=dict(live_features='auto',streaming_tools=False,detail_level='detailed')
LIVE_FEATURE_CHOICES=('auto','on','off')
DETAIL_LEVELS=('simple','detailed','research')


def validate_app_settings(values):
    values=values if isinstance(values,dict) else {}
    result=dict(APP_DEFAULTS)
    if values.get('live_features') in LIVE_FEATURE_CHOICES:result['live_features']=values['live_features']
    if isinstance(values.get('streaming_tools'),bool):result['streaming_tools']=values['streaming_tools']
    if values.get('detail_level') in DETAIL_LEVELS:result['detail_level']=values['detail_level']
    return result


def live_features_active(app):
    """Auto follows the Detail level: Research avoids background processes unless streaming tools are on."""
    app=validate_app_settings(app)
    if app['live_features']=='auto':
        return app['detail_level']!='research' or app['streaming_tools']
    return app['live_features']=='on'


def live_features_status(app):
    app=validate_app_settings(app)
    if live_features_active(app):
        return f'Live views: {app["live_features"].title()} – ready'
    if app['live_features']=='auto':
        return 'Live views: Auto – off at Research level (change in Customize > Live)'
    return 'Live views: Off (change in Customize > Live)'


def rgb(color):
    return tuple(int(color[i:i+2],16) for i in (1,3,5))


class AdvancedMenu:
    def __init__(self,display,settings,key_bindings=None,app_settings=None):
        self.display=display;self.values={k:str(v) for k,v in {**DEFAULTS,**settings}.items()}
        self.key_bindings=dict(DEFAULT_KEY_BINDINGS if key_bindings is None else key_bindings)
        self.app=validate_app_settings(app_settings)
        self.active='font_size';self.replace=True;self.result=None;self.back=False;self.closed=False
        self.error='';self.boxes={};self.tab='Appearance'

    tabs = ('Appearance','Timing','Questions','Display','Controls','Live')
    tab_fields = {'Appearance': FIELDS[4:10], 'Timing': FIELDS[:4],
                  'Questions': [], 'Display': FIELDS[10:], 'Controls': [], 'Live': []}
    app_rows = (('live_features','Live features',LIVE_FEATURE_CHOICES,
                 'Auto is on, except at Research level. Off starts nothing in the background.'),
                ('streaming_tools','Streaming tools',(False,True),
                 'Shows stream setup in the browser Live page. Off keeps it uncluttered.'),
                ('detail_level','Detail level',DETAIL_LEVELS,
                 'How much analysis the results page opens with. Changeable there too.'))

    def cycle_app(self,key):
        for name,_,choices,_ in self.app_rows:
            if name==key:
                self.app[key]=choices[(choices.index(self.app[key])+1)%len(choices)]

    def select_tab(self,tab):
        self.tab=tab
        fields=self.tab_fields[tab]
        self.active=fields[0][0] if fields else None
        self.replace=True

    def draw(self):
        d,pg=self.display,self.display.pg
        d.screen.fill((12,18,28))
        left,top=(d.width-900)//2,max(8,(d.height-620)//2)
        def label(text,x,y,color=(225,232,243)):
            d.screen.blit(d.ui_font.render(text,True,color),(x,y))
        label('CUSTOMIZE',left,top)
        label('Saved for new runs. Continued runs keep their original test settings.',left,top+36,(160,178,200))
        self.buttons={};self.boxes={}
        for i,tab in enumerate(self.tabs):
            box=pg.Rect(left+i*150,top+78,144,42);self.buttons['tab:'+tab]=box
            pg.draw.rect(d.screen,(38,121,111) if tab==self.tab else (29,42,60),box,border_radius=6)
            label(tab,box.x+10,box.y+10)
        for i,(key,title) in enumerate(self.tab_fields[self.tab]):
            x=left+(i%2)*460;y=top+155+(i//2)*85
            label(title,x,y)
            box=pg.Rect(x,y+28,440,38);self.boxes[key]=box
            pg.draw.rect(d.screen,(29,42,60),box,border_radius=5)
            pg.draw.rect(d.screen,(90,185,215) if key==self.active else (66,82,102),box,2,border_radius=5)
            label(self.values[key],x+10,y+36)
        if self.tab=='Questions':
            label('Choose the operations to mix. Every answer is an integer from 1 to 9.',left,top+145)
            for i,(op,name) in enumerate(zip('+-*/',('Addition +','Subtraction -','Multiplication ×','Division ÷'))):
                box=pg.Rect(left,top+195+i*55,440,42);self.buttons['op:'+op]=box
                pg.draw.rect(d.screen,(38,121,111) if op in self.values['operations'] else (29,42,60),box,border_radius=6)
                label(('[x] ' if op in self.values['operations'] else '[ ] ')+name,box.x+12,box.y+10)
            label('Answers are balanced first. Z means zero; Z+Z is never used.',left,top+435,(160,178,200))
        if self.tab=='Controls':
            box=pg.Rect(left,top+170,440,48);self.buttons['keys']=box
            pg.draw.rect(d.screen,(35,75,100),box,border_radius=6)
            label('Edit key mappings... [K]',box.x+12,box.y+12)
        if self.tab=='Appearance':
            try:
                settings=validate(self.values)
                preview=pg.Rect(left,top+425,250,55)
                pg.draw.rect(d.screen,rgb(settings['background_hex']),preview)
                from wall_break import draw_cracks
                draw_cracks(pg,d.screen,preview,4,rgb(settings['wall_crack_hex']),settings['wall_crack_opacity'])
                font=pg.font.Font(None,settings['font_size'])
                surface=font.render('Z+4',True,rgb(settings['text_hex']))
                d.screen.blit(surface,surface.get_rect(center=preview.center))
                label('Question / crack preview',left+270,top+440,(160,178,200))
            except ValueError:pass
        if self.tab=='Live':
            label('Let a browser follow your current game, even if it was opened first.',left,top+140,(160,178,200))
            for i,(key,title,choices,help_text) in enumerate(self.app_rows):
                box=pg.Rect(left,top+185+i*95,440,42);self.buttons['app:'+key]=box
                pg.draw.rect(d.screen,(35,75,100),box,border_radius=6)
                value=self.app[key];shown=('On' if value else 'Off') if isinstance(value,bool) else str(value).title()
                label(f'{title}: {shown}   (click or {title[0]} to change)',box.x+12,box.y+10)
                label(help_text,left,box.y+48,(160,178,200))
        label(self.error or 'Tab moves between fields. Ctrl+Tab changes section. Enter applies. Esc cancels.',left,top+510,(255,160,140) if self.error else (160,178,200))
        for i,(key,title) in enumerate([('apply','Apply'),('defaults','Defaults'),('back','Cancel')]):
            box=pg.Rect(left+i*305,top+550,285,40);self.buttons[key]=box
            pg.draw.rect(d.screen,(38,121,111),box,border_radius=6);label(title,box.x+16,box.y+10)
        pg.display.flip()

    def apply(self):
        try:self.result=validate(self.values)
        except ValueError as error:self.error=str(error)

    def handle(self,event):
        pg=self.display.pg
        if event.type==pg.QUIT:self.closed=True;self.back=True
        elif event.type==pg.MOUSEBUTTONDOWN and event.button==1:
            for key,box in self.boxes.items():
                if box.collidepoint(event.pos):self.active=key;self.replace=True
            for key,box in self.buttons.items():
                if box.collidepoint(event.pos):
                    if key.startswith('tab:'):self.select_tab(key[4:])
                    elif key.startswith('op:'):
                        op=key[3:];current=self.values['operations']
                        self.values['operations']=current.replace(op,'') if op in current else current+op
                    elif key.startswith('app:'):self.cycle_app(key[4:])
                    elif key=='apply':self.apply()
                    elif key=='back':self.back=True
                    elif key=='keys':self.open_key_mappings()
                    else:self.values={k:str(v) for k,v in DEFAULTS.items()};self.error=''
        elif event.type==pg.KEYDOWN:
            if event.key==pg.K_ESCAPE:self.back=True
            elif event.key in (pg.K_RETURN,pg.K_KP_ENTER):self.apply()
            elif event.key==pg.K_TAB and getattr(event,'mod',0)&pg.KMOD_CTRL:
                self.select_tab(self.tabs[(self.tabs.index(self.tab)+1)%len(self.tabs)])
            elif event.key==pg.K_k:self.open_key_mappings()
            elif self.tab=='Live' and event.key in (pg.K_l,pg.K_s,pg.K_d):
                self.cycle_app({pg.K_l:'live_features',pg.K_s:'streaming_tools',pg.K_d:'detail_level'}[event.key])
            elif self.active is None:return
            elif event.key==pg.K_TAB:
                keys=[k for k,_ in self.tab_fields[self.tab]];step=-1 if getattr(event,'mod',0)&pg.KMOD_SHIFT else 1
                self.active=keys[(keys.index(self.active)+step)%len(keys)];self.replace=True
            elif event.key in (pg.K_UP,pg.K_DOWN,pg.K_LEFT,pg.K_RIGHT):
                keys=[key for key,_ in self.tab_fields[self.tab]];index=keys.index(self.active)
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

    def open_key_mappings(self):
        menu=KeyMappingMenu(self.display,self.key_bindings)
        result=menu.show()
        if menu.closed:self.closed=True;self.back=True
        elif result is not None:self.key_bindings=result;self.error=''

    def show(self):
        while self.result is None and not self.back:
            self.draw()
            for event in self.display.pg.event.get():self.handle(event)
            self.display.clock.tick(60)
        return self.result


class KeyMappingMenu:
    def __init__(self,display,bindings):
        self.display=display;self.bindings=dict(bindings)
        self.selected=KEY_ACTIONS[0][0];self.result=None;self.back=False;self.closed=False
        self.error='';self.cells={};self.buttons={}

    def draw(self):
        d,pg=self.display,self.display.pg
        d.screen.fill((12,18,28))
        left,top=(d.width-900)//2,max(8,(d.height-560)//2)
        def label(text,x,y,color=(225,232,243)):
            d.screen.blit(d.ui_font.render(text,True,color),(x,y))
        label('KEY MAPPINGS',left,top)
        label('Select a key, then press a letter to assign it. Number row and numpad 0-9 always answer too.',
              left,top+35,(160,178,200))
        self.cells={}
        for index,(action,title) in enumerate(KEY_ACTIONS):
            row,col=(index//3,index%3) if action.startswith('answer_') else (3,0 if action=='pause' else 1)
            x=left+col*220;y=top+105+row*78
            box=pg.Rect(x,y,200,64);self.cells[action]=box
            pg.draw.rect(d.screen,(29,42,60),box,border_radius=5)
            pg.draw.rect(d.screen,(90,185,215) if action==self.selected else (66,82,102),box,2,border_radius=5)
            label(title,x+10,y+6,(160,178,200))
            label(self.bindings[action].upper(),x+10,y+30)
        self.buttons={}
        for i,(key,title) in enumerate([('apply','Apply'),('defaults','Defaults'),('back','Cancel')]):
            box=pg.Rect(left+i*305,top+425,285,40);self.buttons[key]=box
            pg.draw.rect(d.screen,(38,121,111),box,border_radius=6);label(title,box.x+16,box.y+12)
        label(self.error or 'Defaults restores Z X C A S D Q W E for 1-9, P for pause, and H for heatmap.',
              left,top+480,(255,160,140) if self.error else (160,178,200))
        label('Up/Down or Tab selects. Letter keys assign. Enter applies. Esc cancels.',left,top+520,(160,178,200))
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
            for event in self.display.pg.event.get():self.handle(event)
            self.display.clock.tick(60)
        return self.result

