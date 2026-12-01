"""Tests for the PreCompact summary-steering hook (spec 026 T2.1)."""
import json
import os
import shutil
import subprocess
import sys

import pytest

SCRIPTS_DIR = os.path.abspath(
    os.path.join(os.path.dirname(__file__), '../../plugins/tcs-helper/scripts')
)
SCRIPT = os.path.join(SCRIPTS_DIR, 'pre_compact_checkpoint.py')

sys.path.insert(0, SCRIPTS_DIR)
from lib.checkpoint import INSTRUCTIONS  # noqa: E402

EXPECTED = INSTRUCTIONS.rstrip('\n')


@pytest.fixture
def home(tmp_path):
    path = tmp_path / 'home'
    path.mkdir()
    return path


@pytest.fixture
def env(tmp_path, home):
    plugin_data = tmp_path / 'plugin-data'
    plugin_data.mkdir()
    result = dict(os.environ)
    result.update(
        HOME=str(home),
        GIT_CONFIG_GLOBAL='/dev/null',
        GIT_CONFIG_NOSYSTEM='1',
        GIT_CEILING_DIRECTORIES=str(tmp_path),
        CLAUDE_PLUGIN_DATA=str(plugin_data),
    )
    return result


@pytest.fixture
def repo(tmp_path, env):
    path = tmp_path / 'repo'
    path.mkdir()
    init = subprocess.run(
        ['git', '-C', str(path), 'init', '-q'],
        env=env, capture_output=True, text=True, timeout=10,
    )
    assert init.returncode == 0, init.stderr
    assert (path / '.git').is_dir()
    (path / '.claude').mkdir()
    return path


def _switch_on(repo):
    (repo / '.claude' / 'startup.toml').write_text('[tcs]\ncompaction_checkpoint = true\n')


def _run(stdin_text, env, cwd):
    return subprocess.run(
        [sys.executable, SCRIPT],
        input=stdin_text,
        capture_output=True,
        text=True,
        env=env,
        cwd=str(cwd),
        timeout=30,
    )


def _payload(repo, **fields):
    data = {
        'session_id': 's1',
        'transcript_path': '/nonexistent/transcript.jsonl',
        'cwd': str(repo),
        'hook_event_name': 'PreCompact',
        'trigger': 'manual',
        'custom_instructions': None,
    }
    data.update(fields)
    return json.dumps(data)


def _assert_silent(result):
    assert result.returncode == 0
    assert result.stdout == ''
    assert result.stderr == ''


@pytest.mark.parametrize('trigger', ['manual', 'auto'])
def test_switch_on_prints_instructions_for_each_trigger(repo, env, tmp_path, trigger):
    _switch_on(repo)
    result = _run(_payload(repo, trigger=trigger), env, tmp_path)
    assert result.returncode == 0
    assert result.stdout.rstrip('\n') == EXPECTED
    assert result.stderr == ''


def test_custom_instructions_get_additive_instructions(repo, env, tmp_path):
    _switch_on(repo)
    result = _run(_payload(repo, custom_instructions='focus on X'), env, tmp_path)
    assert result.returncode == 0
    assert result.stdout.rstrip('\n') == EXPECTED
    assert 'In addition to any other instructions' in result.stdout


def test_instructions_ask_for_the_section_and_empty_items(repo, env, tmp_path):
    _switch_on(repo)
    result = _run(_payload(repo), env, tmp_path)
    assert '## Session checkpoint' in result.stdout
    for item in ('Branch', 'Spec', 'Open todos', 'Decisions', 'Active files', 'Next step'):
        assert '- {}:'.format(item) in result.stdout
    assert "'none'" in result.stdout


def test_stdout_never_starts_with_a_brace(repo, env, tmp_path):
    _switch_on(repo)
    result = _run(_payload(repo), env, tmp_path)
    assert result.stdout
    assert not result.stdout.lstrip().startswith('{')


def test_subdirectory_cwd_resolves_to_repo_root(repo, env, tmp_path):
    _switch_on(repo)
    sub = repo / 'src'
    sub.mkdir()
    result = _run(_payload(sub), env, tmp_path)
    assert result.stdout.rstrip('\n') == EXPECTED


def test_switch_off_prints_nothing(repo, env, tmp_path):
    (repo / '.claude' / 'startup.toml').write_text('[tcs]\ncompaction_checkpoint = false\n')
    _assert_silent(_run(_payload(repo), env, tmp_path))


def test_no_config_prints_nothing(repo, env, tmp_path):
    _assert_silent(_run(_payload(repo), env, tmp_path))


@pytest.mark.parametrize('stdin_text', ['', 'not json', '{"cwd": ', '[1, 2]', 'null'])
def test_malformed_stdin_is_silent(repo, env, tmp_path, stdin_text):
    _switch_on(repo)
    _assert_silent(_run(stdin_text, env, tmp_path))


def test_missing_cwd_is_silent(repo, env, tmp_path):
    _switch_on(repo)
    data = json.loads(_payload(repo))
    del data['cwd']
    _assert_silent(_run(json.dumps(data), env, tmp_path))


def test_config_that_is_a_directory_is_silent(repo, env, tmp_path):
    (repo / '.claude' / 'startup.toml').mkdir()
    _assert_silent(_run(_payload(repo), env, tmp_path))


def test_config_with_undecodable_bytes_is_silent(repo, env, tmp_path):
    (repo / '.claude' / 'startup.toml').write_bytes(
        b'[tcs]\ncompaction_checkpoint = true\n\xff\xfe\x80\n'
    )
    _assert_silent(_run(_payload(repo), env, tmp_path))


def test_broken_lib_import_is_silent(repo, env, tmp_path):
    _switch_on(repo)
    scripts = tmp_path / 'scripts'
    (scripts / 'lib').mkdir(parents=True)
    shutil.copy(SCRIPT, str(scripts / 'pre_compact_checkpoint.py'))
    (scripts / 'lib' / '__init__.py').write_text('')
    (scripts / 'lib' / 'checkpoint.py').write_text('raise RuntimeError("broken lib")\n')
    result = subprocess.run(
        [sys.executable, str(scripts / 'pre_compact_checkpoint.py')],
        input=_payload(repo), capture_output=True, text=True,
        env=env, cwd=str(tmp_path), timeout=30,
    )
    _assert_silent(result)
