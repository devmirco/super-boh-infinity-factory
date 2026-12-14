"""Pure citation validator for an already authorized, trusted source registry."""
from dataclasses import dataclass
from hashlib import sha256
from hmac import compare_digest
import re

MAX_ORIGINAL = 16 * 1024 * 1024
MAX_TEXT = 256 * 1024
ID = re.compile(r'[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}\Z')
HEX = re.compile(r'[a-f0-9]{64}\Z')

@dataclass(frozen=True)
class SourceBinding:
    project: str
    source: str
    revision: str
    original_hash: str
    text_hash: str

@dataclass(frozen=True)
class Span:
    binding: SourceBinding
    start: int
    end: int
    quote: str

def verify_span(span: Span, trusted: SourceBinding, original: bytes, text: bytes, *, authorized_project: str, current_revision: str) -> bool:
    """Fail closed; caller authenticates and reauthorizes source on every request.

    Offsets are Unicode code points, not byte offsets. Hashes bind supplied
    bytes to a trusted record, not proof of correct extraction or authorship.
    No file/path/network access, no implicit authorization, no normalization.
    """
    if type(span) is not Span or type(trusted) is not SourceBinding or type(span.binding) is not SourceBinding:
        return False
    if not all(isinstance(s, str) and ID.fullmatch(s) for s in (trusted.project, trusted.source, trusted.revision, authorized_project, current_revision)):
        return False
    if span.binding != trusted or trusted.project != authorized_project or trusted.revision != current_revision:
        return False
    if not all(isinstance(s, str) and HEX.fullmatch(s) for s in (trusted.original_hash, trusted.text_hash)):
        return False
    if type(original) is not bytes or not 0 < len(original) <= MAX_ORIGINAL or type(text) is not bytes or not 0 < len(text) <= MAX_TEXT:
        return False
    if not compare_digest(sha256(original).hexdigest(), trusted.original_hash) or not compare_digest(sha256(text).hexdigest(), trusted.text_hash):
        return False
    try:
        decoded = text.decode('utf-8', 'strict')
    except UnicodeDecodeError:
        return False
    if '\x00' in decoded or type(span.start) is not int or type(span.end) is not int or not 0 <= span.start < span.end <= len(decoded):
        return False
    return isinstance(span.quote, str) and bool(span.quote.strip()) and decoded[span.start:span.end] == span.quote
