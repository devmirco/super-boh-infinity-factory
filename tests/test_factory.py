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
