"""Pause controls; raw events keep browser focus changes from closing the game."""
from datetime import datetime, timezone
from menu_theme import BG, TEAL, card
import webbrowser
from pathlib import Path
from results_analysis import write_dashboard
from live_dashboard import start_live_dashboard

from game_core import save_session, load_session, measured_trials, reported_measured_trials, trial_budget, export_heatmaps, QuitGame, ReturnToMenu, progress_text, stimulus_sizes
from advanced_settings import key_label, AdvancedMenu, DEFAULTS, validate
from interface_settings import validate_app_settings,interface_features,live_features_active


class PauseMenu:
    def __init__(self, display, session, path):
        self.display, self.session, self.path = display, session, path
        from background_save import check_saves
        self.notice = check_saves() or (getattr(getattr(display,'inputs',None),'notice','') if display else '') or 'Your completed answers are saved.'
        self.buttons = {}
        self.action = None
        self.app=validate_app_settings(getattr(display,'app_settings',{}))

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

    def menu_items(self):
        title='Heatmap dashboard / Live' if interface_features(self.app)['analysis'] else 'Results dashboard / Live'
        return [('resume',f'Continue  [{key_label(self.display.key_bindings,"pause")} / Space / Enter / Esc]'),
                ('analysis',f'{title}  [{key_label(self.display.key_bindings,"heatmap")}]'),
                ('debug','Debug / Testing'),('menu','Return to main menu  [M]'),('quit','Save and exit  [Q]')]

    def draw(self):
        d, pg = self.display, self.display.pg
        d.screen.fill(BG)
        s=d.px
        left, top = (d.width-s(760))//2, (d.height-s(590))//2
        def label(text,y,color=(225,232,243)):
            d.screen.blit(d.ui_font.render(text,True,color),(left,y))
        wall=self.session.get('sampling')=='wall_break'
        heading='Paused / Wall Break / '+self.session.get('wall_difficulty','easy').title() if wall else 'Paused'
        d.screen.blit(d.title_font.render(heading,True,TEAL),(left,top))
        if wall:
            from wall_break import board_state
            from game_core import layout
            cleared,_,_=board_state(self.session)
            attempts=sum(r['kind']=='peripheral' for r in reported_measured_trials(self.session))
            columns,rows=layout(self.session);total=columns*rows-1;score=len(cleared)-1
            label(f'{score}/{total} squares cleared ({score/total:.0%})   |   {attempts} off-center attempts',top+s(40))
        else:
            label(progress_text(self.session)+' — safely saved',top+s(40))
        from wall_timer import play_stats_text
        label(play_stats_text(self.session) if wall else
              'A pause during an off-center question counts it as missed.',top+s(77),(160,178,200))
        self.buttons={}
        for i,(action,title) in enumerate(self.menu_items()):
            box = pg.Rect(left,top+s(125)+i*s(52),s(760),s(44))
            self.buttons[action] = box
            card(d,box,primary=action=='resume')
            d.screen.blit(d.ui_font.render(title,True,(225,232,243)),(left+s(18),box.y+s(12)))
        label(self.notice,top+s(500),(160,178,200))
        label('No answers or response time are recorded while paused.',top+s(535),(160,178,200))
        pg.display.flip()

    def handle(self,event):
        pg = self.display.pg
        action = None
        if event.type == pg.QUIT:
            action = 'quit'
        elif event.type == pg.KEYDOWN:
            bound = self.display.action_for_key(event.key)
            if event.key in (pg.K_SPACE,pg.K_RETURN,pg.K_KP_ENTER,pg.K_ESCAPE) or bound == 'pause':
                action = 'resume'
            elif bound == 'heatmap':
                action = 'analysis'
            elif event.key == pg.K_m:
                action = 'menu'
            elif event.key==pg.K_q:
                action = 'quit'
        elif event.type == pg.MOUSEBUTTONDOWN and event.button == 1:
            action = next((a for a,b in self.buttons.items() if b.collidepoint(event.pos)),None)
        if action == 'heatmap':
            self.generate()
        elif action == 'analysis':
            self.open_analysis()
        elif action == 'debug':
            self.open_debug()
        elif action == 'live':
            self.open_live()
        elif action:
            self.action = action

    def open_debug(self):
        """Change this run's pacing and Wall Break box size."""
        menu=AdvancedMenu(self.display,self.session.get('advanced',DEFAULTS),
                          self.display.key_bindings,self.app)
        menu.title='DEBUG / TESTING - CURRENT RUN'
        menu.subtitle='Changes apply only to this run; historical answers are retained.'
        menu.tabs=('Pacing',)
        wall=self.session.get('sampling')=='wall_break'
        if wall:
            from wall_break import spacing_limits
            sizes=stimulus_sizes(self.display.font,validate(self.session.get('advanced',{})))
            minimum,maximum=spacing_limits(self.session['width'],self.session['height'],
                                           max(w for w,h in sizes),max(h for w,h in sizes))
            menu.tabs=('Pacing','Wall','Text')
            menu.tab_fields={**menu.tab_fields,'Wall':[
                ('wall_spacing',f'Wall box size ({minimum}-{maximum} px)'),
                ('wall_explode_radius','Explode radius from center (px; 0 = off)'),
                *menu.tab_fields['Text']]}
            menu.extra_defaults={'wall_spacing':self.session['spacing'],'wall_explode_radius':0}
            menu.values.update({k:str(v) for k,v in menu.extra_defaults.items()})
            menu.preview_spacing=self.session['spacing']
            menu.subtitle='Apply clears squares inside the radius. Saved as a debug action; answers stay unchanged.'
        menu.tabs=(*menu.tabs,'History')
        menu.tab_fields={**menu.tab_fields,'History':[]}
        menu.history_trials=list(self.session.get('trials',[]))
        menu.select_tab('Wall' if wall else 'Pacing')
        while True:
            try:result=menu.show()
            finally:self.display.apply_app_settings(self.app)
            if menu.closed:
                self.action='quit'
                return
            if result is None:return
            try:
                self.apply_debug_pacing(result)
                return
            except (ValueError,OSError) as error:
                self.notice='Debug changes: '+str(error)
                menu.error=str(error)
                menu.result=None  # Keep the entered values and show the error beside Apply.
                if 'Changes saved' in str(error):return

    def apply_debug_pacing(self,values):
        before=validate(self.session.get('advanced',{}))
        setting_keys=('delay_mode','delay_ms','font_size','fit_text_to_square','fit_font_min','fit_font_max')
        after=validate({**before,**{key:values[key] for key in setting_keys if key in values}})
        changed_keys=[key for key in setting_keys if before[key]!=after[key]]
        recorded_keys=('delay_mode','delay_ms') if not any(k in changed_keys for k in setting_keys[2:]) else setting_keys
        old={key:before[key] for key in recorded_keys}
        new={key:after[key] for key in old}
        updated=dict(self.session)
        if old!=new:
            change=dict(at=datetime.now(timezone.utc).isoformat(),
                        after_measured_answers=len(measured_trials(self.session)),
                        before=old,after=new,source='pause_debug')
            updated.update(advanced=after,
                           fixation_ms=after['delay_ms'] if after['delay_mode']=='fixed' else None,
                           timing_changes=[*self.session.get('timing_changes',[]),change])
        resized=False
        exploded=0
        if self.session.get('sampling')=='wall_break' and 'wall_spacing' in values:
            try:spacing=int(values['wall_spacing'])
            except (TypeError,ValueError):raise ValueError('Wall box size must be a whole number.')
            from wall_break import spacing_limits
            sizes=stimulus_sizes(self.display.font,after)
            minimum,maximum=spacing_limits(self.session['width'],self.session['height'],
                                           max(w for w,h in sizes),max(h for w,h in sizes))
            if not minimum<=spacing<=maximum:
                raise ValueError(f'Wall box size must be {minimum}-{maximum} pixels for this screen and font.')
            if spacing!=self.session['spacing']:
                from wall_break import board_layout,grid_geometry,resize_board,resized_schedule
                geometry=board_layout(self.session['width'],self.session['height'],
                                      max(w for w,h in sizes),max(h for w,h in sizes),spacing)
                if geometry['spacing']!=spacing:
                    raise ValueError(f'Wall box size must be at least {geometry["spacing"]} pixels for this question size.')
                state=resize_board(self.session,geometry)
                count=len(measured_trials(self.session))
                change=dict(at=datetime.now(timezone.utc).isoformat(),after_measured_answers=count,
                            before=grid_geometry(self.session),after=geometry,state=state,source='pause_debug')
                updated.update(geometry)
                updated['wall_grid_changes']=[*self.session.get('wall_grid_changes',[]),change]
                updated['schedule']=resized_schedule(updated)
                resized=True
        if self.session.get('sampling')=='wall_break' and 'wall_explode_radius' in values:
            from wall_break import explosion_state,grid_geometry,resized_schedule
            try:radius=int(values['wall_explode_radius'])
            except (TypeError,ValueError):raise ValueError('Explosion radius must be a whole number of pixels.')
            if radius<0:raise ValueError('Explosion radius must be zero or positive.')
            if radius:
                state,exploded=explosion_state(updated,radius)
                if exploded:
                    geometry=grid_geometry(updated)
                    change=dict(at=datetime.now(timezone.utc).isoformat(),
                                after_measured_answers=len(measured_trials(updated)),
                                before=geometry,after=geometry,state=state,
                                source='pause_debug_explosion',radius_px=radius)
                    updated['wall_grid_changes']=[*updated.get('wall_grid_changes',[]),change]
                    updated['wall_debug_modified']=True
                    updated['wall_play_time_complete']=False
                    updated['schedule']=resized_schedule(updated)
                    resized=True
        if old==new and not resized:
            self.notice='No additional squares inside that radius.' if values.get('wall_explode_radius') not in (None,0,'0') else 'Settings unchanged.'
            return
        # JSON is authoritative and can be saved even if the subsequent CSV export fails.
        save_error=None
        try:save_session(self.path,updated)
        except OSError as error:
            try:committed=load_session(self.path)==updated
            except (OSError,ValueError):committed=False
            if not committed:raise
            save_error=error
        if resized:
            for index in range(len(measured_trials(self.session)),len(updated['schedule'])):
                target=self.session['schedule'][index]
                target.clear();target.update(updated['schedule'][index])
                updated['schedule'][index]=target
            self.display.wall_cache=None
        self.session.update(updated)
        self.display.configure(after)
        if self.session.get('sampling')=='wall_break':
            self.display.wall_text_spacing=self.session['spacing']
        self.notice=(f'Explosion cleared {exploded} squares. Debug action saved.' if exploded else
                     'Box size updated; cleared areas approximately preserved.' if resized else
                     'Pacing updated for upcoming questions. Change recorded in this run.')
        if save_error:
            raise OSError('Changes saved, but CSV export failed: '+str(save_error)) from save_error

    def open_live(self):
        if not getattr(self.display,'live_features_enabled',live_features_active(self.app)):
            if self.app['streaming_tools']:self.open_analysis('live')
            else:self.notice='Live updates are off. Turn them on in Customize > Live.'
            return
        try:
            save_session(self.path,self.session)
            url=start_live_dashboard(self.path)
            self.display.live_dashboard_url=url
            write_dashboard(Path(self.path).parent,selected_run=self.path,live_url=url)
            self.notice='Live view ready. Return here and Continue to start updating.'
            self.display.pg.display.iconify()
            if not webbrowser.open(url):self.notice=f'Open live view: {url}'
        except (OSError,ValueError,ImportError,EOFError) as error:
            self.notice='Could not open live view. Your answers remain saved.'
            print('Live dashboard error:',error)

    def open_analysis(self,page=None):
        try:
            save_session(self.path,self.session)
            options={}
            if getattr(self.display,'live_dashboard_url',None):options['live_url']=self.display.live_dashboard_url
            report=write_dashboard(Path(self.path).parent,selected_run=self.path,**options)
            self.notice='Analysis saved. Return here and choose Continue when ready.'
            self.display.pg.display.iconify()
            if not webbrowser.open(report.resolve().as_uri()+('#'+page if page else '')):
                self.notice='Analysis saved in the saves folder; browser could not be opened.'
        except (OSError,ValueError,ImportError) as error:
            self.notice='Could not open analysis. Your answers remain saved.'
            print('Analysis export error:',error)

    def show(self, open_report=False):
        pg = self.display.pg
        pg.mouse.set_visible(True)
        try:
            # Clear the stimulus before performing any potentially slow export.
            self.draw()
            if open_report:
                self.open_analysis()
            while self.action is None:
                self.draw()
                for event in self.display.menu_events(self):
                    self.handle(event)
                    if self.action is not None:
                        break
                self.display.clock.tick(60)
            return self.action
        finally:
            pg.mouse.set_visible(False)


class TimingWarningMenu(PauseMenu):
    """Explicit choices after persistent large exposure errors; never auto-adjust."""
    def menu_items(self):
        return [('resume','Continue unchanged [Space / Esc]'),
                ('debug','Adjust timing settings'),('menu','Return to main menu [M]')]

    def draw(self):
        d,pg=self.display,self.display.pg
        d.screen.fill(BG);s=d.px
        left,top=(d.width-s(760))//2,(d.height-s(590))//2
        w=self.session['pending_timing_warning']
        lines=['PERSISTENT EXPOSURE TIMING DEVIATION',
               f"{w['count']} of the last 20 answers were off by at least 20 ms or 15%.",
               f"Mean requested: {w['requested_ms']:.1f} ms; planned: {w['planned_ms']:.1f} ms",
               f"Mean actual: {w['actual_ms']:.1f} ms. Answers are saved and included.",
               'Try closing heavy background tasks if timing is irregular.',
               'For repeated overruns, consider a longer, whole-frame exposure.',
               'Exposure will only change if you choose and apply a new value.']
        for i,line in enumerate(lines):
            d.screen.blit(d.ui_font.render(line,True,TEAL if i==0 else (160,178,200)),(left,top+s(i*34)))
        self.buttons={}
        for i,(action,title) in enumerate(self.menu_items()):
            box=pg.Rect(left,top+s(270+i*52),s(760),s(44));self.buttons[action]=box
            card(d,box)
            d.screen.blit(d.ui_font.render(title,True,(225,232,243)),(left+s(18),box.y+s(12)))
        d.screen.blit(d.small_font.render(self.notice,True,(160,178,200)),(left,top+s(450)))
        pg.display.flip()

    def open_debug(self):
        menu=AdvancedMenu(self.display,self.session.get('advanced',DEFAULTS),self.display.key_bindings,self.app)
        menu.title='ADJUST TIMING - CURRENT RUN'
        menu.subtitle='Apply explicitly to change exposure; past answers remain unchanged.'
        menu.tabs=('Pacing',)
        menu.tab_fields={**menu.tab_fields,'Pacing':[*menu.tab_fields['Pacing'],('warning_exposure','Exposure (ms)')]}
        current=self.session.get('exposure_ms') or self.session['calibration']['duration']
        menu.extra_defaults={'warning_exposure':current}
        menu.values['warning_exposure']=str(current)
        menu.select_tab('Pacing')
        try:result=menu.show()
        finally:self.display.apply_app_settings(self.app)
        if menu.closed:self.action='quit';return
        if result is None:return
        try:
            self.apply_timing_settings(result)
        except (ValueError,OSError) as error:self.notice=str(error)

    def apply_timing_settings(self,values):
        import math
        from timing import exposure_plan
        exposure=float(values['warning_exposure'])
        if not math.isfinite(exposure) or not 1<=exposure<=5000:
            raise ValueError('Exposure must be between 1 and 5000 ms.')
        timing=getattr(self.display,'timing',{})
        if exposure<150 and not timing.get('sync_verified'):
            raise ValueError('Below 150 ms requires verified refresh synchronization.')
        current=self.session.get('exposure_ms') or self.session['calibration']['duration']
        self.apply_debug_pacing(values)
        if exposure!=current:
            updated={**self.session,'exposure_ms':exposure,'exposure_plan':exposure_plan(exposure,timing)}
            updated['exposure_changes']=[*self.session.get('exposure_changes',[]),
                dict(at=datetime.now(timezone.utc).isoformat(),after_trial=len(self.session['trials']),
                     before=current,after=exposure,source='timing_warning')]
            if self.session.get('exposure_ms') is None:
                updated['calibration']={**self.session['calibration'],'stage':'done','duration':exposure,
                                        'manual_override':True}
            save_session(self.path,updated)
            self.session.update(updated)
        self.notice='Settings applied. Choose Continue when ready.'


def pause_session(display, session, path, open_report=False):
    previous_status = session['status']
    if previous_status not in ('complete','no_peripheral_success','practice_incomplete'):
        session['status'] = 'paused'
    entry = dict(started_at=datetime.now(timezone.utc).isoformat(),
                 completed_trials=len(session['trials']))
    if session.get('pending_timing_warning'):
        entry['timing_warning']=dict(session['pending_timing_warning'])
    session.setdefault('pauses',[]).append(entry)
    save_session(path,session)
    menu_class=TimingWarningMenu if session.get('pending_timing_warning') else PauseMenu
    action=menu_class(display,session,path).show(open_report)
    if action in ('menu','quit'):
        entry['action']=action
        entry['left_at']=datetime.now(timezone.utc).isoformat()
        save_session(path,session)
        if action=='menu':raise ReturnToMenu
        raise QuitGame
    entry['resumed_at'] = datetime.now(timezone.utc).isoformat()
    session['status'] = previous_status
    save_session(path,session)
