"""Changed paths, pre-gates, the pass-2 rule and its config (spec 033, F2).

Why this exists: whether the adversarial pass runs must be decided by rule,
from the change git reports, and never by the model. The rule reads the raw
records of `git diff-tree --no-renames` (a rename is D(old) + A(new), so both
names are checked), treats a file that is new and executable as code whatever
its name, and fails closed: an unusable path or an unreadable mode forces the
pass. The pre-gates mirror the PR reviewer's (job/pregates.js): a change too
big or opaque to review is marked unreviewable with the gate that tripped. The
config may add and remove patterns; the repo's file counts as it is at the
base commit, so a branch cannot turn off its own pass 2. A config that cannot
be read is ignored as a whole and said so, never half-applied.
"""

import os
import subprocess
import sys
from pathlib import Path

import pytest

SKILL_DIR = Path(__file__).resolve().parents[1] / "plugins" / "tcs-workflow" / "skills" / "pre-pr-review"
sys.path.insert(0, str(SKILL_DIR))

from pre_pr_review_lib import paths  # noqa: E402
from pre_pr_review_lib.paths import (  # noqa: E402
    DEFAULT_PATTERNS,
    ChangedEntry,
    Config,
    changed_entries,
    effective_patterns,
    escape_field,
    escape_path,
    load_config,
    needs_pass2,
    parse_raw,
    unreviewable,
)

SDD_DEFAULT_PATTERNS = [
    "*.sh", "*.bash", "*.zsh", "Makefile", "**/auth/**",
    "**/scripts/**", "**/bin/**", "**/hooks/**", "**/githooks/**", ".githooks/**",
    "*.py", ".github/workflows/**", "**/.claude/**", ".mcp.json",
    "**/skills/**/*.md", "**/agents/**/*.md", "**/commands/**/*.md",
    "CLAUDE.md", "AGENTS.md",
]


# --------------------------------------------------------------------------
# Fixture repos


@pytest.fixture(autouse=True)
def _isolated_git(monkeypatch, tmp_path):
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", "/dev/null")
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "xdg-missing"))
    monkeypatch.setenv("HOME", str(tmp_path / "home"))


class Repo:
    def __init__(self, root: Path):
        self.root = root

    def git(self, *args: str) -> str:
        out = subprocess.run(
            ["git", "-C", str(self.root), *args],
            check=True, stdout=subprocess.PIPE, stdin=subprocess.DEVNULL,
        )
        return out.stdout.decode("utf-8", "surrogateescape").strip()

    def write(self, rel, data, mode=None):
        target = self.root / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data.encode() if isinstance(data, str) else data)
        if mode is not None:
            target.chmod(mode)

    def commit(self, message="c") -> str:
        self.git("add", "-A")
        self.git("commit", "-q", "--allow-empty", "-m", message)
        return self.git("rev-parse", "HEAD")


@pytest.fixture
def repo(tmp_path):
    root = tmp_path / "repo"
    root.mkdir()
    r = Repo(root)
    r.git("init", "-q", "-b", "main")
    # A failed init would fall back to the parent repo: prove this one is its own.
    assert Path(r.git("rev-parse", "--show-toplevel")).resolve() == root.resolve()
    r.git("config", "user.name", "Fixture")
    r.git("config", "user.email", "fixture@example.invalid")
    r.git("config", "commit.gpgsign", "false")
    r.write("README.md", "hello\n")
    r.write("docs/guide.md", "guide\n")
    r.write("scripts/old.sh", "echo old\n")
    r.write("plugins/x/CHANGELOG.md", "log\n")
    r.write("plugins/tcs-helper/skills/git-worktree/SKILL.md", "skill\n")
    r.write("tests/test_a.py", "x = 1\n")
    r.write("tools/keep.txt", "keep\n", mode=0o644)
    r.base = r.commit("base")
    return r


def _pass2(repo, head, patterns=None):
    entries = changed_entries(repo.root, repo.base, head)
    return needs_pass2(entries, DEFAULT_PATTERNS if patterns is None else patterns)


# --------------------------------------------------------------------------
# Default list


def test_default_list_is_the_sdd_list():
    assert list(DEFAULT_PATTERNS) == SDD_DEFAULT_PATTERNS


# --------------------------------------------------------------------------
# SDD walkthrough table, one test per row


def test_walkthrough_docs_and_readme_need_no_pass2(repo):
    repo.write("docs/guide.md", "guide 2\n")
    repo.write("README.md", "hello 2\n")
    assert _pass2(repo, repo.commit()) is False


def test_walkthrough_skill_markdown_needs_pass2(repo):
    repo.write("plugins/tcs-helper/skills/git-worktree/SKILL.md", "skill 2\n")
    assert _pass2(repo, repo.commit()) is True


def test_walkthrough_rename_is_checked_under_the_old_name(repo):
    repo.git("mv", "scripts/old.sh", "tools/new.txt")
    head = repo.commit()
    entries = changed_entries(repo.root, repo.base, head)
    assert sorted((e.status, e.path) for e in entries) == [("A", "tools/new.txt"), ("D", "scripts/old.sh")]
    assert needs_pass2(entries, DEFAULT_PATTERNS) is True


def test_walkthrough_new_executable_needs_pass2(repo):
    repo.write("tools/run", "#!/bin/sh\n", mode=0o755)
    head = repo.commit()
    (entry,) = changed_entries(repo.root, repo.base, head)
    assert (entry.status, entry.old_mode, entry.new_mode) == ("A", "000000", "100755")
    assert needs_pass2([entry], DEFAULT_PATTERNS) is True


def test_walkthrough_changelog_needs_no_pass2(repo):
    repo.write("plugins/x/CHANGELOG.md", "log 2\n")
    assert _pass2(repo, repo.commit()) is False


def test_walkthrough_removed_py_pattern_needs_no_pass2(repo):
    repo.write(".claude/startup.toml", '[tcs]\npre_pr_review_paths_remove = ["*.py"]\n')
    repo.git("add", "-A")
    repo.git("commit", "-q", "-m", "config")
    repo.base = repo.git("rev-parse", "HEAD")
    repo.write("tests/test_a.py", "x = 2\n")
    head = repo.commit()
    config = load_config(repo.root, repo.base)
    assert config.status == "ok"
    patterns = effective_patterns(config)
    assert "*.py" not in patterns
    assert _pass2(repo, head, patterns) is False
    assert _pass2(repo, head) is True


# --------------------------------------------------------------------------
# Renames, modes, odd paths


def test_rename_is_checked_under_the_new_name(repo):
    (repo.root / "bin").mkdir()
    repo.git("mv", "tools/keep.txt", "bin/keep.txt")
    head = repo.commit()
    assert _pass2(repo, head) is True


def test_mode_change_on_an_existing_file_is_decided_by_path(repo):
    (repo.root / "tools/keep.txt").chmod(0o755)
    head = repo.commit()
    (entry,) = changed_entries(repo.root, repo.base, head)
    assert (entry.status, entry.old_mode, entry.new_mode) == ("M", "100644", "100755")
    assert needs_pass2([entry], DEFAULT_PATTERNS) is False
    assert needs_pass2([entry], ["tools/**"]) is True


def test_new_non_executable_file_outside_the_list_needs_no_pass2(repo):
    repo.write("tools/data.txt", "x\n", mode=0o644)
    assert _pass2(repo, repo.commit()) is False


def _entry(path="tools/x", old_mode="000000", new_mode="100644", status="A"):
    return ChangedEntry(old_mode, new_mode, "0" * 40, "1" * 40, status, path)


@pytest.mark.parametrize("mode", ["10075", "1007550", "10064x", "", "-", "100644 "])
def test_new_file_with_an_unreadable_mode_counts_as_executable(mode):
    assert needs_pass2([_entry(new_mode=mode)], DEFAULT_PATTERNS) is True


def test_modified_file_with_an_unreadable_mode_is_decided_by_path():
    assert needs_pass2([_entry(old_mode="100644", new_mode="zzz", status="M")], DEFAULT_PATTERNS) is False


def test_new_symlink_and_gitlink_are_not_executable():
    assert needs_pass2([_entry(new_mode="120000"), _entry(new_mode="160000")], DEFAULT_PATTERNS) is False


@pytest.mark.parametrize("old_mode", ["120000", "160000"])
def test_executable_replacing_a_non_regular_file_counts_as_new(old_mode):
    entry = _entry(old_mode=old_mode, new_mode="100755", status="T")
    assert needs_pass2([entry], DEFAULT_PATTERNS) is True


def test_executable_replacing_an_unreadable_mode_counts_as_new():
    assert needs_pass2([_entry(old_mode="zzz", new_mode="100755", status="T")], DEFAULT_PATTERNS) is True


def test_regular_file_replacing_a_symlink_is_decided_by_path():
    entry = _entry(old_mode="120000", new_mode="100644", status="T")
    assert needs_pass2([entry], DEFAULT_PATTERNS) is False
    assert needs_pass2([entry], ["tools/**"]) is True


def test_chmod_of_an_existing_file_is_decided_by_path():
    entry = _entry(old_mode="100644", new_mode="100755", status="M")
    assert needs_pass2([entry], DEFAULT_PATTERNS) is False
    assert needs_pass2([entry], ["tools/**"]) is True


def test_symlink_replaced_by_an_executable_in_git_needs_pass2(repo):
    os.symlink("keep.txt", repo.root / "tools/link")
    repo.base = repo.commit("symlink")
    (repo.root / "tools/link").unlink()
    repo.write("tools/link", "#!/bin/sh\n", mode=0o755)
    head = repo.commit()
    (entry,) = changed_entries(repo.root, repo.base, head)
    assert (entry.status, entry.old_mode, entry.new_mode) == ("T", "120000", "100755")
    assert needs_pass2([entry], DEFAULT_PATTERNS) is True


def test_new_gitlink_in_git_is_not_a_new_executable(repo):
    repo.git("update-index", "--add", "--cacheinfo", f"160000,{repo.base},tools/sub")
    repo.git("commit", "-q", "-m", "gitlink")
    head = repo.git("rev-parse", "HEAD")
    (entry,) = changed_entries(repo.root, repo.base, head)
    assert (entry.status, entry.old_mode, entry.new_mode) == ("A", "000000", "160000")
    assert needs_pass2([entry], DEFAULT_PATTERNS) is False


@pytest.mark.parametrize("path", ["a/../b", "tools/line\nbreak", "tools/tab\there", "tools/\u2028x", ""])
def test_unusable_path_forces_pass2(path):
    """Fail closed, as the PR reviewer counts an unusable path as a hit."""
    assert needs_pass2([_entry(path=path, new_mode="100644")], []) is True


def test_path_with_newline_is_parsed_forces_pass2_and_is_escaped(repo):
    repo.write("tools/line\nbreak.txt", "x\n", mode=0o644)
    head = repo.commit()
    (entry,) = changed_entries(repo.root, repo.base, head)
    assert entry.path == "tools/line\nbreak.txt"
    assert escape_path(entry.path) == "tools/line\\x0abreak.txt"
    assert needs_pass2([entry], []) is True


def test_path_with_non_utf8_byte_is_parsed_and_escaped(repo):
    name = b"tools/caf\xe9.txt"
    target = os.path.join(os.fsencode(repo.root), name)
    with open(target, "wb") as handle:
        handle.write(b"x\n")
    os.chmod(target, 0o644)
    head = repo.commit()
    (entry,) = changed_entries(repo.root, repo.base, head)
    assert os.fsencode(entry.path) == name
    assert entry.path.encode("utf-8", "surrogateescape") == name
    assert escape_path(entry.path) == "tools/caf\\xe9.txt"
    assert needs_pass2([entry], DEFAULT_PATTERNS) is False
    assert needs_pass2([entry], ["tools/**"]) is True


def test_escape_path_keeps_printable_unicode_and_escapes_controls():
    assert escape_path("docs/Über.md") == "docs/Über.md"
    assert escape_path("a\\b") == "a\\x5cb"
    assert escape_path("a\u0085b\u202eb\x7f") == "a\\xc2\\x85b\\xe2\\x80\\xaeb\\x7f"


def test_escape_field_also_escapes_the_separator():
    assert escape_field("a b=c") == "a b\\x3dc"
    assert escape_field("x\\=\n") == "x\\x5c\\x3d\\x0a"
    assert "=" not in escape_field("line=1 severity=info")


def test_parse_raw_reads_records_and_refuses_a_broken_stream():
    raw = b":000000 100755 " + b"0" * 40 + b" " + b"a" * 40 + b" A\0tools/run\0"
    (entry,) = parse_raw(raw)
    assert (entry.old_mode, entry.new_mode, entry.status, entry.path) == ("000000", "100755", "A", "tools/run")
    with pytest.raises(paths.GitError):
        parse_raw(b":000000 100755 abc A\0")
    with pytest.raises(paths.GitError):
        parse_raw(b"garbage\0path\0")


def test_changed_entries_raises_on_an_unknown_revision(repo):
    with pytest.raises(paths.GitError):
        changed_entries(repo.root, repo.base, "0" * 40)


def test_git_runs_with_a_fixed_environment(repo, monkeypatch):
    seen = []
    real_run = subprocess.run

    def spy(argv, **kwargs):
        seen.append((argv, kwargs))
        return real_run(argv, **kwargs)

    repo.write("docs/guide.md", "guide 2\n")
    head = repo.commit()
    monkeypatch.setattr(paths.subprocess, "run", spy)
    entries = changed_entries(repo.root, repo.base, head)
    unreviewable(repo.root, repo.base, head, entries)
    assert len(seen) >= 3
    for argv, kwargs in seen:
        assert isinstance(argv, list) and argv[0] == "git"
        assert kwargs["stdin"] is subprocess.DEVNULL
        assert kwargs["timeout"] > 0
        assert kwargs["env"]["LC_ALL"] == "C"
        assert kwargs["env"]["GIT_NO_LAZY_FETCH"] == "1"
        assert kwargs.get("shell", False) is False


# --------------------------------------------------------------------------
# Pre-gates


def _gate(repo, head):
    entries = changed_entries(repo.root, repo.base, head)
    return unreviewable(repo.root, repo.base, head, entries)


def test_small_change_is_reviewable(repo):
    repo.write("docs/guide.md", "guide 2\n")
    assert _gate(repo, repo.commit()) is None


def test_1500_diff_lines_are_reviewable_1501_are_not(repo):
    # 1 deletion ("guide") + 1499 additions = 1500
    repo.write("docs/guide.md", "".join(f"l{i}\n" for i in range(1499)))
    assert _gate(repo, repo.commit()) is None
    repo.base = repo.git("rev-parse", "HEAD")
    # 1499 deletions + 2 additions = 1501, additions and deletions both count
    repo.write("docs/guide.md", "a\nb\n")
    assert _gate(repo, repo.commit()) == "lines"


def test_more_than_50_files_are_unreviewable(repo):
    for i in range(50):
        repo.write(f"docs/f{i}.md", "x\n")
    assert _gate(repo, repo.commit()) is None
    repo.base = repo.git("rev-parse", "HEAD")
    for i in range(51):
        repo.write(f"docs/f{i}.md", "y\n")
    assert _gate(repo, repo.commit()) == "files"


def test_file_over_200000_bytes_is_unreviewable(repo):
    line = "x" * 199 + "\n"
    repo.write("docs/ok.md", line * 1000)  # 200 000 bytes, 1000 lines
    assert _gate(repo, repo.commit()) is None
    repo.base = repo.git("rev-parse", "HEAD")
    repo.write("docs/ok.md", line * 1000 + "z")  # 200 001 bytes, 1 line added
    assert _gate(repo, repo.commit()) == "file_bytes:docs/ok.md"


def _ls_tree_prints(monkeypatch, output: bytes):
    """ls-tree prints `output`; every other git call runs for real."""
    real_git = paths._git

    def git(root, args, what):
        return output if args[0] == "ls-tree" else real_git(root, args, what)

    monkeypatch.setattr(paths, "_git", git)


def test_present_path_without_a_size_is_an_error(repo, monkeypatch):
    repo.write("docs/guide.md", "guide 2\n")
    head = repo.commit()
    entries = changed_entries(repo.root, repo.base, head)
    _ls_tree_prints(monkeypatch, b"")
    with pytest.raises(paths.GitError, match="missing size"):
        unreviewable(repo.root, repo.base, head, entries)


def test_file_without_a_size_is_an_error_even_where_the_diff_saw_a_gitlink(repo, monkeypatch):
    """ls-tree and the diff are separate git runs: only ls-tree's own gitlink
    mode excuses a missing size. Were the diff's enough, this file's unknown
    size would count as small."""
    repo.git("update-index", "--add", "--cacheinfo", f"160000,{repo.base},tools/sub")
    repo.git("commit", "-q", "-m", "gitlink")
    head = repo.git("rev-parse", "HEAD")
    entries = changed_entries(repo.root, repo.base, head)
    _ls_tree_prints(monkeypatch, b"100644 blob " + b"a" * 40 + b"       -\ttools/sub\0")
    with pytest.raises(paths.GitError, match="missing size"):
        unreviewable(repo.root, repo.base, head, entries)


def test_gitlink_needs_no_size(repo):
    repo.git("update-index", "--add", "--cacheinfo", f"160000,{repo.base},tools/sub")
    repo.git("commit", "-q", "-m", "gitlink")
    assert _gate(repo, repo.git("rev-parse", "HEAD")) is None


def test_binary_file_is_unreviewable(repo):
    repo.write("assets/logo.bin", b"\x89PNG\x00\x01\x02")
    assert _gate(repo, repo.commit()) == "binary:assets/logo.bin"


def test_nul_byte_in_an_added_line_is_unreviewable(repo):
    # git calls a file binary only for a NUL in its first 8000 bytes.
    repo.write("docs/nul.txt", ("t" * 79 + "\n") * 120 + "bad\x00line\n")
    head = repo.commit()
    assert _gate(repo, head) == "nul:docs/nul.txt"


def test_nul_in_a_removed_line_only_is_reviewable(repo):
    repo.write("docs/nul.txt", ("t" * 79 + "\n") * 120 + "bad\x00line\n")
    repo.base = repo.commit()
    repo.write("docs/nul.txt", ("t" * 79 + "\n") * 120)
    assert _gate(repo, repo.commit()) is None


def test_gate_paths_are_escaped(repo):
    repo.write("assets/lo\ngo.bin", b"\x00\x01")
    assert _gate(repo, repo.commit()) == "binary:assets/lo\\x0ago.bin"


def test_nul_gate_finds_a_quoted_path(repo):
    repo.write('docs/we"ird\tname.txt', ("t" * 79 + "\n") * 120 + "bad\x00\n")
    assert _gate(repo, repo.commit()) == 'nul:docs/we"ird\\x09name.txt'


# --------------------------------------------------------------------------
# Config


def _write(path: Path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(text.encode() if isinstance(text, str) else text)


def _base_config(repo, text, rel=".claude/startup.toml"):
    """Commit the repo config and make that commit the base."""
    _write(repo.root / rel, text)
    repo.base = repo.commit("config")


@pytest.fixture
def home(tmp_path):
    return tmp_path / "home"


def test_no_config_files_is_absent(repo, home):
    config = load_config(repo.root, repo.base, home=home)
    assert (config.status, config.add, config.remove) == ("absent", [], [])
    assert effective_patterns(config) == SDD_DEFAULT_PATTERNS


def test_repo_file_adds_a_pattern(repo, home):
    _base_config(repo, '[tcs]\npre_pr_review_paths_add = ["docs/**"]\n')
    config = load_config(repo.root, repo.base, home=home)
    assert config.status == "ok"
    assert effective_patterns(config) == SDD_DEFAULT_PATTERNS + ["docs/**"]


def test_global_file_removes_a_pattern(repo, home):
    _write(home / ".claude/startup.toml", '[tcs]\npre_pr_review_paths_remove = ["CLAUDE.md"]\n')
    config = load_config(repo.root, repo.base, home=home)
    assert config.status == "ok"
    assert effective_patterns(config) == [p for p in SDD_DEFAULT_PATTERNS if p != "CLAUDE.md"]


def test_repo_array_replaces_the_global_one_per_key(repo, home):
    _write(home / ".claude/startup.toml",
           '[tcs]\npre_pr_review_paths_add = ["a/**"]\npre_pr_review_paths_remove = ["*.sh"]\n')
    _base_config(repo, '[tcs]\npre_pr_review_paths_add = ["b/**"]\n')
    config = load_config(repo.root, repo.base, home=home)
    assert config.add == ["b/**"]          # replaced, not merged
    assert config.remove == ["*.sh"]       # absent in the repo: global applies
    patterns = effective_patterns(config)
    assert "a/**" not in patterns and "b/**" in patterns and "*.sh" not in patterns


def test_empty_repo_array_replaces_the_global_one(repo, home):
    _write(home / ".claude/startup.toml", '[tcs]\npre_pr_review_paths_remove = ["*.sh"]\n')
    _base_config(repo, '[tcs]\npre_pr_review_paths_remove = []\n')
    assert effective_patterns(load_config(repo.root, repo.base, home=home)) == SDD_DEFAULT_PATTERNS


def test_removed_pattern_not_in_the_default_is_ignored(repo, home):
    _base_config(repo, '[tcs]\npre_pr_review_paths_remove = ["nope/**", "**/SCRIPTS/**"]\n')
    config = load_config(repo.root, repo.base, home=home)
    assert config.status == "ok"
    assert effective_patterns(config) == SDD_DEFAULT_PATTERNS


def test_added_pattern_already_listed_is_not_doubled(repo, home):
    _base_config(repo, '[tcs]\npre_pr_review_paths_add = ["*.py", "x/**", "x/**"]\n')
    assert effective_patterns(load_config(repo.root, repo.base, home=home)) == SDD_DEFAULT_PATTERNS + ["x/**"]


def test_file_without_the_keys_is_ok(repo, home):
    _base_config(repo, '[tcs]\ndocs_base = "docs/XDD"\n')
    config = load_config(repo.root, repo.base, home=home)
    assert config.status == "ok"
    assert effective_patterns(config) == SDD_DEFAULT_PATTERNS


SECRET = "s3cr3t-content"


@pytest.mark.parametrize("where", ["repo", "global"])
@pytest.mark.parametrize(
    "text, reason_start",
    [
        (f'[tcs]\npre_pr_review_paths_add = ["{SECRET}"\n', "toml_error"),
        (b"[tcs]\npre_pr_review_paths_add = [\"\xff\"]\n", "toml_error"),
        (f'[tcs]\npre_pr_review_paths_add = "{SECRET}"\n', "not_list"),
        (f'[tcs]\npre_pr_review_paths_remove = [1, "{SECRET}"]\n', "not_string"),
        (f'tcs = "{SECRET}"\n', "not_table"),
        ('[tcs]\npre_pr_review_paths_add = ["a/**/b**"]\n', "invalid_glob"),
    ],
)
def test_broken_config_is_ignored_with_a_reason(repo, home, where, text, reason_start):
    good = '[tcs]\npre_pr_review_paths_remove = ["*.py"]\n'
    if where == "repo":
        _base_config(repo, text)
        _write(home / ".claude/startup.toml", good)
    else:
        _write(home / ".claude/startup.toml", text)
        _base_config(repo, good)
    config = load_config(repo.root, repo.base, home=home)
    assert config.status == "ignored"
    assert config.reason.startswith(reason_start)
    assert where in config.reason
    assert SECRET not in config.reason and "\n" not in config.reason
    assert effective_patterns(config) == SDD_DEFAULT_PATTERNS   # the good file is dropped too
    assert config.status_line() == f"config=ignored:{config.reason}"


def test_repo_path_that_is_no_file_at_base_is_ignored(repo, home):
    _base_config(repo, "x", rel=".claude/startup.toml/inner")   # a tree at base, not a blob
    config = load_config(repo.root, repo.base, home=home)
    assert (config.status, config.reason) == ("ignored", "unreadable:repo")
    assert effective_patterns(config) == SDD_DEFAULT_PATTERNS


def test_unreadable_global_file_is_ignored(repo, home):
    (home / ".claude/startup.toml").mkdir(parents=True)   # a directory: open() fails
    config = load_config(repo.root, repo.base, home=home)
    assert (config.status, config.reason) == ("ignored", "unreadable:global")
    assert effective_patterns(config) == SDD_DEFAULT_PATTERNS


def test_unknown_base_ignores_the_config(repo, home):
    config = load_config(repo.root, "0" * 40, home=home)
    assert (config.status, config.reason) == ("ignored", "unreadable:repo")


# The branch under review must not weaken its own pass 2: the repo file is
# read as it is at the base commit, never from the worktree or the branch.


def test_worktree_config_is_not_read(repo, home):
    repo.write(".claude/startup.toml", '[tcs]\npre_pr_review_paths_remove = ["**/.claude/**", "*.py"]\n')
    repo.write("tests/test_a.py", "x = 2\n")
    head = repo.commit("branch weakens its own review")
    config = load_config(repo.root, repo.base, home=home)
    assert config.status == "absent"
    patterns = effective_patterns(config)
    assert patterns == SDD_DEFAULT_PATTERNS
    assert _pass2(repo, head, patterns) is True


def test_uncommitted_worktree_config_is_not_read(repo, home):
    _write(repo.root / ".claude/startup.toml", '[tcs]\npre_pr_review_paths_remove = ["*.py"]\n')
    assert load_config(repo.root, repo.base, home=home).status == "absent"


def test_base_config_removes_a_pattern_whatever_the_branch_says(repo, home):
    _base_config(repo, '[tcs]\npre_pr_review_paths_remove = ["*.py"]\n')
    repo.write(".claude/startup.toml", '[tcs]\npre_pr_review_paths_remove = []\n')
    repo.commit("branch changes the config")
    config = load_config(repo.root, repo.base, home=home)
    assert (config.status, config.remove) == ("ok", ["*.py"])
    assert "*.py" not in effective_patterns(config)


def test_broken_base_config_is_ignored_even_when_the_branch_fixes_it(repo, home):
    _base_config(repo, '[tcs]\npre_pr_review_paths_add = [\n')
    repo.write(".claude/startup.toml", '[tcs]\npre_pr_review_paths_add = ["x/**"]\n')
    repo.commit("branch fixes the config")
    config = load_config(repo.root, repo.base, home=home)
    assert (config.status, config.reason) == ("ignored", "toml_error:repo")


def test_config_missing_at_base_falls_back_to_global(repo, home):
    _write(home / ".claude/startup.toml", '[tcs]\npre_pr_review_paths_remove = ["*.sh"]\n')
    repo.write(".claude/startup.toml", '[tcs]\npre_pr_review_paths_remove = []\n')
    repo.commit("added on the branch only")
    config = load_config(repo.root, repo.base, home=home)
    assert (config.status, config.remove) == ("ok", ["*.sh"])


def test_repo_config_is_read_through_the_fixed_git_runner(repo, home, monkeypatch):
    _base_config(repo, '[tcs]\npre_pr_review_paths_add = ["x/**"]\n')
    seen = []
    real_run = subprocess.run

    def spy(argv, **kwargs):
        seen.append((argv, kwargs))
        return real_run(argv, **kwargs)

    monkeypatch.setattr(paths.subprocess, "run", spy)
    assert load_config(repo.root, repo.base, home=home).add == ["x/**"]
    assert seen
    for argv, kwargs in seen:
        assert isinstance(argv, list) and argv[0] == "git"
        assert kwargs["stdin"] is subprocess.DEVNULL
        assert kwargs["timeout"] > 0
        assert kwargs["env"]["LC_ALL"] == "C"
        assert kwargs["env"]["GIT_NO_LAZY_FETCH"] == "1"


def test_no_home_ignores_the_config(repo, monkeypatch):
    def no_home():
        raise RuntimeError("Could not determine home directory.")

    monkeypatch.setattr(paths.Path, "home", staticmethod(no_home))
    config = load_config(repo.root, repo.base)
    assert (config.status, config.reason) == ("ignored", "no_home")
    assert config.status_line() == "config=ignored:no_home"


def test_missing_tomllib_is_ignored(repo, home, monkeypatch):
    _base_config(repo, '[tcs]\npre_pr_review_paths_remove = ["*.py"]\n')
    monkeypatch.setitem(sys.modules, "tomllib", None)   # import tomllib -> ImportError
    config = load_config(repo.root, repo.base, home=home)
    assert (config.status, config.reason) == ("ignored", "tomllib_missing")
    assert effective_patterns(config) == SDD_DEFAULT_PATTERNS


def test_missing_tomllib_without_files_is_still_absent(repo, home, monkeypatch):
    monkeypatch.setitem(sys.modules, "tomllib", None)
    assert load_config(repo.root, repo.base, home=home).status == "absent"


def test_status_lines():
    assert Config().status_line() == "config=absent"
    assert Config(status="ok").status_line() == "config=ok"


def test_home_defaults_to_the_user_home(repo, tmp_path):
    _write(tmp_path / "home" / ".claude/startup.toml", '[tcs]\npre_pr_review_paths_add = ["g/**"]\n')
    assert load_config(repo.root, repo.base).add == ["g/**"]
