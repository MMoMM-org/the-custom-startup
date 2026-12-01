"""Registration of the compaction checkpoint hooks (spec 026 T2.4).

Covers the manifest side of PRD AC-7.4: the PreCompact group keeps running
``check_learnings.py`` and gains the steering hook, a ``PostCompact`` event
saves the checkpoint, no tcs-helper hook sets ``onFailure``, and each of the
three checkpoint hooks fails open -- exit 0, empty stdout -- both on an empty
payload and when ``lib/checkpoint.py`` itself raises on import.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile

import pytest

PLUGIN_ROOT = os.path.abspath(
    os.path.join(os.path.dirname(__file__), '../../plugins/tcs-helper'))
HOOKS_JSON = os.path.join(PLUGIN_ROOT, 'hooks', 'hooks.json')
SCRIPTS_DIR = os.path.join(PLUGIN_ROOT, 'scripts')

PRE_COMPACT_COMMAND = 'python3 "${CLAUDE_PLUGIN_ROOT}/scripts/pre_compact_checkpoint.py"'
POST_COMPACT_COMMAND = 'python3 "${CLAUDE_PLUGIN_ROOT}/scripts/post_compact_checkpoint.py"'
CHECK_LEARNINGS_COMMAND = 'python3 "${CLAUDE_PLUGIN_ROOT}/scripts/check_learnings.py"'

CHECKPOINT_HOOKS = {
    'pre_compact_checkpoint.py': {'hook_event_name': 'PreCompact', 'trigger': 'manual'},
    'post_compact_checkpoint.py': {
        'hook_event_name': 'PostCompact', 'trigger': 'auto',
        'compact_summary': 'Summary.\n\n## Session checkpoint\nediting the frobnicator\n',
    },
    'session_start_context_bridge.py': {'hook_event_name': 'SessionStart', 'source': 'clear'},
}


def _hooks():
    with open(HOOKS_JSON, encoding='utf-8') as f:
        return json.load(f)['hooks']


def _commands(event):
    return [hook['command'] for group in _hooks().get(event, []) for hook in group['hooks']]


def _all_entries(node):
    stack = [node]
    while stack:
        item = stack.pop()
        if isinstance(item, dict):
            yield item
            stack.extend(item.values())
        elif isinstance(item, list):
            stack.extend(item)


def test_no_hook_entry_sets_on_failure():
    assert not [e for e in _all_entries(_hooks()) if 'onFailure' in e]


def test_pre_compact_group_still_runs_check_learnings_then_steering_hook():
    groups = _hooks()['PreCompact']
    assert len(groups) == 1
    assert groups[0]['matcher'] == ''
    assert _commands('PreCompact') == [CHECK_LEARNINGS_COMMAND, PRE_COMPACT_COMMAND]


def test_post_compact_event_runs_the_save_hook_with_quoted_plugin_root():
    groups = _hooks()['PostCompact']
    assert [g['matcher'] for g in groups] == ['']
    assert _commands('PostCompact') == [POST_COMPACT_COMMAND]


def _isolated_env(tmp):
    env = dict(os.environ)
    env.update({
        'HOME': tmp,
        'GIT_CONFIG_GLOBAL': '/dev/null',
        'GIT_CONFIG_NOSYSTEM': '1',
        'CLAUDE_PLUGIN_DATA': os.path.join(tmp, 'data'),
    })
    return env


def _run(script_path, stdin, tmp):
    return subprocess.run([sys.executable, script_path], input=stdin, capture_output=True,
                          text=True, cwd=tmp, env=_isolated_env(tmp))


def _payloads(name, tmp):
    realistic = dict(CHECKPOINT_HOOKS[name], cwd=tmp, session_id='s-1')
    return [('{}', 'empty'), (json.dumps(realistic), 'realistic')]


@pytest.mark.parametrize('name', sorted(CHECKPOINT_HOOKS))
def test_hook_exits_zero_on_empty_payload(name):
    with tempfile.TemporaryDirectory() as tmp:
        result = _run(os.path.join(SCRIPTS_DIR, name), '{}', tmp)
        assert result.returncode == 0, result.stderr


@pytest.mark.parametrize('name', sorted(CHECKPOINT_HOOKS))
def test_hook_fails_open_when_checkpoint_lib_raises_on_import(name):
    with tempfile.TemporaryDirectory() as tmp:
        scripts = os.path.join(tmp, 'scripts')
        shutil.copytree(SCRIPTS_DIR, scripts,
                        ignore=shutil.ignore_patterns('__pycache__'))
        with open(os.path.join(scripts, 'lib', 'checkpoint.py'), 'w', encoding='utf-8') as f:
            f.write("raise RuntimeError('boom')\n")
        for stdin, label in _payloads(name, tmp):
            result = _run(os.path.join(scripts, name), stdin, tmp)
            assert result.returncode == 0, (label, result.stderr)
            assert result.stdout == '', label
