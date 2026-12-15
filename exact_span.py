"""Bounded literal Unicode evidence selector; never treats FTS snippets as quotes."""
import re


def exact_window(text: str, query: str, width: int = 160):
    """Return (start, end, quote) in code points, or None if no literal anchor.

    A lexical anchor is not proof of relevance or extraction fidelity. Matching
    uses Unicode case-insensitive literal tokens, not FTS accent folding.
    """
    if type(text) is not str or len(text) > 262144 or '\x00' in text:
        raise ValueError('invalid text')
    if type(query) is not str or len(query) > 256 or type(width) is not int or not 64 <= width <= 512:
        raise ValueError('invalid bounds')
    words = re.findall(r'[^\W_]+', query)
    if len(words) > 16 or any(len(w) > 64 for w in words):
        raise ValueError('invalid tokens')
    if not words:
        return None
    pattern = r'(?<![^\W_])(?:' + '|'.join(re.escape(w) for w in words) + r')(?![^\W_])'
    hit = re.search(pattern, text, re.IGNORECASE)
    if hit is None:
        return None
    start = max(0, min(hit.start() - (width - len(hit.group())) // 2, len(text)-width))
    end = min(len(text), start+width)
    return start, end, text[start:end]
