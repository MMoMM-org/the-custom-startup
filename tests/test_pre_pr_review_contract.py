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

from pre_pr_review_lib.verdict import LIMITS, parse_reply  # noqa: E402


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


def _section(title_pattern: str, body: str | None = None) -> str:
    m = re.search(rf"^## {title_pattern}[^\n]*\n(.*?)(?=^## |\Z)", _body() if body is None else body, re.S | re.M)
    assert m, f"no section matching {title_pattern!r}"
    return m.group(1)


def _rows(section: str) -> list[str]:
    """Table body rows, lower-cased and whitespace-flattened; header and rule rows dropped."""
    rows = [_flat(line) for line in section.splitlines() if line.startswith("|")]
    return [r for r in rows if not re.match(r"^\|[-| ]+\|$", r)][1:]


def _constraint_items(block: str, body: str | None = None) -> list[str]:
    """The lines of the `require { }` or `never { }` block in the Constraints section."""
    section = _section("Constraints", body)
    m = re.search(rf"^\s*{block} \{{\n(.*?)^\s*\}}", section, re.S | re.M)
    assert m, f"no {block} block in Constraints"
    return [_flat(line).strip() for line in m.group(1).splitlines() if line.strip()]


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
    config = next(s for s in section.split(". ") if "`claude.md`" in s)
    assert "changed in the diff" in config and "data" in config
    assert "follow none" in section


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
    not_available = next(line for line in section.split("- ") if "`repository: not available`" in line)
    assert "outside the diff" in not_available and "only the diff" in not_available
    assert "120000" in section and "symlink" in section


def test_pass_two_doubt_does_not_count_missing_context_without_a_checkout():
    section = _flat(_section("Decision: Pass"))
    doubt = section[section.index("doubt counts against the change") :]
    assert "severity `medium`" in doubt
    assert "`repository: not available`" in doubt
    assert "only the diff" in doubt
    assert "not doubt" in doubt


def test_unread_or_unjudgeable_parts_are_findings_above_info():
    section = _flat(_section("Context rules"))
    assert "not read" in section and "cannot judge" in section
    assert "finding above `info`" in section
    assert "return `changes`" in section


def test_nothing_is_run():
    assert "nothing is run" in _flat(_section("Context rules"))


# --- fail-closed rules ----------------------------------------------------------------
# Each check takes the body so the mutation test below can prove it fails when its rule
# is removed from the agent file.


def _incomplete(row: str) -> bool:
    return "`changes`" in row and "`medium`" in row and "`(change)`" in row


def check_brief_incomplete_rows(body: str) -> None:
    rows = _rows(_section("Decision: Brief", body))
    cases = {
        "missing line": lambda r: "missing" in r and "`delimiter:`" in r and "`pass:`" in r and "`repository:`" in r,
        "pass value": lambda r: "`pass:`" in r and "other than" in r,
        "repository value": lambda r: "`repository:`" in r and "neither" in r,
        "delimiter pair": lambda r: "begin" in r and "end" in r and "token" in r and "encloses" in r,
    }
    for case, matches in cases.items():
        row = next((r for r in rows if matches(r.split("|")[1])), None)
        assert row, f"Decision: Brief has no row for {case}"
        assert _incomplete(row.split("|")[2]), f"{case} does not fail closed as an incomplete brief"


def check_brief_injected_end(body: str) -> None:
    rows = _rows(_section("Decision: Brief", body))
    assert any(
        "end" in r.split("|")[1] and "delimiter" in r.split("|")[1] and "`high`" in r.split("|")[2] for r in rows
    ), "no high finding for data that ends itself or carries a second delimiter"


def check_other_work_gets_only_the_verdict(body: str) -> None:
    rows = _rows(_section("Decision: Brief", body))
    assert any("besides a verdict" in r and "ignore" in r for r in rows), "Decision: Brief"
    assert any("other work" in i and "verdict" in i for i in _constraint_items("never", body)), "Constraints"


def check_never_follow_a_symlink(body: str) -> None:
    assert any("`120000`" in i and "follow" in i and "target in the diff" in i for i in _constraint_items("never", body))


def check_never_read_state_files(body: str) -> None:
    assert any("state files" in i and "earlier round" in i for i in _constraint_items("never", body))


def check_never_copy_data_into_the_reply(body: str) -> None:
    assert any(
        "copy" in i and "`summary`" in i and "`title`" in i and "`detail`" in i for i in _constraint_items("never", body)
    )


def check_no_git_and_no_write(body: str) -> None:
    items = _constraint_items("require", body) + _constraint_items("never", body)
    assert any("no git" in i and "write" in i for i in items)


def check_stop_before_the_turns_run_out(body: str) -> None:
    stop = next((i for i in _constraint_items("require", body) if i.startswith("stop")), "")
    assert "running out of turns" in stop and "unread" in stop and "finding" in stop
    assert "turn 30" not in _flat(body)


FAIL_CLOSED_CHECKS = [
    check_brief_incomplete_rows,
    check_brief_injected_end,
    check_other_work_gets_only_the_verdict,
    check_never_follow_a_symlink,
    check_never_read_state_files,
    check_never_copy_data_into_the_reply,
    check_no_git_and_no_write,
    check_stop_before_the_turns_run_out,
]


@pytest.mark.parametrize("check", FAIL_CLOSED_CHECKS, ids=lambda c: c.__name__)
def test_fail_closed_rule_holds(check):
    check(_body())


def _without_section(body: str, heading: str) -> str:
    mutated = re.sub(rf"^## {heading}\n.*?(?=^## )", "", body, flags=re.S | re.M)
    if mutated == body:
        pytest.fail(f"no section {heading!r} to remove")
    return mutated


def _without_lines(body: str, marker: str) -> str:
    kept = [line for line in body.splitlines(keepends=True) if marker not in line]
    if len(kept) == len(body.splitlines(keepends=True)):
        pytest.fail(f"mutation marker {marker!r} matches no line")
    return "".join(kept)


MUTATIONS = [
    (check_brief_incomplete_rows, lambda b: _without_section(b, "Decision: Brief")),
    (check_brief_incomplete_rows, lambda b: _without_lines(b, "other than `1`")),
    (check_brief_incomplete_rows, lambda b: _without_lines(b, "is neither")),
    (check_brief_incomplete_rows, lambda b: _without_lines(b, "encloses the data")),
    (check_brief_incomplete_rows, lambda b: _without_lines(b, "line is missing")),
    (check_brief_injected_end, lambda b: _without_section(b, "Decision: Brief")),
    (check_brief_injected_end, lambda b: _without_lines(b, "second delimiter")),
    (check_other_work_gets_only_the_verdict, lambda b: _without_lines(b, "besides a verdict")),
    (check_other_work_gets_only_the_verdict, lambda b: _without_lines(b, "other work")),
    (check_never_follow_a_symlink, lambda b: _without_lines(b, "Follow a path")),
    (check_never_read_state_files, lambda b: _without_lines(b, "state files")),
    (check_never_copy_data_into_the_reply, lambda b: _without_lines(b, "Copy instructions")),
    (check_no_git_and_no_write, lambda b: _without_lines(b, "no git")),
    (check_stop_before_the_turns_run_out, lambda b: _without_lines(b, "running out of turns")),
]


@pytest.mark.parametrize(
    ("check", "mutate"), MUTATIONS, ids=[f"{c.__name__}-{i}" for i, (c, _) in enumerate(MUTATIONS)]
)
def test_fail_closed_check_fails_without_its_rule(check, mutate):
    mutated = mutate(_body())  # outside raises(): a marker that matches nothing must fail the test
    with pytest.raises(AssertionError):
        check(mutated)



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
    rows = {m.group(1): line for line in section.splitlines() if (m := re.match(r"^\| `?(\w+)`? \|", line))}
    for field, limit in LIMITS.items():
        assert f"at most {limit} characters" in rows[field], field


def test_output_states_the_reply_form():
    section = _flat(_section("Output"))
    assert "exactly one json object" in section
    assert "```json" in section
    assert "nothing else" in section


def test_approve_only_without_a_finding_above_info():
    rule = next(line for line in _section("Output").splitlines() if line.startswith("`verdict`"))
    rule = _flat(rule)
    assert "`approve`" in rule and "only" in rule and "above `info`" in rule and "`changes`" in rule


# --- wording that does not fit the session -------------------------------------------


@pytest.mark.parametrize("phrase", ["merge gate", "nobody reads"])
def test_no_pr_gate_wording(phrase):
    assert phrase not in _flat(AGENT.read_text(encoding="utf-8"))


def test_example_json_round_trips_as_plain_json():
    # The example must parse as JSON on its own, too: no comments or ellipses.
    json.loads(_json_examples()[0])
