"""Mouse and keyboard setup for a new game; no session is written until Start."""
from pathlib import Path
from game_core import adaptive_layout, question_text
from sampling_modes import PREFERENCE_LABELS, PACE_LABELS, plan_summary, whole_screen_plan
from advanced_settings import AdvancedMenu, DEFAULTS

MODES = {'adaptive':'Expand from center', 'whole_screen':'Whole screen', 'refine':'Refine previous map', 'wall_break':'Wall Break'}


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

    def __init__(self, display, args):
        self.display, self.args = display, args
        self.values = dict(name=args.name, exposure=str(args.exposure_ms or 350),
                           questions=str(args.questions), spacing=str(args.spacing))
        self.skip_practice = args.skip_practice
        self.advanced={**DEFAULTS,**getattr(args,'advanced',{})}
        self.mode = getattr(args,'sampling','adaptive')
        if self.mode == 'uniform': self.mode = 'whole_screen'
        self.preference = getattr(args,'sampling_preference','balanced')
        self.pace = getattr(args,'expansion_pace','balanced')
        sizes = [display.font.size(question_text(dict(a=a,b=b,zero_symbol='Z')))
                 for a in range(10) for b in range(10-a)]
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

    def draw(self):
        d, pg = self.display, self.display.pg
        d.screen.fill((12,18,28))
        width = min(820, d.width-40)
        left = (d.width-width)//2
        top = max(10, (d.height-690)//2)

        def label(text, x, y, color=(225,232,243)):
            d.screen.blit(d.ui_font.render(text, True, color), (x,y))

        label('VISUAL AREA NUMBER GAME', left, top)
        label('Choose your setup, then start a new session.', left, top+35, (160,178,200))
        self.controls = {}
        for key,text,x,y,w in [('mode','Mode: '+MODES[self.mode],left,top+75,width),
                              ('preference','One answer breaks a square' if self.mode=='wall_break' else PREFERENCE_LABELS[self.preference],left,top+125,(width-20)//2),
                              ('pace','Expansion: '+PACE_LABELS[self.pace] if self.mode=='adaptive' else 'Expansion: not applicable',left+(width+20)//2,top+125,(width-20)//2)]:
            box=pg.Rect(x,y,w,40); self.controls[key]=box
            pg.draw.rect(d.screen,(35,75,100),box,border_radius=7)
            label(text,x+12,y+10)
        self.toggle = pg.Rect(left, top+180, width-210, 40)
        pg.draw.rect(d.screen, (35,75,100), self.toggle, border_radius=7)
        label(('[X]' if self.skip_practice else '[ ]')+' Skip practice - use fixed exposure', left+16, top+190)
        self.advanced_button=pg.Rect(left+width-195,top+180,195,40)
        pg.draw.rect(d.screen,(35,75,100),self.advanced_button,border_radius=7)
        label('Advanced settings',self.advanced_button.x+12,top+190)
        titles=['Player name','Fixed exposure (milliseconds)','Questions (including center)','Minimum square size (pixels)' if self.mode=='wall_break' else 'Neighbor spacing (expansion only)']
        for i,(key,title) in enumerate(self.fields):
            y = top+240+(i//2)*78
            x = left+(i%2)*((width+20)//2)
            label(titles[i], x, y)
            box = pg.Rect(x, y+27, (width-20)//2, 40)
            self.boxes[key] = box
            pg.draw.rect(d.screen, (29,42,60), box, border_radius=5)
            pg.draw.rect(d.screen, (90,185,215) if self.active == key else (66,82,102), box, 2, border_radius=5)
            label(self.values[key], x+12, y+36)
        note = ('Exposure stays fixed for the entire run.' if self.skip_practice else
                'Center + peripheral calibration chooses exposure; fixed value is unused.')
        if self.mode=='refine': note='Saved exposure and question settings are preserved.'
        label(note, left, top+403, (160,178,200))
        try:
            preview=plan_summary(self.mode,d.width,d.height,self.text_size,int(self.values['questions']),self.preference,self.pace)
        except ValueError:
            preview=('Enter a valid even question budget to preview coverage.','')
        for i,line in enumerate(preview):label(line,left,top+438+i*26,(160,210,200))
        if self.error:
            label(self.error, left, top+501, (255,160,140))
        else:
            label('Z means zero. No Z+Z questions; answer with 1-9.',left,top+501,(160,178,200))
        self.start = pg.Rect(left, top+540, width-150, 48)
        self.quit = pg.Rect(left+width-130, top+540, 130, 48)
        pg.draw.rect(d.screen,(38,121,111),self.start,border_radius=7)
        pg.draw.rect(d.screen,(66,55,65),self.quit,border_radius=7)
        label('Choose previous map' if self.mode=='refine' else 'Start game',self.start.x+18,self.start.y+14)
        label('Exit',self.quit.x+18,self.quit.y+14)
        self.history = pg.Rect(left,top+600,width,40)
        pg.draw.rect(d.screen,(35,75,100),self.history,border_radius=7)
        label('Previous runs: continue, extend, or fill gaps',left+16,top+610)
        label('Click to edit. Tab switches fields. Enter starts. Esc exits.',left,top+655,(160,178,200))
        pg.display.flip()

    def submit(self):
        try:
            if self.mode=='refine':
                count=int(self.values['questions'])
                if count<2 or count%2:raise ValueError('Additional questions must be even and at least 2.')
                self.open_history(count)
                return
            settings = validate_settings(self.values,self.skip_practice,self.args.timeout*1000,
                                            self.display.width,self.display.height,
                                            self.text_size,self.mode == 'adaptive')
            if self.mode=='whole_screen':
                whole_screen_plan(self.display.width,self.display.height,*self.text_size,settings['questions'],self.preference)
            if self.mode=='wall_break':
                from wall_break import board_layout
                if settings['spacing']<1:raise ValueError('Square size must be positive.')
                board_layout(self.display.width,self.display.height,*self.text_size,settings['spacing'])
            settings.update(sampling=self.mode,sampling_preference=self.preference,expansion_pace=self.pace,advanced=self.advanced.copy())
            self.result=settings
        except ValueError as error:
            self.error = str(error)

    def open_history(self,extra=None):
        from previous_runs import PreviousRuns
        history=PreviousRuns(self.display,getattr(self.args,'output',Path(__file__).parent/'saves'))
        if extra is not None:history.extra=str(extra)
        self.result=history.show()
        self.cancelled=history.closed

    def handle(self,event):
        pg = self.display.pg
        if event.type == pg.QUIT or (event.type == pg.KEYDOWN and event.key == pg.K_ESCAPE):
            self.cancelled = True
        elif event.type == pg.MOUSEBUTTONDOWN and event.button == 1:
            if self.history.collidepoint(event.pos):
                self.open_history()
            elif self.advanced_button.collidepoint(event.pos):
                menu=AdvancedMenu(self.display,self.advanced)
                result=menu.show()
                self.cancelled=menu.closed
                if result is not None:
                    self.advanced=result
                    self.display.configure(result)
                    sizes=[self.display.font.size(question_text(dict(a=a,b=b,zero_symbol='Z')))
                           for a in range(10) for b in range(10-a)]
                    self.text_size=max(w for w,h in sizes),max(h for w,h in sizes)
            elif any(box.collidepoint(event.pos) for box in self.controls.values()):
                for key,box in self.controls.items():
                    if not box.collidepoint(event.pos):continue
                    if key=='pace' and self.mode!='adaptive':continue
                    if key=='preference' and self.mode in ('refine','wall_break'):continue
                    options=list({'mode':MODES,'preference':PREFERENCE_LABELS,'pace':PACE_LABELS}[key])
                    setattr(self,key,options[(options.index(getattr(self,key))+1)%len(options)])
                    self.error=''
            elif self.toggle.collidepoint(event.pos):
                self.skip_practice = not self.skip_practice
                self.error = ''
            elif self.start.collidepoint(event.pos):
                self.submit()
            elif self.quit.collidepoint(event.pos):
                self.cancelled = True
            else:
                for key,box in self.boxes.items():
                    if box.collidepoint(event.pos):
                        self.active, self.replace = key, True
        elif event.type == pg.KEYDOWN:
            if event.key in (pg.K_RETURN, pg.K_KP_ENTER):
                self.submit()
            elif event.key == pg.K_TAB:
                keys = [key for key,_ in self.fields]
                direction = -1 if getattr(event,'mod',0) & pg.KMOD_SHIFT else 1
                self.active = keys[(keys.index(self.active)+direction)%len(keys)]
                self.replace = True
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
            while not self.cancelled and self.result is None:
                self.draw()
                for event in pg.event.get():
                    self.handle(event)
                self.display.clock.tick(60)
            return self.result
        finally:
            pg.mouse.set_visible(False)
