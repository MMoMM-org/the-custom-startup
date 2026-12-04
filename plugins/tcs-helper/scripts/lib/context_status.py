"""Context status provider: tokens in use, auto-compact window and percent (spec 027).

Self-contained by design (ADR-1): this file is copied alone next to the statusline
scripts and run as a script, so it imports only the standard library and does no
I/O at import time. Python 3.8+.

A ContextStatus is a plain dict with the keys in ``STATUS_KEYS``:
status ('known' | 'unknown'), reason (unknown only), tokens, window, context_window,
compact_at, percent, source ('env' | 'model_setting' | 'global_setting' | 'default'),
scope ('managed' | 'local' | 'project' | 'user', settings sources only) and model (raw id).

Public functions never raise: a fault yields an unknown status with a reason.

Run as a script it is the provider CLI (exit status always 0):
  --statusline [--format json|percent]          payload on stdin
  --session <id> | --transcript <path> [--project-dir <dir>] [--format json|line] [--log <caller>]
"""
from __future__ import annotations

import argparse
import glob
import json
import os
import re
import sys
import time

COMPACT_MARGIN = 33_000          # ~367K at 400K, ~967K at 1M (model-config docs)
MIN_WINDOW = 100_000             # Claude Code raises smaller windows to this
NATIVE_1M_FROM = {'fable': (0, 0), 'sonnet': (5, 0), 'haiku': (5, 5), 'opus': (4, 7)}  # first native-1M version
AUTO_ON_NATIVE_1M = 400_000      # default auto-compact window on native-1M models
DISABLED_1M_WINDOW = 200_000     # window when CLAUDE_CODE_DISABLE_1M_CONTEXT is set

ENV_WINDOW = 'CLAUDE_CODE_AUTO_COMPACT_WINDOW'
ENV_DISABLE_1M = 'CLAUDE_CODE_DISABLE_1M_CONTEXT'
SETTING_WINDOW = 'autoCompactWindow'

# Only the path for the running OS exists on a given machine; tests override this.
MANAGED_SETTINGS_PATHS = (
    '/Library/Application Support/ClaudeCode/managed-settings.json',   # macOS
    '/etc/claude-code/managed-settings.json',                          # Linux
)

STATUS_KEYS = ('status', 'reason', 'tokens', 'window', 'context_window', 'compact_at',
               'percent', 'source', 'scope', 'model')
USAGE_KEYS = ('input_tokens', 'cache_creation_input_tokens', 'cache_read_input_tokens')

_FAMILY_FIRST = re.compile(r'^claude-(fable|sonnet|haiku|opus)-(\d+)(?:-(\d{1,2}))?$')
_FAMILY_LAST = re.compile(r'^claude-(\d+)(?:-(\d{1,2}))?-(sonnet|haiku|opus)$')
_PREFIX = re.compile(r'^(?:[a-z0-9-]+/|(?:us|eu|apac|global)\.anthropic\.|anthropic\.)')
_SUFFIX = re.compile(r'(?:-v\d+(?::\d+)?|@\d{8}|-\d{8})$')
_SIZE = re.compile(r'^(\d+)([km]?)$')


def normalise(model_id):
    """Lower-case id without '[1m]' tag, provider prefix, or date/version suffixes."""
    m = str(model_id).strip().lower()
    m = re.sub(r'\[1m\]$', '', m)
    m = _PREFIX.sub('', m)
    previous = None
    while previous != m:                     # Bedrock ids carry both: '-20250219-v1:0'
        previous = m
        m = _SUFFIX.sub('', m)
    return m


def family_version(key):
    """'claude-opus-4-7' -> ('opus', (4, 7)); 'claude-sonnet-6' -> ('sonnet', (6, 0));
    legacy 'claude-3-7-sonnet' -> ('sonnet', (3, 7)); anything else -> (None, None)."""
    if not isinstance(key, str):
        return None, None
    m = _FAMILY_FIRST.match(key)
    if m:
        return m.group(1), (int(m.group(2)), int(m.group(3) or 0))
    m = _FAMILY_LAST.match(key)
    if m:
        return m.group(3), (int(m.group(1)), int(m.group(2) or 0))
    return None, None


def is_native_1m(key):
    family, version = family_version(key)
    return family is not None and version >= NATIVE_1M_FROM.get(family, (99, 0))


def parse_size(value):
    """int, or a string like '200000', '200k', '1M' -> positive int; anything else
    (bool, float, zero, negative, garbage) -> None."""
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value if value > 0 else None
    if not isinstance(value, str):
        return None
    m = _SIZE.match(value.strip().lower())
    if not m:
        return None
    n = int(m.group(1)) * {'': 1, 'k': 1_000, 'm': 1_000_000}[m.group(2)]
    return n if n > 0 else None


def clamp(v, context_window):
    """Raise to the 100K minimum and cap at the model window, as Claude Code does."""
    return min(max(v, MIN_WINDOW), context_window) if context_window else max(v, MIN_WINDOW)


def _disable_1m(env):
    return str(env.get(ENV_DISABLE_1M, '')).strip().lower() in ('1', 'true', 'yes')


def effective_context_window(context_window, env):
    """The model window, limited to 200K when CLAUDE_CODE_DISABLE_1M_CONTEXT is set."""
    cw = context_window if isinstance(context_window, int) and not isinstance(context_window, bool) \
        and context_window > 0 else None
    if _disable_1m(env) and (cw is None or cw > DISABLED_1M_WINDOW):
        return DISABLED_1M_WINDOW
    return cw


def _model_setting(model_settings, key):
    """Parsed per-model window for normalised ``key``; settings keys are normalised too."""
    if not isinstance(model_settings, dict):
        return None
    for raw_key, entry in model_settings.items():
        if isinstance(raw_key, str) and isinstance(entry, dict) and normalise(raw_key) == key:
            size = parse_size(entry.get(SETTING_WINDOW))
            if size is not None:
                return size
    return None


def resolve(model_id, context_window, env, scopes):
    """Return (window, source, scope); (None, None, None) when no window can be determined.

    context_window: the effective model window (``effective_context_window`` already applied
    by the caller, ``_status``) or None when unknown.
    scopes: ordered [(scope_name, settings_dict), ...], highest precedence first.
    """
    try:
        v = parse_size(env.get(ENV_WINDOW))
        if v is not None:
            return clamp(v, context_window), 'env', None
        key = normalise(model_id) if model_id else ''
        for scope, data in scopes:
            if not isinstance(data, dict):
                continue
            per_model = _model_setting(data.get('modelSettings'), key)
            if per_model is not None:
                return clamp(per_model, context_window), 'model_setting', scope
            top = parse_size(data.get(SETTING_WINDOW))
            if top is not None:
                return clamp(top, context_window), 'global_setting', scope
            # a scope holding only unparseable values is skipped
        family, _ = family_version(key)
        if family is None or context_window is None:
            return None, None, None
        if context_window >= 1_000_000 and is_native_1m(key):
            return AUTO_ON_NATIVE_1M, 'default', None
        return context_window, 'default', None
    except Exception:
        return None, None, None


def _read_json_dict(path):
    try:
        with open(path, encoding='utf-8') as fh:
            data = json.load(fh)
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def load_scopes(project_dir, env=None, managed_paths=None):
    """Settings files as [(scope, dict)], highest precedence first; missing or malformed files skipped."""
    try:
        env = os.environ if env is None else env
        paths = MANAGED_SETTINGS_PATHS if managed_paths is None else managed_paths
        candidates = [('managed', p) for p in paths]
        if project_dir:
            candidates.append(('local', os.path.join(project_dir, '.claude', 'settings.local.json')))
            candidates.append(('project', os.path.join(project_dir, '.claude', 'settings.json')))
        config_dir = env.get('CLAUDE_CONFIG_DIR') or os.path.join(os.path.expanduser('~'), '.claude')
        candidates.append(('user', os.path.join(config_dir, 'settings.json')))
        scopes = []
        for scope, path in candidates:
            data = _read_json_dict(path)
            if data is not None:
                scopes.append((scope, data))
        return scopes
    except Exception:
        return []


def unknown(reason, model=None):
    status = dict.fromkeys(STATUS_KEYS)
    status.update(status='unknown', reason=reason, model=model)
    return status


def known(tokens, window, context_window, source, scope, model):
    compact_at = max(window - COMPACT_MARGIN, 1)
    status = dict.fromkeys(STATUS_KEYS)
    status.update(status='known', tokens=tokens, window=window, context_window=context_window,
                  compact_at=compact_at, percent=(tokens * 100 + compact_at // 2) // compact_at,
                  source=source, scope=scope, model=model)
    return status


def _usage_tokens(usage):
    if not isinstance(usage, dict):
        return 0
    total = 0
    for k in USAGE_KEYS:
        v = usage.get(k)
        if isinstance(v, int) and not isinstance(v, bool) and v > 0:
            total += v
    return total


def _status(tokens, model, context_window, env, scopes):
    """Known status for ``tokens``, or unknown(no_model). The one place that applies
    ``effective_context_window``, shared by payload and transcript modes."""
    context_window = effective_context_window(context_window, env)
    window, source, scope = resolve(model, context_window, env, scopes)
    if window is None:
        return unknown('no_model', model)
    return known(tokens, window, context_window, source, scope, model)


def status_from_payload(payload, env=None, scopes=None):
    """ContextStatus from a Claude Code statusline payload.

    env defaults to os.environ; scopes default to load_scopes(workspace.project_dir).
    """
    model = None
    try:
        env = os.environ if env is None else env
        if not isinstance(payload, dict):
            return unknown('read_error')
        model_info = payload.get('model')
        model = model_info.get('id') if isinstance(model_info, dict) else None
        model = model if isinstance(model, str) and model else None
        cw_info = payload.get('context_window')
        cw_info = cw_info if isinstance(cw_info, dict) else {}
        tokens = _usage_tokens(cw_info.get('current_usage'))
        if tokens <= 0:
            return unknown('no_usage', model)
        if scopes is None:
            workspace = payload.get('workspace')
            project_dir = workspace.get('project_dir') if isinstance(workspace, dict) else None
            scopes = load_scopes(project_dir if isinstance(project_dir, str) else None, env)
        return _status(tokens, model, cw_info.get('context_window_size'), env, scopes)
    except Exception:
        return unknown('read_error', model)


# --- session mode: transcript reader (ADR-6) ---

TRANSCRIPT_MAX_BYTES = 4 * 1024 * 1024
TRANSCRIPT_BLOCK = 64 * 1024
WINDOW_1M = 1_000_000
WINDOW_STANDARD = 200_000


def reverse_lines(path, block=TRANSCRIPT_BLOCK, max_bytes=TRANSCRIPT_MAX_BYTES):
    """Yield the non-blank lines of ``path`` newest first, reading at most the last
    ``max_bytes``. A line cut by the cap is dropped. Raises OSError on read faults."""
    with open(path, 'rb') as fh:
        fh.seek(0, os.SEEK_END)
        pos = fh.tell()
        floor = max(0, pos - max_bytes)
        carry = b''
        while pos > floor:
            size = min(block, pos - floor)
            pos -= size
            fh.seek(pos)
            parts = (fh.read(size) + carry).split(b'\n')
            carry = parts[0]                     # may continue in the previous block
            for part in reversed(parts[1:]):
                if part.strip():
                    yield part.decode('utf-8', 'replace')
        if carry.strip():
            if floor > 0:                            # whole line only if the cap fell on a line start
                fh.seek(floor - 1)
                if fh.read(1) != b'\n':
                    return
            yield carry.decode('utf-8', 'replace')


def latest_usage(path, max_bytes=TRANSCRIPT_MAX_BYTES, block=TRANSCRIPT_BLOCK):
    """(tokens, model, None) from the newest main-chain assistant line with non-zero
    usage, or (None, None, reason). A compact_boundary newer than any such line means
    the newest usage predates compaction -> 'after_compaction'."""
    if not path:
        return None, None, 'no_transcript'
    try:
        for line in reverse_lines(path, block, max_bytes):
            try:
                rec = json.loads(line)
            except ValueError:
                continue                         # garbage or a torn line
            if not isinstance(rec, dict):
                continue
            if rec.get('isSidechain'):
                continue                         # a subagent's line says nothing about the main chain
            if rec.get('type') == 'system' and rec.get('subtype') == 'compact_boundary':
                return None, None, 'after_compaction'
            if rec.get('type') != 'assistant':
                continue
            msg = rec.get('message')
            if not isinstance(msg, dict):
                continue
            tokens = _usage_tokens(msg.get('usage'))
            if tokens > 0:
                model = msg.get('model')
                return tokens, (model if isinstance(model, str) and model else None), None
    except FileNotFoundError:
        return None, None, 'no_transcript'
    except (OSError, ValueError):
        return None, None, 'read_error'
    return None, None, 'no_usage'


def context_window_for_model(model_id):
    """Model window without a payload: 1M when native-1M by version or tagged '[1m]',
    200K for another recognised family, None for an unrecognised id."""
    if not isinstance(model_id, str) or not model_id:
        return None
    key = normalise(model_id)
    family, _ = family_version(key)
    if family is None:
        return None
    if model_id.strip().lower().endswith('[1m]') or is_native_1m(key):
        return WINDOW_1M
    return WINDOW_STANDARD


def status_from_transcript(path, env=None, scopes=None, project_dir=None):
    """ContextStatus from a session transcript (session and hook mode).

    env defaults to os.environ; scopes default to load_scopes(project_dir, env).
    """
    model = None
    try:
        env = os.environ if env is None else env
        tokens, model, reason = latest_usage(path)
        if reason:
            return unknown(reason, model)
        if scopes is None:
            scopes = load_scopes(project_dir, env)
        return _status(tokens, model, context_window_for_model(model), env, scopes)
    except Exception:
        return unknown('read_error', model)


def find_transcript(session_id, env=None):
    """First ``<config_dir>/projects/*/<session_id>.jsonl``; None when absent or the id is unsafe."""
    try:
        env = os.environ if env is None else env
        if not isinstance(session_id, str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._-]*', session_id):
            return None
        config_dir = env.get('CLAUDE_CONFIG_DIR') or os.path.join(os.path.expanduser('~'), '.claude')
        matches = sorted(glob.glob(os.path.join(glob.escape(config_dir), 'projects', '*',
                                                session_id + '.jsonl')))
        return matches[0] if matches else None
    except Exception:
        return None


# --- output formats ---

def format_k(n):
    """Token count as rounded thousands, e.g. 140280 -> '140K'."""
    return '%dK' % ((n + 500) // 1000)


def _source_label(status):
    source = status.get('source')
    scope = status.get('scope')
    label = {'model_setting': 'model setting', 'global_setting': 'global setting'}.get(source, source)
    return '%s (%s)' % (label, scope) if scope else str(label)


def format_line(status):
    """One human line, at most 100 characters for realistic values."""
    if status.get('status') != 'known':
        return 'Context: unknown (%s)' % (status.get('reason') or 'read_error')
    return 'Context: %s of ~%s until auto-compact (%d%%) — limit %s from %s' % (
        format_k(status['tokens']), format_k(status['compact_at']), status['percent'],
        format_k(status['window']), _source_label(status))


def format_percent(status):
    """'<percent> <source>' for the statusline, '' when unknown."""
    if status.get('status') != 'known':
        return ''
    return '%d %s' % (status['percent'], status['source'])


# --- tracking (ADR-9) ---

LOG_FILE = 'context-status.jsonl'
LOG_CALLERS = ('skill', 'nudge')
LOG_SOURCES = ('env', 'model_setting', 'global_setting', 'default')
LOG_SCOPES = ('managed', 'local', 'project', 'user')
LOG_MAX_BYTES = 4096


def _int_or_none(v):
    return v if isinstance(v, int) and not isinstance(v, bool) else None


def log_status_event(status, caller, env=None, nudged=None):
    """Append one allow-listed line to $CLAUDE_PLUGIN_DATA/context-status.jsonl.

    Returns True when written. No conversation text, model id or path is logged; the
    line is written with one os.write on an O_APPEND descriptor so concurrent
    sessions never interleave.
    """
    try:
        env = os.environ if env is None else env
        data_dir = env.get('CLAUDE_PLUGIN_DATA')
        if not data_dir or caller not in LOG_CALLERS:
            return False
        source = status.get('source')
        scope = status.get('scope')
        record = {
            'ts': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()),
            'caller': caller,
            'result': 'known' if status.get('status') == 'known' else 'unknown',
            'source': source if source in LOG_SOURCES else None,
            'scope': scope if scope in LOG_SCOPES else None,
            'percent': _int_or_none(status.get('percent')),
            'nudged': _int_or_none(nudged),
        }
        line = (json.dumps(record, separators=(',', ':')) + '\n').encode('utf-8')  # json-ascii: machine-read
        if len(line) >= LOG_MAX_BYTES:
            return False
        os.makedirs(data_dir, exist_ok=True)
        fd = os.open(os.path.join(data_dir, LOG_FILE), os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o600)
        try:
            os.write(fd, line)
        finally:
            os.close(fd)
        return True
    except Exception:
        return False


# --- CLI ---

class _ArgError(Exception):
    pass


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        raise _ArgError(message)


def _parser():
    p = _Parser(prog='context_status.py', add_help=False)
    mode = p.add_mutually_exclusive_group(required=True)
    mode.add_argument('--statusline', action='store_true')
    mode.add_argument('--session')
    mode.add_argument('--transcript')
    p.add_argument('--project-dir')
    p.add_argument('--format', choices=('json', 'percent', 'line'), default='json')
    p.add_argument('--log')
    return p


def _requested_format(argv):
    """Best-effort --format from raw argv, so a parse fault still answers in that format."""
    for i, arg in enumerate(argv):
        if arg == '--format' and i + 1 < len(argv):
            return argv[i + 1]
        if arg.startswith('--format='):
            return arg.split('=', 1)[1]
    return 'json'


def _render(status, fmt):
    if fmt == 'percent':
        return format_percent(status)
    if fmt == 'line':
        return format_line(status)
    return json.dumps(status)  # json-ascii: machine-read


def _emit(text, stdout):
    if text:
        out = getattr(stdout, 'buffer', None)
        if out is not None:
            out.write((text + '\n').encode('utf-8'))
            out.flush()
        else:
            stdout.write(text + '\n')
            stdout.flush()


def _run(args, env, stdin):
    if args.statusline:
        if args.format == 'line':
            raise _ArgError('--format line is session mode only')
        try:
            payload = json.loads(getattr(stdin, 'buffer', stdin).read())   # bytes: locale-proof
        except ValueError:
            return unknown('read_error')
        return status_from_payload(payload, env=env)
    if args.format == 'percent':
        raise _ArgError('--format percent is statusline mode only')
    path = args.transcript or find_transcript(args.session, env)
    if path is None:
        status = unknown('no_transcript')
    else:
        project_dir = args.project_dir or env.get('CLAUDE_PROJECT_DIR') or os.getcwd()
        status = status_from_transcript(path, env=env, project_dir=project_dir)
    if args.log:
        log_status_event(status, args.log, env=env)
    return status


def main(argv=None, stdin=None, stdout=None):
    """CLI entry point; always returns 0. Faults print an unknown status (empty in percent format)."""
    argv = sys.argv[1:] if argv is None else list(argv)
    stdin = sys.stdin if stdin is None else stdin
    stdout = sys.stdout if stdout is None else stdout
    fmt = 'json'
    try:
        fmt = _requested_format(argv)
        args = _parser().parse_args(argv)
        fmt = args.format
        status = _run(args, os.environ, stdin)
    except Exception:
        status = unknown('read_error')
    try:
        _emit(_render(status, fmt), stdout)
    except Exception:
        pass
    return 0


if __name__ == '__main__':
    sys.exit(main())
