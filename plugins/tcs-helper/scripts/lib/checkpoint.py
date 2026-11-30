"""Compaction checkpoint core (spec 026): switch, root resolution and git helpers.

Every public function is exception-safe: on any fault it returns a sentinel
(False, None) instead of raising, so the hooks built on it fail open. Nothing
runs at import time; every git call has a 5 s timeout. Stdlib only, Python 3.8+.

Known debt: this module carries a second minimal ``[tcs]`` reader for
``startup.toml`` next to the string reader in
``skills/prompt-author/scripts/prompt_eval.py``. That one raises on bad input and
reads strings only; this one reads bare booleans and never raises (SDD ADR-2).
"""
from __future__ import annotations

import os
import subprocess
from typing import List, Optional

GIT_TIMEOUT_SECONDS = 5
SWITCH_SECTION = 'tcs'
SWITCH_KEY = 'compaction_checkpoint'
_ABSENT = object()


# --- switch (ADR-2) ---------------------------------------------------------

def _strip_comment(line: str) -> str:
    return line.split('#', 1)[0].strip()


def _read_switch(path: str):
    """``True``/``False`` for a bare boolean, ``_ABSENT`` if the key is missing,
    ``None`` for any read, decode or value fault."""
    try:
        with open(path, encoding='utf-8') as handle:
            lines = handle.read().splitlines()
    except Exception:
        return None
    section = None
    for raw in lines:
        line = _strip_comment(raw)
        if not line:
            continue
        if line.startswith('['):
            section = line.strip('[]').strip() if not line.startswith('[[') else None
            continue
        if section != SWITCH_SECTION or '=' not in line:
            continue
        key, value = line.split('=', 1)
        if key.strip() != SWITCH_KEY:
            continue
        value = value.strip()
        if value == 'true':
            return True
        if value == 'false':
            return False
        return None
    return _ABSENT


def enabled(root: Optional[str]) -> bool:
    """The opt-in switch: repo ``.claude/startup.toml`` overrides the global one.

    A missing file or key falls through to the next file; any read fault or a
    value other than bare ``true``/``false`` means off.
    """
    try:
        files = []
        if root:
            files.append(os.path.join(root, '.claude', 'startup.toml'))
        files.append(os.path.join(os.path.expanduser('~'), '.claude', 'startup.toml'))
        for path in files:
            if not os.path.lexists(path):
                continue
            value = _read_switch(path)
            if value is _ABSENT:
                continue
            return value is True
        return False
    except Exception:
        return False


# --- git helpers (ADR-4, ADR-7) ---------------------------------------------

def _git(cwd: str, args: List[str]) -> Optional[subprocess.CompletedProcess]:
    """Run ``git -C cwd <args>``; ``None`` if git cannot be run at all."""
    try:
        return subprocess.run(
            ['git', '-C', cwd] + args,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            stdin=subprocess.DEVNULL,
            timeout=GIT_TIMEOUT_SECONDS,
            universal_newlines=True,
            errors='surrogateescape',
        )
    except Exception:
        return None


def _toplevel(cwd: Optional[str]) -> Optional[str]:
    if not cwd or not os.path.isdir(cwd):
        return None
    result = _git(cwd, ['rev-parse', '--show-toplevel'])
    if result is None or result.returncode != 0:
        return None
    top = result.stdout.strip()
    return top or None


def repo_root(cwd: Optional[str]) -> Optional[str]:
    """Git top-level of ``cwd``; ``cwd`` itself if git fails; ``None`` if ``cwd`` is missing."""
    try:
        top = _toplevel(cwd)
        if top:
            return top
        if cwd and os.path.isdir(cwd):
            return cwd
        return None
    except Exception:
        return None


def in_git_repo(cwd: Optional[str]) -> bool:
    """True only if ``git rev-parse --show-toplevel`` succeeds for ``cwd``."""
    try:
        return _toplevel(cwd) is not None
    except Exception:
        return False


def checkpoint_path(root: str) -> str:
    """``<root>/.claude/.session-checkpoint.md``."""
    return os.path.join(root, '.claude', '.session-checkpoint.md')


def current_branch(root: Optional[str]) -> Optional[str]:
    """Branch name of ``root``; ``None`` on detached HEAD or any git error."""
    try:
        if not root or not os.path.isdir(root):
            return None
        result = _git(root, ['rev-parse', '--abbrev-ref', 'HEAD'])
        if result is None or result.returncode != 0:
            return None
        branch = result.stdout.strip()
        if not branch or branch == 'HEAD':
            return None
        return branch
    except Exception:
        return None


def is_ignored(root: Optional[str], path: Optional[str]) -> bool:
    """True only if ``git check-ignore -q <path>`` exits 0; any error means False."""
    try:
        if not root or not path or not os.path.isdir(root):
            return False
        result = _git(root, ['check-ignore', '-q', path])
        return result is not None and result.returncode == 0
    except Exception:
        return False
