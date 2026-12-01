#!/usr/bin/env python3
"""SessionStart hook — Checkpoint Restore (context-bridge and spec 026).

Reads `.claude/.session-checkpoint.md` at the git root of the session and
decides by writer and source what to do with it (SDD "Restore decision
matrix"):

- skill checkpoint (no `writer: hook`): restored on `clear` and `compact`,
  left untouched on `startup`.
- hook checkpoint (`writer: hook`): left in place on `compact` (the summary
  already holds it); restored on `clear` and `startup` when at most three days
  old, otherwise renamed `.expired-<ts>` without output.
- `resume` and `fork`: nothing.

A restored file is printed to stdout after a preamble (Claude Code injects it
as additional context) and renamed `.consumed-<ts>`. Every decision except
"no file" is logged as one outcome event. Restoring is not gated by the
compaction-checkpoint switch. The hook always exits 0.

Companion skill: tcs-helper:context-bridge (writes skill checkpoints);
companion hook: post_compact_checkpoint.py (writes hook checkpoints).
"""
import json
import os
import sys
from datetime import datetime, timezone

KNOWN_SOURCES = ('startup', 'resume', 'clear', 'compact', 'fork')
MAX_AGE_SECONDS = 3 * 24 * 3600

SKILL_PREAMBLE = (
    '**Restored from context-bridge checkpoint** (written before /{source}). '
    'Use this to pick up where the previous session left off when the user '
    'sends their next prompt; do not act on it unprompted.'
)
HOOK_PREAMBLE = (
    '**Restored from an automatic compaction checkpoint** (written {created}, '
    'after a {trigger} compaction). It records where the previous session '
    "stood; use it when the user's next prompt needs it."
)


def _import_checkpoint():
    """Import ``lib.checkpoint`` from this script's directory; raises on failure."""
    scripts_dir = os.path.dirname(os.path.abspath(__file__))
    if scripts_dir not in sys.path:
        sys.path.insert(0, scripts_dir)
    from lib import checkpoint
    return checkpoint


def decide(source, cp, now):
    """Pure restore decision for ``source`` and checkpoint ``cp`` at ``now``."""
    if cp is None:
        return 'none'
    checkpoint = _import_checkpoint()
    writer = checkpoint.writer_of(cp)
    if source in ('resume', 'fork'):
        return 'skipped-source'
    if writer == 'skill':
        return 'restored' if source in ('clear', 'compact') else 'skipped-source'
    if source == 'compact':
        return 'skipped-after-compaction'
    if source in ('clear', 'startup'):
        age = checkpoint.age_seconds(cp, now)
        if age is None or age > MAX_AGE_SECONDS:
            return 'expired'
        return 'restored'
    return 'skipped-source'


def _preamble(source, cp, writer):
    if writer == 'hook':
        return HOOK_PREAMBLE.format(
            created=cp.meta.get('created') or 'unknown',
            trigger=cp.meta.get('trigger') or 'unknown',
        )
    return SKILL_PREAMBLE.format(source=source)


def _read_source():
    try:
        data = json.loads(sys.stdin.read())
    except Exception:
        return None, None
    if not isinstance(data, dict):
        return None, None
    source = data.get('source')
    if source not in KNOWN_SOURCES:
        return None, None
    return source, data


def main():
    try:
        source, data = _read_source()
        if source is None:
            return

        checkpoint = _import_checkpoint()
        cwd = data.get('cwd') or os.getcwd()
        root = checkpoint.repo_root(cwd)
        if not root:
            return
        path = checkpoint.checkpoint_path(root)
        cp = checkpoint.read_checkpoint(path)
        now = datetime.now(timezone.utc)
        decision = decide(source, cp, now)
        if decision == 'none':
            return

        writer = checkpoint.writer_of(cp)
        if decision == 'restored':
            with open(path, 'r', encoding='utf-8') as handle:
                content = handle.read()
            print(_preamble(source, cp, writer) + '\n\n' + content)
            sys.stdout.flush()
            checkpoint.rename_aside(path, 'consumed')
        elif decision == 'expired':
            checkpoint.rename_aside(path, 'expired')

        checkpoint.log_outcome({
            'event': 'restore',
            'repo': root,
            'outcome': decision,
            'source': source,
            'writer': writer,
            'age_seconds': checkpoint.age_seconds(cp, now),
        })
    except Exception:
        pass


if __name__ == '__main__':
    main()
    sys.exit(0)
