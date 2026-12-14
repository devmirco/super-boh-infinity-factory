import unittest
from artifact_contract import validate_inventory

class ContractTests(unittest.TestCase):
    def row(self,path='index.html',size=1,digest='a'*64):
        return {'path':path,'bytes':size,'sha256':digest}
    def test_valid(self):
        self.assertEqual(validate_inventory([self.row(),self.row('assets/a.js',3)]),4)
    def test_windows_reserved(self):
        for p in ('CON.txt','folder/AUX.md','COM1.py','LPT9.txt','NUL.json','folder./a.js'):
            with self.subTest(p=p),self.assertRaises(ValueError):
                validate_inventory([self.row(p)])
    def test_collision(self):
        for p in ('INDEX.HTML','index.html/a.js'):
            with self.subTest(p=p),self.assertRaises(ValueError):
                validate_inventory([self.row(),self.row(p)])
    def test_invalid_size(self):
        for size in (-1,True,1.0,'1'):
            with self.subTest(size=size),self.assertRaises(ValueError):
                validate_inventory([self.row(size=size)])
    def test_digest(self):
        for digest in ('x'*64,'A'*64,'a'*63,None):
            with self.subTest(digest=digest),self.assertRaises(ValueError):
                validate_inventory([self.row(digest=digest)])
    def test_budget(self):
        with self.assertRaises(ValueError):
            validate_inventory([self.row(size=2)],max_bytes=1)
    def test_reserved_manifest(self):
        with self.assertRaises(ValueError):
            validate_inventory([self.row('DELIVERY-MANIFEST.JSON')])
    def test_path_escape(self):
        for p in ('../a.md','/a.md','a\\b.md','a//b.md','.hidden.md','a/./b.md'):
            with self.subTest(p=p),self.assertRaises(ValueError):
                validate_inventory([self.row(p)])
