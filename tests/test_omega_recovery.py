import hashlib
import sqlite3
import tempfile
import unittest
from pathlib import Path
from contextlib import closing
from omega_recovery import snapshot, restore_rehearsal

class TestRecovery(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.src = self.root / "source.sqlite"
        self.backup = self.root / "backup.sqlite"
        self.restored = self.root / "restored.sqlite"
        self.db = sqlite3.connect(self.src)
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.execute("PRAGMA wal_autocheckpoint=0")
        self.db.execute("CREATE TABLE task(id INTEGER PRIMARY KEY, state TEXT)")
        self.db.execute("INSERT INTO task VALUES(1,'PASS')")
        self.db.commit()
    def tearDown(self):
        self.db.close()
        self.temp.cleanup()
    def rows(self, p):
        with closing(sqlite3.connect(p)) as db:
            return db.execute("SELECT * FROM task ORDER BY id").fetchall()
    def test_wal_restore(self):
        self.db.execute("INSERT INTO task VALUES(2,'PENDING')")
        self.db.commit()
        self.assertTrue(Path(str(self.src)+"-wal").exists())
        self.db.execute("INSERT INTO task VALUES(3,'RUNNING')")
        report = snapshot(self.src, self.backup)
        self.assertEqual(self.rows(self.backup), [(1,'PASS'),(2,'PENDING')])
        self.assertEqual(report["sha256"],hashlib.sha256(self.backup.read_bytes()).hexdigest())
        self.assertEqual(restore_rehearsal(self.backup,self.restored,report["sha256"]),report)
        self.assertEqual(self.rows(self.restored),self.rows(self.backup))
        self.assertEqual(self.db.execute("SELECT count(*) FROM task").fetchone()[0],3)
    def test_existing_destination(self):
        self.backup.write_bytes(b"untouched")
        with self.assertRaises(FileExistsError): snapshot(self.src,self.backup)
        self.assertEqual(self.backup.read_bytes(),b"untouched")
    def test_restore_cannot_replace_source(self):
        r=snapshot(self.src,self.backup)
        with self.assertRaises(FileExistsError): restore_rehearsal(self.backup,self.src,r["sha256"])
    def test_tamper(self):
        r=snapshot(self.src,self.backup)
        with open(self.backup,"ab") as f: f.write(b"altered")
        with self.assertRaises(ValueError): restore_rehearsal(self.backup,self.restored,r["sha256"])
        self.assertFalse(self.restored.exists())
        self.assertFalse(list(self.root.glob(".recovery-*")))
    def test_invalid_sqlite_correct_hash(self):
        self.backup.write_bytes(b"x"*512)
        with self.assertRaises((ValueError, sqlite3.DatabaseError)):
            restore_rehearsal(self.backup,self.restored,hashlib.sha256(self.backup.read_bytes()).hexdigest())
        self.assertFalse(self.restored.exists())
    def test_missing_source_not_created(self):
        missing=self.root/"missing.sqlite"
        with self.assertRaises(ValueError): snapshot(missing,self.backup)
        self.assertFalse(missing.exists())
    def test_invalid_timeout(self):
        for v in (0,-1,float("nan"),float("inf"),True):
            with self.assertRaises(ValueError): snapshot(self.src,self.backup,timeout=v)
    def test_invalid_hash(self):
        with self.assertRaises(ValueError): restore_rehearsal(self.src,self.restored,"bad")
    def test_backup_cannot_overwrite_source(self):
        with self.assertRaises(FileExistsError): snapshot(self.src,self.src)
    def test_sidecar_collision(self):
        sidecar=Path(str(self.backup)+"-wal")
        sidecar.write_bytes(b"untouched")
        with self.assertRaises(FileExistsError): snapshot(self.src,self.backup)
        self.assertEqual(sidecar.read_bytes(),b"untouched")
        self.assertFalse(self.backup.exists())
    def test_wal_mode_restore_rejected(self):
        self.db.execute("PRAGMA wal_checkpoint(FULL)")
        self.backup.write_bytes(self.src.read_bytes())
        with self.assertRaises(ValueError):
            restore_rehearsal(self.backup,self.restored,hashlib.sha256(self.backup.read_bytes()).hexdigest())
        self.assertFalse(self.restored.exists())
    def test_empty_source_rejected(self):
        empty=self.root/"empty.sqlite"
        empty.touch()
        with self.assertRaises(ValueError): snapshot(empty,self.backup)
        self.assertFalse(self.backup.exists())
