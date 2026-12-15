import unittest
from release_smoke import smoke
class ReleaseSmokeTests(unittest.TestCase):
    def test_persistent_end_to_end(self):
        r=smoke()
        self.assertEqual(r["tasks"],250)
        self.assertEqual(r["verified_evidence"],250)
        self.assertFalse(r["production_acceptance"])
