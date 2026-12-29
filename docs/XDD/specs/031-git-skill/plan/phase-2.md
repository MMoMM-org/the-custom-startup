---
title: "Phase 2: Git skill and drift guard"
status: in_progress
version: "1.0"
phase: 2
---

# Phase 2: Git skill and drift guard

## Phase Context

**GATE**: Read all referenced files before starting this phase.

**Specification References**:
- `[ref: SDD/Internal API Changes — C1 skill frontmatter; C1 body sections]`
- `[ref: SDD/Internal API Changes — C3 drift test contract; C4 skill contract test]`
- `[ref: SDD/Implementation Examples — drift test extraction (traced)]`
- `[ref: SDD/Risks and Technical Debt/Implementation Gotchas — gh pr create --head]`
- `[ref: research.md — rule interactions, retry sequences]`
- Pattern: `plugins/tcs-git-helpers/tests/bats/skill_git_audit.bats`
- Content sources: `references/INDEX.md`, `references/sandbox-and-git-config.md` 183-363, `templates/githooks/{pre-commit,commit-msg,pre-push}`, `scripts/pre-edit-branch-check.sh`, `scripts/protect-git-internals.sh`, `scripts/ask-guard.sh`

**Key Decisions**:
- ADR-1: drift test derives rule IDs with the four verified grep forms.
- ADR-2/3: `skills/git/SKILL.md`, name `git`, ≤ 150 lines, eight sections in fixed order, links rather than restates.
- ADR-4: skill advises the Write tool for text containing git commands (#385); SANDBOX_CHAINED_GIT plus another override needs two calls (#386).

**Dependencies**:
- Phase 1 complete (the skill quotes the refusal format and the SANDBOX_CHAINED_GIT advice as Phase 1 left them).

---

## Tasks

Delivers the git skill and the tests that keep it in step with the guards.

- [ ] **T2.1 Git skill with contract test** `[activity: documentation]` `[component: tcs-git-helpers]`

  1. Prime: `[ref: SDD/C1 frontmatter and body sections; PRD/F1]`; `skill_git_audit.bats`; the content sources above. Check against `gh pr create --help` and the gh manual (not by opening a real pull request — outward-facing; deviation recorded 2026-12-29) whether `gh pr create --head <b>` skips the push prompt for a branch pushed without `-u`; record the outcome in the phase file and use the confirmed form (else `--head <owner>:<b>`) `[ref: SDD/Implementation Gotchas]`.
  2. Test: New `tests/bats/skill_git.bats` (C4): file exists in a directory; frontmatter `name: git`, `description`, `user-invocable`, `allowed-tools`; description contains `commit`, `push`, `merge`, `branch`, `pull request` or `gh pr`, `rebase`, `stash`, `reset`, `worktree`, `DENIED`; the eight section headings from the SDD in order; the git-side section names all five git-side refusals; body ≤ 150 lines; at least one relative link into `../../references/` and every such link resolves to an existing file.
  3. Implement: `plugins/tcs-git-helpers/skills/git/SKILL.md` per SDD C1: action table (`Action | Guard rule | Accepted form | Reference`) covering all 18 rule IDs and the `ASK_<NAME>` family; override section (first token, one-shot, SANDBOX_CHAINED_GIT not combinable, master override last); fresh-shell section (`git push origin <b>` without `-u` plus the `push.autoSetupRemote` caveat; `git switch -c <b> --no-track origin/main` with `--no-track` after `-c <b>` and a clean, finished current branch (BRANCH_FROM_UNFINISHED still applies); verified `gh pr create` form); git-side refusals; Edit-tool refusals; links. Write the file with the Write tool (#385).
  4. Validate: `skill_git.bats` passes; run `/tcs-helper:skill-author` audit on the skill and apply its findings (repo rule: audit before commit).
  5. Success: description names the actions `[ref: SDD/AC-1.1]`; every rule and git-side refusal described `[ref: SDD/AC-1.3]`; action → rule → accepted form `[ref: SDD/AC-1.2]`; override position and non-overridable case `[ref: SDD/AC-1.4]`; fresh-shell forms `[ref: SDD/AC-1.5]`; links within budget `[ref: SDD/AC-1.6]`
  gh check: confirmed from `gh pr create --help` (2026-12-29, no PR opened) — "Use `--head` to explicitly skip any forking or pushing behavior"; the skill writes `gh pr create --head <b>` (`<user>:<b>` selects a fork, an organization as `<user>` is unsupported).

- [ ] **T2.2 Drift test and reference correction** `[activity: testing]` `[component: tcs-git-helpers]`

  1. Prime: `[ref: SDD/C3 drift test contract; Implementation Examples — drift test extraction]`; `references/stale-branch-cleanup.md:123`; `references/ask-guard.md:47` (bare `CLAUDE_ALLOW_ASK_<NAME>`).
  2. Test: New `tests/bats/rule_docs_drift.bats`: T4 extractor yields a non-empty set containing SANDBOX_CHAINED_GIT and BRANCH_FROM_UNFINISHED (expect 18 today); T1 every emitted ID occurs in SKILL.md — prove it bites by running against a temp copy of SKILL.md with one ID removed; T2 every rule ID in the skill's action-table rule column and every bracketed `[RULE_ID]` in `references/*.md` is emitted, `ASK_` tokens exempt — prove with a temp copy containing a bogus ID; T3 every `CLAUDE_ALLOW_[A-Z_]+` in SKILL.md and `references/*.md` is valid (`CLAUDE_ALLOW_ASK_` prefix accepted) — fails first, and only, on `CLAUDE_ALLOW_BRANCH_FORCE_DELETE` in `stale-branch-cleanup.md` (red), naming file and token. Failure output names the offending ID / token and file. When counting or matching the skill name, match `/tcs-git-helpers:git` followed by a non-name character (not `-`), because `/tcs-git-helpers:git-setup` contains it as a substring (Phase 1 drift check).
  3. Implement: the test file with an extractor function parameterised by paths (so the negative cases can point at temp copies); fix `references/stale-branch-cleanup.md` to `CLAUDE_ALLOW_FORCE_BRANCH_DELETE`. Fixture setup per `docs/ai/memory/active.md` (temp dirs via `BATS_TEST_TMPDIR`, `_has`/`_lacks`).
  4. Validate: drift test green on the real tree; negative cases green (they assert failure); runs on bash 3.2 (no `\s`, `grep -E`/`sed -E` only).
  5. Success: missing rule fails naming it `[ref: SDD/AC-3.1]`; unknown rule/override fails naming it and the file `[ref: SDD/AC-3.2]`; agreement passes `[ref: SDD/AC-3.3]`; reference corrected `[ref: SDD/AC-3.4]`; every rule documented `[ref: SDD/AC-1.3]`

- [ ] **T2.3 Phase Validation** `[activity: validate]`

  - Run `bats --recursive plugins/tcs-git-helpers/tests/bats` and shellcheck. Confirm SKILL.md ≤ 150 lines and that it quotes Phase 1's refusal format accurately. Verify against SDD C1, C3, C4 and PRD F1, F3.
