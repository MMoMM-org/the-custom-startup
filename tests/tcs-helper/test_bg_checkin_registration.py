"""Registration of the background check-in hooks (spec 029 T2.1, ADR-1).

The Stop hook ``bg_checkin.py`` and the PreToolUse Bash guard
``subagent_bg_guard.sh`` join tcs-helper's ``hooks.json``. No
UserPromptSubmit entry is added (T1.1 found no owner-prompt field), no new
entry sets ``onFailure`` (CON-2), and every existing entry keeps its place:
the new ones are appended last within their event.
"""
import json
import os

PLUGIN_ROOT = os.path.abspath(
    os.path.join(os.path.dirname(__file__), '../../plugins/tcs-helper'))
HOOKS_JSON = os.path.join(PLUGIN_ROOT, 'hooks', 'hooks.json')
SCRIPTS_DIR = os.path.join(PLUGIN_ROOT, 'scripts')

CHECKIN_COMMAND = 'python3 "${CLAUDE_PLUGIN_ROOT}/scripts/bg_checkin.py"'
GUARD_COMMAND = '"${CLAUDE_PLUGIN_ROOT}/scripts/subagent_bg_guard.sh"'
NEW_COMMANDS = {CHECKIN_COMMAND, GUARD_COMMAND}


def _py(script):
    return f'python3 "${{CLAUDE_PLUGIN_ROOT}}/scripts/{script}"'


# Every event and group that existed before spec 029, in manifest order.
PRE_029_GROUPS = {
    'UserPromptSubmit': [
        ('', [_py('capture_learning.py'), _py('intercept_rule_recurrence.py'),
              _py('context_nudge.py')]),
    ],
    'PostToolBatch': [('', [_py('context_nudge.py')])],
    'SessionStart': [
        ('', [_py('session_start_reminder.py'), _py('session_start_context_bridge.py'),
              _py('session_start_observability.py')]),
    ],
    'PreCompact': [('', [_py('check_learnings.py'), _py('pre_compact_checkpoint.py')])],
    'PostCompact': [('', [_py('post_compact_checkpoint.py')])],
    'PostToolUse': [
        ('Bash', [_py('post_commit_reminder.py')]),
        ('Write|Edit|MultiEdit', [_py('authoring_reminder.py')]),
    ],
}


def _hooks():
    with open(HOOKS_JSON, encoding='utf-8') as f:
        return json.load(f)['hooks']


def _groups(event):
    return [(g['matcher'], [h['command'] for h in g['hooks']]) for g in _hooks().get(event, [])]


def _entries_running(command):
    return [(event, group['matcher'], hook)
            for event, groups in _hooks().items()
            for group in groups
            for hook in group['hooks'] if hook.get('command') == command]


def test_stop_runs_the_check_in_hook_as_its_only_group():
    assert _groups('Stop') == [('', [CHECKIN_COMMAND])]


def test_pre_tool_use_bash_runs_the_subagent_guard_as_its_only_group():
    assert _groups('PreToolUse') == [('Bash', [GUARD_COMMAND])]


def test_each_new_command_is_registered_exactly_once():
    assert [(e, m) for e, m, _ in _entries_running(CHECKIN_COMMAND)] == [('Stop', '')]
    assert [(e, m) for e, m, _ in _entries_running(GUARD_COMMAND)] == [('PreToolUse', 'Bash')]


def test_no_user_prompt_submit_entry_runs_a_new_command():
    commands = {c for _, cmds in _groups('UserPromptSubmit') for c in cmds}
    assert not commands & NEW_COMMANDS


def test_new_entries_do_not_set_on_failure():
    for command in NEW_COMMANDS:
        for event, _, hook in _entries_running(command):
            assert hook == {'type': 'command', 'command': command}, event


def test_pre_029_events_keep_their_groups_and_order():
    for event, groups in PRE_029_GROUPS.items():
        assert _groups(event) == groups, event


def test_new_events_are_appended_after_the_existing_ones():
    assert list(_hooks()) == list(PRE_029_GROUPS) + ['Stop', 'PreToolUse']


def test_both_scripts_exist_and_the_guard_is_executable():
    checkin = os.path.join(SCRIPTS_DIR, 'bg_checkin.py')
    guard = os.path.join(SCRIPTS_DIR, 'subagent_bg_guard.sh')
    assert os.path.isfile(checkin)
    assert os.path.isfile(guard)
    assert os.access(guard, os.X_OK)
