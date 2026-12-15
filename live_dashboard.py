"""Loopback-only live report worker, isolated from the game's presentation loop."""
import hashlib
import json
import multiprocessing
import re
import secrets
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import threading
import time
from pathlib import Path
from statistics import mean
from urllib.parse import parse_qs, urlsplit

_workers={}
PAGE_ROUTES=('/','/heatmap','/stats','/keypad')
CURRENT_PORT=47184
VIEW_PREFERENCES_FILE='.live-view-settings'


def validate_view_preferences(values):
    """Only presentation choices can be written through the live view."""
    if not isinstance(values,dict):raise ValueError('Expected live-view settings')
    result={}
    for key,value in values.items():
        if key=='keypad_layout':valid=value in ('numpad','horizontal','vertical')
        elif key=='keypad_style':valid=value in ('keys','numbers')
        elif key=='keypad_color':
            valid=isinstance(value,str) and re.fullmatch(r'#[0-9a-fA-F]{6}',value)
            if valid:value=value.upper()
        elif key=='keypad_ms':valid=type(value) is int and 50<=value<=2000
        elif key in ('zoom','tools','show_keypad'):valid=type(value) is bool
        else:valid=False
        if not valid:raise ValueError('Invalid live-view setting: '+str(key))
        result[key]=value
    return result


def load_view_preferences(directory):
    try:return validate_view_preferences(json.loads((Path(directory)/VIEW_PREFERENCES_FILE).read_text(encoding='utf-8')))
    except (OSError,ValueError,TypeError):return {}


def save_view_preferences(directory,values):
    from tempfile import NamedTemporaryFile
    from game_core import replace_file
    values=validate_view_preferences(values)
    target=Path(directory)/VIEW_PREFERENCES_FILE
    # Separate from player settings and results; unique staging files also allow
    # current-game and run-specific live workers to save without sharing a temp file.
    temporary=None
    try:
        with NamedTemporaryFile(mode='w',encoding='utf-8',dir=target.parent,prefix='.live-view-',suffix='.tmp',delete=False) as file:
            temporary=Path(file.name)
            json.dump(values,file)
        replace_file(temporary,target)
    finally:
        if temporary is not None:temporary.unlink(missing_ok=True)
    return values


def current_token(directory):
    path=Path(directory)/'.live-token'
    path.parent.mkdir(parents=True,exist_ok=True)
    try:
        with path.open('x',encoding='ascii') as file:
            token=secrets.token_urlsafe(32)
            file.write(token)
            return token
    except FileExistsError:
        token=path.read_text(encoding='ascii').strip()
        if not re.fullmatch(r'[A-Za-z0-9_-]{43}',token):
            raise ValueError('The current live view token is invalid')
        return token


def write_current_view(directory,output_directory=None,results_name='results_analysis.html'):
    from player_settings import load_app_settings
    directory=Path(directory)
    token=current_token(directory)
    template=Path(__file__).with_name('live_dashboard.html').read_text(encoding='utf-8')
    output=(Path(output_directory) if output_directory else directory)/'live_current.html'
    prefs=json.dumps(load_app_settings(directory/'player_settings.json'))
    page=(template.replace('__CURRENT_TOKEN__',token).replace('__VIEW_SETTINGS_TOKEN__',token).replace('__CURRENT_PORT__',str(CURRENT_PORT))
          .replace('__HUB_PREFS__',prefs).replace('__RESULTS_FILE__',results_name))
    output.write_text(page,encoding='utf-8')
    return output


def snapshot(session):
    from game_core import reported_measured_trials
    trials=reported_measured_trials(session)
    # Timing-flagged trials stay visible live (many displays can't verify sync, which flags every trial);
    # they are still counted in `flagged`.
    valid=trials
    def stats(rows):
        times=[r['response_ms'] for r in rows if r.get('correct') and isinstance(r.get('response_ms'),(int,float))]
        return dict(n=len(rows),correct=sum(bool(r.get('correct')) for r in rows),mean_ms=mean(times) if times else None)
    cells={}
    for r in valid:
        if r['kind']=='peripheral':
            if session.get('sampling')=='wall_break' and session.get('wall_grid_changes'):
                from wall_break import report_cell
                cell=report_cell(session,r)
            else:cell=r['cell']
            if cell is not None:cells.setdefault(cell,[]).append(r)
    result=dict(status=session.get('status','unknown'),player=session.get('player','Player'),
        mode=session.get('sampling','legacy'),exposure=session.get('exposure_ms'),
        width=session['width'],height=session['height'],columns=session.get('columns',session.get('grid',9)),
        rows=session.get('rows',session.get('grid',9)),spacing=session.get('spacing'),
        recorded=len(trials),flagged=sum(r.get('timing_reliable') is False for r in trials),unknown=sum(r.get('timing_reliable') is None for r in trials),
        center=stats([r for r in valid if r['kind']=='center']),
        peripheral=stats([r for r in valid if r['kind']=='peripheral']),
        cells={cell:stats(rows) for cell,rows in cells.items()},
        seconds=session.get('wall_active_play_seconds'),pauses=session.get('wall_pause_count'),
        time_complete=session.get('wall_play_time_complete',True))
    if session.get('sampling')=='wall_break':
        from wall_break import board_state
        result['cleared']=len(board_state(session)[0])-1
    return result


def make_server(path,port=0,token=None,keypad_queue=None):
    path=Path(path)
    from player_settings import load_app_settings
    prefs=json.dumps(load_app_settings(path.parent/'player_settings.json'))
    settings_token=token or secrets.token_urlsafe(32)
    template=(Path(__file__).with_name('live_dashboard.html').read_text(encoding='utf-8')
              .replace('__HUB_PREFS__',prefs).replace('__VIEW_SETTINGS_TOKEN__',settings_token).encode('utf-8'))
    cache={}
    cache_lock=threading.Lock()
    from live_keypad import KeypadEvents
    keypad=KeypadEvents()
    class Handler(BaseHTTPRequestHandler):
        def log_message(self,*args):pass
        def settings_authorized(self):
            supplied=parse_qs(urlsplit(self.path).query).get('token',[''])[0]
            return secrets.compare_digest(supplied.encode('utf-8'),settings_token.encode('utf-8'))

        def do_OPTIONS(self):
            if urlsplit(self.path).path!='/view-settings' or not self.settings_authorized():
                self.send_error(403);return
            self.send_response(204)
            self.send_header('Access-Control-Allow-Origin','*')
            self.send_header('Access-Control-Allow-Methods','GET, POST')
            self.send_header('Access-Control-Allow-Headers','Content-Type')
            self.end_headers()

        def do_POST(self):
            if urlsplit(self.path).path!='/view-settings' or not self.settings_authorized():
                self.send_error(403);return
            try:
                length=int(self.headers.get('Content-Length','0'))
                if not 0<length<=4096:raise ValueError('Settings request is too large or empty')
                if self.headers.get_content_type()!='application/json':raise ValueError('Expected JSON')
                values=validate_view_preferences(json.loads(self.rfile.read(length)))
                save_view_preferences(path.parent,values)
            except (ValueError,TypeError) as error:self.send_error(400,str(error));return
            except OSError:self.send_error(503,'Could not save live-view settings');return
            self.send_response(204)
            self.send_header('Access-Control-Allow-Origin','*')
            self.send_header('Cache-Control','no-store')
            self.end_headers()

        def do_GET(self):
            if urlsplit(self.path).path in ('/events','/keypad-events'):return self.get_response()
            with cache_lock:return self.get_response()

        def get_response(self):
            parts=urlsplit(self.path)
            route=parts.path
            if token is not None and (route not in ('/snapshot','/results','/result-svg','/events','/keypad-events','/view-settings') or not secrets.compare_digest(
                    parse_qs(parts.query).get('token',[''])[0].encode('utf-8'),token.encode('utf-8'))):
                self.send_error(403,'Invalid current live view token');return
            if route=='/events':
                self.send_response(200)
                self.send_header('Content-Type','text/event-stream')
                self.send_header('Cache-Control','no-store')
                if token is not None:self.send_header('Access-Control-Allow-Origin','*')
                self.end_headers()
                previous=None;heartbeat=0;input_sequence=None
                try:
                    while not keypad.closed:
                        packet=keypad.read(input_sequence,keypad.stream)
                        if input_sequence is None or packet['sequence']!=input_sequence:
                            self.wfile.write(b'event: keypad\ndata: '+json.dumps(packet,allow_nan=False).encode()+b'\n\n')
                            self.wfile.flush();input_sequence=packet['sequence']
                        try:
                            stat=path.stat();version=(stat.st_mtime_ns,stat.st_size)
                        except OSError:version=None
                        now=time.monotonic()
                        if version!=previous:
                            self.wfile.write(b'data: saved\n\n');previous=version
                            self.wfile.flush();heartbeat=now
                        elif now-heartbeat>=5:
                            self.wfile.write(b': heartbeat\n\n');self.wfile.flush();heartbeat=now
                        keypad.wait()
                except (BrokenPipeError,ConnectionResetError,ConnectionAbortedError,OSError):pass
                return
            if route in PAGE_ROUTES:body=template;mime='text/html; charset=utf-8'
            elif route=='/view-settings':
                if not self.settings_authorized():self.send_error(403);return
                body=json.dumps(load_view_preferences(path.parent)).encode();mime='application/json'
            elif route=='/keypad-events':
                query=parse_qs(parts.query)
                try:since=max(0,int(query.get('since',[''])[0]))
                except ValueError:since=None
                body=json.dumps(keypad.read(since,query.get('stream',[''])[0]),allow_nan=False).encode()
                mime='application/json'
            elif route=='/results' and token is not None:
                try:
                    files=sorted(p for p in path.parent.iterdir() if p.suffix in ('.json','.svg'))
                    stamp=[(p.name,p.stat().st_mtime_ns,p.stat().st_size) for p in files]
                    version=hashlib.sha256(json.dumps(stamp).encode()).hexdigest()
                    if parse_qs(parts.query).get('since',[''])[0]==version:
                        body=json.dumps(dict(version=version,unchanged=True)).encode()
                    else:
                        if cache.get('results_version')!=version:
                            from results_analysis import build_data
                            runs=build_data(path.parent,include_svg=False)
                            for run in runs:
                                svg=path.parent/Path(run['file']).with_suffix('.svg')
                                run['svg_version']=str(svg.stat().st_mtime_ns) if svg.exists() else None
                            cache.update(results_version=version,results_body=json.dumps(dict(version=version,runs=runs),allow_nan=False).encode())
                        body=cache['results_body']
                    mime='application/json'
                except (OSError,ValueError,KeyError,TypeError):
                    self.send_error(503,'Waiting for saved results');return
            elif route=='/result-svg' and token is not None:
                name=parse_qs(parts.query).get('file',[''])[0]
                if not name or Path(name).name!=name or '/' in name or '\\' in name or not name.endswith('.json'):
                    self.send_error(400,'Invalid run filename');return
                try:body=(path.parent/Path(name).with_suffix('.svg')).read_bytes();mime='image/svg+xml'
                except OSError:self.send_error(404);return
            elif route=='/snapshot':
                try:
                    stat=path.stat();version=(stat.st_mtime_ns,stat.st_size)
                    if cache.get('version')!=version:
                        data=snapshot(json.loads(path.read_text(encoding='utf-8')))
                        data['saved_at']=stat.st_mtime
                        cache.update(version=version,body=json.dumps(data,allow_nan=False).encode())
                    body=cache['body'];mime='application/json'
                except (OSError,ValueError,KeyError,TypeError):
                    self.send_error(503,'Waiting for saved results');return
            else:self.send_error(404);return
            self.send_response(200)
            self.send_header('Content-Type',mime)
            self.send_header('Cache-Control','no-store')
            self.send_header('X-Content-Type-Options','nosniff')
            if token is not None:self.send_header('Access-Control-Allow-Origin','*')
            self.send_header('Content-Length',str(len(body)))
            self.end_headers()
            try:self.wfile.write(body)
            except OSError:pass  # Includes Windows connection-aborted errors when an iframe closes.
    class LiveServer(ThreadingHTTPServer):
        def server_close(self):
            keypad.close()
            super().server_close()
    server=LiveServer(('127.0.0.1',port),Handler)
    server.keypad=keypad
    if keypad_queue is not None:
        threading.Thread(target=keypad.consume,args=(keypad_queue,),daemon=True,name='keypad-events').start()
    return server


def _serve_current(path,token,port,connection,keypad_queue):
    try:
        server=make_server(path,port,token,keypad_queue)
        connection.send(None)
    except OSError as error:
        connection.send(str(error));return
    finally:connection.close()
    server.serve_forever()


def start_current_dashboard(path):
    token=current_token(Path(path).parent)
    ctx=multiprocessing.get_context('spawn')
    from live_keypad import input_queue,register_channel
    keypad_queue=input_queue(ctx)
    receiver,sender=ctx.Pipe(duplex=False)
    process=ctx.Process(target=_serve_current,args=(str(Path(path).resolve()),token,CURRENT_PORT,sender,keypad_queue),daemon=True)
    process.start();sender.close()
    try:
        if not receiver.poll(5):raise OSError('Current live view startup timed out')
        error=receiver.recv()
        if error is not None:raise OSError(error)
    except (OSError,EOFError):
        process.terminate();process.join(timeout=1);keypad_queue.close();raise
    finally:receiver.close()
    register_channel(path,process,keypad_queue)
    return process


def _serve(path,port,connection,keypad_queue):
    try:
        try:server=make_server(path,port,keypad_queue=keypad_queue)
        except OSError:server=make_server(path,keypad_queue=keypad_queue)
        connection.send(server.server_address[1])
    except OSError as error:
        connection.send(str(error));return
    finally:connection.close()
    server.serve_forever()


def _state_path(path):
    return Path(path).with_suffix('.live')


def _saved_port(path):
    try:return int(json.loads(_state_path(path).read_text(encoding='utf-8'))['port'])
    except (OSError,ValueError,KeyError,TypeError):return 0


def start_live_dashboard(path):
    """Reuse a run's URL during this game process; after a restart, prefer the saved port so open pages reconnect."""
    path=str(Path(path).resolve())
    old=_workers.get(path)
    if old and old[0].is_alive():return old[1]
    ctx=multiprocessing.get_context('spawn')
    from live_keypad import input_queue,register_channel
    keypad_queue=input_queue(ctx)
    receiver,sender=ctx.Pipe(duplex=False)
    process=ctx.Process(target=_serve,args=(path,_saved_port(path),sender,keypad_queue),daemon=True)
    process.start();sender.close()
    try:
        if not receiver.poll(5):raise OSError('Live dashboard startup timed out')
        port=receiver.recv()
        if not isinstance(port,int):raise OSError(port)
    except (OSError,EOFError):
        process.terminate();process.join(timeout=1);keypad_queue.close();raise
    finally:receiver.close()
    url=f'http://127.0.0.1:{port}/'
    _workers[path]=(process,url)
    register_channel(path,process,keypad_queue)
    try:_state_path(path).write_text(json.dumps({'port':port}),encoding='utf-8')
    except OSError:pass
    return url


def restore_live_dashboard(path):
    """After a resume, restart live view on its saved port if it was opened for this run."""
    if not _state_path(path).exists():return None
    try:return start_live_dashboard(path)
    except (OSError,ValueError,EOFError) as error:
        print('Live dashboard restore error:',error)
        return None


def stop_live_dashboards():
    """Stop run-specific workers, keeping their saved ports for later reconnects.

    The current-game worker is owned and stopped by _run_once before the menu opens.
    """
    for path,(process,_) in list(_workers.items()):
        if process.is_alive():process.terminate()
        process.join(timeout=5)
        if process.is_alive():
            process.kill()
            process.join(timeout=5)
        from live_keypad import release_channel
        release_channel(process)
        del _workers[path]
