"""Pause controls; raw events keep browser focus changes from closing the game."""
from datetime import datetime, timezone
import webbrowser

from game_core import save_session, measured_trials, trial_budget, export_heatmaps, QuitGame, ReturnToMenu


class PauseMenu:
    def __init__(self, display, session, path):
        self.display, self.session, self.path = display, session, path
        self.notice = 'Your completed answers are saved.'
        self.buttons = {}
        self.action = None

    def generate(self):
        try:
            svg, png = export_heatmaps(self.path, self.session)
            self.notice = 'SVG and PNG saved. Return here and choose Continue when ready.'
            # Minimize the fullscreen game so the browser report is accessible.
            self.display.pg.display.iconify()
            if not webbrowser.open(svg.resolve().as_uri()):
                self.notice = 'Reports saved in the saves folder; browser could not be opened.'
        except (OSError, ValueError, ImportError) as error:
            self.notice = 'Could not open the report. Your answers remain saved.'
            print('Heatmap export error:', error)

    def draw(self):
        d, pg = self.display, self.display.pg
        d.clear()
        left, top = (d.width-760)//2, (d.height-475)//2
        def label(text,y,color=(225,232,243)):
            d.screen.blit(d.ui_font.render(text,True,color),(left,y))
        label('PAUSED',top)
        label(f'{len(measured_trials(self.session))} / {trial_budget(self.session)} measured answers saved',top+40)
        label('An interrupted question restarts when you continue.',top+77,(160,178,200))
        calibrating=getattr(d,'calibration_active',False) or getattr(d,'intro_active',False)
        for i,(action,title) in enumerate((('resume','Continue  [P / Space]'),
                                         ('heatmap','Generate and open heatmap  [H]'),
                                         ('menu','Save and return to main menu  [M / Esc]' if calibrating else 'Save and return to main menu  [M]'),
                                         ('quit','Save and exit  [Q]' if calibrating else 'Save and exit  [Q / Esc]'))):
            box = pg.Rect(left,top+125+i*65,760,50)
            self.buttons[action] = box
            pg.draw.rect(d.screen,(38,121,111) if action=='resume' else (36,59,83),box,border_radius=6)
            d.screen.blit(d.ui_font.render(title,True,(225,232,243)),(left+18,box.y+15))
        label(self.notice,top+410,(160,178,200))
        label('No answers or response time are recorded while paused.',top+445,(160,178,200))
        pg.display.flip()

    def handle(self,event):
        pg = self.display.pg
        action = None
        if event.type == pg.QUIT:
            action = 'quit'
        elif event.type == pg.KEYDOWN:
            if event.key in (pg.K_p,pg.K_SPACE,pg.K_RETURN):
                action = 'resume'
            elif event.key == pg.K_h:
                action = 'heatmap'
            elif event.key == pg.K_m:
                action = 'menu'
            elif event.key==pg.K_ESCAPE and (getattr(self.display,'calibration_active',False) or getattr(self.display,'intro_active',False)):
                action='menu'
            elif event.key in (pg.K_q,pg.K_ESCAPE):
                action = 'quit'
        elif event.type == pg.MOUSEBUTTONDOWN and event.button == 1:
            action = next((a for a,b in self.buttons.items() if b.collidepoint(event.pos)),None)
        if action == 'heatmap':
            self.generate()
        elif action:
            self.action = action

    def show(self, open_report=False):
        pg = self.display.pg
        pg.mouse.set_visible(True)
        try:
            # Clear the stimulus before performing any potentially slow export.
            self.draw()
            if open_report:
                self.generate()
            while self.action is None:
                self.draw()
                for event in pg.event.get():
                    self.handle(event)
                    if self.action is not None:
                        break
                self.display.clock.tick(60)
            return self.action
        finally:
            pg.mouse.set_visible(False)


def pause_session(display, session, path, open_report=False):
    previous_status = session['status']
    if previous_status not in ('complete','no_peripheral_success','practice_incomplete'):
        session['status'] = 'paused'
    entry = dict(started_at=datetime.now(timezone.utc).isoformat(),
                 completed_trials=len(session['trials']))
    session.setdefault('pauses',[]).append(entry)
    save_session(path,session)
    action=PauseMenu(display,session,path).show(open_report)
    if action in ('menu','quit'):
        entry['action']=action
        entry['left_at']=datetime.now(timezone.utc).isoformat()
        save_session(path,session)
        if action=='menu':raise ReturnToMenu
        raise QuitGame
    entry['resumed_at'] = datetime.now(timezone.utc).isoformat()
    session['status'] = previous_status
    save_session(path,session)
