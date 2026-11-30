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
