"""Isolated SQLite backup and restore rehearsal. Trusted local directories only.

No live restore, process control, network, automatic scheduling or secret access.
The caller must supply a new destination in an access-controlled local directory.
"""
from pathlib import Path
import hashlib
import hmac
import os
import re
import sqlite3
import tempfile
import time
from contextlib import closing

def _source(path):
    p = Path(path)
    if p.is_symlink() or not p.is_file():
        raise ValueError("regular source required")
    return p.resolve()

def _destination(path):
    p = Path(path)
    if any(os.path.lexists(str(p) + suffix) for suffix in ("", "-wal", "-shm", "-journal")):
        raise FileExistsError("destination or SQLite sidecar exists")
    if not p.parent.is_dir():
        raise ValueError("existing trusted destination directory required")
    return p.parent.resolve() / p.name

def _digest(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()

def _verify_sqlite(path):
    with open(path, "rb") as f:
        header = f.read(100)
    if len(header) != 100 or header[:16] != b"SQLite format 3\x00" or header[18:20] != b"\x01\x01":
        raise ValueError("standalone rollback-mode SQLite backup required")
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro&immutable=1", uri=True)) as db:
        if db.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
            raise ValueError("database integrity failed")

def _candidate(dest):
    fd, name = tempfile.mkstemp(prefix=".recovery-", suffix=".sqlite", dir=dest.parent)
    os.close(fd)
    return Path(name)

def _publish(candidate, dest, digest):
    # Atomic no-overwrite publication on a local filesystem supporting hard links.
    # Fail closed on unsupported filesystems; never fall back to replacing a file.
    with open(candidate, "rb") as f:
        os.fsync(f.fileno())
    os.link(candidate, dest)
    return {"sha256": digest, "bytes": dest.stat().st_size}

def snapshot(source, destination, *, timeout=10):
    """SQLite online backup includes committed WAL data, not uncommitted writes."""
    if type(timeout) not in (int, float) or not 0 < timeout <= 60:
        raise ValueError("invalid timeout")
    src, dst = _source(source), _destination(destination)
    with open(src, "rb") as f:
        if f.read(16) != b"SQLite format 3\x00":
            raise ValueError("invalid SQLite source")
    tmp = _candidate(dst)
    deadline = time.monotonic() + timeout
    def progress(status, remaining, total):
        if time.monotonic() > deadline:
            raise TimeoutError("backup deadline exceeded")
    try:
        with closing(sqlite3.connect(src.as_uri() + "?mode=ro", uri=True, timeout=min(timeout, 1))) as inp:
            with closing(sqlite3.connect(tmp, timeout=min(timeout, 1))) as out:
                inp.backup(out, pages=64, progress=progress, sleep=0.05)
                mode = out.execute("PRAGMA journal_mode=DELETE").fetchone()[0]
                if mode.lower() != "delete":
                    raise ValueError("standalone backup required")
        _verify_sqlite(tmp)
        return _publish(tmp, dst, _digest(tmp))
    finally:
        tmp.unlink(missing_ok=True)

def restore_rehearsal(backup, destination, expected_sha256):
    """Restore only to a new isolated file; never replaces a running database."""
    if type(expected_sha256) is not str or not re.fullmatch(r"[a-f0-9]{64}", expected_sha256):
        raise ValueError("expected SHA-256 required")
    src, dst = _source(backup), _destination(destination)
    tmp = _candidate(dst)
    try:
        h = hashlib.sha256()
        with open(src, "rb") as inp, open(tmp, "wb") as out:
            for block in iter(lambda: inp.read(1024 * 1024), b""):
                h.update(block)
                out.write(block)
        digest = h.hexdigest()
        if not hmac.compare_digest(digest, expected_sha256):
            raise ValueError("backup digest mismatch")
        if tmp.stat().st_size < 100:
            raise ValueError("invalid SQLite file")
        _verify_sqlite(tmp)
        return _publish(tmp, dst, digest)
    finally:
        tmp.unlink(missing_ok=True)
