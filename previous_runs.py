"""Select a saved run without command-line arguments."""
from menu_theme import BG, TEAL, card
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
            result.append((path.stat().st_mtime,path,session))
        except (ValueError,KeyError,OSError):
            continue
    return [(path,session) for _,path,session in sorted(result,key=lambda item:item[0],reverse=True)]


def latest_continuable_run(directory):
    """Read only: use the same eligibility rules as the saved-runs browser."""
    for path,session in saved_runs(directory):
        try:
            if not all(key in session for key in ('width','height','trials','schedule')):continue
            if PreviousRuns.availability(session,'continue')[0]:return path,session
        except (ValueError,KeyError,TypeError,IndexError,OverflowError):
            continue
    return None


class PreviousRuns:
    def __init__(self,display,directory):
        self.display=display
        self.runs=saved_runs(directory)
        self.selected=0
        self.run_chosen=False
        self.selected_action=None
        self.extra='800'
        self.editing=False
        self.replace=True
        self.point_question='current'
        self.point_name='Starting point'
        self.edit_field='extra'
        self.error=''
        self.result=None
        self.back=False
        self.closed=False
        self.boxes={}
        self.point_boxes={}

    def activate(self,action):
        if not self.runs:
            self.error='No saved runs found.'
            return
        path,s=self.runs[self.selected]
        if action=='save':
            from starting_points import save_starting_point
            try:
                text=self.point_question.strip().lower()
                if text!='current' and (not text.isascii() or not text.isdigit()):
                    raise ValueError('Enter a measured question number or current.')
                save_starting_point(path.parent,path,None if text=='current' else int(text),self.point_name)
                self.error='Starting point saved. Load it from New run setup.'
            except (ValueError,OSError) as error:
                self.error=str(error)
            return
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
                'adaptive':'Visual Area Benchmark','uniform':'Uniform grid'}.get(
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
                'no_peripheral_success':'No off-center success','measurement':'In progress',
                'practice':'Calibration in progress'}.get(status,status or 'Unknown')

    @staticmethod
    def availability(session,action):
        if action=='save':
            available=bool(session.get('exposure_ms')) and bool(measured_trials(session))
            return available,'' if available else 'This game has no completed measured questions.'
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
            return False,'Fill gaps is available only for Visual Area Benchmark runs.'
        available=(session.get('sampling') in ('adaptive','whole_screen','wall_break')
                   and bool(measured_trials(session)))
        return available,'' if available else 'This run cannot be extended.'

    def select_run(self,index):
        if not self.runs:return
        index=max(0,min(len(self.runs)-1,index))
        if not self.run_chosen or index!=self.selected:
            self.selected=index;self.run_chosen=True
            self.selected_action=None;self.editing=False;self.error=''

    def choose_action(self,action):
        if not self.run_chosen:
            self.error='Select a saved game first.'
            return
        available,reason=self.availability(self.runs[self.selected][1],action)
        if not available:
            self.error=reason
            return
        self.selected_action=action;self.editing=False;self.error=''

    def can_start(self):
        if not self.run_chosen or self.selected_action is None:return False
        if not self.availability(self.runs[self.selected][1],self.selected_action)[0]:return False
        return self.selected_action in ('continue','save') or (self.extra.isascii() and self.extra.isdigit()
                                                    and int(self.extra)>=2 and int(self.extra)%2==0)

    def start_selected(self):
        if not self.run_chosen:self.error='Select a saved game first.'
        elif self.selected_action is None:self.error='Choose an action first.'
        else:self.activate(self.selected_action)

    def draw(self):
        d,pg=self.display,self.display.pg
        d.screen.fill(BG);s=d.px
        left,top=(d.width-s(820))//2,max(s(10),(d.height-s(680))//2)
        def label(text,x,y,color=(225,232,243),width=None):
            # Fit by rendered pixel width, not character count or filename length.
            width=s(820) if width is None else width
            if d.ui_font.size(text)[0]>width:
                while text and d.ui_font.size(text+'...')[0]>width:text=text[:-1]
                text+='...'
            d.screen.blit(d.ui_font.render(text,True,color),(x,y))
        d.screen.blit(d.title_font.render('Continue previous game',True,TEAL),(left,top))
        label('1. Select a game   2. Choose an action   3. Start',left,top+s(35),(160,178,200))
        offset=(self.selected//6)*6
        self.boxes={}
        for index,(path,session) in enumerate(self.runs[offset:offset+6],offset):
            y=top+s(80)+(index-offset)*s(55)
            box=pg.Rect(left,y,s(820),s(49));self.boxes[index]=box
            selected=self.run_chosen and index==self.selected
            card(d,box,selected=selected)
            updated=''
            try:updated=datetime.fromtimestamp(path.stat().st_mtime).strftime('%Y-%m-%d %H:%M')
            except OSError:pass
            summary=f'{session.get("player","player")} - {self.mode_name(session)} - {progress_text(session)}'
            detail=f'{self.status_name(session)} | {self.exposure_name(session)} | {updated} | {path.name}'
            if session.get('sampling')=='wall_break' and 'wall_active_play_seconds' in session:
                from wall_timer import play_stats_text
                detail=f'{self.status_name(session)} | {play_stats_text(session)} | {self.exposure_name(session)}'
            label(summary,left+s(12),y+s(6),width=box.width-s(24))
            label(detail,left+s(12),y+s(28),(160,178,200),width=box.width-s(24))
        if not self.runs:label('No saved sessions yet.',left,top+s(100))
        self.actions={}
        descriptions=dict(continue_='Continue this game in its original file.',
                          extend='Create a copy with additional questions; keep the original run.',
                          fill='Create an adaptive gap-filling copy; keep the original run.',
                          save='Save a named starting point without changing the original game.')
        for i,(key,title) in enumerate((('continue','Continue'),('extend','Extend'),('fill','Fill gaps'),('save','Save point'))):
            box=pg.Rect(left+i*s(208),top+s(425),s(196),s(44));self.actions[key]=box
            available=self.run_chosen and self.availability(self.runs[self.selected][1],key)[0]
            card(d,box,selected=key==self.selected_action,enabled=available)
            label(f'{i+1}  {title}',box.x+s(14),box.y+s(12),
                  (225,232,243) if available else (118,127,139),width=box.width-s(28))
        description=(descriptions['continue_' if self.selected_action=='continue' else self.selected_action]
                     if self.selected_action else 'Choose an available action.' if self.run_chosen else 'Select a saved game to enable its available actions.')
        label(description,left,top+s(482),(160,178,200))
        needs_amount=self.selected_action in ('extend','fill')
        self.amount=pg.Rect(left,top+s(540),s(820),s(40) if needs_amount else 0)
        self.point_boxes={}
        if needs_amount:
            label('Additional measured questions (includes center questions)',left,top+s(510))
            card(d,self.amount,selected=self.editing)
            label(self.extra,left+s(12),self.amount.y+s(10),width=self.amount.width-s(24))
        if self.selected_action=='save':
            for i,(key,title,value) in enumerate((('question','Measured question number, or current',self.point_question),
                                                   ('name','Starting point name',self.point_name))):
                x=left+i*s(415)
                label(title,x,top+s(510),width=s(395))
                box=pg.Rect(x,top+s(540),s(395),s(40));self.point_boxes[key]=box
                card(d,box,selected=self.editing and self.edit_field==key)
                label(value,x+s(12),box.y+s(10),width=box.width-s(24))
        self.back_box=pg.Rect(left,top+s(600),s(160),s(40))
        self.start_box=pg.Rect(left+s(600),top+s(600),s(220),s(40))
        card(d,self.back_box)
        label('Back',self.back_box.x+s(18),self.back_box.y+s(10),width=self.back_box.width-s(36))
        ready=self.can_start()
        card(d,self.start_box,primary=True,enabled=ready)
        label('Save  [Enter]' if self.selected_action=='save' else 'Start  [Enter]',self.start_box.x+s(18),self.start_box.y+s(10),
              (225,232,243) if ready else (118,127,139),width=self.start_box.width-s(36))
        message=self.error or (f'Tab: edit question and name. Enter: save. {len(self.runs)} saved runs.'
                               if self.selected_action=='save' else
                               f'Up/down: games. Tab: actions. Enter: Start. {len(self.runs)} saved runs.')
        label(message,left,top+s(650),(255,160,140) if self.error else (160,178,200))
        pg.display.flip()

    def handle(self,event):
        pg=self.display.pg
        if event.type==pg.QUIT:self.back=True;self.closed=True
        elif event.type==pg.MOUSEBUTTONDOWN and event.button==1:
            if self.back_box.collidepoint(event.pos):self.back=True
            elif self.start_box.collidepoint(event.pos):self.start_selected()
            elif self.amount.height and self.amount.collidepoint(event.pos):self.editing,self.replace,self.edit_field=True,True,'extra'
            else:
                for field,box in self.point_boxes.items():
                    if box.collidepoint(event.pos):self.editing,self.replace,self.edit_field=True,True,field;return
                for index,box in self.boxes.items():
                    if box.collidepoint(event.pos):self.select_run(index);return
                for action,box in self.actions.items():
                    if box.collidepoint(event.pos):self.choose_action(action);return
        elif event.type==pg.MOUSEWHEEL and self.runs:
            self.select_run(self.selected-event.y if self.run_chosen else 0)
        elif event.type==pg.KEYDOWN:
            if event.key==pg.K_ESCAPE:self.back=True
            elif event.key in (pg.K_UP,pg.K_DOWN) and self.runs:
                self.select_run(self.selected+(-1 if event.key==pg.K_UP else 1) if self.run_chosen else 0)
            elif event.key in (pg.K_RETURN,pg.K_KP_ENTER):self.start_selected()
            elif event.key==pg.K_TAB and self.run_chosen:
                if self.selected_action=='save' and (not self.editing or self.edit_field=='question'):
                    self.edit_field='name' if self.editing else 'question'
                    self.editing,self.replace=True,True
                else:
                    choices=[a for a in ('continue','extend','fill','save') if self.availability(self.runs[self.selected][1],a)[0]]
                    if choices:self.choose_action(choices[(choices.index(self.selected_action)+1)%len(choices)] if self.selected_action in choices else choices[0])
            elif self.editing:
                attr={'extra':'extra','question':'point_question','name':'point_name'}[self.edit_field]
                value=getattr(self,attr)
                if event.key==pg.K_BACKSPACE:
                    setattr(self,attr,'' if self.replace else value[:-1]);self.replace=False
                else:
                    text=getattr(event,'unicode','')
                    allowed=(text.isprintable() if self.edit_field=='name' else
                             text.isascii() and (text.isdigit() or self.edit_field=='question' and text.isalpha()))
                    if text and allowed:
                        setattr(self,attr,(('' if self.replace else value)+text)[:80 if self.edit_field=='name' else 12]);self.replace=False
            elif event.key in (pg.K_1,pg.K_2,pg.K_3,pg.K_4):self.choose_action(('continue','extend','fill','save')[event.key-pg.K_1])

    def show(self):
        while not self.back and self.result is None:
            self.draw()
            for event in self.display.menu_events(self):self.handle(event)
            self.display.clock.tick(60)
        return self.result
