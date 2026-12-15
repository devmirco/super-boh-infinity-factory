"""Read-only ledger evidence snapshot; no external actions."""
import hashlib
import json

def snapshot(ledger):
    with ledger.transaction():
        rows=ledger.db.execute("SELECT id,state,attempts,evidence FROM task ORDER BY id").fetchall()
    tasks=[]
    for task,state,attempts,evidence in rows:
        digest=hashlib.sha256(evidence.encode("utf-8")).hexdigest() if isinstance(evidence,str) else None
        tasks.append({"id":task,"state":state,"attempts":attempts,"evidence_record_sha256":digest})
    counts={}
    for task in tasks:
        counts[task["state"]]=counts.get(task["state"],0)+1
    payload={"schema":1,"scope":"local-ledger-not-production-certification","tasks":tasks,"counts":counts}
    canonical=json.dumps(payload,sort_keys=True,separators=(",",":"),ensure_ascii=True).encode("ascii")
    return {**payload,"snapshot_sha256":hashlib.sha256(canonical).hexdigest()}
