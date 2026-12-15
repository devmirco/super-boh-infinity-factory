import sys
import unittest
from omega_local_telemetry import cpu_percent, local_admission, WindowsSampler

class TestLocalAdmission(unittest.TestCase):
    def decide(self, before=("PLAY",1,7), after=None, readings=(30,40,50), times=(100,101), **kw):
        controls=iter([before, before if after is None else after])
        clock=iter(times)
        return local_admission(lambda:next(controls), lambda:readings, clock=lambda:next(clock), **kw)
    def test_valid(self):
        d,r=self.decide()
        self.assertTrue(d.allowed)
        self.assertEqual(r,7)
    def test_pause_no_sample(self):
        def fail(): self.fail("sample must not run")
        d,r=local_admission(lambda:("PAUSE",1,1),fail)
        self.assertEqual(d.reason,"NOT_PLAY")
        self.assertIsNone(r)
    def test_zero_workers(self):
        self.assertEqual(self.decide(before=("PLAY",0,1))[0].reason,"NO_WORKERS")
    def test_stop_during_sample(self):
        self.assertEqual(self.decide(after=("STOP",1,8))[0].reason,"CONTROL_CHANGED")
    def test_aba_revision(self):
        self.assertFalse(self.decide(after=("PLAY",1,9))[0].allowed)
    def test_stale(self):
        self.assertEqual(self.decide(times=(100,103))[0].reason,"STALE_TELEMETRY")
    def test_clock_regression(self):
        self.assertFalse(self.decide(times=(100,99))[0].allowed)
    def test_resource_limits(self):
        for readings in ((85,40,50),(20,85,50),(20,30,10)):
            self.assertEqual(self.decide(readings=readings)[0].reason,"RESOURCE_PAUSE")
    def test_invalid_inputs(self):
        for kwargs in ({"before":("PLAY",True,7)},{"before":("PLAY",1,True)},{"readings":(float("nan"),40,50)},{"max_age":float("inf")}):
            self.assertFalse(self.decide(**kwargs)[0].allowed)
    def test_reader_failure(self):
        def fail(): raise OSError("sensitive exception")
        d,r=local_admission(lambda:("PLAY",1,1),fail)
        self.assertEqual(d.reason,"LOCAL_SAMPLE_FAILED")
        self.assertIsNone(r)
    def test_cpu_math(self):
        self.assertEqual(cpu_percent((10,20,30),(40,60,50)),50)
    def test_bad_cpu_counters(self):
        for first,second in (((1,2,3),(1,2,3)),((10,20,30),(9,60,50)),((0,0,0),(20,10,20))):
            with self.assertRaises(ValueError): cpu_percent(first,second)
    @unittest.skipIf(sys.platform=="win32","non-Windows refusal only")
    def test_unsupported_platform(self):
        with self.assertRaises(OSError): WindowsSampler("C:\\")
