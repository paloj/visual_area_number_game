"""Mouse and keyboard setup for a new game; no session is written until Start."""
from game_core import adaptive_layout, question_text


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
        d.clear()
        width = min(820, d.width-40)
        left = (d.width-width)//2
        top = max(20, (d.height-620)//2)

        def label(text, x, y, color=(225,232,243)):
            d.screen.blit(d.ui_font.render(text, True, color), (x,y))

        label('VISUAL AREA NUMBER GAME', left, top)
        label('Choose your setup, then start a new session.', left, top+35, (160,178,200))
        self.toggle = pg.Rect(left, top+85, width, 50)
        pg.draw.rect(d.screen, (35,75,100), self.toggle, border_radius=7)
        label(('[X]' if self.skip_practice else '[ ]')+' Skip practice - use fixed exposure', left+16, top+100)
        for i,(key,title) in enumerate(self.fields):
            y = top+155+i*78
            label(title, left, y)
            box = pg.Rect(left, y+27, width, 40)
            self.boxes[key] = box
            pg.draw.rect(d.screen, (29,42,60), box, border_radius=5)
            pg.draw.rect(d.screen, (90,185,215) if self.active == key else (66,82,102), box, 2, border_radius=5)
            label(self.values[key], left+12, y+36)
        note = ('Exposure stays fixed for the entire run.' if self.skip_practice else
                'Practice will choose the exposure; the fixed value above is not used.')
        label(note, left, top+477, (160,178,200))
        if self.error:
            label(self.error, left, top+501, (255,160,140))
        elif self.args.sampling == 'uniform':
            label('Uniform mode uses its saved CLI grid/repeat settings for the question count.',left,top+501,(160,178,200))
        else:
            label('Z represents zero. Answer Z+Z with the normal 0 key.',left,top+501,(160,178,200))
        self.start = pg.Rect(left, top+540, width-150, 48)
        self.quit = pg.Rect(left+width-130, top+540, 130, 48)
        pg.draw.rect(d.screen,(38,121,111),self.start,border_radius=7)
        pg.draw.rect(d.screen,(66,55,65),self.quit,border_radius=7)
        label('Start game',self.start.x+18,self.start.y+14)
        label('Exit',self.quit.x+18,self.quit.y+14)
        label('Click to edit. Tab switches fields. Enter starts. Esc exits.',left,top+601,(160,178,200))
        pg.display.flip()

    def submit(self):
        sizes = [self.display.font.size(question_text(dict(a=a,b=b,zero_symbol='Z')))
                 for a in range(10) for b in range(10-a)]
        try:
            self.result = validate_settings(self.values,self.skip_practice,self.args.timeout*1000,
                                            self.display.width,self.display.height,
                                            (max(w for w,h in sizes),max(h for w,h in sizes)),
                                            self.args.sampling == 'adaptive')
        except ValueError as error:
            self.error = str(error)

    def handle(self,event):
        pg = self.display.pg
        if event.type == pg.QUIT or (event.type == pg.KEYDOWN and event.key == pg.K_ESCAPE):
            self.cancelled = True
        elif event.type == pg.MOUSEBUTTONDOWN and event.button == 1:
            if self.toggle.collidepoint(event.pos):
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
