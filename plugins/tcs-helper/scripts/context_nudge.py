#!/usr/bin/env python3
"""UserPromptSubmit + PostToolBatch hook — context nudge (spec 027 ADR-7).

Opt-in with ``[tcs] context_nudge = <1..100>`` in ``.claude/startup.toml`` (repo
first, then ``~/.claude/startup.toml``). When the main session's context first
reaches that percent of the auto-compact point, the hook adds one sentence to
Claude's context via ``additionalContext`` and logs a ``nudge`` event. It does
not nudge again until the percent drops below the threshold, which only
compaction does (re-arm).

Per-session state: ``$CLAUDE_PLUGIN_DATA/context-nudge/<session_id>.json`` with
``nudged`` (thresholds nudged in the current cycle) and ``updated``; files
older than seven days are deleted opportunistically.

Silent when ``agent_id`` is present (PostToolBatch fires inside subagents too),
when the switch is off, when ``CLAUDE_PLUGIN_DATA`` is unset, or when the
status is unknown. Fails open: any fault prints nothing and exits 0.
"""
import json
import os
import re
import sys
import tempfile
import time

EVENTS = ('UserPromptSubmit', 'PostToolBatch')
CONFIG_KEY = 'context_nudge'
STATE_DIR = 'context-nudge'
MAX_STATE_AGE_SECONDS = 7 * 24 * 3600
_SAFE_SESSION = re.compile(r'[A-Za-z0-9][A-Za-z0-9._-]*')

SENTENCE = ('Context is at {percent}% of the auto-compact point ({tokens} of ~{compact_at}). '
            'If a natural break is near, suggest /context-bridge and /compact to the user.')


def _import_libs():
    """Import the provider, config reader and repo-root helper; raises on failure."""
    scripts_dir = os.path.dirname(os.path.abspath(__file__))
    if scripts_dir not in sys.path:
        sys.path.insert(0, scripts_dir)
    from lib import checkpoint, context_status, tcs_config
    return checkpoint, context_status, tcs_config


def _read_payload():
    try:
        data = json.loads(sys.stdin.read())
    except Exception:
        return None
    return data if isinstance(data, dict) else None


def _read_nudged(path):
    """Thresholds already nudged in this cycle; empty on a missing or corrupt file."""
    try:
        with open(path, encoding='utf-8') as handle:
            nudged = json.load(handle).get('nudged')
    except Exception:
        return []
    if not isinstance(nudged, list):
        return []
    return [n for n in nudged if isinstance(n, int) and not isinstance(n, bool)]


def _write_state(path, nudged):
    """Rewrite the state file atomically; raises on failure."""
    directory = os.path.dirname(path)
    os.makedirs(directory, exist_ok=True)
    state = {'nudged': sorted(set(nudged)),
             'updated': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())}
    fd, tmp = tempfile.mkstemp(dir=directory, prefix='.tmp-', suffix='.json')
    try:
        with os.fdopen(fd, 'w', encoding='utf-8') as handle:
            json.dump(state, handle)  # json-ascii: machine-read
        os.replace(tmp, path)
    except Exception:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def _remove_stale_state(directory, now):
    try:
        names = os.listdir(directory)
    except OSError:
        return
    for name in names:
        path = os.path.join(directory, name)
        try:
            if name.endswith('.json') and now - os.path.getmtime(path) > MAX_STATE_AGE_SECONDS:
                os.unlink(path)
        except OSError:
            pass


def _sentence(status, context_status):
    return SENTENCE.format(percent=status['percent'],
                           tokens=context_status.format_k(status['tokens']),
                           compact_at=context_status.format_k(status['compact_at']))


def main():
    try:
        payload = _read_payload()
        if payload is None or payload.get('agent_id'):
            return
        event = payload.get('hook_event_name')
        session_id = payload.get('session_id')
        if event not in EVENTS or not isinstance(session_id, str) \
                or not _SAFE_SESSION.fullmatch(session_id):
            return
        data_dir = os.environ.get('CLAUDE_PLUGIN_DATA')
        if not data_dir:
            return

        checkpoint, context_status, tcs_config = _import_libs()
        cwd = payload.get('cwd')
        root = checkpoint.repo_root(cwd if isinstance(cwd, str) and cwd else os.getcwd())
        threshold = tcs_config.read_tcs_int(root, CONFIG_KEY, 1, 100)
        if threshold is None:
            return

        state_dir = os.path.join(data_dir, STATE_DIR)

        transcript = payload.get('transcript_path')
        if not isinstance(transcript, str) or not transcript:
            return
        status = context_status.status_from_transcript(transcript, project_dir=root)
        if status.get('status') != 'known':
            return

        state_path = os.path.join(state_dir, session_id + '.json')
        # Read-modify-write without a lock: two overlapping invocations of one session
        # may both nudge. Accepted - the sentence is idempotent advice, and each write
        # is atomic (mkstemp + os.replace), so the file is never torn.
        nudged = _read_nudged(state_path)
        if status['percent'] < threshold:
            if threshold in nudged:
                _write_state(state_path, [n for n in nudged if n != threshold])
            return
        if threshold in nudged:
            return

        _remove_stale_state(state_dir, time.time())
        _write_state(state_path, nudged + [threshold])
        context_status.log_status_event(status, 'nudge', nudged=threshold)
        output = {'hookSpecificOutput': {'hookEventName': event,
                                         'additionalContext': _sentence(status, context_status)}}
        sys.stdout.write(json.dumps(output) + '\n')  # json-ascii: machine-read
        sys.stdout.flush()
    except Exception:
        pass


if __name__ == '__main__':
    main()
    sys.exit(0)
