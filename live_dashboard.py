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
PAGE_ROUTES=('/','/heatmap','/stats')
CURRENT_PORT=47184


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
    page=(template.replace('__CURRENT_TOKEN__',token).replace('__CURRENT_PORT__',str(CURRENT_PORT))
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


def make_server(path,port=0,token=None):
    path=Path(path)
    from player_settings import load_app_settings
    prefs=json.dumps(load_app_settings(path.parent/'player_settings.json'))
    template=Path(__file__).with_name('live_dashboard.html').read_text(encoding='utf-8').replace('__HUB_PREFS__',prefs).encode('utf-8')
    cache={}
    cache_lock=threading.Lock()
    class Handler(BaseHTTPRequestHandler):
        def log_message(self,*args):pass
        def do_GET(self):
            if urlsplit(self.path).path=='/events':return self.get_response()
            with cache_lock:return self.get_response()

        def get_response(self):
            parts=urlsplit(self.path)
            route=parts.path
            if token is not None and (route not in ('/snapshot','/results','/result-svg','/events') or not secrets.compare_digest(
                    parse_qs(parts.query).get('token',[''])[0].encode('utf-8'),token.encode('utf-8'))):
                self.send_error(403,'Invalid current live view token');return
            if route=='/events':
                self.send_response(200)
                self.send_header('Content-Type','text/event-stream')
                self.send_header('Cache-Control','no-store')
                if token is not None:self.send_header('Access-Control-Allow-Origin','*')
                self.end_headers()
                previous=None;heartbeat=0
                try:
                    while True:
                        try:
                            stat=path.stat();version=(stat.st_mtime_ns,stat.st_size)
                        except OSError:version=None
                        now=time.monotonic()
                        if version!=previous:
                            self.wfile.write(b'data: saved\n\n');previous=version
                            self.wfile.flush();heartbeat=now
                        elif now-heartbeat>=5:
                            self.wfile.write(b': heartbeat\n\n');self.wfile.flush();heartbeat=now
                        time.sleep(.05)
                except (BrokenPipeError,ConnectionResetError,ConnectionAbortedError,OSError):pass
                return
            if route in PAGE_ROUTES:body=template;mime='text/html; charset=utf-8'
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
            except (BrokenPipeError,ConnectionResetError):pass
    return ThreadingHTTPServer(('127.0.0.1',port),Handler)


def _serve_current(path,token,port,connection):
    try:
        server=make_server(path,port,token)
        connection.send(None)
    except OSError as error:
        connection.send(str(error));return
    finally:connection.close()
    server.serve_forever()


def start_current_dashboard(path):
    token=current_token(Path(path).parent)
    ctx=multiprocessing.get_context('spawn')
    receiver,sender=ctx.Pipe(duplex=False)
    process=ctx.Process(target=_serve_current,args=(str(Path(path).resolve()),token,CURRENT_PORT,sender),daemon=True)
    process.start();sender.close()
    try:
        if not receiver.poll(5):raise OSError('Current live view startup timed out')
        error=receiver.recv()
        if error is not None:raise OSError(error)
    except (OSError,EOFError):
        process.terminate();process.join(timeout=1);raise
    finally:receiver.close()
    return process


def _serve(path,port,connection):
    try:
        try:server=make_server(path,port)
        except OSError:server=make_server(path)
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
    receiver,sender=ctx.Pipe(duplex=False)
    process=ctx.Process(target=_serve,args=(path,_saved_port(path),sender),daemon=True)
    process.start();sender.close()
    try:
        if not receiver.poll(5):raise OSError('Live dashboard startup timed out')
        port=receiver.recv()
        if not isinstance(port,int):raise OSError(port)
    except (OSError,EOFError):
        process.terminate();process.join(timeout=1);raise
    finally:receiver.close()
    url=f'http://127.0.0.1:{port}/'
    _workers[path]=(process,url)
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
        del _workers[path]
