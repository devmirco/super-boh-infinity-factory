"""Portable metadata-only prefilter, not a file opener or content scanner."""
import re
from dataclasses import dataclass

_SEGMENT = re.compile(r"[a-z0-9][a-z0-9._-]{0,127}", re.ASCII)
_DEVICES = {"con", "prn", "aux", "nul", *(f"com{i}" for i in range(10)), *(f"lpt{i}" for i in range(10))}
_SENSITIVE = {"secret", "secrets", "credential", "credentials", "password", "passwords", "passwd", "token", "tokens", "wallet", "wallets", "keystore", "private", "key", "keys", "apikey", "env", "ssh"}
_SUFFIXES = {".pem", ".key", ".pfx", ".p12", ".jks", ".kdbx", ".ppk", ".sqlite", ".db"}

@dataclass(frozen=True)
class Decision:
    eligible: bool
    code: str

def _reason(path):
    if type(path) is not str or not 1 <= len(path) <= 512:
        return "INVALID_PATH"
    parts = path.split("/")
    if len(parts) > 16:
        return "INVALID_PATH"
    for part in parts:
        if not _SEGMENT.fullmatch(part) or part.endswith(".") or ".." in part:
            return "INVALID_PATH"
        if part.split(".")[0] in _DEVICES:
            return "INVALID_PATH"
        if set(re.split(r"[._-]+", part)) & _SENSITIVE:
            return "SENSITIVE_NAME"
        if any(part.endswith(suffix) for suffix in _SUFFIXES):
            return "SENSITIVE_NAME"
    return None

class PathGuard:
    """Only trusted exact relative names may become eligible for further checks.

    Lowercase ASCII slash-separated paths only; no normalization of user input.
    Eligibility does not establish identity, authorization, safe filesystem
    resolution, absence of credentials, or permission to upload.
    """
    def __init__(self, approved=()):
        if type(approved) not in (tuple, list, frozenset):
            raise ValueError("INVALID_APPROVALS")
        if len(approved) > 4096 or any(_reason(p) for p in approved):
            raise ValueError("INVALID_APPROVALS")
        self._approved = frozenset(approved)

    def evaluate(self, path):
        reason = _reason(path)
        if reason:
            return Decision(False, reason)
        if path not in self._approved:
            return Decision(False, "NOT_APPROVED")
        return Decision(True, "METADATA_ELIGIBLE")
