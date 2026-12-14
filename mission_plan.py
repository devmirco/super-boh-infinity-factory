"""Pure deterministic mission drafts; never execute or authorize external actions."""
import hashlib
import json
import re

_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,79}\Z")
_STEPS = {
    "document": ("draft", "review", "package"),
    "software": ("design", "implement", "test", "package"),
    "pwa": ("design", "implement", "test", "package"),
}

def _identifier(value):
    if type(value) is not str or not _ID.fullmatch(value):
        raise ValueError("invalid scope identifier")
    return value

def _digest(value):
    raw = json.dumps(value, sort_keys=True, ensure_ascii=True,
                     separators=(",", ":"), allow_nan=False).encode("ascii")
    return hashlib.sha256(raw).hexdigest()

def draft_mission(*, project, owner, request_id, goal, kind):
    """Caller must authenticate owner and authorize project first.
    Goal is opaque data, never a command. All tasks require explicit approval.
    Repeated identical inputs produce identical IDs; request_id separates reruns.
    No database, transport, LLM invocation, or side effects.
    """
    for value in (project, owner, request_id):
        _identifier(value)
    if type(kind) is not str or kind not in _STEPS:
        raise ValueError("unsupported kind")
    if type(goal) is not str or not 1 <= len(goal) <= 4096 or not goal.strip():
        raise ValueError("invalid goal")
    if any(ord(c) < 32 and c not in "\n\t" or 0xD800 <= ord(c) <= 0xDFFF for c in goal):
        raise ValueError("invalid goal character")
    if len(goal.encode("utf-8")) > 8192:
        raise ValueError("goal byte budget")
    scope = {"schema": 1, "project": project, "owner": owner,
             "request_id": request_id, "goal": goal, "kind": kind}
    mission_id = "m-" + _digest(scope)
    tasks = []
    for step in _STEPS[kind]:
        task_id = "t-" + _digest({"mission": mission_id, "step": step})
        tasks.append({"id": task_id, "mission_id": mission_id, "step": step,
                      "depends_on": [tasks[-1]["id"]] if tasks else [],
                      "state": "PROPOSED", "requires_approval": True,
                      "external_actions_allowed": False})
    return {**scope, "id": mission_id, "state": "DRAFT",
            "tasks": tasks, "external_actions_allowed": False}
