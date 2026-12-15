"""Bounded episodic memory. Caller supplies trusted identity and live source lookup."""
from dataclasses import dataclass
import re
from provenance import Span, SourceBinding, verify_span

_ID = re.compile(r'[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}\Z')


def _id(value):
    if type(value) is not str or not _ID.fullmatch(value):
        raise ValueError('invalid identifier')
    return value


@dataclass(frozen=True)
class Episode:
    project: str
    owner: str
    event_id: str
    evidence: Span
    inference: str = ''


class EpisodeMemory:
    """In-memory append-only candidate; not an authentication or persistence layer.

    Resolver(source_id) returns (trusted binding, original bytes, extracted bytes)
    for the currently authorized revision, or None. Resolve afresh per operation.
    Exact evidence is a quotation, not a certified fact. Inference is separate.
    """
    def __init__(self, project, owner, *, capacity=256):
        self._scope = (_id(project), _id(owner))
        if type(capacity) is not int or not 1 <= capacity <= 1024:
            raise ValueError('invalid capacity')
        self._capacity = capacity
        self._events = {}

    def _authorize(self, project, owner):
        if (_id(project), _id(owner)) != self._scope:
            raise PermissionError('scope mismatch')

    def _verified(self, event, resolver):
        s = event.evidence
        if type(s) is not Span or type(s.binding) is not SourceBinding:
            return False
        if s.binding.project != event.project or type(s.quote) is not str or len(s.quote) > 512:
            return False
        current = resolver(_id(s.binding.source))
        if type(current) is not tuple or len(current) != 3:
            return False
        trusted, original, text = current
        if type(trusted) is not SourceBinding:
            return False
        return verify_span(s, trusted, original, text,
                           authorized_project=event.project,
                           current_revision=trusted.revision)

    def append(self, project, owner, event, resolver):
        self._authorize(project, owner)
        if type(event) is not Episode or (event.project, event.owner) != self._scope:
            raise PermissionError('event scope mismatch')
        _id(event.event_id)
        if (type(event.inference) is not str or len(event.inference) > 2048
                or any(ord(c) < 32 and c not in '\n\t' or 0xD800 <= ord(c) <= 0xDFFF for c in event.inference)):
            raise ValueError('invalid inference')
        if not self._verified(event, resolver):
            raise ValueError('evidence unavailable or invalid')
        previous = self._events.get(event.event_id)
        if previous is not None:
            if previous != event:
                raise ValueError('immutable event conflict')
            return False
        if len(self._events) >= self._capacity:
            raise ValueError('memory capacity exceeded')
        self._events[event.event_id] = event
        return True

    def recall(self, project, owner, resolver, *, limit=20):
        self._authorize(project, owner)
        if type(limit) is not int or not 1 <= limit <= 100:
            raise ValueError('invalid limit')
        result = []
        for event in reversed(tuple(self._events.values())):
            if self._verified(event, resolver):
                result.append(event)
                if len(result) == limit:
                    break
        return tuple(result)
