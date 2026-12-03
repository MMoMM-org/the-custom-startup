"""Context status provider: tokens in use, auto-compact window and percent (spec 027).

Self-contained by design (ADR-1): this file is copied alone next to the statusline
scripts and run as a script, so it imports only the standard library and does no
I/O at import time. Python 3.8+.

A ContextStatus is a plain dict with the keys in ``STATUS_KEYS``:
status ('known' | 'unknown'), reason (unknown only), tokens, window, context_window,
compact_at, percent, source ('env' | 'model_setting' | 'global_setting' | 'default'),
scope ('managed' | 'local' | 'project' | 'user', settings sources only) and model (raw id).

Public functions never raise: a fault yields an unknown status with a reason.
"""
from __future__ import annotations

import json
import os
import re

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

    scopes: ordered [(scope_name, settings_dict), ...], highest precedence first.
    """
    try:
        context_window = effective_context_window(context_window, env)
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
        context_window = effective_context_window(cw_info.get('context_window_size'), env)
        window, source, scope = resolve(model, context_window, env, scopes)
        if window is None:
            return unknown('no_model', model)
        return known(tokens, window, context_window, source, scope, model)
    except Exception:
        return unknown('read_error', model)

