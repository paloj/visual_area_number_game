"""One ordered writer per game, with replaceable pending snapshots."""
import copy
import threading
from contextlib import contextmanager
from contextvars import ContextVar
from pathlib import Path

_current=ContextVar('background_saver',default=None)

class SaveError(OSError):pass

class SaveWorker:
    def __init__(self,write):
        self.write=write;self.condition=threading.Condition();self.pending={}
        self.busy=False;self.stopping=False;self.error=None;self.warning=None
        self.thread=threading.Thread(target=self._run,name='session-save',daemon=False)
        self.thread.start()

    def check(self):
        with self.condition:
            if self.error:raise SaveError(f'Saving failed: {self.error}. Latest progress may not be on disk.') from self.error

    def submit(self,path,session):
        snapshot=copy.deepcopy(session)
        with self.condition:
            self.check()
            if self.stopping:raise SaveError('Save worker is closed.')
            self.pending[Path(path).resolve()]=snapshot
            self.condition.notify_all()

    def _run(self):
        while True:
            with self.condition:
                self.condition.wait_for(lambda:self.pending or self.stopping)
                if not self.pending:return
                path=next(iter(self.pending));snapshot=self.pending.pop(path);self.busy=True
            try:
                warning=self.write(path,snapshot)
                with self.condition:self.warning=warning
            except Exception as error:
                with self.condition:
                    self.error=error;self.pending.clear();self.stopping=True
            finally:
                with self.condition:self.busy=False;self.condition.notify_all()

    def flush(self):
        with self.condition:
            self.condition.wait_for(lambda:not self.busy and not self.pending)
            self.check()

    def close(self):
        with self.condition:self.stopping=True;self.condition.notify_all()
        self.thread.join()
        self.check()


def flush_saves():
    worker=_current.get()
    if worker:worker.flush()


def check_saves():
    worker=_current.get()
    if worker:
        worker.check()
        return worker.warning


def enqueue_session(path,session):
    from game_core import save_session
    from session_lock import acquire_session_path
    worker=_current.get()
    if worker:
        acquire_session_path(path)  # Ownership remains on the game thread until shutdown drains.
        worker.submit(path,session)
    else:save_session(path,session)


@contextmanager
def saving_scope():
    from game_core import _write_session
    worker=SaveWorker(_write_session);token=_current.set(worker)
    try:
        yield worker
    finally:
        import sys
        failing=sys.exc_info()[0] is not None
        try:
            try:worker.close()
            except SaveError:
                if not failing:raise
        finally:_current.reset(token)
