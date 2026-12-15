import unittest
from factory import Ledger
from worker_dispatch import dispatch_once

class DispatchTests(unittest.TestCase):
    def setUp(self):
        self.l=Ledger(":memory:")
        self.l.add("a")
        self.l.add("b",dependencies=["a"])
    def tearDown(self):
        self.l.close()
    def test_scoped_dependencies(self):
        self.assertEqual(dispatch_once(self.l,"w",{"b":lambda:b"b"},{"b":lambda x:True})["status"],"IDLE")
        h={"a":lambda:b"a","b":lambda:b"b"}
        v={"a":lambda x:x==b"a","b":lambda x:x==b"b"}
        self.assertEqual(dispatch_once(self.l,"w",h,v)["task"],"a")
        self.assertEqual(dispatch_once(self.l,"w",h,v)["task"],"b")
        self.assertEqual(self.l.readiness(),{"a":"PASS","b":"PASS"})
    def test_missing_verifier(self):
        self.assertEqual(dispatch_once(self.l,"w",{"a":lambda:b"a"},{})["status"],"IDLE")
    def test_failed_verifier(self):
        self.assertEqual(dispatch_once(self.l,"w",{"a":lambda:b"a"},{"a":lambda x:False})["status"],"FAILED")
        self.assertEqual(self.l.readiness()["b"],"BLOCKED_FAILED_DEPENDENCY")
    def test_expired_result(self):
        times=iter([0,2])
        r=dispatch_once(self.l,"w",{"a":lambda:b"a"},{"a":lambda x:True},lease=1,clock=lambda:next(times))
        self.assertEqual(r["status"],"LEASE_LOST")
        self.assertEqual(self.l.readiness(now=2)["a"],"EXPIRED_LEASE")
    def test_output_type(self):
        self.assertEqual(dispatch_once(self.l,"w",{"a":lambda:"a"},{"a":lambda x:True})["status"],"FAILED")
