"""Trusted local cooperative control. No remote commands or auth claims."""
class RuntimeControl:
    def __init__(self, ledger):
        self.ledger=ledger
        with ledger.transaction():
            ledger.db.execute("CREATE TABLE IF NOT EXISTS runtime_control (id INTEGER PRIMARY KEY CHECK(id=1), state TEXT NOT NULL, revision INTEGER NOT NULL)")
            ledger.db.execute("INSERT OR IGNORE INTO runtime_control VALUES(1,'PAUSED',0)")
    def read(self):
        state,revision=self.ledger.db.execute("SELECT state,revision FROM runtime_control WHERE id=1").fetchone()
        return {"state":state,"revision":revision}
    def set(self,state,expected_revision):
        if state not in ("PLAY","PAUSED","STOPPED") or type(expected_revision) is not int or expected_revision<0:
            raise ValueError("invalid control")
        with self.ledger.transaction():
            r=self.ledger.db.execute("UPDATE runtime_control SET state=?,revision=revision+1 WHERE id=1 AND revision=?",(state,expected_revision))
            if r.rowcount!=1:
                raise ValueError("stale revision")
            return self.read()
    def stop_requested(self):
        return self.read()["state"]!="PLAY"
