"""Reviewer reply validation and round verdict (spec 033, ADR-3).

A port of the PR reviewer's `job/verdict.js`. The reviewer's reply is untrusted
model text; the session may act on it only when it is exactly one verdict of
the fixed shape (`runner/verdict.schema.json`):

- exactly one JSON object and nothing around it (no prose, no second object,
  no array). In-session addition: the object may sit inside exactly one
  ```json fence with only whitespace outside it;
- no duplicate keys, at any depth (a parser would keep the last one silently,
  so `{"verdict":"changes","verdict":"approve"}` would read as an approval);
- only the known keys, enum values, types and length limits. Lengths count
  UTF-16 units like JavaScript's `String.length`, so text outside the BMP is
  rejected slightly early: fail closed. `line` is a positive integer and never
  a bool (Python's `True` is an `int`);
- an approval carrying a finding above `info` contradicts itself and becomes
  `changes` (`downgraded`). Never the other way round.

An invalid reply yields `valid=False` with an `error` naming the failed rule; it
carries no model text, so it is safe to print and log.

`round_verdict` combines the passes of one round with the recorded rejections:
an approval can only come from valid passes with nothing open, and a pass that
says `changes` without a finding above info carries a synthetic finding. No I/O
here; the state module builds these data classes from its JSON file.
"""

from __future__ import annotations

import json
import math
import re
from dataclasses import dataclass, field

__all__ = [
    "LIMITS",
    "SEVERITIES",
    "VERDICTS",
    "Finding",
    "PassResult",
    "Rejection",
    "RoundInput",
    "BRIEF_INCOMPLETE",
    "is_brief_incomplete",
    "is_usable",
    "limit_finding",
    "open_findings",
    "parse_reply",
    "round_verdict",
    "verdict_finding",
]

VERDICTS = ("approve", "changes")
SEVERITIES = ("info", "low", "medium", "high")
LIMITS = {"summary": 600, "title": 120, "detail": 600}

VERDICT_KEYS = ("verdict", "summary", "findings")
FINDING_REQUIRED = ("severity", "path", "title", "detail")
FINDING_KEYS = FINDING_REQUIRED + ("line",)

# JSON whitespace only (RFC 8259), not Python's wider `\s`.
_FENCE = re.compile(r"\A[ \t\r\n]*```json[ \t]*\r?\n(.*)\r?\n[ \t]*```[ \t\r\n]*\Z", re.DOTALL)


@dataclass
class Finding:
    severity: str
    path: str
    title: str
    detail: str
    line: int | None = None
    id: str | None = None  # "R<n>-P<p>-<k>", assigned by the state module

    def to_dict(self) -> dict:
        data: dict = {}
        if self.id is not None:
            data["id"] = self.id
        data.update(severity=self.severity, path=self.path)
        if self.line is not None:
            data["line"] = self.line
        data.update(title=self.title, detail=self.detail)
        return data

    @classmethod
    def from_dict(cls, data: dict) -> Finding:
        return cls(
            severity=data["severity"],
            path=data["path"],
            title=data["title"],
            detail=data["detail"],
            line=data.get("line"),
            id=data.get("id"),
        )


@dataclass
class PassResult:
    valid: bool
    error: str | None = None
    verdict: str | None = None  # "approve" | "changes" after normalisation; None when invalid
    downgraded: bool = False
    summary: str = ""
    findings: list[Finding] = field(default_factory=list)

    def to_dict(self) -> dict:
        data: dict = {"valid": self.valid}
        if self.error is not None:
            data["error"] = self.error
        data.update(
            verdict=self.verdict,
            downgraded=self.downgraded,
            summary=self.summary,
            findings=[f.to_dict() for f in self.findings],
        )
        return data

    @classmethod
    def from_dict(cls, data: dict) -> PassResult:
        return cls(
            valid=data["valid"],
            error=data.get("error"),
            verdict=data.get("verdict"),
            downgraded=data.get("downgraded", False),
            summary=data.get("summary", ""),
            findings=[Finding.from_dict(f) for f in data.get("findings", [])],
        )


@dataclass
class Rejection:
    id: str
    reason: str
    round: int
    same_as: str | None = None  # set by `carry`: the earlier rejection whose reason was reused

    def to_dict(self) -> dict:
        data: dict = {"id": self.id, "reason": self.reason, "round": self.round}
        if self.same_as is not None:
            data["same_as"] = self.same_as
        return data

    @classmethod
    def from_dict(cls, data: dict) -> Rejection:
        return cls(id=data["id"], reason=data["reason"], round=data["round"], same_as=data.get("same_as"))


@dataclass
class RoundInput:
    """The part of a Round (SDD "ENTITY: Round") the verdict depends on."""

    n: int
    pass2: bool
    passes: dict[str, PassResult] = field(default_factory=dict)  # keys "1" and, with pass 2, "2"
    unreviewable: str | None = None  # "lines" | "files" | "file_bytes:<path>" | ...


# --- reply validation ----------------------------------------------------------------


def _fail(error: str) -> PassResult:
    return PassResult(valid=False, error=error)


def _utf16_len(text: str) -> int:
    return len(text.encode("utf-16-le")) // 2


def _key_error(obj: dict, allowed: tuple, required: tuple, where: str) -> str | None:
    for key in obj:
        if key not in allowed:
            return f"{where}: unknown key"
    for key in required:
        if key not in obj:
            return f"{where}: missing {key}"
    return None


def _text_error(value: object, limit: int, where: str) -> str | None:
    if not isinstance(value, str):
        return f"{where}: not a string"
    if _utf16_len(value) > limit:
        return f"{where}: longer than {limit}"
    return None


def _positive_int(value: object) -> int | None:
    """The line as an int, or None. JSON `1.0` is the integer 1, as in JavaScript."""
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value if value >= 1 else None
    if isinstance(value, float) and math.isfinite(value) and value.is_integer() and value >= 1:
        return int(value)
    return None


def _finding_error(item: object, where: str) -> str | None:
    if not isinstance(item, dict):
        return f"{where}: not an object"
    keys = _key_error(item, FINDING_KEYS, FINDING_REQUIRED, where)
    if keys:
        return keys
    severity = item["severity"]
    if not isinstance(severity, str) or severity not in SEVERITIES:
        return f"{where}.severity: not a known value"
    if not isinstance(item["path"], str) or item["path"] == "":
        return f"{where}.path: not a non-empty string"
    if "line" in item and _positive_int(item["line"]) is None:
        return f"{where}.line: not a positive integer"
    return _text_error(item["title"], LIMITS["title"], f"{where}.title") or _text_error(
        item["detail"], LIMITS["detail"], f"{where}.detail"
    )


def _copy_finding(item: dict) -> Finding:
    line = _positive_int(item["line"]) if "line" in item else None
    return Finding(severity=item["severity"], path=item["path"], title=item["title"], detail=item["detail"], line=line)


def _validate(value: object) -> PassResult:
    if not isinstance(value, dict):
        return _fail("verdict: not an object")
    keys = _key_error(value, VERDICT_KEYS, VERDICT_KEYS, "verdict")
    if keys:
        return _fail(keys)
    verdict = value["verdict"]
    if not isinstance(verdict, str) or verdict not in VERDICTS:
        return _fail("verdict.verdict: not a known value")
    summary_error = _text_error(value["summary"], LIMITS["summary"], "verdict.summary")
    if summary_error:
        return _fail(summary_error)
    if not isinstance(value["findings"], list):
        return _fail("verdict.findings: not an array")
    for index, item in enumerate(value["findings"]):
        error = _finding_error(item, f"verdict.findings[{index}]")
        if error:
            return _fail(error)

    findings = [_copy_finding(item) for item in value["findings"]]
    downgraded = verdict == "approve" and any(f.severity != "info" for f in findings)
    return PassResult(
        valid=True,
        verdict="changes" if downgraded else verdict,
        downgraded=downgraded,
        summary=value["summary"],
        findings=findings,
    )


def _reject_constant(_name: str) -> object:
    raise ValueError("non-finite number")  # NaN, Infinity: not JSON


def parse_reply(text: object) -> PassResult:
    """Judge the reviewer's raw reply."""
    if not isinstance(text, str):
        return _fail("output: not text")
    fenced = _FENCE.match(text)
    body = fenced.group(1) if fenced else text

    duplicate = False

    def pairs(items: list[tuple[str, object]]) -> dict:
        nonlocal duplicate
        obj: dict = {}
        for key, value in items:
            if key in obj:
                duplicate = True
            obj[key] = value
        return obj

    try:
        # json.loads refuses prose around the value and a second value
        value = json.loads(body, object_pairs_hook=pairs, parse_constant=_reject_constant)
    except (ValueError, RecursionError):
        return _fail("output: not exactly one JSON value")
    if not isinstance(value, dict):
        return _fail("verdict: not an object")
    if duplicate:
        return _fail("output: duplicate key")
    return _validate(value)


# --- round combination ----------------------------------------------------------------


def limit_finding(rnd: RoundInput) -> Finding | None:
    """The synthetic finding an unreviewable round carries, open until rejected with a reason."""
    if rnd.unreviewable is None:
        return None
    return Finding(
        id=f"R{rnd.n}-LIMIT",
        severity="medium",
        path="(change)",
        title="Part of the change could not be reviewed",
        detail=f"part of the change could not be reviewed: {rnd.unreviewable}",
    )


def verdict_finding(rnd: RoundInput, pass_key: str) -> Finding | None:
    """The synthetic finding a `changes` pass without a finding above info carries.

    The PR reviewer's decide.js treats any `changes` pass as changes, so the
    reviewer's verdict is never ignored; open until rejected with a reason.
    """
    result = rnd.passes.get(pass_key)
    if result is None or result.verdict != "changes":
        return None
    if any(f.severity != "info" for f in result.findings):
        return None
    return Finding(
        id=f"R{rnd.n}-P{pass_key}-VERDICT",
        severity="medium",
        path="(change)",
        title="The reviewer returned changes without a finding above info",
        detail="the reviewer returned changes without a finding above info",
    )


def _dispatched(rnd: RoundInput) -> list[str]:
    return ["1", "2"] if rnd.pass2 else ["1"]


BRIEF_INCOMPLETE = "The brief is incomplete"


def is_brief_incomplete(result: PassResult) -> bool:
    """The reviewer's own refusal of a brief it could not use (its Decision: Brief):
    a finding on `(change)` with exactly that title, so nothing was reviewed."""
    return any(f.path == "(change)" and f.title.strip() == BRIEF_INCOMPLETE for f in result.findings)


def is_usable(result: PassResult | None) -> bool:
    """A pass the round can be judged on: valid and with a known verdict (fail closed)."""
    return result is not None and result.valid is True and result.verdict in VERDICTS


def open_findings(rnd: RoundInput, rejections: list[Rejection]) -> list[Finding]:
    """Findings above info that no rejection with a non-empty reason settles.

    A carried finding is a rejection too: `carry` records one with the earlier reason.
    A finding without an id can never be settled.
    """
    settled = {r.id for r in rejections if r.id is not None and r.reason.strip()}
    candidates: list[Finding] = []
    for key in _dispatched(rnd):
        if key not in rnd.passes:
            continue
        candidates.extend(rnd.passes[key].findings)
        synthetic = verdict_finding(rnd, key)
        if synthetic is not None:
            candidates.append(synthetic)
    limit = limit_finding(rnd)
    if limit is not None:
        candidates.append(limit)
    return [f for f in candidates if f.severity != "info" and (f.id is None or f.id not in settled)]


def round_verdict(rnd: RoundInput, rejections: list[Rejection]) -> str:
    """`unreviewed` | `changes` | `approve` for one round."""
    if not all(is_usable(rnd.passes.get(p)) for p in _dispatched(rnd)):
        return "unreviewed"
    if open_findings(rnd, rejections):
        return "changes"
    return "approve"
