"""Saved stimulus settings and an editable, reversible advanced-settings panel."""
import re

DEFAULTS=dict(calibration_min_ms=150,minimum_frames=2,calibration_radius_px=96,
              font_size=32,background_hex='#0C121C',text_hex='#F5F5F5',fixation_hex='#788291',
              wall_crack_hex='#56616B',wall_crack_opacity=100,viewing_distance_cm='',monitor_width_cm='',
              auto_pause_every=48)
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
    return result


def rgb(color):
    return tuple(int(color[i:i+2],16) for i in (1,3,5))


class AdvancedMenu:
    def __init__(self,display,settings):
        self.display=display;self.values={k:str(v) for k,v in {**DEFAULTS,**settings}.items()}
        self.active=FIELDS[0][0];self.replace=True;self.result=None;self.back=False;self.closed=False
        self.error='';self.boxes={}

    def draw(self):
        d,pg=self.display,self.display.pg
        d.screen.fill((12,18,28))
        left,top=(d.width-900)//2,max(8,(d.height-820)//2)
        def label(text,x,y,color=(225,232,243)):
            d.screen.blit(d.ui_font.render(text,True,color),(x,y))
        label('ADVANCED SETTINGS',left,top)
        label('Settings are remembered for new runs. Existing runs keep their original values.',
              left,top+35,(160,178,200))
        sections=[
            ('TIMING AND CALIBRATION',
             'The game requests refresh sync. Short calibration requires a stable startup check.',
             FIELDS[:5],top+65),
            ('APPEARANCE',
             'These settings affect question visibility and task difficulty.',
             FIELDS[5:10],top+325),
            ('PHYSICAL DISPLAY NOTES',
             'Optional notes only; they do not automatically convert pixels to visual angle.',
             FIELDS[10:],top+585),
        ]
        for heading,description,fields,section_top in sections:
            label(heading,left,section_top,(160,210,200))
            label(description,left,section_top+25,(160,178,200))
            for i,(key,title) in enumerate(fields):
                x=left+(i%2)*460;y=section_top+58+(i//2)*66
                label(title,x,y)
                box=pg.Rect(x,y+25,440,34);self.boxes[key]=box
                pg.draw.rect(d.screen,(29,42,60),box,border_radius=5)
                pg.draw.rect(d.screen,(90,185,215) if key==self.active else (66,82,102),box,2,border_radius=5)
                label(self.values[key],x+10,y+32)
        preview=pg.Rect(left+620,top+325,280,48)
        try:
            settings=validate(self.values)
            pg.draw.rect(d.screen,rgb(settings['background_hex']),preview)
            from wall_break import draw_cracks
            draw_cracks(pg,d.screen,preview,4,rgb(settings['wall_crack_hex']),settings['wall_crack_opacity'])
            font=pg.font.Font(None,min(settings['font_size'],64))
            surface=font.render('Z+4',True,rgb(settings['text_hex']))
            d.screen.blit(surface,surface.get_rect(center=preview.center))
            pg.draw.line(d.screen,rgb(settings['fixation_hex']),(preview.x+25,preview.centery-5),(preview.x+25,preview.centery+5))
            pg.draw.line(d.screen,rgb(settings['fixation_hex']),(preview.x+20,preview.centery),(preview.x+30,preview.centery))
        except ValueError:pass
        label('PREVIEW',left+510,top+335,(160,178,200))
        label(self.error or 'Apply saves this panel. Defaults restores the recommended values. Cancel discards edits.',
              left,top+715,
              (255,160,140) if self.error else (160,178,200))
        self.buttons={}
        for i,(key,title) in enumerate([('apply','Apply'),('defaults','Defaults'),('back','Cancel')]):
            box=pg.Rect(left+i*305,top+745,285,40);self.buttons[key]=box
            pg.draw.rect(d.screen,(38,121,111),box,border_radius=6);label(title,box.x+16,box.y+12)
        label('Tab switches fields. Enter applies. Esc cancels. Ctrl+A replaces the value.',
              left,top+795,(160,178,200))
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
                    if key=='apply':self.apply()
                    elif key=='back':self.back=True
                    else:self.values={k:str(v) for k,v in DEFAULTS.items()};self.error=''
        elif event.type==pg.KEYDOWN:
            if event.key==pg.K_ESCAPE:self.back=True
            elif event.key in (pg.K_RETURN,pg.K_KP_ENTER):self.apply()
            elif event.key==pg.K_TAB:
                keys=[k for k,_ in FIELDS];step=-1 if getattr(event,'mod',0)&pg.KMOD_SHIFT else 1
                self.active=keys[(keys.index(self.active)+step)%len(keys)];self.replace=True
            elif event.key in (pg.K_UP,pg.K_DOWN,pg.K_LEFT,pg.K_RIGHT):
                keys=[key for key,_ in FIELDS];index=keys.index(self.active)
                if event.key==pg.K_UP:index=(index-2)%len(keys)
                elif event.key==pg.K_DOWN:index=(index+2)%len(keys)
                elif event.key==pg.K_LEFT:index=(index-1)%len(keys)
                else:index=(index+1)%len(keys)
                self.active=keys[index];self.replace=True
            elif event.key==pg.K_a and getattr(event,'mod',0)&pg.KMOD_CTRL:self.replace=True
            elif event.key==pg.K_BACKSPACE:
                self.values[self.active]='' if self.replace else self.values[self.active][:-1];self.replace=False
            else:
                char=getattr(event,'unicode','')
                allowed='#0123456789abcdefABCDEF' if self.active.endswith('_hex') else '0123456789.'
                if char and all(c in allowed for c in char):
                    self.values[self.active]=(('' if self.replace else self.values[self.active])+char)[:12];self.replace=False

    def show(self):
        while self.result is None and not self.back:
            self.draw()
            for event in self.display.pg.event.get():self.handle(event)
            self.display.clock.tick(60)
        return self.result
