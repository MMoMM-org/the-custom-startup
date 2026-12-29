---
title: "Phase 1: Rule-specific refusal messages"
status: completed
version: "1.0"
phase: 1
---

# Phase 1: Rule-specific refusal messages

## Phase Context

**GATE**: Read all referenced files before starting this phase.

**Specification References**:
- `[ref: SDD/Building Block View/Internal API Changes — C2 refusal text]`
- `[ref: SDD/Implementation Examples — rule-aware override advice]`
- `[ref: SDD/Runtime View/Complex Logic — compose refusal]`
- `[ref: SDD/Risks and Technical Debt/Implementation Gotchas]`
- `[ref: PRD/Detailed Feature Specifications — Business Rules 1-5]`
- Code: `plugins/tcs-git-helpers/scripts/block-bad-git-ops.sh` lines 162-235 (`_record_deny`, `_maybe_deny`, `_emit_permission_decision_deny`), 675/691 (MERGE_WITH_FINDINGS own suffix), 784 (SANDBOX_CHAINED_GIT); `scripts/worktree-exit-guard.sh` 201-245; `scripts/pre-edit-branch-check.sh` 114-134; `scripts/protect-git-internals.sh` 96-104

**Key Decisions**:
- No decision changes (CON-2): only text. The header prefix `tcs-git-helpers DENIED: <n> rule(s) matched` stays verbatim.
- ADR-5: skill pointer appended to the header line.
- PRD F4 as amended: unmapped rules keep the three default references.

**Dependencies**:
- None. Phase 1 can start immediately. (The pointer names `/tcs-git-helpers:git`, which Phase 2 creates; both ship in one PR.)

---

## Tasks

Establishes refusals whose advice is true for the rule that fired and that always name the git skill.

- [x] **T1.1 Rule-aware override advice and near-miss hint** `[activity: backend-api]` `[component: tcs-git-helpers]`

  1. Prime: Read `_record_deny`, the near-miss hint in `_emit_permission_decision_deny`, and `lib/override.sh` 79-96 `[ref: SDD/Internal API Changes — C2; Implementation Examples]`. Run `rg -l "override: prefix|rule\(s\) matched|Run it alone|Override token present" plugins/tcs-git-helpers/tests/` and read every hit.
  2. Test: In `sandbox_chained_git.bats` (its sandboxed-settings fixture and `_hook` helper): SANDBOX_CHAINED_GIT refusal lacks `(override: prefix the command with CLAUDE_ALLOW_SANDBOX_CHAINED_GIT=1)` and has `only if this session runs unsandboxed`, `shell already in the repo`, `without -u`, `--no-track after -c`; it still has `Run it alone`. In `merge-with-findings.bats`: the MERGE_WITH_FINDINGS suffix is unchanged in wording but now produced by `_override_advice`. A non-sandbox rule (RESET_HARD) still has `(override: prefix the command with CLAUDE_ALLOW_RESET_HARD=1)`. A command with a misplaced override plus SANDBOX_CHAINED_GIT gets a hint that lacks `a leading 'cd <path> &&' is fine`; the same misplaced override on RESET_HARD keeps today's hint. A command matching RESET_HARD and SANDBOX_CHAINED_GIT carries each rule's own advice on its own line.
  3. Implement: `_override_advice <rule>` helper; `_record_deny` and the MERGE_WITH_FINDINGS suffix (lines 675/691) use it; near-miss hint branches on whether SANDBOX_CHAINED_GIT is among `DENY_REASONS`.
  4. Validate: Phase tests pass; shellcheck clean; bash 3.2-safe constructs only (no `\s`, no `{m,n}` in `[[ =~ ]]`).
  5. Success: SANDBOX_CHAINED_GIT advice correct `[ref: SDD/AC-2.2]`; misplaced-override position stated, rule-aware `[ref: SDD/AC-2.3]`; no contradicting advice across lines `[ref: SDD/AC-2.4]`

- [x] **T1.2 Skill pointer on every Claude-side refusal** `[activity: backend-api]` `[component: tcs-git-helpers]`

  1. Prime: `[ref: SDD/Internal API Changes — C2 refusal text; ADR-5]`; `worktree-exit-guard.sh` refusal construction (201-240).
  2. Test: First line of a `block-bad-git-ops.sh` refusal (single rule, and three rules) starts with `tcs-git-helpers DENIED: `, contains `/tcs-git-helpers:git` and is ≤ 120 characters; the pointer survives truncation — use a command matching at least six rules plus an override token, so the body exceeds 15 lines; `worktree-exit-guard.sh` refusal's first line contains it; the `pre-edit-branch-check.sh` main-edit refusal and the `protect-git-internals.sh` refusal each contain `See /tcs-git-helpers:git.`. Pointer appears exactly once per refusal. Grep `pre-edit-branch-check.bats` and `protect-git-internals.bats` for reason-text assertions first.
  3. Implement: Append ` — compliant forms: /tcs-git-helpers:git` to the header in `_emit_permission_decision_deny`; same sentence on the worktree-exit-guard refusal's first line; append ` See /tcs-git-helpers:git.` to the two edit-guard reasons.
  4. Validate: Phase tests pass; existing assertions on the header prefix still pass unchanged.
  5. Success: every Claude-side refusal names the skill on line 1 `[ref: SDD/AC-2.1]`

- [x] **T1.3 Rule-specific reference line** `[activity: backend-api]` `[component: tcs-git-helpers]`

  1. Prime: Mapping table in `[ref: SDD/Internal API Changes — C2 rule-specific reference (F4)]`; `references/INDEX.md`.
  2. Test: FORCE_PUSH refusal's References line names only `force-push-safety.md`; SANDBOX_CHAINED_GIT and HOOKSPATH_OVERRIDE name `sandbox-and-git-config.md` (keeps `block-bad-git-ops.bats:475` meaningful); RESET_HARD + FORCE_PUSH lists both, each once; RESET_HARD + MERGE_WITH_FINDINGS lists only `destructive-ops.md`; MERGE_WITH_FINDINGS alone lists the three defaults; every mapped file exists under `references/`.
  3. Implement: `_reference_for <rule>` case; `_emit_permission_decision_deny` builds the distinct list, falls back to the defaults.
  4. Validate: Phase tests pass; shellcheck clean.
  5. Success: mapped rules cite their own reference, unmapped fall back to defaults `[ref: SDD/AC-4.1; SDD/AC-4.2]`

- [x] **T1.4 Phase Validation** `[activity: validate]`

  - Run `bats --recursive plugins/tcs-git-helpers/tests/bats` and shellcheck. `command_corpus.bats` (decision corpus) passes with no fixture edits — any change to `tests/fixtures/commands/destructive_corpus.txt` is a deviation. Verify against SDD C2 and PRD Business Rules 1-5. `[ref: SDD/AC-2.5]`
