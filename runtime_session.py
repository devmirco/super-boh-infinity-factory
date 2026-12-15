"""Local trusted runtime composition. Not a remote execution endpoint."""
from runtime_control import RuntimeControl
from runtime_batch import run_batch

class RuntimeSession:
    def __init__(self, ledger, rows, handlers, verifiers):
        self.ledger=ledger
        self.rows=[{"id":r["id"],"depends":list(r["depends"])} for r in rows]
        self.handlers=dict(handlers)
        self.verifiers=dict(verifiers)
        self.control=RuntimeControl(ledger)
    def command(self, state, revision):
        return self.control.set(state,revision)
    def tick(self, owner, limit=32):
        return run_batch(self.ledger,self.rows,owner,self.handlers,self.verifiers,
                         limit=limit,stop=self.control.stop_requested)
