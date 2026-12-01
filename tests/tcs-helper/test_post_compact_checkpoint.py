"""Tests for the PostCompact checkpoint capture hook (spec 026 T2.2)."""
import importlib.util
import io
import json
import os
import subprocess
import sys

import pytest

SCRIPT = os.path.join(
    os.path.dirname(__file__),
    '../../plugins/tcs-helper/scripts/post_compact_checkpoint.py',
)
BRANCH = 'feat/fixture-branch'
PATTERN = '.claude/.session-checkpoint*'
SECTION = (
    '## Session checkpoint\n'
    '- Branch: feat/fixture-branch\n'
    '- Spec: 026 phase 2\n'
    '- Open todos: T2.2\n'
    '- Decisions: none\n'
    '- Active files: post_compact_checkpoint.py\n'
    '- Next step: run the tests'
)
SUMMARY_WITH_SECTION = (
    '<analysis>\nthinking about the session\n</analysis>\n\n'
    '<summary>\n1. Primary request: build the capture hook\n\n' + SECTION + '\n</summary>'
)
SUMMARY_WITHOUT_SECTION = (
    '<analysis>\nthinking\n</analysis>\n\n'
    '<summary>\n1. Primary request: build the capture hook\n2. Files: x.py\n</summary>'
)
SKILL_FILE = '---\ncreated: {}\nbranch: main\nrecommendation: clear\n---\n# Skill checkpoint\nbody\n'


def _git(repo, *args):
    result = subprocess.run(
        ['git', '-C', str(repo)] + list(args),
        capture_output=True, text=True, env=_git_env(),
    )
    assert result.returncode == 0, result.stderr
    return result


def _git_env():
    env = dict(os.environ)
    env['GIT_CONFIG_GLOBAL'] = '/dev/null'
    env['GIT_CONFIG_NOSYSTEM'] = '1'
    return env


def _make_repo(tmp_path, ignore='.claude/*\n', switch=True):
    repo = tmp_path / 'repo'
    repo.mkdir()
    _git(repo, 'init', '-q')
    _git(repo, 'config', 'user.name', 'Test')
    _git(repo, 'config', 'user.email', 'test@example.com')
    (repo / 'README.md').write_text('fixture\n')
    if ignore is not None:
        (repo / '.gitignore').write_text(ignore)
    _git(repo, 'add', '-A')
    _git(repo, 'commit', '-q', '-m', 'init')
    _git(repo, 'checkout', '-q', '-b', BRANCH)
    if switch:
        _switch_on(repo)
    return repo


def _switch_on(directory):
    claude = directory / '.claude'
    claude.mkdir(exist_ok=True)
    (claude / 'startup.toml').write_text('[tcs]\ncompaction_checkpoint = true\n')


def _run(tmp_path, payload, raw=None):
    home = tmp_path / 'home'
    home.mkdir(exist_ok=True)
    env = _git_env()
    env['HOME'] = str(home)
    env['CLAUDE_PLUGIN_DATA'] = str(tmp_path / 'data')
    env['GIT_CEILING_DIRECTORIES'] = str(tmp_path)
    stdin = raw if raw is not None else json.dumps(payload)
    return subprocess.run(
        [sys.executable, SCRIPT], input=stdin, capture_output=True, text=True,
        env=env, cwd=str(tmp_path),
    )


def _events(tmp_path):
    log = tmp_path / 'data' / 'compaction-checkpoint.jsonl'
    if not log.exists():
        return []
    return [json.loads(line) for line in log.read_text().splitlines() if line.strip()]


def _single_event(tmp_path):
    events = _events(tmp_path)
    assert len(events) == 1, events
    assert events[0]['event'] == 'save'
    return events[0]


def _payload(repo, summary, trigger='manual'):
    return {
        'hook_event_name': 'PostCompact', 'cwd': str(repo),
        'trigger': trigger, 'compact_summary': summary,
    }


def _checkpoint(repo):
    return repo / '.claude' / '.session-checkpoint.md'


def _meta(text):
    lines = text.split('\n')
    assert lines[0] == '---'
    end = lines.index('---', 1)
    return dict(line.split(': ', 1) if ': ' in line else (line.rstrip(':'), '')
                for line in lines[1:end]), '\n'.join(lines[end + 1:])


def test_section_found_writes_only_the_section_with_metadata(tmp_path):
    repo = _make_repo(tmp_path)
    result = _run(tmp_path, _payload(repo, SUMMARY_WITH_SECTION, 'auto'))
    assert result.returncode == 0
    meta, body = _meta(_checkpoint(repo).read_text())
    assert meta['branch'] == BRANCH
    assert meta['writer'] == 'hook'
    assert meta['trigger'] == 'auto'
    assert meta['section_found'] == 'true'
    assert meta['truncated'] == 'false'
    assert meta['created']
    assert SECTION in body
    assert 'Primary request' not in body
    assert '<analysis>' not in body and '</summary>' not in body
    event = _single_event(tmp_path)
    assert event['outcome'] == 'written'
    assert event['trigger'] == 'auto'
    assert event['truncated'] is False
    assert os.path.realpath(event['repo']) == os.path.realpath(str(repo))


def test_missing_section_writes_full_summary_with_note(tmp_path):
    repo = _make_repo(tmp_path)
    result = _run(tmp_path, _payload(repo, SUMMARY_WITHOUT_SECTION))
    assert result.returncode == 0
    meta, body = _meta(_checkpoint(repo).read_text())
    assert meta['section_found'] == 'false'
    assert '_Checkpoint section missing; full compaction summary follows._' in body
    assert SUMMARY_WITHOUT_SECTION in body
    assert _single_event(tmp_path)['outcome'] == 'written-fallback'


def test_oversized_section_is_capped(tmp_path):
    repo = _make_repo(tmp_path)
    big = '## Session checkpoint\n' + 'x' * 12000
    result = _run(tmp_path, _payload(repo, '<summary>\n' + big + '\n</summary>'))
    assert result.returncode == 0
    meta, body = _meta(_checkpoint(repo).read_text())
    assert meta['truncated'] == 'true'
    assert '_Truncated to fit the restore limit._' in body
    assert body.count('x') <= 9000
    event = _single_event(tmp_path)
    assert event['outcome'] == 'written'
    assert event['truncated'] is True


def test_existing_hook_checkpoint_is_replaced(tmp_path):
    repo = _make_repo(tmp_path)
    _checkpoint(repo).write_text(
        '---\ncreated: 2026-01-01T00:00:00Z\nwriter: hook\n---\n# old hook body\n')
    result = _run(tmp_path, _payload(repo, SUMMARY_WITH_SECTION))
    assert result.returncode == 0
    text = _checkpoint(repo).read_text()
    assert 'old hook body' not in text
    assert SECTION in text
    assert _single_event(tmp_path)['outcome'] == 'written'


@pytest.mark.parametrize('content', [
    SKILL_FILE.format('2026-01-01T00:00:00Z'),
    SKILL_FILE.format('2099-01-01T00:00:00Z'),
    '---\ncreated: 2026-01-01T00:00:00Z\nwriter: skill\n---\n# explicit skill\n',
    '# skill checkpoint without frontmatter\n',
])
def test_skill_checkpoint_of_any_age_is_untouched(tmp_path, content):
    repo = _make_repo(tmp_path)
    _checkpoint(repo).write_text(content)
    result = _run(tmp_path, _payload(repo, SUMMARY_WITH_SECTION))
    assert result.returncode == 0
    assert _checkpoint(repo).read_text() == content
    assert _single_event(tmp_path)['outcome'] == 'skipped-skill-precedence'


def test_consumed_skill_checkpoint_does_not_block_writing(tmp_path):
    repo = _make_repo(tmp_path)
    consumed = repo / '.claude' / '.session-checkpoint.consumed-20261130-120000.md'
    consumed.write_text(SKILL_FILE.format('2026-11-30T12:00:00Z'))
    result = _run(tmp_path, _payload(repo, SUMMARY_WITH_SECTION))
    assert result.returncode == 0
    assert SECTION in _checkpoint(repo).read_text()
    assert consumed.exists()
    assert _single_event(tmp_path)['outcome'] == 'written'


def test_not_ignored_skips_with_one_stderr_line(tmp_path):
    repo = _make_repo(tmp_path, ignore='node_modules/\n')
    before = (repo / '.gitignore').read_bytes()
    result = _run(tmp_path, _payload(repo, SUMMARY_WITH_SECTION))
    assert result.returncode == 0
    assert not _checkpoint(repo).exists()
    assert (repo / '.gitignore').read_bytes() == before
    lines = result.stderr.splitlines()
    assert len(lines) == 1, result.stderr
    assert PATTERN in lines[0]
    assert '.session-checkpoint.md' in lines[0]
    assert result.stdout == ''
    assert _single_event(tmp_path)['outcome'] == 'skipped-not-ignored'


def test_cwd_outside_git_skips(tmp_path):
    outside = tmp_path / 'plain'
    outside.mkdir()
    _switch_on(outside)
    result = _run(tmp_path, _payload(outside, SUMMARY_WITH_SECTION))
    assert result.returncode == 0
    assert not _checkpoint(outside).exists()
    assert _single_event(tmp_path)['outcome'] == 'skipped-no-repo'


@pytest.mark.parametrize('summary', ['', '   \n  '])
def test_empty_summary_skips(tmp_path, summary):
    repo = _make_repo(tmp_path)
    result = _run(tmp_path, _payload(repo, summary))
    assert result.returncode == 0
    assert not _checkpoint(repo).exists()
    assert _single_event(tmp_path)['outcome'] == 'skipped-empty'


def test_switch_off_writes_nothing(tmp_path):
    repo = _make_repo(tmp_path, switch=False)
    result = _run(tmp_path, _payload(repo, SUMMARY_WITH_SECTION))
    assert result.returncode == 0
    assert not _checkpoint(repo).exists()
    assert _single_event(tmp_path)['outcome'] == 'skipped-off'


@pytest.mark.skipif(hasattr(os, 'geteuid') and os.geteuid() == 0,
                    reason='root ignores directory permissions')
def test_read_only_claude_dir_fails_open(tmp_path):
    repo = _make_repo(tmp_path)
    previous = '---\ncreated: 2026-01-01T00:00:00Z\nwriter: hook\n---\n# previous\n'
    _checkpoint(repo).write_text(previous)
    claude = repo / '.claude'
    os.chmod(str(claude), 0o555)
    try:
        result = _run(tmp_path, _payload(repo, SUMMARY_WITH_SECTION))
        names = os.listdir(str(claude))
    finally:
        os.chmod(str(claude), 0o755)
    assert result.returncode == 0
    assert _checkpoint(repo).read_text() == previous
    assert not [n for n in names if '.tmp-' in n]
    assert _single_event(tmp_path)['outcome'] == 'failed'


@pytest.mark.parametrize('raw', ['not json', '', '[1, 2]'])
def test_malformed_stdin_exits_zero(tmp_path, raw):
    result = _run(tmp_path, None, raw=raw)
    assert result.returncode == 0
    assert result.stdout == ''


def test_unknown_trigger_is_dropped(tmp_path):
    repo = _make_repo(tmp_path)
    result = _run(tmp_path, _payload(repo, SUMMARY_WITH_SECTION, 'bogus'))
    assert result.returncode == 0
    meta, _ = _meta(_checkpoint(repo).read_text())
    assert meta['trigger'] == ''
    event = _single_event(tmp_path)
    assert event['outcome'] == 'written'
    assert event['trigger'] is None


def _run_in_process(tmp_path, monkeypatch, payload, render):
    """Run the hook in this process so ``render`` can be replaced; the hook
    imports it from ``lib.checkpoint`` at call time."""
    home = tmp_path / 'home'
    home.mkdir(exist_ok=True)
    monkeypatch.setenv('HOME', str(home))
    monkeypatch.setenv('CLAUDE_PLUGIN_DATA', str(tmp_path / 'data'))
    monkeypatch.setenv('GIT_CONFIG_GLOBAL', '/dev/null')
    monkeypatch.setenv('GIT_CONFIG_NOSYSTEM', '1')
    monkeypatch.setenv('GIT_CEILING_DIRECTORIES', str(tmp_path))
    monkeypatch.setattr(sys, 'path', list(sys.path))
    monkeypatch.setattr(sys, 'stdin', io.StringIO(json.dumps(payload)))
    spec = importlib.util.spec_from_file_location('post_compact_checkpoint_under_test', SCRIPT)
    hook = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(hook)
    sys.path.insert(0, os.path.dirname(os.path.abspath(SCRIPT)))
    import lib.checkpoint as checkpoint_lib
    monkeypatch.setattr(checkpoint_lib, 'render', render(checkpoint_lib.render))
    with pytest.raises(SystemExit) as exited:
        hook.main()
    assert exited.value.code == 0


def test_skill_checkpoint_appearing_before_write_wins(tmp_path, monkeypatch):
    repo = _make_repo(tmp_path)
    skill = SKILL_FILE.format('2026-12-01T00:00:00Z').encode()

    def skill_writes_during_render(real_render):
        def fake(meta, body):
            _checkpoint(repo).write_bytes(skill)
            return real_render(meta, body)
        return fake

    _run_in_process(tmp_path, monkeypatch, _payload(repo, SUMMARY_WITH_SECTION),
                    skill_writes_during_render)
    assert _checkpoint(repo).read_bytes() == skill
    assert not [n for n in os.listdir(str(repo / '.claude')) if '.tmp-' in n]
    assert _single_event(tmp_path)['outcome'] == 'skipped-skill-precedence'


@pytest.mark.parametrize('previous', [None, '---\nwriter: hook\n---\n# previous\n'])
def test_empty_render_writes_nothing_and_fails(tmp_path, monkeypatch, previous):
    repo = _make_repo(tmp_path)
    if previous is not None:
        _checkpoint(repo).write_text(previous)
    _run_in_process(tmp_path, monkeypatch, _payload(repo, SUMMARY_WITH_SECTION),
                    lambda real_render: lambda meta, body: '')
    if previous is None:
        assert not _checkpoint(repo).exists()
    else:
        assert _checkpoint(repo).read_text() == previous
    assert not [n for n in os.listdir(str(repo / '.claude')) if '.tmp-' in n]
    assert _single_event(tmp_path)['outcome'] == 'failed'
