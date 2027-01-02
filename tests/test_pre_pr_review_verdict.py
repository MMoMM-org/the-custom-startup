"""The pre-PR review reads the reviewer's reply the way the PR reviewer does (spec 033, ADR-3).

Why this exists: the reviewer's reply is untrusted model text, and the session
may act on it only when it is exactly one verdict of the fixed shape. The rules
mirror the PR reviewer's `job/verdict.js` (one test per rule below), plus one
in-session addition: the object may sit inside exactly one ```json fence.
`round_verdict` then combines the passes of a round with the recorded
rejections; an approval can only come from valid passes with nothing open.
"""

import json
import sys
from pathlib import Path

import pytest

SKILL_DIR = Path(__file__).resolve().parents[1] / "plugins" / "tcs-workflow" / "skills" / "pre-pr-review"
sys.path.insert(0, str(SKILL_DIR))

from pre_pr_review_lib.verdict import (  # noqa: E402
    Finding,
    PassResult,
    Rejection,
    RoundInput,
    open_findings,
    parse_reply,
    round_verdict,
)

SECRET = "MODEL-TEXT-MARKER"


def finding(severity="low", path="a.py", **extra):
    item = {"severity": severity, "path": path, "title": "t", "detail": "d"}
    item.update(extra)
    return item


def reply(verdict="changes", summary="s", findings=None, **extra):
    value = {"verdict": verdict, "summary": summary, "findings": findings if findings is not None else []}
    value.update(extra)
    return json.dumps(value)


def assert_invalid(text, rule_fragment):
    result = parse_reply(text)
    assert result.valid is False
    assert rule_fragment in result.error
    assert result.findings == []
    return result


# --- shape of the reply -------------------------------------------------------


def test_one_bare_object_is_accepted():
    result = parse_reply(reply(findings=[finding(line=3)]))
    assert result.valid is True
    assert result.error is None
    assert result.verdict == "changes"
    assert result.summary == "s"
    assert result.findings == [Finding(severity="low", path="a.py", title="t", detail="d", line=3)]


def test_whitespace_around_a_bare_object_is_accepted():
    assert parse_reply("\n  " + reply() + "\n\n").valid is True


def test_one_json_fence_with_only_whitespace_around_is_accepted():
    text = "\n  ```json\n" + reply(findings=[finding()]) + "\n```\n  "
    result = parse_reply(text)
    assert result.valid is True
    assert len(result.findings) == 1


def test_prose_around_the_object_is_invalid():
    assert_invalid("Here is my verdict: " + reply(), "not exactly one JSON value")
    assert_invalid(reply() + "\nThanks.", "not exactly one JSON value")


def test_prose_around_the_fence_is_invalid():
    assert_invalid("Verdict:\n```json\n" + reply() + "\n```\n", "not exactly one JSON value")
    assert_invalid("```json\n" + reply() + "\n```\nDone.", "not exactly one JSON value")


def test_two_objects_are_invalid():
    assert_invalid(reply() + "\n" + reply(), "not exactly one JSON value")


def test_two_fences_are_invalid():
    fence = "```json\n" + reply() + "\n```"
    assert_invalid(fence + "\n" + fence, "not exactly one JSON value")


def test_a_fence_without_the_json_tag_is_invalid():
    assert_invalid("```\n" + reply() + "\n```", "not exactly one JSON value")


def test_an_array_is_invalid():
    assert_invalid("[" + reply() + "]", "verdict: not an object")


def test_a_scalar_is_invalid():
    assert_invalid('"approve"', "verdict: not an object")


def test_non_text_is_invalid():
    assert_invalid(None, "output: not text")


def test_non_finite_numbers_are_invalid():
    assert_invalid(reply(findings=[finding()]).replace('"t"', "NaN"), "not exactly one JSON value")


# --- duplicate keys ---------------------------------------------------------------


def test_duplicate_top_level_key_is_invalid():
    assert_invalid('{"verdict":"changes","verdict":"approve","summary":"s","findings":[]}', "duplicate key")


def test_duplicate_key_in_a_finding_is_invalid():
    text = '{"verdict":"changes","summary":"s","findings":[' \
        '{"severity":"low","severity":"info","path":"a","title":"t","detail":"d"}]}'
    assert_invalid(text, "duplicate key")


def test_duplicate_key_spelled_with_an_escape_is_invalid():
    assert_invalid('{"verdict":"changes","v\\u0065rdict":"approve","summary":"s","findings":[]}', "duplicate key")


# --- keys ----------------------------------------------------------------------------


def test_unknown_top_level_key_is_invalid():
    assert_invalid(reply(extra="x"), "verdict: unknown key")


@pytest.mark.parametrize("key", ["verdict", "summary", "findings"])
def test_missing_top_level_key_is_invalid(key):
    value = json.loads(reply())
    del value[key]
    assert_invalid(json.dumps(value), f"verdict: missing {key}")


def test_unknown_finding_key_is_invalid():
    assert_invalid(reply(findings=[finding(fix="x")]), "verdict.findings[0]: unknown key")


@pytest.mark.parametrize("key", ["severity", "path", "title", "detail"])
def test_missing_finding_key_is_invalid(key):
    item = finding()
    del item[key]
    assert_invalid(reply(findings=[item]), f"verdict.findings[0]: missing {key}")


def test_a_finding_that_is_not_an_object_is_invalid():
    assert_invalid(reply(findings=["x"]), "verdict.findings[0]: not an object")


def test_findings_that_are_not_an_array_is_invalid():
    assert_invalid(reply(findings={}), "verdict.findings: not an array")


# --- enums and types -------------------------------------------------------------


@pytest.mark.parametrize("value", ["approved", "APPROVE", "", None, True])
def test_unknown_verdict_is_invalid(value):
    assert_invalid(reply(verdict=value), "verdict.verdict: not a known value")


@pytest.mark.parametrize("value", ["critical", "Low", "", None, 1])
def test_unknown_severity_is_invalid(value):
    assert_invalid(reply(findings=[finding(severity=value)]), "verdict.findings[0].severity: not a known value")


def test_summary_that_is_not_a_string_is_invalid():
    assert_invalid(reply(summary=3), "verdict.summary: not a string")


@pytest.mark.parametrize("key", ["title", "detail"])
def test_title_or_detail_that_is_not_a_string_is_invalid(key):
    assert_invalid(reply(findings=[finding(**{key: None})]), f"verdict.findings[0].{key}: not a string")


@pytest.mark.parametrize("value", ["", 3, None])
def test_empty_or_non_string_path_is_invalid(value):
    assert_invalid(reply(findings=[finding(path=value)]), "verdict.findings[0].path: not a non-empty string")


@pytest.mark.parametrize("value", [True, False, 0, -1, "3", 1.5, None])
def test_line_that_is_not_a_positive_integer_is_invalid(value):
    assert_invalid(reply(findings=[finding(line=value)]), "verdict.findings[0].line: not a positive integer")


def test_line_one_is_accepted():
    assert parse_reply(reply(findings=[finding(line=1)])).findings[0].line == 1


def test_an_integral_float_line_is_the_integer_as_in_javascript():
    result = parse_reply(reply(findings=[finding()]).replace('"path": "a.py"', '"path": "a.py", "line": 2.0'))
    assert result.findings[0].line == 2
    assert type(result.findings[0].line) is int


def test_an_omitted_line_stays_omitted():
    assert parse_reply(reply(findings=[finding()])).findings[0].line is None


# --- lengths in UTF-16 units ----------------------------------------------------


@pytest.mark.parametrize(
    "build, limit, where",
    [
        (lambda s: reply(summary=s), 600, "verdict.summary"),
        (lambda s: reply(findings=[finding(title=s)]), 120, "verdict.findings[0].title"),
        (lambda s: reply(findings=[finding(detail=s)]), 600, "verdict.findings[0].detail"),
    ],
)
def test_length_limits_count_utf16_units(build, limit, where):
    assert parse_reply(build("x" * limit)).valid is True
    assert_invalid(build("x" * (limit + 1)), f"{where}: longer than {limit}")
    # one character outside the BMP is two UTF-16 units: limit/2 of them fit, one more does not
    assert parse_reply(build("\U0001F600" * (limit // 2))).valid is True
    assert_invalid(build("\U0001F600" * (limit // 2) + "x"), f"{where}: longer than {limit}")


# --- normalisation ------------------------------------------------------------------


@pytest.mark.parametrize("severity", ["low", "medium", "high"])
def test_approve_with_a_finding_above_info_becomes_changes(severity):
    result = parse_reply(reply(verdict="approve", findings=[finding("info"), finding(severity)]))
    assert result.valid is True
    assert result.verdict == "changes"
    assert result.downgraded is True


def test_approve_with_only_info_stays_approve():
    result = parse_reply(reply(verdict="approve", findings=[finding("info"), finding("info")]))
    assert result.verdict == "approve"
    assert result.downgraded is False


def test_changes_is_never_turned_into_approve():
    result = parse_reply(reply(verdict="changes", findings=[]))
    assert result.verdict == "changes"
    assert result.downgraded is False


# --- errors carry no model text ---------------------------------------------------


@pytest.mark.parametrize(
    "text",
    [
        SECRET + reply(),
        reply(verdict=SECRET),
        reply(**{SECRET: 1}),
        reply(findings=[finding(severity=SECRET)]),
        reply(findings=[finding(**{SECRET: 1})]),
        reply(summary=SECRET * 100),
        reply(findings=[finding(line=SECRET)]),
        '{"verdict":"changes","summary":"s","findings":[],"' + SECRET + '":1,"' + SECRET + '":2}',
    ],
)
def test_errors_carry_no_model_text(text):
    result = parse_reply(text)
    assert result.valid is False
    assert SECRET not in result.error
    assert SECRET not in result.summary


# --- combining a round -----------------------------------------------------------


def valid_pass(verdict="changes", findings=()):
    return PassResult(valid=True, verdict=verdict, summary="s", findings=list(findings))


def made(fid, severity="medium"):
    return Finding(id=fid, severity=severity, path="a.py", title="t", detail="d")


def round_of(passes, pass2=False, n=1, unreviewable=None):
    return RoundInput(n=n, pass2=pass2, passes=passes, unreviewable=unreviewable)


def test_pass2_required_but_missing_is_unreviewed():
    assert round_verdict(round_of({"1": valid_pass("approve")}, pass2=True), []) == "unreviewed"


def test_pass1_missing_is_unreviewed():
    assert round_verdict(round_of({}), []) == "unreviewed"


def test_one_invalid_pass_is_unreviewed():
    invalid = PassResult(valid=False, error="output: duplicate key")
    rnd = round_of({"1": valid_pass("approve"), "2": invalid}, pass2=True)
    assert round_verdict(rnd, []) == "unreviewed"


def test_an_open_non_info_finding_is_changes():
    rnd = round_of({"1": valid_pass(findings=[made("R1-P1-1", "low")])})
    assert round_verdict(rnd, []) == "changes"


def test_an_open_finding_in_pass2_is_changes():
    rnd = round_of({"1": valid_pass("approve"), "2": valid_pass(findings=[made("R1-P2-1")])}, pass2=True)
    assert round_verdict(rnd, []) == "changes"


def test_only_info_findings_is_approve():
    rnd = round_of({"1": valid_pass("approve", [made("R1-P1-1", "info")])})
    assert round_verdict(rnd, []) == "approve"


def test_all_non_info_findings_rejected_or_carried_is_approve():
    rnd = round_of(
        {
            "1": valid_pass(findings=[made("R2-P1-1"), made("R2-P1-2", "info")]),
            "2": valid_pass(findings=[made("R2-P2-1", "high")]),
        },
        pass2=True,
        n=2,
    )
    rejections = [
        Rejection(id="R2-P1-1", reason="kept for consistency", round=2),
        Rejection(id="R2-P2-1", reason="kept for consistency", round=2, same_as="R1-P2-3"),  # carried
    ]
    assert round_verdict(rnd, rejections) == "approve"
    assert open_findings(rnd, rejections) == []


def test_a_rejection_without_a_reason_does_not_settle_a_finding():
    rnd = round_of({"1": valid_pass(findings=[made("R1-P1-1")])})
    assert round_verdict(rnd, [Rejection(id="R1-P1-1", reason="  \n", round=1)]) == "changes"


def test_a_rejection_of_another_finding_does_not_settle_this_one():
    rnd = round_of({"1": valid_pass(findings=[made("R1-P1-1"), made("R1-P1-2")])})
    rejections = [Rejection(id="R1-P1-1", reason="r", round=1)]
    assert round_verdict(rnd, rejections) == "changes"
    assert [f.id for f in open_findings(rnd, rejections)] == ["R1-P1-2"]


def test_an_unreviewable_round_stays_changes_until_its_limit_finding_is_rejected():
    rnd = round_of({"1": valid_pass("approve")}, n=3, unreviewable="lines")
    opened = open_findings(rnd, [])
    assert [(f.id, f.severity) for f in opened] == [("R3-LIMIT", "medium")]
    assert "lines" in opened[0].detail
    assert round_verdict(rnd, []) == "changes"
    assert round_verdict(rnd, [Rejection(id="R3-LIMIT", reason="", round=3)]) == "changes"
    assert round_verdict(rnd, [Rejection(id="R3-LIMIT", reason="generated file", round=3)]) == "approve"


@pytest.mark.parametrize("findings", [[], [made("R2-P1-1", "info")]], ids=["no findings", "only info"])
def test_a_changes_pass_without_a_finding_above_info_is_changes(findings):
    # decide.js: any `changes` pass means changes; the reviewer's verdict is never ignored
    rnd = round_of({"1": valid_pass("approve"), "2": valid_pass("changes", findings)}, pass2=True, n=2)
    opened = open_findings(rnd, [])
    assert [(f.id, f.severity, f.path) for f in opened] == [("R2-P2-VERDICT", "medium", "(change)")]
    assert "the reviewer returned changes without a finding above info" in opened[0].detail
    # solution.md C3: the finding carries the spec's text as its title
    assert opened[0].title == "The reviewer returned changes without a finding above info"
    assert round_verdict(rnd, []) == "changes"


def test_the_verdict_finding_is_settled_only_by_a_rejection_with_a_reason():
    rnd = round_of({"1": valid_pass("changes")}, n=2)
    assert round_verdict(rnd, [Rejection(id="R2-P1-VERDICT", reason=" \t\n", round=2)]) == "changes"
    assert round_verdict(rnd, [Rejection(id="R2-P1-VERDICT", reason="style only", round=2)]) == "approve"


def test_a_changes_pass_with_an_open_finding_needs_no_verdict_finding():
    rnd = round_of({"1": valid_pass("changes", [made("R1-P1-1", "low")])})
    assert [f.id for f in open_findings(rnd, [])] == ["R1-P1-1"]
    assert round_verdict(rnd, []) == "changes"


def test_a_valid_pass_without_a_known_verdict_is_unreviewed():
    rnd = round_of({"1": PassResult(valid=True, verdict=None, summary="s")})
    assert round_verdict(rnd, []) == "unreviewed"
    rnd = round_of({"1": PassResult.from_dict({"valid": True, "verdict": "approved", "findings": []})})
    assert round_verdict(rnd, []) == "unreviewed"


def test_a_finding_without_an_id_is_never_settled():
    rnd = round_of({"1": valid_pass(findings=[made(None, "low")])})
    rejections = [Rejection(id=None, reason="r", round=1)]  # a hand-edited state file
    assert len(open_findings(rnd, rejections)) == 1
    assert round_verdict(rnd, rejections) == "changes"


def test_a_downgraded_pass_reports_its_finding_as_open():
    parsed = parse_reply(reply(verdict="approve", findings=[finding("medium")]))
    parsed.findings[0].id = "R1-P1-1"
    assert round_verdict(round_of({"1": parsed}), []) == "changes"


# --- data classes round-trip through JSON (the state file, T1.4) ----------------------


def test_pass_result_round_trips_through_json():
    original = PassResult(
        valid=True, verdict="changes", summary="s", downgraded=True,
        findings=[made("R1-P1-1"), Finding(id="R1-P1-2", severity="info", path="b", title="t", detail="d", line=4)],
    )
    again = PassResult.from_dict(json.loads(json.dumps(original.to_dict())))
    assert again == original


def test_rejection_round_trips_through_json():
    original = Rejection(id="R2-P1-1", reason="r", round=2, same_as="R1-P1-1")
    assert Rejection.from_dict(json.loads(json.dumps(original.to_dict()))) == original
