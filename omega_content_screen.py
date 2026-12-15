"""Bounded text pre-screen; not an authorization or complete DLP check."""
import re
from dataclasses import dataclass

MAX_BYTES = 256 * 1024
_PATTERNS = (
    ("PRIVATE_KEY_MARKER", re.compile(r"-----BEGIN[ \t]+(?:[A-Z0-9]+[ \t]+)*PRIVATE[ \t]+KEY-----", re.I)),
    ("SECRET_ASSIGNMENT", re.compile(r"""(?<![A-Za-z0-9_-])["']?(?:[A-Za-z0-9_-]{0,64}[_-])?(?:api[_-]?key|client[_-]?secret|access[_-]?token|refresh[_-]?token|password|passwd|secret|private[_-]?key|auth[_-]?token|authorization)["']?[ \t]*[:=][ \t]*[^\s,;}\]]+""", re.I)),
    ("BEARER_MARKER", re.compile(r"\b(?:bearer|basic)[ \t]+[A-Za-z0-9+/_.=~-]{8,}", re.I)),
    ("URL_USERINFO", re.compile(r"\b[a-z][a-z0-9+.-]{0,15}://[^\s/@:]{1,128}:[^\s/@]{1,512}@", re.I)),
)

@dataclass(frozen=True)
class Screen:
    status: str
    reason_codes: tuple[str, ...]

def screen(payload: bytes) -> Screen:
    """Return fixed codes only. No raw text, paths, digests or matched values."""
    if type(payload) is not bytes:
        return Screen("REJECT", ("INVALID_INPUT",))
    if not payload or len(payload) > MAX_BYTES:
        return Screen("REJECT", ("SIZE_OUT_OF_POLICY",))
    try:
        text = payload.decode("utf-8", errors="strict")
    except UnicodeDecodeError:
        return Screen("REJECT", ("UNSUPPORTED_ENCODING",))
    if any((ord(c) < 32 and c not in "\t\r\n") or 127 <= ord(c) <= 159 for c in text):
        return Screen("REJECT", ("UNSUPPORTED_CONTROL",))
    codes = tuple(name for name, pattern in _PATTERNS if pattern.search(text))
    if codes:
        return Screen("REJECT", codes)
    return Screen("NO_KNOWN_PATTERN", ())
