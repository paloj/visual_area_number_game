"""OS-owned writer locks, released even when a game process crashes."""
import os
from contextlib import contextmanager
from contextvars import ContextVar
from pathlib import Path

_writers=ContextVar('session_writers',default=None)


@contextmanager
def session_writer_scope():
    held={};token=_writers.set(held)
    try:yield
    finally:
        for stream in held.values():stream.close()
        _writers.reset(token)


def acquire_session_path(path):
    held=_writers.get()
    if held is None:return
    path=Path(path).resolve()
    if path in held:return
    path.parent.mkdir(parents=True,exist_ok=True)
    stream=path.with_suffix(path.suffix+'.lock').open('a+b')
    try:
        if os.name=='nt':
            import msvcrt
            if stream.seek(0,2)==0:stream.write(b'0');stream.flush()
            stream.seek(0)
            msvcrt.locking(stream.fileno(),msvcrt.LK_NBLCK,1)
        else:
            import fcntl
            fcntl.flock(stream.fileno(),fcntl.LOCK_EX|fcntl.LOCK_NB)
    except OSError as error:
        stream.close()
        raise ValueError(f'Cannot acquire writer lock for {path.name}. Another game may already be using this run: {error}') from error
    held[path]=stream
    # Keep the sidecar: deleting it can let Unix processes lock different inodes.
