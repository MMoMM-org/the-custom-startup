"""Tests for the SessionStart context-bridge restore hook."""
import json
import os
import sys
import subprocess
import tempfile

SCRIPT = os.path.join(
    os.path.dirname(__file__),
    '../../plugins/tcs-helper/scripts/session_start_context_bridge.py',
)


def _env_with_temp_plugin_data(tmp):
    """Copy of the environment with CLAUDE_PLUGIN_DATA pointed into ``tmp``,
    so a restore never appends to the real outcome log."""
    env = dict(os.environ)
    env['CLAUDE_PLUGIN_DATA'] = os.path.join(tmp, 'data')
    return env


def _run(stdin_payload, project_path):
    return subprocess.run(
        [sys.executable, SCRIPT],
        input=stdin_payload,
        capture_output=True,
        text=True,
        env=_env_with_temp_plugin_data(project_path),
    )


def _write_checkpoint(project_path, body):
    claude_dir = os.path.join(project_path, '.claude')
    os.makedirs(claude_dir, exist_ok=True)
    path = os.path.join(claude_dir, '.session-checkpoint.md')
    with open(path, 'w', encoding='utf-8') as f:
        f.write(body)
    return path


def test_no_op_when_source_is_startup():
    with tempfile.TemporaryDirectory() as tmp:
        path = _write_checkpoint(tmp, '# untouched\n')
        payload = json.dumps({'source': 'startup', 'cwd': tmp})
        result = _run(payload, tmp)
        assert result.returncode == 0
        assert result.stdout == ''
        assert os.path.exists(path), 'checkpoint must be preserved on non-clear/compact'


def test_no_op_when_source_is_resume():
    with tempfile.TemporaryDirectory() as tmp:
        path = _write_checkpoint(tmp, '# untouched\n')
        payload = json.dumps({'source': 'resume', 'cwd': tmp})
        result = _run(payload, tmp)
        assert result.returncode == 0
        assert result.stdout == ''
        assert os.path.exists(path)


def test_silent_when_no_checkpoint_exists():
    with tempfile.TemporaryDirectory() as tmp:
        payload = json.dumps({'source': 'clear', 'cwd': tmp})
        result = _run(payload, tmp)
        assert result.returncode == 0
        assert result.stdout == ''


def test_restores_checkpoint_after_clear():
    with tempfile.TemporaryDirectory() as tmp:
        body = '---\nbranch: foo\n---\n# Where I left off\nediting frobnicator\n'
        path = _write_checkpoint(tmp, body)
        payload = json.dumps({'source': 'clear', 'cwd': tmp})
        result = _run(payload, tmp)
        assert result.returncode == 0
        assert 'Restored from context-bridge checkpoint' in result.stdout
        assert 'before /clear' in result.stdout
        assert '# Where I left off' in result.stdout
        assert 'editing frobnicator' in result.stdout
        # Checkpoint must be consumed (renamed) so it is not re-injected
        assert not os.path.exists(path)
        remaining = os.listdir(os.path.join(tmp, '.claude'))
        assert any(f.startswith('.session-checkpoint.consumed-') for f in remaining)


def test_restores_checkpoint_after_compact():
    with tempfile.TemporaryDirectory() as tmp:
        _write_checkpoint(tmp, '# body\n')
        payload = json.dumps({'source': 'compact', 'cwd': tmp})
        result = _run(payload, tmp)
        assert result.returncode == 0
        assert 'before /compact' in result.stdout
        assert '# body' in result.stdout


def test_malformed_stdin_does_not_crash():
    with tempfile.TemporaryDirectory() as tmp:
        result = subprocess.run(
            [sys.executable, SCRIPT],
            input='not-json-at-all',
            capture_output=True,
            text=True,
            env=_env_with_temp_plugin_data(tmp),
        )
    assert result.returncode == 0
    assert result.stdout == ''


def test_preserves_utf8_content():
    with tempfile.TemporaryDirectory() as tmp:
        body = '# 状態スナップショット — café ☕\n'
        _write_checkpoint(tmp, body)
        payload = json.dumps({'source': 'clear', 'cwd': tmp})
        result = _run(payload, tmp)
        assert result.returncode == 0
        assert '状態スナップショット' in result.stdout
        assert 'café ☕' in result.stdout


# --- spec 026 T2.3: writer-aware restore matrix ------------------------------

import importlib.util  # noqa: E402
from datetime import datetime, timedelta, timezone  # noqa: E402

import pytest  # noqa: E402

LOG_NAME = 'compaction-checkpoint.jsonl'
SKILL_PREAMBLE = (
    '**Restored from context-bridge checkpoint** (written before /{source}). '
    'Use this to pick up where the previous session left off when the user '
    'sends their next prompt; do not act on it unprompted.'
)
HOOK_PREAMBLE = (
    '**Restored from an automatic compaction checkpoint** (written {created}, '
    'trigger: {trigger}). It records where the previous session '
    "stood; use it when the user's next prompt needs it."
)


def _load_module():
    spec = importlib.util.spec_from_file_location('session_start_context_bridge', SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _checkpoint_lib():
    module = _load_module()
    return module._import_checkpoint()


def _stamp(delta):
    return (datetime.now(timezone.utc) - delta).strftime('%Y-%m-%dT%H:%M:%SZ')


def _hook_text(created=None, trigger='auto', body='# Session Checkpoint (automatic)\n\nnext: ship\n'):
    lines = ['---']
    if created is not None:
        lines.append('created: ' + created)
    lines += ['branch: feat/x', 'writer: hook', 'trigger: ' + trigger,
              'section_found: true', 'truncated: false', '---', '']
    return '\n'.join(lines) + body


def _isolated_env(tmp):
    env = dict(os.environ)
    env.update({
        'HOME': tmp,
        'GIT_CONFIG_GLOBAL': '/dev/null',
        'GIT_CONFIG_NOSYSTEM': '1',
        'CLAUDE_PLUGIN_DATA': os.path.join(tmp, 'data'),
    })
    return env


def _git_repo(tmp):
    repo = os.path.join(tmp, 'repo')
    os.makedirs(repo)
    init = subprocess.run(['git', '-C', repo, 'init', '-q'], capture_output=True,
                          env=_isolated_env(tmp))
    assert init.returncode == 0, init.stderr
    return repo


def _run_isolated(tmp, payload, cwd=None):
    return subprocess.run(
        [sys.executable, SCRIPT],
        input=payload,
        capture_output=True,
        text=True,
        env=_isolated_env(tmp),
        cwd=cwd or tmp,
    )


def _log_events(tmp):
    path = os.path.join(tmp, 'data', LOG_NAME)
    if not os.path.exists(path):
        return []
    with open(path, encoding='utf-8') as handle:
        return [json.loads(line) for line in handle if line.strip()]


def _claude_files(root):
    return sorted(os.listdir(os.path.join(root, '.claude')))


# decide(): one test per walkthrough row (SDD "Restore decision matrix")

NOW = datetime(2026, 12, 2, 10, 0, tzinfo=timezone.utc)


def _cp(meta):
    lib = _checkpoint_lib()
    return lib.Checkpoint(meta, 'body')


def test_decide_row1_hook_on_compact_is_skipped_after_compaction():
    decide = _load_module().decide
    cp = _cp({'writer': 'hook', 'created': '2026-12-02T09:00:00Z'})
    assert decide('compact', cp, NOW) == 'skipped-after-compaction'


def test_decide_row2_fresh_hook_on_clear_is_restored():
    decide = _load_module().decide
    cp = _cp({'writer': 'hook', 'created': '2026-12-02T09:00:00Z'})
    assert decide('clear', cp, NOW) == 'restored'


def test_decide_row3_old_hook_on_startup_is_expired():
    decide = _load_module().decide
    cp = _cp({'writer': 'hook', 'created': '2026-11-28T09:00:00Z'})
    assert decide('startup', cp, NOW) == 'expired'


def test_decide_row4_skill_file_on_compact_is_restored():
    decide = _load_module().decide
    assert decide('compact', _cp({'branch': 'x'}), NOW) == 'restored'


def test_decide_row5_skill_file_on_startup_is_skipped_source():
    decide = _load_module().decide
    assert decide('startup', _cp({}), NOW) == 'skipped-source'


def test_decide_row6_hook_without_created_on_clear_is_expired():
    decide = _load_module().decide
    assert decide('clear', _cp({'writer': 'hook'}), NOW) == 'expired'


@pytest.mark.parametrize('source', ['resume', 'fork'])
@pytest.mark.parametrize('meta', [{'writer': 'hook', 'created': '2026-12-02T09:00:00Z'}, {}])
def test_decide_row7_resume_and_fork_are_skipped_source(source, meta):
    decide = _load_module().decide
    assert decide(source, _cp(meta), NOW) == 'skipped-source'


def test_decide_no_file_is_none():
    assert _load_module().decide('clear', None, NOW) == 'none'


def test_decide_expiry_boundary_is_exclusive():
    decide = _load_module().decide
    edge = (NOW - timedelta(seconds=3 * 24 * 3600)).strftime('%Y-%m-%dT%H:%M:%SZ')
    past = (NOW - timedelta(seconds=3 * 24 * 3600 + 1)).strftime('%Y-%m-%dT%H:%M:%SZ')
    assert decide('clear', _cp({'writer': 'hook', 'created': edge}), NOW) == 'restored'
    assert decide('clear', _cp({'writer': 'hook', 'created': past}), NOW) == 'expired'


# effects: subprocess runs against an isolated git repository

def test_hook_file_on_compact_stays_and_prints_nothing():
    with tempfile.TemporaryDirectory() as tmp:
        repo = _git_repo(tmp)
        path = _write_checkpoint(repo, _hook_text(created=_stamp(timedelta(hours=1))))
        result = _run_isolated(tmp, json.dumps({'source': 'compact', 'cwd': repo}))
        assert result.returncode == 0
        assert result.stdout == ''
        assert os.path.exists(path)
        events = _log_events(tmp)
        assert [e['outcome'] for e in events] == ['skipped-after-compaction']
        assert events[0]['event'] == 'restore'
        assert events[0]['source'] == 'compact'
        assert events[0]['writer'] == 'hook'


@pytest.mark.parametrize('source', ['clear', 'startup'])
def test_fresh_hook_file_is_restored_with_automatic_preamble(source):
    with tempfile.TemporaryDirectory() as tmp:
        repo = _git_repo(tmp)
        created = _stamp(timedelta(hours=1))
        text = _hook_text(created=created, trigger='auto')
        path = _write_checkpoint(repo, text)
        result = _run_isolated(tmp, json.dumps({'source': source, 'cwd': repo}))
        assert result.returncode == 0
        expected = HOOK_PREAMBLE.format(created=created, trigger='auto') + '\n\n' + text
        assert result.stdout.rstrip('\n') == expected.rstrip('\n')
        assert 'context-bridge checkpoint' not in result.stdout
        assert not os.path.exists(path)
        assert any(f.startswith('.session-checkpoint.consumed-') for f in _claude_files(repo))
        events = _log_events(tmp)
        assert len(events) == 1
        event = events[0]
        assert event['outcome'] == 'restored'
        assert event['source'] == source
        assert event['writer'] == 'hook'
        assert os.path.realpath(event['repo']) == os.path.realpath(repo)
        assert 3000 < event['age_seconds'] < 4000


def test_hook_preamble_defaults_missing_trigger_to_unknown():
    with tempfile.TemporaryDirectory() as tmp:
        repo = _git_repo(tmp)
        created = _stamp(timedelta(hours=1))
        text = '---\ncreated: {}\nwriter: hook\n---\nbody\n'.format(created)
        _write_checkpoint(repo, text)
        result = _run_isolated(tmp, json.dumps({'source': 'clear', 'cwd': repo}))
        assert HOOK_PREAMBLE.format(created=created, trigger='unknown') in result.stdout


@pytest.mark.parametrize('created', [_stamp(timedelta(days=4)), None])
@pytest.mark.parametrize('source', ['clear', 'startup'])
def test_old_or_undated_hook_file_expires_silently(created, source):
    with tempfile.TemporaryDirectory() as tmp:
        repo = _git_repo(tmp)
        path = _write_checkpoint(repo, _hook_text(created=created))
        result = _run_isolated(tmp, json.dumps({'source': source, 'cwd': repo}))
        assert result.returncode == 0
        assert result.stdout == ''
        assert not os.path.exists(path)
        files = _claude_files(repo)
        assert any(f.startswith('.session-checkpoint.expired-') for f in files)
        assert not any(f.startswith('.session-checkpoint.consumed-') for f in files)
        events = _log_events(tmp)
        assert [e['outcome'] for e in events] == ['expired']


@pytest.mark.parametrize('source', ['clear', 'compact'])
def test_skill_file_is_restored_with_todays_preamble(source):
    with tempfile.TemporaryDirectory() as tmp:
        repo = _git_repo(tmp)
        text = '---\ncreated: 2020-01-01T00:00:00Z\nbranch: foo\n---\n# Where I left off\n'
        path = _write_checkpoint(repo, text)
        result = _run_isolated(tmp, json.dumps({'source': source, 'cwd': repo}))
        assert result.returncode == 0
        assert result.stdout == SKILL_PREAMBLE.format(source=source) + '\n\n' + text + '\n'
        assert not os.path.exists(path)
        assert any(f.startswith('.session-checkpoint.consumed-') for f in _claude_files(repo))
        events = _log_events(tmp)
        assert [(e['outcome'], e['writer']) for e in events] == [('restored', 'skill')]


def test_skill_file_on_startup_is_untouched():
    with tempfile.TemporaryDirectory() as tmp:
        repo = _git_repo(tmp)
        text = '# skill checkpoint\n'
        path = _write_checkpoint(repo, text)
        result = _run_isolated(tmp, json.dumps({'source': 'startup', 'cwd': repo}))
        assert result.returncode == 0
        assert result.stdout == ''
        with open(path, encoding='utf-8') as handle:
            assert handle.read() == text
        assert _claude_files(repo) == ['.session-checkpoint.md']
        assert [e['outcome'] for e in _log_events(tmp)] == ['skipped-source']


@pytest.mark.parametrize('source', ['resume', 'fork'])
@pytest.mark.parametrize('hook', [True, False])
def test_resume_and_fork_restore_nothing(source, hook):
    with tempfile.TemporaryDirectory() as tmp:
        repo = _git_repo(tmp)
        text = _hook_text(created=_stamp(timedelta(hours=1))) if hook else '# skill\n'
        path = _write_checkpoint(repo, text)
        result = _run_isolated(tmp, json.dumps({'source': source, 'cwd': repo}))
        assert result.returncode == 0
        assert result.stdout == ''
        with open(path, encoding='utf-8') as handle:
            assert handle.read() == text
        assert [e['outcome'] for e in _log_events(tmp)] == ['skipped-source']


def test_session_in_subdirectory_finds_checkpoint_at_git_root():
    with tempfile.TemporaryDirectory() as tmp:
        repo = _git_repo(tmp)
        sub = os.path.join(repo, 'src', 'deep')
        os.makedirs(sub)
        path = _write_checkpoint(repo, _hook_text(created=_stamp(timedelta(hours=1))))
        result = _run_isolated(tmp, json.dumps({'source': 'clear', 'cwd': sub}))
        assert result.returncode == 0
        assert 'automatic compaction checkpoint' in result.stdout
        assert not os.path.exists(path)
        assert not os.path.exists(os.path.join(sub, '.claude'))
        events = _log_events(tmp)
        assert os.path.realpath(events[0]['repo']) == os.path.realpath(repo)


def test_missing_cwd_falls_back_to_process_cwd():
    with tempfile.TemporaryDirectory() as tmp:
        repo = _git_repo(tmp)
        _write_checkpoint(repo, '# skill\n')
        result = _run_isolated(tmp, json.dumps({'source': 'clear'}), cwd=repo)
        assert result.returncode == 0
        assert '# skill' in result.stdout


def test_no_checkpoint_is_not_logged():
    with tempfile.TemporaryDirectory() as tmp:
        repo = _git_repo(tmp)
        result = _run_isolated(tmp, json.dumps({'source': 'clear', 'cwd': repo}))
        assert result.returncode == 0
        assert result.stdout == ''
        assert _log_events(tmp) == []


@pytest.mark.parametrize('payload', [
    'not-json-at-all',
    '',
    '[1, 2]',
    json.dumps({'cwd': '.'}),
    json.dumps({'source': 'bogus', 'cwd': '.'}),
    json.dumps({'source': None, 'cwd': '.'}),
])
def test_malformed_or_unknown_source_touches_nothing(payload):
    with tempfile.TemporaryDirectory() as tmp:
        repo = _git_repo(tmp)
        payload = payload.replace('"."', json.dumps(repo))
        text = _hook_text(created=_stamp(timedelta(hours=1)))
        path = _write_checkpoint(repo, text)
        # A git shim on PATH records any git call the hook makes.
        shim_dir = os.path.join(tmp, 'shim')
        os.makedirs(shim_dir)
        marker = os.path.join(tmp, 'git-called')
        shim = os.path.join(shim_dir, 'git')
        with open(shim, 'w') as handle:
            handle.write('#!/bin/sh\ntouch "{}"\nexit 1\n'.format(marker))
        os.chmod(shim, 0o755)
        env = _isolated_env(tmp)
        env['PATH'] = shim_dir + os.pathsep + env.get('PATH', '')
        result = subprocess.run([sys.executable, SCRIPT], input=payload, capture_output=True,
                                text=True, env=env, cwd=repo)
        assert result.returncode == 0
        assert result.stdout == ''
        assert not os.path.exists(marker), 'hook must not call git for unknown source'
        with open(path, encoding='utf-8') as handle:
            assert handle.read() == text
        assert _claude_files(repo) == ['.session-checkpoint.md']
        assert not os.path.exists(os.path.join(tmp, 'data'))


# --- spec 026 AC-7.3: a failing restore step still exits 0 --------------------
# In-process: the script runs as __main__ via runpy, so `sys.exit(0)` after
# main() is part of what is checked. The hook reaches lib.checkpoint through
# `from lib import checkpoint`, i.e. the module cached in sys.modules, so
# patching attributes on that module object is what the hook sees.

import io  # noqa: E402
import runpy  # noqa: E402


class _Boom:
    """Callable that records its calls and raises."""

    def __init__(self):
        self.calls = 0

    def __call__(self, *_args, **_kwargs):
        self.calls += 1
        raise OSError('injected restore failure')


@pytest.fixture
def restore_setup(tmp_path, monkeypatch):
    """Fresh hook checkpoint in an isolated git repo, stdin set to `clear`."""
    tmp = str(tmp_path)
    for key, value in _isolated_env(tmp).items():
        monkeypatch.setenv(key, value)
    repo = _git_repo(tmp)
    path = _write_checkpoint(repo, _hook_text(created=_stamp(timedelta(hours=1))))
    monkeypatch.setattr(sys, 'stdin', io.StringIO(json.dumps({'source': 'clear', 'cwd': repo})))
    return {'lib': _checkpoint_lib(), 'path': path}


def _run_as_main(init_globals=None):
    with pytest.raises(SystemExit) as exit_info:
        runpy.run_path(SCRIPT, init_globals=init_globals, run_name='__main__')
    return exit_info.value.code


def test_read_checkpoint_raising_still_exits_0(restore_setup, monkeypatch, capsys):
    boom = _Boom()
    monkeypatch.setattr(restore_setup['lib'], 'read_checkpoint', boom)
    assert _run_as_main() == 0
    assert boom.calls == 1
    out = capsys.readouterr().out
    assert out == ''
    assert 'Traceback' not in out
    assert os.path.exists(restore_setup['path'])


def test_content_read_failing_still_exits_0(restore_setup, capsys):
    # Only the hook's own open() of the checkpoint fails; read_checkpoint in
    # lib.checkpoint keeps the real builtin, so the decision is still 'restored'.
    target = os.path.realpath(restore_setup['path'])
    failed = []

    def failing_open(file, *args, **kwargs):
        if os.path.realpath(str(file)) == target:
            failed.append(file)
            raise PermissionError('injected content read failure')
        return open(file, *args, **kwargs)

    assert _run_as_main(init_globals={'open': failing_open}) == 0
    assert len(failed) == 1, 'the restore branch must reach the content read'
    out = capsys.readouterr().out
    assert out == ''
    assert 'Traceback' not in out
    assert os.path.exists(restore_setup['path'])


def test_rename_aside_raising_after_print_still_exits_0(restore_setup, monkeypatch, capsys):
    boom = _Boom()
    monkeypatch.setattr(restore_setup['lib'], 'rename_aside', boom)
    assert _run_as_main() == 0
    assert boom.calls == 1
    out = capsys.readouterr().out
    # The preamble and content were printed before the rename failed; that is
    # acceptable. What matters is the exit code and no traceback.
    assert out.startswith('**Restored from an automatic compaction checkpoint**')
    assert 'Traceback' not in out
