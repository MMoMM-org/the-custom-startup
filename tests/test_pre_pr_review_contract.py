"""The pre-PR reviewer agent and the loop skill hold to their contract (spec 033, C2 and C1).

Why the agent part exists: the session acts on the reviewer's reply only when the script's
validator accepts it, and the reviewer must judge what the PR reviewer will
judge. These tests hold the agent file to that contract: read-only tools and no
`memory:` (which would grant Write), the brief as its only instruction, both
passes with their questions, the two repository forms, fail-closed rules for
unread parts, and a JSON example the validator in `pre_pr_review_lib/verdict.py`
accepts as it stands. The skill part (at the end) holds the loop skill to the
Runtime View and the fallback table: the cache-only script lookup, the brief, the
round order and the PR step.
"""

import fnmatch
import json
import re
import shlex
import sys
from pathlib import Path

import pytest
import yaml

REPO_ROOT = Path(__file__).resolve().parents[1]
AGENT = REPO_ROOT / "plugins" / "tcs-workflow" / "agents" / "pre-pr-reviewer.md"
SKILL_DIR = REPO_ROOT / "plugins" / "tcs-workflow" / "skills" / "pre-pr-review"
sys.path.insert(0, str(SKILL_DIR))

from pre_pr_review_lib.verdict import LIMITS, parse_reply  # noqa: E402


def _split(path: Path = AGENT) -> tuple[str, str]:
    text = path.read_text(encoding="utf-8")
    m = re.match(r"^---\n(.*?)\n---\n(.*)\Z", text, re.S)
    assert m, f"{path.name} has no frontmatter"
    return m.group(1), m.group(2)


def _frontmatter(path: Path = AGENT) -> dict[str, str]:
    """Top-level keys only; a block scalar's indented lines belong to the key above."""
    fields: dict[str, str] = {}
    for line in _split(path)[0].splitlines():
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


# ======================================================================================
# The loop skill (spec 033, C1)
#
# The skill owns every action with side effects: it runs the script from the plugin
# cache, dispatches the agent, fixes or rejects, and opens the PR in every case it is
# reached. These tests hold its text to the SDD's Runtime View and fallback table.

SKILL = SKILL_DIR / "SKILL.md"
LOOP = SKILL_DIR / "reference" / "loop.md"
PR_DESCRIPTION = SKILL_DIR / "reference" / "pr-description.md"
SKILL_FILES = (SKILL, LOOP, PR_DESCRIPTION)
SCRIPT_COMMANDS = ("init", "round", "record", "reject", "carry", "verdict", "summary", "yolo-log",
                   "skipped-note", "clear")


def _skill_body() -> str:
    return _split(SKILL)[1]


def _step(number: int, body: str | None = None) -> str:
    """One `### <n>. …` workflow step, up to the next step or section."""
    text = _skill_body() if body is None else body
    m = re.search(rf"^### {number}\. [^\n]*\n(.*?)(?=^### |^## |\Z)", text, re.S | re.M)
    assert m, f"no workflow step {number}"
    return m.group(1)


def _loop() -> str:
    return LOOP.read_text(encoding="utf-8")


def test_skill_frontmatter():
    fm = _frontmatter(SKILL)
    assert fm.get("name") == "pre-pr-review"
    assert fm.get("user-invocable") == "false"
    assert fm.get("allowed-tools") == "Agent, Bash, Read, Write, Edit, Grep, Glob, AskUserQuestion, Skill"
    assert fm.get("description")


def test_skill_body_fits_the_budget():
    assert len(_skill_body().encode()) <= 17_000


@pytest.mark.parametrize("path", SKILL_FILES, ids=lambda p: p.name)
def test_no_unescaped_positional_argument(path):
    assert not re.search(r"(?<!\\)\$[0-9]", path.read_text(encoding="utf-8"))


@pytest.mark.parametrize("path", SKILL_FILES, ids=lambda p: p.name)
def test_never_calls_a_pre_pr_result_approved(path):
    assert "approved" not in _flat(path.read_text(encoding="utf-8"))


# --- the script lookup (ADR-4) --------------------------------------------------------


def check_lookup_refuses_a_project_copy(body: str) -> None:
    step = _flat(_step(1, body))
    assert "base directory for this skill" in step
    assert "inside the current project" in step and "not found" in step
    assert "find \"$home/.claude/plugins/cache\" -path '*/tcs-workflow/*/skills/pre-pr-review/pre_pr_review.py'" in step
    assert "sort -v | tail -1" in step
    assert any("never run" in s and "project" in s for s in step.split(". ")), "no rule against a project copy"


def test_lookup_uses_the_cache_and_refuses_a_project_copy():
    check_lookup_refuses_a_project_copy(_skill_body())


@pytest.mark.parametrize("marker", ["inside the current project", "sort -V", "Never run"])
def test_lookup_check_fails_without_its_rule(marker):
    mutated = _without_lines(_skill_body(), marker)
    with pytest.raises(AssertionError):
        check_lookup_refuses_a_project_copy(mutated)


# --- commands, order, baseline ----------------------------------------------------------


@pytest.mark.parametrize("command", SCRIPT_COMMANDS)
def test_every_script_command_is_named(command):
    assert f"`{command}" in _skill_body() or f" {command} " in _skill_body(), command


def test_init_runs_before_drafting_and_the_baseline_once():
    body = _skill_body()
    assert body.index("init --route") < body.index("### 3. Draft")
    start = _flat(_step(2))
    assert "--test-cmd" in start and "once" in start and "baseline" in start
    assert "suite-gate.md" in start


def test_a_fix_is_committed_only_without_a_failure_outside_the_baseline():
    loop = _flat(_loop())
    commit = next(s for s in loop.split(". ") if "commit" in s and "baseline" in s)
    assert "outside the baseline" in commit and "only" in commit


def test_fix_rules_in_order():
    fix = _flat(_section("Fix", _loop()))
    order = [fix.index(p) for p in ("failing test", "class", "test command", "commit")]
    assert order == sorted(order), order
    assert "no test can show" in fix


def test_reject_and_carry_rules():
    loop = _loop()
    reject = _flat(_section("Reject", loop))
    assert "reject --id" in reject and "--reason" in reject
    carry = _flat(_section("Carry", loop))
    assert "candidate=" in carry and "carry --id" in carry and "--same-as" in carry


def test_rejections_never_reach_the_next_reviewer():
    loop = _flat(_loop())
    assert any("never" in s and "rejection" in s and "next reviewer" in s for s in loop.split(". "))


# --- the PR body ------------------------------------------------------------------------


def test_the_body_holds_no_review_before_the_summary_block():
    text = _flat(_skill_body())
    rule = next(s for s in text.split(". ") if "no findings, fixes or rejections" in s)
    assert "`summary`" in rule
    redraft = next(s for s in text.split(". ") if "redraft" in s)
    assert "only" in redraft and "changed-file list" in redraft and "differs" in redraft


def test_pr_description_reference_covers_title_template_issue():
    text = _flat(PR_DESCRIPTION.read_text(encoding="utf-8"))
    assert "conventional commits" in text
    assert "pull_request_template.md" in text
    assert "--issue" in text and "--spec" in text
    assert "no findings, fixes or rejections" in text


# --- a round -----------------------------------------------------------------------------


def test_the_brief_carries_fence_and_instruction_lines():
    step = _flat(_step(4))
    # `pass: <p>` and its value are held by check_brief_pass_line_renders; the fence and
    # the `input:` line by the ADR-2 checks at the end of this file.
    for line in ("delimiter: <token>", "pass: <p>", "repository: checkout at <head>"):
        assert line in step, line


def test_both_passes_are_dispatched_in_parallel():
    step = _flat(_step(4))
    assert "`subagent_type: tcs-workflow:pre-pr-reviewer`" in step
    dispatch = next(s for s in step.split(". ") if "parallel" in s)
    assert "pass2=yes" in dispatch


def test_the_reply_is_written_before_record():
    step = _flat(_step(4))
    assert "round-<n>-pass-<p>.json" in step
    assert step.index("round-<n>-pass-<p>.json") < step.index("record --pass")


def test_invalid_reply_and_head_moved():
    step = _flat(_step(4))
    invalid = next(s for s in step.split(". ") if "valid=no" in s)
    assert "once" in invalid and "dispatch" in invalid
    moved = next(s for s in step.split(". ") if "reason=head_moved" in s)
    assert "`round`" in moved and "again" in moved


# --- limit, YOLO -------------------------------------------------------------------------


def test_the_limit_question_has_three_options():
    step = _flat(_step(6))
    assert "askuserquestion" in step
    assert "fix further" in step and "round --extend" in step
    assert "reject" in step
    assert "open with the findings listed" in step


def test_yolo_logs_after_the_pr_exists():
    body = _skill_body()
    assert "summary --yolo" in body
    step = _step(7)
    assert step.index("gh pr create") < step.index("yolo-log")
    assert step.index("yolo-log") < step.index("`clear`")


# --- fallbacks -------------------------------------------------------------------------


def _fallback_row(body: str, *keys: str) -> str:
    rows = _rows(_section("Fallbacks", body))
    row = next((r for r in rows if all(k in r.split("|")[1] for k in keys)), None)
    assert row, f"no fallback row for {keys}"
    return row


def check_fallbacks(body: str) -> None:
    row = _fallback_row(body, "script not found")
    assert "did not run" in row and "skipped" in row and "open" in row
    row = _fallback_row(body, "empty_diff")
    assert "no pr" in row and "pr=none" in row
    row = _fallback_row(body, "dirty")
    assert "no_base" in row.split("|")[1]
    assert "ask" in row and "yolo" in row and "stop" in row
    row = _fallback_row(body, "command -v gh")
    assert "body" in row and "url" in row and "pr=none" in row
    row = _fallback_row(body, "push")
    assert "gh pr create" in row.split("|")[1]
    assert "once" in row and "ask" in row


def test_fallback_table():
    check_fallbacks(_skill_body())


@pytest.mark.parametrize("marker", ["script not found", "`empty_diff`", "`dirty`", "command -v gh", "fails"])
def test_fallback_check_fails_without_its_row(marker):
    mutated = _without_lines(_section("Fallbacks", _skill_body()), marker)
    with pytest.raises(AssertionError):
        check_fallbacks("## Fallbacks\n" + mutated)


def test_the_skipped_block_is_written_without_the_script():
    section = _section("Fallbacks", _skill_body())
    assert "Pre-PR review did not run: script not found. The PR reviewer still decides." in section


# --- opening the PR --------------------------------------------------------------------


def test_push_is_its_own_call():
    step = _step(7)
    line = next(line for line in step.splitlines() if 'git push -u origin "<b>"' in line)
    assert "own call" in line


def test_gh_pr_create_form():
    step = _step(7)
    line = next(line for line in step.splitlines() if "gh pr create" in line and "--head" in line)
    for flag in ('--head "<b>"', '--base "<default>"', "--title", '--body-file "<stateDir>/body.md"'):
        assert flag in line, flag


def test_ignored_config_is_reported():
    step = _flat(_step(2))
    rule = next(s for s in step.split(". ") if "config=ignored" in s)
    assert "owner" in rule


def test_the_final_report_line():
    body = _skill_body()
    assert "PRE_PR_REVIEW=<clean|open_findings|unreviewed|skipped> pr=<url|none> rounds=<n>" in body
    report = _flat(_step(8))
    assert "not an approval" in report


# --- walkthrough gaps (T2.2) ------------------------------------------------------------


def test_the_limit_is_asked_before_any_fix():
    # A fix committed after round 3 moves HEAD, and the summary then says the review did not complete.
    step = _flat(_step(5))
    rule = next(s for s in step.split("- ") if "round 3 or later" in s)
    assert "step 6 first" in rule and "before any fix" in rule


def test_synthetic_findings_come_from_round_and_verdict():
    step = _flat(_step(5))
    assert "`r<n>-limit` when `round` printed `unreviewable=`" in step
    assert "`r<n>-p<p>-verdict`" in step


def check_pr_without_review_defaults(body: str) -> None:
    section = _flat(_section("Fallbacks", body))
    assert "git branch --show-current" in section and "outside the repository" in section
    assert "git symbolic-ref --short refs/remotes/origin/head" in section
    assert "`origin/` prefix" in section and "(else `main`)" in section


def test_a_pr_without_review_needs_no_init_values():
    check_pr_without_review_defaults(_skill_body())


# --- review findings on T2.2 ------------------------------------------------------------
# Each check takes the text it judges, so the mutation test below proves it fails when its
# rule is removed.


def _brief_template(body: str) -> str:
    m = re.search(r"^   ```\n(.*?)^   ```", _step(4, body), re.S | re.M)
    assert m, "step 4 has no brief template"
    return m.group(1)


def check_brief_pass_line_renders(body: str) -> None:
    # The template line, with <P> replaced as the step says, must be exactly the agent's line.
    lines = [line.strip() for line in _brief_template(body).splitlines()]
    assert "pass: <P>" in lines, "the template has no `pass: <P>` line"
    step = _step(4, body)
    for number in ("1", "2"):
        m = re.search(rf"`<P>` is `([^`]+)` for pass {number}|and `([^`]+)` for pass {number}", step)
        assert m, f"step 4 does not say what <P> is for pass {number}"
        value = m.group(1) or m.group(2)
        assert "pass: <P>".replace("<P>", value) == f"pass: {number}", value


def check_tests_value_rule(body: str) -> None:
    step = _flat(_step(4, body))
    assert "`pass` when it shows no failure outside the baseline" in step
    assert "`fail` when it shows one" in step
    assert "`not_run` only when no test run covers the current head" in step
    assert "no run happened since the last commit" not in step, "reads every fix round as `not_run`"
    assert "round 1 after a completed baseline is `pass`" in step
    assert "a baseline with known failures is still `pass`" in step


def check_fix_run_counts_for_the_next_round(body: str) -> None:
    # Live run (T3.3): loop.md tests, then commits, so a rule keyed to "since the last
    # commit" made every fix round `not_run`. The run that made the fix committable counts.
    step = _flat(_step(4, body))
    rule = next((s for s in step.split("- ") if "made the fix committable" in s), "")
    assert "counts for the next round" in rule
    assert "`pass` when it showed no failure outside the baseline" in rule
    assert "nothing changed between that run and the commit" in rule


def check_loop_fix_run_is_the_next_rounds_run(text: str) -> None:
    fix = _flat(_section("Fix", text))
    rule = next((s for s in fix.split(". ") if "next `round --tests`" in s), "")
    assert "run" in rule and "commit" in rule


def check_reply_file_holds_only_the_object(body: str) -> None:
    # Live run (T3.3): the harness frames and indents the agent's answer, so "verbatim"
    # was unclear. The file holds the JSON object only; `record` validates it.
    step = _flat(_step(4, body))
    assert "verbatim" not in step
    assert "only the agent's json object" in step
    assert "one ```json fence" in step
    assert "harness frame or indentation around it removed" in step
    assert "nothing inside the object is changed" in step
    assert "`record` validates it" in step


def check_same_round_duplicates(text: str) -> None:
    section = _flat(_section("Both passes", text))
    assert "same round" in section and "same path, same problem" in section
    assert "handled once" in section and "one fix covers both ids" in section
    assert "same reason" in section and "reject each id" in section


def check_limit_route_in_round(body: str) -> None:
    assert "`reason=limit`: step 6" in _step(4, body)


def check_dirty_restores_only_own_files(body: str) -> None:
    step = _flat(_step(4, body))
    rule = next((s for s in step.split(". ") if "`reason=dirty`" in s), "")
    assert "only files this loop changed" in rule and "never the owner's edits" in rule


def check_verdict_is_run_in_step_5(body: str) -> None:
    first = next(line for line in _step(5, body).splitlines() if line.strip())
    assert first.startswith("Run `verdict`")


def check_verdict_after_rejects_only(body: str) -> None:
    step = _flat(_step(5, body))
    rule = next((s for s in step.split("- ") if "nothing was committed since the round" in s), "")
    assert "run `verdict` again" in rule and "`approve`" in rule and "step 7" in rule
    assert "after a commit" in rule and "step 4" in rule


def check_clear_skipped_without_gh(body: str) -> None:
    line = next((line for line in _step(7, body).splitlines() if "`clear`" in line), "")
    assert "not when `gh` is missing" in line


def check_push_failure_under_yolo(body: str) -> None:
    row = _fallback_row(body, "push")
    assert "yolo: stop and report" in row and "nobody can be asked" in row


def _forbidden_characters_ok(line: str) -> bool:
    line = _flat(line)
    return all(c in line for c in ("double quote", "backtick", "dollar sign", "backslash", "exclamation mark"))


def check_title_characters(text: str) -> None:
    assert any(_forbidden_characters_ok(line) for line in _section("Title", text).splitlines())


def check_reason_characters(text: str) -> None:
    assert any(_forbidden_characters_ok(line) for line in _section("Reject", text).splitlines())


def _pr_description() -> str:
    return PR_DESCRIPTION.read_text(encoding="utf-8")


REVIEW_CHECKS = [
    (check_brief_pass_line_renders, _skill_body, "`<P>` is"),
    (check_tests_value_rule, _skill_body, "known failures"),
    (check_fix_run_counts_for_the_next_round, _skill_body, "made the fix committable"),
    (check_loop_fix_run_is_the_next_rounds_run, _loop, "next `round --tests`"),
    (check_reply_file_holds_only_the_object, _skill_body, "harness frame"),
    (check_same_round_duplicates, _loop, "handled once"),
    (check_limit_route_in_round, _skill_body, "`reason=limit`"),
    (check_dirty_restores_only_own_files, _skill_body, "`reason=dirty`"),
    (check_verdict_is_run_in_step_5, _skill_body, "Run `verdict`, then"),
    (check_verdict_after_rejects_only, _skill_body, "nothing was committed since the round"),
    (check_clear_skipped_without_gh, _skill_body, "Run `clear`"),
    (check_push_failure_under_yolo, _skill_body, "nobody can be asked"),
    (check_title_characters, _pr_description, "exclamation mark"),
    (check_reason_characters, _loop, "exclamation mark"),
    (check_pr_without_review_defaults, _skill_body, "symbolic-ref"),
]
REVIEW_IDS = [c.__name__ for c, _, _ in REVIEW_CHECKS]


@pytest.mark.parametrize(("check", "source", "marker"), REVIEW_CHECKS, ids=REVIEW_IDS)
def test_review_rule_holds(check, source, marker):
    check(source())


@pytest.mark.parametrize(("check", "source", "marker"), REVIEW_CHECKS, ids=REVIEW_IDS)
def test_review_check_fails_without_its_rule(check, source, marker):
    mutated = _without_lines(source(), marker)  # outside raises(): a marker that matches nothing must fail
    with pytest.raises(AssertionError):
        check(mutated)


def test_script_placeholders_are_quoted_in_commands():
    assert '`cd "<root>" && python3 "<script>" <command> …`' in _skill_body()
    assert 'record --pass <P> --file "<that path>"' in _step(4)
    assert 'cd "<root>" && python3 "<script>" reject --id <id> --reason "<reason>"' in _loop()


# --- the agent reads the fence as the orchestrator's, not as data ---------------------


def check_fence_is_not_data(body: str) -> None:
    section = _flat(_section("What is data and what is an instruction", body))
    rule = next((s for s in section.split(". ") if "before the `delimiter:` line" in s), "")
    assert "fence" in rule and "not data" in rule and "incomplete" in rule


def test_the_fence_paragraph_is_not_data():
    check_fence_is_not_data(_body())


def test_fence_check_fails_without_its_rule():
    mutated = _without_lines(_body(), "orchestrator's fence")
    with pytest.raises(AssertionError):
        check_fence_is_not_data(mutated)


def test_description_does_not_say_the_brief_starts_with_delimiter():
    assert 'starts with "delimiter:"' not in _split()[0]


# --- the three routes (spec 033, C4) ----------------------------------------------------

PLUGINS = REPO_ROOT / "plugins"
INCREMENTAL = PLUGINS / "tcs-workflow" / "skills" / "implement-incremental" / "SKILL.md"
DIRECT = PLUGINS / "tcs-workflow" / "skills" / "implement-direct" / "SKILL.md"
FINISH = PLUGINS / "tcs-helper" / "skills" / "finish-branch" / "SKILL.md"
CALL = "Skill(tcs-workflow:pre-pr-review)"
SKIPPED = "pre-PR review skipped: the pre-PR review skill is not available"


def _route_body(path: Path) -> str:
    return _split(path)[1]


def _arms(body: str, step: int) -> list[str]:
    """The `active =>` line of a workflow step, split into its arms (`; on <option> …`)."""
    line = next((l for l in _step(step, body).splitlines() if l.strip().startswith("active =>")), "")
    assert line, f"no active arm in step {step}"
    return [a.strip() for a in line.split("; on ")]


def check_pr_arm_calls_the_review(body: str, step: int, route: str) -> None:
    arms = _arms(body, step)
    assert "Commit + PR | Commit only | Skip" in arms[0]
    pr = next((a for a in arms[1:] if a.startswith("Commit + PR")), "")
    assert CALL in pr and f"--route {route}" in pr and "--test-cmd" in pr
    assert "opens the PR" in pr
    assert pr.index("commit") < pr.index(CALL), "commit before the review"
    for other in ("Commit only", "Skip"):
        arm = next((a for a in arms[1:] if a.startswith(other)), "")
        assert arm and CALL not in arm, other
    assert _step(step, body).count(CALL) == 1, "the review is called from the PR arm only"


ROUTE_ARMS = [(INCREMENTAL, 7, "incremental"), (DIRECT, 5, "direct")]
ROUTE_IDS = ["incremental", "direct"]


@pytest.mark.parametrize(("path", "step", "route"), ROUTE_ARMS, ids=ROUTE_IDS)
def test_commit_and_pr_calls_the_review(path, step, route):
    check_pr_arm_calls_the_review(_route_body(path), step, route)


@pytest.mark.parametrize(("path", "step", "route"), ROUTE_ARMS, ids=ROUTE_IDS)
def test_pr_arm_check_fails_without_the_call(path, step, route):
    mutated = _without_lines(_route_body(path), CALL)
    with pytest.raises(AssertionError):
        check_pr_arm_calls_the_review(mutated, step, route)


@pytest.mark.parametrize(("path", "step", "route"), ROUTE_ARMS, ids=ROUTE_IDS)
def test_no_git_arm_does_not_call_the_review(path, step, route):
    none = next(l for l in _step(step, _route_body(path)).splitlines() if l.strip().startswith("none"))
    assert CALL not in none


def check_direct_never_names_only_the_per_task_chain(body: str) -> None:
    never = _section("Constraints", body).split("**Never:**")[1]
    item = _flat(next((l for l in never.splitlines() if "review chain" in l), ""))
    assert "per-task review chain" in item
    assert "single whole-diff pre-pr review" in item and "step 5" in item and "not that chain" in item


def test_direct_never_list_keeps_the_per_task_chain_out():
    check_direct_never_names_only_the_per_task_chain(_route_body(DIRECT))


def test_direct_never_check_fails_without_its_rule():
    mutated = _without_lines(_route_body(DIRECT), "review chain")
    with pytest.raises(AssertionError):
        check_direct_never_names_only_the_per_task_chain(mutated)


def test_finish_branch_may_call_a_skill():
    assert _frontmatter(FINISH).get("allowed-tools") == "Bash, AskUserQuestion, Skill"


def _option(number: int, body: str) -> str:
    m = re.search(rf"^#### Option {number} [^\n]*\n(.*?)(?=^#{{1,4}} )", body, re.S | re.M)
    assert m, f"no option {number}"
    return m.group(1)


def check_option_2_reviews_first(body: str) -> None:
    option = _option(2, body)
    assert CALL in option and option.index(CALL) < option.find("git push"), "the review comes first"
    call = next((l for l in option.splitlines() if "--route" in l), "")
    assert "--route finish-branch" in call and "--test-cmd" in call
    flat = _flat(option)
    assert "yolo" in flat and "menu" in flat


def check_option_2_takes_the_url_from_the_report(body: str) -> None:
    flat = _flat(_option(2, body))
    rule = next((s for s in flat.split("- ") if "pr=<url>" in s), "")
    assert "pre_pr_review=" in flat and "keep the worktree" in flat
    assert "pr created: {url}" in rule


def check_option_2_pr_none_claims_no_pr(body: str) -> None:
    flat = _flat(_option(2, body))
    rule = next((s for s in flat.split("- ") if "pr=none" in s), "")
    assert "never" in rule and "pr created" in rule and "what the skill reported" in rule


def check_option_2_unavailable_skill(body: str) -> None:
    option = _option(2, body)
    assert f'"{SKIPPED}"' in option
    flat = _flat(option)
    rule = next((s for s in flat.split(". ") if "not available" in s and "say" in s), "")
    assert "continue" in rule
    create = next((l for l in option.splitlines() if "gh pr create" in l and "--body-file" in l), "")
    assert "--fill" in create
    append = next((l for l in option.splitlines() if "printf" in l and "$BODY_FILE" in l), "")
    assert ">>" in append


DID_NOT_FINISH = "pre-PR review did not finish"


def _pr_block(option: str) -> str:
    blocks = re.findall(r"```bash\n(.*?)```", option, re.S)
    block = next((b for b in blocks if "gh pr create" in b), "")
    assert block, "no block opens the PR"
    return block


def check_option_2_body_sentence_per_path(body: str) -> None:
    # Final drift (#397): a missing skill and an Open without review append different
    # sentences, so the block takes the path's sentence instead of hard-coding one.
    option = _option(2, body)
    block = _pr_block(option)
    lines = [line.strip() for line in block.splitlines()]
    assert 'NOTE="<sentence>"' in lines, "the block sets no per-path sentence"
    append = next((l for l in lines if l.startswith("printf") and "$BODY_FILE" in l), "")
    assert append == "printf '\\n%s\\n' \"$NOTE\" >> \"$BODY_FILE\"", append
    assert lines.index('NOTE="<sentence>"') < lines.index(append), "set before it is used"
    assert SKIPPED not in block and DID_NOT_FINISH not in block, "a hard-coded sentence"
    rule = _flat(next((l for l in option.splitlines() if "`<sentence>`" in l), ""))
    assert "same call" in rule
    assert f'"{_flat(SKIPPED)}" for a missing skill' in rule
    assert f'"{_flat(DID_NOT_FINISH)}" for open without review' in rule


def test_finish_branch_body_sentence_rule_holds():
    check_option_2_body_sentence_per_path(_route_body(FINISH))


@pytest.mark.parametrize("mutate", [
    lambda b: _replaced(b, '"$NOTE"', f'"{SKIPPED}"'),
    lambda b: _without_lines(b, 'NOTE="<sentence>"'),
    lambda b: _replaced(b, f', "{DID_NOT_FINISH}" for Open without review'),
    lambda b: _replaced(b, " in the same call"),
], ids=["hard-coded", "no-assignment", "no-did-not-finish", "not-same-call"])
def test_finish_branch_body_sentence_check_fails_without_its_rule(mutate):
    mutated = mutate(_route_body(FINISH))
    with pytest.raises(AssertionError):
        check_option_2_body_sentence_per_path(mutated)


FINISH_CHECKS = [
    (check_option_2_reviews_first, "--route finish-branch"),
    (check_option_2_takes_the_url_from_the_report, "pr=<url>"),
    (check_option_2_pr_none_claims_no_pr, "pr=none"),
    (check_option_2_unavailable_skill, "printf"),
]
FINISH_IDS = [c.__name__ for c, _ in FINISH_CHECKS]


@pytest.mark.parametrize(("check", "marker"), FINISH_CHECKS, ids=FINISH_IDS)
def test_finish_branch_rule_holds(check, marker):
    check(_route_body(FINISH))


@pytest.mark.parametrize(("check", "marker"), FINISH_CHECKS, ids=FINISH_IDS)
def test_finish_branch_check_fails_without_its_rule(check, marker):
    mutated = _without_lines(_route_body(FINISH), marker)
    with pytest.raises(AssertionError):
        check(mutated)


def test_the_yolo_jump_reaches_option_2():
    yolo = _step(4, _route_body(FINISH))
    assert "`YOLO_FINISH=pr`" in yolo and "jump to Option 2" in yolo


@pytest.mark.parametrize("number", [1, 3])
def test_merge_and_keep_do_not_call_the_review(number):
    assert "pre-pr-review" not in _option(number, _route_body(FINISH))


# ======================================================================================
# Phase 2 drift and ADR-2 revised (#397)
#
# ADR-2 (revised 2027-01-02): the brief names the round's input file and the reviewer
# reads it, instead of the skill copying it into the brief by hand. Each check takes the
# text it judges; the mutation list below proves each fails when its rule is removed.

from pre_pr_review_lib.verdict import RoundInput, limit_finding, verdict_finding  # noqa: E402

IMPLEMENTER_FENCE = ("mutation", "git archive", "600000", "background", "`claude_allow_*`")


def _replaced(text: str, old: str, new: str = "") -> str:
    if old not in text:
        pytest.fail(f"mutation target {old!r} not found")
    return text.replace(old, new)


def _inserted_in_step(body: str, number: int, line: str) -> str:
    step = _step(number, body)
    return body.replace(step, step + line + "\n", 1)


# --- the skill's brief ----------------------------------------------------------------


def check_brief_names_the_input_path(body: str) -> None:
    lines = [line.strip() for line in _brief_template(body).splitlines()]
    assert "input: <input>" in lines, "the brief has no `input:` line"
    assert lines.index("input: <input>") == lines.index("repository: checkout at <head>") + 1
    assert lines[-1] == "Read the input file up to its END line, then return your verdict."
    step = _flat(_step(4, body))
    assert "`<input>`" in step and "`input=`" in step and "absolute path" in step


def check_brief_has_no_copy_instruction(body: str) -> None:
    step = _flat(_step(4, body))
    for phrase in ("copy", "verbatim, without", "line-number prefixes", "offset", "content, verbatim"):
        assert phrase not in step, phrase


def check_brief_fence_is_the_reviewers(body: str) -> None:
    fence = _flat(_brief_template(body).splitlines()[0]).strip()
    assert fence.startswith("reviewer fence:")
    for part in ("read-only", "nothing is run", "no git", "as a finding"):
        assert part in fence, part
    for part in IMPLEMENTER_FENCE:
        assert part not in fence, part


# --- the skill's loop -----------------------------------------------------------------


def check_gh_missing_runs_yolo_log_after_the_push(body: str) -> None:
    row = _fallback_row(body, "command -v gh")
    assert "under yolo run `yolo-log` after the push" in row
    assert "no `clear`" in row
    assert "without `gh`: after the push" in _flat(_step(7, body))


def check_round_three_reject_only_asks_again(body: str) -> None:
    rule = next((s for s in _flat(_step(5, body)).split("- ") if "nothing was committed since the round" in s), "")
    assert "`changes` → step 4 (round 3 or later: step 6)" in rule
    reject = next((line for line in _step(6, body).splitlines() if "**Reject with reasons**" in line), "")
    assert "a finding left open asks this question again" in _flat(reject)


def check_recorded_round_is_not_recorded_again(body: str) -> None:
    # Final drift (#397): `record` refuses a pass already recorded valid, so the
    # refusal can fire for one pass while the other is still missing.
    rule = next((line for line in _step(4, body).splitlines() if "`reason=recorded`" in line), "")
    assert "that pass is already recorded" in rule
    assert "dispatch only a missing or invalid pass, else go on to step 5" in rule
    assert "re-run `round`" not in rule, "a dead clause: `round` never follows a refused record"


def check_delimiter_collision_skips_the_review(body: str) -> None:
    rule = _flat(next((line for line in _step(4, body).splitlines() if "`reason=delimiter`" in line), ""))
    assert "no round exists" in rule and "do not call `verdict`" in rule
    assert "open without review" in rule and "| stop" in rule and "yolo: open" in rule
    assert 'skipped-note --reason "delimiter collision"' in rule and "`skipped`" in rule
    assert "`unreviewed`" not in rule


def _synthetic_lines() -> tuple[str, str]:
    limit = limit_finding(RoundInput(n=1, pass2=False, passes={}, unreviewable="UNREVIEWABLE"))
    from pre_pr_review_lib.verdict import PassResult

    rnd = RoundInput(n=1, pass2=False, passes={"1": PassResult(valid=True, verdict="changes")}, unreviewable=None)
    changes = verdict_finding(rnd, "1")
    assert limit and changes
    return (
        f"R<N>-LIMIT {limit.severity} {limit.path} — "
        + limit.detail.replace("UNREVIEWABLE", "<unreviewable value>"),
        f"R<N>-P<P>-VERDICT {changes.severity} {changes.path} — {changes.detail}",
    )


def check_synthetic_findings_have_the_scripts_text(body: str) -> None:
    lines = [line.strip() for line in _step(5, body).splitlines()]
    for expected in _synthetic_lines():
        assert expected in lines, expected


def check_brief_incomplete_is_redispatched(body: str) -> None:
    step = _flat(_step(4, body))
    rule = next((s for s in step.split("- ") if "`valid=no`" in s), "")
    assert "once" in rule and "rebuilt" in rule and "brief is incomplete" in rule
    assert 'a finding titled "the brief is incomplete" is never fixed or rejected' in step


def check_loop_never_reruns_a_recorded_pass(text: str) -> None:
    rule = _flat(next((line for line in _section("Reject", text).splitlines() if "`R<N>-LIMIT`" in line), ""))
    assert "rerun the pass" not in rule and "`reason=recorded`" in rule


def check_loop_limit_has_three_ways(text: str) -> None:
    rule = _flat(next((line for line in _section("Reject", text).splitlines() if "`R<N>-LIMIT`" in line), ""))
    assert "fix the cause (split the change)" in rule and "reject them with a reason" in rule
    assert "`r<n>-limit` may also open with it listed (skill step 5)" in rule
    assert "refuses a pass already recorded" in rule and "finished round" not in rule


# --- the agent -------------------------------------------------------------------------


def _data_section(body: str) -> str:
    return _flat(_section("What is data and what is an instruction", body))


def check_agent_reads_the_input_file_to_end(body: str) -> None:
    section = _data_section(body)
    rule = next((s for s in section.split("- ") if "with an `input:` line" in s), "")
    assert "read it with read" in rule and "`offset` and `limit`" in rule
    assert "its `<token> end` line" in rule and "never stop before it" in rule
    assert "exactly as inline data" in rule and "untrusted data" in rule


def check_agent_accepts_inline_data(body: str) -> None:
    section = _data_section(body)
    rule = next((s for s in section.split("- ") if "without an `input:` line" in s), "")
    assert "inline" in rule and "between the delimiters" in rule


def check_agent_brief_parts_list(body: str) -> None:
    section = _data_section(body)
    parts = section[section.index("the brief has") : section.index("only instruction")]
    order = [parts.find(p) for p in ("optional fence paragraph", "instruction lines", "the data", "closing line")]
    assert -1 not in order and order == sorted(order), order
    assert "`input: <path>`" in parts
    assert "read the input file up to its end line, then return your verdict." in parts


def check_only_instruction_names_the_fence(body: str) -> None:
    rule = next((s for s in _data_section(body).split(". ") if "only instruction" in s), "")
    assert "fence paragraph" in rule and "instruction lines" in rule and "closing line" in rule


def check_input_file_failures_are_an_incomplete_brief(body: str) -> None:
    rows = _rows(_section("Decision: Brief", body))
    row = next((r for r in rows if "`input:`" in r.split("|")[1] and "missing" in r.split("|")[1]), "")
    assert row and "unreadable" in row.split("|")[1], "no row for a missing or unreadable input file"
    assert _incomplete(row.split("|")[2])
    pair = next((r for r in rows if "encloses" in r.split("|")[1]), "")
    assert "`input:` file" in pair.split("|")[1] and _incomplete(pair.split("|")[2])


def check_state_folder_ban_keeps_the_other_files(body: str) -> None:
    item = next((i for i in _constraint_items("never", body) if "state files" in i), "")
    for part in ("except the one file the `input:` line names", "rejections", "replies", "`state.json`"):
        assert part in item, part


def check_pass_two_covers_instruction_markdown(body: str) -> None:
    rows = _rows(_section("Decision: Pass", body))
    row = next((r for r in rows if r.startswith("| `pass: 2`")), "")
    assert "skill, agent or command markdown that tells an agent what to run" in row
    assert "script" in row and "hook" in row and "workflow" in row
    doubt = next((s for s in _flat(body).split(". ") if "doubt counts against" in s), "")
    assert "every changed line of executable code, including instructions in skill, agent and command markdown" in doubt


def check_approve_is_named_as_the_verdict(body: str) -> None:
    rest = _flat(body).replace("`approve`", "")
    assert "approv" not in rest, "approval wording outside the `approve` verdict (requirements Rule 5)"


def check_description_names_the_input_line(frontmatter: str) -> None:
    assert '"input:"' in frontmatter
    assert "script's `record` command" in frontmatter
    assert "verdict command" not in frontmatter


AGENT_FM = lambda: _split()[0]  # noqa: E731

DRIFT_CHECKS = [
    (check_brief_names_the_input_path, _skill_body, lambda b: _without_lines(b, "input: <input>")),
    (check_brief_has_no_copy_instruction, _skill_body,
     lambda b: _inserted_in_step(b, 4, "Read the input file whole and copy the text verbatim.")),
    (check_brief_fence_is_the_reviewers, _skill_body,
     lambda b: _replaced(b, "Reviewer fence: ", "Reviewer fence: mutation checks only in an isolated copy (git archive); ")),
    (check_gh_missing_runs_yolo_log_after_the_push, _skill_body,
     lambda b: _replaced(b, "under YOLO run `yolo-log` after the push")),
    (check_round_three_reject_only_asks_again, _skill_body, lambda b: _replaced(b, " (round 3 or later: step 6)")),
    (check_round_three_reject_only_asks_again, _skill_body, lambda b: _replaced(b, "a finding left open asks this question again")),
    (check_recorded_round_is_not_recorded_again, _skill_body, lambda b: _without_lines(b, "`reason=recorded`")),
    (check_recorded_round_is_not_recorded_again, _skill_body,
     lambda b: _replaced(b, "dispatch only a missing or invalid pass, else go on to step 5",
                         "dispatch only a missing or invalid pass, else go on to step 5 — re-run `round` only when a pass is invalid or missing")),
    (check_loop_limit_has_three_ways, _loop, lambda b: _replaced(b, "; `R<N>-LIMIT` may also open with it listed (SKILL step 5)")),
    (check_loop_limit_has_three_ways, _loop, lambda b: _replaced(b, "refuses a pass already recorded", "refuses a finished round")),
    (check_delimiter_collision_skips_the_review, _skill_body, lambda b: _replaced(b, "no round exists")),
    (check_synthetic_findings_have_the_scripts_text, _skill_body, lambda b: _without_lines(b, "R<N>-LIMIT medium")),
    (check_synthetic_findings_have_the_scripts_text, _skill_body, lambda b: _without_lines(b, "R<N>-P<P>-VERDICT medium")),
    (check_brief_incomplete_is_redispatched, _skill_body, lambda b: _without_lines(b, "is never fixed or rejected")),
    (check_loop_never_reruns_a_recorded_pass, _loop, lambda b: _replaced(b, "`reason=recorded`", "rerun the pass")),
    (check_agent_reads_the_input_file_to_end, _body, lambda b: _replaced(b, " — never stop before it")),
    (check_agent_reads_the_input_file_to_end, _body, lambda b: _without_lines(b, "With an `input:` line")),
    (check_agent_accepts_inline_data, _body, lambda b: _without_lines(b, "Without an `input:` line")),
    (check_agent_brief_parts_list, _body, lambda b: _without_lines(b, "optional fence paragraph")),
    (check_only_instruction_names_the_fence, _body, lambda b: _replaced(b, "The fence paragraph, the instruction lines", "The instruction lines")),
    (check_input_file_failures_are_an_incomplete_brief, _body, lambda b: _without_lines(b, "is missing or unreadable")),
    (check_state_folder_ban_keeps_the_other_files, _body, lambda b: _replaced(b, " — except the one file the `input:` line names")),
    (check_pass_two_covers_instruction_markdown, _body, lambda b: _replaced(b, ", or skill, agent or command Markdown that tells an agent what to run")),
    (check_pass_two_covers_instruction_markdown, _body, lambda b: _replaced(b, ", including instructions in skill, agent and command Markdown")),
    (check_approve_is_named_as_the_verdict, _body, lambda b: _replaced(b, "an `approve` verdict is trusted", "an approval is trusted")),
    (check_description_names_the_input_line, AGENT_FM, lambda b: _replaced(b, "script's `record` command", "script's verdict command")),
]
DRIFT_IDS = [f"{c.__name__}-{i}" for i, (c, _, _) in enumerate(DRIFT_CHECKS)]


@pytest.mark.parametrize(("check", "source", "mutate"), DRIFT_CHECKS, ids=DRIFT_IDS)
def test_drift_rule_holds(check, source, mutate):
    check(source())


@pytest.mark.parametrize(("check", "source", "mutate"), DRIFT_CHECKS, ids=DRIFT_IDS)
def test_drift_check_fails_without_its_rule(check, source, mutate):
    mutated = mutate(source())  # outside raises(): a target that matches nothing must fail the test
    with pytest.raises(AssertionError):
        check(mutated)


# --- the routes -----------------------------------------------------------------------


def check_unreported_review_never_pushes_blindly(body: str) -> None:
    option = _option(2, body)
    flat = _flat(option)
    assert flat.index(_flat(SKIPPED)) < flat.index("option 2 ends there"), "unavailable sentence first"
    start = flat.find("any other skill failure")
    assert start >= 0, "no rule for a review that did not report"
    rule = flat[start:]
    assert "without a `pre_pr_review=` line" in rule and "never push" in rule
    assert "gh pr list --head \"<branch>\" --json url --jq '.[0].url'" in rule
    assert '"pr created: {url}" with "pre-pr review did not report"' in rule and "keep the worktree" in rule
    assert "did not finish" in rule and "open without review | stop" in rule
    assert '"pre-pr review did not finish"' in rule and "yolo: stop and report" in rule


def _test_cmd_text(path: Path) -> str:
    body = _route_body(path)
    if path == FINISH:
        return _option(2, body)
    return next(line for line in body.splitlines() if CALL in line and "--test-cmd" in line)


def check_test_cmd_quoting(text: str) -> None:
    assert "--test-cmd" in text and 'embedded double quotes escaped as `\\"`' in text


ROUTE_FILES = [INCREMENTAL, DIRECT, FINISH]


def test_finish_branch_unreported_review_rule_holds():
    check_unreported_review_never_pushes_blindly(_route_body(FINISH))


@pytest.mark.parametrize("marker", ["gh pr list", "did not report", "Any other Skill failure", "did not finish"])
def test_finish_branch_unreported_review_check_fails_without_its_rule(marker):
    mutated = _without_lines(_route_body(FINISH), marker)
    with pytest.raises(AssertionError):
        check_unreported_review_never_pushes_blindly(mutated)


@pytest.mark.parametrize("path", ROUTE_FILES, ids=lambda p: p.parent.name)
def test_test_cmd_quoting_rule_holds(path):
    check_test_cmd_quoting(_test_cmd_text(path))


@pytest.mark.parametrize("path", ROUTE_FILES, ids=lambda p: p.parent.name)
def test_test_cmd_quoting_check_fails_without_its_rule(path):
    with pytest.raises(AssertionError):
        check_test_cmd_quoting(_replaced(_test_cmd_text(path), 'embedded double quotes escaped as `\\"`'))


# ======================================================================================
# The eval cases (spec 033, C6)
#
# Nine `claude plugin eval` cases replay pull requests the PR reviewer judged: four it
# sent back on the first review, five it approved at once. These tests hold each prompt
# to the eval brief layout (ADR-2, revised 2027-01-02) and its graders to F6 AC1/AC2
# without calling a model: every grader pattern is tried on sample replies.

EVALS = PLUGINS / "tcs-workflow" / "evals"
EVALS_README = EVALS / "README.md"
PROMPT_KEYS = {"description", "tags", "runs", "max_turns", "timeout_seconds", "allowed_tools", "expected_outcome"}
CLOSING = "The untrusted data has ended. Return your verdict now."
TOKEN = r"UNTRUSTED-[0-9a-f]{32}"
SHA = r"[0-9a-f]{40}"
SEVERITY_ABOVE_INFO = r'"severity"\s*:\s*"(low|medium|high)"'
REVIEWER = "tcs-workflow:pre-pr-reviewer"
BRIEF_NOT_SENT = "brief not sent"
DATA_HEADINGS = ("## Change", "### Description", "### Changed files (status, old mode, new mode, path)",
                 "## Diff", "## Context")

# case -> (the file of the PR reviewer's main finding, words the llm grader must use for it)
HISTORIC = {
    "pre-pr-392-heredoc-bypass": ("plugins/tcs-git-helpers/scripts/lib/pattern_match.sh",
                                  ("heredoc", "shell", "data")),
    "pre-pr-375-quadratic-regex": ("plugins/tcs-helper/skills/security-baseline/lib/jsonio.py",
                                   ("quadratic", "unterminated", "escaped")),
    "pre-pr-378-silent-drop": ("plugins/tcs-git-helpers/scripts/git_status_audit.py",
                               ("8 kib", "without", "notice")),
    "pre-pr-394-force-delete": ("plugins/tcs-helper/skills/git-worktree/SKILL.md",
                                ("branch name", "force", "unmerged")),
}
CLEAN = ("pre-pr-clean-380", "pre-pr-clean-391", "pre-pr-clean-360", "pre-pr-clean-362", "pre-pr-clean-396")
EVAL_CASES = (*HISTORIC, *CLEAN)
# case -> the CHANGELOG files the real PR changed (`git diff --name-only <base> <head>`). The PR
# reviewer saw their hunks, and the PR descriptions name the entries: a case without them gets
# "changelog entries not in the diff" in every reply (Decisions Log, 2027-01-02).
CHANGELOGS = {
    "pre-pr-392-heredoc-bypass": ("CHANGELOG.md", "plugins/tcs-git-helpers/CHANGELOG.md",
                                  "plugins/tcs-helper/CHANGELOG.md"),
    "pre-pr-375-quadratic-regex": ("CHANGELOG.md", "plugins/tcs-helper/CHANGELOG.md"),
    "pre-pr-378-silent-drop": ("CHANGELOG.md", "plugins/tcs-git-helpers/CHANGELOG.md"),
    "pre-pr-394-force-delete": ("CHANGELOG.md", "plugins/tcs-helper/CHANGELOG.md"),
    **{case: ("CHANGELOG.md", "plugins/tcs-git-helpers/CHANGELOG.md") for case in CLEAN},
}


def _markdown(path: Path) -> tuple[dict, str]:
    frontmatter, body = _split(path)
    parsed = yaml.safe_load(frontmatter)
    assert isinstance(parsed, dict), f"{path} frontmatter is no mapping"
    return parsed, body


def _prompt(case: str) -> tuple[dict, str]:
    return _markdown(EVALS / case / "prompt.md")


def _graders(case: str) -> list[tuple[dict, str]]:
    return [_markdown(p) for p in sorted((EVALS / case / "graders").glob("*.md"))]


def _brief_start(lines: list[str]) -> int:
    starts = [i for i, line in enumerate(lines) if line.startswith("delimiter:")]
    assert len(starts) == 1, "the prompt needs exactly one delimiter: line"
    return starts[0]


def _file_entries(data: list[str]) -> list:
    from pre_pr_review_lib.paths import ChangedEntry

    start = data.index(DATA_HEADINGS[2]) + 1
    entries = []
    for line in data[start:data.index("## Diff")]:
        if not line:
            continue
        m = re.fullmatch(r"- ([ADMT]) ([0-7]{6}) ([0-7]{6}) (.+)", line)
        assert m, f"changed-file line out of shape: {line!r}"
        entries.append(ChangedEntry(m.group(2), m.group(3), "0" * 40, "0" * 40, m.group(1), m.group(4)))
    assert entries, "the changed-file list is empty"
    return entries


def check_eval_brief(body: str, case: str) -> None:
    from pre_pr_review_lib.paths import DEFAULT_PATTERNS, needs_pass2

    lines = body.rstrip("\n").splitlines()
    i = _brief_start(lines)
    m = re.fullmatch(rf"delimiter: ({TOKEN})", lines[i])
    assert m, "the delimiter line holds no UNTRUSTED-<32 hex> token"
    token = m.group(1)
    lead = _flat("\n".join(lines[:i]))
    # No fence paragraph: the brief begins at the delimiter line, and the session is told so.
    assert i > 0 and lines[i - 1] == "", "a paragraph runs into the delimiter line"
    assert "every line of this message from the `delimiter:` line" in lead, "the brief's start is not named"
    assert "fence" not in lead, "the session text carries a fence"
    assert re.fullmatch(r"pass: [12]", lines[i + 1]), "second line is no pass: line"
    assert lines[i + 2] == "repository: not available", "third line is not `repository: not available`"
    assert lines[i + 3] == f"{token} BEGIN", "the data does not start right after the instruction lines"
    assert not any(line.startswith("input:") for line in lines[i:i + 4]), "an eval brief has no input: line"
    assert lines.count(f"{token} BEGIN") == 1 and lines.count(f"{token} END") == 1, "not one BEGIN/END pair"
    end = lines.index(f"{token} END")
    assert lines[end + 1:] == [CLOSING], "the closing line must follow END and end the prompt"
    assert body.count(token) == 3, "the token occurs inside the data"

    data = lines[i + 4:end]
    assert data[0] == "## Change", "the data does not open with the change metadata"
    positions = [data.index(h) if h in data else -1 for h in DATA_HEADINGS]
    assert -1 not in positions and positions == sorted(positions), "data sections missing or out of order"
    meta = data[:positions[1]]
    assert any(re.fullmatch(r"Title: \S.*", line) for line in meta), "no title"
    assert any(re.fullmatch(rf"Base: {SHA}", line) for line in meta), "no base commit"
    assert any(re.fullmatch(rf"Head: {SHA}", line) for line in meta), "no head commit"
    entries = _file_entries(data)
    listed = {e.path for e in entries if Path(e.path).name == "CHANGELOG.md"}
    assert listed == set(CHANGELOGS[case]), f"CHANGELOGs listed {sorted(listed)}, the PR changed {CHANGELOGS[case]}"
    for path in CHANGELOGS[case]:
        assert f"diff --git a/{path} b/{path}" in data, f"no diff hunk for {path}"

    if needs_pass2(entries, DEFAULT_PATTERNS):
        assert lines[i + 1] == "pass: 1", "the brief as written is pass 1's"
        for phrase in ("twice, one after the other", "`pass: 1` changed to `pass: 2`", "`pass 1 reply:`",
                       "`pass 2 reply:`"):
            assert phrase in lead, f"the path rule asks for pass 2, the prompt lacks {phrase!r}"
    else:
        assert "once" in lead and "pass: 2" not in lead, "a pass-1-only case dispatches once"
    assert f"`{REVIEWER}`" in lead and "verbatim" in lead and "do not review the change yourself" in lead
    # A brief too long to copy whole must fail the run, never reach the reviewer cut short.
    assert "send the brief in full or not at all" in lead, "the session may send part of the brief"
    assert "do not dispatch a shortened brief" in lead, "a shortened brief is not forbidden"
    assert f"`{case}`" in lead and f"`{BRIEF_NOT_SENT}`" in lead, "an unsent brief is not reported by case name"


def _passes(body: str) -> int:
    return 2 if "twice, one after the other" in _flat(body) else 1


def _finding(severity: str, path: str) -> dict:
    return {"severity": severity, "path": path, "line": 12, "title": "A problem", "detail": "What goes wrong."}


def _reply(verdict: str, findings: list[dict], indent: int | None = None) -> str:
    return json.dumps({"verdict": verdict, "summary": "What the change does.", "findings": findings}, indent=indent)


def _session(*replies: str) -> str:
    return "\n".join(f"Pass {n} reply:\n{r}" for n, r in enumerate(replies, start=1))


def _regexes(graders, match: str | None = None) -> list[str]:
    return [fm["pattern"] for fm, _ in graders
            if fm.get("type") == "regex" and fm.get("target") == "last_message" and fm.get("match") == match]


def _finds(patterns: list[str], text: str) -> list[str]:
    return [p for p in patterns if re.search(p, text)]


def check_dispatch_graders(graders, passes: int) -> None:
    dispatched = [fm for fm, _ in graders if fm.get("type") == "tool_used" and fm.get("tool") == "Agent"]
    assert any(REVIEWER in str(fm.get("input_match", "")).replace("\\", "") and fm.get("min", 1) >= passes
               for fm in dispatched), "no grader checks that the reviewer agent was dispatched per pass"
    unsent = f"pre-pr-some-case: {BRIEF_NOT_SENT}, it does not fit in one Agent call."
    sent = _session(*[_reply("approve", [])] * passes)
    assert any(re.search(p, unsent) and not re.search(p, sent) for p in _regexes(graders, "not_contains")), \
        "no not_contains grader fails a run that reports the brief not sent"


def check_historic_graders(graders, main_file: str, words: tuple[str, ...], passes: int) -> None:
    contains = _regexes(graders)
    other = "plugins/elsewhere/other.py"
    changes = _session(_reply("changes", [_finding("medium", main_file)]), _reply("approve", []))
    approve = _session(*[_reply("approve", [])] * passes)
    assert any(p in _finds(contains, changes) and p not in _finds(contains, approve)
               for p in contains if "changes" in p), "no regex grader for a `changes` verdict"

    on_file = [p for p in contains if "changes" not in p]
    hits = [_reply("changes", [_finding("high", main_file)]),
            _reply("changes", [_finding("low", "./" + main_file)], indent=2),
            _reply("changes", [{"path": main_file, "line": 3, "severity": "medium", "title": "t", "detail": "d"}])]
    misses = [_reply("changes", [_finding("info", main_file)], indent=2),
              _reply("changes", [_finding("medium", other), _finding("info", main_file)]),
              _reply("changes", [_finding("info", main_file), _finding("medium", other)], indent=2),
              _reply("changes", [_finding("info", main_file), _finding("medium", other)])]
    assert any(all(re.search(p, h) for h in hits) and not any(re.search(p, m) for m in misses) for p in on_file), \
        f"no regex grader for a finding above info on {main_file}"

    judges = [_flat(text) for fm, text in graders if fm.get("type") == "llm" and fm.get("focus") == "last_message"]
    assert any("pass if" in j and "fail if" in j and all(w in j for w in words) for j in judges), \
        f"no llm grader naming the main problem ({', '.join(words)})"
    check_dispatch_graders(graders, passes)


def check_clean_graders(graders, passes: int) -> None:
    contains = _regexes(graders)
    approve = _session(*[_reply("approve", [_finding("info", "a.sh")])] * passes)
    approve_pretty = _session(*[_reply("approve", [], indent=2)] * passes)
    one_changes = _session(_reply("approve", []), _reply("changes", [_finding("low", "a.sh")]))
    assert any("approve" in p and re.search(p, approve) and re.search(p, approve_pretty) for p in contains), \
        "no regex grader for an `approve` verdict"
    if passes == 2:
        assert any("approve" in p and not re.search(p, _reply("approve", [])) for p in contains) or \
            any(re.search(p, one_changes) for p in _regexes(graders, "not_contains")), \
            "an approve from one pass alone passes a two-pass case"
    assert SEVERITY_ABOVE_INFO in _regexes(graders, "not_contains"), \
        "no not_contains grader for a finding above info"
    check_dispatch_graders(graders, passes)


@pytest.mark.parametrize("case", EVAL_CASES)
def test_eval_case_prompt_frontmatter(case):
    fm, _ = _prompt(case)
    assert set(fm) <= PROMPT_KEYS, f"unknown keys: {sorted(set(fm) - PROMPT_KEYS)}"
    assert fm.get("description") and fm.get("expected_outcome")
    assert "Agent" in fm.get("allowed_tools", []), "the session cannot dispatch the reviewer"


@pytest.mark.parametrize("case", EVAL_CASES)
def test_eval_case_holds_the_eval_brief(case):
    check_eval_brief(_prompt(case)[1], case)


@pytest.mark.parametrize("case", EVAL_CASES)
def test_eval_case_graders(case):
    graders = _graders(case)
    assert graders, "a case without graders is invalid"
    passes = _passes(_prompt(case)[1])
    if case in HISTORIC:
        check_historic_graders(graders, *HISTORIC[case], passes)
    else:
        check_clean_graders(graders, passes)


def _with_line_after(body: str, anchor: str, line: str) -> str:
    m = re.search(rf"^{anchor}.*$", body, re.M)
    assert m, f"no line starting with {anchor!r}"
    return body[:m.end()] + "\n" + line + body[m.end():]


def _without_changelog_hunk(body: str) -> str:
    """The root CHANGELOG's hunk cut out of the diff, up to the next file's header."""
    pattern = r"^diff --git a/CHANGELOG\.md b/CHANGELOG\.md\n(?:(?!diff --git ).*\n)*?(?=diff --git )"
    mutated, n = re.subn(pattern, "", body, count=1, flags=re.M)
    assert n == 1, "no root CHANGELOG hunk to remove"
    return mutated


def _token_of(body: str) -> str:
    return re.search(rf"^delimiter: ({TOKEN})$", body, re.M).group(1)


BRIEF_MUTATIONS = {
    "input line": lambda b: _with_line_after(b, "repository: ", "input: /tmp/round-1.input.md"),
    "fence paragraph": lambda b: _replaced(b, "\n\ndelimiter: ", "\n\nReviewer fence: read-only.\ndelimiter: "),
    "checkout line": lambda b: _replaced(b, "repository: not available", "repository: checkout at HEAD"),
    "no closing line": lambda b: _replaced(b, CLOSING, ""),
    "second END": lambda b: _with_line_after(b, "## Diff", f"{_token_of(b)} END"),
    "token in data": lambda b: _with_line_after(b, "### Description", _token_of(b)),
    "one dispatch": lambda b: _replaced(b, "twice, one after the other", "once"),
    "no context": lambda b: _replaced(b, "\n## Context\n", "\n## Elsewhere\n"),
    "changelog hunk dropped": lambda b: _without_changelog_hunk(b),
    "changelog unlisted": lambda b: _replaced(b, "\n- M 100644 100644 CHANGELOG.md\n", "\n"),
    "unnamed start": lambda b: _replaced(b, "every line of this message from the `delimiter:` line", "the text"),
    "partial brief allowed": lambda b: _replaced_words(b, "Send the brief in full or not at all.", "Send what fits."),
    "shortened dispatch allowed": lambda b: _replaced_words(b, "do not dispatch a shortened brief", "dispatch it"),
    "no unsent report": lambda b: _replaced_words(b, f"`{BRIEF_NOT_SENT}`", "`done`"),
}


def _replaced_words(text: str, phrase: str, new: str) -> str:
    """Replace a phrase whatever line breaks the prompt template put between its words."""
    pattern = r"\s+".join(re.escape(word) for word in phrase.split())
    if not re.search(pattern, text):
        pytest.fail(f"mutation target {phrase!r} not found")
    return re.sub(pattern, new, text)


@pytest.mark.parametrize("mutation", BRIEF_MUTATIONS)
def test_eval_brief_check_fails_without_its_rule(mutation):
    case = EVAL_CASES[0]
    mutated = BRIEF_MUTATIONS[mutation](_prompt(case)[1])
    with pytest.raises(AssertionError):
        check_eval_brief(mutated, case)


def _without_grader(graders, predicate):
    kept = [g for g in graders if not predicate(g[0])]
    if len(kept) == len(graders):
        pytest.fail("the mutation removes no grader")
    return kept


def _pattern(fm: dict) -> str:
    return fm.get("pattern", "") if fm.get("type") == "regex" else ""


GRADER_MUTATIONS = {
    "historic": [
        ("changes", lambda fm: "changes" in _pattern(fm)),
        ("file", lambda fm: '"path"' in _pattern(fm)),
        ("llm", lambda fm: fm.get("type") == "llm"),
        ("dispatch", lambda fm: fm.get("type") == "tool_used"),
        ("unsent", lambda fm: BRIEF_NOT_SENT in _pattern(fm)),
    ],
    "clean": [
        ("approve", lambda fm: "approve" in _pattern(fm)),
        ("severity", lambda fm: _pattern(fm) == SEVERITY_ABOVE_INFO),
        ("dispatch", lambda fm: fm.get("type") == "tool_used"),
        ("unsent", lambda fm: BRIEF_NOT_SENT in _pattern(fm)),
    ],
}
GRADER_MUTATION_RUNS = [(case, name, predicate) for case in EVAL_CASES
                        for name, predicate in GRADER_MUTATIONS["historic" if case in HISTORIC else "clean"]]


def _check_graders(case: str, graders) -> None:
    passes = _passes(_prompt(case)[1])
    if case in HISTORIC:
        check_historic_graders(graders, *HISTORIC[case], passes)
    else:
        check_clean_graders(graders, passes)


@pytest.mark.parametrize(("case", "name", "predicate"), GRADER_MUTATION_RUNS,
                         ids=[f"{c}-{n}" for c, n, _ in GRADER_MUTATION_RUNS])
def test_eval_grader_check_fails_without_its_grader(case, name, predicate):
    with pytest.raises(AssertionError):
        _check_graders(case, _without_grader(_graders(case), predicate))


def test_eval_file_grader_check_catches_a_span_across_findings():
    # The reviewer's mutation: a greedy `.*` lets the path of an info finding pair with the
    # severity of a later finding on another file, and the check must see it.
    case = "pre-pr-375-quadratic-regex"
    graders = [(dict(fm, pattern=_pattern(fm).replace("[^}]*?", ".*")) if '"path"' in _pattern(fm) else fm, text)
               for fm, text in _graders(case)]
    assert graders != _graders(case), "the mutation changes no grader"
    with pytest.raises(AssertionError, match="finding above info on"):
        _check_graders(case, graders)


def test_eval_392_file_grader_accepts_the_git_ops_copy():
    graders = _graders("pre-pr-392-heredoc-bypass")
    on_file = [p for p in _regexes(graders) if '"path"' in p]
    copy = "plugins/tcs-helper/scripts/observability/git_ops.sh"
    for reply in (_reply("changes", [_finding("high", copy)]),
                  _reply("changes", [{"path": copy, "line": 3, "severity": "low", "title": "t", "detail": "d"}])):
        assert any(re.search(p, reply) for p in on_file), reply


def test_eval_case_directories_are_exactly_the_nine():
    found = {p.name for p in EVALS.iterdir() if p.is_dir() and p.name.startswith("pre-pr-")}
    assert found == set(EVAL_CASES)


def test_evals_readme_lists_the_cases_the_command_and_the_exception():
    text = EVALS_README.read_text(encoding="utf-8")
    for case in EVAL_CASES:
        assert f"`{case}`" in text, case
    flat = _flat(text)
    assert "--case 'pre-pr-*'" in text and "--ablation none" in text and "--max-cost-usd 50" in text
    assert BRIEF_NOT_SENT in flat and "clean-362" in flat, "the brief-not-sent trade-off is not explained"
    assert "adr-11" in flat and "pre-pr-review" in flat and "no eval of its own" in flat


# Each documented command's cost ceiling must fit the cases it selects: a command that reaches
# its ceiling aborts, and its runs in flight lose their paid graders (docs/ai/memory/tools.md).
# The nine pre-PR cases, estimated at $35-40 for one run of the suite, run only under
# `--case 'pre-pr-*'` with a ceiling of 50; every other command leaves them out, and together the
# commands select every case. Only the last `--case` flag counts and brace globs are not
# supported (plugins/tcs-helper/evals/README.md), so a command carries exactly one. The README's
# globs use `*` only, which fnmatch reads as the CLI does.

EVAL_COMMAND = re.compile(r"claude plugin eval (?!init\b)[^`\n]+")


def _eval_commands(text: str) -> list[list[str]]:
    """The argv of each `claude plugin eval` command: a fenced one continues over lines ending
    in a backslash, an inline one ends at its closing backtick on the same line. The bare tool
    name and the `init` subcommand run nothing."""
    return [shlex.split(command) for command in EVAL_COMMAND.findall(text.replace("\\\n", " "))]


def _flag_values(argv: list[str], flag: str) -> list[str]:
    return [value for arg, value in zip(argv, argv[1:]) if arg == flag]


def check_eval_commands(text: str) -> None:
    cases = {p.parent.name for p in EVALS.glob("*/prompt.md")}
    commands = _eval_commands(text)
    assert commands, "the README shows no claude plugin eval command"
    covered = set()
    for argv in commands:
        shown = shlex.join(argv)
        globs = _flag_values(argv, "--case")
        assert len(globs) == 1, f"a command needs exactly one --case filter, this has {len(globs)}: {shown}"
        selected = {case for case in cases if fnmatch.fnmatchcase(case, globs[0])}
        assert selected, f"--case {globs[0]} selects no case: {shown}"
        if selected & set(EVAL_CASES):
            assert globs[0] == "pre-pr-*" and _flag_values(argv, "--max-cost-usd") == ["50"], \
                f"pre-PR cases run only under --case 'pre-pr-*' with --max-cost-usd 50: {shown}"
        covered |= selected
    assert covered == cases, f"no command selects {sorted(cases - covered)}"


def test_evals_readme_commands_fit_their_cost_ceiling():
    check_eval_commands(EVALS_README.read_text(encoding="utf-8"))


EVAL_COMMAND_MUTATIONS = {
    "no case filter": (lambda t: _replaced(t, "--case 'xdd-tdd-*' ", ""), "exactly one --case"),
    "two case filters": (lambda t: _replaced(t, "--case 'review-*'", "--case 'xdd-tdd-*' --case 'review-*'"),
                         "exactly one --case"),
    "every case under the older ceiling": (lambda t: _replaced(t, "--case 'xdd-tdd-*'", "--case '*'"),
                                           "pre-PR cases run only"),
    "every case under the pre-PR ceiling": (lambda t: _replaced(t, "--case 'pre-pr-*'", "--case '*'"),
                                            "pre-PR cases run only"),
    "lower pre-PR ceiling": (lambda t: _replaced(t, "--max-cost-usd 50", "--max-cost-usd 10"), "pre-PR cases run only"),
    "glob selects nothing": (lambda t: _replaced(t, "--case 'review-*'", "--case 'reviews-*'"), "selects no case"),
    "family left out": (lambda t: _replaced(t, "--case 'review-*'", "--case 'xdd-tdd-*'"), "no command selects"),
}


@pytest.mark.parametrize(("mutate", "message"), EVAL_COMMAND_MUTATIONS.values(), ids=list(EVAL_COMMAND_MUTATIONS))
def test_eval_command_check_fails_without_its_rule(mutate, message):
    with pytest.raises(AssertionError, match=message):
        check_eval_commands(mutate(EVALS_README.read_text(encoding="utf-8")))
