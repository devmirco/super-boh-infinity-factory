"""Read-only admission policy. No runtime, process or network side effects."""
import math
from dataclasses import dataclass

@dataclass(frozen=True)
class Decision:
    allowed: bool
    reason: str

def admission(*, mode=None, observed_at=None, now=None, workers=None,
              cpu=None, memory=None, disk_free=None,
              max_age=60, max_cpu=85, max_memory=85, min_disk_free=10):
    """Decide whether a new job may start; percentages are 0..100.
    Only a trusted local adapter may supply observations. This is not a kill switch.
    """
    if mode != "PLAY":
        return Decision(False, "NOT_PLAY")
    numbers = (observed_at, now, cpu, memory, disk_free, max_age,
               max_cpu, max_memory, min_disk_free)
    if any(type(n) not in (int, float) or (type(n) is float and not math.isfinite(n))
           or abs(n) > 10**15 for n in numbers):
        return Decision(False, "INVALID_TELEMETRY")
    if type(workers) is not int or workers < 0:
        return Decision(False, "INVALID_TELEMETRY")
    if not all(0 <= n <= 100 for n in (cpu, memory, disk_free,
                                        max_cpu, max_memory, min_disk_free)):
        return Decision(False, "INVALID_TELEMETRY")
    if max_age <= 0 or now < observed_at or now - observed_at > max_age:
        return Decision(False, "STALE_TELEMETRY")
    if workers == 0:
        return Decision(False, "NO_WORKERS")
    if cpu >= max_cpu or memory >= max_memory or disk_free <= min_disk_free:
        return Decision(False, "RESOURCE_PAUSE")
    return Decision(True, "ADMISSION_ONLY")
