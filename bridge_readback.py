"""Correlate a trusted ping/status request with a Bridge3 result.
Correlation is not authentication or proof of production execution.
"""
import hashlib
import hmac

def correlate(request, result):
    if type(request) is not dict or type(result) is not dict:
        return False
    task,nonce,kind=(request.get(k) for k in ("task_id","nonce","kind"))
    if not all(type(x) is str and 1<=len(x)<=256 for x in (task,nonce,kind)):
        return False
    if kind not in ("ping","status") or result.get("result")!="PASS":
        return False
    if result.get("task_id")!=task or result.get("kind")!=kind:
        return False
    digest=result.get("nonce_sha256")
    if type(digest) is not str or len(digest)!=64 or not digest.isascii():
        return False
    return hmac.compare_digest(digest,hashlib.sha256(nonce.encode("utf-8")).hexdigest())
