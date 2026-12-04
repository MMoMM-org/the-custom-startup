"""The /implement phase boundary shows the context status and offers a checkpoint (#332).

Spec 027 Feature 3 (AC-3.1..3.5, ADR-10): the AskUserQuestion dialog hides the
status line, so the question text itself carries the `Context:` line from
`tcs-helper:context-status`. The four options are defined once in step 3 and
step 5 refers to it, so the two question sites cannot drift apart again.
tcs-workflow must keep working without tcs-helper (CON-7).
"""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / "plugins" / "tcs-workflow" / "skills" / "implement-incremental" / "SKILL.md"
OPTIONS = ("Continue to next phase", "Checkpoint + /compact", "Pause", "Review / address issues")
OPTION_LIST = " | ".join(OPTIONS)


def _text() -> str:
    return SKILL.read_text()


def _step(number: int) -> str:
    m = re.search(rf"^### {number}\. .*?(?=^### )", _text(), re.S | re.M)
    assert m, f"step {number} not found"
    return m.group(0)


def _branches() -> dict[str, str]:
    """The phase-loop match block: option label -> its branch text."""
    block = re.search(r"match \(user choice\) \{\n(.*?)\n\}", _step(3), re.S)
    assert block, "step 3 has no `match (user choice)` block"
    branches = {}
    for line in block.group(1).splitlines():
        m = re.match(r'\s*"([^"]+)"\s*=>\s*(.*)', line)
        if m:
            branches[m.group(1)] = m.group(2)
    return branches


def test_status_skill_is_invoked_before_the_question():
    step = _step(3)
    invoke = step.find("Skill(tcs-helper:context-status)")
    ask = step.find("AskUserQuestion")
    assert invoke != -1, "step 3 must invoke Skill(tcs-helper:context-status)"
    assert ask != -1 and invoke < ask, "the status must be fetched before the question"


def test_question_text_carries_the_status_line():
    step = _step(3)
    assert "`Context:`" in step, "the status line is recognised by its `Context:` prefix"
    question = re.search(r'AskUserQuestion "([^"]*)"', step)
    assert question, "step 3 must state the question text"
    assert "{status}" in question.group(1)


def test_unknown_status_is_named_when_the_skill_is_unavailable():
    step = _step(3)
    assert "`context: unknown`" in step
    assert "If the skill is unavailable (tcs-helper not installed)" in step
    assert "the reply does not start with `Context:`" in step


def test_the_four_options_are_defined_exactly_once():
    assert _text().count(OPTION_LIST) == 1
    assert OPTION_LIST in _step(3)


def test_match_block_branches_on_exactly_the_four_options():
    assert tuple(_branches()) == OPTIONS


def test_old_option_lists_are_gone():
    text = _text()
    assert "Review output | Pause | Address issues" not in text
    assert '"Review output"' not in text
    assert '"Address issues"' not in text


def test_step_5_refers_to_the_step_3_question_without_its_own_options():
    step = _step(5)
    assert "Then step 3 asks the phase-boundary question." in step
    for option in OPTIONS[1:]:
        assert option not in step


def test_checkpoint_invokes_the_bridge_and_stops_with_compact_then_implement():
    branch = _branches()["Checkpoint + /compact"]
    assert "Skill(tcs-helper:context-bridge)" in branch
    assert branch.count("Run /compact, then /implement") == 2
    assert branch.count("then stop with") == 2


def test_checkpoint_bridges_whenever_tcs_helper_is_installed():
    branch = _branches()["Checkpoint + /compact"]
    condition = branch[:branch.index("Skill(tcs-helper:context-bridge)")]
    assert "if tcs-helper is installed" in condition
    assert "even when the status is unknown" in condition
    assert "ran" not in condition.split()


def test_checkpoint_falls_back_without_tcs_helper():
    branch = _branches()["Checkpoint + /compact"]
    fallback = branch[branch.index("Skill(tcs-helper:context-bridge)"):]
    assert "no checkpoint" in fallback
    assert "resumes from the plan's phase status" in fallback


def test_pause_keeps_its_semantics():
    assert _branches()["Pause"] == "break loop (plan is resumable)"


def test_review_presents_details_then_asks_whether_to_fix():
    branch = _branches()["Review / address issues"]
    assert "present details" in branch
    assert "ask whether to fix" in branch
    assert "re-validate current phase" in branch
