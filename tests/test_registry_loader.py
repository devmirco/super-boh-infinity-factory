import unittest
from factory import Ledger
from registry_loader import import_registry
from worker_dispatch import dispatch_once

class RegistryTests(unittest.TestCase):
    def setUp(self):
        self.l=Ledger(":memory:")
    def tearDown(self):
        self.l.close()
    def test_import_and_dispatch(self):
        rows=[{"id":"G01.02","depends":["G01.01"],"state":"PASS"},{"id":"G01.01","depends":[]}]
        self.assertEqual(import_registry(self.l,rows),{"imported":2,"preserved":0})
        self.assertEqual(self.l.readiness(),{"G01.01":"READY","G01.02":"WAITING_DEPENDENCIES"})
        self.assertEqual(dispatch_once(self.l,"w",{"G01.01":lambda:b"fixture"},{"G01.01":lambda x:x==b"fixture"})["status"],"PASS")
        self.assertEqual(import_registry(self.l,rows),{"imported":0,"preserved":2})
        self.assertEqual(self.l.readiness()["G01.01"],"PASS")
    def test_cycle(self):
        with self.assertRaises(ValueError):
            import_registry(self.l,[{"id":"a","depends":["b"]},{"id":"b","depends":["a"]}])
        self.assertEqual(self.l.readiness(),{})
    def test_unknown_dependency(self):
        with self.assertRaises(ValueError):
            import_registry(self.l,[{"id":"a","depends":["missing"]}])
    def test_duplicate(self):
        with self.assertRaises(ValueError):
            import_registry(self.l,[{"id":"a","depends":[]},{"id":"a","depends":[]}])
    def test_atomic_conflict(self):
        self.l.add("z")
        with self.assertRaises(ValueError):
            import_registry(self.l,[{"id":"a","depends":[]},{"id":"z","depends":["a"]}])
        self.assertEqual(self.l.readiness(),{"z":"READY"})
    def test_250_fixture(self):
        rows=[{"id":f"T{i:03}","depends":[] if i==0 else [f"T{i-1:03}"]} for i in range(250)]
        self.assertEqual(import_registry(self.l,rows)["imported"],250)
        self.assertEqual(list(self.l.readiness().values()).count("READY"),1)
