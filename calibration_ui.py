"""Optional fine calibration after the standard peripheral calibration."""
from game_core import PauseGame


class ExposureChoiceMenu:
    """Offers whole-frame exposures when a fixed exposure cannot be shown accurately."""
    def __init__(self,display,requested,alternatives,timing):
        self.display=display;self.requested=requested;self.timing=timing
        self.options=[(f'Use {v:.2f} ms',v) for v in (alternatives['lower'],alternatives['upper']) if v is not None]
        self.options.append((f'Keep {requested:g} ms (runs as {alternatives["planned"]:.2f} ms)',requested))
        self.alternatives=alternatives
        self.selected=min(range(len(self.options)-1),key=lambda i:abs(self.options[i][1]-requested))
        self.result=None

    def draw(self):
        d=self.display;pg=d.pg;d.clear();s=d.px
        left=max(s(20),(d.width-s(850))//2);top=max(s(20),(d.height-s(380))//2)
        hz=self.timing.get('refresh_hz');frame=self.timing['frame_ms']
        lines=[f'{self.requested:g} ms exposure on a {hz} Hz display will not be accurate.',
               f'Exposures are whole frames of {frame:.2f} ms, so it would run as {self.alternatives["planned"]:.2f} ms.',
               'Use one of these exact exposures instead?']
        for i,line in enumerate(lines):
            d.screen.blit(d.ui_font.render(line,True,(225,232,243)),(left,top+i*s(36)))
        self.buttons=[]
        for i,(title,_) in enumerate(self.options):
            box=pg.Rect(left,top+s(135)+i*s(58),s(600),s(48));self.buttons.append(box)
            pg.draw.rect(d.screen,(38,121,111),box,border_radius=s(6))
            if i==self.selected:pg.draw.rect(d.screen,(130,220,240),box,2,border_radius=s(6))
            d.screen.blit(d.ui_font.render(title,True,(225,232,243)),(box.x+s(15),box.y+s(14)))
        d.screen.blit(d.ui_font.render('Up/Down selects. Enter or Space confirms. Esc saves and returns to menu.',True,(160,178,200)),
                      (left,top+s(135)+len(self.options)*s(58)+s(12)))
        pg.display.flip()

    def handle(self,event):
        pg=self.display.pg
        if event.type==pg.MOUSEBUTTONDOWN and event.button==1:
            for i,box in enumerate(self.buttons):
                if box.collidepoint(event.pos):self.result=self.options[i][1]
        elif event.type==pg.KEYDOWN:
            if event.key==pg.K_UP:self.selected=(self.selected-1)%len(self.options)
            elif event.key in (pg.K_DOWN,pg.K_TAB):self.selected=(self.selected+1)%len(self.options)
            elif event.key in (pg.K_RETURN,pg.K_KP_ENTER,pg.K_SPACE):self.result=self.options[self.selected][1]

    def show(self):
        d=self.display;pg=d.pg;pg.mouse.set_visible(True)
        try:
            while self.result is None:
                try:
                    self.draw()
                    for event in d.events():self.handle(event)
                    d.clock.tick(60)
                except PauseGame as pause:
                    if d.on_pause is not None:d.on_pause(pause.open_report)
            return self.result
        finally:pg.mouse.set_visible(False)


class FineCalibrationMenu:
    def __init__(self,display,duration,candidate,timing):
        self.display=display;self.duration=duration;self.candidate=candidate;self.timing=timing
        self.selected=0;self.result=None

    def draw(self):
        d=self.display;pg=d.pg;d.clear();s=d.px
        left=max(s(20),(d.width-s(850))//2);top=max(s(20),(d.height-s(380))//2)
        lines=[f'Calibration confirmed: {self.duration:.2f} ms',
               'Use this exposure, or optionally refine it with more peripheral questions.',
               'Fine calibration aims for a 5 ms bracket, limited by monitor refresh.']
        if self.candidate is not None:
            lines += [f'Next test: {self.candidate:.2f} ms. One display frame: {self.timing["frame_ms"]:.2f} ms.',
                      'Trials still use whole frames; a true 5 ms change is not always possible.']
        else:
            lines += ['No finer verified step is available within the current calibration bracket.',
                      'The calibration floor or display timing limits further refinement.']
        lines += ['Exposure stays fixed once the measured run starts.']
        for i,line in enumerate(lines):
            d.screen.blit(d.ui_font.render(line,True,(225,232,243)),(left,top+i*s(36)))
        self.buttons=[]
        for i,title in enumerate((f'Use {self.duration:.2f} ms','Fine-tune exposure')):
            box=pg.Rect(left+i*s(430),top+s(245),s(410),s(48));self.buttons.append(box)
            enabled=i==0 or self.candidate is not None
            pg.draw.rect(d.screen,(38,121,111) if enabled else (29,42,60),box,border_radius=s(6))
            if i==self.selected:pg.draw.rect(d.screen,(130,220,240),box,2,border_radius=s(6))
            d.screen.blit(d.ui_font.render(title,True,(225,232,243) if enabled else (110,124,140)),(box.x+s(15),box.y+s(14)))
        d.screen.blit(d.ui_font.render('Left/Right selects. Enter or Space confirms. Esc saves and returns to menu.',True,(160,178,200)),(left,top+s(320)))
        pg.display.flip()

    def handle(self,event):
        pg=self.display.pg
        if event.type==pg.MOUSEBUTTONDOWN and event.button==1:
            for i,box in enumerate(self.buttons):
                if box.collidepoint(event.pos) and (i==0 or self.candidate is not None):self.result=bool(i)
        elif event.type==pg.KEYDOWN:
            if event.key in (pg.K_LEFT,pg.K_RIGHT,pg.K_TAB) and self.candidate is not None:self.selected=1-self.selected
            elif event.key in (pg.K_RETURN,pg.K_KP_ENTER,pg.K_SPACE):self.result=bool(self.selected)

    def show(self):
        d=self.display;pg=d.pg;pg.mouse.set_visible(True)
        try:
            while self.result is None:
                try:
                    self.draw()
                    for event in d.events():self.handle(event)
                    d.clock.tick(60)
                except PauseGame as pause:
                    if d.on_pause is not None:d.on_pause(pause.open_report)
                    # A pause can change the synchronization check.
                    if not getattr(d,'timing',{}).get('sync_verified'):
                        self.candidate=None;self.selected=0
            return self.result
        finally:pg.mouse.set_visible(False)
