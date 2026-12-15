import unittest
from factory import Ledger
from runtime_batch import run_batch

class BatchTests(unittest.TestCase):
    def setUp(self):
        self.l=Ledger(":memory:")
        self.rows=[{"id":"a","depends":[]},{"id":"b","depends":["a"]}]
        self.h={k:lambda:b"fixture" for k in ("a","b")}
        self.v={k:lambda x:x==b"fixture" for k in ("a","b")}
    def tearDown(self):
        self.l.close()
    def test_limit_resume(self):
        r=run_batch(self.l,self.rows,"worker",self.h,self.v,limit=1)
        self.assertEqual(r["states"],{"a":"PASS","b":"READY"})
        r=run_batch(self.l,self.rows,"worker",self.h,self.v)
        self.assertEqual(r["states"],{"a":"PASS","b":"PASS"})
        self.assertEqual(len(r["outcomes"]),1)
    def test_stop(self):
        r=run_batch(self.l,self.rows,"worker",self.h,self.v,stop=lambda:True)
        self.assertEqual(r["reason"],"STOPPED")
        self.assertEqual(r["outcomes"],[])
    def test_scope(self):
        self.l.add("other",priority=-1)
        h={**self.h,"other":lambda:b"fixture"}
        v={**self.v,"other":lambda x:True}
        run_batch(self.l,self.rows,"worker",h,v)
        self.assertEqual(self.l.readiness()["other"],"READY")
    def test_unbound(self):
        r=run_batch(self.l,self.rows,"worker",{}, {})
        self.assertEqual(r["states"]["a"],"UNBOUND")
    def test_failure_blocks(self):
        r=run_batch(self.l,self.rows,"worker",self.h,{**self.v,"a":lambda x:False})
        self.assertEqual(r["states"],{"a":"FAILED","b":"BLOCKED_FAILED_DEPENDENCY"})
    def test_limit_validation(self):
        with self.assertRaises(ValueError):
            run_batch(self.l,self.rows,"worker",self.h,self.v,limit=251)
        self.assertEqual(self.l.readiness(),{})
