import unittest
from factory import Ledger
from worker_dispatch import dispatch_once
from evidence_verify import verify_evidence

class EvidenceTests(unittest.TestCase):
    def test_dispatch_and_tamper(self):
        l=Ledger(":memory:")
        try:
            l.add("a")
            r=dispatch_once(l,"w",{"a":lambda:b"fixture"},{"a":lambda x:x==b"fixture"})
            e=r["evidence"]
            self.assertTrue(verify_evidence(e,b"fixture"))
            self.assertFalse(verify_evidence(e,b"changed"))
            self.assertFalse(verify_evidence({**e,"bytes":True},b"fixture"))
            self.assertFalse(verify_evidence({**e,"verification":"FAILED"},b"fixture"))
            self.assertFalse(verify_evidence({**e,"sha256":"0"*64},b"fixture"))
        finally:
            l.close()
    def test_invalid(self):
        self.assertFalse(verify_evidence({},b""))
        self.assertFalse(verify_evidence(None,b"x"))
