"""Generic durable scheduler for explicitly registered handlers."""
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
    @staticmethod
    def _clock(now):
        now=time.time() if now is None else now
        if type(now) not in (int,float) or not 0<=now<=10**12:
            raise ValueError("invalid clock")
        return now
    @staticmethod
    def _expiry(now, seconds):
        if type(seconds) not in (int,float) or not 1<=seconds<=3600:
            raise ValueError("invalid lease")
        return now+seconds
    def _scope(self, allowed):
        known={i for i, in self.db.execute("SELECT id FROM task")}
        if allowed is None: return known
        if isinstance(allowed,(str,bytes)): raise ValueError("invalid allowlist")
        ids=set()
        for i in allowed:
            if type(i) is not str or i not in known:
                raise ValueError("unknown allowed task")
            ids.add(i)
        return ids
    def claim(self, owner, seconds=60, now=None, allowed=None):
        """Pass explicit trusted allowlist for scoped workers; None is legacy local maintenance."""
        if not isinstance(owner,str) or not owner.strip(): raise ValueError("invalid owner")
        with self.transaction():
            now=self._clock(now)
            expires=self._expiry(now,seconds)
            allowed=self._scope(allowed)
            if not allowed: return None
            expired=[i for i, in self.db.execute("SELECT id FROM task WHERE state='RUNNING' AND lease<=?",(now,)) if i in allowed]
            self.db.executemany("UPDATE task SET state=CASE WHEN attempts>=3 THEN 'FAILED' ELSE 'PENDING' END,owner=NULL,token=NULL,lease=NULL WHERE id=?",[(i,) for i in expired])
            row=next((r for r in self.db.execute("""SELECT t.id FROM task t WHERE t.state='PENDING' AND NOT EXISTS(SELECT 1 FROM dependency d JOIN task p ON p.id=d.prerequisite WHERE d.task=t.id AND p.state<>'PASS') ORDER BY t.priority,t.id""") if r[0] in allowed),None)
            if not row: return None
            token=uuid.uuid4().hex
            self.db.execute("UPDATE task SET state='RUNNING',owner=?,lease=?,token=?,attempts=attempts+1 WHERE id=?",(owner,expires,token,row[0]))
            return row[0],token
    def finish(self, task, token, evidence, success, now=None):
        if success and not evidence: raise ValueError("evidence required")
        with self.transaction():
            now=self._clock(now)
            r=self.db.execute("UPDATE task SET state=?,evidence=?,owner=NULL,token=NULL,lease=NULL WHERE id=? AND token=? AND state='RUNNING' AND lease>?",("PASS" if success else "FAILED",evidence,task,token,now))
            if r.rowcount!=1: raise ValueError("stale or invalid lease")
    def heartbeat(self, task, token, seconds=60, now=None):
        with self.transaction():
            now=self._clock(now)
            expires=self._expiry(now,seconds)
            r=self.db.execute("UPDATE task SET lease=MAX(lease,?) WHERE id=? AND token=? AND state='RUNNING' AND lease>?",(expires,task,token,now))
            if r.rowcount!=1: raise ValueError("stale or invalid lease")
            return self.db.execute("SELECT lease FROM task WHERE id=?",(task,)).fetchone()[0]
    def readiness(self, allowed=None, now=None):
        """Read-only consistent diagnostic. Does not grant claims or change states."""
        with self.transaction():
            now=self._clock(now)
            jobs={i:(s,l) for i,s,l in self.db.execute("SELECT id,state,lease FROM task")}
            allowed=self._scope(allowed)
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
