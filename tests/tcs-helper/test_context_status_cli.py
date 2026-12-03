"""CLI tests for lib/context_status.py (spec 027 T1.3).

Every run executes a temp COPY of the module placed outside the plugin, under
``python -I``, so the CLI is proven self-contained (ADR-1).
"""
import json
import os
import shutil
import subprocess
import sys

import pytest

HERE = os.path.dirname(__file__)
MODULE_PATH = os.path.abspath(os.path.join(HERE, '../../plugins/tcs-helper/scripts/lib/context_status.py'))
FIXTURES = os.path.join(HERE, 'fixtures', 'transcripts')
DASH = '—'


@pytest.fixture
def copy(tmp_path):
    target = tmp_path / 'bin' / 'the-custom-startup-context-status.py'
    target.parent.mkdir()
    shutil.copyfile(MODULE_PATH, str(target))
    return str(target)


@pytest.fixture
def base_env(tmp_path):
    """Isolated environment: empty config dir and home, no plugin data, no window variables."""
    cfg = tmp_path / 'cfg'
    cfg.mkdir()
    return {
        'PATH': os.environ.get('PATH', ''),
        'HOME': str(tmp_path / 'home'),
        'CLAUDE_CONFIG_DIR': str(cfg),
        'LANG': 'C',
    }


def run(copy, args, env, stdin='', cwd=None):
    r = subprocess.run([sys.executable, '-I', copy] + args, input=stdin.encode('utf-8'),
                       capture_output=True, env=env, timeout=60, cwd=cwd or os.path.dirname(copy))
    assert r.returncode == 0, r.stderr
    return r.stdout.decode('utf-8'), r.stderr.decode('utf-8')


def payload(tokens=310_000, model='claude-opus-5-5', size=1_000_000):
    return json.dumps({
        'model': {'id': model},
        'workspace': {'project_dir': '/nonexistent'},
        'context_window': {'context_window_size': size, 'current_usage': {
            'input_tokens': 4, 'cache_creation_input_tokens': 1000, 'cache_read_input_tokens': tokens - 1004}},
    })


def install_session(base_env, session_id, fixture_name):
    d = os.path.join(base_env['CLAUDE_CONFIG_DIR'], 'projects', '-some-repo')
    os.makedirs(d, exist_ok=True)
    shutil.copyfile(os.path.join(FIXTURES, fixture_name), os.path.join(d, session_id + '.jsonl'))


# --- statusline mode ---

def test_statusline_json_reads_stdin(copy, base_env):
    out, _ = run(copy, ['--statusline'], base_env, stdin=payload())
    s = json.loads(out)
    assert (s['status'], s['tokens'], s['window'], s['percent'], s['source']) == \
        ('known', 310_000, 400_000, 84, 'default')


def test_statusline_percent(copy, base_env):
    out, _ = run(copy, ['--statusline', '--format', 'percent'], base_env, stdin=payload())
    assert out == '84 default\n'


@pytest.mark.parametrize('stdin', ['', 'not json', '[]', payload(model='gateway-custom-model')])
def test_statusline_percent_is_empty_when_unknown(copy, base_env, stdin):
    out, err = run(copy, ['--statusline', '--format', 'percent'], base_env, stdin=stdin)
    assert out == '' and err == ''


def test_statusline_json_unknown_on_garbage(copy, base_env):
    out, _ = run(copy, ['--statusline'], base_env, stdin='not json')
    assert json.loads(out)['status'] == 'unknown'


# --- session mode ---

def test_session_line_format(copy, base_env):
    install_session(base_env, 'sid-1', 'main_chain.jsonl')
    out, _ = run(copy, ['--session', 'sid-1', '--format', 'line'], base_env)
    assert out == 'Context: 134K of ~367K until auto-compact (36%%) %s limit 400K from default\n' % DASH
    assert len(out.rstrip('\n')) <= 100


def test_session_json_is_default_format(copy, base_env):
    install_session(base_env, 'sid-1', 'main_chain.jsonl')
    out, _ = run(copy, ['--session', 'sid-1'], base_env)
    s = json.loads(out)
    assert (s['status'], s['tokens'], s['model']) == ('known', 133_533, 'claude-opus-5-5')


def test_transcript_path_mode(copy, base_env):
    out, _ = run(copy, ['--transcript', os.path.join(FIXTURES, 'compacted.jsonl'), '--format', 'line'], base_env)
    assert out == 'Context: unknown (after_compaction)\n'


def test_project_dir_settings_apply(copy, base_env, tmp_path):
    project = tmp_path / 'proj'
    (project / '.claude').mkdir(parents=True)
    (project / '.claude' / 'settings.json').write_text(
        json.dumps({'modelSettings': {'claude-opus-5-5': {'autoCompactWindow': 1_000_000}}}))
    out, _ = run(copy, ['--transcript', os.path.join(FIXTURES, 'main_chain.jsonl'),
                        '--project-dir', str(project), '--format', 'line'], base_env)
    assert out.rstrip('\n').endswith('limit 1000K from model setting (project)')


def test_missing_session_is_unknown(copy, base_env):
    out, _ = run(copy, ['--session', 'nope', '--format', 'line'], base_env)
    assert out == 'Context: unknown (no_transcript)\n'


def test_unrecognised_model_is_no_model(copy, base_env, tmp_path):
    line = json.dumps({'type': 'assistant', 'isSidechain': False, 'message': {
        'model': 'gateway-custom-model', 'usage': {'input_tokens': 150_000}}})
    t = tmp_path / 't.jsonl'
    t.write_text(line + '\n')
    out, _ = run(copy, ['--transcript', str(t), '--format', 'line'], base_env)
    assert out == 'Context: unknown (no_model)\n'


@pytest.mark.parametrize('args', [[], ['--bogus'], ['--session'], ['--session', 'x', '--format', 'xml']])
def test_bad_arguments_still_exit_0_with_unknown(copy, base_env, args):
    out, err = run(copy, args, base_env)
    assert json.loads(out)['status'] == 'unknown'
    assert err == ''


def test_bad_arguments_in_line_format_print_unknown_line(copy, base_env):
    out, err = run(copy, ['--format', 'line', '--bogus'], base_env)
    assert out == 'Context: unknown (read_error)\n'
    assert err == ''


# --- --log ---

def test_log_skill_appends_one_line_when_plugin_data_set(copy, base_env, tmp_path):
    install_session(base_env, 'sid-1', 'main_chain.jsonl')
    data = tmp_path / 'plugin-data'
    env = dict(base_env, CLAUDE_PLUGIN_DATA=str(data))
    run(copy, ['--session', 'sid-1', '--format', 'line', '--log', 'skill'], env)
    run(copy, ['--session', 'missing', '--format', 'line', '--log', 'skill'], env)
    lines = (data / 'context-status.jsonl').read_text().splitlines()
    assert len(lines) == 2
    first, second = (json.loads(x) for x in lines)
    assert (first['caller'], first['result'], first['source'], first['percent']) == ('skill', 'known', 'default', 36)
    assert (second['result'], second['percent']) == ('unknown', None)
    text = '\n'.join(lines)
    assert 'synthetic' not in text and 'claude-opus' not in text and str(tmp_path) not in text


def test_log_without_plugin_data_writes_nothing(copy, base_env, tmp_path):
    install_session(base_env, 'sid-1', 'main_chain.jsonl')
    out, _ = run(copy, ['--session', 'sid-1', '--format', 'line', '--log', 'skill'], base_env)
    assert out.startswith('Context: 134K')
    assert not list(tmp_path.rglob('context-status.jsonl'))


def test_log_unknown_caller_is_ignored(copy, base_env, tmp_path):
    install_session(base_env, 'sid-1', 'main_chain.jsonl')
    data = tmp_path / 'plugin-data'
    out, _ = run(copy, ['--session', 'sid-1', '--format', 'line', '--log', 'hacker'],
                 dict(base_env, CLAUDE_PLUGIN_DATA=str(data)))
    assert out.startswith('Context: 134K')
    assert not (data / 'context-status.jsonl').exists()


# --- fail open ---

FORCE_EXCEPTION = '''
import importlib.util, sys
spec = importlib.util.spec_from_file_location("cs", sys.argv[1])
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)
def boom(*a, **k):
    raise RuntimeError("forced")
for name in ("status_from_transcript", "status_from_payload", "find_transcript", "load_scopes"):
    setattr(mod, name, boom)
sys.exit(mod.main(sys.argv[2:]))
'''


@pytest.mark.parametrize('args,expected', [
    (['--session', 'sid-1', '--format', 'line'], 'Context: unknown (read_error)\n'),
    (['--statusline', '--format', 'percent'], ''),
])
def test_internal_exception_prints_unknown_and_exits_0(copy, base_env, tmp_path, args, expected):
    script = tmp_path / 'force.py'
    script.write_text(FORCE_EXCEPTION)
    r = subprocess.run([sys.executable, '-I', str(script), copy] + args, input=payload().encode(),
                       capture_output=True, env=base_env, timeout=60, cwd=str(tmp_path))
    assert r.returncode == 0, r.stderr
    assert r.stdout.decode('utf-8') == expected


def test_internal_exception_in_json_mode(copy, base_env, tmp_path):
    script = tmp_path / 'force.py'
    script.write_text(FORCE_EXCEPTION)
    r = subprocess.run([sys.executable, '-I', str(script), copy, '--session', 'sid-1'],
                       capture_output=True, env=base_env, timeout=60, cwd=str(tmp_path))
    assert r.returncode == 0
    s = json.loads(r.stdout.decode('utf-8'))
    assert (s['status'], s['reason']) == ('unknown', 'read_error')


def test_statusline_accepts_non_ascii_payload_in_c_locale(copy, base_env):
    p = json.loads(payload())
    p['workspace']['current_dir'] = '/home/café'
    out, _ = run(copy, ['--statusline', '--format', 'percent'], base_env, stdin=json.dumps(p, ensure_ascii=False))
    assert out == '84 default\n'
