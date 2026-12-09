"""Bounded, observable raw-frame producer. No hardware selection or fallback."""
import subprocess
import threading
import time


def write_all(pipe, data):
    """Use small writes and handle short writes (including Windows raw pipes)."""
    view = memoryview(data).cast('B')
    offset = 0
    while offset < len(view):
        n = pipe.write(view[offset:offset + 1024 * 1024])
        if not isinstance(n, int) or not 0 < n <= min(1024 * 1024, len(view) - offset):
            raise OSError('raw pipe made no valid write progress')
        offset += n


def stream_frames(proc, frame, count, *, total_seconds, idle_seconds, progress=print):
    """Bound the child lifetime and classify deadline, pipe and producer errors.

    A caller must separately supervise the Python process if frame() itself hangs.
    Only complete frames count as progress; no automatic retry.
    """
    if not 0 < idle_seconds <= total_seconds or type(count) is not int or count < 1:
        raise ValueError('invalid stream budget')
    start = time.monotonic()
    last = start
    sent = 0
    reason = None
    done = threading.Event()
    lock = threading.Lock()

    def monitor():
        nonlocal reason
        while not done.wait(min(.1, idle_seconds / 4)):
            with lock:
                now = time.monotonic()
                why = ('total deadline' if now-start >= total_seconds else
                       'no complete frame progress' if now-last >= idle_seconds else None)
                if why and proc.poll() is None:
                    reason = why
                    try:
                        proc.kill()
                    except OSError:
                        pass
                    return

    def check_deadline():
        with lock:
            if reason:
                raise TimeoutError(f'{reason}; framesSent={sent}/{count}')

    worker = threading.Thread(target=monitor, daemon=True)
    worker.start()
    try:
        for i in range(count):
            check_deadline()
            if proc.poll() is not None:
                raise RuntimeError(f'encoder exited {proc.returncode}; framesSent={sent}/{count}')
            data = frame(i)
            check_deadline()
            try:
                write_all(proc.stdin, data)
            except OSError as exc:
                check_deadline()
                raise RuntimeError(f'encoder pipe error; framesSent={sent}/{count}; exit={proc.poll()}') from exc
            with lock:
                sent += 1
                last = time.monotonic()
            if sent == 1 or sent % 60 == 0 or sent == count:
                progress(f'framesSent={sent}/{count}; elapsed={time.monotonic()-start:.3f}s')
        try:
            proc.stdin.close()
        except OSError as exc:
            check_deadline()
            raise RuntimeError(f'encoder pipe close error; framesSent={sent}/{count}') from exc
        try:
            code = proc.wait(timeout=max(.1, total_seconds-(time.monotonic()-start)))
        except subprocess.TimeoutExpired as exc:
            raise TimeoutError(f'encoder finalization deadline; framesSent={sent}/{count}') from exc
        check_deadline()
        if code:
            raise RuntimeError(f'encoder exited {code}; framesSent={sent}/{count}')
        return {'framesSent': sent, 'streamElapsedSeconds': round(time.monotonic()-start, 3)}
    finally:
        done.set()
        worker.join(timeout=2)
        if proc.poll() is None:
            proc.kill()
        proc.wait(timeout=10)
        if not proc.stdin.closed:
            try:
                proc.stdin.close()
            except OSError:
                pass
