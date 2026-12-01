"""Tests for lib/checkpoint.py — switch, root and git helpers (spec 026 T1.1)."""
import os
import subprocess
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '../../plugins/tcs-helper/scripts'))
from lib.checkpoint import (  # noqa: E402
    checkpoint_path,
    current_branch,
    enabled,
    in_git_repo,
    is_ignored,
    repo_root,
)


GIT_ENV = dict(os.environ, GIT_CONFIG_GLOBAL='/dev/null', GIT_CONFIG_NOSYSTEM='1')


def _git(repo, *args):
    return subprocess.run(
        ['git', '-C', str(repo)] + list(args),
        env=GIT_ENV, capture_output=True, text=True, timeout=10,
    )


@pytest.fixture
def git_repo(tmp_path, monkeypatch):
    monkeypatch.setenv('GIT_CONFIG_GLOBAL', '/dev/null')
    monkeypatch.setenv('GIT_CONFIG_NOSYSTEM', '1')
    repo = tmp_path / 'repo'
    repo.mkdir()
    init = _git(repo, 'init', '-q', '-b', 'main')
    assert init.returncode == 0, init.stderr
    assert (repo / '.git').is_dir()
    assert _git(repo, 'config', 'user.name', 'Test').returncode == 0
    assert _git(repo, 'config', 'user.email', 'test@example.com').returncode == 0
    return repo


@pytest.fixture
def outside_git(tmp_path, monkeypatch):
    """A directory with no git repository above it inside tmp_path."""
    monkeypatch.setenv('GIT_CEILING_DIRECTORIES', str(tmp_path))
    plain = tmp_path / 'plain'
    plain.mkdir()
    return plain


def _commit(repo):
    (repo / 'README.md').write_text('x\n')
    assert _git(repo, 'add', 'README.md').returncode == 0
    result = _git(repo, 'commit', '-q', '-m', 'init')
    assert result.returncode == 0, result.stderr


def _same(a, b):
    return os.path.realpath(str(a)) == os.path.realpath(str(b))


# --- switch -----------------------------------------------------------------

@pytest.fixture
def home(tmp_path, monkeypatch):
    home_dir = tmp_path / 'home'
    (home_dir / '.claude').mkdir(parents=True)
    monkeypatch.setenv('HOME', str(home_dir))
    return home_dir


@pytest.fixture
def root(tmp_path):
    root_dir = tmp_path / 'proj'
    (root_dir / '.claude').mkdir(parents=True)
    return root_dir


def _write_global(home, text):
    (home / '.claude' / 'startup.toml').write_text(text)


def _write_repo(root, text):
    (root / '.claude' / 'startup.toml').write_text(text)


def test_switch_off_when_no_config_files(home, root):
    assert enabled(str(root)) is False


def test_switch_on_when_global_true_and_repo_absent(home, root):
    _write_global(home, '[tcs]\ncompaction_checkpoint = true\n')
    assert enabled(str(root)) is True


def test_repo_false_overrides_global_true(home, root):
    _write_global(home, '[tcs]\ncompaction_checkpoint = true\n')
    _write_repo(root, '[tcs]\ncompaction_checkpoint = false\n')
    assert enabled(str(root)) is False


def test_switch_on_when_repo_true_and_global_absent(home, root):
    _write_repo(root, '[tcs]\ncompaction_checkpoint = true\n')
    assert enabled(str(root)) is True


def test_repo_file_without_key_falls_through_to_global(home, root):
    _write_repo(root, '[tcs]\nother = "x"\n')
    _write_global(home, '[tcs]\ncompaction_checkpoint = true\n')
    assert enabled(str(root)) is True


def test_key_in_another_section_is_ignored(home, root):
    _write_repo(root, '[other]\ncompaction_checkpoint = true\n\n[tcs]\nfoo = 1\n')
    assert enabled(str(root)) is False


def test_key_before_any_section_is_ignored(home, root):
    _write_repo(root, 'compaction_checkpoint = true\n')
    assert enabled(str(root)) is False


def test_comments_and_whitespace_are_tolerated(home, root):
    _write_repo(
        root,
        '# leading comment\n\n  [ tcs ]  # section comment\n'
        '# compaction_checkpoint = false\n'
        '   compaction_checkpoint   =   true   # trailing comment\n',
    )
    assert enabled(str(root)) is True


@pytest.mark.parametrize('value', ['"true"', "'true'", '1', 'yes', 'True', 'on', ''])
def test_non_boolean_value_means_off(home, root, value):
    _write_global(home, '[tcs]\ncompaction_checkpoint = true\n')
    _write_repo(root, '[tcs]\ncompaction_checkpoint = {}\n'.format(value))
    assert enabled(str(root)) is False


def test_undecodable_bytes_mean_off_without_exception(home, root):
    _write_global(home, '[tcs]\ncompaction_checkpoint = true\n')
    (root / '.claude' / 'startup.toml').write_bytes(
        b'[tcs]\ncompaction_checkpoint = true\n# \xff\xfe\xfa\n'
    )
    assert enabled(str(root)) is False


def test_unreadable_file_means_off_without_exception(home, root):
    _write_global(home, '[tcs]\ncompaction_checkpoint = true\n')
    # A directory where the file should be: open() fails regardless of uid.
    (root / '.claude' / 'startup.toml').mkdir()
    assert enabled(str(root)) is False


@pytest.mark.skipif(
    not hasattr(os, 'geteuid') or os.geteuid() == 0,
    reason='permission bits do not stop root',
)
def test_permission_denied_means_off_without_exception(home, root):
    _write_repo(root, '[tcs]\ncompaction_checkpoint = true\n')
    target = root / '.claude' / 'startup.toml'
    target.chmod(0)
    try:
        assert enabled(str(root)) is False
    finally:
        target.chmod(0o644)


def test_enabled_with_none_root_is_off(home):
    assert enabled(None) is False


# --- root and repository checks ---------------------------------------------

def test_repo_root_returns_toplevel_from_subdirectory(git_repo):
    sub = git_repo / 'a' / 'b'
    sub.mkdir(parents=True)
    assert _same(repo_root(str(sub)), git_repo)


def test_repo_root_outside_git_returns_cwd(outside_git):
    assert _same(repo_root(str(outside_git)), outside_git)


def test_repo_root_missing_directory_returns_none(tmp_path):
    assert repo_root(str(tmp_path / 'does-not-exist')) is None


def test_in_git_repo_true_inside_repository(git_repo):
    assert in_git_repo(str(git_repo)) is True


def test_in_git_repo_false_outside_git(outside_git):
    assert in_git_repo(str(outside_git)) is False


def test_in_git_repo_false_for_missing_directory(tmp_path):
    assert in_git_repo(str(tmp_path / 'missing')) is False


def test_checkpoint_path_is_under_dot_claude(tmp_path):
    assert checkpoint_path(str(tmp_path)) == os.path.join(
        str(tmp_path), '.claude', '.session-checkpoint.md'
    )


# --- ignore check -----------------------------------------------------------

def test_is_ignored_true_for_path_under_ignore_rule(git_repo):
    (git_repo / '.gitignore').write_text('.claude/.session-checkpoint.md\n')
    path = checkpoint_path(str(git_repo))
    assert is_ignored(str(git_repo), path) is True


def test_is_ignored_false_without_rule(git_repo):
    path = checkpoint_path(str(git_repo))
    assert is_ignored(str(git_repo), path) is False


def test_is_ignored_false_outside_git(outside_git):
    path = checkpoint_path(str(outside_git))
    assert is_ignored(str(outside_git), path) is False


def test_is_ignored_false_when_git_not_on_path(git_repo, tmp_path, monkeypatch):
    (git_repo / '.gitignore').write_text('.claude/.session-checkpoint.md\n')
    empty_bin = tmp_path / 'empty-bin'
    empty_bin.mkdir()
    monkeypatch.setenv('PATH', str(empty_bin))
    assert is_ignored(str(git_repo), checkpoint_path(str(git_repo))) is False


# --- branch -----------------------------------------------------------------

def test_current_branch_returns_branch_name(git_repo):
    _commit(git_repo)
    assert _git(git_repo, 'checkout', '-q', '-b', 'feat/x').returncode == 0
    assert current_branch(str(git_repo)) == 'feat/x'


def test_current_branch_none_on_detached_head(git_repo):
    _commit(git_repo)
    assert _git(git_repo, 'checkout', '-q', '--detach').returncode == 0
    assert current_branch(str(git_repo)) is None


def test_current_branch_none_outside_git(outside_git):
    assert current_branch(str(outside_git)) is None


# --- checkpoint file model (T1.2) -------------------------------------------

from datetime import datetime, timedelta, timezone  # noqa: E402

import lib.checkpoint as checkpoint_module  # noqa: E402
from lib.checkpoint import (  # noqa: E402
    INSTRUCTIONS,
    age_seconds,
    extract_section,
    read_checkpoint,
    rename_aside,
    render,
    write_atomic,
    writer_of,
)

# Frontmatter as the /context-bridge skill writes it (context-bridge/SKILL.md).
SKILL_CHECKPOINT = (
    '---\n'
    'created: 2026-11-30T10:00:00Z\n'
    'branch: feat/x\n'
    'recommendation: compact\n'
    'recommendation_reason: spec phase done, context noisy\n'
    '---\n'
    '\n'
    '# Session Checkpoint\n'
    '\n'
    '## Where I left off\n'
    'Halfway through T1.2.\n'
)

NOW = datetime(2026, 11, 30, 12, 0, 0, tzinfo=timezone.utc)


def _write_cp(tmp_path, text):
    path = tmp_path / '.session-checkpoint.md'
    path.write_text(text, encoding='utf-8')
    return str(path)


def _cp_with_created(tmp_path, created):
    return read_checkpoint(_write_cp(tmp_path, '---\ncreated: {}\n---\nbody\n'.format(created)))


def test_read_checkpoint_parses_skill_frontmatter(tmp_path):
    cp = read_checkpoint(_write_cp(tmp_path, SKILL_CHECKPOINT))
    assert cp.meta == {
        'created': '2026-11-30T10:00:00Z',
        'branch': 'feat/x',
        'recommendation': 'compact',
        'recommendation_reason': 'spec phase done, context noisy',
    }
    assert cp.body.startswith('\n# Session Checkpoint\n')
    assert cp.body.endswith('Halfway through T1.2.\n')


def test_read_checkpoint_missing_file_is_none(tmp_path):
    assert read_checkpoint(str(tmp_path / 'absent.md')) is None


def test_read_checkpoint_unreadable_path_is_none(tmp_path):
    assert read_checkpoint(str(tmp_path)) is None


def test_read_checkpoint_without_frontmatter_keeps_whole_file_as_body(tmp_path):
    cp = read_checkpoint(_write_cp(tmp_path, '# body\n'))
    assert cp.meta == {}
    assert cp.body == '# body\n'


def test_writer_of_hook_only_for_writer_hook(tmp_path):
    hook = read_checkpoint(_write_cp(tmp_path, '---\nwriter: hook\n---\nx\n'))
    assert writer_of(hook) == 'hook'


@pytest.mark.parametrize('text', [
    SKILL_CHECKPOINT,
    '---\nwriter: skill\n---\nx\n',
    '---\nwriter: other\n---\nx\n',
    '# no frontmatter\n',
])
def test_writer_of_is_skill_for_absent_or_other_writer(tmp_path, text):
    assert writer_of(read_checkpoint(_write_cp(tmp_path, text))) == 'skill'


@pytest.mark.parametrize('created', ['2026-11-30T10:00:00Z', '2026-11-30T10:00:00+00:00'])
def test_age_seconds_accepts_z_and_offset_forms(tmp_path, created):
    assert age_seconds(_cp_with_created(tmp_path, created), NOW) == 7200.0


def test_age_seconds_reads_what_render_writes(tmp_path):
    text = render({'writer': 'hook', 'trigger': 'auto', 'branch': 'b', 'section_found': True}, 'x')
    age = age_seconds(read_checkpoint(_write_cp(tmp_path, text)), datetime.now(timezone.utc))
    assert age is not None and 0 <= age < 60


def test_age_seconds_naive_created_is_treated_as_utc(tmp_path):
    assert age_seconds(_cp_with_created(tmp_path, '2026-11-30T11:00:00'), NOW) == 3600.0


@pytest.mark.parametrize('created', ['garbage', '', '2026-13-45T99:00:00Z'])
def test_age_seconds_none_for_garbage(tmp_path, created):
    assert age_seconds(_cp_with_created(tmp_path, created), NOW) is None


def test_age_seconds_none_when_created_missing(tmp_path):
    assert age_seconds(read_checkpoint(_write_cp(tmp_path, '# body\n')), NOW) is None


def test_extract_section_takes_last_heading_and_drops_summary_tag():
    summary = (
        '<analysis>\nI will end with:\n## Session checkpoint\n- draft\n</analysis>\n'
        '<summary>\nWork summary.\n\n## Session checkpoint\n- Branch: feat/x\n'
        '- Next step: run tests\n</summary>\ntrailing junk\n'
    )
    assert extract_section(summary) == (
        '## Session checkpoint\n- Branch: feat/x\n- Next step: run tests'
    )


def test_extract_section_allows_trailing_whitespace_on_heading():
    assert extract_section('intro\n## Session checkpoint   \n- a\n') == '## Session checkpoint   \n- a'


def test_extract_section_ignores_heading_with_other_text():
    assert extract_section('## Session checkpoints\n- a\n## Session checkpoint notes\n') is None


def test_extract_section_none_when_absent():
    assert extract_section('just a summary\n') is None


def _render(section_found=True, body='## Session checkpoint\n- a', branch='feat/x'):
    meta = {'writer': 'hook', 'trigger': 'manual', 'branch': branch, 'section_found': section_found}
    return render(meta, body)


def test_render_emits_frontmatter_heading_and_body(tmp_path):
    text = _render()
    lines = text.split('\n')
    assert lines[0] == '---'
    assert lines[1].startswith('created: ')
    assert lines[1].endswith('Z')
    datetime.strptime(lines[1][len('created: '):], '%Y-%m-%dT%H:%M:%SZ')
    assert lines[2:8] == [
        'branch: feat/x', 'writer: hook', 'trigger: manual',
        'section_found: true', 'truncated: false', '---',
    ]
    assert '\n# Session Checkpoint (automatic)\n\n## Session checkpoint\n- a' in text
    assert 'Checkpoint section missing' not in text
    assert 'Truncated' not in text
    cp = read_checkpoint(_write_cp(tmp_path, text))
    assert writer_of(cp) == 'hook'
    assert cp.meta['section_found'] == 'true'


def test_render_none_branch_writes_empty_value():
    assert '\nbranch: \n' in _render(branch=None)


def test_render_fallback_note_when_section_missing():
    text = _render(section_found=False, body='Full summary.')
    assert 'section_found: false\n' in text
    assert (
        '# Session Checkpoint (automatic)\n\n'
        '_Checkpoint section missing; full compaction summary follows._\n\nFull summary.'
    ) in text


def test_render_caps_body_at_9000_chars_with_note():
    body = 'a' * 11999 + 'b'
    text = _render(section_found=False, body=body)
    assert 'truncated: true\n' in text
    assert 'a' * 9000 in text
    assert 'a' * 9001 not in text
    assert text.rstrip('\n').endswith(
        '# Session Checkpoint (automatic)\n\n'
        '_Checkpoint section missing; full compaction summary follows._\n\n'
        + 'a' * 9000 + '\n\n_Truncated to fit the restore limit._'
    )


def test_render_body_of_exactly_9000_is_not_truncated():
    text = _render(body='a' * 9000)
    assert 'truncated: false\n' in text
    assert 'Truncated' not in text


def test_write_atomic_writes_checkpoint(tmp_path):
    assert write_atomic(str(tmp_path), 'new\n') is True
    assert (tmp_path / '.claude' / '.session-checkpoint.md').read_bytes() == b'new\n'
    assert os.listdir(str(tmp_path / '.claude')) == ['.session-checkpoint.md']


def test_write_atomic_replace_failure_keeps_old_file(tmp_path, monkeypatch):
    target = tmp_path / '.claude' / '.session-checkpoint.md'
    target.parent.mkdir()
    target.write_bytes(b'old \xc3\xa4\n')

    def failing_replace(src, dst):
        raise OSError('injected')

    monkeypatch.setattr(checkpoint_module.os, 'replace', failing_replace)
    assert write_atomic(str(tmp_path), 'new\n') is False
    assert target.read_bytes() == b'old \xc3\xa4\n'
    assert os.listdir(str(tmp_path / '.claude')) == ['.session-checkpoint.md']


def test_write_atomic_returns_false_when_root_is_a_file(tmp_path):
    blocker = tmp_path / 'file'
    blocker.write_text('x')
    assert write_atomic(str(blocker), 'new\n') is False


@pytest.mark.parametrize('kind', ['consumed', 'expired'])
def test_rename_aside_moves_file_to_timestamped_name(tmp_path, kind):
    path = _write_cp(tmp_path, 'x\n')
    assert rename_aside(path, kind) is None
    names = os.listdir(str(tmp_path))
    assert len(names) == 1
    prefix = '.session-checkpoint.{}-'.format(kind)
    assert names[0].startswith(prefix) and names[0].endswith('.md')
    datetime.strptime(names[0][len(prefix):-len('.md')], '%Y%m%d-%H%M%S')


def test_rename_aside_swallows_errors(tmp_path):
    assert rename_aside(str(tmp_path / 'absent.md'), 'consumed') is None
    assert rename_aside(None, 'expired') is None


def test_instructions_name_all_six_items():
    for item in ('Branch', 'Spec', 'Open todos', 'Decisions', 'Active files', 'Next step'):
        assert item in INSTRUCTIONS
    assert '## Session checkpoint' in INSTRUCTIONS


def test_instructions_state_empty_items_and_are_additional():
    lowered = INSTRUCTIONS.lower()
    assert "'none'" in lowered
    assert 'in addition to any other instructions' in lowered


def test_instructions_are_plain_text_under_limit():
    assert not INSTRUCTIONS.lstrip().startswith('{')
    assert 0 < len(INSTRUCTIONS) < 10000


# --- T1.3: outcome log (ADR-8) ----------------------------------------------

import json  # noqa: E402

from lib.checkpoint import LOG_FILENAME, log_outcome  # noqa: E402

LONG_SUMMARY = 'conversation text ' * 500


def _log_lines(directory):
    return (directory / LOG_FILENAME).read_text(encoding='utf-8').splitlines()


def test_log_outcome_appends_one_json_line_with_fields(tmp_path, monkeypatch, capfd):
    data = tmp_path / 'plugin-data'
    monkeypatch.setenv('CLAUDE_PLUGIN_DATA', str(data))
    log_outcome({'event': 'save', 'repo': '/r', 'outcome': 'written',
                 'trigger': 'auto', 'truncated': False})
    lines = _log_lines(data)
    assert len(lines) == 1
    record = json.loads(lines[0])
    assert record['event'] == 'save'
    assert record['repo'] == '/r'
    assert record['outcome'] == 'written'
    assert record['trigger'] == 'auto'
    assert record['truncated'] is False
    datetime.strptime(record['ts'], '%Y-%m-%dT%H:%M:%SZ')
    err = capfd.readouterr().err
    assert err.count('\n') == 1
    assert err == '[tcs-helper] compaction-checkpoint: save written\n'


def test_log_outcome_appends_not_overwrites(tmp_path, monkeypatch):
    monkeypatch.setenv('CLAUDE_PLUGIN_DATA', str(tmp_path))
    log_outcome({'event': 'save', 'repo': '/r', 'outcome': 'written'})
    log_outcome({'event': 'restore', 'repo': '/r', 'outcome': 'restored',
                 'source': 'compact', 'writer': 'hook', 'age_seconds': 12.5})
    lines = _log_lines(tmp_path)
    assert len(lines) == 2
    second = json.loads(lines[1])
    assert second['source'] == 'compact'
    assert second['writer'] == 'hook'
    assert second['age_seconds'] == 12.5


def test_log_outcome_stderr_carries_note(tmp_path, monkeypatch, capfd):
    monkeypatch.setenv('CLAUDE_PLUGIN_DATA', str(tmp_path))
    log_outcome({'event': 'save', 'repo': '/r', 'outcome': 'skipped-not-ignored'},
                note='add .claude/.session-checkpoint.md to .gitignore')
    err = capfd.readouterr().err
    assert err.count('\n') == 1
    assert err == ('[tcs-helper] compaction-checkpoint: save skipped-not-ignored: '
                   'add .claude/.session-checkpoint.md to .gitignore\n')
    assert 'note' not in json.loads(_log_lines(tmp_path)[0])


def test_log_outcome_without_variable_writes_no_file_but_stderr(tmp_path, monkeypatch, capfd):
    monkeypatch.delenv('CLAUDE_PLUGIN_DATA', raising=False)
    monkeypatch.chdir(tmp_path)
    assert log_outcome({'event': 'save', 'repo': '/r', 'outcome': 'skipped-off'},
                       note='hint') is None
    assert list(tmp_path.iterdir()) == []
    assert capfd.readouterr().err == '[tcs-helper] compaction-checkpoint: save skipped-off: hint\n'


def test_log_outcome_empty_variable_writes_no_file(tmp_path, monkeypatch, capfd):
    monkeypatch.setenv('CLAUDE_PLUGIN_DATA', '')
    monkeypatch.chdir(tmp_path)
    log_outcome({'event': 'save', 'repo': '/r', 'outcome': 'failed'})
    assert list(tmp_path.iterdir()) == []
    assert capfd.readouterr().err.count('\n') == 1


def test_log_outcome_unwritable_directory_is_ignored(tmp_path, monkeypatch, capfd):
    blocker = tmp_path / 'not-a-dir'
    blocker.write_text('x')
    monkeypatch.setenv('CLAUDE_PLUGIN_DATA', str(blocker / 'sub'))
    assert log_outcome({'event': 'save', 'repo': '/r', 'outcome': 'written'}) is None
    assert blocker.read_text() == 'x'
    assert capfd.readouterr().err.count('\n') == 1


def test_log_outcome_drops_disallowed_keys_and_values(tmp_path, monkeypatch, capfd):
    monkeypatch.setenv('CLAUDE_PLUGIN_DATA', str(tmp_path))
    log_outcome({'event': 'save', 'repo': '/r', 'outcome': 'written',
                 'compact_summary': LONG_SUMMARY, 'body': LONG_SUMMARY,
                 'trigger': ['auto'], 'ts': 'forged'})
    line = _log_lines(tmp_path)[0]
    record = json.loads(line)
    assert set(record) == {'ts', 'event', 'repo', 'outcome'}
    assert record['ts'] != 'forged'
    assert 'conversation text' not in line
    assert 'conversation text' not in capfd.readouterr().err


def test_log_outcome_keeps_non_ascii_unescaped(tmp_path, monkeypatch):
    monkeypatch.setenv('CLAUDE_PLUGIN_DATA', str(tmp_path))
    log_outcome({'event': 'save', 'repo': '/Users/jürgen/r', 'outcome': 'written'})
    assert '/Users/jürgen/r' in _log_lines(tmp_path)[0]


def test_log_outcome_never_raises_on_bad_event(monkeypatch, capfd):
    monkeypatch.delenv('CLAUDE_PLUGIN_DATA', raising=False)
    assert log_outcome(None) is None
    assert log_outcome({}) is None
