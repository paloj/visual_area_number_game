"""Select a saved run without command-line arguments."""
from pathlib import Path
from game_core import load_session, measured_trials, trial_budget


def saved_runs(directory):
    result=[]
    for path in Path(directory).glob('*.json'):
        try:
            session=load_session(path)
            if not isinstance(session.get('trials'),list) or 'schedule' not in session:
                continue
            result.append((path,session))
        except (ValueError,KeyError,OSError):
            continue
    return sorted(result,key=lambda item:item[0].stat().st_mtime,reverse=True)


class PreviousRuns:
    def __init__(self,display,directory):
        self.display=display
        self.runs=saved_runs(directory)
        self.selected=0
        self.extra='800'
        self.editing=False
        self.replace=True
        self.error=''
        self.result=None
        self.back=False
        self.closed=False
        self.boxes={}

    def activate(self,action):
        if not self.runs:
            self.error='No saved runs found.'
            return
        path,s=self.runs[self.selected]
        if action=='continue':
            from calibration import timing_interrupted
            if not timing_interrupted(s) and (len(measured_trials(s))>=trial_budget(s) or s['status'] in ('complete','no_peripheral_success','practice_incomplete')):
                self.error='This run has ended. Choose Extend or Fill gaps.'
            else:
                self.result=dict(resume=path,extend=0,fill_gaps=None)
            return
        if not self.extra.isdigit() or int(self.extra)<2 or int(self.extra)%2:
            self.error='Additional questions must be an even number, at least 2.'
            return
        if s.get('sampling') not in ('adaptive','whole_screen','wall_break') or not measured_trials(s):
            self.error='Select a run with measured answers that supports extension.'
            return
        if action!='extend' and s.get('sampling')!='adaptive':
            self.error='Fill gaps is for adaptive tests. Use Extend for this mode.'
            return
        if action=='extend':
            self.result=dict(resume=path,extend=int(self.extra),fill_gaps=None)
        else:
            self.result=dict(resume=None,extend=0,fill_gaps=path,questions=int(self.extra))

    def draw(self):
        d,pg=self.display,self.display.pg
        d.clear()
        left,top=(d.width-820)//2,max(10,(d.height-680)//2)
        def label(text,x,y,color=(225,232,243)):
            d.screen.blit(d.ui_font.render(text,True,color),(x,y))
        label('PREVIOUS RUNS',left,top)
        label('Continue keeps settings. Extend and Fill gaps create a separate file.',left,top+35,(160,178,200))
        offset=(self.selected//6)*6
        self.boxes={}
        for index,(path,s) in enumerate(self.runs[offset:offset+6],offset):
            y=top+80+(index-offset)*55
            box=pg.Rect(left,y,820,49);self.boxes[index]=box
            pg.draw.rect(d.screen,(35,90,105) if index==self.selected else (29,42,60),box,border_radius=5)
            mode='Wall Break' if s.get('sampling')=='wall_break' else s.get('sampling','legacy')
            text=f'{s.get("player","player")} | {len(measured_trials(s))}/{trial_budget(s)} | {s.get("exposure_ms") or "practice"} ms | {mode}'
            label(text[:76],left+12,y+6)
            label(path.name[:82],left+12,y+28,(160,178,200))
        if not self.runs:
            label('No saved sessions yet.',left,top+100)
        label('Additional questions for Extend / Fill gaps (includes center trials)',left,top+430)
        self.amount=pg.Rect(left,top+460,820,40)
        pg.draw.rect(d.screen,(35,75,100) if self.editing else (29,42,60),self.amount,border_radius=5)
        label(self.extra,left+12,top+470)
        self.actions={}
        for i,(key,title) in enumerate((('continue','Continue'),('extend','Extend'),('fill','Fill gaps'))):
            box=pg.Rect(left+i*280,top+525,260,48);self.actions[key]=box
            pg.draw.rect(d.screen,(38,121,111),box,border_radius=5)
            label(title,box.x+18,box.y+14)
        self.back_box=pg.Rect(left,top+590,160,40)
        pg.draw.rect(d.screen,(66,55,65),self.back_box,border_radius=5)
        label('Back',left+18,top+600)
        label(self.error or f'Up/down or mouse wheel selects runs. {len(self.runs)} saved runs.',left,top+650,
              (255,160,140) if self.error else (160,178,200))
        pg.display.flip()

    def handle(self,event):
        pg=self.display.pg
        if event.type==pg.QUIT:
            self.back=True;self.closed=True
        elif event.type==pg.MOUSEBUTTONDOWN and event.button==1:
            if self.back_box.collidepoint(event.pos):self.back=True
            elif self.amount.collidepoint(event.pos):self.editing,self.replace=True,True
            else:
                for index,box in self.boxes.items():
                    if box.collidepoint(event.pos):
                        self.selected=index;self.editing=False;self.error=''
                for action,box in self.actions.items():
                    if box.collidepoint(event.pos):self.activate(action)
        elif event.type==pg.MOUSEWHEEL and self.runs:
            self.selected=max(0,min(len(self.runs)-1,self.selected-event.y))
        elif event.type==pg.KEYDOWN:
            if event.key==pg.K_ESCAPE:self.back=True
            elif event.key in (pg.K_UP,pg.K_DOWN) and self.runs:
                self.selected=max(0,min(len(self.runs)-1,self.selected+(-1 if event.key==pg.K_UP else 1)))
            elif event.key==pg.K_RETURN:self.activate('continue')
            elif self.editing:
                if event.key==pg.K_BACKSPACE:
                    self.extra='' if self.replace else self.extra[:-1];self.replace=False
                else:
                    text=getattr(event,'unicode','')
                    if text.isascii() and text.isdigit():
                        self.extra=(('' if self.replace else self.extra)+text)[:6];self.replace=False

    def show(self):
        while not self.back and self.result is None:
            self.draw()
            for event in self.display.pg.event.get():self.handle(event)
            self.display.clock.tick(60)
        return self.result
