"""Tests for lib/tcs_config.py — the shared ``[tcs]`` reader (spec 027 T1.1, ADR-8)."""
import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '../../plugins/tcs-helper/scripts'))
from lib import checkpoint  # noqa: E402
from lib.tcs_config import read_tcs_bool, read_tcs_int, read_tcs_value  # noqa: E402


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


# --- read_tcs_value -----------------------------------------------------------

def test_value_none_when_no_config_files(home, root):
    assert read_tcs_value(str(root), 'context_nudge') is None


def test_value_from_global_when_repo_file_missing(home, root):
    _write_global(home, '[tcs]\ncontext_nudge = 80\n')
    assert read_tcs_value(str(root), 'context_nudge') == '80'


def test_repo_value_wins_over_global(home, root):
    _write_global(home, '[tcs]\ncontext_nudge = 80\n')
    _write_repo(root, '[tcs]\ncontext_nudge = 60\n')
    assert read_tcs_value(str(root), 'context_nudge') == '60'


def test_repo_file_without_key_falls_through_to_global(home, root):
    _write_global(home, '[tcs]\ncontext_nudge = 80\n')
    _write_repo(root, '[tcs]\nother = 1\n')
    assert read_tcs_value(str(root), 'context_nudge') == '80'


def test_missing_key_in_both_files_is_none(home, root):
    _write_global(home, '[tcs]\nother = 1\n')
    _write_repo(root, '[tcs]\nother = 2\n')
    assert read_tcs_value(str(root), 'context_nudge') is None


def test_none_root_reads_global_only(home):
    _write_global(home, '[tcs]\ncontext_nudge = 80\n')
    assert read_tcs_value(None, 'context_nudge') == '80'


def test_comments_and_whitespace_are_stripped(home, root):
    _write_repo(root, '# header\n  [tcs]  # section\n\n  context_nudge   =  75   # trailing\n')
    assert read_tcs_value(str(root), 'context_nudge') == '75'


def test_key_in_another_section_is_ignored(home, root):
    _write_repo(root, '[other]\ncontext_nudge = 80\n')
    assert read_tcs_value(str(root), 'context_nudge') is None


def test_key_before_any_section_is_ignored(home, root):
    _write_repo(root, 'context_nudge = 80\n[tcs]\n')
    assert read_tcs_value(str(root), 'context_nudge') is None


def test_array_of_tables_section_is_ignored(home, root):
    _write_repo(root, '[[tcs]]\ncontext_nudge = 80\n')
    assert read_tcs_value(str(root), 'context_nudge') is None


def test_key_after_array_section_following_tcs_is_ignored(home, root):
    _write_repo(root, '[tcs]\nother = 1\n[[tcs.items]]\ncontext_nudge = 80\n')
    assert read_tcs_value(str(root), 'context_nudge') is None


def test_unreadable_repo_file_is_none_without_fallback(home, root):
    _write_global(home, '[tcs]\ncontext_nudge = 80\n')
    (root / '.claude' / 'startup.toml').mkdir()
    assert read_tcs_value(str(root), 'context_nudge') is None


def test_undecodable_file_is_none_without_exception(home, root):
    (root / '.claude' / 'startup.toml').write_bytes(b'[tcs]\ncontext_nudge = \xff\xfe\n')
    assert read_tcs_value(str(root), 'context_nudge') is None


# --- read_tcs_bool ------------------------------------------------------------

@pytest.mark.parametrize('raw, expected', [('true', True), ('false', False)])
def test_bool_accepts_bare_true_and_false(home, root, raw, expected):
    _write_repo(root, '[tcs]\nflag = {}\n'.format(raw))
    assert read_tcs_bool(str(root), 'flag') is expected


@pytest.mark.parametrize('raw', ['"true"', 'True', 'yes', '1', ''])
def test_bool_rejects_anything_else(home, root, raw):
    _write_repo(root, '[tcs]\nflag = {}\n'.format(raw))
    assert read_tcs_bool(str(root), 'flag') is None


def test_bool_invalid_repo_value_does_not_fall_back_to_global(home, root):
    _write_global(home, '[tcs]\nflag = true\n')
    _write_repo(root, '[tcs]\nflag = yes\n')
    assert read_tcs_bool(str(root), 'flag') is None


def test_bool_missing_key_is_none(home, root):
    assert read_tcs_bool(str(root), 'flag') is None


# --- read_tcs_int -------------------------------------------------------------

@pytest.mark.parametrize('raw, expected', [('1', 1), ('80', 80), ('100', 100)])
def test_int_in_range(home, root, raw, expected):
    _write_repo(root, '[tcs]\ncontext_nudge = {}\n'.format(raw))
    assert read_tcs_int(str(root), 'context_nudge', 1, 100) == expected


@pytest.mark.parametrize('raw', ['0', '101', '-5', '1000'])
def test_int_out_of_range_is_none(home, root, raw):
    _write_repo(root, '[tcs]\ncontext_nudge = {}\n'.format(raw))
    assert read_tcs_int(str(root), 'context_nudge', 1, 100) is None


@pytest.mark.parametrize('raw', ['"80"', 'eighty', '80.5', '8 0', 'true', '', '+80', '0x50'])
def test_int_non_numeric_is_none(home, root, raw):
    _write_repo(root, '[tcs]\ncontext_nudge = {}\n'.format(raw))
    assert read_tcs_int(str(root), 'context_nudge', 1, 100) is None


def test_int_missing_key_is_none(home, root):
    assert read_tcs_int(str(root), 'context_nudge', 1, 100) is None


# --- checkpoint.enabled() delegates (spec 026 results unchanged) -------------

def test_checkpoint_has_no_private_switch_reader():
    assert not hasattr(checkpoint, '_read_switch')


def test_enabled_matches_read_tcs_bool(home, root, monkeypatch):
    calls = []

    def fake(root_arg, key):
        calls.append((root_arg, key))
        return True

    monkeypatch.setattr(checkpoint, 'read_tcs_bool', fake)
    assert checkpoint.enabled(str(root)) is True
    assert calls == [(str(root), 'compaction_checkpoint')]
