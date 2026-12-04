"""Registration of the context nudge hook (spec 027 T2.1, ADR-7).

The nudge runs on UserPromptSubmit after the existing hooks, keeping their
order, and on PostToolBatch as its only hook.
"""
import json
import os

PLUGIN_ROOT = os.path.abspath(
    os.path.join(os.path.dirname(__file__), '../../plugins/tcs-helper'))
HOOKS_JSON = os.path.join(PLUGIN_ROOT, 'hooks', 'hooks.json')

NUDGE_COMMAND = 'python3 "${CLAUDE_PLUGIN_ROOT}/scripts/context_nudge.py"'
CAPTURE_COMMAND = 'python3 "${CLAUDE_PLUGIN_ROOT}/scripts/capture_learning.py"'
RECURRENCE_COMMAND = 'python3 "${CLAUDE_PLUGIN_ROOT}/scripts/intercept_rule_recurrence.py"'


def _hooks():
    with open(HOOKS_JSON, encoding='utf-8') as f:
        return json.load(f)['hooks']


def _commands(event):
    return [hook['command'] for group in _hooks().get(event, []) for hook in group['hooks']]


def test_user_prompt_submit_keeps_existing_order_and_appends_the_nudge():
    assert _commands('UserPromptSubmit') == [CAPTURE_COMMAND, RECURRENCE_COMMAND, NUDGE_COMMAND]


def test_post_tool_batch_runs_only_the_nudge():
    groups = _hooks()['PostToolBatch']
    assert len(groups) == 1
    assert _commands('PostToolBatch') == [NUDGE_COMMAND]


def test_nudge_script_exists():
    assert os.path.isfile(os.path.join(PLUGIN_ROOT, 'scripts', 'context_nudge.py'))
