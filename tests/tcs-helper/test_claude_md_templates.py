"""CLAUDE.md templates must not tell Claude to enter plan mode itself (#281).

Claude reads a template line such as "Use Plan Mode before tasks touching more than 2 files" as
an instruction and calls EnterPlanMode on its own, which takes the choice of /tcs-workflow:xdd
or a chat plan away from the user.
"""
import pathlib
import re

TEMPLATES = pathlib.Path(__file__).resolve().parents[2] / "plugins/tcs-helper/templates"
PLAN_MODE_ORDER = re.compile(r"\b(use|enter|switch to|start)\s+plan\s*mode\b", re.IGNORECASE)


def _claude_md_templates():
    return sorted(TEMPLATES.glob("claude-*.md"))


def test_there_are_claude_md_templates_to_check():
    assert _claude_md_templates()


def test_no_claude_md_template_orders_plan_mode():
    offenders = [
        f"{path.name}:{number}: {line.strip()}"
        for path in _claude_md_templates()
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1)
        if PLAN_MODE_ORDER.search(line)
    ]
    assert offenders == []


def test_the_global_template_routes_a_multi_file_task_to_a_plan_without_plan_mode():
    text = (TEMPLATES / "claude-global.md").read_text(encoding="utf-8")
    assert "Never call `EnterPlanMode` yourself" in text
    assert "/tcs-workflow:xdd" in text
