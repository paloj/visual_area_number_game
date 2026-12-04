"""Select a saved run without command-line arguments."""
from datetime import datetime
from pathlib import Path
from game_core import load_session, measured_trials, trial_budget, progress_text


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
            available,reason=self.availability(s,action)
            if not available:
                self.error=reason
            else:
                self.result=dict(resume=path,extend=0,fill_gaps=None)
            return
        if s.get('sampling')=='wall_break':
            self.error='Wall Break has no question limit. Choose Continue for an unfinished board.'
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

    @staticmethod
    def mode_name(session):
        if session.get('sampling')=='wall_break':
            return 'Wall Break / '+session.get('wall_difficulty','easy').title()
        return {'wall_break':'Wall Break','whole_screen':'Whole screen',
                'adaptive':'Expand from center','uniform':'Uniform grid'}.get(
                    session.get('sampling'),'Legacy run')

    @staticmethod
    def exposure_name(session):
        return f'{session.get("exposure_ms")} ms fixed' if session.get('exposure_ms') else 'calibrated exposure'

    @staticmethod
    def status_name(session):
        status=session.get('status')
        if session.get('sampling')=='wall_break' and status=='complete':
            from wall_break import board_complete
            return 'Board cleared' if board_complete(session) else 'Ready to continue'
        return {'paused':'Paused','complete':'Complete','practice_incomplete':'Calibration incomplete',
                'no_peripheral_success':'No peripheral success','measurement':'In progress',
                'practice':'Calibration in progress'}.get(status,status or 'Unknown')

    def availability(self,session,action):
        if session.get('sampling')=='wall_break':
            from wall_break import board_complete
            from calibration import timing_interrupted
            if action!='continue':return False,'Wall Break has no limit. Use Continue.'
            if board_complete(session):return False,'This board is already cleared. Start a new run.'
            if session.get('status')=='practice_incomplete' and not timing_interrupted(session):
                return False,'Calibration did not finish successfully. Start a new run.'
            return True,''
        if action=='continue':
            from calibration import timing_interrupted
            available=timing_interrupted(session) or (
                len(measured_trials(session))<trial_budget(session) and
                session.get('status') not in ('complete','no_peripheral_success','practice_incomplete'))
            return available, '' if available else 'This run has ended.'
        if action=='fill' and session.get('sampling')!='adaptive':
            return False,'Fill gaps is available only for Expand from center runs.'
        available=(session.get('sampling') in ('adaptive','whole_screen','wall_break')
                   and bool(measured_trials(session)))
        return available,'' if available else 'This run cannot be extended.'

    def draw(self):
        d,pg=self.display,self.display.pg
        d.clear()
        s=d.px
        left,top=(d.width-s(820))//2,max(s(10),(d.height-s(680))//2)
        def label(text,x,y,color=(225,232,243)):
            d.screen.blit(d.ui_font.render(text,True,color),(x,y))
        label('PREVIOUS RUNS',left,top)
        label('Select a run, then choose what to do with it. Continue keeps the original file.',
              left,top+s(35),(160,178,200))
        offset=(self.selected//6)*6
        self.boxes={}
        for index,(path,session) in enumerate(self.runs[offset:offset+6],offset):
            y=top+s(80)+(index-offset)*s(55)
            box=pg.Rect(left,y,s(820),s(49));self.boxes[index]=box
            pg.draw.rect(d.screen,(35,90,105) if index==self.selected else (29,42,60),box,border_radius=s(5))
            updated=''
            try:
                updated=datetime.fromtimestamp(path.stat().st_mtime).strftime('%Y-%m-%d %H:%M')
            except OSError:
                pass
            summary=(f'{session.get("player","player")} — {self.mode_name(session)} — '
                     f'{progress_text(session)}')
            detail=(f'{self.status_name(session)} | {self.exposure_name(session)} | {updated} | '
                    f'{path.name}')
            if session.get('sampling')=='wall_break' and 'wall_active_play_seconds' in session:
                from wall_timer import play_stats_text
                detail=f'{self.status_name(session)} | {play_stats_text(session)} | {self.exposure_name(session)}'
            label(summary[:76],left+s(12),y+s(6))
            label(detail[:88],left+s(12),y+s(28),(160,178,200))
        if not self.runs:
            label('No saved sessions yet.',left,top+s(100))
        selected_session=self.runs[self.selected][1] if self.runs else {}
        wall=selected_session.get('sampling')=='wall_break'
        self.amount=pg.Rect(left,top+s(460),s(820),0 if wall else s(40))
        if wall:
            self.editing=False
            label('No question limit. Continue until the board is cleared.',left,top+s(430))
        else:
            label('Additional measured questions for a copy (includes center trials)',left,top+s(430))
            pg.draw.rect(d.screen,(35,75,100) if self.editing else (29,42,60),self.amount,border_radius=s(5))
            label(self.extra,left+s(12),top+s(470))
        self.actions={}
        unavailable_reason=''
        for i,(key,title,subtitle) in enumerate((
            ('continue','Continue','Finish this exact run'),
            ('extend','Extend','Create a copy with more questions'),
            ('fill','Fill gaps','Create an adaptive gap-filling copy')
        )):
            box=pg.Rect(left+i*s(280),top+s(525),s(260),s(48));self.actions[key]=box
            available,reason=self.availability(selected_session,key) if self.runs else (False,'No saved runs found.')
            if not available and not unavailable_reason:unavailable_reason=reason
            pg.draw.rect(d.screen,(38,121,111) if available else (33,39,48),box,border_radius=s(5))
            label(title,box.x+s(14),box.y+s(7),(225,232,243) if available else (118,127,139))
            label(subtitle,box.x+s(14),box.y+s(28),(185,202,216) if available else (92,102,116))
        self.back_box=pg.Rect(left,top+s(590),s(160),s(40))
        pg.draw.rect(d.screen,(66,55,65),self.back_box,border_radius=s(5))
        label('Back',left+s(18),top+s(600))
        message=self.error or unavailable_reason or f'Up/down or mouse wheel selects runs. {len(self.runs)} saved runs.'
        label(message,left,top+s(650),(255,160,140) if self.error else (160,178,200))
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
                    if box.collidepoint(event.pos):
                        available,reason=self.availability(self.runs[self.selected][1],action) if self.runs else (False,'No saved runs found.')
                        if available:self.activate(action)
                        else:self.error=reason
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
