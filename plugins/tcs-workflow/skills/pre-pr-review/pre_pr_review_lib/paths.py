"""Changed paths, pre-gates, the pass-2 rule and its config (spec 033, F2).

Whether the adversarial pass runs is decided here, by rule, from what git
reports, as the PR reviewer's `job/secondpass.js` decides it:

- the changed paths come from `git diff-tree -r -z --no-renames --raw`, so a
  rename arrives as D(old) + A(new) and both names are checked;
- a changed path that the effective pattern list covers needs pass 2;
- a file that did not exist before, or replaces what was no regular file (a
  symlink, a gitlink), and is executable needs pass 2 whatever its name; a
  mode that is not six octal digits counts as executable and an old mode that
  is not six octal digits as no regular file (the doubt costs one more pass,
  never a skipped one);
- a path that `globs.normalise_path` refuses (`..`, control characters)
  needs pass 2: the PR reviewer counts an unusable path as a hit.

The pre-gates follow `job/pregates.js`: more than 1500 diff lines (additions
plus deletions), more than 50 files, a file over 200 000 bytes, a binary file
or a NUL byte in an added line make the change unreviewable.

The repo's `.claude/startup.toml` is read as it is at the base commit, never
from the worktree: a branch must not be able to turn off its own pass 2.

Paths are read as bytes and decoded with `surrogateescape`, so a non-UTF-8
name survives the round trip; `escape_path` makes any path safe to print.
git runs with a list argv, stdin closed, a timeout, `LC_ALL=C` and
`GIT_NO_LAZY_FETCH=1`. Standard library only.
"""

from __future__ import annotations

import os
import re
import subprocess
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path

from .globs import compile_glob, normalise_path

__all__ = [
    "ChangedEntry", "Config", "DEFAULT_PATTERNS", "GitError",
    "changed_entries", "effective_patterns", "escape_field", "escape_path", "load_config",
    "needs_pass2", "parse_raw", "pass2_paths", "unreviewable",
]

DEFAULT_PATTERNS = (
    # from the PR reviewer's executablePaths, made depth-independent where the reviewer anchors at the root
    "*.sh", "*.bash", "*.zsh", "Makefile", "**/auth/**",
    "**/scripts/**", "**/bin/**", "**/hooks/**", "**/githooks/**", ".githooks/**",
    # added for this repo's kinds of executable change
    "*.py", ".github/workflows/**", "**/.claude/**", ".mcp.json",
    "**/skills/**/*.md", "**/agents/**/*.md", "**/commands/**/*.md",
    "CLAUDE.md", "AGENTS.md",
)

MAX_DIFF_LINES = 1500
MAX_FILES = 50
MAX_FILE_BYTES = 200_000

GIT_TIMEOUT_SECONDS = 60
CONFIG_KEYS = ("pre_pr_review_paths_add", "pre_pr_review_paths_remove")

_REGULAR_FILE_MODES = ("100644", "100755")
_GITLINK_MODE = "160000"
_MODE = re.compile(r"[0-7]{6}")
_OBJECT_ID = re.compile(r"[0-9a-f]{40}|[0-9a-f]{64}")
_EXECUTABLE_BITS = 0o111


class GitError(RuntimeError):
    """git could not be run, failed, or printed what this module cannot parse.
    The message names the git command, never repository content."""


@dataclass(frozen=True)
class ChangedEntry:
    old_mode: str
    new_mode: str
    old_id: str
    new_id: str
    status: str
    path: str  # decoded with surrogateescape; `os.fsencode` gives git's bytes back


# ---------------------------------------------------------------------------
# git


def _git(root, args: list[str], what: str) -> bytes:
    env = dict(os.environ)
    env.update({
        "LC_ALL": "C",
        "GIT_NO_LAZY_FETCH": "1",
        "GIT_LITERAL_PATHSPECS": "1",
        "GIT_OPTIONAL_LOCKS": "0",
    })
    try:
        done = subprocess.run(
            ["git", "-C", os.fspath(root), "-c", "core.quotePath=true", *args],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            timeout=GIT_TIMEOUT_SECONDS,
            env=env,
            check=False,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        raise GitError(f"git {what}: {type(exc).__name__}") from None
    if done.returncode != 0:
        raise GitError(f"git {what}: exit {done.returncode}")
    return done.stdout


def _decode(raw: bytes) -> str:
    return raw.decode("utf-8", "surrogateescape")


def parse_raw(data: bytes) -> list[ChangedEntry]:
    """Records `:<old_mode> <new_mode> <old_id> <new_id> <status>\\0<path>\\0`
    of `diff-tree -z --raw --no-renames`. Modes are kept as git printed them
    (the pass-2 rule judges them); anything else out of shape raises."""
    fields = data.split(b"\0")
    if fields and fields[-1] == b"":
        fields.pop()
    if len(fields) % 2:
        raise GitError("git diff-tree: truncated record")
    entries = []
    for hdr, raw_path in zip(fields[::2], fields[1::2]):
        parts = _decode(hdr).split(" ")
        if len(parts) != 5 or not parts[0].startswith(":"):
            raise GitError("git diff-tree: malformed record")
        old_mode, new_mode, old_id, new_id, status = parts[0][1:], *parts[1:]
        if not (_OBJECT_ID.fullmatch(old_id) and _OBJECT_ID.fullmatch(new_id)):
            raise GitError("git diff-tree: malformed object id")
        # R and C carry two paths; with --no-renames they never appear.
        if not status or not status[0].isalpha() or status[0] in "RC":
            raise GitError("git diff-tree: unexpected status")
        entries.append(ChangedEntry(old_mode, new_mode, old_id, new_id, status[0], _decode(raw_path)))
    return entries


def changed_entries(root, base: str, head: str) -> list[ChangedEntry]:
    """Every change from base to head, a rename as D(old) + A(new)."""
    out = _git(root, ["diff-tree", "-r", "-z", "--no-renames", "--raw", "--no-abbrev",
                      "--end-of-options", base, head], "diff-tree")
    return parse_raw(out)


# ---------------------------------------------------------------------------
# Output


def escape_path(path: str) -> str:
    """The path safe for one output line: a non-UTF-8 byte, a control or format
    character, a line or paragraph separator and the backslash become `\\xNN`
    per byte; printable text stays as it is."""
    out = []
    for char in path:
        code = ord(char)
        if 0xDC80 <= code <= 0xDCFF:  # a byte surrogateescape could not decode
            out.append(f"\\x{code - 0xDC00:02x}")
        elif char == "\\" or unicodedata.category(char) in ("Cc", "Cf", "Cs", "Zl", "Zp"):
            out.extend(f"\\x{b:02x}" for b in char.encode("utf-8", "surrogatepass"))
        else:
            out.append(char)
    return "".join(out)


def escape_field(text: str) -> str:
    """`escape_path`, and `=` as `\\x3d`: the value safe inside a line that
    holds several `key=value` fields, where every `=` left is a separator. Text
    from the reviewer's reply can then never forge another key."""
    return escape_path(text).replace("=", "\\x3d")


# ---------------------------------------------------------------------------
# The pass-2 rule


def _is_new_executable(entry: ChangedEntry) -> bool:
    """New: it did not exist, or it replaces what was no regular file. A chmod
    of an existing regular file is left to the path rule."""
    if entry.old_mode in _REGULAR_FILE_MODES:
        return False
    if not _MODE.fullmatch(entry.new_mode):
        return True  # unreadable mode: executable
    return bool(int(entry.new_mode, 8) & _EXECUTABLE_BITS)


def pass2_paths(entries, patterns) -> list[str]:
    """The changed paths that need pass 2, in diff order. Raises (via
    `compile_glob`) on a pattern that is no glob, whatever the entries are."""
    compiled = [compile_glob(p) for p in patterns]
    hits = []
    for entry in entries:
        if (normalise_path(entry.path) is None
                or any(glob.covers(entry.path) for glob in compiled)
                or _is_new_executable(entry)):
            hits.append(entry.path)
    return hits


def needs_pass2(entries, patterns) -> bool:
    return bool(pass2_paths(entries, patterns))


# ---------------------------------------------------------------------------
# Pre-gates


def _numstat(root, base: str, head: str) -> list[tuple[int | None, int | None, str]]:
    out = _git(root, ["diff", "--numstat", "-z", "--no-renames", "--no-ext-diff", "--no-textconv",
                      "--end-of-options", base, head], "diff --numstat")
    rows = []
    for record in out.split(b"\0"):
        if not record:
            continue
        parts = record.split(b"\t", 2)
        if len(parts) != 3:
            raise GitError("git diff --numstat: malformed record")
        added, deleted, raw_path = parts
        if added == b"-" and deleted == b"-":
            rows.append((None, None, _decode(raw_path)))
        elif added.isdigit() and deleted.isdigit():
            rows.append((int(added), int(deleted), _decode(raw_path)))
        else:
            raise GitError("git diff --numstat: malformed count")
    return rows


def _blob_sizes(root, head: str, present) -> dict[str, int]:
    """The size at head of every present entry but a gitlink, which has none.
    A path git does not report, or reports without a size, raises: a missing
    size must never pass as a small file."""
    if not present:
        return {}
    out = _git(root, ["ls-tree", "-r", "-l", "-z", "--full-tree", "--end-of-options", head, "--",
                      *(e.path for e in present)], "ls-tree")
    sizes = {}
    for record in out.split(b"\0"):
        if not record:
            continue
        meta, sep, raw_path = record.partition(b"\t")
        parts = meta.split()
        if not sep or len(parts) != 4:
            raise GitError("git ls-tree: malformed record")
        if parts[3].isdigit():
            sizes[_decode(raw_path)] = int(parts[3])
        elif parts[0] != _GITLINK_MODE.encode():
            raise GitError("git ls-tree: missing size")
    for entry in present:
        if entry.new_mode != _GITLINK_MODE and entry.path not in sizes:
            raise GitError("git ls-tree: missing size")
    return sizes


_C_ESCAPES = {ord("a"): 7, ord("b"): 8, ord("t"): 9, ord("n"): 10, ord("v"): 11,
              ord("f"): 12, ord("r"): 13, ord('"'): 34, ord("\\"): 92}


def _unquote(name: bytes) -> bytes:
    """A file name of a patch header, C-quoted by git when it holds a special byte."""
    if not name.startswith(b'"'):
        return name[:-1] if name.endswith(b"\t") else name
    out = bytearray()
    i = 1
    while i < len(name):
        byte = name[i]
        if byte == 0x22:  # closing quote
            return bytes(out)
        if byte == 0x5C and i + 1 < len(name):
            nxt = name[i + 1]
            if nxt in _C_ESCAPES:
                out.append(_C_ESCAPES[nxt])
                i += 2
                continue
            octal = name[i + 1:i + 4]
            if len(octal) == 3 and all(0x30 <= b <= 0x37 for b in octal):
                out.append(int(octal, 8) & 0xFF)
                i += 4
                continue
        out.append(byte)
        i += 1
    raise GitError("git diff: malformed quoted path")


def _nul_paths(root, base: str, head: str) -> list[str]:
    """Paths whose added lines hold a NUL byte, in diff order."""
    out = _git(root, ["diff", "--no-renames", "--no-color", "--no-ext-diff", "--no-textconv",
                      "--submodule=short", "--unified=0", "--src-prefix=a/", "--dst-prefix=b/",
                      "--end-of-options", base, head], "diff")
    hits: list[str] = []
    current: str | None = None
    in_header = False
    for line in out.split(b"\n"):
        if line.startswith(b"diff --git "):
            in_header, current = True, None
        elif in_header:
            if line.startswith(b"+++ "):
                name = _unquote(line[4:])
                current = _decode(name[2:]) if name.startswith(b"b/") else None
            elif line.startswith(b"@@"):
                in_header = False
        elif line.startswith(b"+") and b"\0" in line:
            hit = current if current is not None else "?"
            if hit not in hits:
                hits.append(hit)
    return hits


def unreviewable(root, base: str, head: str, entries) -> str | None:
    """None when the change passes the PR reviewer's pre-gates, otherwise the
    first gate that trips: `lines`, `files`, `file_bytes:<path>`,
    `binary:<path>` or `nul:<path>`, the path escaped for output."""
    numstat = _numstat(root, base, head)
    lines = sum((added or 0) + (deleted or 0) for added, deleted, _ in numstat)
    if lines > MAX_DIFF_LINES:
        return "lines"
    if len(entries) > MAX_FILES:
        return "files"
    present = [e for e in entries if e.status != "D"]
    sizes = _blob_sizes(root, head, present)
    for entry in present:
        if sizes.get(entry.path, 0) > MAX_FILE_BYTES:  # only a gitlink has no size
            return f"file_bytes:{escape_path(entry.path)}"
    for added, _, path in numstat:
        if added is None:
            return f"binary:{escape_path(path)}"
    nul = _nul_paths(root, base, head)
    if nul:
        return f"nul:{escape_path(nul[0])}"
    return None


# ---------------------------------------------------------------------------
# Config


@dataclass
class Config:
    add: list[str] = field(default_factory=list)
    remove: list[str] = field(default_factory=list)
    status: str = "absent"  # ok | absent | ignored
    reason: str | None = None

    def status_line(self) -> str:
        if self.status == "ignored":
            return f"config=ignored:{self.reason}"
        return f"config={self.status}"


def _ignored(reason: str) -> Config:
    return Config(status="ignored", reason=reason)


REPO_CONFIG_PATH = ".claude/startup.toml"


def _repo_config_at(root, base: str) -> bytes | None:
    """The repo config as it is at the base commit, None when it has none.
    Never read from the worktree: the branch under review must not weaken its
    own pass 2, so a config change takes effect once it has merged."""
    out = _git(root, ["ls-tree", "-z", "--full-tree", "--end-of-options", base, "--", REPO_CONFIG_PATH],
               "ls-tree config")
    records = [r for r in out.split(b"\0") if r]
    if not records:
        return None
    meta, sep, raw_path = records[0].partition(b"\t")
    parts = meta.split()
    if (len(records) != 1 or not sep or raw_path != REPO_CONFIG_PATH.encode() or len(parts) != 3
            or parts[0].decode("ascii", "replace") not in _REGULAR_FILE_MODES or parts[1] != b"blob"
            or not _OBJECT_ID.fullmatch(parts[2].decode("ascii", "replace"))):
        raise GitError("git ls-tree config: not a file")
    return _git(root, ["cat-file", "blob", parts[2].decode("ascii")], "cat-file config")


def load_config(root, base: str, home=None) -> Config:
    """`[tcs] pre_pr_review_paths_add` / `_remove` from `.claude/startup.toml`
    as it is at `base` (read with git, never from the worktree) and from
    `<home>/.claude/startup.toml`. Per key the repo file's array replaces the
    global one; a key absent in the repo falls back to the global file.
    Anything that cannot be read or is out of shape ignores the whole config
    (status `ignored`, a reason naming the rule, file and key, never content)."""
    try:
        home = Path.home() if home is None else Path(home)
    except (RuntimeError, KeyError):  # HOME unset and no passwd entry
        return _ignored("no_home")
    texts: list[tuple[str, bytes]] = []
    try:
        repo_text = _repo_config_at(root, base)
    except GitError:
        return _ignored("unreadable:repo")
    if repo_text is not None:
        texts.append(("repo", repo_text))
    try:
        with open(home / ".claude" / "startup.toml", "rb") as handle:
            texts.append(("global", handle.read()))
    except FileNotFoundError:
        pass
    except OSError:
        return _ignored("unreadable:global")
    if not texts:
        return Config()
    try:
        import tomllib
    except ImportError:
        return _ignored("tomllib_missing")

    tables: dict[str, dict] = {}
    for where, data in texts:
        try:
            document = tomllib.loads(data.decode("utf-8"))
        except (tomllib.TOMLDecodeError, UnicodeDecodeError):
            return _ignored(f"toml_error:{where}")
        tcs = document.get("tcs", {})
        if not isinstance(tcs, dict):
            return _ignored(f"not_table:{where}:tcs")
        for key in CONFIG_KEYS:
            if key not in tcs:
                continue
            value = tcs[key]
            if not isinstance(value, list):
                return _ignored(f"not_list:{where}:{key}")
            if not all(isinstance(item, str) for item in value):
                return _ignored(f"not_string:{where}:{key}")
        tables[where] = tcs

    chosen: dict[str, list[str]] = {}
    for key in CONFIG_KEYS:
        for where in ("repo", "global"):
            if key in tables.get(where, {}):
                chosen[key] = list(tables[where][key])
                if key == "pre_pr_review_paths_add":
                    for pattern in chosen[key]:
                        try:
                            compile_glob(pattern)
                        except (TypeError, ValueError):
                            return _ignored(f"invalid_glob:{where}:{key}")
                break
    return Config(add=chosen.get(CONFIG_KEYS[0], []), remove=chosen.get(CONFIG_KEYS[1], []), status="ok")


def effective_patterns(config: Config) -> list[str]:
    """The default list without the removed entries (exact default entries
    only; anything else is ignored), then the added patterns not yet listed."""
    removed = set(config.remove)
    patterns = [p for p in DEFAULT_PATTERNS if p not in removed]
    for pattern in config.add:
        if pattern not in patterns:
            patterns.append(pattern)
    return patterns
