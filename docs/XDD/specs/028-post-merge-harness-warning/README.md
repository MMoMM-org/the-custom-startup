# Specification: 028-post-merge-harness-warning

## Status

| Field | Value |
|-------|-------|
| **Created** | 2026-12-16 |
| **Current Phase** | Implemented |
| **Decomposition tier** | Incremental |
| **Model tier** | hard |
| **Last Updated** | 2026-12-24 |

## Documents

| Document | Status | Notes |
|----------|--------|-------|
| requirements.md | completed | 9 features, 51 acceptance criteria (F9 amended 2026-12-23) |
| solution.md | completed | 15 ADRs confirmed (ADR-9 superseded), 44 EARS criteria |
| plan/ | in_progress | 4 phases, 21 tasks (phase 4 = F9, pending) |

**Status values**: `pending` | `in_progress` | `completed` | `skipped`

**Decomposition tier**: `Direct` (no plan) | `Incremental` (phase plan). Set by the classifier at the decomposition step and confirmed by the user; leave the placeholder until then. Read back by `spec.py --read`, which treats anything it does not recognise as absent.

**Model tier**: `routine` | `hard` | `frontier`. The classifier recommends it at the decomposition step and the user confirms it; leave the placeholder until then. `spec.py --read` treats anything it does not recognise as absent.

## Decisions Log

| Date | Decision | Rationale |
|------|----------|-----------|
| 2026-12-16 | Spec created for #343 | AI-Hulud plants SessionStart hooks via disguised commits; a content-based warning after `git pull` is the repo-side layer (blocking launcher check is MMoMM-org/miyo-kouzou#59) |
| 2026-12-16 | Start with PRD; research mode Agent Team (3 researchers: technical, security, requirements) | User choice |
| 2026-12-16 | Coverage: post-merge (incl. squash via index) + post-checkout (rebase pulls with local commits, switch to fetched branch); `reset --hard`, submodules, clone documented as gaps | Security research: post-merge does not fire on rebase pulls with local commits; user chose recommended option |
| 2026-12-16 | Tamper handling: `.githooks/**` changes always reported first as critical + hook self-check against install-time hash in `.git/config`; residual risk documented, blocking stays with miyo-kouzou#59 | Verified: git runs the hook file from the updated working tree, so a pull can replace the checker; moving hooks out of the tree would reopen spec 011 architecture |
| 2026-12-16 | Watched paths: agent harness files at any depth, case-insensitive, plus symlinks into them, files referenced by commands, `.githooks/**`; `package.json` scripts and `.envrc` out of scope | User chose recommended option; keeps scope to agent harness |
| 2026-12-16 | Config read from pre-pull tree (`ORIG_HEAD`), changes to the config itself always reported; exclusions can never silence the critical tier; `TCS_HARNESS_CHECK=off` as explicit off switch | A pull can edit tracked config together with the attack |
| 2026-12-16 | PRD approved, continue to SDD | User approved the PRD draft without changes; brainstorm step skipped because research plus four decisions covered it |
| 2026-12-16 | SDD ADR-1..10 confirmed; F9 (audit trail) deferred to a separate issue; worktree tamper notice accepted; config shape A | User confirmed all recommended options after two follow-up research rounds (git mechanics, integration) |
| 2026-12-16 | PRD AC-3.4 amended: invalid JSON needs no notice; SDD approved | Reference detection is textual (ADR-5) and cannot fail on invalid JSON; user chose to amend the PRD |
| 2026-12-16 | Decomposition tier: Incremental | Classifier recommended Incremental (feature_count=7 Must-Have, component_count=2 new units: post-checkout, lib-harness.sh; 43 ACs; no parallel markers). Accepted. |
| 2026-12-16 | Model tier: hard (override) | Classifier recommended frontier (novel_pattern=true, high_risks=2, adr_count=10). User chose hard (no reason given; assistant noted the difficulty is bash 3.2 and security detail rather than novel logic). |
| 2026-12-16 | Superseded wording above: the integrity reference is a manifest file under the git common dir (ADR-6, not `.git/config`); the off switch is `TCS_ENABLE_HARNESS_CHECK=0` (ADR-7, not `TCS_HARNESS_CHECK=off`); ranges follow ADR-2 (validated ORIG_HEAD / `HEAD@{1}` / index / merge-base, not only `ORIG_HEAD..HEAD`) | Clarifies history rows; validation finding |
| 2026-12-16 | Plan written: 3 phases, 14 tasks; F9 deferred to #345 | Incremental tier |
| 2026-12-16 | Spec validation (3 validators): 4 FAIL, 19 WARN resolved in PRD/SDD/plan; ambiguity 0.8 % | Paths and shellcheck-in-CI claim corrected; reference matching normalised with defined Set C incl. `.claude/hooks/**`; unknown `.githooks/` executables flagged; paths single-quoted; deleted marker; detached HEAD reported; no-op pull silent; shallow/partial/submodule handling; gaps list extended; `_guard_jq` change dropped (YAGNI) |
| 2026-12-16 | PRD AC-4.3 and AC-4.6 amended: critical list capped at 50 with total (`.githooks/` and settings always in full); `all changes` range command when a list is cut or a name escaped; detached HEAD reported | User chose the recommended options after validation |
| 2026-12-16 | Implementation deviations (Phase 1, T1.1–T1.4) | Records carry a 6th `flags` field; symlinks/gitlinks replacing a whole harness directory are critical (review finding); sanitiser fast path uses an explicit printable list (locale-independent); collector emits `U` (unmerged) records and warns on unknown statuses (fail closed); unreadable symlink target → sentinel `/` (critical); config read with `git cat-file blob` instead of `git show` (no textconv); config blobs capped at 64 KiB and lines at 320 chars (hostile-file hang found in review); mirror `scripts/lib/config_parser.sh` kept identical to the template |
| 2026-12-16 | Follow-up issue #346 | Pre-existing O(n²) trim in the shared config parser (affects pre-commit/commit-msg); the harness loader guards itself by pre-filtering long lines |
| 2026-12-16 | ADR-5 amended: up to 4 removal passes instead of one grep pass; Set C caps 1 MiB/8 MiB/1000; case-insensitive reference matching; size flag `size(<KiB>)` rendered by T1.6; T1.6 drops an `instructions` record when the same path is emitted as critical/ref | T1.5 implementer showed single-pass `grep -o` hides overlapped needles (evasion); user confirmed the multi-pass option |
| 2026-12-16 | Warning layout amended (T1.6): header first, trailing lines after the list; undo per operation (`git checkout <prev>` after a switch instead of `reset --hard <merge-base>`, which would discard the new branch's commits); header wording per operation | T1.6 implementer found the SDD's undo unsafe for post-checkout ranges and the header position ambiguous |
| 2026-12-16 | Phase 1 drift check: SDD updated to match approved implementation (API incl. HARNESS_OP/HARNESS_PREV, render arguments and id validation, check SKIP mode; `U` status, `size` flag; `cat-file` instead of `git show`; multi-pass wording; 50-cap counting; rm instead of trap; quoted test examples); ADR-6 format of reference diagnostics acknowledged, aligned in Phase 2 | User chose: code fix for inspect copy-paste and diagnostic ordering (AC-4.3, AC-5.1), spec update for the rest |
| 2026-12-16 | Phase 1 suite gate: 8 timing tests red under load; the same timing tests fail at the baseline commit d4e3681a under the same conditions → load noise, not a regression (perf tests never gate) | Quiet re-run approved by the user |
| 2026-12-16 | T2.2/T2.3 deviations accepted: post-merge without git's argument skips gate and harness check, post-checkout without arguments does nothing (git always passes `$1`; keeps the 14 legacy tests unchanged); each stage sources its own libs inside its subshell (lib-bundle.sh only in the stale-branch stage); unknown-executable line worded `executable file not installed by setup: .githooks/<name>`; gate adds one notice for unreadable manifest lines and rejects names starting with `-` | Spec-compliance review: all within ADR-1/ADR-6; code-quality review asked for coverage, unreadable-line notice approved by the orchestrator as a hardening nit |
| 2026-12-16 | Phase 2 drift check: 8 LOW findings, no contradiction; SDD updated (ADR-1 per-stage lib sourcing, manifest line grammar, unreadable-line and lib-missing notices, exact message texts, no-argument runs, missing manifest file counts as tamper, dotfiles not scanned). Suite gate: only the baseline pre_push failure and 5 timing tests (load noise); real-pull E2E in a scratch repo confirmed warning, tamper notice and checkout warning | User chose: update spec |
| 2026-12-17 | T3.2: full gap list (ADR-10 plus new gap: references inside a symlinked hook's target are not resolved, found by T3.1) lives only in `references/harness-check.md`; README and CHANGELOG carry a summary and a link | Code-quality review: three copies of the list would drift (DRY); the reference is linked from README |
| 2026-12-17 | T3.3 history replay (189 first-parent commits of main, 3 months): critical fired on 6 commits, all hook-bundle refreshes changing `.githooks/` (intended: a hook update should be reviewed); instruction tier fired on 13 commits with exactly one line each (mostly AGENTS.md). KPI 'critical on 0 commits' read as 'no false critical outside hook updates' | Owner informed; the 6 firings are the designed behaviour |
| 2026-12-17 | T3.3 timing (owner approved, measured in the container, load ~1.0-1.5): post-merge median over 11 runs, 5-commit range without harness changes: old 6-9 ms (early return), new 207-274 ms → added 201-265 ms vs the <200 ms p50 target; harness_check alone 110-200 ms, gate hashing ~5 ms. Not a gate (CON-6) | Reported to the owner; host measurement pending |
| 2026-12-17 | T3.3 suite gate: one new failure (git-setup SKILL.md body 17143 > 17000 bytes) fixed in a68b3b12; remaining failures are the baseline pre_push test and timing tests. AC→test matrix complete except AC-7.5 (macOS CI run) and deferred F9 (#345). shellcheck not in CI: step proposed to the owner (workflows permission) | Phase 3 drift: docs verified against code by the T3.2 spec reviews; no SDD change in phase 3 |
| 2026-12-17 | Implementation complete | PR #347 (branch docs/spec-post-merge-harness-warning); tcs-git-helpers 2.7.0, bundle h14; lib-harness.sh, post-checkout, integrity gate + hooks manifest, attack corpus suite, references/harness-check.md |
| 2026-12-17 | AC-7.5 verified on the owner's Mac (bash 3.2): GitHub assigned no macOS runner twice, so the owner ran bats locally; 3 macOS-only failures fixed in 62c0ec57 (host git ignore leak in fixtures, NUL truncation by bash 3.2 `read` in lib-harness config reading, /var vs /private/var in a test helper) and 3 pre-existing pre-commit fixture failures (same ignore leak) in fe5e6a22; final run green except 2 timing tests | Owner ran the suite and confirmed |
| 2026-12-23 | Spec reopened for F9 (#345); research mode Agent Team (approximated: two parallel researchers, technical and security; no team tool in this session) | User choice; ADR-9 had deferred F9 to #345 |
| 2026-12-23 | F9 decisions: record critical warnings **and** tamper notices with the integrity status; log is advisory (a missing record proves nothing); max 20 paths (`.githooks/` and settings first) + total; host vs container logs accepted and documented; `--overrides` reader gaps (non-UTF-8 crash, ANSI passthrough, rotated files ignored, "7 days" not implemented) to a separate issue | User chose all recommended options after both research reports |
| 2026-12-23 | PRD F9 amended: 1 → 10 acceptance criteria; new journey "Owner reviews warnings that scrolled past"; 3 risks, 1 assumption, 4 decided questions | Brainstorm skipped: research plus four decisions covered it |
| 2026-12-23 | SDD amended for F9: ADR-9 superseded by ADR-11 (own lib-audit.sh + silent audit stage, path hand-off via TCS_AUDIT_TMP), ADR-12 (gate result in variables), ADR-13 (JSONL, sanitise then escape, 20 paths, 3,500-byte line cap), ADR-14 (rotation as audit_log.sh + mkdir lock), ADR-15 (robust Python reader, untrusted display); 10 EARS criteria AC-9.1–9.10; traced example; bundle h17 | User confirmed all four recommended options; no extra research round (PRD research covered the mechanics) |
| 2026-12-23 | Decomposition tier: Incremental; model tier: hard (F9 extension) | Classifier recommended Incremental (feature_count=1, component_count=1 new unit: lib-audit.sh; the reader is a new mode of an existing script; ac_count=10; no parallel markers → rule 3) and hard (novel_pattern=false, high_risks=1, adr_count=5 → rule 3). Both accepted. |
| 2026-12-23 | Plan phase 4 written: 7 tasks (T4.1–T4.7), T4.1/4.2/4.3/4.5 parallel; Current Phase back to Ready until phase 4 ships | Phases 1–3 untouched |
| 2026-12-23 | Spec validation (3 validators: consistency, alignment, coverage): 4 FAIL, ~20 WARN resolved in PRD/SDD/plan; ambiguity ~5 % | Reader sanitises its toplevel like the hook before comparing (non-ASCII/long repo paths); tamper list capped at 10 (names ≤ 64) + tamper_total; tamper-only repeats deduplicated against the last log line; audit stage fast path (no subshell when nothing to record), no ms target; gate variables initialised first, tamper wins over unavailable; TCS_AUDIT_TMP and _audit_stage inside the `$# -gt 0` block; harness_audit_paths reuses _harness_merge; ts validated, stable sort; --limit ≥ 1; post-checkout bats sandboxed; fixture/manifest lists, parity test and six SKILL.md places added to the plan; bash 3.2 run as T4.7 gate; CON-2/ADR-1 exceptions; counts corrected (51 ACs, 44 EARS) | User chose the recommended options for tamper cap, dedup and fast path |
| 2026-12-23 | T4.7 tdd-guardian BLOCK accepted as exception | Attack-corpus real-pull scenario (lib swap + hostile path) and `_audit_stage` sync test cover already-built behaviour and cannot be red first; owner allowed post-hoc acceptance tests, each proven able to fail by a mutation in an isolated copy |
| 2026-12-23 | Phase 4 implementation deviations (T4.3, T4.5) | Escaping in lib-audit.sh by prefix/suffix removal instead of `${v//…/$var}` (unquoted replacement variable loses a backslash under bash 5.2); line cap also drops tamper entries and skips a line that still does not fit; test-only TCS_AUDIT_NOW; reader lists the later-appended record first on equal ts and caps displayed entries at 20 paths / 10 tamper; SDD and plan updated |
| 2026-12-23 | Phase 4 drift check: no HIGH drift; 6 LOW wording gaps closed in the SDD (six SKILL.md places, test files in the Directory Map, reason cap 64, dedup after the line cap and against records with paths, only an empty stale lock is removed, --harness exit 1 outside a repo and shared --limit validation); CHANGELOG 2.7.6 vs plugin.json 2.7.5 acknowledged (auto-bump after merge). Suite gate on 2f9a8a91: failing set equals the baseline (test_degraded_mode_when_gh_missing); pytest 5623 passed, bats 2138. Branch rebased onto origin/main for the 2.7.5 auto-bump. bash 3.2 run of the new suites pending (macOS) | User chose: update spec; commit only, no PR yet |
| 2026-12-24 | T4.7 bash 3.2 gate passed | The macOS run of #364 itself got no runner (neutral, 0 steps). The macOS run for #367 (workflow run 51575005690) tested main with #364 merged (base cb86e5de contains feee6738) under /bin/bash and PATH bash 3.2.57: bats 1..2140, 0 not ok, lib-audit, lib-harness and both githooks suites included |
| 2026-12-24 | Implementation complete | F9 audit trail shipped in PR #364 (merge feee6738): lib-audit.sh, post-merge/post-checkout audit stage, `git-audit --harness`, hook bundle h17, tcs-git-helpers 2.7.6 via auto-bump; closes #345 |

## Context

Issue: https://github.com/MMoMM-org/the-custom-startup/issues/343

Extend the tcs-git-helpers `post-merge` hook to warn (never block) when a pull or merge changes files that make a coding agent execute code or follow instructions (`.claude/`, `.mcp.json`, `.gemini/`, `.cursor/`, `.vscode/tasks.json`, `CLAUDE.md`, `AGENTS.md`, …), plus newly referenced hook scripts. Content-based (`ORIG_HEAD..HEAD`), so forged commit message/date do not hide it.

Related: #342 / PR #344 (headless `claude -p` isolation, merged).

---
*This file is managed by the xdd-meta skill.*
