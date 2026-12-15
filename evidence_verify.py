"""Verify dispatcher evidence against independently supplied artifact bytes."""
import hashlib
import hmac
import re

def verify_evidence(record, artifact):
    if type(record) is not dict or set(record)!={"schema","sha256","bytes","verification"}:
        return False
    if type(record["schema"]) is not int or record["schema"]!=1 or record["verification"]!="PASS":
        return False
    if type(artifact) is not bytes or not 1<=len(artifact)<=1024*1024:
        return False
    if type(record["bytes"]) is not int or record["bytes"]!=len(artifact):
        return False
    digest=record["sha256"]
    if type(digest) is not str or not re.fullmatch(r"[a-f0-9]{64}",digest):
        return False
    return hmac.compare_digest(digest,hashlib.sha256(artifact).hexdigest())
