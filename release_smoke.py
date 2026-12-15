"""Executable synthetic acceptance of the integrated local runtime.
Never installs software, uses private data or performs external actions.
"""
import json
import tempfile
from pathlib import Path
from factory import Ledger
from runtime_batch import run_batch

def smoke():
    rows=[{"id":f"T{i:03}","depends":[] if i==0 else [f"T{i-1:03}"]} for i in range(250)]
    outputs={r["id"]:r["id"].encode("ascii") for r in rows}
    handlers={k:(lambda value=v:value) for k,v in outputs.items()}
    verifiers={k:(lambda actual,expected=v:actual==expected) for k,v in outputs.items()}
    with tempfile.TemporaryDirectory() as tmp:
        path=Path(tmp)/"acceptance.sqlite"
        ledger=Ledger(path)
        try:
            first=run_batch(ledger,rows,"smoke",handlers,verifiers,limit=125)
            if list(first["states"].values()).count("PASS")!=125:
                raise RuntimeError("first batch acceptance failed")
        finally:
            ledger.close()
        ledger=Ledger(path)
        try:
            second=run_batch(ledger,rows,"smoke",handlers,verifiers,limit=250)
            if list(second["states"].values()).count("PASS")!=250 or len(second["outcomes"])!=125:
                raise RuntimeError("resume acceptance failed")
            hashes=ledger.db.execute("SELECT COUNT(*) FROM task WHERE state='PASS' AND evidence IS NOT NULL").fetchone()[0]
            if hashes!=250 or ledger.db.execute("PRAGMA integrity_check").fetchone()[0]!="ok":
                raise RuntimeError("evidence or database integrity failure")
            return {"scope":"synthetic","tasks":250,"first_batch":125,"resumed_batch":125,
                    "verified_evidence":hashes,"integrity":"ok","status":"PASS",
                    "production_acceptance":False}
        finally:
            ledger.close()

if __name__=="__main__":
    print(json.dumps(smoke(),sort_keys=True))
