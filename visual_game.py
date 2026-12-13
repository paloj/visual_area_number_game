"""Run the visual-area game on Windows, Linux and macOS."""
from game_core import session_problem, question_answer, stimulus_sizes
import argparse
from itertools import count
import os
from datetime import datetime, timezone
from pathlib import Path
import random
import re
import time

from game_core import (SCHEMA_VERSION, adaptive_layout, adaptive_pair, layout,
                       trial_budget, choose_exposure, load_session,
                       make_schedule, measured_trials, progress_text, question, save_session,
                       write_heatmap, export_heatmaps, question_text, session_question, QuitGame, PauseGame, ReturnToMenu)
from sampling_modes import whole_screen_plan, whole_screen_schedule
from advanced_settings import DEFAULTS, validate as validate_advanced, rgb, DEFAULT_KEY_BINDINGS, key_label, question_delay_ms
from player_settings import load_key_bindings, load_app_settings
from timing import display_metadata, assess_refresh, exposure_plan, exposure_alternatives, trial_quality
from ui_scale import resolve_scale, scaled

PRACTICE_DURATIONS = [1000, 750, 500, 350, 250, 150]
PRACTICE_COUNT = 10


def show_intro(display, lines, preferences_path):
    """Optional startup summary; practice, breaks and result messages stay visible."""
    if not getattr(display,'app_settings',{}).get('show_intro',True):return
    display.intro_preferences_path=preferences_path
    try:display.message(lines)
    finally:display.intro_preferences_path=None


class Display:
    def __init__(self, windowed=False, size=None):
        import pygame
        if not getattr(pygame,'IS_CE',False):
            raise ImportError('This game requires pygame-ce. Run Install Game.bat on Windows or follow the README migration instructions.')
        if os.name=='nt':os.environ.setdefault('SDL_RENDER_DRIVER','direct3d11')
        self.pg = pygame
        self.release_key_codes=tuple(sorted({value for name,value in vars(pygame).items()
                                            if name.startswith('K_') and isinstance(value,int)}))
        pygame.init()
        pygame.key.set_repeat()
        self.windowed=windowed
        resolution=(size or (1280,900)) if windowed else pygame.display.get_desktop_sizes()[0]
        flags=0 if windowed else pygame.FULLSCREEN
        self.vsync_requested=pygame.display.get_driver()!='dummy'
        self.backend_error=None
        try:
            self.screen=pygame.display.set_mode(resolution,flags | (pygame.SCALED if self.vsync_requested else 0),vsync=1 if self.vsync_requested else 0)
        except pygame.error as error:
            self.backend_error=str(error);self.vsync_requested=False
            self.screen=pygame.display.set_mode(resolution,flags)
        self.width, self.height = self.screen.get_size()
        pygame.display.set_caption("Visual area number game")
        self.font = pygame.font.Font(None, 32)
        self.set_ui_scale('auto')
        self.clock = pygame.time.Clock()
        self.on_pause = None
        self.deferred_pause = None
        self.advanced=DEFAULTS.copy()
        self.key_bindings=dict(DEFAULT_KEY_BINDINGS)
        self.timing=dict(sync_verified=False,frame_ms=None,timing_status='not_checked')
        self.timing_history_index=0
        self.wall_session=None
        self.wall_cache=None
        self.wall_timer=None
        self.calibration_active=False
        self.intro_active=False

        self.digit_keys = {getattr(pygame, f'K_{n}'): n for n in range(10)}
        self.digit_keys.update({getattr(pygame, f'K_KP{n}'): n for n in range(10)})
        pygame.mouse.set_visible(False)
        from input_actions import InputActions
        self.inputs=InputActions(pygame)
        self.input_context="info"

    def set_ui_scale(self,setting):
        """Size menu text and layout for this screen; stimulus sizes are never touched."""
        self.ui_scale=resolve_scale(setting,self.width,self.height)
        self.ui_font=self.pg.font.Font(None,self.px(26))
        self.title_font=self.pg.font.Font(None,self.px(32))
        self.small_font=self.pg.font.Font(None,self.px(20))

    def apply_app_settings(self,app):
        self.app_settings=app
        self.set_ui_scale(app.get('ui_scale','auto'))

    def px(self,value):
        return scaled(value,self.ui_scale)

    def action_for_key(self, key):
        return next((action for action, letter in self.key_bindings.items()
                     if getattr(self.pg, 'K_' + letter) == key), None)

    def answer_for_key(self, key):
        if key in self.digit_keys:
            return self.digit_keys[key]
        action = self.action_for_key(key)
        return int(action.split('_')[1]) if action and action.startswith('answer_') else None

    def menu_events(self,menu,calibration=False):
        from controller_navigation import menu_events
        return menu_events(self,menu,self.events(context='menu') if calibration else None)

    def events(self,context=None):
        pg = self.pg
        context=context or self.input_context
        events = self.inputs.events(pg.event.get(),context,self.key_bindings)
        publish=getattr(self,'keypad_publish',None) if context=='game' else None
        for event in events:
            action=getattr(event,'input_action',None)
            if publish and event.type==pg.KEYDOWN and not getattr(event,'repeat',False):
                number=int(action.split('_')[1]) if action and action.startswith('answer_') else self.answer_for_key(event.key)
                if number is not None:publish(number)
            if getattr(event,'input_source',None)=='controller':
                if action in ('disconnect','pause','heatmap'):
                    raise PauseGame(open_report=action=='heatmap')
                if action=='toggle':event.key=pg.K_i
            if event.type==pg.KEYDOWN and event.key==pg.K_ESCAPE and (self.calibration_active or self.intro_active):
                raise ReturnToMenu
            if event.type == pg.QUIT or (event.type == pg.KEYDOWN and event.key==pg.K_ESCAPE):
                raise PauseGame
            if event.type == pg.KEYDOWN and self.action_for_key(event.key) in ('pause', 'heatmap'):
                raise PauseGame(open_report=self.action_for_key(event.key) == 'heatmap')
            # Pause and retry instead of including time spent outside the game.
            if event.type == pg.WINDOWFOCUSLOST:
                raise PauseGame
            if event.type == getattr(pg,'WINDOWDISPLAYCHANGED',-1):
                raise PauseGame
        return events

    def choose_exposure(self,requested,alternatives,timing):
        from calibration_ui import ExposureChoiceMenu
        return ExposureChoiceMenu(self,requested,alternatives,timing).show()

    def choose_fine_calibration(self,duration,candidate,timing):
        from calibration_ui import FineCalibrationMenu
        return FineCalibrationMenu(self,duration,candidate,timing).show()

    def clear(self):
        self.screen.fill(rgb(self.advanced['background_hex']))

    def trial_background(self,phase):
        self.clear()
        if self.wall_session is not None and phase=='measurement':
            from wall_break import draw_board
            key=len(self.wall_session['trials'])
            if self.wall_cache is None or self.wall_cache[0]!=key:
                draw_board(self,self.wall_session)
                self.wall_cache=(key,self.screen.copy())
            self.screen.blit(self.wall_cache[1],(0,0))

    def draw_wall_feedback(self,row,progress,old_board=False):
        undo=row.get('wall_undo_cell')
        x,y=row['x'],row['y']
        if undo is not None:
            columns,rows=layout(self.wall_session);r,c=divmod(undo,columns)
            x=round(self.width/2+(c-columns//2)*self.wall_session['spacing'])
            y=round(self.height/2+(r-rows//2)*self.wall_session['spacing'])
        size=self.wall_session['spacing']-4
        if row['correct'] and row.get('wall_broke',True):
            if old_board:
                box=self.pg.Rect(0,0,size,size);box.center=(x,y)
                self.pg.draw.rect(self.screen,rgb(self.advanced['background_hex']),box)
            for dx,dy in ((-1,-1),(-1,1),(1,-1),(1,1)):
                fragment=max(1,round(size/2*(1-progress)))
                box=self.pg.Rect(0,0,fragment,fragment)
                box.center=(x+dx*size*(.25+progress*.35),y+dy*size*(.25+progress*.35))
                self.pg.draw.rect(self.screen,(65,180,147),box,border_radius=2)
        else:
            box=self.pg.Rect(0,0,size,size);box.center=(x,y)
            color=(65,180,147) if row['correct'] else (255,185,80) if undo is not None else (202,105,90)
            self.pg.draw.rect(self.screen,color,box,2,border_radius=3)
            if old_board and row.get('feedback_hits'):
                from wall_break import draw_cracks
                draw_cracks(self.pg,self.screen,box,row['feedback_hits'],
                            rgb(self.advanced['wall_crack_hex']),self.advanced.get('wall_crack_opacity',100))

    def wall_feedback(self,row):
        if row['kind']!='peripheral' and row.get('wall_undo_cell') is None:return
        start=time.perf_counter()
        try:
            while time.perf_counter()-start<.18:
                self.events()
                progress=min(1,(time.perf_counter()-start)/.18)
                self.trial_background('measurement');self.fixation()
                self.draw_wall_feedback(row,progress)
                self.pg.display.flip();self.clock.tick(120)
        except PauseGame as pause:
            if self.on_pause is not None:self.on_pause(pause.open_report)
            else:raise

    def fixation(self):
        pg = self.pg
        x, y = self.width // 2, self.height // 2
        color=rgb(self.advanced['fixation_hex'])
        arm=self.advanced.get('fixation_size_px',5)
        pg.draw.line(self.screen, color, (x-arm, y), (x+arm, y), 1)
        pg.draw.line(self.screen, color, (x, y-arm), (x, y+arm), 1)

    def configure(self, settings):
        self.advanced=validate_advanced(settings)
        self.font=self.pg.font.Font(None,self.advanced['font_size'])
        self._fitted_font_key=None

    def check_timing(self):
        metadata=display_metadata(self.pg)
        stamps=[]
        self.clear();self.fixation()
        for _ in range(70):
            for event in self.inputs.events(self.pg.event.get(),'info',self.key_bindings):
                if event.type==self.pg.KEYDOWN and event.key==self.pg.K_ESCAPE and (self.calibration_active or self.intro_active):
                    raise ReturnToMenu
                if event.type==self.pg.QUIT or (event.type==self.pg.KEYDOWN and event.key==self.pg.K_ESCAPE):
                    raise ReturnToMenu
            self.pg.display.flip();stamps.append(time.perf_counter())
        intervals=[(b-a)*1000 for a,b in zip(stamps[9:],stamps[10:])]
        self.timing={**metadata,**assess_refresh(intervals,metadata['refresh_hz'],
                     self.vsync_requested,metadata['renderer_vsync'],
                     strict=self.advanced.get('timing_check')=='strict'),
                     'vsync_requested':self.vsync_requested,'fullscreen':not self.windowed,
                     'logical_resolution':[self.width,self.height],
                     'backend_error':self.backend_error,'checked_at':datetime.now(timezone.utc).isoformat()}
        return self.timing

    def release_keys(self):
        # ScancodeWrapper indexing takes key constants, not sequential indices.
        # Numpad, arrows and modifiers use keycodes outside range(len(pressed)).
        while True:
            self.events()
            pressed=self.pg.key.get_pressed()
            if not any(pressed[key] for key in self.release_key_codes) and not self.inputs.pressed():
                return
            self.clock.tick(240)

    def flush_deferred_pause(self):
        # A pause during a peripheral question is recorded as a miss first, then shown.
        pause, self.deferred_pause = self.deferred_pause, None
        if pause is None:
            return
        if self.on_pause is None:
            raise pause
        self.on_pause(pause.open_report)

    def message(self, lines):
        self.flush_deferred_pause()
        while True:
            try:
                return self._message(lines)
            except PauseGame as pause:
                if self.on_pause is None:
                    raise
                self.on_pause(pause.open_report)

    def _message(self, lines):
        self.release_keys()
        from info_views import draw_information
        from menu_theme import card
        offset=draw_information(self,lines)
        pg=self.pg
        intro_path=getattr(self,'intro_preferences_path',None)
        checkbox=pg.Rect(self.px(20),self.height-self.px(50),self.width-self.px(40),self.px(36))
        def draw_checkbox():
            card(self,checkbox)
            checked=not self.app_settings.get('show_intro',True)
            text=('[x] ' if checked else '[ ] ')+"Don't show again   [I]  (restore in Customize > Interface)"
            self.screen.blit(self.small_font.render(text,True,(225,232,243)),checkbox.topleft)
            pg.display.flip()
        visible=pg.mouse.get_visible()
        try:
            if intro_path is not None:
                pg.mouse.set_visible(True)
                draw_checkbox()
            pg.display.flip()
            while True:
                for e in self.events():
                    if e.type==pg.MOUSEWHEEL or (e.type==pg.KEYDOWN and e.key in (pg.K_UP,pg.K_DOWN)):
                        delta=-e.y if e.type==pg.MOUSEWHEEL else (-1 if e.key==pg.K_UP else 1)
                        offset=draw_information(self,lines,offset+delta*self.px(56))
                        if intro_path is not None:draw_checkbox()
                        pg.display.flip()
                    if intro_path is not None and ((e.type==pg.KEYDOWN and e.key==pg.K_i) or
                            (e.type==pg.MOUSEBUTTONDOWN and e.button==1 and checkbox.collidepoint(e.pos))):
                        from player_settings import load_preferences, save_preferences
                        self.app_settings['show_intro']=not self.app_settings.get('show_intro',True)
                        prefs=load_preferences(intro_path)
                        save_preferences(intro_path,prefs.get('name','player'),prefs,
                                         prefs.get('key_bindings'),self.app_settings)
                        draw_checkbox()
                    if e.type==pg.KEYDOWN and e.key in (pg.K_SPACE,pg.K_RETURN,pg.K_KP_ENTER):
                        self.release_keys()
                        return
                self.clock.tick(120)
        finally:
            pg.mouse.set_visible(visible)

    def trial(self, target, exposure_ms, timeout_ms, phase, number):
        self.flush_deferred_pause()
        while True:
            try:
                previous_context=self.input_context
                self.input_context='game'
                try:return self._trial(target, exposure_ms, timeout_ms, phase, number)
                finally:self.input_context=previous_context
            except PauseGame as pause:
                if self.on_pause is None:
                    raise
                self.on_pause(pause.open_report)

    def _trial(self, target, exposure_ms, timeout_ms, phase, number):
        pg = self.pg
        plan=exposure_plan(exposure_ms,self.timing)
        frames=plan['exposure_frames']
        shown_question = question_text(target)
        font=self.font
        spacing=getattr(self,'wall_text_spacing',None)
        if spacing and self.advanced.get('fit_text_to_square'):
            from stimulus_preview import fitted_font
            key=(spacing,self.advanced['fit_font_min'],self.advanced['fit_font_max'],self.advanced['operations'])
            if getattr(self,'_fitted_font_key',None)!=key:
                self._fitted_font,self._fitted_font_size=fitted_font(pg,self.advanced,spacing)
                self._fitted_font_key=key
            font=self._fitted_font
        text = font.render(shown_question, True, rgb(self.advanced['text_hex']))
        # Prepare both surfaces before timing starts. No font rendering during exposure.
        self.trial_background(phase);self.fixation();blank=self.screen.copy()
        self.trial_background(phase)
        if target['kind']=='peripheral':self.fixation()
        self.screen.blit(text,text.get_rect(center=(target['x'],target['y'])))
        stimulus=self.screen.copy()
        feedback_rows={}
        if self.wall_session is not None and phase=='measurement':
            from wall_break import annotate_result
            for correct in (False,True):
                row=dict(target,correct=correct)
                annotate_result(self.wall_session,row)
                if correct and row.get('wall_broke') is False:
                    from wall_break import board_details
                    damage=board_details(self.wall_session,include_damage=True)[5]
                    row['feedback_hits']=damage.get(row['cell'],0)+1
                if row['kind']=='peripheral' or row.get('wall_undo_cell') is not None:
                    feedback_rows[correct]=row
        self.release_keys()
        self.screen.blit(blank,(0,0))
        pg.display.flip()
        delay_ms=question_delay_ms(self.advanced,plan['planned_exposure_ms'])
        end = time.perf_counter() + delay_ms/1000
        while time.perf_counter() < end:
            self.events()  # Responses before onset are ignored.
            self.clock.tick(240)
        self.release_keys()
        pre_onset=None
        if frames:
            for _ in range(2):
                self.screen.blit(blank,(0,0));pg.display.flip()
            pre_onset=time.perf_counter()
        self.screen.blit(stimulus,(0,0))
        pg.display.flip()
        onset = time.perf_counter()
        response, outcome, rt = None, None, None
        response_source=None;response_controller=None
        actual = None
        intervals=[];previous=onset;presented=0
        feedback=None;feedback_start=None
        while True:
            now = time.perf_counter()
            elapsed = (now-onset)*1000
            try:
                events = self.events()
            except PauseGame as pause:
                # Restarting would show the peripheral question again.
                if target['kind'] != 'peripheral' and outcome is None:
                    raise
                self.deferred_pause = pause
                events = []
                if outcome is None:
                    outcome, rt = "paused", elapsed
                    self.screen.blit(blank,(0,0));pg.display.flip()
                    if actual is None:actual=(time.perf_counter()-onset)*1000
                    break
            for event in events:
                if event.type != pg.KEYDOWN or outcome is not None:
                    continue
                if elapsed >= timeout_ms:
                    continue
                action=getattr(event,'input_action',None)
                response=int(action.split('_')[1]) if action and action.startswith('answer_') else self.answer_for_key(event.key)
                if response is not None:
                    outcome = "answer"
                elif event.key == pg.K_SPACE:
                    outcome = "unsure"
                else:
                    continue
                response_source=getattr(event,'input_source','keyboard')
                response_controller=getattr(event,'controller_name',None)
                rt = (time.perf_counter()-onset)*1000
                feedback=feedback_rows.get(outcome=='answer' and response==question_answer(target))
                if feedback is not None:feedback_start=time.perf_counter()
            if outcome is None and elapsed >= timeout_ms:
                outcome, rt = "timeout", timeout_ms
            feedback_active=feedback_start is not None and now-feedback_start<.18
            if actual is None:
                if frames:
                    presented+=1
                    showing_stimulus=presented!=frames
                    self.screen.blit(stimulus if showing_stimulus else blank,(0,0))
                    if feedback is not None:
                        self.draw_wall_feedback(feedback,min(1,(time.perf_counter()-feedback_start)/.18),old_board=True)
                        if showing_stimulus:self.screen.blit(text,text.get_rect(center=(target['x'],target['y'])))
                    pg.display.flip()
                    now=time.perf_counter();intervals.append((now-previous)*1000);previous=now
                    if presented==frames:actual=(now-onset)*1000
                elif elapsed>=plan['planned_exposure_ms']:
                    self.screen.blit(blank,(0,0))
                    if feedback is not None:self.draw_wall_feedback(feedback,min(1,(time.perf_counter()-feedback_start)/.18),old_board=True)
                    pg.display.flip()
                    actual=(time.perf_counter()-onset)*1000
                elif feedback_active:
                    self.screen.blit(stimulus,(0,0))
                    self.draw_wall_feedback(feedback,min(1,(time.perf_counter()-feedback_start)/.18),old_board=True)
                    self.screen.blit(text,text.get_rect(center=(target['x'],target['y'])))
                    pg.display.flip()
            elif feedback_active:
                self.screen.blit(blank,(0,0))
                self.draw_wall_feedback(feedback,min(1,(time.perf_counter()-feedback_start)/.18),old_board=True)
                pg.display.flip()
            # Keep exposure fixed even if the player answers early.
            if actual is not None and outcome is not None and not feedback_active:
                break
            # Animation pacing must never slow the exposure-off deadline check.
            if feedback_active and actual is not None:self.clock.tick(120)
            elif not frames or actual is not None:self.clock.tick(1000)
        quality=trial_quality(self.timing,intervals,frames,actual,plan['planned_exposure_ms'],
                              (onset-pre_onset)*1000 if pre_onset else None,
                              strict=self.advanced.get('timing_check')=='strict')
        return dict(trial=number, phase=phase, **target, exposure_ms=exposure_ms,
                    **plan,**quality,display_check_index=self.timing_history_index,
                    timing_mode='frame_counted' if frames else 'software_timer',
                    present_intervals_ms=[round(v,4) for v in intervals],
                    input_poll_bound_ms=self.timing.get('frame_ms') if frames else None,
                    question_text=shown_question,rendered_font_size=(self._fitted_font_size if spacing and self.advanced.get('fit_text_to_square') else self.advanced['font_size']),pre_question_delay_ms=delay_ms,
                    delay_mode=self.advanced.get('delay_mode','auto'),
                    input_source=response_source,controller_name=response_controller,
                    controller_bindings=dict(self.inputs.bindings) if response_source=='controller' else None,
                    actual_exposure_ms=round(actual, 3), response=response,
                    outcome=outcome, correct=outcome == "answer" and
                    response == question_answer(target), response_ms=round(rt, 3))

    def loading(self, detail):
        from menu_theme import BG,TEAL,MUTED,card
        self.screen.fill(BG)
        width=min(self.px(720),self.width-self.px(40))
        box=self.pg.Rect((self.width-width)//2,self.height//2-self.px(70),width,self.px(140))
        card(self,box)
        self.screen.blit(self.title_font.render('Please wait',True,TEAL),(box.x+self.px(24),box.y+self.px(24)))
        self.screen.blit(self.ui_font.render(detail,True,MUTED),(box.x+self.px(24),box.y+self.px(76)))
        self.pg.display.flip()

    def loading_task(self,detail,action):
        """Keep SDL on the main thread while non-graphical transition work finishes."""
        from concurrent.futures import ThreadPoolExecutor
        from contextvars import copy_context
        self.loading(detail)
        context=copy_context()
        with ThreadPoolExecutor(max_workers=1,thread_name_prefix='menu-transition') as pool:
            task=pool.submit(context.run,action)
            while not task.done():
                for event in self.inputs.events(self.pg.event.get(),'info',self.key_bindings):
                    if event.type==self.pg.QUIT:self.transition_quit=True
                self.loading(detail)
                self.clock.tick(30)
            return task.result()

    def prepare_menu(self):
        self.on_pause=None;self.deferred_pause=None
        self.wall_session=None;self.wall_cache=None;self.wall_timer=None
        self.live_dashboard_url=None
        self.keypad_publish=None
        self.calibration_active=False;self.intro_active=False
        self.pg.event.clear()
        self.inputs.reset_state()
        self.pg.mouse.set_visible(True)

    def close(self):
        self.pg.mouse.set_visible(True)
        self.inputs.close()
        self.pg.quit()


def practice(display, session, path):
    if session.get('calibration_version',1)>=2:
        from calibration import calibrate
        return calibrate(display,session,path)
    blocks = []
    rng = random.Random()
    for duration in PRACTICE_DURATIONS:
        rows = [r for r in session["trials"]
                if r["phase"] == "practice" and r["exposure_ms"] == duration]
        if len(rows) < PRACTICE_COUNT:
            display.message([f"Central practice: {duration} ms exposure",
                             "Answer with 0-9. Z means zero.",
                             "Space = couldn't tell. Esc = save and return to menu. "
                             f"{key_label(getattr(display,'key_bindings',DEFAULT_KEY_BINDINGS),'pause')} = pause.",
                             "Press Space or Enter to begin."])
        while len(rows) < PRACTICE_COUNT:
            practice_index=sum(t['phase']=='practice' for t in session['trials'])
            a, b = session_question(session,rng,practice_index,'practice')
            columns, rows_count = layout(session)
            target = dict(kind="center", cell=rows_count//2*columns+columns//2,
                          x=display.width//2, y=display.height//2, a=a, b=b,
                          zero_symbol=session.get('zero_symbol','0'))
            target.update(session_problem(session,rng,practice_index,'practice'))
            row = display.trial(target, duration, session["timeout_ms"],
                                "practice", len(session["trials"])+1)
            rows.append(row)
            session["trials"].append(row)
            save_session(path, session)
        blocks.append(dict(exposure_ms=duration, count=len(rows),
                           correct=sum(r["correct"] for r in rows)))
        if blocks[-1]["correct"] < 9:
            break
    session["practice_blocks"] = blocks
    session["exposure_ms"] = choose_exposure(blocks)
    if session["exposure_ms"] is None:
        session["status"] = "practice_incomplete"
        save_session(path, session)
        display.message(["Practice did not reach 9/10 correct at 1000 ms.",
                         "No measured test has started. Results have been saved.",
                         "Start a new session to try again. Press Space or Enter to exit."])
        return False
    save_session(path, session)
    from player_settings import remember_calibrated_exposure
    if not remember_calibrated_exposure(display,session,path):
        display.message(['Monitor could not be identified; calibration cannot be saved as a default.',
                         'Press Space or Enter to continue.'])
    return True


def record_display_check(display,session,path):
    if not hasattr(display,'check_timing'):return  # Lightweight integration-test displays.
    check=display.check_timing()
    original=session.get('display_settings')
    if original:
        previous=original.get('refresh_hz');current=check.get('refresh_hz')
        changed=bool(previous and current and abs(previous-current)/previous>.01)
        for key in ('monitor_id','monitor_name','window_size','logical_resolution','renderer_vsync'):
            if original.get(key) is not None and check.get(key) is not None:
                changed=changed or original[key]!=check[key]
        if changed:
            raise ValueError('Display setup changed. Restore the original monitor, resolution and refresh rate to continue this run.')
    else:
        session['display_settings']=check.copy()
        original=session['display_settings']
    # Keep measured verification truthful, separate from the run's fixed presentation plan.
    check=dict(check,planning_sync_verified=original.get('sync_verified',False),
               planning_frame_ms=original.get('frame_ms'))
    display.timing=check
    session.setdefault('display_checks',[]).append(check.copy())
    display.timing_history_index=len(session['display_checks'])-1
    save_session(path,session)


def run(args):
    try:
        while True:
            action=_run_once(args)
            display=getattr(args,'_shared_display',None)
            if display is not None and getattr(display,'transition_quit',False):return
            if action=='selected_run':continue
            if action!='main_menu':return
            args.resume=None;args.extend=0;args.fill_gaps=None;args.fill_gaps_latest=False;args.starting_point=None
            args.report=None;args.no_menu=False
    finally:
        display=getattr(args,'_shared_display',None)
        if display is not None:
            args._shared_display=None
            display.close()


def finish_run(display,session,path,wall_timer,current_live,already_failing=False,keep_display=False):
    """Release resources even if saving fails; reports use committed results only."""
    failure=None
    if display:display.keypad_publish=None
    def attempt(label,action):
        nonlocal failure
        try:
            if keep_display and hasattr(type(display),'loading_task') and not label.startswith('Could not display'):
                display.loading_task('Saving progress and returning to menu...',action)
            else:action()
        except Exception as error:
            print(label,error)
            if failure is None:failure=error
    from background_save import flush_saves
    if wall_timer:attempt('Could not stop play timer:',wall_timer.stop)
    attempt('Could not finish saving progress:',flush_saves)
    if wall_timer:
        if session and path:attempt('Could not save final progress:',lambda:save_session(path,session))
    if current_live:
        attempt('Could not stop current live worker:',current_live.terminate)
        attempt('Could not join current live worker:',lambda:current_live.join(timeout=5))
        def finish_worker():
            if current_live.is_alive():
                current_live.kill();current_live.join(timeout=5)
        attempt('Could not finish live worker shutdown:',finish_worker)
        from live_keypad import release_channel
        release_channel(current_live)
    if failure is not None and display:
        attempt('Could not display save error:',lambda:display.message(['Saving failed',str(failure),'Latest progress may not be saved. Check disk space and folder permissions.','Press Space or Enter to close.']))
    if display and (not keep_display or failure is not None):
        try:display.close()
        except Exception as error:
            print('Could not close display:',error)
            if failure is None:failure=error
    if failure is not None:
        if not already_failing:raise failure
        return
    if already_failing or not session or not path:return
    try:
        committed=load_session(path)
    except (OSError,ValueError) as error:
        print('Could not read saved results for reports:',error)
        return
    print('Session:',Path(path).resolve())
    try:
        svg,png=(display.loading_task('Updating heatmaps...',lambda:export_heatmaps(path,committed))
                 if keep_display and hasattr(type(display),'loading_task') else export_heatmaps(path,committed))
        print('Heatmap:',svg.resolve());print('PNG:',png.resolve())
    except Exception as error:print('Could not export heatmaps; saved progress remains available:',error)
    try:
        from results_analysis import write_dashboard
        report=lambda:write_dashboard(Path(path).parent,selected_run=path,live_url=getattr(display,'live_dashboard_url',None))
        if keep_display and hasattr(type(display),'loading_task'):display.loading_task('Updating results dashboard...',report)
        else:report()
    except Exception as error:print('Could not refresh results dashboard:',error)


def _run_once(args):
    from session_lock import session_writer_scope,acquire_session_path
    with session_writer_scope():
        if args.resume:acquire_session_path(args.resume)
        from background_save import saving_scope
        with saving_scope():return _run_once_locked(args)


def _run_once_locked(args):
    refinement=getattr(args,'fill_gaps',None)
    point_path=getattr(args,'starting_point',None)
    if point_path:
        from starting_points import load_starting_point, new_session_from_starting_point
        session=new_session_from_starting_point(load_starting_point(point_path),
                                                getattr(args,'include_history',True))
        args.starting_point=None
    else:
        session=None
    if getattr(args,'fill_gaps_latest',False):
        candidates=[]
        for candidate in Path(args.output).glob('*.json'):
            try:
                data=load_session(candidate)
                if data.get('sampling')=='adaptive' and measured_trials(data):
                    candidates.append(candidate)
            except (ValueError,KeyError,OSError):
                continue
        if not candidates:
            raise ValueError('No adaptive session with measured answers was found')
        refinement=max(candidates,key=lambda p:p.stat().st_mtime)
    if refinement or args.resume:
        session = load_session(refinement or args.resume)
    if session:
        from calibration import recover_timing_interruption
        recover_timing_interruption(session)
        if session.get('sampling')=='wall_break':
            from wall_break import board_complete
            if session.get('trial_budget') is not None:
                session.setdefault('legacy_trial_budget',session['trial_budget'])
            session['trial_budget']=None
            if session.get('status')=='complete' and not board_complete(session):session['status']='paused'
        if session.get('sampling')=='wall_break' and session.get('wall_break_version',1)<2:
            session['wall_break_version']=2
            session['wall_undo_after_answers']=len(measured_trials(session))
        if session.get('sampling')=='wall_break' and session.get('wall_break_version',2)<3:
            session['wall_break_version']=3
            session['wall_revival_after_answers']=len(measured_trials(session))
        if session.get('adaptive_version') in (5,6,7,8) and session.get('sampling')=='adaptive' and session.get('sampling_mode')!='fill_gaps':
            session.setdefault('sampler_changes',[]).append(dict(from_version=session['adaptive_version'],to_version=9,
                after_measured_answers=len(measured_trials(session)),reason='Bound failure probes to 2-4 cells and sample failed-patch edges'))
            session['adaptive_version']=9
    display = None
    wall_timer=None
    current_live=None
    live_line=''
    return_to_menu=False
    selected_run=False
    path = Path(args.resume) if args.resume else None
    if point_path:
        stem=re.sub(r'[^A-Za-z0-9_-]','_',session.get('player','player'))[:60] or 'player'
        path=Path(args.output)/(stem+'_from_point_'+datetime.now().strftime('%Y%m%d_%H%M%S_%f')+'.json')
    if args.resume and getattr(args,'extend',0):
        if session.get('sampling')=='wall_break':
            raise ValueError('Wall Break has no question limit. Use Continue instead of Extend.')
        if session.get('sampling') not in ('adaptive','whole_screen','wall_break') or not measured_trials(session):
            raise ValueError('Extension requires an adaptive, whole-screen, or Wall Break run with measured answers')
        session['extended_from']=str(Path(args.resume).resolve())
        session['extension_start_trial']=len(session['trials'])
        session['trial_budget']=max(trial_budget(session),len(measured_trials(session)))+args.extend
        if session.get('sampling')=='whole_screen':
            session['schedule'].extend(whole_screen_schedule(session['width'],session['height'],
                session['screen_plan'],args.extend,session['seed'],len(session['schedule'])//2))
        session['status']='paused'
        stem=re.sub(r'[^A-Za-z0-9_-]','_',session.get('player','player'))[:60] or 'player'
        path=Path(args.output)/(stem+'_extended_'+datetime.now().strftime('%Y%m%d_%H%M%S_%f')+'.json')
    if refinement:
        if session.get('sampling')!='adaptive' or not measured_trials(session) or not session.get('exposure_ms'):
            raise ValueError('Gap filling requires an adaptive session with measured answers')
        session['refined_from']=str(Path(refinement).resolve())
        session['refinement_started_at']=datetime.now(timezone.utc).isoformat()
        session['refinement_start_trial']=len(session['trials'])
        session['refinement_parent_sampler']=session.get('adaptive_version',1)
        session['refinement_footprint']=sorted({r['cell'] for r in measured_trials(session)})
        session['trial_budget']=len(measured_trials(session))+args.questions
        session['adaptive_version']=4
        session['sampling_mode']='fill_gaps'
        session['status']='paused'
        session['schedule']=session['schedule'][:len(measured_trials(session))]
        stem=re.sub(r'[^A-Za-z0-9_-]','_',session.get('player','player'))[:60] or 'player'
        path=Path(args.output)/(stem+'_gapfill_'+datetime.now().strftime('%Y%m%d_%H%M%S_%f')+'.json')
    try:
        display=getattr(args,'_shared_display',None)
        args._shared_display=None
        reused=display is not None
        if display is None:
            display=Display(args.windowed,(session['width'],session['height']) if session and args.windowed else None)
        else:
            if hasattr(display,'prepare_menu'):display.prepare_menu()
            if session and args.windowed and (display.width,display.height)!=(session['width'],session['height']):
                # Resize the existing SDL window without quitting the display subsystem.
                flags=display.pg.SCALED if display.vsync_requested else 0
                display.screen=display.pg.display.set_mode((session['width'],session['height']),flags,vsync=int(display.vsync_requested))
                display.width,display.height=display.screen.get_size()
                display.set_ui_scale('auto')
        display.key_bindings = load_key_bindings(Path(args.output)/'player_settings.json')
        if hasattr(display,'inputs'):
            from player_settings import load_controller_bindings
            display.inputs.bindings=load_controller_bindings(Path(args.output)/'player_settings.json')
        if hasattr(display,'apply_app_settings'):
            display.apply_app_settings(load_app_settings(Path(args.output)/'player_settings.json'))
        if session:
            if hasattr(display,'configure'):
                display.configure(session.get('advanced',{**DEFAULTS,'font_size':session.get('font_size',32)}))
            if (display.width, display.height) != (session["width"], session["height"]):
                raise ValueError("Resume requires the original display resolution")
            if session["status"] == "practice_incomplete":
                raise ValueError("This session did not pass practice. Start a new session.")
            if point_path:
                save_session(path,session)
        else:
            if not getattr(args, "no_menu", False):
                from start_menu import StartMenu
                args.preferences_path=Path(args.output)/'player_settings.json'
                if getattr(args,'_menu_used',False):
                    args.exposure_ms=None;args.skip_practice=True
                menu=StartMenu(display, args)
                if hasattr(display,'check_timing'):
                    menu.set_display_timing(display.timing if reused else display.check_timing())
                settings = menu.show()
                args._menu_used=True
                if settings is None:
                    return
                for key, value in settings.items():
                    setattr(args, key, value)
                if settings.get('resume') or settings.get('fill_gaps') or settings.get('starting_point'):
                    args.skip_practice=False;args.exposure_ms=None;args.no_menu=True
                    selected_run=True
                    return 'selected_run'
            advanced=validate_advanced(getattr(args,'advanced',DEFAULTS))
            if hasattr(display,'configure'):display.configure(advanced)
            seed = args.seed if args.seed is not None else random.SystemRandom().randrange(2**32)
            sizes = stimulus_sizes(display.font,advanced)
            if args.sampling=='wall_break':
                from wall_break import board_layout
                geometry=board_layout(display.width,display.height,max(s[0] for s in sizes),max(s[1] for s in sizes),args.spacing)
                schedule=[]
            elif args.sampling == "adaptive":
                geometry = adaptive_layout(display.width, display.height,
                                           max(s[0] for s in sizes), max(s[1] for s in sizes),
                                           args.spacing)
                schedule = []
            elif args.sampling=='whole_screen':
                plan=whole_screen_plan(display.width,display.height,max(s[0] for s in sizes),
                                       max(s[1] for s in sizes),args.questions,
                                       getattr(args,'sampling_preference','balanced'))
                geometry=dict(columns=plan['columns'],rows=plan['rows'],screen_plan=plan)
                schedule=whole_screen_schedule(display.width,display.height,plan,args.questions,seed)
            else:
                geometry = {}
                schedule = make_schedule(display.width, display.height,
                                         max(s[0] for s in sizes), max(s[1] for s in sizes),
                                         args.repeats, seed, args.grid, allow_zero=True, zero_symbol='Z',
                                         question_pool='answer_balanced_z_v2')
            session = dict(schema_version=SCHEMA_VERSION, player=args.name,
                           created_at=datetime.now(timezone.utc).isoformat(),
                           width=display.width, height=display.height,
                           grid=args.grid, repeats=args.repeats, seed=seed,
                           font_size=advanced['font_size'], advanced=advanced,
                           timing_version=1, fixation_ms=advanced['delay_ms'] if advanced['delay_mode']=='fixed' else None, timeout_ms=args.timeout * 1000,
                           exposure_ms=(args.exposure_ms or 150) if args.skip_practice else None,
                           practice_skipped=args.skip_practice,
                           calibration_version=5,
                           status="measurement" if args.skip_practice else "practice", schedule=schedule,
                           sampling=args.sampling, **geometry,
                           adaptive_version=9, question_pool="answer_balanced_z_v2", zero_symbol="Z",
                           sampling_preference=getattr(args,'sampling_preference','balanced'),
                           expansion_pace=getattr(args,'expansion_pace','balanced'),
                           trial_budget=args.questions if args.sampling in ("adaptive","whole_screen","wall_break") else len(schedule),
                           trials=[])
            if args.sampling=='wall_break':
                from wall_break import DIFFICULTIES
                difficulty=getattr(args,'wall_difficulty','easy')
                session.update(wall_break_version=4,wall_undo_after_answers=0,
                               wall_revival_after_answers=0,wall_difficulty=difficulty,
                               wall_rules=DIFFICULTIES[difficulty].copy())
                session['trial_budget']=None
            safe_name = re.sub(r'[^A-Za-z0-9_-]', '_', args.name)[:60] or "player"
            if args.sampling=='wall_break':safe_name+='_wall_break'
            path = Path(args.output) / (safe_name + "_" + datetime.now().strftime("%Y%m%d_%H%M%S_%f") + ".json")
            save_session(path, session)
        from pause_menu import pause_session
        from live_dashboard import restore_live_dashboard, start_current_dashboard, stop_live_dashboards
        from advanced_settings import live_features_active, live_features_status
        app_settings=load_app_settings(Path(args.output)/'player_settings.json')
        display.app_settings=app_settings
        display.live_features_enabled=live_features_active(app_settings)
        display.keypad_publish=None
        live_line=live_features_status(app_settings)
        if not display.live_features_enabled:
            stop_live_dashboards()
            display.live_dashboard_url=None
        if path and session and display.live_features_enabled:
            try:current_live=start_current_dashboard(path)
            except (OSError,ValueError,EOFError) as error:
                live_line='Live views: unavailable – the local port is busy (see console)'
                print('Current live dashboard error:',error)
            live_url=restore_live_dashboard(path)
            if live_url:display.live_dashboard_url=live_url
            from live_keypad import publisher
            display.keypad_publish=publisher(path)
        if session.get('sampling')=='wall_break':
            from wall_timer import WallPlayTimer
            wall_timer=WallPlayTimer(session)
            display.wall_timer=wall_timer
        def on_pause(open_report=False):
            resume_timer=wall_timer.pause('heatmap' if open_report else 'pause_menu') if wall_timer else False
            pause_session(display,session,path,open_report)
            record_display_check(display,session,path)
            if resume_timer:wall_timer.start()
        display.on_pause=on_pause
        display.wall_text_spacing=session.get('spacing') if session.get('sampling')=='wall_break' else None
        display.calibration_active=session.get('exposure_ms') is None
        display.intro_active=True
        record_display_check(display,session,path)
        timing=session.get('display_settings',{})
        if timing.get('sync_verified'):
            timing_note=f'Refresh-aligned presentation: {timing["refresh_hz"]} Hz. Physical display delay is unmeasured.'
        else:
            timing_note='Refresh sync is unverified. Trials will be flagged; short calibration is disabled.'
        if session.get('exposure_ms') is not None and hasattr(display,'timing'):
            alternatives=(exposure_alternatives(session['exposure_ms'],display.timing)
                          if not session['trials'] and hasattr(display,'choose_exposure') else None)
            if alternatives:
                chosen=display.choose_exposure(session['exposure_ms'],alternatives,display.timing)
                if chosen!=session['exposure_ms']:
                    session['requested_exposure_ms']=session['exposure_ms']
                    session['exposure_ms']=round(chosen,4)
            plan=exposure_plan(session['exposure_ms'],display.timing)
            if session['exposure_ms']<150 and not display.timing.get('planning_sync_verified',display.timing.get('sync_verified')):
                raise ValueError('Exposures below 150 ms require stable refresh synchronization. Use a longer exposure or fix display timing.')
            session['exposure_plan']=plan
            save_session(path,session)
        if session.get('sampling')=='wall_break':
            from wall_break import board_complete
            if board_complete(session):
                session['status']='complete';save_session(path,session)
                return 'main_menu'
        if len(measured_trials(session)) == trial_budget(session) or session["status"] == "no_peripheral_success":
            print("Session already ended:", write_heatmap(path, session))
            return
        wall=session.get('sampling')=='wall_break'
        if wall:
            from wall_break import rules
            wall_rules=rules(session)
        auto_pause_every=session.get('advanced',{}).get('auto_pause_every',DEFAULTS['auto_pause_every'])
        if session.get('sampling_mode')=='fill_gaps':
            description='Filling gaps between existing measurements. Original results are preserved.'
        elif wall:
            description=f'Wall Break {session.get("wall_difficulty","easy").title()}: {wall_rules["hits_to_break"]} correct to break; {wall_rules["revival_misses"]} wrong revives neighbors.'
        elif session.get('sampling')=='adaptive':
            description=f'Starting {session["spacing"]} pixels from center, then expanding after successes.'
        elif session.get('sampling')=='whole_screen':
            description=f'Whole screen: {session["screen_plan"]["planned_locations"]} off-center locations.'
        else:
            description=f'{session["grid"]} x {session["grid"]} grid.'
        exposure_known=session.get('exposure_ms') is not None
        zero_note=('Z means zero (Z+4 = 4), with no Z+Z questions.'
                   if session.get('question_pool') in ('balanced_z_v1','answer_balanced_z_v2') else
                   'Z represents zero.')
        pause_key=key_label(getattr(display,'key_bindings',DEFAULT_KEY_BINDINGS),'pause')
        heatmap_key=key_label(getattr(display,'key_bindings',DEFAULT_KEY_BINDINGS),'heatmap')
        if wall:
            budget_line='No question limit. Clear the board to finish; center misses restore the latest break.'
        else:
            breaks=f'; break every {auto_pause_every}' if auto_pause_every else ''
            point_budget=session.get('starting_point',{}).get('base_question_budget')
            budget_line=(f'Up to {point_budget} additional questions, alternating center and off-center{breaks}.'
                         if point_budget is not None else
                         f'Up to {trial_budget(session)} questions, alternating center and off-center{breaks}.')
        controller_lines=[]
        inputs=getattr(display,'inputs',None)
        if inputs is not None and inputs.active is not None:
            from input_actions import LABELS
            controller_lines=['Controller: '+inputs.name,
                'Answers: '+', '.join(f'{n} = {LABELS.get(inputs.bindings[f"answer_{n}"],inputs.bindings[f"answer_{n}"])}' for n in range(1,10)),
                'Unsure: '+LABELS.get(inputs.bindings['unsure'],inputs.bindings['unsure'])+'. Start pauses; Back / Select opens the dashboard.',
                'South confirms menus; East goes back; shoulder buttons change tabs.']
        show_intro(display,[
            'Visual area number game',
            timing_note,
            live_line,
            *([f'Exposure: {session["exposure_ms"]:.2f} ms requested, '
               f'{session.get("exposure_plan",{}).get("planned_exposure_ms",session["exposure_ms"]):.2f} ms planned.']
              if exposure_known else []),
            description,
            budget_line,
            '',
            f'Answer with 0-9. {zero_note} Space = couldn\'t tell.',
            '',
            f'{pause_key} pauses (also automatic when you switch away). {heatmap_key} opens the heatmap. Esc returns to the menu.',
            *controller_lines,
            'Press Space or Enter (controller South) to begin or resume.'],Path(args.output)/'player_settings.json')
        if session["exposure_ms"] is None and not practice(display, session, path):
            return
        display.calibration_active=False
        if hasattr(display,'timing'):
            session['exposure_plan']=exposure_plan(session['exposure_ms'],display.timing)
        session["status"] = "measurement"
        save_session(path, session)
        wall=session.get('sampling')=='wall_break'
        if wall:display.wall_session=session
        auto_pause_every=session.get('advanced',{}).get('auto_pause_every',DEFAULTS['auto_pause_every'])
        adaptive = session.get("sampling") == "adaptive"
        display.intro_active=False
        if wall_timer:wall_timer.start()
        start = len(measured_trials(session))
        break_origin=session.get('starting_point',{}).get('question',0)
        no_success = False
        from background_save import enqueue_session,check_saves
        for index in (count(start) if wall else range(start, trial_budget(session))):
            check_saves()
            if auto_pause_every and index > start and (index-break_origin) % auto_pause_every == 0:
                from background_save import flush_saves
                if wall_timer:
                    wall_timer.pause('scheduled_break')
                    save_session(path,session)
                flush_saves()
                write_heatmap(path, session)
                recent_center = [r for r in measured_trials(session)[-auto_pause_every:] if r["kind"] == "center"]
                acc = sum(r["correct"] for r in recent_center) / len(recent_center)
                display.message([f'Break: {progress_text(session)}.',
                                 f'Recent center accuracy: {acc:.0%}.',
                                 "Consider a longer break if keeping focus is difficult." if acc < .8 else "Take a break before continuing.",
                                 "Progress and a partial heatmap are saved.",
                                 "Press Space or Enter when ready, or P for the pause menu."])
                if wall_timer:wall_timer.start()
            if (adaptive or wall) and index == len(session["schedule"]):
                if wall:
                    from wall_break import next_pair
                    pair=next_pair(session)
                else:pair = adaptive_pair(session)
                if not pair:
                    no_success = not wall and not any(r["correct"] for r in measured_trials(session)
                                         if r["kind"] == "peripheral")
                    break
                session["schedule"].extend(pair)
                enqueue_session(path, session)  # Pause/exit flush the pending schedule snapshot.
            if session.get('advanced',{}).get('operations','+')!='+':
                session['schedule'][index].update(session_problem(session,random.Random(),index//2,session['schedule'][index]['kind']))
            row = display.trial(session["schedule"][index], session["exposure_ms"],
                                session["timeout_ms"], "measurement", len(session["trials"])+1)
            if wall:
                from wall_break import annotate_result,repair_pending_target
                annotate_result(session,row)
            session["trials"].append(row)
            if wall and row['outcome'] in ('answer','unsure') and hasattr(display,'trial_background'):
                display.trial_background('measurement');display.fixation();display.pg.display.flip()
            if wall:repair_pending_target(session)
            finished=wall and row['kind']=='peripheral' and row['correct'] and board_complete(session)
            if finished:session['status']='complete'
            if wall_timer:
                if finished:wall_timer.stop()
                else:wall_timer.checkpoint()
            # Timeout/interrupt feedback has no input-loop animation. Present it
            # before synchronous JSON/CSV writes can block on slow storage.
            if wall and row['outcome'] not in ('answer','unsure') and hasattr(display,'wall_feedback'):display.wall_feedback(row)
            enqueue_session(path, session)
            if finished:break
            from timing import check_persistent_timing
            check_persistent_timing(display,session,path)
        if wall_timer:wall_timer.stop()
        session["status"] = "no_peripheral_success" if no_success else "complete"
        save_session(path, session)
        write_heatmap(path, session)
        if no_success:
            display.message(["No off-center successes in 24 nearby attempts. Results saved.",
                             "The transition is not resolved with these settings.",
                             "Try a new session with closer spacing or a different exposure setup.",
                             "Press Space or Enter to exit."])
        else:
            from wall_timer import play_stats_text
            display.message(["Board cleared! Results and heatmap saved." if wall else "Session complete. Results and heatmap saved.",
                             *([play_stats_text(session)] if wall else []),
                             "Press Space or Enter to return to the main menu." if wall else "Press Space or Enter to exit."])
            if wall:return_to_menu=True
    except QuitGame as error:
        if wall_timer:wall_timer.stop()
        return_to_menu=isinstance(error,ReturnToMenu)
        if return_to_menu and hasattr(display,'loading'):display.loading('Saving progress and returning to menu...')
        if session and path:
            if session["status"] not in ("complete", "practice_incomplete", "no_peripheral_success"):
                session["status"] = "paused"
            save_session(path, session)
    finally:
        import sys
        failing=sys.exc_info()[0] is not None
        keep=not failing and (return_to_menu or selected_run)
        finish_run(display,session,path,wall_timer,current_live,already_failing=failing,keep_display=keep)
        if keep:args._shared_display=display
    if return_to_menu:return 'main_menu'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--name", default="player")
    parser.add_argument("--grid", type=int, default=9, help="Uniform mode only: odd grid size, default 9")
    parser.add_argument("--repeats", type=int, default=10, help="Maximum answers per location (minimum 3 in adaptive mode)")
    parser.add_argument("--sampling", choices=("adaptive", "whole_screen", "uniform", "wall_break"), default=None,
                        help="Starting mode override; menu default follows Gamer / Research (adaptive with --no-menu)")
    parser.add_argument("--spacing", type=int, default=32, help="Pixels between adaptive sampling locations (default 32)")
    parser.add_argument("--questions", type=int, default=1600, help="Even measured-question budget including center trials (except legacy uniform mode)")
    parser.add_argument('--sampling-preference',choices=('coverage','balanced','repeats'),default='balanced')
    parser.add_argument('--expansion-pace',choices=('slow','balanced','fast'),default='balanced')
    parser.add_argument("--timeout", type=float, default=5, help="Response deadline from onset, in seconds (minimum 2)")
    parser.add_argument("--skip-practice", action="store_true",
                        help="Start measurement directly, using 150 ms unless --exposure-ms is supplied")
    parser.add_argument("--exposure-ms", type=int,
                        help="Fixed exposure with --skip-practice, in milliseconds")
    parser.add_argument("--seed", type=int)
    parser.add_argument("--output", default=str(Path(__file__).parent / "saves"))
    parser.add_argument("--windowed", action="store_true")
    parser.add_argument("--no-menu", action="store_true", help="Start directly with command-line settings")
    parser.add_argument("--resume", type=Path, help="Resume a new-format JSON session")
    parser.add_argument("--extend",type=int,default=0,help="Add an even question count to an adaptive or whole-screen run, in a new file")
    parser.add_argument("--fill-gaps",type=Path,help="Create a continuation that fills gaps in an existing adaptive session")
    parser.add_argument("--fill-gaps-latest",action="store_true",help="Fill gaps in the latest adaptive session, preserving its exposure")
    parser.add_argument("--report", type=Path, help="Generate an SVG from a new-format JSON session without opening the game")
    args = parser.parse_args()
    args.sampling_explicit=args.sampling is not None
    args.sampling=args.sampling or 'adaptive'
    if args.extend and (not args.resume or args.extend<2 or args.extend%2):
        parser.error('--extend requires --resume and a positive even number of additional questions')
    if sum(bool(v) for v in (args.resume,args.fill_gaps,args.fill_gaps_latest,args.report))>1:
        parser.error('Choose only one of resume, fill-gaps, fill-gaps-latest, or report')
    if (args.fill_gaps or args.fill_gaps_latest) and (args.skip_practice or args.exposure_ms is not None):
        parser.error('Gap filling preserves the source exposure and does not repeat practice')
    if args.report:
        for report in export_heatmaps(args.report, load_session(args.report)):
            print(report.resolve())
        return
    if args.grid < 3 or args.grid % 2 == 0 or args.repeats < 1:
        parser.error("--grid must be odd and at least 3; --repeats must be positive")
    if not args.resume and args.sampling == "adaptive" and (args.repeats < 3 or args.spacing < 1):
        parser.error("Adaptive sampling requires --repeats of at least 3 and positive --spacing")
    if args.sampling!='wall_break' and (args.questions < 2 or args.questions % 2):
        parser.error("--questions must be a positive even number")
    if not 2 <= args.timeout <= 60:
        parser.error("--timeout must be between 2 and 60 seconds")
    if args.resume and (args.skip_practice or args.exposure_ms is not None):
        parser.error("Resume uses saved practice and exposure settings; start a new session to skip practice")
    if args.exposure_ms is not None and not args.skip_practice:
        parser.error("--exposure-ms requires --skip-practice")
    if args.exposure_ms is not None and not 1 <= args.exposure_ms <= args.timeout * 1000:
        parser.error("--exposure-ms must be positive and no longer than the response timeout")
    try:
        run(args)
    except (ValueError, OSError, ImportError) as error:
        parser.exit(1, f"Error: {error}\n")


if __name__ == "__main__":
    main()
