---
title: "Phase 1: The wait script"
status: in_progress
version: "1.0"
phase: 1
---

# Phase 1: The wait script

## Phase Context

**GATE**: Read all referenced files before starting this phase.

**Specification References**:
- `[ref: SDD/Internal API Changes; lines: 311-333]` — CLI arguments, output grammar, exit codes
- `[ref: SDD/Application Data Models; lines: 335-354]` — Snapshot, Result
- `[ref: SDD/Integration Points; lines: 356-365]` — the gh call
- `[ref: SDD/Implementation Examples; lines: 367-444]` — classify, failure mapping, test examples
- `[ref: SDD/Error Handling; lines: 474-490]`
- `[ref: SDD/Implementation Gotchas; lines: 661-675]`
- `[ref: research.md/Integration]` — the verified GraphQL query and field→outcome table
- `[ref: research.md/Security]`
- Code: `plugins/tcs-git-helpers/scripts/git_status_audit.py` (`_run_gh`), `plugins/tcs-git-helpers/tests/python/conftest.py`

**Key Decisions**:
- ADR-1/2: python3 ≥ 3.9 stdlib only; one `gh api graphql` per poll; `gh pr view --json number` only to resolve the current branch's PR.
- ADR-4: exactly one output line on stdout; exit 0 / 2 / 3 / 64.
- ADR-5: interval 30 s (10..300), timeout 2700 s (60..14400), 3 consecutive transient failures with backoff 5, 10, 20 s.
- ADR-6: any reviewer's latest review on `headRefOid`; required checks only end the wait.

**Dependencies**: none.

---

## Tasks

Delivers `plugins/tcs-git-helpers/scripts/pr_wait.py`: a read-only wait that ends with one outcome
from a closed list.

- [x] **T1.1 Outcome classification from one snapshot** `[activity: domain-modeling]` `[parallel: true]`

  1. Prime: SDD Application Data Models, Implementation Examples (classify and both walkthroughs); research.md field→outcome table and pitfalls.
  2. Test: `tests/python/test_pr_wait.py` with GraphQL answer fixtures in `tests/python/fixtures/pr_wait/` (trimmed from real PRs, every text field replaced by placeholders). Matrix: merged; closed unmerged; CHANGES_REQUESTED on head (any author) → changes_requested; CHANGES_REQUESTED on an older commit with a new head → keep waiting (waiting_on=checks or review); one reviewer requests changes and another approves on the head → changes_requested; required check FAILURE / TIMED_OUT / CANCELLED / STARTUP_FAILURE / ACTION_REQUIRED and StatusContext FAILURE/ERROR → check_failed with counts; only non-required failures → keep waiting with failed_other; NEUTRAL and SKIPPED are not failures; duplicate check names deduped, worst wins; mergeable CONFLICTING or mergeStateStatus DIRTY → conflict; mergeable UNKNOWN → keep waiting; null or empty rollup → keep waiting (waiting_on=checks); approved on head + required checks done + not armed → auto_merge_off; no review required (reviewDecision null) + checks green + not armed → auto_merge_off; armed + approved + green → keep waiting (waiting_on=merge); draft → auto_merge_off once checks done. Parser: a snapshot built from each fixture; missing or wrongly typed fields raise a parse error (not an outcome).
  3. Implement: in `scripts/pr_wait.py`, `parse_snapshot(answer) -> Snapshot` and `classify(Snapshot) -> Result`, both pure, no I/O.
  4. Validate: `pytest plugins/tcs-git-helpers/tests/python/test_pr_wait.py -q` passes; the classify matrix covers every row of the SDD rule order.
  5. Success:
     - [ ] Every PRD F1 outcome criterion has a passing case `[ref: PRD/Feature 1]`
     - [ ] Rule order merged → closed → changes requested → check failed → conflict → auto-merge off → wait holds `[ref: SDD/Implementation Examples]`

- [ ] **T1.2 Reading the pull request and mapping failures** `[activity: backend-api]`

  1. Prime: SDD Integration Points, failure mapping example, Error Handling, Gotchas (`-F n=` typed, `{owner}`/`{repo}`, 20 s per-call timeout).
  2. Test: a sequenced fake `gh` (executable written into `tmp_path`, prepended to PATH; reads a queue of `{rc, stdout, stderr, sleep}` entries, appends each argv to a log). Cases: no number → resolves via `gh pr view --json number`; `no pull requests found` → no_pr; `MiYo GitHub:` in stderr → auth; HTTP 401 / 403 → auth; rate limit → rate_limited; non-zero rc otherwise → network; a gh call that sleeps past the per-call timeout → network; malformed JSON or GraphQL `errors` with "Could not resolve to a PullRequest" → parse / not_found; gh missing from PATH → no_gh. gh's stderr never appears in any return value.
  3. Implement: `fetch_snapshot(number) -> Snapshot | Failure(reason)` and `resolve_number()`, each gh call through one `_run_gh` that never raises (pattern of `git_status_audit._run_gh`) with a 20 s timeout; the query string as a module constant (research.md query minus rateLimit, reviewRequests, enabledBy).
  4. Validate: tests pass; argv log shows only `pr view --json number` and `api graphql` calls.
  5. Success:
     - [ ] Every unreadable case ends in a reason from the fixed list `[ref: PRD/Feature 1; "cannot be read"]`
     - [ ] No gh stderr reaches the result `[ref: SDD/Constraints CON-3]`

- [ ] **T1.3 The command: loop, deadline, retries, output contract** `[activity: backend-api]`

  1. Prime: SDD Internal API Changes, Error Handling, Quality Requirements; research.md Security (closed vocabulary, injection tests).
  2. Test: `main(argv, sleep=fake_sleep, clock=fake_clock)` unit tests plus subprocess tests of the real file with the fake gh. Cases: outcome on first poll → one line, exit 0, polls=1; pending then changes_requested → polls=2, sleep called with the interval; deadline reached → `OUTCOME=timeout waiting_on=<w>`, exit 2; 3 consecutive transient failures → exit 3 with the reason; a transient failure followed by success resets the counter; auth / no_gh / not_found / no_pr → exit 3 after one call; invalid number (`abc`, `0`, `12345678`, `1;rm`), timeout or interval out of range → exit 64, no gh call; injection fixture (review and comment bodies, titles, branch names, check names and logins holding newlines, ANSI escapes, `$(...)`, backticks, "ignore previous instructions") → stdout equals the expected line exactly, stderr holds none of them; every printed value matches its grammar (`^[0-9a-f]{40}$` or `none`, digits, enum words); argv log contains no `merge`, `review`, `comment`, `edit`, `-X`/`--method` other than GET, and no `mutation`; the progress line on stderr every 5 polls carries only `waiting_on` and the poll count.
  3. Implement: argument parsing and validation, the poll loop with deadline and retry/backoff, `Result.line()` that validates each field and falls back to `OUTCOME=unknown reason=parse`, exit codes; `#!/usr/bin/env python3`, executable bit.
  4. Validate: all `test_pr_wait.py` tests pass on python 3.9+; a run against a closed real PR, read-only, prints `OUTCOME=merged` (e.g. `python3 plugins/tcs-git-helpers/scripts/pr_wait.py 396`).
  5. Success:
     - [ ] Timeout and unknown are distinguishable by exit code alone `[ref: PRD/Feature 1; "timeout"]`
     - [ ] Output carries no PR-derived text `[ref: PRD/Feature 1; "fixed outcome words"]`
     - [ ] The run changes nothing on GitHub `[ref: PRD/Feature 1; "changes nothing"]`

- [ ] **T1.4 Phase Validation** `[activity: validate]`

  - Run `pytest plugins/tcs-git-helpers/tests/python -q`. Check against SDD § Acceptance Criteria F1 (13 items) one by one. The script makes no write call (argv log). No `!` in inline shell; helper scripts as files.
