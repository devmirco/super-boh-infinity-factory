"""Validate and atomically import a trusted task registry into the local ledger.
Registry data never grants permission to run a handler.
"""
import re

def import_registry(ledger, rows):
    if type(rows) is not list or not 1 <= len(rows) <= 1000:
        raise ValueError("invalid registry size")
    graph = {}
    for row in rows:
        if type(row) is not dict:
            raise ValueError("invalid row")
        task, deps = row.get("id"), row.get("depends")
        if type(task) is not str or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,79}",task) or task in graph:
            raise ValueError("invalid or duplicate ID")
        if type(deps) is not list or any(type(d) is not str for d in deps) or len(set(deps)) != len(deps):
            raise ValueError("invalid dependencies")
        graph[task] = tuple(deps)
    if any(d not in graph or d == t for t,ds in graph.items() for d in ds):
        raise ValueError("unknown or self dependency")
    pending = dict(graph)
    order = []
    done = set()
    while pending:
        ready = sorted(t for t,ds in pending.items() if set(ds) <= done)
        if not ready:
            raise ValueError("dependency cycle")
        for t in ready:
            order.append(t)
            done.add(t)
            del pending[t]
    with ledger.transaction():
        existing = {t for t, in ledger.db.execute("SELECT id FROM task")}
        for t in order:
            if t in existing:
                current = {d for d, in ledger.db.execute("SELECT prerequisite FROM dependency WHERE task=?", (t,))}
                if current != set(graph[t]):
                    raise ValueError("existing dependency mismatch")
            else:
                ledger.db.execute("INSERT INTO task(id,priority) VALUES(?,0)", (t,))
                ledger.db.executemany("INSERT INTO dependency VALUES(?,?)",[(t,d) for d in graph[t]])
    return {"imported":len(graph.keys()-existing),"preserved":len(graph.keys() & existing)}
