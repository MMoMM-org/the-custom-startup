"""Shared ``[tcs]`` reader for ``startup.toml`` (spec 027 ADR-8).

The repo ``.claude/startup.toml`` is read first, then ``~/.claude/startup.toml``.
A missing file, or a file without the key, falls through to the next one; the
first file that holds the key decides, so a bad repo value never falls back to
the global one. A file that exists but cannot be read or decoded decides too:
it yields ``None``.

Every public function is exception-safe and returns ``None`` on any fault, so
callers fail open. Nothing runs at import time. Stdlib only, Python 3.8+.

Known debt: ``skills/prompt-author/scripts/prompt_eval.py`` still carries its
own ``[tcs]`` reader, which raises on bad input and reads strings only. This
module is the one reader for tcs-helper scripts.
"""
from __future__ import annotations

import os
import re
from typing import Optional

SECTION = 'tcs'
CONFIG_NAME = 'startup.toml'
_ABSENT = object()
_FAULT = object()
_DIGITS = re.compile(r'[0-9]+')


def _strip_comment(line: str) -> str:
    return line.split('#', 1)[0].strip()


def _config_files(root: Optional[str]):
    files = []
    if root:
        files.append(os.path.join(root, '.claude', CONFIG_NAME))
    files.append(os.path.join(os.path.expanduser('~'), '.claude', CONFIG_NAME))
    return files


def _read_key(path: str, key: str):
    """The raw value of ``key`` in the ``[tcs]`` section, ``_ABSENT`` if the key
    is missing, ``_FAULT`` if the file cannot be read or decoded."""
    try:
        with open(path, encoding='utf-8') as handle:
            lines = handle.read().splitlines()
    except Exception:
        return _FAULT
    section = None
    for raw in lines:
        line = _strip_comment(raw)
        if not line:
            continue
        if line.startswith('['):
            section = line.strip('[]').strip() if not line.startswith('[[') else None
            continue
        if section != SECTION or '=' not in line:
            continue
        name, value = line.split('=', 1)
        if name.strip() == key:
            return value.strip()
    return _ABSENT


def read_tcs_value(root: Optional[str], key: str) -> Optional[str]:
    """Raw string value of ``[tcs] key``: repo file first, then global; ``None``
    if no file holds the key or the deciding file cannot be read."""
    try:
        for path in _config_files(root):
            if not os.path.lexists(path):
                continue
            value = _read_key(path, key)
            if value is _ABSENT:
                continue
            if value is _FAULT:
                return None
            return value
        return None
    except Exception:
        return None


def read_tcs_bool(root: Optional[str], key: str) -> Optional[bool]:
    """``True``/``False`` for a bare ``true``/``false``; ``None`` otherwise."""
    value = read_tcs_value(root, key)
    if value == 'true':
        return True
    if value == 'false':
        return False
    return None


def read_tcs_int(root: Optional[str], key: str, lo: int, hi: int) -> Optional[int]:
    """A bare decimal integer within ``lo..hi`` inclusive; ``None`` otherwise."""
    try:
        value = read_tcs_value(root, key)
        if value is None or not _DIGITS.fullmatch(value):
            return None
        number = int(value)
        return number if lo <= number <= hi else None
    except Exception:
        return None
