import unittest
from factory import Ledger
from runtime_evidence import snapshot

class EvidenceTests(unittest.TestCase):
    def test_snapshot(self):
        l=Ledger(":memory:")
        try:
            l.add("a")
            t,token=l.claim("worker",now=1)
            l.finish(t,token,"synthetic-private-fixture",True,now=2)
            a=snapshot(l)
            self.assertEqual(a,snapshot(l))
            self.assertEqual(a["counts"],{"PASS":1})
            self.assertNotIn("synthetic-private-fixture",str(a))
            self.assertEqual(len(a["tasks"][0]["evidence_record_sha256"]),64)
        finally:
            l.close()
