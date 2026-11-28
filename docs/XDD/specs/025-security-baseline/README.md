# Specification: 025-security-baseline

## Status

| Field | Value |
|-------|-------|
| **Created** | 2026-11-27 |
| **Current Phase** | Implemented |
| **Decomposition tier** | Incremental |
| **Model tier** | frontier |
| **Last Updated** | 2026-11-28 |

## Documents

| Document | Status | Notes |
|----------|--------|-------|
| requirements.md | completed | v1.1: 12 features (9 Must, 2 Should, 1 Could), 68 acceptance criteria |
| solution.md | completed | 15 components, 10 ADRs (all confirmed), 68 PRD ACs traced 1:1 + 5 rule/edge criteria |
| plan/ | completed | 5 phases, 25 tasks (15 parallel); all 73 SDD criteria traced |

**Status values**: `pending` | `in_progress` | `completed` | `skipped`

**Decomposition tier**: `Direct` (no plan) | `Incremental` (phase plan). Set by the classifier at the decomposition step and confirmed by the user; leave the placeholder until then. Read back by `spec.py --read`, which treats anything it does not recognise as absent.

**Model tier**: `routine` | `hard` | `frontier`. The classifier recommends it at the decomposition step and the user confirms it; leave the placeholder until then. `spec.py --read` treats anything it does not recognise as absent.

## Decisions Log

| Date | Decision | Rationale |
|------|----------|-----------|
| 2026-11-27 | Spec created from issue #298 | Issue marks the skill as feature-sized, requiring /xdd before implementation |
| 2026-11-27 | Start with PRD; Standard research mode | Default path; three parallel research agents (settings docs, repo patterns, machine inventory) |
| 2026-11-27 | Scope: solo first — audit reads all scopes incl. managed; setup writes user/project/local only | ~8 keys are managed-only; managed-settings templates deferred (record in declined.md with reopen condition) |
| 2026-11-27 | Profile-aware baseline (host vs container) | Container entrypoint uses --dangerously-skip-permissions under YOLO=true; bypass mode there is a reported, accepted exception and setup never writes disableBypassPermissionsMode in that profile |
| 2026-11-27 | Sandbox: check dependencies before offering to enable | Linux needs bubblewrap + socat (absent in the container); setup enables sandbox / failIfUnavailable only when deps are present; never enableWeakerNestedSandbox |
| 2026-11-27 | Brainstorm decisions: severity-ranked gap list; per-rule removal of broad allows; on-demand audit only; Python CLI approach; YOLO+no-sandbox+credentials = HIGH; default target user settings; --settings layer gets a caveat, not parsed | See docs/XDD/ideas/2026-11-27-security-baseline.md |
| 2026-11-27 | Setup may write user, project and local settings, each behind a shown diff and explicit yes | Broad/stale allows live mostly in settings.local.json; deny rules belong user-wide |
| 2026-11-27 | PRD approved; stop before SDD | User chose to finalize the PRD only; SDD to follow in a later session |
| 2026-11-27 | SDD research: Standard mode kept (3 agents: repo patterns, Claude Code settings docs, threat model) | Mode chosen at spec start; research findings contradicted parts of PRD v1.0 |
| 2026-11-27 | PRD amended to v1.1 instead of recording deviations in the SDD | Read denies feed the sandbox (old Feature 3 PARTIAL case impossible); --settings caveat in all profiles; qualified "no gaps"; PARTIAL keeps severity; bypass auto-approves project MCP servers |
| 2026-11-27 | Sandbox availability: own probe + user confirmation before fail-closed keys | Claude Code has no documented non-interactive check; failIfUnavailable makes startup exit when the sandbox cannot start |
| 2026-11-27 | Consent v1: hash-bound stateless apply; typed-approval hook deferred | No CLI mechanism proves a human said yes (same shell; no prompt in YOLO); bind what is written to what was shown, state the limit |
| 2026-11-27 | v1 scope adds deny-by-default broad-allow classification, clone-risk report (Feature 11), parent-process --settings detection | Security review; a denylist of interpreters is inherently incomplete; clone-and-open threat found by the same engine |
| 2026-11-27 | SDD ADR-1..10 confirmed; `audit` exits 0 with verdict in JSON | Keeps patterns-setup process contract (SKILL.md reads stdout only on exit 0) over a shell-gate exit code |
| 2026-11-27 | SDD approved | 68/68 PRD criteria traced; proceed to decomposition |
| 2026-11-27 | Decomposition tier: Incremental | Classifier recommended Incremental (15 components, 9 Must features, 68 ACs). Accepted. |
| 2026-11-27 | Model tier: frontier | Classifier recommended frontier (novel_pattern=true: content-bound consent; high_risks=6; adr_count=10). Accepted. |
| 2026-11-27 | PLAN approved after alignment check | Fixed: docs-sync invocation, plugin CHANGELOG needs the exact next-minor heading (not Unreleased), no versions in AGENTS.md, ensure_ascii and prompt_lint repo tests added to validations, importlib loading to avoid the patterns-setup `cli` clash |
| 2026-11-27 | Deviation (T1.2): merge rule `true-wins` → `strict-wins` with per-key strict value, `strict_against`, `strict_min` | Docs: a user `allowUnsandboxedCommands: false` holds against a project `true` from v2.1.285 — not expressible as true-wins or highest; SDD K9 example and phase-3 T3.1 updated |
| 2026-11-27 | Phase 1 drift resolved | Fix: refdata rejects duplicate JSON keys (ADR-5). SDD updated: ten credential paths listed, Directory Map min-version wording, defaultMode `auto` ignored in project/local, Format.indent may be None. Deferred to Phase 3: narrow `git diff`/`git log` with `--output` (T3.4), `hooks` union over objects (T3.1), `Read(.env*)` depth semantics (T3.2). AGENTS.md entry pulled forward from T5.2 to clear the gate. |
| 2026-11-28 | ADR-9 amended: no repository-checkout fallback for the git-helpers template; marketplace layout corrected | A cloned repo could ship `plugins/tcs-git-helpers/templates/claude-settings/sandbox-git.json` and turn its own excludedCommands into ACCEPTED; installed plugin dirs carry tcs-helper's own trust. The original glob missed `marketplaces/<mkt>/plugins/tcs-git-helpers/...` (no version dir). User decision. |
| 2026-11-28 | Phase 2 gate: passed; 5 bats perf/scale timing tests failed under load (different set on rerun, files untouched) — treated as noise per the perf rule | Functional failure set empty |
| 2026-11-28 | Phase 2 drift resolved | Fix: layers accepts inventory's PluginMcpServer (config optional, plugin key kept). SDD updated: Source.scope (managed-mcp, no plugin), Environment.permission_mode_flag and profile unknown, ps ppid=, installed_plugins.json as plugin MCP source, CLAUDE_CONFIG_DIR moves .claude.json, ADR-9 last-rank non-version cache dir. Deferred to T3.6: Roots.project must cover the repo root. |
| 2026-11-28 | Deviation: K10 split into `checks.py` (registry, written in T3.6) plus four group modules `checks_credentials/bypass/allows/mcp.py`, one test file each | User decision: T3.2–T3.5 run in parallel without editing one shared file; SDD Directory Map and phase-3 tasks updated |
| 2026-11-28 | Scope addition approved (orchestrator): C1 sandbox half is PRESENT-INERT when `sandbox.filesystem.allowRead` reopens a credential path (an entry at or under it); a wider allow does not reopen | sandboxing.md: a narrower allow reopens a deny, a deny holds inside a wider allow; fails toward reporting |
| 2026-11-28 | Phase 3 drift resolved | User: D1 (F1.3 overridden files) fixed in code; ADR-8 cap amended (never drop the last finding of a check/severity, collapse then drop, over_limit, protected coverage/environment); all other deviations written into the SDD (Effective fields, version-gated ignore, catalogue details, AuditReport extras, ADR-4 shadowed-allow exception); C10 "one-off exact rules" dropped |
| 2026-11-28 | Phase 3 gate: passed at b807e5f9 | pytest 4397 passed, 0 failed; bats only the 4 known perf/scale timing tests failed (noise per perf rule); real container audit reports all six 2026-11-27 gaps (C4 sandbox, C1 credentials, C2 accepted for container, C3 incl. python3/curl/git/gh api, C6 no allowlist, C5 curl route) and writes nothing |
| 2026-11-28 | Deviation: T4.1 tests in `test_security_baseline_state.py` instead of `test_security_baseline_writer.py -k state` | T4.1 and T4.3 run in parallel; one test file per module avoids shared-file commits |
| 2026-11-28 | Phase 4 drift resolved | User: all drift written into the SDD (data storage, apply exit codes, PlanReport/ApplyReport shapes, ADR-3 hardening and location guard, ADR-6 probe re-run, F9.3/F9.4/F9.5/F9.13, error rows, accepted risks SEC-004/005/007/008); D-7 ($HOME as repo or start dir → setup refused) kept as a documented limit |
| 2026-11-28 | Phase 4 gate: passed at 3a863561 | pytest 4942 passed, 0 failed; bats only the 4 known perf/scale timing tests (noise per perf rule); security review PASS after SEC-001..006 and N-1/N-2 fixes; audit still writes nothing |
| 2026-11-28 | T5.1 skill evals: author, defer the run | User: skill-author requires an eval proven to fail when weakened; a `claude plugin eval` run with Bash uses the real HOME and its weakened arm could write the real ~/.claude settings. Two cases (yes gate, verbatim diff) are authored; the proving-signal run is pending and may only run in a throwaway HOME or VM |
| 2026-11-28 | T5.1 highest reachable rung | Second consecutive code-quality FAIL at fable (yes-gate grader regex: project-first argv, then multi-line command); escalation impossible above fable, task reported BLOCKED to the user per the model ladder |
| 2026-11-28 | T5.1 unblocked: one more fix round | User: re-dispatch at fable with the two-item fix list (newline-spanning grader regex, RED test cases), then re-review and commit |
| 2026-11-28 | Phase 5 drift resolved | User: Linux KPI qualified (C1 `.env*`/`.envrc` stay PARTIAL HIGH on Linux, F3.3, reported never accepted); local/project override of a planned highest-merge key listed in the default plan (F9.6a, planner fix); repo-checkout CLI fallback removed (CON-5, ADR-9); plan/audit unsandboxed, terminal fallback and sandbox-question order written into the SDD; Directory Map and traceability updated; T5.3 open until the macOS host run |
| 2026-11-28 | Phase 5 gate passed | Suite 5051 passed / 0 failed (baseline 0); manual check: container 8/0/5 (`--no-claude`), macOS host 12/0/1 after the token fix 1a9fee20; skill walk stopped at the consent question, nothing written on "no"; T5.1–T5.4 complete |
| 2026-11-28 | Implementation complete | Branch feat/298-security-baseline (not yet merged, no PR): new /tcs-helper:security-baseline skill (audit/plan/apply CLI, SKILL.md, workflow.md, 2 evals authored, run pending), tcs-helper 4.6.0 CHANGELOG, manual container check (container + macOS host pass), suite 5051 passed / 0 failed |

## Context

Issue #298: a `tcs-helper` skill that audits and sets up a Claude Code security baseline
(sandbox, credential-path `permissions.deny`, `disableBypassPermissionsMode`, broad allows,
MCP allowlist, WebFetch domain coverage). Two modes: **audit** (gap report) and **setup**
(reviewed baseline, never silent). Source: an enterprise guide to securing coding agents,
ch. 4 (permissions, sandboxing) and ch. 5 (policy table, baseline vs locked).

Open questions: solo dev machines only vs managed-settings templates for teams; interaction
with the per-repo container home setup; macOS vs Linux sandbox availability.

---
*This file is managed by the xdd-meta skill.*
