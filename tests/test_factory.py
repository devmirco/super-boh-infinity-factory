import tempfile
import unittest
from pathlib import Path
from factory import Ledger

class TestLedger(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.path=Path(self.tmp.name)/"test.sqlite"
        self.l=Ledger(self.path)
    def tearDown(self):
        self.l.close()
        self.tmp.cleanup()
    def test_dependency(self):
        self.l.add("a",1)
        self.l.add("b",0,["a"])
        a,t=self.l.claim("one",now=0)
        self.assertEqual(a,"a")
        self.assertIsNone(self.l.claim("two",now=1))
        self.l.finish(a,t,"test evidence",True,now=2)
        self.assertEqual(self.l.claim("two",now=3)[0],"b")
    def test_recovery_and_fencing(self):
        self.l.add("a")
        a,t=self.l.claim("one",seconds=1,now=0)
        a,t2=self.l.claim("two",now=2)
        self.assertNotEqual(t,t2)
        with self.assertRaises(ValueError):
            self.l.finish(a,t,"old",True,now=2)
        self.l.finish(a,t2,"new",True,now=3)
    def test_evidence(self):
        self.l.add("a")
        a,t=self.l.claim("one",now=0)
        with self.assertRaises(ValueError):
            self.l.finish(a,t,"",True,now=1)
    def test_persistence(self):
        self.l.add("a")
        other=Ledger(self.path)
        try:
            self.assertEqual(other.claim("two",now=0)[0],"a")
            self.assertIsNone(self.l.claim("one",now=1))
        finally: other.close()
    def test_bounded_retry(self):
        self.l.add("a")
        for now in range(3):
            self.assertIsNotNone(self.l.claim("one",seconds=1,now=now))
        self.assertIsNone(self.l.claim("one",now=3))
        self.assertEqual(self.l.db.execute("SELECT state FROM task").fetchone()[0],"FAILED")

    def test_readiness_transitive_failure(self):
        self.l.add("a")
        self.l.add("b",dependencies=["a"])
        self.l.add("c",dependencies=["b"])
        a,t=self.l.claim("one",now=0)
        self.l.finish(a,t,"failure",False,now=1)
        self.assertEqual(self.l.readiness(now=2),{"a":"FAILED","b":"BLOCKED_FAILED_DEPENDENCY","c":"BLOCKED_FAILED_DEPENDENCY"})
    def test_readiness_unbound_and_waiting(self):
        self.l.add("a")
        self.l.add("b",dependencies=["a"])
        self.assertEqual(self.l.readiness([],now=0),{"a":"UNBOUND","b":"WAITING_DEPENDENCIES"})
        self.assertEqual(self.l.readiness(["a"],now=0)["a"],"READY")
        self.assertEqual(self.l.db.execute("SELECT state FROM task WHERE id='a'").fetchone()[0],"PENDING")
    def test_readiness_expired_no_mutation(self):
        self.l.add("a")
        self.l.claim("one",seconds=1,now=0)
        self.assertEqual(self.l.readiness(now=1)["a"],"EXPIRED_LEASE")
        self.assertEqual(self.l.db.execute("SELECT state FROM task").fetchone()[0],"RUNNING")
        self.assertEqual(self.l.claim("two",now=1)[0],"a")
    def test_readiness_invalid_input(self):
        with self.assertRaises(ValueError): self.l.readiness(["unknown"],now=0)
        with self.assertRaises(ValueError): self.l.readiness(now=float("nan"))

    def test_scoped_recovery(self):
        self.l.add("a")
        self.l.add("b")
        a,t=self.l.claim("one",seconds=1,now=0,allowed=["a"])
        b,u=self.l.claim("two",now=1,allowed=["b"])
        self.assertEqual(b,"b")
        self.assertEqual(self.l.readiness(now=1)["a"],"EXPIRED_LEASE")
        self.assertEqual(self.l.claim("three",now=1,allowed=["a"])[0],"a")
        with self.assertRaises(ValueError): self.l.heartbeat(a,t,now=1)
    def test_heartbeat_fencing(self):
        self.l.add("a")
        a,t=self.l.claim("one",seconds=10,now=0)
        self.assertEqual(self.l.heartbeat(a,t,seconds=1,now=2),10)
        self.assertEqual(self.l.heartbeat(a,t,seconds=10,now=5),15)
        with self.assertRaises(ValueError): self.l.heartbeat(a,t,now=15)
    def test_invalid_clock_and_scope(self):
        self.l.add("a")
        for value in (True,float("nan"),float("inf"),-1,10**13):
            with self.assertRaises(ValueError): self.l.claim("one",now=value)
        for allowed in ("a",["unknown"],[True]):
            with self.assertRaises(ValueError): self.l.claim("one",now=0,allowed=allowed)
        for seconds in (True,0.5,3601):
            with self.assertRaises(ValueError): self.l.claim("one",seconds=seconds,now=0)
        self.assertEqual(self.l.readiness(now=0),{"a":"READY"})
