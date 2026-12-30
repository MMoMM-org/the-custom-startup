---
title: "Phase 3: Release docs and end-to-end validation"
status: completed
version: "1.0"
phase: 3
---

# Phase 3: Release docs and end-to-end validation

## Phase Context

**GATE**: Read all referenced files before starting this phase.

**Specification References**:
- `[ref: SDD/Constraints — CON-5 release by merge]`
- `[ref: SDD/Quality Requirements]`
- `[ref: SDD/Project Commands — local skill test]`
- `[ref: PRD/Success Metrics — Tracking Requirements]`
- Files: `plugins/tcs-git-helpers/README.md` (Skills table, line 9), `plugins/tcs-git-helpers/CHANGELOG.md`, `.claude-plugin/plugin.json` (read only — auto-bump sets it), root `CLAUDE.md` (Testing Skills During Development), `docs/ai/memory/decisions.md` ADR-6 (minor-bump heading)

**Key Decisions**:
- New skill → minor release: CHANGELOG heading must be exactly the next minor of the current plugin version (read `plugin.json` at the time; 2.7.11 today → `## [2.8.0]`). Never hand-bump `plugin.json`.
- Local test copies into cache + marketplace are throwaway; release is merge + auto-bump only.

**Dependencies**:
- Phases 1 and 2 complete.

---

## Tasks

Makes the change releasable and proves it end to end in a real session.

- [x] **T3.1 README and CHANGELOG** `[activity: documentation]` `[component: tcs-git-helpers]` `[model: routine]`

  1. Prime: README Skills table, CHANGELOG convention (recent entries), ADR-6 `[ref: SDD/CON-5; PRD/F1 last criterion]`.
  2. Test: `docs_smoke.bats` still passes; add an assertion there (or in `skill_git.bats`) that the README Skills table lists `/tcs-git-helpers:git`.
  3. Implement: README row for `/tcs-git-helpers:git`; CHANGELOG next-minor section with Added (skill, drift test) and Changed (rule-specific refusal advice, skill pointer, rule-specific references, reference fix), referencing #351, #385, #386.
  4. Validate: bats green; heading matches next minor exactly.
  5. Success: README and CHANGELOG list the skill `[ref: SDD/AC-1.7]`

- [x] **T3.2 Live walkthrough in a session** `[activity: validate]` `[component: tcs-git-helpers]`

  1. Prime: root `CLAUDE.md` "Testing Skills During Development"; memory note "walk skill workflows, do not just test them".
  2. Test: Copy the plugin's changed `skills/git/` and `scripts/` into the plugin cache and marketplace copies, `/reload-plugins`. Then, in a scratch branch: (a) `/tcs-git-helpers:git` loads and shows the action table; (b) a chained `cd <repo> && git push -u origin <b>` is refused with the pointer on line 1 and the new SANDBOX_CHAINED_GIT advice; (c) the advised bare form, run alone, passes the guard; (d) `git reset --hard` refusal shows the unchanged override advice and `destructive-ops.md` only.
  3. Implement: no code — record the four observed refusal texts in the phase file as evidence.
  4. Validate: each observation matches SDD C2; any mismatch is fixed in Phase 1/2 code, not in the expectation.
  5. Success: agent-visible behaviour matches the design `[ref: PRD/Primary User Journey; Recovery journey]`

  Evidence (2026-12-30, live Claude Code session — (a) after the user ran `/reload-plugins`: `tcs-git-helpers:git` appears in the skill list with the C1 description and loads from the cache with the full action table (18 rule IDs + `ASK_<NAME>`), overrides, fresh-shell, git-side, edit-tool and link sections; changed files copied into cache 2.7.10/2.7.11 and the marketplace; a nonexistent remote and ref keep every command harmless):
  - (b) `cd <repo> && git push -u nosuchremote-031 feature/351-git-skill` → refused. Line 1: `tcs-git-helpers DENIED: 1 rule(s) matched — compliant forms: /tcs-git-helpers:git`; `[SANDBOX_CHAINED_GIT]` line ends with the new advice `(a prefix keeps it sandboxed: use CLAUDE_ALLOW_SANDBOX_CHAINED_GIT=1 only if this session runs unsandboxed. …)`; References: `sandbox-and-git-config.md` only. Matches C2.
  - (c) `git push -u nosuchremote-031 feature/351-git-skill` alone → passed the guard; git itself failed (`'nosuchremote-031' does not appear to be a git repository`). Matches C2.
  - (d) `git reset --hard no-such-ref-031` → refused. Line 1 with the pointer; `[RESET_HARD] … (override: prefix the command with CLAUDE_ALLOW_RESET_HARD=1)` unchanged; References: `destructive-ops.md` only. Matches C2 and AC-4.1.

- [x] **T3.3 Final validation** `[activity: validate]`

  - Full suite as CI runs it: `bats --formatter tap --recursive --print-output-on-failure plugins/*/tests/bats`; shellcheck on changed scripts. `destructive_corpus.txt` unchanged (`git diff --stat main -- plugins/tcs-git-helpers/tests/fixtures/commands/` empty) `[ref: SDD/AC-2.5]`. macOS bash 3.2 is covered by `tests-macos.yml` on the PR; read its result before declaring done. Every row in plan/README.md Traceability is checked off.
