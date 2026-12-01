#!/usr/bin/env python3
"""PostCompact hook (spec 026): save the compaction summary's
``## Session checkpoint`` section to ``<repo>/.claude/.session-checkpoint.md``.

Checks run in the SDD save-decision order, first match wins; every decided
path logs exactly one outcome. Fails open: any fault exits 0 and prints nothing
to stdout. The ``lib`` import sits inside the outer ``try`` so a broken library
cannot make the hook exit non-zero.
"""
import json
import os
import sys

TRIGGERS = ('manual', 'auto')
IGNORE_PATTERN = '.claude/.session-checkpoint*'


def _read_stdin() -> dict:
    try:
        data = json.loads(sys.stdin.read())
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _save(data: dict) -> None:
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from lib.checkpoint import (
        BODY_CAP_CHARS, checkpoint_path, current_branch, enabled, extract_section, in_git_repo,
        is_ignored, log_outcome, read_checkpoint, render, repo_root, write_atomic,
        writer_of,
    )

    cwd = data.get('cwd') or os.getcwd()
    trigger = data.get('trigger')
    if trigger not in TRIGGERS:
        trigger = None
    root = repo_root(cwd)

    def log(outcome, note=None, **extra):
        event = {'event': 'save', 'repo': root, 'outcome': outcome, 'trigger': trigger}
        event.update(extra)
        log_outcome(event, note=note)

    def skill_has_precedence(path):
        existing = read_checkpoint(path)
        return existing is not None and writer_of(existing) == 'skill'

    if not enabled(root):
        log('skipped-off')
        return
    if not in_git_repo(cwd):
        log('skipped-no-repo')
        return
    path = checkpoint_path(root)
    if not is_ignored(root, path):
        log('skipped-not-ignored',
            note='{} is not git-ignored; add {} to .gitignore'.format(path, IGNORE_PATTERN))
        return
    if skill_has_precedence(path):
        log('skipped-skill-precedence')
        return
    summary = data.get('compact_summary')
    if not isinstance(summary, str) or not summary.strip():
        log('skipped-empty')
        return
    section = extract_section(summary)
    body = summary if section is None else section
    text = render({'writer': 'hook', 'trigger': trigger, 'branch': current_branch(root),
                   'section_found': section is not None}, body)
    if not text:
        log('failed')
        return
    if skill_has_precedence(path):
        log('skipped-skill-precedence')
        return
    if not write_atomic(root, text):
        log('failed')
        return
    log('written' if section is not None else 'written-fallback',
        truncated=len(body) > BODY_CAP_CHARS)


def main() -> None:
    try:
        _save(_read_stdin())
    except Exception:
        pass
    sys.exit(0)


if __name__ == '__main__':
    main()
