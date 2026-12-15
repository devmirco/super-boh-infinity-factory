"""Bounded local execution loop; trusted pure handlers only."""
from registry_loader import import_registry
from worker_dispatch import dispatch_once

def run_batch(ledger, rows, owner, handlers, verifiers, *, limit=32, stop=None):
    if type(limit) is not int or not 1 <= limit <= 250:
        raise ValueError("invalid batch limit")
    if type(handlers) is not dict or type(verifiers) is not dict:
        raise ValueError("explicit trusted bindings required")
    handlers, verifiers = dict(handlers), dict(verifiers)
    if stop is not None and not callable(stop):
        raise ValueError("invalid stop callback")
    imported = import_registry(ledger, rows)
    scope = {row["id"] for row in rows}
    h = {k:v for k,v in handlers.items() if k in scope}
    v = {k:f for k,f in verifiers.items() if k in scope}
    outcomes = []
    reason = "LIMIT"
    for _ in range(limit):
        if stop is not None and stop():
            reason = "STOPPED"
            break
        result = dispatch_once(ledger, owner, h, v)
        if result["status"] == "IDLE":
            reason = "IDLE"
            break
        outcomes.append(result)
        if result["status"] == "LEASE_LOST":
            reason = "LEASE_LOST"
            break
    states = ledger.readiness(allowed=sorted(h.keys() & v.keys()))
    return {"import":imported,"reason":reason,"outcomes":outcomes,
            "states":{k:states[k] for k in sorted(scope)}}
