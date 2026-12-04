"""Loopback-only live report worker, isolated from the game's presentation loop."""
import json
import multiprocessing
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from statistics import mean
from urllib.parse import urlsplit

_workers={}
PAGE_ROUTES=('/','/heatmap','/stats')


def snapshot(session):
    trials=[r for r in session['trials'] if r.get('phase')=='measurement']
    valid=[r for r in trials if r.get('timing_reliable') is not False]
    def stats(rows):
        times=[r['response_ms'] for r in rows if r.get('correct') and isinstance(r.get('response_ms'),(int,float))]
        return dict(n=len(rows),correct=sum(bool(r.get('correct')) for r in rows),mean_ms=mean(times) if times else None)
    cells={}
    for r in valid:
        if r['kind']=='peripheral':cells.setdefault(r['cell'],[]).append(r)
    result=dict(status=session.get('status','unknown'),player=session.get('player','Player'),
        mode=session.get('sampling','legacy'),exposure=session.get('exposure_ms'),
        width=session['width'],height=session['height'],columns=session.get('columns',session.get('grid',9)),
        rows=session.get('rows',session.get('grid',9)),spacing=session.get('spacing'),
        recorded=len(trials),flagged=len(trials)-len(valid),unknown=sum(r.get('timing_reliable') is None for r in trials),
        center=stats([r for r in valid if r['kind']=='center']),
        peripheral=stats([r for r in valid if r['kind']=='peripheral']),
        cells={cell:stats(rows) for cell,rows in cells.items()},
        seconds=session.get('wall_active_play_seconds'),pauses=session.get('wall_pause_count'),
        time_complete=session.get('wall_play_time_complete',True))
    if session.get('sampling')=='wall_break':
        from wall_break import board_state
        result['cleared']=len(board_state(session)[0])-1
    return result


def make_server(path,port=0):
    path=Path(path)
    template=Path(__file__).with_name('live_dashboard.html').read_bytes()
    cache={}
    class Handler(BaseHTTPRequestHandler):
        def log_message(self,*args):pass
        def do_GET(self):
            route=urlsplit(self.path).path
            if route in PAGE_ROUTES:body=template;mime='text/html; charset=utf-8'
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
            self.send_header('Content-Length',str(len(body)))
            self.end_headers()
            try:self.wfile.write(body)
            except (BrokenPipeError,ConnectionResetError):pass
    return HTTPServer(('127.0.0.1',port),Handler)


def _serve(path,connection):
    try:
        server=make_server(path)
        connection.send(server.server_address[1])
    except OSError as error:
        connection.send(str(error));return
    finally:connection.close()
    server.serve_forever()


def start_live_dashboard(path):
    """Reuse a run's URL during this game process; workers exit with the game."""
    path=str(Path(path).resolve())
    old=_workers.get(path)
    if old and old[0].is_alive():return old[1]
    ctx=multiprocessing.get_context('spawn')
    receiver,sender=ctx.Pipe(duplex=False)
    process=ctx.Process(target=_serve,args=(path,sender),daemon=True)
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
    return url
