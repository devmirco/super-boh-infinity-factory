import unittest
from omega_guard import admission

class TestAdmission(unittest.TestCase):
    def decide(self, **kw):
        base = dict(mode="PLAY", observed_at=100, now=120, workers=1,
                    cpu=30, memory=40, disk_free=50)
        return admission(**(base | kw))
    def test_healthy(self):
        self.assertTrue(self.decide().allowed)
        self.assertEqual(self.decide().reason, "ADMISSION_ONLY")
    def test_modes_fail_closed(self):
        for mode in ("PAUSE", "STOP", "RESOURCE_PAUSE", None, "UNKNOWN"):
            self.assertFalse(self.decide(mode=mode).allowed)
    def test_stale(self):
        self.assertEqual(self.decide(now=161).reason, "STALE_TELEMETRY")
    def test_future(self):
        self.assertFalse(self.decide(now=99).allowed)
    def test_zero_workers(self):
        self.assertEqual(self.decide(workers=0).reason, "NO_WORKERS")
    def test_invalid_workers(self):
        for value in (True, -1, 1.5, None):
            self.assertFalse(self.decide(workers=value).allowed)
    def test_thresholds(self):
        for kw in (dict(cpu=85), dict(memory=85), dict(disk_free=10)):
            self.assertEqual(self.decide(**kw).reason, "RESOURCE_PAUSE")
    def test_bad_values(self):
        for value in (None, float("nan"), float("inf"), True, -1, 101, "10"):
            self.assertFalse(self.decide(cpu=value).allowed)
    def test_bad_config(self):
        for kw in (dict(max_age=0), dict(max_cpu=101), dict(min_disk_free=-1)):
            self.assertFalse(self.decide(**kw).allowed)
    def test_boundary_freshness(self):
        self.assertTrue(self.decide(now=160).allowed)
    def test_missing_and_oversized(self):
        self.assertFalse(admission().allowed)
        self.assertFalse(admission(mode="PLAY").allowed)
        self.assertFalse(self.decide(cpu=10**1000).allowed)
        self.assertFalse(self.decide(now=10**1000).allowed)
