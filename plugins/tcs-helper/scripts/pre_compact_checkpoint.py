#!/usr/bin/env python3
"""PreCompact hook: steer the compaction summary toward a session checkpoint (spec 026).

With the ``[tcs] compaction_checkpoint`` switch on, prints plain-text
instructions asking the summary to end with a ``## Session checkpoint`` section.
The wording is additive, so user ``/compact`` instructions stay in effect.

Fails open: the lib import sits inside the outer ``try``, nothing is written to
stderr, the print is the last action, and the exit code is always 0.
"""
import json
import os
import sys


def main():
    try:
        try:
            data = json.loads(sys.stdin.read())
        except Exception:
            data = {}
        if not isinstance(data, dict):
            data = {}
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        from lib.checkpoint import INSTRUCTIONS, enabled, repo_root

        cwd = data.get('cwd') or os.getcwd()
        if enabled(repo_root(cwd)):
            sys.stdout.write(INSTRUCTIONS.rstrip('\n') + '\n')
            sys.stdout.flush()
    except Exception:
        pass
    sys.exit(0)


if __name__ == '__main__':
    main()
