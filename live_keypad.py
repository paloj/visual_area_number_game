"""Transient digit events. The presentation loop never waits for a browser or disk."""
from collections import deque
import math
from queue import Empty, Full
import secrets
import threading
import time
from pathlib import Path

_channels={}


def input_queue(context):
    queue=context.Queue(maxsize=64)
    queue.cancel_join_thread()
    queue.put_nowait(None)  # Start the feeder before timed gameplay begins.
    return queue


def register_channel(path,process,queue):
    key=str(Path(path).resolve())
    for old,_ in list(_channels.get(key,())):
        if not old.is_alive():release_channel(old)
    _channels.setdefault(key,[]).append((process,queue))


def release_channel(process):
    for key,channels in list(_channels.items()):
        for old,queue in list(channels):
            if old is process:
                channels.remove((old,queue))
                queue.close()
        if not channels:del _channels[key]


def publisher(path):
    key=str(Path(path).resolve())  # Resolve once, outside the presentation loop.
    def publish(number):
        if type(number) is not int or not 0<=number<=9:return
        event=(number,time.time())
        for _,queue in _channels.get(key,()):
            try:queue.put_nowait(event)
            except (Full,OSError,ValueError):pass  # A slow/disconnected overlay must not delay play.
    return publish


class KeypadEvents:
    def __init__(self):
        self.stream=secrets.token_urlsafe(16)
        self.sequence=0
        self.events=deque(maxlen=64)
        self.condition=threading.Condition()
        self.closed=False

    def push(self,number,pressed_at):
        if type(number) is not int or not 0<=number<=9:return
        if not isinstance(pressed_at,(int,float)) or not math.isfinite(pressed_at):return
        if abs(time.time()-pressed_at)>2:return
        with self.condition:
            self.sequence+=1
            self.events.append((self.sequence,number,pressed_at))
            self.condition.notify_all()

    def read(self,since=None,stream=None):
        with self.condition:
            now=time.time()
            events=[] if since is None or stream!=self.stream else [
                dict(sequence=n,number=number,age_ms=max(0,(now-pressed_at)*1000))
                for n,number,pressed_at in self.events if n>since and now-pressed_at<2]
            return dict(stream=self.stream,sequence=self.sequence,events=events)

    def wait(self):
        with self.condition:self.condition.wait(.05)

    def close(self):
        with self.condition:
            self.closed=True
            self.condition.notify_all()

    def consume(self,queue):
        while not self.closed:
            try:event=queue.get(timeout=.2)
            except Empty:continue
            except (OSError,ValueError,EOFError):return
            if isinstance(event,tuple) and len(event)==2:self.push(*event)
