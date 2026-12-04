"""Tests for lib/context_status.py — transcript reader and session status (spec 027 T1.3)."""
import json
import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '../../plugins/tcs-helper/scripts'))
from lib import context_status as cs  # noqa: E402

FIXTURES = os.path.join(os.path.dirname(__file__), 'fixtures', 'transcripts')


def fixture(name):
    return os.path.join(FIXTURES, name)


def assistant(tokens, model='claude-opus-5-5', sidechain=False, pad=0):
    """One assistant line in the real transcript shape; ``pad`` adds filler text bytes."""
    return json.dumps({
        'type': 'assistant', 'isSidechain': sidechain, 'uuid': 'a',
        'message': {
            'model': model, 'role': 'assistant',
            'content': [{'type': 'text', 'text': 'x' * pad}],
            'usage': {'input_tokens': 4, 'cache_creation_input_tokens': 1000,
                      'cache_read_input_tokens': tokens - 1004, 'output_tokens': 9},
        },
    })


def user(pad=0):
    return json.dumps({'type': 'user', 'isSidechain': False,
                       'message': {'role': 'user', 'content': 'y' * pad}})


def compact_boundary():
    return json.dumps({'type': 'system', 'subtype': 'compact_boundary', 'isSidechain': False})


def write_transcript(tmp_path, lines, name='t.jsonl', trailing_newline=True):
    path = tmp_path / name
    text = '\n'.join(lines) + ('\n' if trailing_newline else '')
    path.write_text(text, encoding='utf-8')
    return str(path)


# --- reverse_lines ---

def test_reverse_lines_yields_lines_newest_first(tmp_path):
    t = write_transcript(tmp_path, ['one', 'two', 'three'])
    assert list(cs.reverse_lines(t)) == ['three', 'two', 'one']


def test_reverse_lines_skips_blank_lines_and_handles_missing_trailing_newline(tmp_path):
    t = write_transcript(tmp_path, ['one', '', 'two'], trailing_newline=False)
    assert list(cs.reverse_lines(t)) == ['two', 'one']


def test_reverse_lines_rejoins_lines_split_across_blocks(tmp_path):
    lines = ['line-%03d-%s' % (i, 'z' * (i % 17)) for i in range(200)]
    t = write_transcript(tmp_path, lines)
    assert list(cs.reverse_lines(t, block=64)) == list(reversed(lines))


def test_reverse_lines_stops_at_byte_cap_and_drops_the_partial_line(tmp_path):
    lines = ['%010d' % i for i in range(100)]        # 11 bytes per line with newline
    t = write_transcript(tmp_path, lines)
    assert list(cs.reverse_lines(t, block=16, max_bytes=55)) == list(reversed(lines))[:5]
    assert list(cs.reverse_lines(t, block=16, max_bytes=60)) == list(reversed(lines))[:5]


@pytest.mark.parametrize('block', [1, 2, 3])
def test_reverse_lines_keeps_multibyte_utf8_intact_across_tiny_blocks(tmp_path, block):
    lines = ['caf\u00e9', '\u20ac 5', '\U0001F600 smile', 'mixed \u00e9\u20ac\U0001F600']
    t = write_transcript(tmp_path, lines)
    assert list(cs.reverse_lines(t, block=block)) == list(reversed(lines))


def test_latest_usage_finds_newest_usage_with_crlf_line_endings(tmp_path):
    path = tmp_path / 'crlf.jsonl'
    lines = [assistant(tokens=100_000), user(), assistant(tokens=150_000), user()]
    path.write_bytes(('\r\n'.join(lines) + '\r\n').encode('utf-8'))
    assert cs.latest_usage(str(path)) == (150_000, 'claude-opus-5-5', None)


# --- latest_usage: AC-1.7 / AC-1.8 ---

def test_newest_main_chain_usage_wins_over_older_and_sidechain_lines():
    assert cs.latest_usage(fixture('main_chain.jsonl')) == (133_533, 'claude-opus-5-5', None)


def test_newer_compact_boundary_means_after_compaction():
    assert cs.latest_usage(fixture('compacted.jsonl')) == (None, None, 'after_compaction')


def test_usage_newer_than_compact_boundary_is_used():
    assert cs.latest_usage(fixture('compacted_then_resumed.jsonl')) == (42_000, 'claude-opus-5-5', None)


def test_usage_older_than_compact_boundary_is_unknown(tmp_path):
    t = write_transcript(tmp_path, [assistant(tokens=380_000), compact_boundary()])
    assert cs.status_from_transcript(t, env={}, scopes=[])['reason'] == 'after_compaction'


def test_sidechain_compact_boundary_does_not_mark_main_chain_stale(tmp_path):
    boundary = json.dumps({'type': 'system', 'subtype': 'compact_boundary', 'isSidechain': True})
    t = write_transcript(tmp_path, [assistant(tokens=120_000), boundary])
    assert cs.latest_usage(t) == (120_000, 'claude-opus-5-5', None)


# --- latest_usage: AC-1.9 ---

@pytest.mark.parametrize('name', ['empty.jsonl', 'garbage.jsonl', 'no_usage.jsonl'])
def test_files_without_usable_usage_report_no_usage(name):
    assert cs.latest_usage(fixture(name)) == (None, None, 'no_usage')


def test_missing_file_reports_no_transcript(tmp_path):
    assert cs.latest_usage(str(tmp_path / 'absent.jsonl')) == (None, None, 'no_transcript')


def test_directory_instead_of_file_reports_read_error(tmp_path):
    assert cs.latest_usage(str(tmp_path))[2] == 'read_error'


def test_none_path_reports_no_transcript():
    assert cs.latest_usage(None) == (None, None, 'no_transcript')


# --- latest_usage: size ---

def test_usage_line_larger_than_one_block_is_read(tmp_path):
    t = write_transcript(tmp_path, [user(), assistant(150_000, pad=200_000), user(pad=100_000)])
    assert cs.latest_usage(t, block=4096) == (150_000, 'claude-opus-5-5', None)


def test_file_larger_than_cap_finds_usage_within_the_cap(tmp_path):
    filler = [user(pad=1000)] * 6000                 # ~6 MB
    t = write_transcript(tmp_path, [assistant(300_000)] + filler + [assistant(200_000)] + filler[:100])
    assert os.path.getsize(t) > 4 * 1024 * 1024
    assert cs.latest_usage(t) == (200_000, 'claude-opus-5-5', None)


def test_usage_beyond_the_cap_is_not_read(tmp_path):
    filler = [user(pad=1000)] * 6000
    t = write_transcript(tmp_path, [assistant(300_000)] + filler)
    assert cs.latest_usage(t) == (None, None, 'no_usage')


# --- context_window_for_model ---

@pytest.mark.parametrize('model,expected', [
    ('claude-opus-5-5', 1_000_000),           # native-1M by version
    ('claude-sonnet-6', 1_000_000),
    ('claude-sonnet-4-6', 200_000),
    ('claude-sonnet-4-6[1m]', 1_000_000),     # explicit 1M tag
    ('claude-3-7-sonnet-20250219', 200_000),
    ('us.anthropic.claude-haiku-4-5-20251001-v1:0', 200_000),
    ('gateway-custom-model', None),
    ('<synthetic>', None),
    (None, None),
])
def test_context_window_for_model(model, expected):
    assert cs.context_window_for_model(model) == expected


# --- status_from_transcript ---

def test_session_status_uses_model_from_the_usage_line():
    s = cs.status_from_transcript(fixture('main_chain.jsonl'), env={}, scopes=[])
    assert (s['status'], s['tokens'], s['model'], s['context_window'], s['window'], s['source']) == \
        ('known', 133_533, 'claude-opus-5-5', 1_000_000, 400_000, 'default')
    assert s['percent'] == 36


def test_session_status_on_200k_model(tmp_path):
    t = write_transcript(tmp_path, [assistant(150_300, model='claude-sonnet-4-6')])
    s = cs.status_from_transcript(t, env={}, scopes=[])
    assert (s['window'], s['compact_at'], s['percent']) == (200_000, 167_000, 90)


def test_disable_1m_forces_200k_in_session_mode():
    s = cs.status_from_transcript(fixture('main_chain.jsonl'),
                                  env={'CLAUDE_CODE_DISABLE_1M_CONTEXT': '1'}, scopes=[])
    assert (s['context_window'], s['window']) == (200_000, 200_000)


def test_unrecognised_model_without_window_is_no_model(tmp_path):
    t = write_transcript(tmp_path, [assistant(150_000, model='gateway-custom-model')])
    s = cs.status_from_transcript(t, env={}, scopes=[])
    assert (s['status'], s['reason'], s['model']) == ('unknown', 'no_model', 'gateway-custom-model')


def test_unrecognised_model_with_env_window_is_known_and_uncapped(tmp_path):
    t = write_transcript(tmp_path, [assistant(150_000, model='gateway-custom-model')])
    s = cs.status_from_transcript(t, env={'CLAUDE_CODE_AUTO_COMPACT_WINDOW': '2M'}, scopes=[])
    assert (s['status'], s['window'], s['source'], s['context_window']) == ('known', 2_000_000, 'env', None)


def test_unrecognised_model_with_settings_window_is_known(tmp_path):
    t = write_transcript(tmp_path, [assistant(150_000, model='gateway-custom-model')])
    s = cs.status_from_transcript(t, env={}, scopes=[('project', {'autoCompactWindow': 300_000})])
    assert (s['window'], s['source'], s['scope']) == (300_000, 'global_setting', 'project')


@pytest.mark.parametrize('name,reason', [
    ('empty.jsonl', 'no_usage'), ('garbage.jsonl', 'no_usage'), ('compacted.jsonl', 'after_compaction')])
def test_session_status_unknown_reasons(name, reason):
    s = cs.status_from_transcript(fixture(name), env={}, scopes=[])
    assert (s['status'], s['reason']) == ('unknown', reason)


def test_session_status_missing_transcript(tmp_path):
    s = cs.status_from_transcript(str(tmp_path / 'nope.jsonl'), env={}, scopes=[])
    assert (s['status'], s['reason']) == ('unknown', 'no_transcript')


def test_session_status_loads_scopes_from_project_dir(tmp_path, monkeypatch):
    project = tmp_path / 'proj'
    (project / '.claude').mkdir(parents=True)
    (project / '.claude' / 'settings.local.json').write_text(json.dumps({'autoCompactWindow': 500_000}))
    monkeypatch.setattr(cs, 'MANAGED_SETTINGS_PATHS', ())
    s = cs.status_from_transcript(fixture('main_chain.jsonl'), env={'CLAUDE_CONFIG_DIR': str(tmp_path / 'cfg')},
                                  project_dir=str(project))
    assert (s['window'], s['source'], s['scope']) == (500_000, 'global_setting', 'local')


def test_session_status_never_raises(monkeypatch):
    def boom(*a, **k):
        raise RuntimeError('boom')
    monkeypatch.setattr(cs, 'latest_usage', boom)
    s = cs.status_from_transcript(fixture('main_chain.jsonl'), env={}, scopes=[])
    assert (s['status'], s['reason']) == ('unknown', 'read_error')


# --- find_transcript ---

def _session_file(config_dir, project, session_id):
    d = config_dir / 'projects' / project
    d.mkdir(parents=True, exist_ok=True)
    p = d / (session_id + '.jsonl')
    p.write_text(user() + '\n')
    return str(p)


def test_find_transcript_locates_session_under_config_dir(tmp_path):
    expected = _session_file(tmp_path, '-repo-a', 'abc-123')
    _session_file(tmp_path, '-repo-b', 'other')
    assert cs.find_transcript('abc-123', env={'CLAUDE_CONFIG_DIR': str(tmp_path)}) == expected


def test_find_transcript_defaults_to_home_claude(tmp_path, monkeypatch):
    monkeypatch.setenv('HOME', str(tmp_path))
    expected = _session_file(tmp_path / '.claude', '-repo', 'sid')
    assert cs.find_transcript('sid', env={}) == expected


@pytest.mark.parametrize('session_id', ['', None, 'missing', '../x', 'a/b', '*', '?'])
def test_find_transcript_returns_none_for_missing_or_unsafe_ids(tmp_path, session_id):
    _session_file(tmp_path, '-repo', 'real')
    assert cs.find_transcript(session_id, env={'CLAUDE_CONFIG_DIR': str(tmp_path)}) is None


def test_find_transcript_rejects_id_with_trailing_newline(tmp_path):
    _session_file(tmp_path, '-repo', 'abc\n')
    assert cs.find_transcript('abc\n', env={'CLAUDE_CONFIG_DIR': str(tmp_path)}) is None


# --- format_line / format_percent ---

def known_status(tokens=310_000, window=400_000, source='default', scope=None):
    return cs.known(tokens, window, 1_000_000, source, scope, 'claude-opus-5-5')


def test_format_line_known_default():
    assert cs.format_line(known_status()) == \
        'Context: 310K of ~367K until auto-compact (84%) — limit 400K from default'


@pytest.mark.parametrize('source,scope,label', [
    ('env', None, 'env'),
    ('model_setting', 'user', 'model setting (user)'),
    ('global_setting', 'project', 'global setting (project)'),
])
def test_format_line_renders_source_readably(source, scope, label):
    assert cs.format_line(known_status(source=source, scope=scope)).endswith('from ' + label)


def test_format_line_rounds_k_half_up():
    s = cs.known(129_500, 1_000_000, 1_000_000, 'model_setting', 'user', 'm')
    assert cs.format_line(s).startswith('Context: 130K of ~967K until auto-compact (13%)')
    s = cs.known(129_499, 1_000_000, 1_000_000, 'model_setting', 'user', 'm')
    assert cs.format_line(s).startswith('Context: 129K of ')


def test_format_line_stays_within_100_chars_in_the_widest_case():
    s = cs.known(9_999_999, 9_999_999, None, 'global_setting', 'managed', 'm')
    assert len(cs.format_line(s)) <= 100


def test_format_line_unknown():
    assert cs.format_line(cs.unknown('after_compaction')) == 'Context: unknown (after_compaction)'


def test_format_percent():
    assert cs.format_percent(known_status()) == '84 default'
    assert cs.format_percent(known_status(source='model_setting', scope='user')) == '84 model_setting'
    assert cs.format_percent(cs.unknown('no_usage')) == ''


# --- log_status_event (ADR-9) ---

def test_log_appends_one_allow_listed_line(tmp_path):
    env = {'CLAUDE_PLUGIN_DATA': str(tmp_path / 'data')}
    assert cs.log_status_event(known_status(source='model_setting', scope='user'), 'skill', env=env)
    assert cs.log_status_event(cs.unknown('no_usage', model='claude-opus-5-5'), 'nudge', env=env, nudged=75)
    lines = (tmp_path / 'data' / 'context-status.jsonl').read_text().splitlines()
    first, second = (json.loads(x) for x in lines)
    assert set(first) == {'ts', 'caller', 'result', 'source', 'scope', 'percent', 'nudged'}
    assert (first['caller'], first['result'], first['source'], first['scope'], first['percent'], first['nudged']) == \
        ('skill', 'known', 'model_setting', 'user', 84, None)
    assert (second['caller'], second['result'], second['source'], second['percent'], second['nudged']) == \
        ('nudge', 'unknown', None, None, 75)
    assert len(first['ts']) == 20 and first['ts'].endswith('Z')
    assert all(len(x.encode()) < 4096 for x in lines)


def test_log_contains_no_model_or_path(tmp_path):
    env = {'CLAUDE_PLUGIN_DATA': str(tmp_path)}
    cs.log_status_event(known_status(), 'skill', env=env)
    text = (tmp_path / 'context-status.jsonl').read_text()
    assert 'claude-opus' not in text and str(tmp_path) not in text


def test_log_is_skipped_without_plugin_data(tmp_path):
    assert cs.log_status_event(known_status(), 'skill', env={}) is False


def test_log_rejects_unknown_caller_and_scrubs_values(tmp_path):
    env = {'CLAUDE_PLUGIN_DATA': str(tmp_path)}
    assert cs.log_status_event(known_status(), 'someone', env=env) is False
    bad = dict(known_status(), source='free text', scope='/etc/passwd', percent='99')
    assert cs.log_status_event(bad, 'skill', env=env, nudged='x')
    rec = json.loads((tmp_path / 'context-status.jsonl').read_text())
    assert (rec['source'], rec['scope'], rec['percent'], rec['nudged']) == (None, None, None, None)


def test_log_writes_with_a_single_append_write(tmp_path, monkeypatch):
    calls = []
    real_open, real_write = os.open, os.write

    def spy_open(path, flags, *a):
        calls.append(('open', flags))
        return real_open(path, flags, *a)

    def spy_write(fd, data):
        calls.append(('write', data))
        return real_write(fd, data)
    monkeypatch.setattr(cs.os, 'open', spy_open)
    monkeypatch.setattr(cs.os, 'write', spy_write)
    cs.log_status_event(known_status(), 'skill', env={'CLAUDE_PLUGIN_DATA': str(tmp_path)})
    opens = [c for c in calls if c[0] == 'open']
    writes = [c for c in calls if c[0] == 'write']
    assert len(opens) == 1 and opens[0][1] & os.O_APPEND
    assert len(writes) == 1 and writes[0][1].endswith(b'\n')


def test_log_never_raises(tmp_path):
    blocker = tmp_path / 'file'
    blocker.write_text('x')
    assert cs.log_status_event(known_status(), 'skill', env={'CLAUDE_PLUGIN_DATA': str(blocker / 'sub')}) is False
