"""Validate explicit synthetic or authorized source references; no retrieval."""
import re

def validate_claim(claim):
    if type(claim) is not dict or set(claim)!={"kind","text","sources"}:
        raise ValueError("invalid claim")
    if claim["kind"] not in ("fact","inference"):
        raise ValueError("invalid kind")
    if type(claim["text"]) is not str or not 1<=len(claim["text"])<=4096 or not claim["text"].strip():
        raise ValueError("invalid text")
    sources=claim["sources"]
    if type(sources) is not list or not 1<=len(sources)<=32:
        raise ValueError("sources required")
    seen=set()
    for s in sources:
        if type(s) is not dict or set(s)!={"source_id","sha256","start","end"}:
            raise ValueError("invalid source")
        if type(s["source_id"]) is not str or not re.fullmatch(r"[A-Za-z0-9_.-]{1,128}",s["source_id"]):
            raise ValueError("invalid source id")
        if type(s["sha256"]) is not str or not re.fullmatch(r"[a-f0-9]{64}",s["sha256"]):
            raise ValueError("invalid digest")
        if type(s["start"]) is not int or type(s["end"]) is not int or not 0<=s["start"]<s["end"]<=10**9:
            raise ValueError("invalid span")
        key=(s["source_id"],s["sha256"],s["start"],s["end"])
        if key in seen: raise ValueError("duplicate source")
        seen.add(key)
    return {"kind":claim["kind"],"source_count":len(seen),"verification":"STRUCTURE_ONLY"}
