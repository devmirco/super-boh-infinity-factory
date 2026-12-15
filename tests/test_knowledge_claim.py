import unittest
from knowledge_claim import validate_claim

class ClaimTests(unittest.TestCase):
    def fixture(self):
        return {"kind":"fact","text":"Synthetic claim","sources":[{"source_id":"fixture","sha256":"a"*64,"start":0,"end":10}]}
    def test_structure(self):
        self.assertEqual(validate_claim(self.fixture())["verification"],"STRUCTURE_ONLY")
    def test_missing_source(self):
        c=self.fixture();c["sources"]=[]
        with self.assertRaises(ValueError):validate_claim(c)
    def test_duplicate(self):
        c=self.fixture();c["sources"]*=2
        with self.assertRaises(ValueError):validate_claim(c)
    def test_invalid_span(self):
        c=self.fixture();c["sources"][0]["end"]=0
        with self.assertRaises(ValueError):validate_claim(c)
