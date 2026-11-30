"""Compaction checkpoint core (spec 026): switch, git helpers, checkpoint file model
and outcome log.

Every public function is exception-safe: on any fault it returns a sentinel
(False, None) instead of raising, so the hooks built on it fail open. Nothing
runs at import time; every git call has a 5 s timeout. Stdlib only, Python 3.8+.

Known debt: this module carries a second minimal ``[tcs]`` reader for
``startup.toml`` next to the string reader in
``skills/prompt-author/scripts/prompt_eval.py``. That one raises on bad input and
reads strings only; this one reads bare booleans and never raises (SDD ADR-2).
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from datetime import datetime, timezone
from typing import Dict, List, NamedTuple, Optional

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


# --- checkpoint file model (ADR-3, ADR-5, ADR-6, ADR-9) ---------------------

BODY_CAP_CHARS = 9000
SECTION_HEADING = '## Session checkpoint'
HOOK_HEADING = '# Session Checkpoint (automatic)'
FALLBACK_NOTE = '_Checkpoint section missing; full compaction summary follows._'
TRUNCATED_NOTE = '_Truncated to fit the restore limit._'
CREATED_FORMAT = '%Y-%m-%dT%H:%M:%SZ'
ASIDE_TIMESTAMP_FORMAT = '%Y%m%d-%H%M%S'
ASIDE_KINDS = ('consumed', 'expired')

INSTRUCTIONS = (
    'In addition to any other instructions for this summary, end it with a '
    'section headed exactly `## Session checkpoint` containing these bullets:\n'
    '- Branch: the git branch being worked on\n'
    '- Spec: the spec id and the phase in flight\n'
    '- Open todos: the open todos verbatim, not the done ones\n'
    '- Decisions: each decision taken, with its reason\n'
    '- Active files: the files being worked on\n'
    '- Next step: the single next action\n'
    "If an item has no content, write that item with 'none' rather than "
    'leaving it out.\n'
)


class Checkpoint(NamedTuple):
    meta: Dict[str, str]
    body: str


def _parse(text: str) -> Checkpoint:
    if not text.startswith('---\n'):
        return Checkpoint({}, text)
    lines = text.split('\n')
    for index in range(1, len(lines)):
        if lines[index].rstrip() == '---':
            meta = {}
            for line in lines[1:index]:
                if ':' not in line:
                    continue
                key, _, value = line.partition(':')
                meta[key.strip()] = value.strip()
            return Checkpoint(meta, '\n'.join(lines[index + 1:]))
    return Checkpoint({}, text)


def read_checkpoint(path: Optional[str]) -> Optional[Checkpoint]:
    """Frontmatter and body of the file at ``path``; ``None`` if missing or unreadable.

    A file without a leading ``---`` frontmatter block yields empty meta and the
    whole file as body.
    """
    try:
        with open(path, encoding='utf-8') as handle:
            return _parse(handle.read())
    except Exception:
        return None


def writer_of(cp: Optional[Checkpoint]) -> str:
    """``'hook'`` only for ``writer: hook``; anything else (absent included) is ``'skill'``."""
    try:
        return 'hook' if cp.meta.get('writer') == 'hook' else 'skill'
    except Exception:
        return 'skill'


def age_seconds(cp: Optional[Checkpoint], now: datetime) -> Optional[float]:
    """Seconds since the frontmatter ``created``; ``None`` if missing or unparseable.

    ``fromisoformat`` rejects a trailing ``Z`` before Python 3.11, so it is
    replaced with ``+00:00`` first; a naive timestamp counts as UTC.
    """
    try:
        created = cp.meta.get('created', '').strip()
        if created.endswith('Z'):
            created = created[:-1] + '+00:00'
        stamp = datetime.fromisoformat(created)
        if stamp.tzinfo is None:
            stamp = stamp.replace(tzinfo=timezone.utc)
        return (now - stamp).total_seconds()
    except Exception:
        return None


def extract_section(summary: Optional[str]) -> Optional[str]:
    """Text from the last ``## Session checkpoint`` heading line to the end,
    cut before a following ``</summary>``; ``None`` if there is no heading."""
    try:
        lines = summary.split('\n')
        starts = [i for i, line in enumerate(lines) if line.rstrip() == SECTION_HEADING]
        if not starts:
            return None
        section = '\n'.join(lines[starts[-1]:])
        closing = section.find('</summary>')
        if closing >= 0:
            section = section[:closing]
        return section.rstrip()
    except Exception:
        return None


def _flag(value) -> str:
    return 'true' if value else 'false'


def render(meta: Dict, body: str) -> str:
    """The hook checkpoint file: frontmatter, heading, optional fallback note,
    body capped at ``BODY_CAP_CHARS`` (only the body counts) and a truncation note."""
    try:
        body = body or ''
        truncated = len(body) > BODY_CAP_CHARS
        section_found = bool(meta.get('section_found'))
        branch = meta.get('branch')
        lines = [
            '---',
            'created: ' + datetime.now(timezone.utc).strftime(CREATED_FORMAT),
            'branch: ' + (branch or ''),
            'writer: ' + str(meta.get('writer') or 'hook'),
            'trigger: ' + str(meta.get('trigger') or ''),
            'section_found: ' + _flag(section_found),
            'truncated: ' + _flag(truncated),
            '---',
            '',
            HOOK_HEADING,
            '',
        ]
        if not section_found:
            lines += [FALLBACK_NOTE, '']
        lines.append(body[:BODY_CAP_CHARS])
        if truncated:
            lines += ['', TRUNCATED_NOTE]
        return '\n'.join(lines) + '\n'
    except Exception:
        return ''


def write_atomic(root: str, text: str) -> bool:
    """Write ``text`` to ``checkpoint_path(root)`` through a temp file in
    ``.claude/`` and ``os.replace``; on any fault remove the temp file and
    return False, leaving a previous checkpoint untouched."""
    temp = None
    try:
        directory = os.path.join(root, '.claude')
        os.makedirs(directory, exist_ok=True)
        temp = os.path.join(directory, '.session-checkpoint.tmp-{}'.format(os.getpid()))
        with open(temp, 'w', encoding='utf-8') as handle:
            handle.write(text)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temp, checkpoint_path(root))
        return True
    except Exception:
        try:
            if temp and os.path.lexists(temp):
                os.remove(temp)
        except Exception:
            pass
        return False


def rename_aside(path: Optional[str], kind: str) -> None:
    """Rename ``path`` to ``.session-checkpoint.<kind>-<local timestamp>.md`` in
    its directory; ``kind`` is ``consumed`` or ``expired``. Errors are swallowed."""
    try:
        if kind not in ASIDE_KINDS:
            return
        stamp = datetime.now().strftime(ASIDE_TIMESTAMP_FORMAT)
        target = os.path.join(
            os.path.dirname(path), '.session-checkpoint.{}-{}.md'.format(kind, stamp)
        )
        os.rename(path, target)
    except Exception:
        pass


# --- outcome log (ADR-8) ----------------------------------------------------

LOG_FILENAME = 'compaction-checkpoint.jsonl'
LOG_KEYS = (
    'event', 'repo', 'outcome', 'trigger', 'source', 'writer', 'age_seconds', 'truncated',
)
_LOG_VALUE_TYPES = (str, int, float, bool, type(None))
STDERR_PREFIX = '[tcs-helper] compaction-checkpoint: '


def _allowed_fields(event) -> Dict:
    try:
        return {
            key: event[key] for key in LOG_KEYS
            if key in event and isinstance(event[key], _LOG_VALUE_TYPES)
        }
    except Exception:
        return {}


def log_outcome(event: Dict, note: Optional[str] = None) -> None:
    """Append one JSON line (``ts`` plus allow-listed keys only, so no
    conversation text) to ``$CLAUDE_PLUGIN_DATA/compaction-checkpoint.jsonl``
    and write one stderr line, which carries ``note`` when given.

    The file write is skipped when the variable is unset or empty; the stderr
    line is written regardless. Every fault is swallowed.
    """
    fields = _allowed_fields(event)
    try:
        directory = os.environ.get('CLAUDE_PLUGIN_DATA', '')
        if directory:
            record = {'ts': datetime.now(timezone.utc).strftime(CREATED_FORMAT)}
            record.update(fields)
            os.makedirs(directory, exist_ok=True)
            with open(os.path.join(directory, LOG_FILENAME), 'a', encoding='utf-8') as handle:
                handle.write(json.dumps(record, ensure_ascii=False) + '\n')
    except Exception:
        pass
    try:
        line = STDERR_PREFIX + '{} {}'.format(fields.get('event', ''), fields.get('outcome', ''))
        if note:
            line += ': ' + str(note)
        sys.stderr.write(line.replace('\n', ' ') + '\n')
        sys.stderr.flush()
    except Exception:
        pass
