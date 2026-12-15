"""Bounded local dispatcher for trusted, explicitly registered pure handlers.
No shell, network, automatic authorization, or external side effects.
Long-running or side-effecting handlers require a separate fenced executor.
"""
import hashlib
import json
from types import MappingProxyType

def dispatch_once(ledger, owner, handlers, verifiers, *, lease=60, clock=None):
    """Claim only tasks with both a trusted handler and independent verifier."""
    if type(handlers) is not dict or type(verifiers) is not dict:
        raise ValueError("trusted dictionaries required")
    handlers = MappingProxyType(dict(handlers))
    verifiers = MappingProxyType(dict(verifiers))
    if any(type(k) is not str or not callable(v) for m in (handlers,verifiers) for k,v in m.items()):
        raise ValueError("invalid binding")
    allowed = sorted(handlers.keys() & verifiers.keys())
    def now():
        return None if clock is None else clock()
    claim = ledger.claim(owner, seconds=lease, now=now(), allowed=allowed)
    if claim is None:
        return {"status":"IDLE"}
    task, token = claim
    try:
        result = handlers[task]()
        if type(result) is not bytes or not 1 <= len(result) <= 1024*1024:
            raise ValueError("invalid output")
        if verifiers[task](result) is not True:
            raise ValueError("verification failed")
        evidence = json.dumps({"schema":1,"sha256":hashlib.sha256(result).hexdigest(),
                               "bytes":len(result),"verification":"PASS"},sort_keys=True)
    except Exception:
        try:
            ledger.finish(task, token, "HANDLER_OR_VERIFIER_FAILED", False, now=now())
        except ValueError:
            return {"status":"LEASE_LOST","task":task}
        return {"status":"FAILED","task":task}
    try:
        ledger.finish(task, token, evidence, True, now=now())
    except ValueError:
        return {"status":"LEASE_LOST","task":task}
    return {"status":"PASS","task":task,"evidence":json.loads(evidence)}
