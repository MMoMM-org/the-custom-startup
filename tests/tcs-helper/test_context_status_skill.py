"""T2.2 (spec 027): the context-status skill's SKILL.md.

The skill runs the provider CLI through a `!` line at load and tells Claude to
relay its one line `[ref: plan/phase-2.md, T2.2; SDD/Internal API Changes;
ADR-3; PRD/AC-5.1, AC-3.1]`. What is under test is its text: the frontmatter,
the exact command (quoted, because plugin paths may contain spaces), the
allow rule that lets it run without a prompt, and the relay and fallback
instructions.
"""

from __future__ import annotations

import fnmatch
import re
from pathlib import Path

import yaml

REPO_ROOT = Path(__file__).resolve().parents[2]
SKILL_MD = REPO_ROOT / "plugins" / "tcs-helper" / "skills" / "context-status" / "SKILL.md"
PROVIDER = REPO_ROOT / "plugins" / "tcs-helper" / "scripts" / "lib" / "context_status.py"
AGENTS_MD = REPO_ROOT / "AGENTS.md"

COMMAND = (
    'python3 "${CLAUDE_PLUGIN_ROOT}/scripts/lib/context_status.py" '
    '--session "${CLAUDE_SESSION_ID}" --format line --log skill'
)
BANG_LINE = "!`" + COMMAND + "`"
ALLOW_RULE = 'Bash(python3 "${CLAUDE_PLUGIN_ROOT}/scripts/lib/context_status.py" *)'
FALLBACK = "Context: unknown (status not available)"


def _split() -> tuple[dict, str]:
    text = SKILL_MD.read_text(encoding="utf-8")
    m = re.match(r"^---\n(.*?)\n---\n(.*)$", text, re.S)
    assert m, "SKILL.md has no frontmatter block"
    return yaml.safe_load(m.group(1)), m.group(2)


def _allowed_tools(front: dict) -> list[str]:
    value = front["allowed-tools"]
    return value if isinstance(value, list) else [value]


def test_frontmatter_names_the_skill_and_its_triggers():
    front, _ = _split()
    assert front["name"] == "context-status"
    description = front["description"]
    assert description.startswith("Use when")
    for phrase in ("/context-status", "how full is the context", "phase boundary"):
        assert phrase in description


def test_allowed_tools_is_exactly_the_provider_rule():
    front, _ = _split()
    assert _allowed_tools(front) == [ALLOW_RULE]


def test_allow_rule_matches_the_command():
    # Literal-text sanity check only: it does not prove Claude Code grants the permission.
    pattern = ALLOW_RULE[len("Bash("):-1]
    assert fnmatch.fnmatchcase(COMMAND, pattern)


def test_body_runs_the_provider_on_its_own_line():
    _, body = _split()
    assert BANG_LINE in body.splitlines()


def test_command_targets_the_provider_that_exists():
    assert PROVIDER.is_file()
    quoted = COMMAND.split('"')[1]
    plugin_dir = PROVIDER.parents[2]
    assert quoted.replace("${CLAUDE_PLUGIN_ROOT}", str(plugin_dir)) == str(PROVIDER)


def test_body_says_to_relay_the_line_verbatim_and_stop():
    _, body = _split()
    assert "verbatim" in body
    assert "Context:" in body
    assert re.search(r"\bstop\b", body, re.I)


def test_body_names_the_fallback_for_other_output():
    _, body = _split()
    assert FALLBACK in body
    assert "[shell command execution disabled by policy]" in body
    assert "(empty, or a placeholder" in body


def test_agents_md_lists_the_skill():
    assert re.search(r"[├└]── context-status/\s+#", AGENTS_MD.read_text(encoding="utf-8"))
