"""Local claim admission for the existing SQLite Ledger and pure dispatchers.

The control object is trusted, in-process only. Never expose it directly to
network or Drive input. STOP/PAUSE deny new claims; they do not kill processes
or cancel a handler whose claim has already committed. No external actions.
"""
from contextlib import contextmanager
from dataclasses import dataclass
import threading
import time
from factory import Ledger
from omega_guard import Decision, admission


class ControlState:
    """One shared local control state; startup is explicitly STOP."""
    def __init__(self):
        self._lock = threading.RLock()
        self._value = ("STOP", 0, 0)

    def snapshot(self):
        with self._lock:
            return self._value

    def set(self, mode, workers):
        if type(mode) is not str or mode not in ("PLAY", "PAUSE", "STOP"):
            raise ValueError("invalid mode")
        if type(workers) is not int or workers < 0:
            raise ValueError("invalid worker availability")
        with self._lock:
            self._value = (mode, workers, self._value[2] + 1)
            return self._value


@dataclass
class _Ticket:
    control: tuple
    start: float
    last: float
    readings: tuple
    entered: bool = False


class _Denied(Exception):
    pass


class GuardedLedger(Ledger):
    """Admission checked after BEGIN IMMEDIATE and before COMMIT.

    Compatible with Ledger.claim's single transaction on the reviewed API.
    Use one SQLite connection per thread and the same ControlState for every
    local claimant. No distributed lock, host installation or runtime wiring.
    """
    def __init__(self, path, control, sampler, *, clock=time.monotonic, max_age=2):
        if type(control) is not ControlState or not callable(sampler) or not callable(clock):
            raise ValueError("trusted control and sampler required")
        if type(max_age) not in (int, float) or not 0 < max_age <= 60:
            raise ValueError("invalid max age")
        self._control = control
        self._sampler = sampler
        self._monotonic = clock
        self._max_age = max_age
        self._pending = None
        self.last_admission = Decision(False, "NOT_PLAY")
        super().__init__(path)

    def _deny(self, reason):
        self.last_admission = Decision(False, reason)
        raise _Denied()

    def _check(self, ticket):
        try:
            now = self._monotonic()
            if self._control.snapshot() != ticket.control:
                self._deny("CONTROL_CHANGED")
            if type(now) not in (int, float) or now < ticket.last:
                self._deny("STALE_TELEMETRY")
            cpu, memory, disk_free = ticket.readings
            result = admission(mode=ticket.control[0], workers=ticket.control[1],
                               observed_at=ticket.start, now=now, cpu=cpu,
                               memory=memory, disk_free=disk_free, max_age=self._max_age)
            if not result.allowed:
                self._deny(result.reason)
            ticket.last = now
            self.last_admission = result
        except _Denied:
            raise
        except Exception:
            self._deny("LOCAL_SAMPLE_FAILED")

    @contextmanager
    def transaction(self):
        ticket = self._pending
        if ticket is None:
            with super().transaction():
                yield
            return
        if ticket.entered:
            self._deny("CLAIM_CONTRACT_CHANGED")
        locked = False
        try:
            # SQLite may wait for a competing writer. Acquire control lock only
            # AFTER BEGIN, then keep it until rollback/commit has completed.
            with super().transaction():
                self._control._lock.acquire()
                locked = True
                ticket.entered = True
                self._check(ticket)
                yield
                self._check(ticket)
        finally:
            if locked:
                self._control._lock.release()

    def claim(self, owner, seconds=60, now=None, allowed=None):
        if self._pending is not None:
            raise RuntimeError("reentrant claim")
        if allowed is None:
            self.last_admission = Decision(False, "EXPLICIT_SCOPE_REQUIRED")
            return None
        before = self._control.snapshot()
        if before[0] != "PLAY" or not before[1]:
            self.last_admission = Decision(False, "NOT_PLAY" if before[0] != "PLAY" else "NO_WORKERS")
            return None
        try:
            start = self._monotonic()
            readings = self._sampler()
            if type(readings) is not tuple or len(readings) != 3:
                self._deny("INVALID_TELEMETRY")
            ticket = _Ticket(before, start, start, readings)
            self._check(ticket)
        except _Denied:
            return None
        except Exception:
            self.last_admission = Decision(False, "LOCAL_SAMPLE_FAILED")
            return None
        self._pending = ticket
        try:
            result = super().claim(owner, seconds=seconds, now=now, allowed=allowed)
            if not ticket.entered:
                raise RuntimeError("claim transaction contract changed")
            return result
        except _Denied:
            return None
        finally:
            self._pending = None
