"""Offline, portable analysis of saved sessions. Never modifies source results."""
import argparse
import hashlib
import html
import json
import os
from pathlib import Path
from datetime import datetime, timezone
from advanced_settings import DEFAULTS
from game_core import measured_trials, question_answer, question_text
from previous_runs import saved_runs
from live_dashboard import write_current_view
from player_settings import load_app_settings
from interface_settings import INTERFACE_PRESETS


def compatibility(session):
    advanced={**DEFAULTS,**session.get('advanced',{})}
    keys=('font_size','background_hex','text_hex','fixation_hex','wall_crack_hex',
          'wall_crack_opacity','viewing_distance_cm','monitor_width_cm','operations')
    data={k:session.get(k) for k in ('width','height','grid','columns','rows','spacing',
          'sampling','wall_difficulty','exposure_ms','exposure_plan','timeout_ms','question_pool')}
    data['appearance']={k:advanced[k] for k in keys}
    # Legacy sessions all used the 5 px cross; leaving it out then keeps their comparison key unchanged.
    if advanced['fixation_size_px']!=DEFAULTS['fixation_size_px']:
        data['appearance']['fixation_size_px']=advanced['fixation_size_px']
    if advanced['delay_mode']=='auto':
        data['question_delay']={'mode':'auto','exposure_multiplier':2}
    elif advanced['delay_ms']!=500:
        data['question_delay']={'mode':'fixed','ms':advanced['delay_ms']}
    if session.get('timing_changes'):
        data['timing_changes']=session['timing_changes']
    return json.dumps(data,sort_keys=True)


def build_data(directory,base=None):
    runs=[]
    base=Path(base) if base else Path(directory)
    for path,s in saved_runs(directory):
        svg=path.with_suffix('.svg')
        try:svg_link=Path(os.path.relpath(svg,base)).as_posix() if svg.exists() else None
        except ValueError:svg_link=svg.resolve().as_uri() if svg.exists() else None
        rows=[]
        for r in measured_trials(s):
            try:
                # Identical inherited rows in refinement copies count once when combined.
                identity=json.dumps([s.get('seed'),s.get('created_at'),r],sort_keys=True)
                rows.append(dict(id=hashlib.sha256(identity.encode()).hexdigest(),kind=r['kind'],
                    cell=r['cell'],x=r['x'],y=r['y'],correct=bool(r['correct']),
                    rt=r.get('response_ms'),exposure=r.get('actual_exposure_ms'),
                    reliable=r.get('timing_reliable'),operation=r.get('operation','+'),
                    question=question_text(r),answer=question_answer(r),response=r.get('response'),
                    zero=r['a']==0 or r['b']==0,one=r['a']==1 or r['b']==1))
            except (KeyError,ValueError,TypeError,ZeroDivisionError):continue
        cleared=None
        if s.get('sampling')=='wall_break':
            try:
                from wall_break import board_state
                cleared=len(board_state(s)[0])-1
            except (KeyError,ValueError,TypeError,ZeroDivisionError):pass
        runs.append(dict(file=path.name,svg=svg_link,player=s.get('player','player'),date=s.get('created_at',''),
            mode=s.get('sampling','legacy'),status=s.get('status','unknown'),
            width=s.get('width',1),height=s.get('height',1),
            columns=s.get('columns',s.get('grid',9)),rows=s.get('rows',s.get('grid',9)),
            spacing=s.get('spacing'),exposure=s.get('exposure_ms'),cleared=cleared,
            seconds=s.get('wall_active_play_seconds'),pauses=s.get('wall_pause_count'),
            time_complete=s.get('wall_play_time_complete') is True,
            group=compatibility(s),timing_changes=s.get('timing_changes',[]),trials=rows))
    return runs


def write_dashboard(directory, output=None, selected_run=None, live_url=None):
    directory=Path(directory)
    output=Path(output) if output else directory/'results_analysis.html'
    runs=build_data(directory,output.parent)
    selected=next((i for i,run in enumerate(runs)
                   if selected_run is not None and run['file']==Path(selected_run).name),0)
    data=json.dumps(runs,ensure_ascii=True,allow_nan=False).replace('<','\\u003c')
    template=Path(__file__).with_name('results_dashboard.html').read_text(encoding='utf-8')
    output.parent.mkdir(parents=True,exist_ok=True)
    write_current_view(directory,output.parent,output.name)
    prefs=json.dumps(load_app_settings(directory/'player_settings.json'))
    live_link=(f'<a href="{html.escape(live_url,quote=True)}">Open run-specific live view</a>' if live_url else
               'For run-specific OBS view URLs, choose Share / live view in the game’s pause menu.')
    # Run data goes in last so saved text can never be mistaken for a placeholder.
    page=(template.replace('__LIVE_LINK__',live_link).replace('__HUB_PREFS__',prefs)
          .replace('__INTERFACE_PRESETS__',json.dumps(INTERFACE_PRESETS))
          .replace('__SELECTED_RUN__',str(selected)).replace('__GENERATED__',datetime.now(timezone.utc).isoformat())
          .replace('__RUN_DATA__',data))
    output.write_text(page,encoding='utf-8')
    return output


def serve(directory,port=8765):
    """Serve the dashboard from a local process, rebuilding it whenever a save changed.

    Browser refresh then shows current results without the game running.
    """
    from http.server import BaseHTTPRequestHandler,HTTPServer
    from urllib.parse import unquote
    directory=Path(directory)
    cache={}
    def page():
        files=sorted(directory.glob('*.json'))
        stamp=tuple((f.name,f.stat().st_mtime_ns,f.stat().st_size) for f in files)
        if cache.get('stamp')!=stamp:
            output=write_dashboard(directory)
            cache.update(stamp=stamp,body=output.read_bytes())
        return cache['body']
    class Handler(BaseHTTPRequestHandler):
        def log_message(self,*args):pass
        def do_GET(self):
            route=unquote(self.path.split('?')[0])
            if route.endswith('.svg') and '/' not in route[1:] and '\\' not in route:
                svg=directory/route[1:]
                if svg.is_file():
                    body=svg.read_bytes()
                    self.send_response(200)
                    self.send_header('Content-Type','image/svg+xml')
                    self.send_header('Content-Length',str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)
                else:self.send_error(404)
                return
            if route not in ('/','/results_analysis.html'):
                self.send_error(404);return
            try:body=page()
            except (OSError,ValueError):
                self.send_error(503,'Saves are being written; refresh in a moment');return
            self.send_response(200)
            self.send_header('Content-Type','text/html; charset=utf-8')
            self.send_header('Cache-Control','no-store')
            self.send_header('Content-Length',str(len(body)))
            self.end_headers()
            self.wfile.write(body)
    return HTTPServer(('127.0.0.1',port),Handler)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directory',nargs='?',default=str(Path(__file__).parent/'saves'))
    parser.add_argument('--output')
    parser.add_argument('--serve',action='store_true',help='Serve a self-updating dashboard at http://127.0.0.1:8765/')
    parser.add_argument('--port',type=int,default=8765)
    args=parser.parse_args()
    if args.serve:
        import webbrowser
        server=serve(args.directory,args.port)
        url=f'http://127.0.0.1:{args.port}/'
        print('Dashboard at',url,'(Ctrl+C to stop)')
        webbrowser.open(url)
        try:server.serve_forever()
        except KeyboardInterrupt:pass
    else:
        print(write_dashboard(args.directory,args.output))
