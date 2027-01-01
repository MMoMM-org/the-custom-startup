# Specification: 033-pre-pr-review

## Status

| Field | Value |
|-------|-------|
| **Created** | 2027-01-01 |
| **Current Phase** | PLAN |
| **Decomposition tier** | Incremental |
| **Model tier** | hard |
| **Last Updated** | 2027-01-01 |

## Documents

| Document | Status | Notes |
|----------|--------|-------|
| requirements.md | completed | approved 2027-01-01 |
| solution.md | completed | approved 2027-01-01 |
| plan/ | pending | |

**Status values**: `pending` | `in_progress` | `completed` | `skipped`

**Decomposition tier**: `Direct` (no plan) | `Incremental` (phase plan). Set by the classifier at the decomposition step and confirmed by the user; leave the placeholder until then. Read back by `spec.py --read`, which treats anything it does not recognise as absent.

**Model tier**: `routine` | `hard` | `frontier`. The classifier recommends it at the decomposition step and the user confirms it; leave the placeholder until then. `spec.py --read` treats anything it does not recognise as absent.

## Decisions Log

| Date | Decision | Rationale |
|------|----------|-----------|
| 2027-01-01 | Spec created for #397 | Changes several skills (implement-incremental, implement-direct, finish-branch, xdd-sdd) plus a new review building block; the issue asks to start with /xdd |
| 2027-01-01 | Start with PRD; Standard research mode | User choice (recommended); research in research.md |
| 2027-01-01 | New agent, not a mode of /review | A pre-PR reviewer agent in tcs-workflow plus a reference file, using the PR reviewer's questions and approve/changes format (info/low/medium/high); /review unchanged. User choice (recommended) |
| 2027-01-01 | implement-direct runs both passes | Pass 1 always, pass 2 by path rule, once over the finished diff — one dispatch per round, not the per-task chain Direct forbids. User choice (recommended) |
| 2027-01-01 | Model opus, round limit 3 | The PR reviewer runs the default model (Opus); after 3 rounds with open findings the loop stops and asks. User choice (recommended) |
| 2027-01-01 | Path list: plugin default plus startup.toml | Default = reviewer executablePaths plus *.py, hooks, workflows, skill/agent/command Markdown (#394 was Markdown-only and its finding adversarial); repos add/remove globs under [tcs]. User choice (recommended) |
| 2027-01-01 | YOLO with open findings: open the PR | Open findings listed as open in the description, logged to yolo-review.md, never called approved. User choice (recommended) |
| 2027-01-01 | finish-branch dispatches the reviewer when tcs-workflow is installed | Otherwise it says the review was skipped and the PR goes ahead; tcs-helper keeps working alone. User choice (recommended) |
| 2027-01-01 | Review only on "Commit + PR", after Finalize | "Commit only" and "Skip" run no review; shipping notes carry no PR number, as today. User choice (recommended) |
| 2027-01-01 | PRD approved | 7 features, 36 acceptance criteria |
| 2027-01-01 | ADR-1..3: skill + agent + script; one agent, two parallel dispatches; verdict by script | User choice (recommended) |
| 2027-01-01 | ADR-4..7: script from plugin cache only; state in git-dir/tcs-pre-pr-review; script proposes, session confirms rejections; PR reviewer's glob dialect, tomllib keys pre_pr_review_paths_add/_remove | User choice (recommended); ADR-4 because the script ships on the branch under review |
| 2027-01-01 | SDD drafted | 7 components, 10 ADRs; implement-incremental has 341 bytes of body left, so its change is one line |
| 2027-01-01 | SDD approved | 7 components, 10 ADRs, 24 EARS criteria |
| 2027-01-01 | Decomposition tier: Incremental | Classifier recommended Incremental (feature_count=6, component_count>=3 new: skill, agent, script, evals, tests; ac_count=36). Accepted. |
| 2027-01-01 | Model tier: hard | Classifier recommended hard (high_risks=3, adr_count=10, novel_pattern=false). Accepted. |

## Context

Issue: https://github.com/MMoMM-org/the-custom-startup/issues/397 — review the whole change before a pull request is opened (fresh context, pass 1 always, adversarial pass 2 for executable paths decided by a path rule), fix and repeat with a round limit. Evidence: 4 of the last 18 reviewed PRs got "Changes requested" (#392 four rounds, #375, #378, #394).

Open questions from the issue: new agent or a mode of `review`; cost in `implement-direct`; model and round limit; where the executable path list lives; YOLO behaviour with open findings.

---
*This file is managed by the xdd-meta skill.*
