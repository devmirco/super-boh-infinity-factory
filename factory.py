"""Generic durable scheduler for explicitly registered handlers."""
import math
import sqlite3
import time
import uuid
from contextlib import contextmanager

class Ledger:
    def __init__(self, path):
        self.db = sqlite3.connect(path, timeout=10, isolation_level=None)
        self.db.execute("PRAGMA foreign_keys=ON")
        self.db.executescript("""
        CREATE TABLE IF NOT EXISTS task(id TEXT PRIMARY KEY, state TEXT NOT NULL DEFAULT 'PENDING', priority INTEGER NOT NULL, owner TEXT, lease REAL, token TEXT, attempts INTEGER NOT NULL DEFAULT 0, evidence TEXT);
        CREATE TABLE IF NOT EXISTS dependency(task TEXT REFERENCES task(id), prerequisite TEXT REFERENCES task(id), PRIMARY KEY(task, prerequisite), CHECK(task<>prerequisite));
        """)
    @contextmanager
    def transaction(self):
        self.db.execute("BEGIN IMMEDIATE")
        try:
            yield
        except BaseException:
            self.db.execute("ROLLBACK")
            raise
        else:
            self.db.execute("COMMIT")
    def add(self, task, priority=0, dependencies=()):
        with self.transaction():
            self.db.execute("INSERT INTO task(id,priority) VALUES(?,?)",(task,priority))
            self.db.executemany("INSERT INTO dependency VALUES(?,?)",[(task,d) for d in dependencies])
    def claim(self, owner, seconds=60, now=None):
        if not owner or not 1<=seconds<=3600: raise ValueError("invalid lease")
        now=time.time() if now is None else now
        with self.transaction():
            self.db.execute("UPDATE task SET state=CASE WHEN attempts>=3 THEN 'FAILED' ELSE 'PENDING' END,owner=NULL,token=NULL,lease=NULL WHERE state='RUNNING' AND lease<=?",(now,))
            row=self.db.execute("""SELECT t.id FROM task t WHERE t.state='PENDING' AND NOT EXISTS(SELECT 1 FROM dependency d JOIN task p ON p.id=d.prerequisite WHERE d.task=t.id AND p.state<>'PASS') ORDER BY t.priority,t.id LIMIT 1""").fetchone()
            if not row: return None
            token=uuid.uuid4().hex
            self.db.execute("UPDATE task SET state='RUNNING',owner=?,lease=?,token=?,attempts=attempts+1 WHERE id=?",(owner,now+seconds,token,row[0]))
            return row[0],token
    def finish(self, task, token, evidence, success, now=None):
        if success and not evidence: raise ValueError("evidence required")
        now=time.time() if now is None else now
        with self.transaction():
            r=self.db.execute("UPDATE task SET state=?,evidence=?,owner=NULL,token=NULL,lease=NULL WHERE id=? AND token=? AND state='RUNNING' AND lease>?",("PASS" if success else "FAILED",evidence,task,token,now))
            if r.rowcount!=1: raise ValueError("stale or invalid lease")
    def readiness(self, allowed=None, now=None):
        """Read-only consistent diagnostic. Does not grant claims or change states."""
        now=time.time() if now is None else now
        if not isinstance(now,(int,float)) or not math.isfinite(now):
            raise ValueError("finite clock required")
        with self.transaction():
            jobs={i:(s,l) for i,s,l in self.db.execute("SELECT id,state,lease FROM task")}
            allowed=set(jobs) if allowed is None else set(allowed)
            if not allowed <= jobs.keys(): raise ValueError("unknown allowed task")
            deps={i:[] for i in jobs}
            for i,d in self.db.execute("SELECT task,prerequisite FROM dependency"):
                deps[i].append(d)
        blocked={i for i,(s,_) in jobs.items() if s=="FAILED"}
        while True:
            new={i for i,(s,_) in jobs.items() if s=="PENDING" and any(d in blocked for d in deps[i])}
            if new<=blocked: break
            blocked.update(new)
        result={}
        for i,(s,l) in sorted(jobs.items()):
            if s=="RUNNING" and l<=now: s="EXPIRED_LEASE"
            elif s=="PENDING":
                if i in blocked: s="BLOCKED_FAILED_DEPENDENCY"
                elif any(jobs[d][0]!="PASS" for d in deps[i]): s="WAITING_DEPENDENCIES"
                elif i not in allowed: s="UNBOUND"
                else: s="READY"
            result[i]=s
        return result
    def close(self): self.db.close()
