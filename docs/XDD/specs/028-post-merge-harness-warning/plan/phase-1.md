---
title: "Phase 1: Harness library core"
status: in_progress
version: "1.0"
phase: 1
---

# Phase 1: Harness library core

## Phase Context

**GATE**: Read all referenced files before starting this phase.

**Specification References**:
- `[ref: SDD/Building Block View/Components; lines: 256-306]`
- `[ref: SDD/Interface Specifications/Data Storage Changes; lines: 372-394]`
- `[ref: SDD/Internal API Changes; lines: 395-419]`
- `[ref: SDD/Implementation Examples; lines: 475-638]`
- `[ref: SDD/Complex Logic; lines: 688-709]`
- `[ref: PRD/Detailed Feature Specifications/Business Rules]`

**Key Decisions**:
- ADR-3: plumbing diff with `-z --no-renames --raw`; NUL parsing with `while IFS= read -r -d ''`.
- ADR-4: lower-cased path, one `case` table, `.githooks/` root-anchored, all else any depth.
- ADR-5: reference detection by `grep -F` in critical configs of the after state; skip paths < 4 bytes.
- ADR-7: config only from the before tree; `-glob` never drops critical.
- ADR-8: sanitiser escapes bytes outside 0x20–0x7e as `\ooo`, cap 200 chars.

**Dependencies**:
- None. All work is in new file `plugins/tcs-git-helpers/templates/githooks/lib-harness.sh`, new suite `plugins/tcs-git-helpers/tests/bats/lib-harness.bats`, plus `lib-config-parser.sh` for one key.

---

## Tasks

Establishes `lib-harness.sh`: every pure building block of the check, unit-tested against fixture repositories, without touching any installed hook.

- [x] **T1.1 Classifier and sanitiser** `[activity: backend-logic]` `[ref: SDD/Example: Classification and sanitising; lines: 534-563]`

  1. Prime: Watch table and tier rules `[ref: PRD/Business Rules 1-5, 7]`; sanitiser contract `[ref: SDD/ADR-8]`
  2. Test: each critical pattern at root and nested depth; each instruction pattern; mixed case (`.Claude/Settings.json`); `.githooks/x` critical only at root; non-harness path dropped; symlink record whose path or target lies in a harness location → critical; symlink target leaving the repo (`/etc/x`, `../../x`) → critical; extension glob promotes to critical; exclusion glob drops an instruction path but not a critical path; tracked `.claude/settings.local.json` carries "normally untracked"; sanitiser escapes ESC, CR, LF, DEL and bytes ≥ 0x80, caps at 200 output characters without splitting an escape; a path containing `%s` is printed literally; deleted records keep their tier with flag `deleted`; `harness-paths` globs are root-anchored; a submodule gitlink (160000) is classified by path only
  3. Implement: `harness_classify` and `harness_sanitize` in `lib-harness.sh` (bash 3.2, `LC_ALL=C`)
  4. Validate: `.venv/bin/bats plugins/tcs-git-helpers/tests/bats/lib-harness.bats`; blind-assertion checker passes; shellcheck clean when available
  5. Success: classification matches table for all cases `[ref: PRD/AC-1.4, AC-1.5, AC-1.7, AC-6.3, AC-6.4, AC-8.1]`; escaped output is printable ASCII only `[ref: PRD/AC-4.5]`

- [x] **T1.2 Change Collector** `[activity: backend-logic]` `[ref: SDD/Complex Logic step 2; lines: 688-709]`

  1. Prime: raw record format `[ref: SDD/Glossary/Raw diff record]`; observed symlink output `[ref: SDD/ADR-3]`
  2. Test: RANGE mode lists A/M/D/T records between two commits; rename is listed as delete + add (no `R`); user `diff.renames=true` and `core.quotePath=true` do not change output; INDEX mode lists staged changes against HEAD; symlink record carries its target from `cat-file -p`; file name with newline and ESC survives as one record
  3. Implement: `harness_collect <RANGE|INDEX> <a> [b]` emitting NUL-separated records
  4. Validate: lib-harness.bats passes on bash 3.2 semantics (no `mapfile`, no `declare -A`)
  5. Success: records exact for all fixture operations `[ref: PRD/AC-1.1, AC-1.2, AC-1.3, AC-1.6]`

- [x] **T1.3 Range Resolver** `[activity: backend-logic]` `[ref: SDD/Example: Range resolution (traced); lines: 477-533]`

  1. Prime: traced walkthrough table `[ref: SDD/ADR-2]`
  2. Test: post-merge `0` with valid ORIG_HEAD → RANGE; ORIG_HEAD equal to HEAD → silent (no fallback); ORIG_HEAD missing or not an ancestor → falls back to `HEAD@{1}`; both unusable → SKIP with reason; detached-HEAD checkout → RANGE; shallow clone without common ancestor → SKIP; post-merge `1` → INDEX; post-checkout `$3=0` → no-op; `$1==$2` → no-op; all-zero `$1` → no-op; rebase-shaped `(L3, U)` → RANGE merge-base..U; unrelated histories → RANGE `$1..$2`
  3. Implement: `harness_range_from_merge`, `harness_range_from_checkout`
  4. Validate: lib-harness.bats passes
  5. Success: every row of the traced table reproduced, including no-op, detached and shallow rows `[ref: PRD/AC-2.1, AC-2.2, AC-2.3, AC-2.4, AC-7.4]`

- [x] **T1.4 Config Loader and config key** `[activity: backend-logic]` `[parallel: true]` `[ref: SDD/Data Storage Changes; lines: 372-394]`

  1. Prime: `lib-config-parser.sh` allowlist and validators; `exclude-paths` precedent `[ref: SDD/ADR-7]`
  2. Test: `TCS_ENABLE_HARNESS_CHECK` accepts `0`/`1`, rejects other values (lib_config_parser.bats); loader reads `.config` and `harness-paths` from the before commit, ignores working-tree versions; missing files → defaults; `+`/`-` rules parsed, comments and blanks ignored, unknown lines yield one skip notice; temp file created with `mktemp` and removed; disabled flag returns HARNESS_ENABLED=0
  3. Implement: key + validator in `lib-config-parser.sh`; `harness_load_config <before>` in `lib-harness.sh`
  4. Validate: lib_config_parser.bats and lib-harness.bats pass
  5. Success: a pull cannot change config for its own check `[ref: PRD/AC-6.1, AC-6.2, AC-6.5, AC-6.6]`

- [x] **T1.5 Reference Resolver** `[activity: backend-logic]` `[ref: SDD/Example: Reference resolution (traced); lines: 564-587]`

  1. Prime: traced table and 4-byte minimum `[ref: SDD/ADR-5]`
  2. Test: unchanged `.claude/settings.json` referencing changed `.github/setup.js` → critical + ref; added hook + added script → both, script marked ref; minified JSON; `$CLAUDE_PROJECT_DIR/` prefix; JSON-escaped `\/`, `./` and `//` variants; unchanged `.claude/hooks/start.sh` calling a changed script; 5 000 changed paths resolved in one pass; objects read with `GIT_NO_LAZY_FETCH=1`; MCP `command`/`args`, `statusLine`, helper commands; deleted file not marked; invalid JSON config still matched; INDEX mode reads configs from the index; referenced file > 1 MiB gets `(size: <n> KiB)` appended
  3. Implement: `harness_resolve_refs <after|INDEX>`
  4. Validate: lib-harness.bats passes
  5. Success: payload swap behind unchanged config detected `[ref: PRD/AC-3.1, AC-3.2, AC-3.3, AC-3.4, AC-8.2]`

- [x] **T1.6 Reporter and orchestration** `[activity: backend-logic]` `[ref: SDD/Example: Warning layout; lines: 588-618]`

  1. Prime: layout and ordering rules `[ref: SDD/Example: Warning layout]`
  2. Test: no records → no output; instruction-only → exactly one line with `inspect`; critical present → full block with `inspect`, `undo` (RANGE only), review line and AI-agent line after the list; `.githooks/` first, then agent settings files; more than 10 instruction entries → `(+N more)`; more than 50 critical → capped with total, `.githooks/` and settings entries never capped; `all changes: git diff --stat` line when a list was cut or a name escaped; every path single-quoted (a name containing `, ` or a sentence cannot pose as two entries); `inspect` quoting with `'` in a path; deleted entries marked `(deleted)`; binary content never printed; INDEX mode uses `git diff --cached` and no `undo`; disabled config → single "disabled" line; nothing on stdout in any case
  3. Implement: `harness_render` and `harness_check <mode> <a> [b]` (load_config → collect → classify → resolve_refs → render)
  4. Validate: lib-harness.bats passes; stdout empty asserted in every test
  5. Success: output contract holds `[ref: PRD/AC-1.8, AC-4.1, AC-4.2, AC-4.3, AC-4.4, AC-4.6, AC-4.7, AC-5.1]`

- [ ] **T1.7 Phase Validation** `[activity: validate]`

  - Run `./scripts/dev/test.sh bats` and `./scripts/dev/test.sh pytest`. Verify against SDD ADR-3/4/5/7/8 and the traced examples. shellcheck clean when available. No installed hook changed yet.
