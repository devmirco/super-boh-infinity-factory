"""Portable validation of a synthetic or authorized artifact file inventory."""
import re

_RESERVED = {'CON', 'PRN', 'AUX', 'NUL'} | {f'{p}{i}' for p in ('COM','LPT') for i in range(1,10)}

def validate_inventory(rows, *, max_files=128, max_bytes=32*1024*1024):
    if not isinstance(rows, list) or not 1 <= len(rows) <= max_files:
        raise ValueError('file count')
    names = set()
    total = 0
    for row in rows:
        if not isinstance(row, dict) or set(row) != {'path','sha256','bytes'}:
            raise ValueError('invalid entry')
        path, digest, size = row['path'], row['sha256'], row['bytes']
        if not isinstance(path, str) or not re.fullmatch(r'[A-Za-z0-9._/-]{1,240}', path):
            raise ValueError('invalid path')
        parts = path.split('/')
        if any(not p or p.startswith('.') or p.endswith('.') or p.split('.')[0].upper() in _RESERVED for p in parts):
            raise ValueError('nonportable path')
        if path.casefold() == 'delivery-manifest.json':
            raise ValueError('reserved manifest')
        if not isinstance(digest, str) or not re.fullmatch(r'[0-9a-f]{64}', digest):
            raise ValueError('invalid digest')
        if type(size) is not int or size < 0:
            raise ValueError('invalid size')
        folded = path.casefold()
        if folded in names:
            raise ValueError('duplicate path')
        names.add(folded)
        total += size
        if total > max_bytes:
            raise ValueError('byte budget')
    for name in names:
        parts = name.split('/')
        if any('/'.join(parts[:i]) in names for i in range(1,len(parts))):
            raise ValueError('file-directory collision')
    return total
