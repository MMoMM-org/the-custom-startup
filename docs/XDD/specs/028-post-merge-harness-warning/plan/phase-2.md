---
title: "Phase 2: Hook integration and installation"
status: in_progress
version: "1.0"
phase: 2
---

# Phase 2: Hook integration and installation

## Phase Context

**GATE**: Read all referenced files before starting this phase.

**Specification References**:
- `[ref: SDD/Directory Map; lines: 307-346]`
- `[ref: SDD/Data Storage Changes (manifest); lines: 372-394]`
- `[ref: SDD/Primary Flow; lines: 643-672]`
- `[ref: SDD/Error Handling; lines: 673-687]`
- `[ref: SDD/Implementation Gotchas; lines: 890-903]`

**Key Decisions**:
- ADR-1: order per hook — inline integrity gate, then source libs, then harness check and stale-branch check in separate subshells.
- ADR-6: manifest `$(git rev-parse --git-common-dir)/tcs-git-helpers/hooks.manifest`, `git hash-object --no-filters` of installed bytes; refuse symlinks; check exec bit; worktree note in the tamper message.
- CON-4: bundle marker `h13` → `h14`.

**Dependencies**:
- Phase 1 complete (`lib-harness.sh` with `harness_check`, range resolvers).

---

## Tasks

Wires the library into git: setup installs the new files and records their hashes, post-merge and a new post-checkout run the check safely.

- [x] **T2.1 Installer, manifest and bundle** `[activity: build-platform]` `[ref: SDD/ADR-6; SDD/Directory Map]`

  1. Prime: `install_files.sh` ADR-11 subshell, sed substitution, byte-equal lib copy `[ref: SDD/Code Context]`
  2. Test: install-files.bats — five hooks installed and executable; `lib-harness.sh` byte-equal to template; `harness-paths.example` installed; manifest written under the git common dir (also from a worktree) with one line per hook, lib and version file, ids equal to `git hash-object --no-filters` of installed bytes; re-run is idempotent; protect-git-internals.bats — Edit/Write to `.git/tcs-git-helpers/hooks.manifest` denied; skill_git_setup.bats C21 and hooks-runtime-contract.bats updated for post-checkout; CI bundle gate passes with `h14`
  3. Implement: `HOOK_FILES += post-checkout`, copy `lib-harness.sh`, `EXAMPLE_FILES += harness-paths.example` (new template with commented `+`/`-` examples), atomic manifest write after copy, marker `h14`, guard path in `protect-git-internals.sh`, banner probe in `detect_conflicts.sh` and `session-start-brief.sh`
  4. Validate: listed bats suites pass; `plugins/tcs-git-helpers/scripts/ci/check-hook-bundle-version.sh` passes
  5. Success: setup leaves a verifiable manifest `[ref: PRD/AC-5.2]`; agent cannot edit it `[ref: SDD/ADR-6]`

- [x] **T2.2 Integrity gate and post-merge restructure** `[activity: build-platform]` `[ref: SDD/Primary Flow; SDD/Error Handling]`

  1. Prime: current post-merge `_main` early returns and `set -uo pipefail` `[ref: SDD/Code Context post-merge]`
  2. Test: githooks_post_merge.bats — matching manifest → no notice; changed `lib-bundle.sh` → tamper notice naming it, printed before anything else; symlinked lib or hook without exec bit → tamper notice; missing manifest → one "integrity check unavailable" line; an extra executable `.githooks/post-commit` not in the manifest → tamper notice; ORIG_HEAD and `HEAD@{1}` unusable → one SKIP line; ORIG_HEAD equal to HEAD → silent; rename into `.claude/settings.json` reported as the new path; ff pull adding `.claude/settings.json` → critical warning; merge-commit pull; squash (`$1=1`) → staged change reported; injected failure in `lib-harness.sh` → one skip line, stale-branch report still runs, exit 0; `gh` absent → harness warning still printed; stdout empty in every case; existing 14 tests unchanged and green
  3. Implement: marked inline gate block at the top of post-merge (git + builtins only, `-L` and `-x` checks); source libs; `( harness range + harness_check )` subshell with status → skip line; existing logic renamed `_stale_branch_main` in its own subshell (keeping its early returns at post-merge :53-58, :61, :67, :94-115); gate also lists executables in `.githooks/` missing from the manifest
  4. Validate: githooks_post_merge.bats, lib-bundle.bats pass on bash 3.2 and 5
  5. Success: `[ref: PRD/AC-1.1, AC-1.2, AC-1.3, AC-1.6, AC-5.2, AC-5.3, AC-5.4, AC-7.1, AC-7.2, AC-7.3, AC-7.4]`

- [x] **T2.3 post-checkout hook** `[activity: build-platform]` `[ref: SDD/Example: Range resolution (traced)]`

  1. Prime: observed hook table `[ref: SDD/ADR-2]`
  2. Test: githooks_post_checkout.bats — `switch` to a fetched branch with changed `.mcp.json` → critical; `switch` back from own feature branch → silent; `checkout -- file` and `checkout -b` → silent; rebase pull with local commits and upstream change to `CLAUDE.md` → one instruction line listing only `CLAUDE.md`; `worktree add` → silent; `checkout --detach origin/x` with a changed `.mcp.json` → critical; shallow clone without common ancestor → one skip line; tamper notice behaves as in post-merge; stdout empty, exit 0; a sync test asserts the gate block is byte-identical in post-merge and post-checkout
  3. Implement: `templates/githooks/post-checkout` with the same gate block, lib sourcing and `harness_range_from_checkout` + `harness_check` in a subshell
  4. Validate: githooks_post_checkout.bats passes; hooks-runtime-contract.bats covers the new hook
  5. Success: `[ref: PRD/AC-2.1, AC-2.2, AC-2.3, AC-2.4, AC-7.4]`

- [ ] **T2.4 Phase Validation** `[activity: validate]`

  - Run `./scripts/dev/test.sh`. Install the bundle into a scratch repository with git-setup and perform a real `git pull` carrying an AI-Hulud-shaped commit; confirm the warning and the tamper notice by hand. shellcheck clean when available.
