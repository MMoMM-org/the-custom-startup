"""Tests for the context nudge hook (spec 027 T2.1, PRD AC-4.1 .. AC-4.6).

Every run is a subprocess with an isolated HOME, CLAUDE_CONFIG_DIR and
CLAUDE_PLUGIN_DATA, so neither the machine's startup.toml nor its settings
files can leak in. The window is pinned with CLAUDE_CODE_AUTO_COMPACT_WINDOW
(200K -> compaction point 167K), which makes the percent deterministic.
"""
import json
import os
import re
import shutil
import subprocess
import sys
import time

import pytest

SCRIPTS_DIR = os.path.abspath(
    os.path.join(os.path.dirname(__file__), '../../plugins/tcs-helper/scripts'))
SCRIPT = os.path.join(SCRIPTS_DIR, 'context_nudge.py')

SESSION = 'sess-1'
THRESHOLD = 80
ABOVE_TOKENS = 140_280          # 84% of 167K
BELOW_TOKENS = 100_000          # 60% of 167K
SENTENCE = ('Context is at 84% of the auto-compact point (140K of ~167K). '
            'If a natural break is near, suggest /context-bridge and /compact to the user.')
EVENTS = ('UserPromptSubmit', 'PostToolBatch')


def _transcript(path, tokens):
    lines = [
        {'type': 'user', 'isSidechain': False, 'message': {'role': 'user', 'content': 'x'}},
        {'type': 'assistant', 'isSidechain': False,
         'message': {'model': 'claude-opus-5-5', 'role': 'assistant', 'content': [],
                     'usage': {'input_tokens': tokens, 'cache_creation_input_tokens': 0,
                               'cache_read_input_tokens': 0, 'output_tokens': 5}}},
    ]
    path.write_text(''.join(json.dumps(line) + '\n' for line in lines), encoding='utf-8')


class Env:
    def __init__(self, tmp_path, setting=str(THRESHOLD), where='project'):
        self.tmp = tmp_path
        self.project = tmp_path / 'project'
        self.home = tmp_path / 'home'
        self.config = tmp_path / 'config'
        self.data = tmp_path / 'data'
        self.transcript = tmp_path / 'transcript.jsonl'
        for d in (self.project, self.home, self.config):
            d.mkdir()
        if setting is not None:
            base = self.project if where == 'project' else self.home
            (base / '.claude').mkdir()
            (base / '.claude' / 'startup.toml').write_text(
                '[tcs]\ncontext_nudge = %s\n' % setting, encoding='utf-8')
        _transcript(self.transcript, ABOVE_TOKENS)

    def env(self, data=True):
        env = {k: v for k, v in os.environ.items()
               if not k.startswith('CLAUDE_') and k not in ('HOME',)}
        env.update({
            'HOME': str(self.home),
            'CLAUDE_CONFIG_DIR': str(self.config),
            'CLAUDE_CODE_AUTO_COMPACT_WINDOW': '200000',
            'GIT_CONFIG_GLOBAL': '/dev/null',
            'GIT_CONFIG_NOSYSTEM': '1',
            'GIT_CEILING_DIRECTORIES': str(self.tmp),
        })
        if data:
            env['CLAUDE_PLUGIN_DATA'] = str(self.data)
        return env

    def payload(self, event='UserPromptSubmit', **extra):
        payload = {'session_id': SESSION, 'transcript_path': str(self.transcript),
                   'cwd': str(self.project), 'hook_event_name': event}
        payload.update(extra)
        return payload

    def run(self, payload=None, raw=None, data=True, script=SCRIPT):
        stdin = raw if raw is not None else json.dumps(payload or self.payload())
        return subprocess.run([sys.executable, script], input=stdin, capture_output=True,
                              text=True, env=self.env(data), cwd=str(self.project))

    @property
    def state_file(self):
        return self.data / 'context-nudge' / (SESSION + '.json')

    def state(self):
        return json.loads(self.state_file.read_text(encoding='utf-8'))

    def log(self):
        path = self.data / 'context-status.jsonl'
        if not path.exists():
            return []
        return [json.loads(line) for line in path.read_text(encoding='utf-8').splitlines()]


def _assert_silent(result):
    assert result.returncode == 0, result.stderr
    assert result.stdout == ''


# --- AC-4.1: off unless switched on ---

@pytest.mark.parametrize('setting', [None, '0', 'abc', '101', '-5', '"80"'])
def test_unset_zero_or_invalid_setting_emits_nothing(tmp_path, setting):
    env = Env(tmp_path, setting=setting)
    _assert_silent(env.run())
    assert not env.state_file.exists()
    assert env.log() == []


# --- AC-4.2: first crossing ---

@pytest.mark.parametrize('event', EVENTS)
def test_first_crossing_emits_one_sentence_for_the_event(tmp_path, event):
    env = Env(tmp_path)
    result = env.run(env.payload(event))
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout) == {
        'hookSpecificOutput': {'hookEventName': event, 'additionalContext': SENTENCE}}


def test_first_crossing_writes_state_and_logs_a_nudge_event(tmp_path):
    env = Env(tmp_path)
    env.run()
    state = env.state()
    assert state['nudged'] == [THRESHOLD]
    assert re.fullmatch(r'\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ', state['updated'])
    [event] = env.log()
    assert event['caller'] == 'nudge'
    assert event['nudged'] == THRESHOLD
    assert event['percent'] == 84
    assert event['result'] == 'known'
    assert event['source'] == 'env'


def test_threshold_reached_exactly_nudges(tmp_path):
    env = Env(tmp_path, setting='84')
    assert json.loads(env.run().stdout)['hookSpecificOutput']['additionalContext'] == SENTENCE


def test_global_startup_toml_switches_the_nudge_on(tmp_path):
    env = Env(tmp_path, where='home')
    assert json.loads(env.run().stdout) == {
        'hookSpecificOutput': {'hookEventName': 'UserPromptSubmit', 'additionalContext': SENTENCE}}


# --- AC-4.3: once per crossing ---

def test_staying_above_does_not_nudge_again(tmp_path):
    env = Env(tmp_path)
    env.run()
    _assert_silent(env.run(env.payload('PostToolBatch')))
    _assert_silent(env.run())
    assert len(env.log()) == 1


# --- AC-4.4: re-arm below the threshold ---

def test_dropping_below_rearms_and_the_next_crossing_nudges_again(tmp_path):
    env = Env(tmp_path)
    env.run()
    _transcript(env.transcript, BELOW_TOKENS)
    _assert_silent(env.run())
    assert env.state()['nudged'] == []
    _transcript(env.transcript, ABOVE_TOKENS)
    assert json.loads(env.run().stdout)['hookSpecificOutput']['additionalContext'] == SENTENCE
    assert len(env.log()) == 2


def test_below_threshold_without_state_writes_nothing(tmp_path):
    env = Env(tmp_path)
    _transcript(env.transcript, BELOW_TOKENS)
    _assert_silent(env.run())
    assert not env.state_file.exists()


# --- AC-4.5: fail open ---

def test_unknown_status_emits_nothing(tmp_path):
    env = Env(tmp_path)
    env.transcript.write_text('{"type": "user"}\n', encoding='utf-8')
    _assert_silent(env.run())
    _assert_silent(env.run(env.payload(transcript_path=str(tmp_path / 'missing.jsonl'))))
    assert not env.state_file.exists()


@pytest.mark.parametrize('raw', ['', 'not json', '[]', '{"session_id": 5}'])
def test_malformed_stdin_emits_nothing(tmp_path, raw):
    _assert_silent(Env(tmp_path).run(raw=raw))


def test_unknown_event_name_emits_nothing(tmp_path):
    env = Env(tmp_path)
    _assert_silent(env.run(env.payload('Stop')))


def test_unsafe_session_id_emits_nothing(tmp_path):
    env = Env(tmp_path)
    _assert_silent(env.run(env.payload(session_id='../escape')))
    assert not (tmp_path / 'escape.json').exists()


def test_unwritable_state_dir_emits_nothing(tmp_path):
    env = Env(tmp_path)
    env.data.write_text('a file, not a directory', encoding='utf-8')
    _assert_silent(env.run())


def test_corrupt_state_file_is_treated_as_empty(tmp_path):
    env = Env(tmp_path)
    env.state_file.parent.mkdir(parents=True)
    env.state_file.write_text('{broken', encoding='utf-8')
    assert json.loads(env.run().stdout) == {
        'hookSpecificOutput': {'hookEventName': 'UserPromptSubmit', 'additionalContext': SENTENCE}}
    assert env.state()['nudged'] == [THRESHOLD]


def test_provider_raising_on_import_emits_nothing(tmp_path):
    env = Env(tmp_path)
    scripts = tmp_path / 'scripts'
    shutil.copytree(SCRIPTS_DIR, str(scripts), ignore=shutil.ignore_patterns('__pycache__'))
    (scripts / 'lib' / 'context_status.py').write_text("raise RuntimeError('boom')\n")
    _assert_silent(env.run(script=str(scripts / 'context_nudge.py')))


# --- AC-4.6 and environment ---

def test_subagent_invocation_emits_nothing(tmp_path):
    env = Env(tmp_path)
    _assert_silent(env.run(env.payload('PostToolBatch', agent_id='agent-7')))
    assert not env.state_file.exists()


def test_missing_plugin_data_emits_nothing(tmp_path):
    _assert_silent(Env(tmp_path).run(data=False))


# --- housekeeping ---

def test_state_files_older_than_seven_days_are_removed(tmp_path):
    env = Env(tmp_path)
    state_dir = env.data / 'context-nudge'
    state_dir.mkdir(parents=True)
    old = state_dir / 'old-session.json'
    fresh = state_dir / 'fresh-session.json'
    for path in (old, fresh):
        path.write_text('{"nudged": [], "updated": "2026-01-01T00:00:00Z"}', encoding='utf-8')
    eight_days_ago = time.time() - 8 * 24 * 3600
    os.utime(str(old), (eight_days_ago, eight_days_ago))
    env.run()
    assert not old.exists()
    assert fresh.exists()
