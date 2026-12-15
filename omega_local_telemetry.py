"""Read-only local admission adapter; never starts/stops a process.

Bind only to trusted in-process control state and a trusted native sampler.
The caller must fence the admission decision against the scheduler claim.
"""
import ctypes
import math
import re
import shutil
import sys
import time
from omega_guard import Decision, admission


def cpu_percent(first, second):
    """GetSystemTimes counters: idle is already included in kernel."""
    if any(type(v) is not tuple or len(v) != 3 for v in (first, second)):
        raise ValueError("invalid counter shape")
    if any(type(x) is not int or not 0 <= x < 2**64 for x in (*first, *second)):
        raise ValueError("invalid counters")
    if first[0] > first[1] or second[0] > second[1]:
        raise ValueError("invalid idle counter")
    idle, kernel, user = (b-a for a,b in zip(first, second))
    total = kernel + user
    if min(idle, kernel, user) < 0 or total <= 0 or idle > kernel:
        raise ValueError("invalid CPU interval")
    return 100 * (total-idle) / total


class WindowsSampler:
    """Fixed local volume only. No shell, installs, network or credentials."""
    def __init__(self, volume, interval=0.25):
        if sys.platform != "win32":
            raise OSError("Windows required")
        if type(volume) is not str or not re.fullmatch(r"[A-Za-z]:\\", volume):
            raise ValueError("fixed local volume root required")
        if type(interval) not in (int,float) or not 0.1 <= interval <= 1:
            raise ValueError("invalid sample interval")
        self.volume = volume
        self.interval = interval
        self.api = ctypes.WinDLL("kernel32", use_last_error=True)
        self.api.GetDriveTypeW.argtypes = [ctypes.c_wchar_p]
        self.api.GetDriveTypeW.restype = ctypes.c_uint
        self.api.GetActiveProcessorGroupCount.argtypes = []
        self.api.GetActiveProcessorGroupCount.restype = ctypes.c_ushort

    def _times(self):
        from ctypes import wintypes
        values = [wintypes.FILETIME() for _ in range(3)]
        fn = self.api.GetSystemTimes
        fn.argtypes = [ctypes.POINTER(wintypes.FILETIME)] * 3
        fn.restype = wintypes.BOOL
        if not fn(*(ctypes.byref(v) for v in values)):
            raise OSError("CPU sample failed")
        return tuple((v.dwHighDateTime << 32) | v.dwLowDateTime for v in values)

    def _memory(self):
        from ctypes import wintypes
        class Memory(ctypes.Structure):
            _fields_ = [("length",wintypes.DWORD),("load",wintypes.DWORD)] + [
                (name,ctypes.c_ulonglong) for name in
                ("total","available","page_total","page_available",
                 "virtual_total","virtual_available","extended_available")]
        data = Memory()
        data.length = ctypes.sizeof(data)
        fn = self.api.GlobalMemoryStatusEx
        fn.argtypes = [ctypes.POINTER(Memory)]
        fn.restype = wintypes.BOOL
        if not fn(ctypes.byref(data)) or not data.total or data.available > data.total:
            raise OSError("memory sample failed")
        return 100*(data.total-data.available)/data.total

    def __call__(self):
        # GetSystemTimes cannot measure all processor groups on multi-group hosts.
        if self.api.GetActiveProcessorGroupCount() != 1:
            raise OSError("unsupported processor groups")
        if self.api.GetDriveTypeW(self.volume) != 3:
            raise OSError("not a fixed local volume")
        first = self._times()
        time.sleep(self.interval)
        cpu = cpu_percent(first, self._times())
        memory = self._memory()
        disk = shutil.disk_usage(self.volume)
        if disk.total <= 0 or not 0 <= disk.free <= disk.total:
            raise OSError("invalid disk sample")
        return cpu, memory, 100*disk.free/disk.total


def _control(value):
    if type(value) is not tuple or len(value) != 3:
        raise ValueError("control shape")
    mode, workers, revision = value
    if type(mode) is not str or type(workers) is not int or workers < 0:
        raise ValueError("control values")
    if type(revision) is not int or revision < 0:
        raise ValueError("revision")
    return mode, workers, revision


def local_admission(read_control, sample, *, clock=time.monotonic, max_age=2):
    """Return (decision, revision). No credentials or raw readings are logged.

    read_control is a trusted local callback returning (mode, workers, revision).
    Revision must change on every control mutation, including ABA transitions.
    The scheduler must recheck the revision under its own claim lock.
    """
    try:
        if type(max_age) not in (int,float) or not 0 < max_age <= 60:
            return Decision(False,"INVALID_CONFIG"), None
        before = _control(read_control())
        if before[0] != "PLAY":
            return Decision(False,"NOT_PLAY"), None
        if not before[1]:
            return Decision(False,"NO_WORKERS"), None
        start = clock()
        cpu, memory, disk_free = sample()
        after = _control(read_control())
        end = clock()
        if before != after:
            return Decision(False,"CONTROL_CHANGED"), None
        decision = admission(mode=after[0], workers=after[1], observed_at=start,
                             now=end, cpu=cpu, memory=memory, disk_free=disk_free,
                             max_age=max_age)
        return decision, after[2] if decision.allowed else None
    except Exception:
        return Decision(False,"LOCAL_SAMPLE_FAILED"), None
