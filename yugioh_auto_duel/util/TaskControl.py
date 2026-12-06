"""Cooperative task control, scoped to the current automation worker thread."""

from contextlib import contextmanager
import threading
import time


class TaskCancelled(BaseException):
    """Unwind automation even through helpers which catch Exception."""


class TaskControl:
    def __init__(self, stop_event=None, *, clock=time.monotonic):
        self.stop_event = stop_event if stop_event is not None else threading.Event()
        self._clock = clock
        self._condition = threading.Condition()
        self._paused_at = None
        self._paused_seconds = 0.0
        self._generation = 0
        self._finished = False

    @property
    def paused(self):
        with self._condition:
            return self._paused_at is not None

    @property
    def generation(self):
        with self._condition:
            return self._generation

    def _now(self):
        instant = self._paused_at if self._paused_at is not None else self._clock()
        return instant - self._paused_seconds

    def active_time(self):
        with self._condition:
            return self._now()

    def pause(self):
        with self._condition:
            if self.stop_event.is_set() or self._finished or self._paused_at is not None:
                return False
            self._paused_at = self._clock()
            self._generation += 1
            self._condition.notify_all()
            return True

    def resume(self):
        with self._condition:
            if self.stop_event.is_set() or self._finished or self._paused_at is None:
                return False
            self._paused_seconds += self._clock() - self._paused_at
            self._paused_at = None
            self._condition.notify_all()
            return True

    def stop(self):
        with self._condition:
            self.stop_event.set()
            self._condition.notify_all()

    def finish(self):
        with self._condition:
            self._finished = True
            self._condition.notify_all()

    def checkpoint(self):
        with self._condition:
            while True:
                if self.stop_event.is_set() or self._finished:
                    raise TaskCancelled()
                if self._paused_at is None:
                    return self._generation
                # Also honor a legacy caller setting stop_event directly.
                self._condition.wait(0.05)

    def wait(self, seconds, event=None):
        """Wait in active seconds; return True when an external event is set."""
        if seconds < 0:
            raise ValueError("sleep length must be non-negative")
        with self._condition:
            deadline = self._now() + seconds
            while True:
                if self.stop_event.is_set() or self._finished:
                    raise TaskCancelled()
                if event is not None and event.is_set():
                    return True
                remaining = deadline - self._now()
                if self._paused_at is None and remaining <= 0:
                    return False
                # Event.set() cannot notify this condition; bound that latency.
                interval = 0.05 if event is not None else remaining
                if self._paused_at is not None:
                    interval = 0.05
                self._condition.wait(max(0, min(interval, 0.05)))


_local = threading.local()


def current_control():
    return getattr(_local, "control", None)


@contextmanager
def task_scope(control):
    previous = current_control()
    _local.control = control
    try:
        yield control
    finally:
        _local.control = previous


def checkpoint():
    control = current_control()
    return control.checkpoint() if control is not None else 0


def sleep(seconds):
    control = current_control()
    if control is None:
        time.sleep(seconds)
    else:
        control.wait(seconds)


def wait_event(event, seconds):
    control = current_control()
    return event.wait(seconds) if control is None else control.wait(seconds, event)


class ActiveTimer(threading.Thread):
    """One-shot watchdog using the worker's clock, with prompt cancellation."""

    def __init__(self, seconds, callback, args=(), *, control, claim_callback=False):
        super().__init__(daemon=True)
        self.control = control
        self.deadline = control.active_time() + seconds
        self.callback = callback
        self.args = args
        self._cancelled = False
        self.claim_callback = claim_callback

    def cancel(self):
        with self.control._condition:
            self._cancelled = True
            self.control._condition.notify_all()

    def run(self):
        control = self.control
        with control._condition:
            while True:
                if self._cancelled or control._finished or control.stop_event.is_set():
                    return
                remaining = self.deadline - control._now()
                if control._paused_at is None and remaining <= 0:
                    # Claim completion/timeout and stop under the same lock as
                    # pause; only slow notification delivery happens outside it.
                    if self.claim_callback:
                        notification = self.callback(*self.args, _claim_only=True)
                    else:
                        control.stop()
                        notification = lambda: self.callback(*self.args)
                    break
                control._condition.wait(0.05 if control._paused_at is not None else min(remaining, 0.05))
        if notification is not None:
            notification()


def watchdog(seconds, callback, args=(), *, claim_callback=False):
    control = current_control()
    if control is None:
        return threading.Timer(seconds, callback, args=args)
    return ActiveTimer(seconds, callback, args=args, control=control, claim_callback=claim_callback)
