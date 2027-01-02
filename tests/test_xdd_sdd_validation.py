"""Lockstep: xdd-sdd's validation must catch new units the Building Block
View omits, because the xdd classifier counts components from the view
alone (#161, #223)."""

from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
SDD_SKILL_DIR = REPO_ROOT / "plugins" / "tcs-workflow" / "skills" / "xdd-sdd"
CLASSIFIER = REPO_ROOT / "plugins" / "tcs-workflow" / "skills" / "xdd" / "reference" / "classifier.md"


def test_validation_checklist_requires_every_new_unit_in_the_view():
    text = (SDD_SKILL_DIR / "validation.md").read_text(encoding="utf-8")
    assert "No surface outside the Building Block View" in text


def test_validate_step_names_the_surface_check():
    text = (SDD_SKILL_DIR / "SKILL.md").read_text(encoding="utf-8")
    step = text[text.index("### 5. Validate Design") :]
    assert "Surface outside the view" in step


def test_the_granularity_the_checklist_cites_still_exists():
    """validation.md points at this heading; renaming it would leave the
    checklist citing nothing."""
    assert "What counts as a component" in CLASSIFIER.read_text(encoding="utf-8")


PLAN_SKILL_DIR = REPO_ROOT / "plugins" / "tcs-workflow" / "skills" / "xdd-plan"


def test_validation_checklist_weakened_guard_item():
    """A changed guard, parser or permission check must list the inputs it
    stops catching (#397, PRD F7 AC1)."""
    text = (SDD_SKILL_DIR / "validation.md").read_text(encoding="utf-8")
    section = text[text.index("## Cross-Cutting Concerns") : text.index("## Quality Requirements")]
    assert "A changed guard, parser or permission check lists what it stops catching" in section


def test_validate_step_names_weakened_check():
    """The design validation step asks for the inputs a replaced check stops
    catching, as a coverage question of its own (#397, PRD F7 AC1)."""
    text = (SDD_SKILL_DIR / "SKILL.md").read_text(encoding="utf-8")
    step = text[text.index("### 5. Validate Design") :]
    coverage = step[step.index("Coverage analysis:") : step.index("Boundary validation:")]
    assert (
        "- Weakened check — a replaced guard, parser or permission check without its list of inputs it stops catching?"
        in coverage.splitlines()
    )


def test_plan_traceability_checks_weakened_guard():
    """Each input a changed check stops catching becomes a decision or a test
    case in the plan (#397, PRD F7 AC2)."""
    text = (PLAN_SKILL_DIR / "validation.md").read_text(encoding="utf-8")
    section = text[text.index("## Specification Traceability") : text.index("## Validation Steps")]
    assert "Every input a changed check stops catching is either a recorded decision or a test case" in section
