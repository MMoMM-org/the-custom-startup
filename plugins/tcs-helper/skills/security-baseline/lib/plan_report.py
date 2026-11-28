"""The PlanReport of the security-baseline skill's `plan` verb (spec 025, K2).

Shapes the report the planner's `Plan` is shown as: what is shown whole, what
may be shortened, and the cut that keeps the report inside
`render.REPORT_LIMIT_BYTES` without ever cutting what `apply` would write.

**Shown whole:** the value of a selected change and every added or removed
diff line. Only the value of a change that is not selected may be shortened
(`value_shortened`).

**The cut:** a report over the size limit is cut in this order, each cut
named in `truncated`: `not_proposed` entries, changes that are not selected,
unchanged diff lines (the diff then ends in a line saying how many are not
shown). A selected change, its value and an added or removed line are never
cut.

**The unapprovable form:** when the report still does not fit, it carries
`approvable: false` and a fixed `message`, no `plan_id`, `plan_short`,
`expires_at` or `consent_note`, and per file only the count and the ids of
the selected changes. The CLI writes no plan record for it, so there is
nothing `apply` could be given. Every other report carries `approvable:
true`.
"""

from __future__ import annotations

import json

import render

DIFF_SHORTENED = (
    "diff shortened: %d unchanged lines are not shown; every added and removed line is shown"
)
PLAN_NOT_APPROVABLE = (
    "This plan cannot be approved: it does not fit the report without leaving out selected "
    "changes. Narrow the selection (for example with --deselect) and plan again."
)


def build(
    plan, expires_at, *, schema_version, tool_version, profile, profile_source, show_path,
) -> dict:
    """The PlanReport for PLAN. SHOW_PATH labels a settings file path."""
    doc = {
        "schema_version": schema_version,
        "tool_version": tool_version,
        "untrusted_notice": render.UNTRUSTED_NOTICE,
        "plan_id": plan.plan_id,
        "plan_short": plan.plan_short,
        "expires_at": expires_at,
        "environment": {
            "profile": profile,
            "profile_source": profile_source,
        },
        "consent_note": plan.consent_note,
        "self_allow_warning": plan.self_allow_warning,
        "approvable": True,
        "targets": [
            {
                "scope": target.scope,
                "path": show_path(target.path),
                "pre_sha256": target.pre_sha256,
                "post_sha256": target.post_sha256,
                "writable": target.writable,
                "refuse_reason": target.refuse_reason,
                "changes": [
                    {
                        "id": change.id,
                        "kind": change.kind,
                        "pointer": change.pointer,
                        "check": change.check,
                        "from_finding": change.from_finding,
                        "default_selected": change.default_selected,
                        "selected": change.selected,
                        "flags": list(change.flags),
                        **shown_value(change),
                    }
                    for change in target.changes
                ],
                "evidence": {
                    "real_path": render.render_untrusted(target.real_path),
                    "diff": target.diff,
                },
            }
            for target in plan.targets
        ],
        "not_proposed": [dict(entry) for entry in plan.not_proposed],
        "requires_unsandboxed_apply": True,
    }
    # One byte is left for the final newline `_emit` adds.
    limit = render.REPORT_LIMIT_BYTES - 1
    if any(c["selected"] and c["value_shortened"] for t in doc["targets"] for c in t["changes"]):
        doc = _unapprovable_plan(doc, limit)
    else:
        doc = capped_plan(doc, limit)
    misplaced = render.untrusted_outside_evidence(doc)
    if misplaced:
        raise RuntimeError("file content outside evidence at: " + ", ".join(misplaced))
    return doc


def shown_value(change) -> dict:
    """The value of CHANGE as the report shows it. The value of a selected
    change is what `apply` writes, so it is shown whole; any other value is
    shortened like file content, and `value_shortened` says when it was.

    Planned values are strings and booleans. A value `render` has to
    reshape (a long list, a huge number) counts as shortened even when
    selected; the plan is then not approvable."""
    value = change.value
    if isinstance(value, str):
        whole = render.escape_untrusted(value)
        shown = whole if change.selected else render.render_untrusted(value)
    else:
        whole = value
        shown = render.render_untrusted(value)
    return {
        "value_shortened": type(shown) is not type(whole) or shown != whole,
        "evidence": {"value": shown},
    }


def _report_size(doc) -> int:
    return len(json.dumps(doc, ensure_ascii=True))


def capped_plan(doc, limit) -> dict:
    """DOC, cut if needed to LIMIT bytes of compact JSON, with every cut
    named in `truncated`, in the order the module docstring gives. Targets,
    their hashes, selected changes with their values, and every diff line
    but an unchanged one are never cut; a report that then still does not
    fit comes back as `_unapprovable_plan`."""
    if _report_size(doc) <= limit:
        return doc

    def is_context(index, line):
        return index > 0 and line.startswith(" ")  # line 0 is the header

    diffs = {t["scope"]: t["evidence"]["diff"].split("\n") for t in doc["targets"]}
    keep = {
        "not_proposed": len(doc["not_proposed"]),
        "unselected": max(
            [sum(1 for c in t["changes"] if not c["selected"]) for t in doc["targets"]], default=0,
        ),
        "context": max(
            [sum(1 for i, line in enumerate(lines) if is_context(i, line))
             for lines in diffs.values()],
            default=0,
        ),
    }

    def shaped(keep):
        marker = {
            "limit_bytes": limit,
            "not_proposed_dropped": len(doc["not_proposed"]) - keep["not_proposed"],
            "changes_hidden": {},
            "diffs_shortened": {},
        }
        targets = []
        for target in doc["targets"]:
            room = keep["unselected"]
            changes = []
            for change in target["changes"]:
                if not change["selected"]:
                    if room <= 0:
                        continue
                    room -= 1
                changes.append(change)
            if len(changes) < len(target["changes"]):
                marker["changes_hidden"][target["scope"]] = len(target["changes"]) - len(changes)
            diff = target["evidence"]["diff"]
            lines = diffs[target["scope"]]
            room = keep["context"]
            shown = []
            for index, line in enumerate(lines):
                if is_context(index, line):
                    if room <= 0:
                        continue
                    room -= 1
                shown.append(line)
            if len(shown) < len(lines):
                marker["diffs_shortened"][target["scope"]] = {
                    "shown_lines": len(shown), "total_lines": len(lines),
                }
                shown.append(DIFF_SHORTENED % (len(lines) - len(shown)))
                diff = render.Untrusted("\n".join(shown))
            targets.append({
                **target, "changes": changes, "evidence": {**target["evidence"], "diff": diff},
            })
        return {
            **doc,
            "targets": targets,
            "not_proposed": doc["not_proposed"][:keep["not_proposed"]],
            "truncated": marker,
        }

    for name in ("not_proposed", "unselected", "context"):
        if _report_size(shaped(keep)) <= limit:
            break
        keep[name] = _most_that_fits(
            keep[name], lambda value: _report_size(shaped({**keep, name: value})) <= limit,
        )
    out = shaped(keep)
    if _report_size(out) > limit:
        return _unapprovable_plan(doc, limit)
    return out


def _most_that_fits(most, fits) -> int:
    """The largest count up to MOST that FITS; 0 when none does."""
    low, high = 0, most
    while low < high:
        middle = (low + high + 1) // 2
        if fits(middle):
            low = middle
        else:
            high = middle - 1
    return low


def _unapprovable_plan(doc, limit) -> dict:
    """The report for a plan that cannot be shown whole: no plan id, no
    consent note, no diff and no value; per file the count and the ids of
    the selected changes, so the selection can be narrowed. When even the
    ids do not fit, each file names as many as do and `truncated` counts
    the rest."""
    selected = {
        target["scope"]: [c["id"] for c in target["changes"] if c["selected"]]
        for target in doc["targets"]
    }

    def shaped(keep):
        marker = {
            "limit_bytes": limit,
            "not_proposed_dropped": len(doc["not_proposed"]),
            "selected_ids_hidden": {
                scope: len(ids) - keep for scope, ids in selected.items() if len(ids) > keep
            },
        }
        return {
            **doc,
            "plan_id": None,
            "plan_short": None,
            "expires_at": None,
            "consent_note": None,
            "approvable": False,
            "message": PLAN_NOT_APPROVABLE,
            "targets": [
                {
                    "scope": target["scope"],
                    "path": target["path"],
                    "writable": target["writable"],
                    "refuse_reason": target["refuse_reason"],
                    "selected_count": len(selected[target["scope"]]),
                    "selected_ids": selected[target["scope"]][:keep],
                }
                for target in doc["targets"]
            ],
            "not_proposed": [],
            "truncated": marker,
        }

    most = max(map(len, selected.values()), default=0)
    out = shaped(most)
    if _report_size(out) > limit:
        out = shaped(_most_that_fits(most, lambda keep: _report_size(shaped(keep)) <= limit))
    if _report_size(out) > limit:
        out["truncated"]["over_limit"] = True
    return out
