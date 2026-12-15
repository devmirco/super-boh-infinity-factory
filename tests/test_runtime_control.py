import tempfile
import unittest
from pathlib import Path
from factory import Ledger
from runtime_control import RuntimeControl
from runtime_batch import run_batch

class ControlTests(unittest.TestCase):
    def test_persistence_and_fencing(self):
        with tempfile.TemporaryDirectory() as d:
            p=str(Path(d)/"ledger.db")
            l=Ledger(p)
            c=RuntimeControl(l)
            self.assertTrue(c.stop_requested())
            c.set("PLAY",0)
            l.close()
            l=Ledger(p)
            try:
                c=RuntimeControl(l)
                self.assertFalse(c.stop_requested())
                with self.assertRaises(ValueError):
                    c.set("STOPPED",0)
                c.set("PAUSED",1)
                self.assertTrue(c.stop_requested())
            finally:
                l.close()
    def test_batch_control(self):
        l=Ledger(":memory:")
        try:
            c=RuntimeControl(l)
            rows=[{"id":"a","depends":[]}]
            h={"a":lambda:b"fixture"}
            v={"a":lambda x:x==b"fixture"}
            self.assertEqual(run_batch(l,rows,"w",h,v,stop=c.stop_requested)["reason"],"STOPPED")
            c.set("PLAY",0)
            self.assertEqual(run_batch(l,rows,"w",h,v,stop=c.stop_requested)["states"]["a"],"PASS")
        finally:
            l.close()
