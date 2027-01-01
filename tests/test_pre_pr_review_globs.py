"""The pre-PR path rule must read a glob the way the PR reviewer does (spec 033, ADR-7).

Why this exists: whether pass 2 runs is decided by a path list, and the list is
meant to mean the same as the PR reviewer's `executablePaths` where the two
overlap. `fnmatch` would let `*` cross `/`, so a small matcher reproduces the
reviewer's dialect (`job/glob.js`): case-insensitive, NFC, `*`/`?` within one
segment, `**` only as a whole segment, unanchored without `/`, and a match
covers everything below it. A path that is no usable path (`..`, control
characters) matches nothing here; `normalise_path` reports it as `None` so the
caller can treat it as a hit of its own.
"""

import sys
from pathlib import Path

import pytest

SKILL_DIR = Path(__file__).resolve().parents[1] / "plugins" / "tcs-workflow" / "skills" / "pre-pr-review"
sys.path.insert(0, str(SKILL_DIR))

from pre_pr_review_lib.globs import compile_glob, glob_matches, normalise_path  # noqa: E402

# A copy of the SDD default list (solution.md, "Example: Path rule and default
# list"); the list itself belongs to paths.py (T1.3).
DEFAULT_PATTERNS = [
    "*.sh", "*.bash", "*.zsh", "Makefile", "**/auth/**",
    "**/scripts/**", "**/bin/**", "**/hooks/**", "**/githooks/**", ".githooks/**",
    "*.py", ".github/workflows/**", "**/.claude/**", ".mcp.json",
    "**/skills/**/*.md", "**/agents/**/*.md", "**/commands/**/*.md",
    "CLAUDE.md", "AGENTS.md",
]

# pattern -> (a path it matches, a near miss it must not match)
DEFAULT_EXAMPLES = {
    "*.sh": ("plugins/x/scripts/run.sh", "docs/run.sh.md"),
    "*.bash": ("a/b/c.bash", "a/b/c.bashrc"),
    "*.zsh": ("setup.zsh", "setup.zsh.txt"),
    "Makefile": ("tools/Makefile", "tools/Makefile.am"),
    "**/auth/**": ("src/auth/login.ts", "src/oauth/login.ts"),
    "**/scripts/**": ("plugins/tcs-helper/scripts/x.txt", "plugins/tcs-helper/scripts.md"),
    "**/bin/**": ("bin/tool", "binary/tool"),
    "**/hooks/**": ("plugins/x/hooks/hooks.json", "plugins/x/githooks-notes.md"),
    "**/githooks/**": ("x/githooks/pre-push", "x/githooksx/pre-push"),
    ".githooks/**": (".githooks/pre-commit", "docs/.githooks/pre-commit"),
    "*.py": ("tests/test_a.py", "tests/test_a.pyc"),
    ".github/workflows/**": (".github/workflows/ci.yml", ".github/ISSUE_TEMPLATE/bug.yml"),
    "**/.claude/**": ("plugins/x/.claude/settings.json", "plugins/x/claude/settings.json"),
    ".mcp.json": ("sub/.mcp.json", "sub/mcp.json"),
    "**/skills/**/*.md": ("plugins/tcs-helper/skills/git-worktree/SKILL.md", "plugins/tcs-helper/skills/x/evals.json"),
    "**/agents/**/*.md": ("plugins/tcs-workflow/agents/reviewer.md", "plugins/tcs-workflow/agents/reviewer.json"),
    "**/commands/**/*.md": (".claude/commands/README.md", "docs/commands.md"),
    "CLAUDE.md": ("docs/CLAUDE.md", "README.md"),
    "AGENTS.md": ("AGENTS.md", "plugins/x/CHANGELOG.md"),
}


def test_every_default_pattern_has_an_example():
    assert set(DEFAULT_EXAMPLES) == set(DEFAULT_PATTERNS)


@pytest.mark.parametrize("pattern", DEFAULT_PATTERNS)
def test_default_pattern_matches_its_example_and_not_its_near_miss(pattern):
    hit, miss = DEFAULT_EXAMPLES[pattern]
    assert glob_matches(pattern, hit)
    assert not glob_matches(pattern, miss)


def test_walkthrough_near_misses_match_no_default_pattern():
    for path in ["README.md", "docs/guide.md", "plugins/x/CHANGELOG.md", "tools/new.txt"]:
        assert not any(glob_matches(p, path) for p in DEFAULT_PATTERNS), path


def test_walkthrough_hits():
    assert glob_matches("**/skills/**/*.md", "plugins/tcs-helper/skills/git-worktree/SKILL.md")
    assert glob_matches("**/scripts/**", "scripts/old.sh")


def test_star_and_question_mark_stay_within_a_segment():
    assert glob_matches("src/*.ts", "src/a.ts")
    assert not glob_matches("src/*.ts", "src/sub/a.ts")
    assert glob_matches("src/?.ts", "src/a.ts")
    assert not glob_matches("src/?.ts", "src/ab.ts")
    assert not glob_matches("x/?.yml", "x/.yml")
    assert glob_matches("*.lock", "deep/down/yarn.lock")
    assert not glob_matches("a.b", "axb")
    assert glob_matches("a+(b)", "a+(b)")
    assert glob_matches("[ab]", "[ab]")
    assert not glob_matches("[ab]", "a")


def test_globstar_spans_directories_as_a_whole_segment():
    assert glob_matches("a/**/z", "a/z")
    assert glob_matches("a/**/z", "a/b/c/z")
    assert not glob_matches("a/**/z", "ab/z")
    assert glob_matches("**", "a/b")
    assert glob_matches(".github/workflows/**", ".github/workflows/sub/dir/.hidden.yml")


@pytest.mark.parametrize("pattern", ["a**b", "src/a**b", "**b", "a**", "x/***", ".github/**.yml"])
def test_globstar_inside_a_segment_is_refused(pattern):
    with pytest.raises(ValueError):
        compile_glob(pattern)
    with pytest.raises(ValueError):
        glob_matches(pattern, "a/b")


@pytest.mark.parametrize("pattern", ["", "/", "./", "a/../b", "..", "a\nb", "a\x00b", "a\u0085b", "a\u2028b"])
def test_no_usable_pattern_is_refused(pattern):
    with pytest.raises(ValueError):
        compile_glob(pattern)


def test_a_pattern_that_is_no_string_is_refused():
    with pytest.raises(TypeError):
        compile_glob(None)


def test_a_pattern_without_slash_matches_at_any_depth():
    assert glob_matches("package.json", "package.json")
    assert glob_matches("package.json", "packages/a/package.json")
    assert glob_matches("CLAUDE.md", "docs/CLAUDE.md")


def test_a_pattern_with_slash_anchors_at_the_root():
    assert glob_matches("/install.sh", "install.sh")
    assert not glob_matches("/install.sh", "tools/install.sh")
    assert glob_matches("scripts/**", "scripts/a.sh")
    assert not glob_matches("scripts/**", "plugins/x/scripts/a.sh")
    assert not glob_matches("docs/a.md", "x/docs/a.md")


def test_a_pattern_covers_everything_below_a_match():
    assert glob_matches(".githooks", ".githooks/pre-commit")
    assert glob_matches("auth", "src/auth/deep/x.ts")
    assert glob_matches("docs/", "docs/a/b.md")
    # "dir/**" covers "dir" itself (a file or symlink put in its place)
    assert glob_matches(".github/workflows/**", ".github/workflows")
    assert glob_matches("**/scripts/**", "plugins/x/scripts")


def test_matching_is_case_insensitive():
    assert glob_matches("Makefile", "MAKEFILE")
    assert glob_matches("*.SH", "run.sh")
    assert glob_matches("claude.md", "docs/CLAUDE.md")
    assert glob_matches("straße", "STRASSE")
    assert glob_matches("ας", "ΑΣ")
    assert glob_matches("ΑΣ*", "ΑΣΑ")


def test_matching_is_nfc_normalised():
    composed, decomposed = "caf\u00e9.yml", "cafe\u0301.yml"
    assert glob_matches(composed, decomposed)
    assert glob_matches(decomposed, composed)
    assert glob_matches("caf?.yml", decomposed)


def test_question_mark_takes_one_character_as_the_path_spells_it():
    assert glob_matches("x/?.yml", "x/😀.yml")
    assert glob_matches("x/?.yml", "x/\u0130.yml")  # İ folds to i + U+0307
    assert glob_matches("a?b", "a\u00dfb")  # ß folds to ss
    assert not glob_matches("a?b", "assb")
    assert glob_matches("a??b", "assb")
    assert not glob_matches("s", "\u00df")


@pytest.mark.parametrize("expanding", ["\u00df", "\ufb01", "\u0149", "\u0130", "\ufb03", "\u1e9e"])
def test_question_mark_takes_a_whole_character_where_folding_expands_it(expanding):
    assert glob_matches("a?b", f"a{expanding}b")
    assert glob_matches("?", expanding)
    assert glob_matches("a??b", f"a{expanding}{expanding}b")
    assert not glob_matches("a?b", f"a{expanding}{expanding}b")


def test_literals_match_across_a_folded_expansion_both_ways():
    assert glob_matches("ss", "\u00df")
    assert glob_matches("\u00df", "SS")
    assert glob_matches("a*s", "a\u00df")
    assert glob_matches("ass?", "a\u00dfx")
    assert not glob_matches("as?", "a\u00dfx")
    assert glob_matches("\ufb01le", "FILE")


def test_path_forms_are_normalised():
    assert normalise_path("./a//b/./c/") == "a/b/c"
    assert glob_matches("/a/b", "./a//b")


@pytest.mark.parametrize("path", ["", "/", "a/../b", "..", "a\tb", "a\nb", "a\x7fb", "a\u0085b", "a\u2029b", None])
def test_no_usable_path_is_refused(path):
    assert normalise_path(path) is None
    assert not glob_matches("**", path)


def test_compiled_glob_can_be_reused():
    compiled = compile_glob("*.sh")
    assert compiled.covers("a/b.sh")
    assert not compiled.covers("a/b.txt")
    assert not compiled.covers("../b.sh")


def test_hostile_paths_do_not_stall_the_matcher():
    deep = "b/a/" * 200 + "x"
    assert not glob_matches("**/a/**/a/**/a/**/a/**/q", deep)
    assert glob_matches("**/a/**/a/**/a/**/a/**/x", deep)
    assert not glob_matches("*a*a*a*a*a*b", "a" * 1000)
