"""Active Wall Break time; monotonic clock anchors never enter saved files."""
import time


def format_duration(seconds):
    seconds=max(0,int(seconds));hours,remainder=divmod(seconds,3600)
    minutes,seconds=divmod(remainder,60)
    return f'{hours}:{minutes:02d}:{seconds:02d}' if hours else f'{minutes}:{seconds:02d}'


def play_stats_text(session,timer=None):
    if 'wall_active_play_seconds' not in session:return 'Play time not recorded for this older run'
    seconds=timer.elapsed() if timer is not None else session['wall_active_play_seconds']
    if session.get('starting_point'):
        label,pause_label='Play time from starting point','Pauses from starting point'
    else:
        label='Play time' if session.get('wall_play_time_complete',True) else 'Play time since update'
        pause_label='Pauses' if session.get('wall_play_time_complete',True) else 'Pauses since update'
    return f'{label}: {format_duration(seconds)}   |   {pause_label}: {session.get("wall_pause_count",0)}'


class WallPlayTimer:
    def __init__(self,session,clock=None):
        self.session=session;self.clock=clock or time.perf_counter;self.started=None
        session.setdefault('wall_play_time_complete',not any(t.get('phase')=='measurement' for t in session['trials']))
        session.setdefault('wall_active_play_seconds',0.0)
        session.setdefault('wall_pause_count',0)
        session.setdefault('wall_play_pauses',[])
        session.setdefault('wall_play_timer_version',1)

    @property
    def running(self):return self.started is not None

    def elapsed(self):
        return self.session['wall_active_play_seconds']+(max(0,self.clock()-self.started) if self.running else 0)

    def start(self):
        if not self.running and self.session.get('status')!='complete':self.started=self.clock()

    def checkpoint(self):
        if self.running:
            now=self.clock()
            self.session['wall_active_play_seconds']+=max(0,now-self.started)
            self.started=now

    def stop(self):
        self.checkpoint();self.started=None

    def pause(self,reason):
        was_running=self.running
        if was_running:
            self.stop()
            self.session['wall_pause_count']+=1
            self.session['wall_play_pauses'].append(dict(reason=reason,
                completed_trials=len(self.session['trials']),active_play_seconds=self.session['wall_active_play_seconds']))
        return was_running
