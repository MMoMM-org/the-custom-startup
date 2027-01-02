"""Glob matcher in the PR reviewer's dialect (spec 033, ADR-7).

A port of the PR reviewer's `job/glob.js`, so that the pre-PR path list means
what the reviewer's `executablePaths` means where the two overlap:

- matching ignores case and Unicode composition (NFC, then each character
  folded on its own: upper, then lower, so ß/ss, ς/σ and İ/i̇ are one name);
- `*` and `?` stay inside one path segment; `?` is one character as the path
  spells it, with its combining marks and whatever folding makes of it;
  `**` as a whole segment spans directories, inside a segment it is refused;
  dotfiles match like any other name;
- a leading `/` or a `/` inside the pattern anchors it at the repo root; a
  pattern without one matches at any depth;
- a pattern also covers everything below a path it matches, and `dir/**`
  covers `dir` itself.

No regular expressions on the match path: both levels walk the path once with
a set of pattern positions, so the cost is pattern length x path length.
Standard library only.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass

__all__ = ["CompiledGlob", "compile_glob", "glob_matches", "normalise_path"]

# C0 and C1 controls (NEL among them) and the line and paragraph separators.
_UNSAFE_CHARS = re.compile("[\u0000-\u001f\u007f-\u009f\u2028\u2029]")

_STAR = object()
_ANY = object()
_GLOBSTAR = "**"


def normalise_path(raw: object) -> str | None:
    """The path without `./`, `//`, `.` segments and outer slashes, in its own
    case, or None when it is no usable path: not a string, empty, holding a
    control character or separator, or holding a `..` segment (rejected, not
    resolved: git never reports one)."""
    if not isinstance(raw, str) or _UNSAFE_CHARS.search(raw):
        return None
    segments = []
    for segment in raw.split("/"):
        if segment in ("", "."):
            continue
        if segment == "..":
            return None
        segments.append(segment)
    return "/".join(segments) if segments else None


def _fold_char(char: str) -> str:
    return char.upper().lower()


def _match_key(text: str) -> str:
    return "".join(_fold_char(c) for c in unicodedata.normalize("NFC", text))


def _is_combining(unit: str) -> bool:
    return unicodedata.category(unit).startswith("M")


def _fold_path(path: str) -> list[list[tuple[str, bool]]]:
    """The path split into names of units (char, joined), one unit per folded
    code point; `joined` marks a later code point of an expanding folding or a
    combining mark, which `?` takes together with the character before it."""
    names: list[list[tuple[str, bool]]] = [[]]
    for char in unicodedata.normalize("NFC", path):
        folded = _fold_char(char)
        if folded == "/":
            names.append([])
            continue
        for i, unit in enumerate(folded):
            names[-1].append((unit, i > 0 or _is_combining(unit)))
    return names


def _segment_tokens(segment: str) -> list:
    return [_STAR if c == "*" else _ANY if c == "?" else c for c in segment]


def _segment_matches(tokens: list, name: list[tuple[str, bool]]) -> bool:
    end = len(tokens)

    def closure(positions: set[int]) -> set[int]:
        for p in range(end):
            if p in positions and tokens[p] is _STAR:
                positions.add(p + 1)
        return positions

    positions = closure({0})
    absorbing: set[int] = set()  # positions just past an ANY that may take joined units
    for char, joined in name:
        nxt: set[int] = set()
        next_absorbing: set[int] = set()
        for p in positions:
            if p == end:
                continue
            token = tokens[p]
            if token is _STAR:
                nxt.add(p)
            elif token is _ANY:
                nxt.add(p + 1)
                next_absorbing.add(p + 1)
            elif token == char:
                nxt.add(p + 1)
        if joined:
            nxt |= absorbing
            next_absorbing |= absorbing
        if not nxt:
            return False
        positions = closure(nxt)
        absorbing = next_absorbing
    return end in positions


def _path_matches(segments: list, names: list, below: bool) -> bool:
    end = len(segments)

    def closure(positions: set[int]) -> set[int]:
        for p in range(end):
            if p in positions and segments[p] == _GLOBSTAR:
                positions.add(p + 1)
        return positions

    positions = closure({0})
    for name in names:
        if below and end in positions:
            return True
        nxt: set[int] = set()
        for p in positions:
            if p == end:
                continue
            segment = segments[p]
            if segment == _GLOBSTAR:
                nxt.add(p)
            elif _segment_matches(segment, name):
                nxt.add(p + 1)
        if not nxt:
            return False
        positions = closure(nxt)
    return end in positions


@dataclass(frozen=True)
class CompiledGlob:
    glob: str
    _segments: tuple

    def covers(self, path: object) -> bool:
        """Whether the pattern matches the path or anything above it; a path
        that `normalise_path` refuses matches nothing."""
        normalised = normalise_path(path)
        if normalised is None:
            return False
        return _path_matches(list(self._segments), _fold_path(normalised), True)


def compile_glob(pattern: object) -> CompiledGlob:
    """Compile a pattern; raises TypeError on a non-string and ValueError on a
    pattern that is no glob (control characters, `..`, empty, `**` inside a
    segment), so a broken list never reads as an empty one."""
    if not isinstance(pattern, str):
        raise TypeError(f"glob must be a string, got {pattern!r}")
    if _UNSAFE_CHARS.search(pattern):
        raise ValueError(f"glob must not contain control characters: {pattern!r}")
    text = _match_key(pattern)
    rooted = text.startswith("/")
    parts: list[str] = []
    for part in text.split("/"):
        if part in ("", "."):
            continue
        if part == "..":
            raise ValueError(f'glob must not contain "..": {pattern!r}')
        if part != _GLOBSTAR and _GLOBSTAR in part:
            raise ValueError(f'"**" must be a whole path segment: {pattern!r}')
        if part == _GLOBSTAR and parts and parts[-1] == _GLOBSTAR:
            continue
        parts.append(part)
    if not parts:
        raise ValueError(f"empty glob: {pattern!r}")

    anchored = rooted or len(parts) > 1
    if not anchored and parts[0] != _GLOBSTAR:
        parts.insert(0, _GLOBSTAR)
    # A trailing "**" says "everything below", which `covers` always adds.
    while parts and parts[-1] == _GLOBSTAR:
        parts.pop()

    segments = tuple(_GLOBSTAR if p == _GLOBSTAR else _segment_tokens(p) for p in parts)
    return CompiledGlob(pattern, segments)


def glob_matches(pattern: object, path: object) -> bool:
    """Whether the pattern covers the path. Raises on an invalid pattern; a path
    that is no usable path matches nothing (check `normalise_path` for that)."""
    return compile_glob(pattern).covers(path)
