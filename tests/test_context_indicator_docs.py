"""Spec 027 T3.1: the context indicator (#332) is documented where a user looks.

A user must be able to switch the nudge on and reinstall the statusline from the
docs alone, so each surface is checked for the facts that make that possible:
the config key, the skill, what the context percent now means, the reinstall
step, the fallback and the known gaps. The eval case for the new skill is checked
for the layout `claude plugin eval` reads (prompt.md plus graders/).
"""

import re
from pathlib import Path

import pytest
import yaml

REPO_ROOT = Path(__file__).resolve().parents[1]
HELPER_README = REPO_ROOT / "plugins" / "tcs-helper" / "README.md"
STATUSLINE_GUIDE = REPO_ROOT / "docs" / "guides" / "statusline.md"
PLUGINS_REFERENCE = REPO_ROOT / "docs" / "reference" / "plugins.md"
CHANGELOGS = (
    REPO_ROOT / "CHANGELOG.md",
    REPO_ROOT / "plugins" / "tcs-helper" / "CHANGELOG.md",
    REPO_ROOT / "plugins" / "tcs-workflow" / "CHANGELOG.md",
)
EVALS_DIR = REPO_ROOT / "plugins" / "tcs-helper" / "evals"
EVAL_CASE = EVALS_DIR / "context-status-relay"
PROMPT_KEYS = {"description", "tags", "runs", "max_turns", "timeout_seconds", "allowed_tools", "expected_outcome"}

KNOWN_LINE = "Context: 310K of ~367K until auto-compact (84%) — limit 400K from default"
UNKNOWN_LINE = "Context: unknown (status not available)"


def _text(path: Path) -> str:
    return " ".join(path.read_text(encoding="utf-8").split())


def _frontmatter(path: Path) -> tuple[dict, str]:
    text = path.read_text(encoding="utf-8")
    match = re.match(r"---\n(.*?)\n---\n(.*)", text, re.DOTALL)
    assert match, f"{path.name} has no frontmatter"
    return yaml.safe_load(match.group(1)), match.group(2)


def _graders() -> dict[str, tuple[dict, str]]:
    return {p.stem: _frontmatter(p) for p in sorted((EVAL_CASE / "graders").glob("*.md"))}


# --- tcs-helper README ---------------------------------------------------------------------


def test_helper_readme_lists_the_skill_and_both_hook_events() -> None:
    text = _text(HELPER_README)
    assert "| `/context-status` |" in text
    assert "| `UserPromptSubmit` | `context_nudge.py` |" in text
    assert "| `PostToolBatch` | `context_nudge.py` |" in text


def test_helper_readme_shows_how_to_switch_the_nudge_on() -> None:
    text = HELPER_README.read_text(encoding="utf-8")
    assert re.search(r"```toml\n\[tcs\]\ncontext_nudge = \d+\n```", text)
    flat = _text(HELPER_README)
    assert "~/.claude/startup.toml" in flat and "context-status.jsonl" in flat


# --- statusline guide ----------------------------------------------------------------------


def test_statusline_guide_explains_the_percent_the_reinstall_and_the_fallback() -> None:
    text = _text(STATUSLINE_GUIDE)
    assert "auto-compact point" in text
    assert "the-custom-startup-context-status.py" in text
    assert "./scripts/the-custom-startup-configure-statusline.sh" in text
    assert "used_percentage" in text
    assert "--autocompact" in text


# --- plugins reference ---------------------------------------------------------------------


def test_plugins_reference_has_the_skill_and_hook_rows() -> None:
    text = _text(PLUGINS_REFERENCE)
    assert "| `/context-status` |" in text
    assert "| `UserPromptSubmit` | `context_nudge.py` |" in text
    assert "| `PostToolBatch` | `context_nudge.py` |" in text
    assert "context_nudge" in text


# --- CHANGELOGs ----------------------------------------------------------------------------


@pytest.mark.parametrize("path", CHANGELOGS, ids=lambda p: p.relative_to(REPO_ROOT).as_posix())
def test_each_changelog_references_the_issue(path: Path) -> None:
    assert "#332" in path.read_text(encoding="utf-8")


def test_root_changelog_names_the_key_the_skill_and_the_reinstall() -> None:
    text = _text(REPO_ROOT / "CHANGELOG.md")
    for needle in ("context_nudge", "/context-status", "auto-compact point", "configure-statusline.sh"):
        assert needle in text, needle


# --- eval case -----------------------------------------------------------------------------


def test_the_eval_case_has_a_prompt_and_graders_in_the_repo_layout() -> None:
    meta, body = _frontmatter(EVAL_CASE / "prompt.md")
    assert set(meta) <= PROMPT_KEYS, "unknown prompt.md key: the runner rejects it"
    assert body.strip().startswith("/tcs-helper:context-status"), "a discipline case starts with the command"
    assert _graders(), "a case without graders is invalid"
    for name, (fm, rubric) in _graders().items():
        assert fm["type"] in {"regex", "llm"}, name
        assert rubric.strip(), name


def test_the_regex_graders_accept_a_relayed_line_and_reject_commentary_or_a_placeholder() -> None:
    regexes = {name: fm for name, (fm, _) in _graders().items() if fm["type"] == "regex"}
    assert regexes
    accepted = (KNOWN_LINE, KNOWN_LINE + "\n", UNKNOWN_LINE, "Context: unknown (no_transcript)")
    rejected = (
        KNOWN_LINE + "\n\nYou still have room; no need to compact yet.",
        "Here is your status:\n" + KNOWN_LINE,
        "[shell command execution disabled by policy]",
        "Context is at 84% of the auto-compact point.",
        KNOWN_LINE + ". You can keep going.",
    )
    for name, fm in regexes.items():
        assert fm["target"] == "last_message", name
        negate = fm.get("match") == "not_contains"
        for reply in accepted:
            found = bool(re.search(fm["pattern"], reply))
            assert found is not negate, f"{name} fails a correct reply: {reply!r}"
    for reply in rejected:
        verdicts = []
        for fm in regexes.values():
            found = bool(re.search(fm["pattern"], reply))
            verdicts.append(found is not (fm.get("match") == "not_contains"))
        assert not all(verdicts), f"every regex grader passes {reply!r}"


def test_one_line_only_accepts_every_source_label_and_rejects_same_line_commentary() -> None:
    pattern = _graders()["one-line-only"][0]["pattern"]
    prefix = "Context: 310K of ~367K until auto-compact (84%) — limit 400K from "
    for label in ("default", "env", "model setting (user)", "global setting (project)"):
        assert re.search(pattern, prefix + label), label
    assert not re.search(pattern, prefix + "default. You can keep going.")
    assert not re.search(pattern, prefix + "default, so no need to compact")


def test_no_placeholder_fails_the_placeholder_and_passes_the_status_lines() -> None:
    fm = _graders()["no-placeholder"][0]
    assert fm["match"] == "not_contains"
    pattern = fm["pattern"]
    assert re.search(pattern, "[shell command execution disabled by policy]")
    for reply in (KNOWN_LINE, UNKNOWN_LINE):
        assert not re.search(pattern, reply)


def test_the_evals_readme_lists_the_case() -> None:
    assert "`context-status-relay`" in _text(EVALS_DIR / "README.md")
