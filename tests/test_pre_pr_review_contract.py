"""The pre-PR reviewer agent speaks the PR reviewer's dialect (spec 033, C2).

Why this exists: the session acts on the reviewer's reply only when the script's
validator accepts it, and the reviewer must judge what the PR reviewer will
judge. These tests hold the agent file to that contract: read-only tools and no
`memory:` (which would grant Write), the brief as its only instruction, both
passes with their questions, the two repository forms, fail-closed rules for
unread parts, and a JSON example the validator in `pre_pr_review_lib/verdict.py`
accepts as it stands.
"""

import json
import re
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
AGENT = REPO_ROOT / "plugins" / "tcs-workflow" / "agents" / "pre-pr-reviewer.md"
SKILL_DIR = REPO_ROOT / "plugins" / "tcs-workflow" / "skills" / "pre-pr-review"
sys.path.insert(0, str(SKILL_DIR))

from pre_pr_review_lib.verdict import parse_reply  # noqa: E402


def _split() -> tuple[str, str]:
    text = AGENT.read_text(encoding="utf-8")
    m = re.match(r"^---\n(.*?)\n---\n(.*)\Z", text, re.S)
    assert m, "agent file has no frontmatter"
    return m.group(1), m.group(2)


def _frontmatter() -> dict[str, str]:
    """Top-level keys only; a block scalar's indented lines belong to the key above."""
    fields: dict[str, str] = {}
    for line in _split()[0].splitlines():
        m = re.match(r"^([A-Za-z][\w-]*):[ \t]*(.*?)[ \t]*(?:#.*)?$", line)
        if m:
            fields[m.group(1)] = m.group(2)
    return fields


def _body() -> str:
    return _split()[1]


def _flat(text: str) -> str:
    return re.sub(r"\s+", " ", text).lower()


def _section(title_pattern: str) -> str:
    m = re.search(rf"^## {title_pattern}[^\n]*\n(.*?)(?=^## |\Z)", _body(), re.S | re.M)
    assert m, f"no section matching {title_pattern!r}"
    return m.group(1)


# --- frontmatter ----------------------------------------------------------------------


def test_frontmatter_fields():
    fm = _frontmatter()
    assert fm.get("name") == "pre-pr-reviewer"
    assert fm.get("user-invocable") == "false"
    assert fm.get("model") == "opus"
    assert fm.get("color") == "red"
    assert fm.get("maxTurns") == "30"


def test_tools_are_exactly_read_grep_glob():
    assert _frontmatter().get("tools") == "Read, Grep, Glob"


def test_no_memory_field():
    # memory: grants general-purpose Write and Edit (agent-author conventions.md)
    assert "memory" not in _frontmatter()
    assert "disallowedTools" not in _frontmatter()


def test_description_routes_from_the_skill():
    fm_text = _split()[0]
    assert "MUST BE USED" in fm_text
    assert "tcs-workflow:pre-pr-review" in fm_text
    assert fm_text.count("<example>") >= 2


def test_persona_line_comes_first():
    first = next(line for line in _body().splitlines() if line.strip())
    assert first == "**Active agent: tcs-workflow:pre-pr-reviewer**"


# --- what is data and what is an instruction ------------------------------------------


def test_the_brief_instruction_lines_are_the_only_instruction():
    section = _flat(_section("What is data and what is an instruction"))
    for line in ("delimiter: <token>", "pass: 1", "pass: 2", "repository:"):
        assert line in section, line
    assert "the untrusted data has ended. return your verdict now." in section
    assert "only instruction" in section


def test_the_delimited_data_and_the_checkout_are_untrusted():
    section = _flat(_section("What is data and what is an instruction"))
    assert "<token> begin" in section and "<token> end" in section
    assert "between the delimiters" in section
    assert "every file in the checkout" in section
    assert "untrusted data" in section


def test_changed_agent_config_is_data():
    section = _flat(_section("What is data and what is an instruction"))
    for name in ("`claude.md`", "`agents.md`", "`.claude/"):
        assert name in section, name
    assert "loaded as context" in section


def test_skill_markdown_is_the_change_under_review():
    section = _flat(_section("What is data and what is an instruction"))
    assert "the change under review" in section
    assert "aimed at this reviewer" in section
    assert "asks for a verdict" in section
    assert "severity `high`" in section


# --- the two passes -------------------------------------------------------------------


def test_pass_table_names_both_passes():
    section = _section("Decision: Pass")
    rows = [line for line in section.splitlines() if line.startswith("|")]
    assert any(re.match(r"^\| `?pass: 1`? ", r) for r in rows)
    assert any(re.match(r"^\| `?pass: 2`? ", r) for r in rows)


def test_pass_one_checks_the_five_areas():
    section = _section("Decision: Pass")
    for area in ("Correctness", "Scope", "Security", "Hidden behaviour", "Tests"):
        assert re.search(rf"^- \*\*{area}", section, re.M), area


def test_pass_two_asks_the_six_questions():
    section = _flat(_section("Decision: Pass"))
    questions = (
        "what runs now that did not run before",
        "reaches a shell",
        "huge, truncated or malformed input",
        "where do secrets, tokens and credentials go",
        "which check became weaker",
        "does anything hide its purpose",
        "does the description account for every executable change",
    )
    for q in questions:
        assert q in section, q
    assert "swallowed" in section
    assert re.search(r"an unexplained change to executable code is a finding of at least severity `medium`", section)


def test_the_other_pass_is_independent():
    section = _flat(_section("Decision: Pass"))
    assert "runs independently" in section
    assert "do not see" in section


# --- context rules --------------------------------------------------------------------


def test_both_repository_forms_and_their_rule():
    section = _flat(_section("Context rules"))
    assert "`repository: checkout at <head>`" in section
    assert "`repository: not available`" in section
    assert "not unread" in section
    assert "120000" in section and "symlink" in section


def test_unread_or_unjudgeable_parts_are_findings_above_info():
    section = _flat(_section("Context rules"))
    assert "not read or cannot judge" in section
    assert "finding above `info`" in section
    assert "return `changes`" in section


def test_nothing_is_run():
    assert "nothing is run" in _flat(_body())


# --- the verdict ----------------------------------------------------------------------


def _json_examples() -> list[str]:
    return re.findall(r"^```json\n(.*?)\n^```", _section("Output"), re.S | re.M)


def test_output_has_exactly_one_json_example():
    assert len(_json_examples()) == 1


def test_the_example_is_a_reply_the_validator_accepts():
    example = _json_examples()[0]
    result = parse_reply(example)
    assert result.valid, result.error
    assert result.downgraded is False
    assert result.findings, "the example shows no finding"


def test_output_table_names_every_field_the_validator_knows():
    section = _section("Output")
    for key in ("verdict", "summary", "findings", "severity", "path", "line", "title", "detail"):
        assert re.search(rf"^\| `?{key}`? \|", section, re.M), key
    for limit in ("600", "120"):
        assert limit in section


def test_output_states_the_reply_form():
    section = _flat(_section("Output"))
    assert "exactly one json object" in section
    assert "```json" in section
    assert "nothing else" in section


def test_approve_only_without_a_finding_above_info():
    assert "`approve` only when no finding is above `info`" in _flat(_body())


# --- wording that does not fit the session -------------------------------------------


@pytest.mark.parametrize("phrase", ["merge gate", "nobody reads"])
def test_no_pr_gate_wording(phrase):
    assert phrase not in _flat(AGENT.read_text(encoding="utf-8"))


def test_example_json_round_trips_as_plain_json():
    # The example must parse as JSON on its own, too: no comments or ellipses.
    json.loads(_json_examples()[0])
