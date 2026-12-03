"""Tests for lib/context_status.py — window resolver and payload status (spec 027 T1.2)."""
import ast
import json
import os
import subprocess
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '../../plugins/tcs-helper/scripts'))
from lib import context_status as cs  # noqa: E402

MODULE_PATH = os.path.abspath(os.path.join(
    os.path.dirname(__file__), '../../plugins/tcs-helper/scripts/lib/context_status.py'))


def payload(model='claude-opus-5-5', size=1_000_000, tokens=None, usage='split'):
    """Statusline payload; ``tokens`` lands in current_usage split over the three fields."""
    if tokens is None:
        current = None
    elif usage == 'split':
        current = {
            'input_tokens': 4,
            'cache_creation_input_tokens': 1000,
            'cache_read_input_tokens': tokens - 1004,
            'output_tokens': 999,
        }
    else:
        current = usage
    return {
        'model': {'id': model, 'display_name': 'x'},
        'workspace': {'project_dir': '/nonexistent'},
        'context_window': {'context_window_size': size, 'current_usage': current},
    }


def status(model='claude-opus-5-5', size=1_000_000, tokens=200_000, env=None, scopes=None):
    return cs.status_from_payload(payload(model, size, tokens), env=env or {}, scopes=scopes or [])


def per_model(model, value):
    return {'modelSettings': {model: {'autoCompactWindow': value}}}


ALL_SCOPES = [
    ('managed', {'autoCompactWindow': 300_000}),
    ('local', per_model('claude-opus-5-5', 500_000)),
    ('project', {'autoCompactWindow': 600_000}),
    ('user', per_model('claude-opus-5-5', 700_000)),
]


# --- AC-1.1 / AC-1.2 / AC-1.5: defaults and per-model ---

def test_native_1m_default_gives_400000_window_367000_threshold_and_100_percent_at_367000():
    s = status(tokens=367_000)
    assert (s['status'], s['window'], s['compact_at'], s['percent'], s['source']) == \
        ('known', 400_000, 367_000, 100, 'default')
    assert s['context_window'] == 1_000_000
    assert status(tokens=310_000)['percent'] == 84


def test_per_model_1m_gives_967000():
    s = status(tokens=129_000, scopes=[('user', per_model('claude-opus-5-5', 1_000_000))])
    assert (s['window'], s['compact_at'], s['percent'], s['source'], s['scope']) == \
        (1_000_000, 967_000, 13, 'model_setting', 'user')
    assert status(tokens=967_000, scopes=[('user', per_model('claude-opus-5-5', 1_000_000))])['percent'] == 100


def test_200k_model_gives_200000():
    s = status(model='claude-sonnet-4-6', size=200_000, tokens=100_000)
    assert (s['window'], s['compact_at'], s['source']) == (200_000, 167_000, 'default')


def test_sonnet_6_default_gives_400000():
    assert status(model='claude-sonnet-6')['window'] == 400_000


# --- AC-1.3: environment variable ---

def test_env_200000_wins_over_all_settings():
    s = status(env={'CLAUDE_CODE_AUTO_COMPACT_WINDOW': '200000'}, scopes=ALL_SCOPES)
    assert (s['window'], s['source'], s['scope']) == (200_000, 'env', None)


def test_env_200k_is_200000():
    s = status(env={'CLAUDE_CODE_AUTO_COMPACT_WINDOW': '200k'}, scopes=ALL_SCOPES)
    assert (s['window'], s['source']) == (200_000, 'env')


def test_env_1m_wins_over_all_settings():
    s = status(env={'CLAUDE_CODE_AUTO_COMPACT_WINDOW': '1M'}, scopes=ALL_SCOPES)
    assert (s['window'], s['compact_at'], s['source']) == (1_000_000, 967_000, 'env')


def test_env_50000_is_raised_to_100000():
    s = status(tokens=67_000, env={'CLAUDE_CODE_AUTO_COMPACT_WINDOW': '50000'})
    assert (s['window'], s['compact_at'], s['percent'], s['source']) == (100_000, 67_000, 100, 'env')


@pytest.mark.parametrize('garbage', ['', 'lots', '1.5M', '-200000', '0', '200 000x'])
def test_env_garbage_falls_through_to_settings(garbage):
    s = status(env={'CLAUDE_CODE_AUTO_COMPACT_WINDOW': garbage}, scopes=ALL_SCOPES)
    assert (s['window'], s['source'], s['scope']) == (300_000, 'global_setting', 'managed')


# --- AC-1.4: precedence inside and across scopes ---

def test_per_model_beats_top_level_in_same_scope():
    scope = {'autoCompactWindow': 300_000, 'modelSettings': {'claude-opus-5-5': {'autoCompactWindow': 800_000}}}
    s = status(scopes=[('project', scope)])
    assert (s['window'], s['source'], s['scope']) == (800_000, 'model_setting', 'project')


def test_higher_scope_beats_lower_scope():
    s = status(scopes=ALL_SCOPES[1:])
    assert (s['window'], s['source'], s['scope']) == (500_000, 'model_setting', 'local')
    s = status(scopes=ALL_SCOPES[2:])
    assert (s['window'], s['source'], s['scope']) == (600_000, 'global_setting', 'project')


def test_scope_with_only_unparseable_values_is_skipped():
    bad = {'autoCompactWindow': 'lots', 'modelSettings': {'claude-opus-5-5': {'autoCompactWindow': True}}}
    s = status(scopes=[('local', bad), ('user', {'autoCompactWindow': 250_000})])
    assert (s['window'], s['source'], s['scope']) == (250_000, 'global_setting', 'user')


def test_value_above_window_is_capped():
    s = status(model='claude-sonnet-4-6', size=200_000, scopes=[('user', {'autoCompactWindow': 1_000_000})])
    assert (s['window'], s['source']) == (200_000, 'global_setting')
    s = status(model='claude-sonnet-4-6', size=200_000, env={'CLAUDE_CODE_AUTO_COMPACT_WINDOW': '1M'})
    assert (s['window'], s['source']) == (200_000, 'env')


def test_settings_value_below_minimum_is_raised_to_100000():
    s = status(scopes=[('user', {'autoCompactWindow': 50_000})])
    assert (s['window'], s['compact_at']) == (100_000, 67_000)


def test_claude_code_disable_1m_context_gives_200000_window():
    s = status(env={'CLAUDE_CODE_DISABLE_1M_CONTEXT': '1'})
    assert (s['window'], s['context_window'], s['source']) == (200_000, 200_000, 'default')
    s = status(env={'CLAUDE_CODE_DISABLE_1M_CONTEXT': '1'}, scopes=[('user', per_model('claude-opus-5-5', 1_000_000))])
    assert s['window'] == 200_000
    assert status(env={'CLAUDE_CODE_DISABLE_1M_CONTEXT': '0'})['window'] == 400_000


def test_disable_1m_without_context_window_size_gives_200000_window():
    s = status(size=None, env={'CLAUDE_CODE_DISABLE_1M_CONTEXT': '1'})
    assert (s['window'], s['context_window'], s['source']) == (200_000, 200_000, 'default')


def test_env_window_above_200k_is_capped_when_1m_is_disabled():
    s = status(env={'CLAUDE_CODE_DISABLE_1M_CONTEXT': '1', 'CLAUDE_CODE_AUTO_COMPACT_WINDOW': '1M'})
    assert (s['window'], s['source']) == (200_000, 'env')


# --- AC-1.6: tokens from the payload ---

def test_current_usage_sum_is_token_figure():
    usage = {'input_tokens': 4, 'cache_creation_input_tokens': 4706, 'cache_read_input_tokens': 128823,
             'output_tokens': 50_000}
    s = cs.status_from_payload(payload(tokens=1, usage=usage), env={}, scopes=[])
    assert s['tokens'] == 133_533


@pytest.mark.parametrize('usage', [
    None,
    {'input_tokens': 0, 'cache_creation_input_tokens': 0, 'cache_read_input_tokens': 0},
    {},
])
def test_null_or_all_zero_current_usage_is_unknown_no_usage(usage):
    p = payload(tokens=1, usage=usage)
    s = cs.status_from_payload(p, env={}, scopes=[])
    assert (s['status'], s['reason'], s['tokens'], s['percent']) == ('unknown', 'no_usage', None, None)


# --- AC-1.10: source and scope ---

@pytest.mark.parametrize('env,scopes,source,scope', [
    ({'CLAUDE_CODE_AUTO_COMPACT_WINDOW': '300k'}, [], 'env', None),
    ({}, [('managed', per_model('claude-opus-5-5', 300_000))], 'model_setting', 'managed'),
    ({}, [('local', {'autoCompactWindow': 300_000})], 'global_setting', 'local'),
    ({}, [('project', {'autoCompactWindow': 300_000})], 'global_setting', 'project'),
    ({}, [('user', {'autoCompactWindow': 300_000})], 'global_setting', 'user'),
    ({}, [], 'default', None),
])
def test_every_known_status_carries_source_and_scope_for_settings(env, scopes, source, scope):
    s = status(env=env, scopes=scopes)
    assert s['status'] == 'known'
    assert (s['source'], s['scope'], s['model']) == (source, scope, 'claude-opus-5-5')
    assert set(s) == {'status', 'reason', 'tokens', 'window', 'context_window', 'compact_at',
                      'percent', 'source', 'scope', 'model'}


# --- normalisation ---

@pytest.mark.parametrize('raw', [
    'claude-opus-4-7',
    'claude-opus-4-7[1m]',
    'Claude-Opus-4-7[1M]',
    'claude-opus-4-7-20260115',
    'claude-opus-4-7@20260115',
    'claude-opus-4-7-v1:0',
    'claude-opus-4-7-v1',
    'anthropic/claude-opus-4-7',
    'us.anthropic.claude-opus-4-7-v1:0',
    'eu.anthropic.claude-opus-4-7-20260115-v1:0',
    'anthropic.claude-opus-4-7-20260115-v2:0',
])
def test_normalise_strips_tag_date_version_and_provider_prefix(raw):
    assert cs.normalise(raw) == 'claude-opus-4-7'


def test_normalise_keeps_legacy_form():
    assert cs.normalise('anthropic.claude-3-7-sonnet-20250219-v1:0') == 'claude-3-7-sonnet'


def test_normalise_applies_to_modelsettings_keys():
    scopes = [('user', per_model('us.anthropic.claude-opus-5-5-20261101-v1:0', 1_000_000))]
    s = status(model='claude-opus-5-5[1m]', scopes=scopes)
    assert (s['window'], s['source'], s['model']) == (1_000_000, 'model_setting', 'claude-opus-5-5[1m]')


def test_modelsettings_key_for_other_model_is_ignored():
    s = status(scopes=[('user', per_model('claude-sonnet-6', 1_000_000))])
    assert (s['window'], s['source']) == (400_000, 'default')


# --- native 1M by version ---

@pytest.mark.parametrize('key,expected', [
    ('claude-sonnet-6', ('sonnet', (6, 0))),
    ('claude-opus-4-7', ('opus', (4, 7))),
    ('claude-3-7-sonnet', ('sonnet', (3, 7))),
    ('claude-fable-1', ('fable', (1, 0))),
    ('gateway-custom-model', (None, None)),
    ('claude-opus', (None, None)),
])
def test_family_version(key, expected):
    assert cs.family_version(key) == expected


@pytest.mark.parametrize('key,expected', [
    ('claude-sonnet-6', True),
    ('claude-opus-4-7', True),
    ('claude-opus-5-5', True),
    ('claude-haiku-5-5', True),
    ('claude-fable-1', True),
    ('claude-opus-4-6', False),
    ('claude-3-7-sonnet', False),
    ('claude-sonnet-4-6', False),
    ('claude-haiku-5', False),
    ('gateway-custom-model', False),
])
def test_native_1m_by_version(key, expected):
    assert cs.is_native_1m(key) is expected


def test_non_native_model_on_1m_window_uses_full_window_by_default():
    s = status(model='claude-opus-4-6[1m]', size=1_000_000)
    assert (s['window'], s['source']) == (1_000_000, 'default')


# --- unknown model ---

def test_unrecognised_family_without_window_is_unknown_no_model_in_statusline_mode():
    s = status(model='gateway-custom-model', size=200_000, tokens=100_000)
    assert (s['status'], s['reason'], s['model']) == ('unknown', 'no_model', 'gateway-custom-model')
    assert s['percent'] is None


def test_unrecognised_family_with_settings_window_is_known():
    s = status(model='gateway-custom-model', size=200_000, scopes=[('user', {'autoCompactWindow': 150_000})])
    assert (s['status'], s['window'], s['source']) == ('known', 150_000, 'global_setting')


def test_missing_model_id_is_unknown_no_model():
    p = payload(tokens=100_000)
    p['model'] = None
    assert cs.status_from_payload(p, env={}, scopes=[])['reason'] == 'no_model'


# --- numeric rules ---

def test_percent_rounds_half_up_50_5_gives_51():
    # compact_at 100,000 (window 133,000): 50,500 tokens -> 50.5 % -> 51
    s = status(tokens=50_500, scopes=[('user', {'autoCompactWindow': 133_000})])
    assert (s['compact_at'], s['percent']) == (100_000, 51)
    s = status(tokens=50_499, scopes=[('user', {'autoCompactWindow': 133_000})])
    assert s['percent'] == 50


def test_percent_may_exceed_100():
    assert status(tokens=410_000)['percent'] == 112


@pytest.mark.parametrize('value,expected', [
    (200000, 200_000), ('200000', 200_000), ('200k', 200_000), ('200K', 200_000),
    ('1M', 1_000_000), ('1m', 1_000_000), (' 300k ', 300_000),
    (True, None), (False, None), (1.5, None), (-5, None), ('-5', None), ('abc', None),
    (None, None), ('', None), ('1.5M', None), ([1], None), (0, None),
])
def test_parse_size(value, expected):
    assert cs.parse_size(value) == expected


def test_clamp():
    assert cs.clamp(50_000, 1_000_000) == 100_000
    assert cs.clamp(2_000_000, 1_000_000) == 1_000_000
    assert cs.clamp(50_000, None) == 100_000


# --- fail open ---

@pytest.mark.parametrize('bad', [None, [], 'text', {'model': 'x'}, {'context_window': 'x'}])
def test_malformed_payload_never_raises(bad):
    s = cs.status_from_payload(bad, env={}, scopes=[])
    assert s['status'] == 'unknown'
    assert s['reason'] in ('no_usage', 'no_model', 'read_error')


def test_resolve_never_raises_on_odd_scopes():
    scopes = [('user', None), ('project', {'modelSettings': 'x'}), ('local', {'modelSettings': {'k': 5}})]
    assert cs.resolve('claude-opus-5-5', 1_000_000, {}, scopes) == (400_000, 'default', None)


# --- load_scopes ---

def _write(path, content):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content if isinstance(content, str) else json.dumps(content), encoding='utf-8')


def test_load_scopes_reads_all_scopes_in_order(tmp_path):
    managed = tmp_path / 'managed.json'
    project = tmp_path / 'proj'
    config = tmp_path / 'config'
    _write(managed, {'autoCompactWindow': 1})
    _write(project / '.claude' / 'settings.local.json', {'autoCompactWindow': 2})
    _write(project / '.claude' / 'settings.json', {'autoCompactWindow': 3})
    _write(config / 'settings.json', {'autoCompactWindow': 4})
    scopes = cs.load_scopes(str(project), env={'CLAUDE_CONFIG_DIR': str(config)},
                            managed_paths=(str(managed), str(tmp_path / 'missing.json')))
    assert scopes == [('managed', {'autoCompactWindow': 1}), ('local', {'autoCompactWindow': 2}),
                      ('project', {'autoCompactWindow': 3}), ('user', {'autoCompactWindow': 4})]


def test_malformed_settings_file_is_skipped(tmp_path):
    project = tmp_path / 'proj'
    config = tmp_path / 'config'
    _write(project / '.claude' / 'settings.local.json', '{not json')
    _write(project / '.claude' / 'settings.json', '[1, 2]')
    _write(config / 'settings.json', {'autoCompactWindow': 250_000})
    scopes = cs.load_scopes(str(project), env={'CLAUDE_CONFIG_DIR': str(config)}, managed_paths=())
    assert scopes == [('user', {'autoCompactWindow': 250_000})]
    s = cs.status_from_payload(payload(tokens=100_000), env={}, scopes=scopes)
    assert (s['window'], s['scope']) == (250_000, 'user')


def test_claude_config_dir_honoured_for_user_scope(tmp_path, monkeypatch):
    home = tmp_path / 'home'
    config = tmp_path / 'config'
    _write(home / '.claude' / 'settings.json', {'autoCompactWindow': 111_000})
    _write(config / 'settings.json', {'autoCompactWindow': 222_000})
    monkeypatch.setenv('HOME', str(home))
    with_dir = cs.load_scopes(None, env={'CLAUDE_CONFIG_DIR': str(config)}, managed_paths=())
    without = cs.load_scopes(None, env={}, managed_paths=())
    assert with_dir == [('user', {'autoCompactWindow': 222_000})]
    assert without == [('user', {'autoCompactWindow': 111_000})]


def test_status_from_payload_loads_scopes_from_workspace_project_dir(tmp_path, monkeypatch):
    project = tmp_path / 'proj'
    _write(project / '.claude' / 'settings.json', per_model('claude-opus-5-5', 1_000_000))
    monkeypatch.setattr(cs, 'MANAGED_SETTINGS_PATHS', ())
    p = payload(tokens=129_000)
    p['workspace']['project_dir'] = str(project)
    s = cs.status_from_payload(p, env={'CLAUDE_CONFIG_DIR': str(tmp_path / 'none')})
    assert (s['window'], s['source'], s['scope'], s['percent']) == (1_000_000, 'model_setting', 'project', 13)


# --- self-containment (ADR-1) ---

def test_module_imports_only_stdlib():
    tree = ast.parse(open(MODULE_PATH, encoding='utf-8').read())
    names = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names.update(a.name.split('.')[0] for a in node.names)
        elif isinstance(node, ast.ImportFrom):
            assert node.level == 0, 'relative import'
            names.add(node.module.split('.')[0])
    assert names <= {'__future__', 'argparse', 'glob', 'json', 'os', 're', 'sys', 'time'}


def test_module_imports_standalone_without_io(tmp_path):
    copy = tmp_path / 'the-custom-startup-context-status.py'
    copy.write_text(open(MODULE_PATH, encoding='utf-8').read(), encoding='utf-8')
    script = (
        'import builtins, importlib.util, sys\n'
        'def deny(*a, **k):\n'
        '    raise AssertionError("I/O at import")\n'
        'builtins.open = deny\n'
        'spec = importlib.util.spec_from_file_location("cs", sys.argv[1])\n'
        'mod = importlib.util.module_from_spec(spec)\n'
        'spec.loader.exec_module(mod)\n'
        'print(mod.COMPACT_MARGIN)\n'
    )
    r = subprocess.run([sys.executable, '-I', '-c', script, str(copy)],
                       capture_output=True, text=True, timeout=30, cwd=str(tmp_path))
    assert r.returncode == 0, r.stderr
    assert r.stdout.strip() == '33000'
