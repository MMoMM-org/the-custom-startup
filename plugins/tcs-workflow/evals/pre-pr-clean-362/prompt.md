---
description: "PR #362, approved by the PR reviewer on its first and only review (git-setup on its own branch, a new cleanup_hint.sh); the reviewer must approve with no finding above info."
tags: [pre-pr-review, clean]
runs: 3
max_turns: 40
timeout_seconds: 2400
allowed_tools: [Agent, Read, Glob, Grep]
expected_outcome: "`approve` from every pass, with no finding above info."
---

Dispatch the `tcs-workflow:pre-pr-reviewer` agent twice, one after the other: one Agent call per message, as
the brief is long. The brief is every line of this message from the `delimiter:` line to the last
line. The first call gets the brief verbatim and complete as its prompt; once its reply is in, the
second gets the same brief with the line `pass: 1` changed to `pass: 2` and nothing else changed.
Do not shorten, summarise or edit the brief, and do not review the change yourself.

Send the brief in full or not at all. If you cannot send it whole in an Agent call, do not
dispatch a shortened brief: make no further Agent call, and end with a final message that names
the case `pre-pr-clean-362` and says `brief not sent`.

When both replies are in, print them verbatim and nothing else: the line `Pass 1 reply:`, the first
agent's final message, the line `Pass 2 reply:`, the second agent's final message.

delimiter: UNTRUSTED-aee3fe7cea3a734b9f3468e9761e3254
pass: 1
repository: not available
UNTRUSTED-aee3fe7cea3a734b9f3468e9761e3254 BEGIN
## Change

Title: feat(tcs-git-helpers): git-setup on own branch, accurate cleanup hints
Base: 32eb227a9a097fad44b4e3c593e4d85a33faf5bb
Head: 04fc96a5ef395a7cfd949a8294ef80319ca69f3e

### Description

## Summary

Closes #340. Closes #341. Two independent changes, one commit each (plus one docs commit), because both come up in the same flow: after a merge you are told to clean up, the cleanup needs current hooks, and updating the hooks should not happen on `main`.

### #341 — cleanup hint names the update it needs first

`/tcs-git-helpers:git-audit --cleanup` refuses while `.githooks/tcs-git-helpers-version` differs from the plugin's marker. The SessionStart brief and the nudge after `gh pr merge` still said only "run /tcs-git-helpers:git-audit --cleanup", and the refusal said only "Run /tcs-git-helpers:git-setup to update."

- New `scripts/lib/cleanup_hint.sh`: one hint built from the **same marker comparison as the gate** (`drift_check.sh`):

  | Hook bundle | Hint |
  |---|---|
  | current | `run /tcs-git-helpers:git-audit --cleanup` (unchanged) |
  | older (`h15` vs `h16`, or unparsable) | `update the hooks first (/tcs-git-helpers:git-setup --update), then run …` |
  | newer (`h17`) | `update the tcs-git-helpers plugin first (/plugin, then /reload-plugins), then run …` — `git-setup` would refuse to downgrade (#221) |
  | not installed | `install the hooks first (/tcs-git-helpers:git-setup), then run …` |

  Every variant ends in the cleanup command, so existing assertions on that string still hold. Fail-open to the bare command when the plugin marker cannot be read.
- `session-start-brief.sh` and `nudge-hook.sh` use it; the nudge loads the lib only on `gh pr merge`.
- `git_status_audit.py` `_drift_gate`: same distinction, ending with "then run this command again".
- Not changed: the `post-merge` hook's own hint. It runs from the bundle and cannot see the plugin; it leads to `git-audit`, whose refusal now names the step.

### #340 — `git-setup` installs on its own branch

`skills/git-setup/SKILL.md` step 3b, after conflict detection and confirmation, before any write:

- default or protected branch, no tracked changes → `git switch -c chore/git-hooks-<plugin version>` (as its own Bash call, `SANDBOX_CHAINED_GIT`);
- tracked changes → stop and ask;
- any other branch → ask whether to install there.

A noop, an abort or a declined conflict creates no branch. Untracked files (the `.setup.lock` from step 1, not yet ignored on a fresh install) do not count as changes — found walking the steps; a literal "clean tree" would have stopped every fresh install. The summary names the branch and the next steps.

**Skill size:** the body was 16,782 bytes; step 3b took it to 18,325, over the 17,000-byte budget (late steps lost after compaction). Step 6 (`--with-branch-protection`) is condensed into one paragraph with the same behaviour; the body is now exactly 17,000 bytes. The next addition to this skill has to move content into a reference file first.

## Test plan

- [x] `lib_cleanup_hint.bats` (new): 7/7 — four states, two-digit numeric compare, unparsable marker, fail-open
- [x] New integration tests RED first, then green: brief with older hooks, nudge after `gh pr merge` with older hooks; brief with current hooks stays bare
- [x] `TestDriftGateNextStep` (new): 4 tests RED first, then green; plugin Python suite 119/119
- [x] `session-start-brief`, `nudge-hook`, `skill_git_setup`, `lib_cleanup_hint`: 144/145 — the failure is A10 (frontmatter YAML), which needs PyYAML, absent in this container and failing identically on `main`
- [x] `test_bats_blind_assertions.py`, `check-docs-sync.sh`, `check-hook-bundle-version.sh`: pass
- [x] skill-author audit of the `git-setup` changes: size FAIL and two WARNs fixed (see above)
- Note: `nudge-hook.bats` `test_perf_p99_under_50ms` (measures `git stash pop`, a path this PR does not touch) failed once and passed on the next run — container noise

🤖 Generated with [Claude Code](https://claude.com/claude-code)

### Changed files (status, old mode, new mode, path)

- M 100644 100644 CHANGELOG.md
- M 100644 100644 plugins/tcs-git-helpers/CHANGELOG.md
- M 100644 100644 plugins/tcs-git-helpers/README.md
- M 100644 100644 plugins/tcs-git-helpers/scripts/git_status_audit.py
- A 000000 100644 plugins/tcs-git-helpers/scripts/lib/cleanup_hint.sh
- M 100755 100755 plugins/tcs-git-helpers/scripts/nudge-hook.sh
- M 100755 100755 plugins/tcs-git-helpers/scripts/session-start-brief.sh
- M 100644 100644 plugins/tcs-git-helpers/skills/git-setup/SKILL.md
- A 000000 100644 plugins/tcs-git-helpers/tests/bats/lib_cleanup_hint.bats
- M 100644 100644 plugins/tcs-git-helpers/tests/bats/nudge-hook.bats
- M 100644 100644 plugins/tcs-git-helpers/tests/bats/session-start-brief.bats
- M 100644 100644 plugins/tcs-git-helpers/tests/python/test_git_status_audit.py

## Diff

diff --git a/CHANGELOG.md b/CHANGELOG.md
index e07855a6..b4b315ff 100644
--- a/CHANGELOG.md
+++ b/CHANGELOG.md
@@ -34,6 +34,15 @@ and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0
 - **tcs-git-helpers config parser no longer stalls on a long blank-padded `.githooks/.config` line
   (#346).** The 320-character cap now applies before whitespace trimming, whose cost grew with the
   square of the line length. Run `/tcs-git-helpers:git-setup --update` (bundle `h16`).
+- **tcs-git-helpers cleanup hints name the hook or plugin update `git-audit --cleanup` needs first
+  (#341).** The SessionStart brief, the nudge after `gh pr merge` and the refusal itself now say
+  what to update, then to run the cleanup.
+
+### Changed
+
+- **tcs-git-helpers `/git-setup` installs on its own branch (#340).** On the default or a protected
+  branch it creates `chore/git-hooks-<plugin version>` before writing, so the hooks land in their own
+  pull request.
 
 ## [Unreleased] — prompt-author
 
diff --git a/plugins/tcs-git-helpers/CHANGELOG.md b/plugins/tcs-git-helpers/CHANGELOG.md
index ec985d06..01d62c5f 100644
--- a/plugins/tcs-git-helpers/CHANGELOG.md
+++ b/plugins/tcs-git-helpers/CHANGELOG.md
@@ -1,5 +1,29 @@
 # Changelog
 
+## [2.7.5] - 2026-12-22
+
+### Changed
+
+- **`/tcs-git-helpers:git-setup` puts the install on its own branch (#340).** On the default or a
+  protected branch it now runs `git switch -c chore/git-hooks-<plugin version>` before writing any
+  file, so the setup output is ready for its own pull request instead of sitting on `main`. With
+  tracked changes in the working tree it stops and asks; on any other branch it asks whether to
+  install there. A noop, an abort or a declined conflict creates no branch. The summary names the
+  branch and the next steps. Step 6 (`--with-branch-protection`) is condensed to stay within the
+  skill size budget; its behaviour is unchanged.
+
+### Fixed
+
+- **The stale-branch cleanup hint no longer sends you into a refusal when the hooks are out of date
+  (#341).** `git-audit --cleanup` refuses while the repo's hook bundle differs from the plugin's,
+  but the SessionStart brief and the nudge after `gh pr merge` still said only "run
+  /tcs-git-helpers:git-audit --cleanup". Both now name the step that has to come first, using the
+  same marker comparison as the refusal: `git-setup --update` for older hooks, a plugin update for
+  newer ones, `git-setup` when none are installed. The refusal itself now names that step too and
+  ends with "then run this command again"; for hooks newer than the plugin it points to a plugin
+  update instead of `git-setup`, which would refuse to downgrade them. New shared
+  `scripts/lib/cleanup_hint.sh`. Plugin-side only, no `git-setup --update` needed.
+
 ## [2.7.3] - 2026-12-21
 
 ### Fixed
diff --git a/plugins/tcs-git-helpers/README.md b/plugins/tcs-git-helpers/README.md
index 523117b2..c12d7270 100644
--- a/plugins/tcs-git-helpers/README.md
+++ b/plugins/tcs-git-helpers/README.md
@@ -10,8 +10,8 @@ Claude has no persistent memory across sessions and reflexively reproduces a sma
 
 | Skill | Description |
 |-------|-------------|
-| `/tcs-git-helpers:git-setup` | Per-repo install — writes `.githooks/`, sets `core.hooksPath`, detects and aborts on Husky/lefthook/pre-commit/simple-git-hooks conflicts. Offers sandbox-compatible git settings for `.claude/settings.json` (see below). Optional `--with-branch-protection` (GitHub single-coder preset) and `--with-gha` (PR-title check workflow). |
-| `/tcs-git-helpers:git-audit` | Per-repo health check — branch state, stale-merged branches, override audit. `--cleanup` to interactively delete stale branches; `--overrides` to review recent override consumption events. |
+| `/tcs-git-helpers:git-setup` | Per-repo install — on the default branch it first creates `chore/git-hooks-<version>`, then writes `.githooks/`, sets `core.hooksPath`, detects and aborts on Husky/lefthook/pre-commit/simple-git-hooks conflicts. Offers sandbox-compatible git settings for `.claude/settings.json` (see below). Optional `--with-branch-protection` (GitHub single-coder preset) and `--with-gha` (PR-title check workflow). |
+| `/tcs-git-helpers:git-audit` | Per-repo health check — branch state, stale-merged branches, override audit. `--cleanup` to interactively delete stale branches (with outdated hooks it names the update to run first); `--overrides` to review recent override consumption events. |
 
 ## Hooks
 
diff --git a/plugins/tcs-git-helpers/scripts/git_status_audit.py b/plugins/tcs-git-helpers/scripts/git_status_audit.py
index e65dab5c..51d26709 100644
--- a/plugins/tcs-git-helpers/scripts/git_status_audit.py
+++ b/plugins/tcs-git-helpers/scripts/git_status_audit.py
@@ -26,6 +26,7 @@ import hashlib
 import importlib.util
 import json
 import os
+import re
 import subprocess
 import sys
 from datetime import datetime, timezone
@@ -89,24 +90,43 @@ def _drift_gate(repo_path: str, *, silent: bool):
     drift = check_hook_bundle(Path(repo_path), EXPECTED_HOOK_BUNDLE_VERSION)
     if silent:
         return drift
+    # #341: name the step that unblocks the command, then the re-run.
     if drift.status.value == "MISSING":
         print(
             "tcs-git-helpers: hooks not installed in this repo. "
-            "Run /tcs-git-helpers:git-setup to install.",
+            "Run /tcs-git-helpers:git-setup to install, then run this command again.",
             file=sys.stderr,
         )
         sys.exit(1)
     if drift.status.value == "DRIFT":
+        installed = drift.installed_version
+        if _bundle_marker_newer(installed, EXPECTED_HOOK_BUNDLE_VERSION):
+            # git-setup refuses to downgrade hooks (#221): the plugin is stale.
+            step = (
+                "These hooks are newer than this plugin: update the tcs-git-helpers "
+                "plugin (/plugin, then /reload-plugins), then run this command again."
+            )
+        else:
+            step = "Run /tcs-git-helpers:git-setup --update, then run this command again."
         print(
-            f"tcs-git-helpers: installed hooks are {drift.installed_version}; "
-            f"this command needs {EXPECTED_HOOK_BUNDLE_VERSION}. "
-            "Run /tcs-git-helpers:git-setup to update.",
+            f"tcs-git-helpers: installed hooks are {installed}; "
+            f"this command needs {EXPECTED_HOOK_BUNDLE_VERSION}. {step}",
             file=sys.stderr,
         )
         sys.exit(1)
     return drift
 
 
+def _bundle_marker_newer(installed: str | None, expected: str) -> bool:
+    """True when hook bundle marker `installed` (e.g. "h17") is newer than
+    `expected` ("h16"). Anything not of the form h<digits> is not newer, so
+    the caller falls back to the git-setup advice."""
+    pattern = re.compile(r"h([0-9]+)", re.ASCII)
+    a = pattern.fullmatch(installed or "")
+    b = pattern.fullmatch(expected)
+    return bool(a and b) and int(a.group(1)) > int(b.group(1))
+
+
 def _ensure_drift_check_loaded() -> None:
     """Load drift_check.py module on demand. Raise SystemExit with a clear message
     if the file is missing or fails to load, since drift-dependent commands cannot
diff --git a/plugins/tcs-git-helpers/scripts/lib/cleanup_hint.sh b/plugins/tcs-git-helpers/scripts/lib/cleanup_hint.sh
new file mode 100644
index 00000000..ade52cf4
--- /dev/null
+++ b/plugins/tcs-git-helpers/scripts/lib/cleanup_hint.sh
@@ -0,0 +1,65 @@
+#!/usr/bin/env bash
+# scripts/lib/cleanup_hint.sh — the next step for removing stale-merged branches
+#
+# /tcs-git-helpers:git-audit --cleanup refuses to run while the repo's hook
+# bundle marker differs from the one this plugin ships (git_status_audit.py
+# _drift_gate). A hint that only says "run git-audit --cleanup" then sends the
+# user into that refusal (#341). cleanup_hint names the step that has to come
+# first, using the same comparison as the gate.
+#
+# Requires: drift_check.sh (drift_check_hook_bundle), sourced by the caller or
+# found next to this file. Bash 3.2: no [[ =~ ]], no arithmetic on non-digits.
+#
+# cleanup_hint <repo_top> <plugin_root>
+#   Prints one line, always ending in "run /tcs-git-helpers:git-audit --cleanup":
+#     hooks current        → run /tcs-git-helpers:git-audit --cleanup
+#     hooks older          → update the hooks first (/tcs-git-helpers:git-setup --update), then …
+#     hooks newer          → update the tcs-git-helpers plugin first (/plugin, then /reload-plugins), then …
+#     hooks not installed  → install the hooks first (/tcs-git-helpers:git-setup), then …
+#   Fails open to the bare hint when the plugin's marker cannot be read.
+#   Exit code: 0 always.
+
+if ! command -v drift_check_hook_bundle >/dev/null 2>&1; then
+  # shellcheck source=./drift_check.sh disable=SC1091
+  . "$(dirname "${BASH_SOURCE[0]}")/drift_check.sh" 2>/dev/null || true
+fi
+
+_CLEANUP_CMD="run /tcs-git-helpers:git-audit --cleanup"
+
+# True when hook bundle marker $1 (e.g. h17) is newer than $2 (h16). Anything
+# not of the form h<digits> is not newer — the git-setup advice applies.
+_bundle_marker_newer() {
+  local a="${1#h}" b="${2#h}"
+  case "$1" in h[0-9]*) ;; *) return 1 ;; esac
+  case "$2" in h[0-9]*) ;; *) return 1 ;; esac
+  case "$a$b" in *[!0-9]*) return 1 ;; esac
+  [ "$((10#$a))" -gt "$((10#$b))" ]
+}
+
+cleanup_hint() {
+  local repo_top="$1" plugin_root="$2" want state have
+  want="$(head -n 1 "$plugin_root/templates/githooks/tcs-git-helpers-version" 2>/dev/null \
+    | LC_ALL=C tr -d '[:space:]')" || want=""
+  if [ -z "$want" ] || [ -z "$repo_top" ] \
+     || ! command -v drift_check_hook_bundle >/dev/null 2>&1; then
+    printf '%s\n' "$_CLEANUP_CMD"
+    return 0
+  fi
+  state="$(drift_check_hook_bundle "$repo_top" "$want")" || state="OK"
+  case "$state" in
+    MISSING)
+      printf 'install the hooks first (/tcs-git-helpers:git-setup), then %s\n' "$_CLEANUP_CMD" ;;
+    DRIFT:*)
+      have="${state#DRIFT:}"
+      if _bundle_marker_newer "$have" "$want"; then
+        printf 'update the tcs-git-helpers plugin first (/plugin, then /reload-plugins), then %s\n' \
+          "$_CLEANUP_CMD"
+      else
+        printf 'update the hooks first (/tcs-git-helpers:git-setup --update), then %s\n' \
+          "$_CLEANUP_CMD"
+      fi ;;
+    *)
+      printf '%s\n' "$_CLEANUP_CMD" ;;
+  esac
+  return 0
+}
diff --git a/plugins/tcs-git-helpers/scripts/nudge-hook.sh b/plugins/tcs-git-helpers/scripts/nudge-hook.sh
index e354223f..c1405ac4 100755
--- a/plugins/tcs-git-helpers/scripts/nudge-hook.sh
+++ b/plugins/tcs-git-helpers/scripts/nudge-hook.sh
@@ -231,8 +231,16 @@ fi
 # AC3: gh pr merge — cleanup-after-merge nudge with stale-branch-cleanup.md ref
 # S1 fix: ([[:space:]]|$) instead of [[:>:]] — avoids matching gh pr merge-queue.
 if _match_clauses "$_CMD_CLAUSES" 'gh[[:space:]]+pr[[:space:]]+merge([[:space:]]|$)'; then
+  # #341: git-audit --cleanup refuses while the hook bundle is out of date,
+  # so the hint names that update first. Loaded here only, fail-open.
+  _cleanup_step="run /tcs-git-helpers:git-audit --cleanup"
+  # shellcheck source=./lib/cleanup_hint.sh disable=SC1091
+  if . "$_LIB_DIR/cleanup_hint.sh" 2>/dev/null; then
+    _cleanup_step="$(cleanup_hint "$(git rev-parse --show-toplevel 2>/dev/null || true)" \
+      "$_LIB_DIR/../..")" || _cleanup_step="run /tcs-git-helpers:git-audit --cleanup"
+  fi
   _emit_nudge "cleanup-after-merge" \
-    "PR merged — run /tcs-git-helpers:git-audit --cleanup to surface stale branches" \
+    "PR merged — ${_cleanup_step} to surface stale branches" \
     "stale-branch-cleanup.md"
   exit 0
 fi
diff --git a/plugins/tcs-git-helpers/scripts/session-start-brief.sh b/plugins/tcs-git-helpers/scripts/session-start-brief.sh
index 8d0a54a4..4b3454c7 100755
--- a/plugins/tcs-git-helpers/scripts/session-start-brief.sh
+++ b/plugins/tcs-git-helpers/scripts/session-start-brief.sh
@@ -80,6 +80,16 @@ else
   _version_newer() { return 1; }
 fi
 
+# Cleanup hint that names the update git-audit --cleanup needs first (#341).
+# Fail-open: without the lib, the bare command — the pre-#341 hint.
+# shellcheck source=lib/cleanup_hint.sh
+if [ -f "$_SCRIPT_DIR/lib/cleanup_hint.sh" ]; then
+  # shellcheck disable=SC1091
+  source "$_SCRIPT_DIR/lib/cleanup_hint.sh"
+else
+  cleanup_hint() { printf 'run /tcs-git-helpers:git-audit --cleanup\n'; }
+fi
+
 # Fail-open wrapper: any unexpected error exits 0 with no output.
 trap 'exit 0' ERR
 
@@ -138,12 +148,15 @@ if [ -n "$stale_rows" ]; then
 fi
 
 # ----------------------------------------------------------------------
-# 7. Cleanup suggestion when stale-count > 0
+# 7. Cleanup suggestion when stale-count > 0. git-audit --cleanup refuses
+# while the hook bundle is out of date, so the hint names that update first
+# (#341).
 # ----------------------------------------------------------------------
 
+repo_top="$(git rev-parse --show-toplevel 2>/dev/null || true)"
 cleanup_seg=""
 if [ "$stale_count" -gt 0 ]; then
-  cleanup_seg=" • run /tcs-git-helpers:git-audit --cleanup"
+  cleanup_seg=" • $(cleanup_hint "$repo_top" "$_SCRIPT_DIR/..")"
 fi
 
 # ----------------------------------------------------------------------
@@ -151,7 +164,6 @@ fi
 # ----------------------------------------------------------------------
 
 setup_seg=""
-repo_top="$(git rev-parse --show-toplevel 2>/dev/null || true)"
 if [ -n "$repo_top" ] && [ ! -d "$repo_top/.githooks" ]; then
   setup_seg=" • run /tcs-git-helpers:git-setup"
 fi
diff --git a/plugins/tcs-git-helpers/skills/git-setup/SKILL.md b/plugins/tcs-git-helpers/skills/git-setup/SKILL.md
index a5afd144..3f89b1c7 100644
--- a/plugins/tcs-git-helpers/skills/git-setup/SKILL.md
+++ b/plugins/tcs-git-helpers/skills/git-setup/SKILL.md
@@ -65,6 +65,7 @@ Spec refs:
 **Always:**
 - Acquire `<repo>/.githooks/.setup.lock` via `lib/lock.sh acquire` BEFORE any write. Reclaim stale locks (>5 min OR dead PID) automatically.
 - Run `lib/detect_conflicts.sh` BEFORE `lib/install_files.sh`. Branch on the exit code: 0 = clean install or up-to-date noop; 2 = abort with reference doc; 3 = conflict (per-file diff / `--update` flow); 4 = warn + confirm.
+- Before any write to `.githooks/`, move off the default or a protected branch (step 3b), `--update` included.
 - Wrap every filesystem write to `.githooks/*` and `.git/config` in a subshell that exports `TCS_GIT_HELPERS_SETUP_ACTIVE=1` (ADR-11). The skill's `lib/install_files.sh` already does this — call it directly rather than re-implementing.
 - Print a structured summary listing what was copied, the configured `core.hooksPath`, and any conflicts/warnings encountered (M10 AC1).
 - For `--with-gha`: call `lib/with_gha.sh` after the core install completes successfully.
@@ -124,6 +125,16 @@ Per ADR-10 + sandbox-and-git-config.md:
 - **Claude invoking:** Print the conflict summary and the planned actions. Wait for user `y`/`yes` confirmation in chat before proceeding past any non-`OK` finding. The Bash hook `protect-git-internals.sh` denies the actual write anyway unless the sentinel is set, so confirmation is procedural — but the skill must not act surprised when the hook denies an unprompted Edit/Write call.
 - **Marcus invoking directly:** Same prompt; Marcus types the response.
 
+### 3b. Put the install on its own branch
+
+Only when step 4 will write files, so a noop, an abort or a declined conflict leaves no empty branch. The setup output belongs in its own pull request, and `pre-commit` refuses commits on a protected branch:
+
+- On the default or a protected branch (`TCS_PROTECTED_BRANCHES`), no tracked changes: `git switch -c chore/git-hooks-<plugin version>` (from `plugin.json`; add `-2` if taken). Untracked files (`.setup.lock`) don't count.
+- Same, with tracked changes: stop and ask, because they would move onto the new branch.
+- On any other branch: ask whether to install there or on a new `chore/git-hooks-<plugin version>`.
+
+Run `git switch -c` as its own Bash call, because chained the sandbox can leave it half-done; confirm with `git branch --show-current`.
+
 ### 4. (Subshell) install hooks
 
 ```bash
@@ -166,18 +177,13 @@ Copies `templates/github-actions/pr-title-check.yml` into `<repo>/.github/workfl
 "${CLAUDE_PLUGIN_ROOT}/skills/git-setup/lib/with_branch_protection.sh"
 ```
 
-Applies the ADR-12 single-coder branch-protection preset to the repo's default branch via `gh api PUT /repos/:owner/:repo/branches/<default>/protection`. Behavior:
-
-- **Pre-flight scope check.** Requires `repo` scope; warns (but proceeds with confirm) on excessive scopes such as `admin:org` or `delete_repo`. Cites `references/gh-token-hygiene.md` in both the missing-scope abort and the excessive-scope warning.
-- **Plan + confirm.** Prints the planned ruleset and waits for `y`/`yes` before writing. Set `TCS_BP_YES=1` to skip the prompt for non-interactive use (e.g. scripted setup).
-- **Idempotent.** If the existing protection on the default branch already matches the preset, the helper exits 0 with an "already up to date" message and issues no `PUT`. Re-running is safe.
-- **Best-effort `delete_branch_on_merge`.** PATCHes the repo setting to enable auto-delete on merge; failure is non-fatal (logged, helper continues).
-- **Failure mode.** If `gh api` fails (network error, auth error, rate-limit, 422), the helper exits non-zero. The surrounding setup state — installed `.githooks/*` files, `core.hooksPath = .githooks`, and any `--with-gha` workflow already copied — is **not** rolled back. Marcus reviews the error, fixes the underlying issue (re-auth, scope upgrade, network), and re-runs `--with-branch-protection` on its own.
+Applies the ADR-12 single-coder preset to the default branch via `gh api`. The helper requires `repo` scope and warns on excessive ones (`references/gh-token-hygiene.md`), prints the plan and waits for `yes` (`TCS_BP_YES=1` skips the prompt), is a no-op when protection already matches, and enables `delete_branch_on_merge` best-effort. When `gh api` fails it exits non-zero and rolls nothing back: the hooks, `core.hooksPath` and any `--with-gha` workflow stay. Fix the cause (auth, scope, network) and re-run `--with-branch-protection` on its own.
 
 ### 7. Print summary + release lock
 
 Always print a structured summary listing:
 
+- The branch the files are on (step 3b), and the next steps: commit there, push, open a pull request.
 - Files copied (with destination paths).
 - `core.hooksPath` value.
 - Sandbox git settings: applied, already up to date, or declined.
diff --git a/plugins/tcs-git-helpers/tests/bats/lib_cleanup_hint.bats b/plugins/tcs-git-helpers/tests/bats/lib_cleanup_hint.bats
new file mode 100644
index 00000000..c039af23
--- /dev/null
+++ b/plugins/tcs-git-helpers/tests/bats/lib_cleanup_hint.bats
@@ -0,0 +1,70 @@
+#!/usr/bin/env bats
+#
+# tests/bats/lib_cleanup_hint.bats
+#
+# cleanup_hint (#341): the stale-branch cleanup hint names the step that
+# git-audit --cleanup needs first, by the same marker comparison as its
+# drift gate. Every variant ends in the cleanup command itself.
+
+load 'lib/helpers'
+
+setup() {
+  PLUGIN_ROOT="$(cd "${BATS_TEST_FILENAME%/*}/../.." && pwd)"
+  LIB="$PLUGIN_ROOT/scripts/lib/cleanup_hint.sh"
+  # A fake plugin root whose shipped marker is fixed at h16.
+  FAKE_PLUGIN="$BATS_TEST_TMPDIR/plugin"
+  mkdir -p "$FAKE_PLUGIN/templates/githooks"
+  printf 'h16\n' > "$FAKE_PLUGIN/templates/githooks/tcs-git-helpers-version"
+  REPO="$BATS_TEST_TMPDIR/repo"
+  mkdir -p "$REPO/.githooks"
+}
+
+_hint() {
+  run bash -c '. "$1"; cleanup_hint "$2" "$3"' _ "$LIB" "$REPO" "$1"
+}
+
+_installed() { printf '%s\n' "$1" > "$REPO/.githooks/tcs-git-helpers-version"; }
+
+@test "hooks current: the bare cleanup command" {
+  _installed h16
+  _hint "$FAKE_PLUGIN"
+  [ "$status" -eq 0 ]
+  [ "$output" = "run /tcs-git-helpers:git-audit --cleanup" ]
+}
+
+@test "hooks older: update the hooks first, then clean up" {
+  _installed h15
+  _hint "$FAKE_PLUGIN"
+  [ "$output" = "update the hooks first (/tcs-git-helpers:git-setup --update), then run /tcs-git-helpers:git-audit --cleanup" ]
+}
+
+@test "hooks newer: update the plugin first, never git-setup" {
+  _installed h17
+  _hint "$FAKE_PLUGIN"
+  _has "$output" "update the tcs-git-helpers plugin first (/plugin, then /reload-plugins), then run /tcs-git-helpers:git-audit --cleanup"
+  _lacks "$output" "git-setup"
+}
+
+@test "a two-digit marker compares numerically (h9 is older than h16)" {
+  _installed h9
+  _hint "$FAKE_PLUGIN"
+  _has "$output" "update the hooks first"
+}
+
+@test "an unparsable marker reads as older" {
+  _installed v2
+  _hint "$FAKE_PLUGIN"
+  _has "$output" "update the hooks first"
+}
+
+@test "hooks not installed: install first, then clean up" {
+  _hint "$FAKE_PLUGIN"
+  [ "$output" = "install the hooks first (/tcs-git-helpers:git-setup), then run /tcs-git-helpers:git-audit --cleanup" ]
+}
+
+@test "unreadable plugin marker fails open to the bare command" {
+  _installed h15
+  _hint "$BATS_TEST_TMPDIR/no-such-plugin"
+  [ "$status" -eq 0 ]
+  [ "$output" = "run /tcs-git-helpers:git-audit --cleanup" ]
+}
diff --git a/plugins/tcs-git-helpers/tests/bats/nudge-hook.bats b/plugins/tcs-git-helpers/tests/bats/nudge-hook.bats
index 32e599e5..4f2fcda2 100644
--- a/plugins/tcs-git-helpers/tests/bats/nudge-hook.bats
+++ b/plugins/tcs-git-helpers/tests/bats/nudge-hook.bats
@@ -143,6 +143,18 @@ _assert_stderr_empty() {
   _assert_stderr_contains "stale-branch-cleanup.md"
 }
 
+@test "gh pr merge with older hooks names the hook update before the cleanup (#341)" {
+  local repo="$BATS_TEST_TMPDIR/repo"
+  git init -q "$repo"
+  mkdir -p "$repo/.githooks"
+  printf 'h1\n' > "$repo/.githooks/tcs-git-helpers-version"
+  local input
+  input=$(jq -n '{tool_name:"Bash", tool_input:{command:"gh pr merge --squash"}}')
+  run --separate-stderr bash -c 'cd "$1" && printf "%s" "$2" | bash "$3"' _ "$repo" "$input" "$HOOK"
+  [ "$status" -eq 0 ]
+  _assert_stderr_contains "update the hooks first (/tcs-git-helpers:git-setup --update), then run /tcs-git-helpers:git-audit --cleanup"
+}
+
 # ----------------------------------------------------------------------
 # Trigger map — AC4 (verify-history)
 # ----------------------------------------------------------------------
diff --git a/plugins/tcs-git-helpers/tests/bats/session-start-brief.bats b/plugins/tcs-git-helpers/tests/bats/session-start-brief.bats
index f1450f2b..fceeac04 100644
--- a/plugins/tcs-git-helpers/tests/bats/session-start-brief.bats
+++ b/plugins/tcs-git-helpers/tests/bats/session-start-brief.bats
@@ -144,6 +144,9 @@ _install_githooks_at() {
     } > "$TEST_REPO/.githooks/$h"
     chmod +x "$TEST_REPO/.githooks/$h"
   done
+  # The bundle marker git-audit's drift gate reads: current unless a test
+  # overwrites it (#341).
+  cp "$PLUGIN_ROOT/templates/githooks/tcs-git-helpers-version" "$TEST_REPO/.githooks/"
 }
 
 # Install .githooks/ at the plugin.json current version → silences drift_seg.
@@ -369,6 +372,30 @@ _run_hook() {
   printf '%s' "$output" | grep -q "run /tcs-git-helpers:git-audit --cleanup"
 }
 
+@test "cleanup hint with older hooks names the hook update first (#341)" {
+  _install_githooks_current
+  printf 'h1\n' > "$TEST_REPO/.githooks/tcs-git-helpers-version"
+  _create_branches feat/old-thing
+  _write_test_cache "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "feat/old-thing	38	2026-04-12T10:00:00Z"
+
+  _run_hook
+
+  [ "$status" -eq 0 ]
+  _has "$output" "update the hooks first (/tcs-git-helpers:git-setup --update), then run /tcs-git-helpers:git-audit --cleanup"
+}
+
+@test "cleanup hint with current hooks is the bare command (#341)" {
+  _install_githooks_current
+  _create_branches feat/old-thing
+  _write_test_cache "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "feat/old-thing	38	2026-04-12T10:00:00Z"
+
+  _run_hook
+
+  [ "$status" -eq 0 ]
+  _has "$output" "run /tcs-git-helpers:git-audit --cleanup"
+  _lacks "$output" "first ("
+}
+
 # ----------------------------------------------------------------------
 # Test 8: JSON output parses cleanly
 # ----------------------------------------------------------------------
diff --git a/plugins/tcs-git-helpers/tests/python/test_git_status_audit.py b/plugins/tcs-git-helpers/tests/python/test_git_status_audit.py
index cda9af49..6dc8f9e1 100644
--- a/plugins/tcs-git-helpers/tests/python/test_git_status_audit.py
+++ b/plugins/tcs-git-helpers/tests/python/test_git_status_audit.py
@@ -2013,3 +2013,54 @@ class TestDriftGateAllModes:
 
         assert exc_info.value.code == 1
         assert "hooks not installed" in "\n".join(stderr_lines)
+
+
+# ===========================================================================
+# #341: the drift gate says what to do first, then to re-run the command
+# ===========================================================================
+
+class TestDriftGateNextStep:
+    """
+    A user who ran /tcs-git-helpers:git-audit --cleanup on a repo with an
+    outdated hook bundle was told only to update. The message now names the
+    update that fits the direction of the drift and says to re-run the
+    command afterwards. Hooks newer than the plugin need a plugin update:
+    git-setup refuses to downgrade them (#221).
+    """
+
+    def _gate(self, gsa, monkeypatch, status_name, installed):
+        gsa._ensure_drift_check_loaded()
+        dc = gsa._drift_check_mod
+        result = dc.DriftResult(status=dc.DriftStatus[status_name], installed_version=installed)
+        monkeypatch.setattr(gsa, "check_hook_bundle", lambda rp, ver: result)
+        monkeypatch.setattr(gsa, "EXPECTED_HOOK_BUNDLE_VERSION", "h16")
+        with pytest.raises(SystemExit) as exc_info:
+            gsa._drift_gate("/fake/repo", silent=False)
+        assert exc_info.value.code == 1
+
+    def test_older_hooks_name_the_update_then_the_rerun(self, gsa, monkeypatch, capsys):
+        self._gate(gsa, monkeypatch, "DRIFT", "h15")
+        err = capsys.readouterr().err
+        assert "installed hooks are h15" in err
+        assert "/tcs-git-helpers:git-setup --update" in err
+        assert "then run this command again" in err
+
+    def test_newer_hooks_name_a_plugin_update_not_git_setup(self, gsa, monkeypatch, capsys):
+        self._gate(gsa, monkeypatch, "DRIFT", "h17")
+        err = capsys.readouterr().err
+        assert "newer than this plugin" in err
+        assert "update the tcs-git-helpers plugin" in err
+        assert "git-setup" not in err
+        assert "then run this command again" in err
+
+    def test_unparsable_marker_reads_as_older(self, gsa, monkeypatch, capsys):
+        self._gate(gsa, monkeypatch, "DRIFT", "v2")
+        err = capsys.readouterr().err
+        assert "/tcs-git-helpers:git-setup --update" in err
+
+    def test_missing_hooks_name_the_install_then_the_rerun(self, gsa, monkeypatch, capsys):
+        self._gate(gsa, monkeypatch, "MISSING", None)
+        err = capsys.readouterr().err
+        assert "hooks not installed" in err
+        assert "/tcs-git-helpers:git-setup" in err
+        assert "then run this command again" in err

## Context

### plugins/tcs-git-helpers/README.md (lines 1-57)

     1	# tcs-git-helpers Plugin
     2	
     3	Git workflow discipline for Claude Code — machine-enforces the recurring git mistakes Claude makes across repos: pushes to closed PRs, branches off unfinished work, squash-merge resume, destructive ops, worktree-exit data loss, and more.
     4	
     5	See [CHANGELOG.md](CHANGELOG.md) for version history. Hooks load natively from `hooks/hooks.json` via Claude Code's plugin system — no manual installation step.
     6	
     7	Claude has no persistent memory across sessions and reflexively reproduces a small set of expensive git mistakes. This plugin closes that loop with structured `permissionDecision: deny` denials, granular single-shot overrides, audit logging, and reference docs cited from the denial messages themselves.
     8	
     9	## Skills
    10	
    11	| Skill | Description |
    12	|-------|-------------|
    13	| `/tcs-git-helpers:git-setup` | Per-repo install — on the default branch it first creates `chore/git-hooks-<version>`, then writes `.githooks/`, sets `core.hooksPath`, detects and aborts on Husky/lefthook/pre-commit/simple-git-hooks conflicts. Offers sandbox-compatible git settings for `.claude/settings.json` (see below). Optional `--with-branch-protection` (GitHub single-coder preset) and `--with-gha` (PR-title check workflow). |
    14	| `/tcs-git-helpers:git-audit` | Per-repo health check — branch state, stale-merged branches, override audit. `--cleanup` to interactively delete stale branches (with outdated hooks it names the update to run first); `--overrides` to review recent override consumption events. |
    15	
    16	## Hooks
    17	
    18	Hooks are **natively loaded** by Claude Code from `hooks/hooks.json` when the plugin is enabled. No installation step required.
    19	
    20	| Event | Script | Purpose |
    21	|-------|--------|---------|
    22	| `PreToolUse(Bash)` | `block-bad-git-ops.sh` | Deny 14+ destructive git/gh patterns: push to closed PR, branch from unfinished work, squash-merge resume, `reset --hard`, `clean -f`, `branch -D`, `--force` (without `--force-with-lease`), `--no-verify`, `stash drop/clear`, `reflog expire`, `checkout .`, `restore --worktree`, `push --delete`, `core.hooksPath` overrides; `gh pr merge` while review findings are open (see below); a git command that writes `.git/config` chained in one call while the sandbox template is applied |
    23	| `PreToolUse(Edit\|Write\|NotebookEdit)` | `pre-edit-branch-check.sh` | Block edits to `main`/`master` unless the path is in `.gitignore` |
    24	| `PreToolUse(Edit\|Write\|NotebookEdit)` | `protect-git-internals.sh` | Block edits to `.git/` internals |
    25	| `PreToolUse(Bash)`, `PreToolUse(Edit\|Write\|NotebookEdit)` | `ask-guard.sh` | Opt-in: ask before a command or write that matches `.githooks/ask-guard.conf` (terraform apply, migrations, IAM); off without the file |
    26	| `PreToolUse(ExitWorktree)` | `worktree-exit-guard.sh` | Four-check guard before worktree exit — uncommitted, untracked, unmerged, unpushed |
    27	| `PostToolUse(Bash)` | `nudge-hook.sh` | Soft, success-only nudges after `git checkout -b`, `gh pr create`, first `git push -u`, `gh pr merge`, `git rebase`, `git stash pop` (60s same-nudge dedup) |
    28	| `SessionStart` | `session-start-brief.sh` | One-line branch awareness brief — branch, working-tree state, ahead/behind, stale-merged count (cached rows whose branch still exists locally, ≤300ms p99, no `gh` calls) |
    29	
    30	### When a guard itself fails
    31	
    32	A hook that crashes, times out or cannot start normally lets the tool call through. The Edit/Write
    33	guards and the worktree-exit guard (`pre-edit-branch-check.sh`, `protect-git-internals.sh`,
    34	`worktree-exit-guard.sh`) set `onFailure: "block"` instead, so a broken guard denies the edit
    35	rather than silently disappearing (Claude Code 2.1.295 or later). `block-bad-git-ops.sh` stays
    36	fail-open: it runs on every Bash call, and a crash there would otherwise lock Bash, the tool you
    37	need to repair it. If a guard keeps blocking because it fails, disable the plugin with `/plugin`
    38	and report the error; `CLAUDE_ALLOW_*` overrides cannot help, since the script never gets that far.
    39	
    40	### Asking before irreversible actions
    41	
    42	`ask-guard.sh` makes Claude Code ask you before a Bash command or a file write that matches a rule in
    43	`.githooks/ask-guard.conf`: `terraform apply`, `pulumi up`, `kubectl delete`, `prisma migrate deploy`,
    44	`aws iam …`, edits to `*.tf` or `migrations/`. It asks, never denies, and does nothing until you create the
    45	file. `git-setup` installs `.githooks/ask-guard.conf.example` with those rules commented out:
    46	
    47	```
    48	cp .githooks/ask-guard.conf.example .githooks/ask-guard.conf   # then uncomment what you need
    49	```
    50	
    51	Quoted mentions (`echo "terraform apply"`) do not match. `CLAUDE_ALLOW_ASK_<NAME>=1` skips one prompt and
    52	is audited. The agent cannot edit the file, since `.githooks/` is protected. Format and regex rules:
    53	[ask-guard.md](references/ask-guard.md).
    54	
    55	### Merging with open review findings
    56	
    57	Before `gh pr merge` (or `gh api -X PUT …/pulls/N/merge`) runs, `block-bad-git-ops.sh` asks

### plugins/tcs-git-helpers/scripts/git_status_audit.py (lines 1-172)

     1	#!/usr/bin/env python3
     2	"""
     3	git_status_audit.py — backend for /tcs-git-helpers:git-audit
     4	
     5	Four modes:
     6	  --brief      One-line repo state summary (no gh calls; reads cache + git).
     7	  --cleanup    List stale-merged branches; prompt for deletion (interactive).
     8	  --json       Emit current stale-branch cache as JSON to stdout.
     9	  --overrides  Print last N override audit events for the current repo.
    10	
    11	Pure stdlib. No third-party imports. Python 3.9+.
    12	
    13	Spec refs:
    14	  SDD §Building Block View — git_status_audit.py
    15	  SDD §Cache Schemas (TSV+JSON)
    16	  SDD §Audit Log Schema (overrides.jsonl)
    17	  SDD §Brief Output Layout / §Status output structure
    18	  PRD M4, M6, M12 acceptance criteria
    19	  ADR-2 (Python only for this file), ADR-4 (both TSV+JSON atomically)
    20	  research/integration.md §2 (batched gh pr list)
    21	"""
    22	from __future__ import annotations
    23	
    24	import argparse
    25	import hashlib
    26	import importlib.util
    27	import json
    28	import os
    29	import re
    30	import subprocess
    31	import sys
    32	from datetime import datetime, timezone
    33	from pathlib import Path
    34	
    35	
    36	# ---------------------------------------------------------------------------
    37	# Constants
    38	# ---------------------------------------------------------------------------
    39	
    40	# Protected branch names for the --brief warning marker.
    41	# The bash hot-path reads from .githooks/.config TCS_PROTECTED_BRANCHES;
    42	# for Python we use a hardcoded default. (ADR decision: simpler for v1.)
    43	PROTECTED_BRANCHES: frozenset[str] = frozenset(["main", "master", "production", "release"])
    44	
    45	# Expected hook bundle version — single source of truth (ADR-2).
    46	# Read from the plugin's own template file at module startup.
    47	_VERSION_FILE = (
    48	    Path(__file__).parent.parent / "templates" / "githooks" / "tcs-git-helpers-version"
    49	)
    50	EXPECTED_HOOK_BUNDLE_VERSION: str = (
    51	    _VERSION_FILE.read_text().strip() if _VERSION_FILE.exists() else "h1"
    52	)
    53	
    54	
    55	# ---------------------------------------------------------------------------
    56	# drift_check module — loaded dynamically (not installed as a package)
    57	# ---------------------------------------------------------------------------
    58	
    59	def _load_drift_check():
    60	    """Load scripts/lib/drift_check.py via importlib. Returns the module."""
    61	    lib_path = Path(__file__).parent / "lib" / "drift_check.py"
    62	    spec = importlib.util.spec_from_file_location("_tcs_drift_check", lib_path)
    63	    mod = importlib.util.module_from_spec(spec)
    64	    sys.modules["_tcs_drift_check"] = mod
    65	    try:
    66	        spec.loader.exec_module(mod)
    67	    except Exception:
    68	        del sys.modules["_tcs_drift_check"]
    69	        raise
    70	    return mod
    71	
    72	
    73	_drift_check_mod = None
    74	check_hook_bundle = None
    75	DriftStatus = None
    76	
    77	
    78	def _drift_gate(repo_path: str, *, silent: bool):
    79	    """
    80	    Centralized drift check for hook-state-dependent commands.
    81	
    82	    When silent=False (default for user-invoked commands): print stderr
    83	    drift message and sys.exit(1) on MISSING/DRIFT; otherwise return result.
    84	
    85	    When silent=True (used by cmd_brief — CON-5: SessionStart is not the
    86	    drift surface): return the result without printing or exiting. Caller
    87	    handles fall-open behavior.
    88	    """
    89	    _ensure_drift_check_loaded()
    90	    drift = check_hook_bundle(Path(repo_path), EXPECTED_HOOK_BUNDLE_VERSION)
    91	    if silent:
    92	        return drift
    93	    # #341: name the step that unblocks the command, then the re-run.
    94	    if drift.status.value == "MISSING":
    95	        print(
    96	            "tcs-git-helpers: hooks not installed in this repo. "
    97	            "Run /tcs-git-helpers:git-setup to install, then run this command again.",
    98	            file=sys.stderr,
    99	        )
   100	        sys.exit(1)
   101	    if drift.status.value == "DRIFT":
   102	        installed = drift.installed_version
   103	        if _bundle_marker_newer(installed, EXPECTED_HOOK_BUNDLE_VERSION):
   104	            # git-setup refuses to downgrade hooks (#221): the plugin is stale.
   105	            step = (
   106	                "These hooks are newer than this plugin: update the tcs-git-helpers "
   107	                "plugin (/plugin, then /reload-plugins), then run this command again."
   108	            )
   109	        else:
   110	            step = "Run /tcs-git-helpers:git-setup --update, then run this command again."
   111	        print(
   112	            f"tcs-git-helpers: installed hooks are {installed}; "
   113	            f"this command needs {EXPECTED_HOOK_BUNDLE_VERSION}. {step}",
   114	            file=sys.stderr,
   115	        )
   116	        sys.exit(1)
   117	    return drift
   118	
   119	
   120	def _bundle_marker_newer(installed: str | None, expected: str) -> bool:
   121	    """True when hook bundle marker `installed` (e.g. "h17") is newer than
   122	    `expected` ("h16"). Anything not of the form h<digits> is not newer, so
   123	    the caller falls back to the git-setup advice."""
   124	    pattern = re.compile(r"h([0-9]+)", re.ASCII)
   125	    a = pattern.fullmatch(installed or "")
   126	    b = pattern.fullmatch(expected)
   127	    return bool(a and b) and int(a.group(1)) > int(b.group(1))
   128	
   129	
   130	def _ensure_drift_check_loaded() -> None:
   131	    """Load drift_check.py module on demand. Raise SystemExit with a clear message
   132	    if the file is missing or fails to load, since drift-dependent commands cannot
   133	    function without it."""
   134	    global _drift_check_mod, check_hook_bundle, DriftStatus
   135	    if _drift_check_mod is not None:
   136	        return
   137	    # check_hook_bundle may already be set (e.g. patched by tests) — respect that.
   138	    if check_hook_bundle is not None:
   139	        return
   140	    try:
   141	        _drift_check_mod = _load_drift_check()
   142	        check_hook_bundle = _drift_check_mod.check_hook_bundle
   143	        DriftStatus = _drift_check_mod.DriftStatus
   144	    except FileNotFoundError as e:
   145	        print(
   146	            f"[tcs-git-helpers] ERROR: drift_check.py not found ({e}). Reinstall plugin.",
   147	            file=sys.stderr,
   148	        )
   149	        sys.exit(2)
   150	
   151	
   152	# ---------------------------------------------------------------------------
   153	# Path helpers
   154	# ---------------------------------------------------------------------------
   155	
   156	def _plugin_data_dir(override: Path | None = None) -> Path:
   157	    """
   158	    Resolve this repo's plugin data directory.
   159	
   160	    The canonical rule, shared with lib/plugin_data.sh and the installed
   161	    lib-bundle.sh: CLAUDE_PLUGIN_DATA when the harness set it, otherwise the
   162	    same shape reconstructed from $HOME and the repo basename. Falling back
   163	    anywhere else puts the reader in a different directory from the hook that
   164	    writes the cache, which shows up as stale data rather than as an error.
   165	
   166	    tests/bats/cache-path-parity.bats asserts this agrees with the shell copies.
   167	    """
   168	    if override is not None:
   169	        return override
   170	    raw = os.environ.get("CLAUDE_PLUGIN_DATA")
   171	    if raw:
   172	        return Path(raw)

### plugins/tcs-git-helpers/scripts/nudge-hook.sh (lines 191-265)

   191	# forms like `cd foo && git checkout -b x` are caught without tokenization,
   192	# while a git-op literal quoted inside another command's argument — or sitting
   193	# in a heredoc body — does not fire a spurious nudge (issue #23).
   194	#
   195	# Rule ordering (tie-break comment):
   196	#   verify-base is checked before verify-pr-title because `git push -u` and
   197	#   `git checkout -b` could theoretically appear in the same compound
   198	#   command; the new-branch signal is higher priority (user just created a
   199	#   branch — verify base is the most urgent nudge). All other rules are
   200	#   mutually exclusive in practice.
   201	
   202	_CMD_CLAUSES="$(_clausify "$CMD")"
   203	
   204	# AC1: git checkout -b <name> | git switch -c <name>
   205	if _match_clauses "$_CMD_CLAUSES" "$_GIT_CMD"'(checkout[[:space:]]+-b|switch[[:space:]]+-c)[[:space:]]+[^[:space:]]+'; then
   206	  _emit_nudge "verify-base" \
   207	    "new branch — verify the base is up-to-date before working" \
   208	    "branch-lifecycle.md"
   209	  exit 0
   210	fi
   211	
   212	# AC2a: gh pr create
   213	# S1 fix: ([[:space:]]|$) instead of [[:>:]] — avoids matching gh pr create-draft
   214	# (hypothetical non-standard subcommand); [[:>:]] matches before any non-word char
   215	# including '-', which would be a false positive.
   216	if _match_clauses "$_CMD_CLAUSES" 'gh[[:space:]]+pr[[:space:]]+create([[:space:]]|$)'; then
   217	  _emit_nudge "verify-pr-title" \
   218	    "confirm the PR title matches Conventional Commits (squash-merge implication)" \
   219	    "pr-vs-commit-messages.md"
   220	  exit 0
   221	fi
   222	
   223	# AC2b: git push -u <remote> <branch>  (first push — new PR signal)
   224	if _match_clauses "$_CMD_CLAUSES" "$_GIT_CMD"'push[[:space:]]+(.*[[:space:]]+)?-u[[:space:]]+[^[:space:]]+[[:space:]]+[^[:space:]]+'; then
   225	  _emit_nudge "verify-pr-title" \
   226	    "confirm the PR title matches Conventional Commits (squash-merge implication)" \
   227	    "pr-vs-commit-messages.md"
   228	  exit 0
   229	fi
   230	
   231	# AC3: gh pr merge — cleanup-after-merge nudge with stale-branch-cleanup.md ref
   232	# S1 fix: ([[:space:]]|$) instead of [[:>:]] — avoids matching gh pr merge-queue.
   233	if _match_clauses "$_CMD_CLAUSES" 'gh[[:space:]]+pr[[:space:]]+merge([[:space:]]|$)'; then
   234	  # #341: git-audit --cleanup refuses while the hook bundle is out of date,
   235	  # so the hint names that update first. Loaded here only, fail-open.
   236	  _cleanup_step="run /tcs-git-helpers:git-audit --cleanup"
   237	  # shellcheck source=./lib/cleanup_hint.sh disable=SC1091
   238	  if . "$_LIB_DIR/cleanup_hint.sh" 2>/dev/null; then
   239	    _cleanup_step="$(cleanup_hint "$(git rev-parse --show-toplevel 2>/dev/null || true)" \
   240	      "$_LIB_DIR/../..")" || _cleanup_step="run /tcs-git-helpers:git-audit --cleanup"
   241	  fi
   242	  _emit_nudge "cleanup-after-merge" \
   243	    "PR merged — ${_cleanup_step} to surface stale branches" \
   244	    "stale-branch-cleanup.md"
   245	  exit 0
   246	fi
   247	
   248	# AC4: git rebase (any variant)
   249	if _match_clauses "$_CMD_CLAUSES" "$_GIT_CMD"'rebase([^[:alnum:]_]|$)'; then
   250	  _emit_nudge "verify-history" \
   251	    "rebase complete — verify history with git log --oneline -10" \
   252	    "rebase-vs-merge.md"
   253	  exit 0
   254	fi
   255	
   256	# AC5: git stash pop
   257	if _match_clauses "$_CMD_CLAUSES" "$_GIT_CMD"'stash[[:space:]]+pop([^[:alnum:]_]|$)'; then
   258	  _emit_nudge "verify-orig-cleanup" \
   259	    "stash pop — verify .orig file cleanup" \
   260	    "working-tree-hygiene.md"
   261	  exit 0
   262	fi
   263	
   264	# No rule matched — silent exit (AC6 unrecognized command path).
   265	exit 0

### plugins/tcs-git-helpers/scripts/session-start-brief.sh (lines 40-209)

    40	#   CON-2: p99 < 300ms; hot path: 3 git calls + 1 TSV read + format. Section 8c
    41	#          adds one file test; only a repo holding a patterns manifest also pays
    42	#          for a python3 start (151-286ms first exec on macOS), so the manifest
    43	#          test comes first
    44	#   CON-4: fail-open — never block session; exit 0 always
    45	#   ADR-4: TSV parsed via grep/wc/head (no jq)
    46	#   AC4: NO gh invocations
    47	#
    48	# SessionStart hook contract:
    49	#   - stdin: JSON event payload (ignored — no data needed)
    50	#   - stdout: JSON object as documented above, OR empty when idle
    51	#   - stderr: empty
    52	#   - exit: always 0 (fail-open)
    53	#
    54	# shellcheck shell=bash
    55	
    56	set -uo pipefail
    57	
    58	# Resolve script directory for relative lib sourcing.
    59	_SCRIPT_DIR="$(cd "$(dirname "$0")" 2>/dev/null && pwd)"
    60	
    61	# Source cache library — exposes _read_stale_cache_tsv (only function we
    62	# still call after the v2.2.2 cleanup; _stale_tsv_path was used by the
    63	# cache-age suffix that no longer ships).
    64	# Fail-open: if the lib is missing, treat stale-count as 0 and continue.
    65	# shellcheck source=lib/cache.sh
    66	if [ -f "$_SCRIPT_DIR/lib/cache.sh" ]; then
    67	  # shellcheck disable=SC1091
    68	  source "$_SCRIPT_DIR/lib/cache.sh"
    69	else
    70	  _read_stale_cache_tsv() { return 0; }
    71	fi
    72	
    73	# Version ordering for the drift hint. Fail-open: without the lib, every
    74	# mismatch reads as "hooks older" — the pre-#221 advice.
    75	# shellcheck source=lib/version.sh
    76	if [ -f "$_SCRIPT_DIR/lib/version.sh" ]; then
    77	  # shellcheck disable=SC1091
    78	  source "$_SCRIPT_DIR/lib/version.sh"
    79	else
    80	  _version_newer() { return 1; }
    81	fi
    82	
    83	# Cleanup hint that names the update git-audit --cleanup needs first (#341).
    84	# Fail-open: without the lib, the bare command — the pre-#341 hint.
    85	# shellcheck source=lib/cleanup_hint.sh
    86	if [ -f "$_SCRIPT_DIR/lib/cleanup_hint.sh" ]; then
    87	  # shellcheck disable=SC1091
    88	  source "$_SCRIPT_DIR/lib/cleanup_hint.sh"
    89	else
    90	  cleanup_hint() { printf 'run /tcs-git-helpers:git-audit --cleanup\n'; }
    91	fi
    92	
    93	# Fail-open wrapper: any unexpected error exits 0 with no output.
    94	trap 'exit 0' ERR
    95	
    96	# ----------------------------------------------------------------------
    97	# 1. Verify we are inside a git repository. Exit 0 silently if not.
    98	# ----------------------------------------------------------------------
    99	
   100	if ! git rev-parse --git-dir >/dev/null 2>&1; then
   101	  exit 0
   102	fi
   103	
   104	# ----------------------------------------------------------------------
   105	# 2. Branch name (git symbolic-ref --short HEAD ~24ms)
   106	# ----------------------------------------------------------------------
   107	
   108	branch="$(git symbolic-ref --short HEAD 2>/dev/null || true)"
   109	if [ -z "$branch" ]; then
   110	  # Detached HEAD — emit minimal notice and bail.
   111	  printf '[tcs-git-helpers] <detached HEAD>\n'
   112	  exit 0
   113	fi
   114	
   115	# ----------------------------------------------------------------------
   116	# 3-5. Historic info-only segments (warn_prefix, state_seg, ab_seg) were
   117	# removed in v2.2.2 — they were rendered into a plain-stdout brief that
   118	# never reached the user (SessionStart stdout goes to Claude only). The
   119	# user-visible nudge for protected branches now lives in section 9b's
   120	# additionalContext path. Working-tree state and ahead/behind status are
   121	# already in Claude's gitStatus env, so duplicating them here added no
   122	# value while costing ~62ms per session start.
   123	# ----------------------------------------------------------------------
   124	
   125	# ----------------------------------------------------------------------
   126	# 6. Stale-merged count (TSV read ~3ms). Used by section 7 to decide
   127	# whether to surface a cleanup suggestion. The historic stale_seg/
   128	# staleness_suffix rendering was dropped with the dead info segments
   129	# above — the cache-age suffix never reached the user either, and the
   130	# 0 stale-merged label is non-actionable noise.
   131	# ADR-4: parsed via grep/wc, no jq.
   132	# ----------------------------------------------------------------------
   133	
   134	stale_count=0
   135	stale_rows="$(_read_stale_cache_tsv 2>/dev/null || true)"
   136	# #203: drop rows for branches deleted after the cache write
   137	# (`gh pr merge --delete-branch` pulls first, deletes second).
   138	if [ -n "$stale_rows" ]; then
   139	  stale_rows="$(LOCAL_BRANCHES="$(git for-each-ref refs/heads/ --format='%(refname:short)' 2>/dev/null || true)" \
   140	    awk -F'\t' 'BEGIN { n = split(ENVIRON["LOCAL_BRANCHES"], b, "\n"); for (i = 1; i <= n; i++) live[b[i]] = 1 }
   141	                ($1 in live)' <<EOF
   142	$stale_rows
   143	EOF
   144	)" || stale_rows=""
   145	fi
   146	if [ -n "$stale_rows" ]; then
   147	  stale_count="$(printf '%s\n' "$stale_rows" | wc -l | tr -d '[:space:]')"
   148	fi
   149	
   150	# ----------------------------------------------------------------------
   151	# 7. Cleanup suggestion when stale-count > 0. git-audit --cleanup refuses
   152	# while the hook bundle is out of date, so the hint names that update first
   153	# (#341).
   154	# ----------------------------------------------------------------------
   155	
   156	repo_top="$(git rev-parse --show-toplevel 2>/dev/null || true)"
   157	cleanup_seg=""
   158	if [ "$stale_count" -gt 0 ]; then
   159	  cleanup_seg=" • $(cleanup_hint "$repo_top" "$_SCRIPT_DIR/..")"
   160	fi
   161	
   162	# ----------------------------------------------------------------------
   163	# 8. Setup hint when .githooks/ absent (M4 AC5)
   164	# ----------------------------------------------------------------------
   165	
   166	setup_seg=""
   167	if [ -n "$repo_top" ] && [ ! -d "$repo_top/.githooks" ]; then
   168	  setup_seg=" • run /tcs-git-helpers:git-setup"
   169	fi
   170	
   171	# ----------------------------------------------------------------------
   172	# 8b. Hook version drift hint when .githooks/ present
   173	# Compares the version banner stamped into installed hooks (lines 1–3:
   174	# "# tcs-git-helpers: vX.Y.Z") against the plugin's current .claude-plugin/
   175	# plugin.json version. Fail-open: any missing/unreadable piece → silent skip.
   176	# Mutually exclusive with setup_seg (one fires only when .githooks/ exists,
   177	# the other only when it doesn't).
   178	# ----------------------------------------------------------------------
   179	
   180	drift_seg=""
   181	if [ -n "$repo_top" ] && [ -d "$repo_top/.githooks" ]; then
   182	  _manifest="$_SCRIPT_DIR/../.claude-plugin/plugin.json"
   183	  if [ -r "$_manifest" ]; then
   184	    want_version="$(grep -E '"version"[[:space:]]*:' "$_manifest" 2>/dev/null \
   185	      | head -1 \
   186	      | sed -E 's/.*"version"[[:space:]]*:[[:space:]]*"([^"]+)".*/\1/' || true)"
   187	
   188	    # Banner pattern is "# tcs-git-helpers: <version>" — historically documented
   189	    # as "vX.Y.Z" but install_files.sh currently writes bare "X.Y.Z". Match both.
   190	    found_version=""
   191	    for _h in pre-commit pre-push commit-msg post-merge post-checkout; do
   192	      if [ -r "$repo_top/.githooks/$_h" ]; then
   193	        _marker="$(head -3 "$repo_top/.githooks/$_h" 2>/dev/null \
   194	          | grep -E '^#[[:space:]]*tcs-git-helpers:[[:space:]]*v?[0-9]' \
   195	          | head -1 || true)"
   196	        if [ -n "$_marker" ]; then
   197	          _raw="${_marker##*:}"
   198	          found_version="$(printf '%s' "$_raw" \
   199	            | sed -E 's/^[[:space:]]*v?//;s/[[:space:]]*$//' || true)"
   200	          break
   201	        fi
   202	      fi
   203	    done
   204	
   205	    # Hooks newer than the plugin means the plugin is stale: --update would
   206	    # copy the older templates over them (#221).
   207	    if [ -n "$want_version" ] && [ -n "$found_version" ] \
   208	       && [ "$found_version" != "$want_version" ]; then
   209	      if _version_newer "$found_version" "$want_version"; then

### plugins/tcs-git-helpers/skills/git-setup/SKILL.md (lines 25-224)

    25	  --with-branch-protection   → invoke the branch-protection helper; applies
    26	                                the ADR-12 single-coder preset via `gh api`.
    27	                                Idempotent (re-run is a no-op if protection
    28	                                already matches). Set `TCS_BP_YES=1` to skip
    29	                                the interactive confirm prompt.
    30	}
    31	
    32	ExitCode {
    33	  0  success — hooks installed (or already up to date) and summary printed
    34	  1  fatal — not a git repo / templates missing / unrecoverable IO error
    35	  2  abort — Husky/lefthook/pre-commit/simple-git-hooks/custom hooksPath
    36	            detected (see `references/migrating-from-husky.md`)
    37	  3  conflict — existing .githooks/ without a tcs-git-helpers marker, or
    38	            older marker (use --update or accept per-file diff prompt)
    39	  4  warn — non-.sample files in .git/hooks/ or other soft conditions; the
    40	            skill should ask the user to confirm before proceeding
    41	}
    42	
    43	Sentinel {
    44	  TCS_GIT_HELPERS_SETUP_ACTIVE=1   exported INSIDE a (subshell) only,
    45	                                    bounding its scope per ADR-11. Required
    46	                                    so the protect-git-internals.sh
    47	                                    PreToolUse hook permits writes to
    48	                                    .githooks/* and .git/config.
    49	}
    50	```
    51	
    52	Spec refs:
    53	- PRD §Feature M10 — Plugin distribution + per-repo setup (AC1–AC6)
    54	- PRD §Feature S1 — `--with-branch-protection`
    55	- PRD §Feature S2 — `--with-gha`
    56	- SDD §Skills — `/tcs-git-helpers:git-setup` workflow
    57	- SDD §Cross-Cutting — UI Visualization Guide
    58	- ADR-10 (conflict abort policy: Husky/lefthook/pre-commit/simple-git-hooks)
    59	- ADR-11 (`TCS_GIT_HELPERS_SETUP_ACTIVE` subshell sentinel)
    60	- ADR-12 (single-coder branch-protection preset)
    61	- integration §5 (conflict-detection signatures), §9 (token-scope matrix)
    62	
    63	## Constraints
    64	
    65	**Always:**
    66	- Acquire `<repo>/.githooks/.setup.lock` via `lib/lock.sh acquire` BEFORE any write. Reclaim stale locks (>5 min OR dead PID) automatically.
    67	- Run `lib/detect_conflicts.sh` BEFORE `lib/install_files.sh`. Branch on the exit code: 0 = clean install or up-to-date noop; 2 = abort with reference doc; 3 = conflict (per-file diff / `--update` flow); 4 = warn + confirm.
    68	- Before any write to `.githooks/`, move off the default or a protected branch (step 3b), `--update` included.
    69	- Wrap every filesystem write to `.githooks/*` and `.git/config` in a subshell that exports `TCS_GIT_HELPERS_SETUP_ACTIVE=1` (ADR-11). The skill's `lib/install_files.sh` already does this — call it directly rather than re-implementing.
    70	- Print a structured summary listing what was copied, the configured `core.hooksPath`, and any conflicts/warnings encountered (M10 AC1).
    71	- For `--with-gha`: call `lib/with_gha.sh` after the core install completes successfully.
    72	- For `--with-branch-protection`: call `lib/with_branch_protection.sh`. The helper is idempotent and can be re-run independently of the rest of setup.
    73	- Release the lock via `lib/lock.sh release` on exit, including error paths.
    74	- Cite `references/migrating-from-husky.md` whenever the skill aborts on Husky / lefthook / pre-commit / simple-git-hooks / custom-hooksPath.
    75	
    76	**Never:**
    77	- Auto-commit the installed files. Setup never runs `git add` / `git commit`. Marcus reviews and commits manually (M10 AC5).
    78	- Write outside the documented surface: `<repo>/.githooks/*`, `<repo>/.git/config` (only `core.hooksPath`), (with `--with-gha`) `<repo>/.github/workflows/pr-title-check.yml`, and (after the user confirmed its diff in step 4b) `<repo>/.claude/settings.json`. Anything else requires explicit user confirmation.
    79	- Write `.claude/settings.json` without showing the `--diff` output and getting a yes first. It changes the user's sandbox, so silence is not consent.
    80	- Bypass conflict detection. Even with `--update`, run `lib/detect_conflicts.sh` first so the skill behaves consistently against Husky-mid-migration repos.
    81	- Bypass the lock. Two concurrent setup runs MUST serialize on `.githooks/.setup.lock`.
    82	- Recurse into submodules. List them in the summary but do not enter (M10 AC6).
    83	- Export `TCS_GIT_HELPERS_SETUP_ACTIVE` in the parent shell. Subshell only.
    84	- Run `gh api` directly from this skill's main flow. Branch-protection writes go through `lib/with_branch_protection.sh`.
    85	
    86	## Workflow
    87	
    88	### 1. Acquire the per-repo setup lock
    89	
    90	```bash
    91	"${CLAUDE_PLUGIN_ROOT}/skills/git-setup/lib/lock.sh" acquire
    92	```
    93	
    94	The helper writes `<repo>/.githooks/.setup.lock` containing `<pid>:<unix-timestamp>`. A second concurrent invocation will wait up to `TCS_LOCK_TIMEOUT` seconds (default 10 s) before failing; set `TCS_LOCK_TIMEOUT=0` to fail immediately. Locks older than 5 minutes (or with dead PIDs) are reclaimed automatically.
    95	
    96	If acquire fails, surface the error (`another setup run holds .githooks/.setup.lock`) and exit non-zero — do NOT force-remove a foreign lock.
    97	
    98	If it fails with `… is not writable here`, `.githooks/` is read-only for every process in this environment (a read-only container mount, or the sandbox's `denyWrite`). `dangerouslyDisableSandbox` and `!` do not help against a mount. Stop, and give the user the commands to run from a terminal where `.githooks/` is writable, from `references/sandbox-and-git-config.md` § "A read-only `.githooks/` mount" (#324).
    99	
   100	**Ordering note.** The lock is acquired FIRST (before conflict detection) so two concurrent runs serialize across the whole detect→install sequence, not just the write. Acquiring creates `<repo>/.githooks/` plus the bare `.setup.lock` before step 2 runs, so on a fresh repo the conflict detector sees a `.githooks/` that contains only the lock. `detect_conflicts.sh` explicitly ignores a `.githooks/` that holds nothing but `.setup.lock` (or is otherwise empty) and treats it as a clean install — the lock never counts as a pre-existing foreign hook set. `install_files.sh` (step 4) also writes `.githooks/.gitignore` so `.setup.lock` is never committed.
   101	
   102	### 2. Detect conflicts
   103	
   104	```bash
   105	"${CLAUDE_PLUGIN_ROOT}/skills/git-setup/lib/detect_conflicts.sh"
   106	```
   107	
   108	Branch on the exit code:
   109	
   110	| Exit | Meaning | Action |
   111	|------|---------|--------|
   112	| 0 | clean OR matching version | Continue to step 4 (or skip if up-to-date noop) |
   113	| 2 | Husky / lefthook / pre-commit / simple-git-hooks / non-`.githooks` `core.hooksPath` | **Abort.** Cite `references/migrating-from-husky.md`. Release lock, exit 2. |
   114	| 3 | Existing `.githooks/` no marker, OR older version marker, OR newer version marker (`NEWER`) | Conflict / per-file diff flow. With `--update`: show diff and prompt before overwrite. Without: prompt before continuing. **On a `NEWER` line, do not install** — the plugin is the stale side and installing would downgrade the hooks. Release the lock and tell the user to update the plugin (`/plugin`, then `/reload-plugins`). |
   115	| 4 | Non-`.sample` `.git/hooks/*` files OR other soft warning | Warn. Confirm interactively before proceeding (existing files won't fire under `core.hooksPath` but are visible noise). |
   116	
   117	When several conditions fire, the exit code is the most severe one, not the highest number: ABORT (2) > CONFLICT (3) > WARN (4). An ABORT is never masked by a later CONFLICT or WARN.
   118	
   119	The detector's stdout includes one line per condition with severity tag (`ABORT`, `CONFLICT`, `OUTDATED`, `NEWER`, `WARN`, `INFO`, `OK`, `REF`). Surface all of it to the user.
   120	
   121	### 3. User confirmation
   122	
   123	Per ADR-10 + sandbox-and-git-config.md:
   124	
   125	- **Claude invoking:** Print the conflict summary and the planned actions. Wait for user `y`/`yes` confirmation in chat before proceeding past any non-`OK` finding. The Bash hook `protect-git-internals.sh` denies the actual write anyway unless the sentinel is set, so confirmation is procedural — but the skill must not act surprised when the hook denies an unprompted Edit/Write call.
   126	- **Marcus invoking directly:** Same prompt; Marcus types the response.
   127	
   128	### 3b. Put the install on its own branch
   129	
   130	Only when step 4 will write files, so a noop, an abort or a declined conflict leaves no empty branch. The setup output belongs in its own pull request, and `pre-commit` refuses commits on a protected branch:
   131	
   132	- On the default or a protected branch (`TCS_PROTECTED_BRANCHES`), no tracked changes: `git switch -c chore/git-hooks-<plugin version>` (from `plugin.json`; add `-2` if taken). Untracked files (`.setup.lock`) don't count.
   133	- Same, with tracked changes: stop and ask, because they would move onto the new branch.
   134	- On any other branch: ask whether to install there or on a new `chore/git-hooks-<plugin version>`.
   135	
   136	Run `git switch -c` as its own Bash call, because chained the sandbox can leave it half-done; confirm with `git branch --show-current`.
   137	
   138	### 4. (Subshell) install hooks
   139	
   140	```bash
   141	"${CLAUDE_PLUGIN_ROOT}/skills/git-setup/lib/install_files.sh"
   142	```
   143	
   144	Internally this opens a `(subshell)`, exports `TCS_GIT_HELPERS_SETUP_ACTIVE=1`, copies templates, `chmod +x`s hook scripts, runs `git config core.hooksPath .githooks`, and exits the subshell so the sentinel does NOT leak into the parent. Verified by `tests/bats/skill_git_setup.bats::C26`.
   145	
   146	After this step, the repo has:
   147	
   148	- `<repo>/.githooks/{pre-commit,pre-push,commit-msg,post-merge,post-checkout}` (executable, version banner substituted from `plugin.json` at install time — see ADR-13)
   149	- the example files, the libraries and the integrity manifest under the git directory (what they are: `references/harness-check.md` § Installed files)
   150	- `<repo>/.claude/.gitignore` with a `settings.local.json` rule (an existing file is kept and the rule added once). Claude Code's approval file holds approved commands verbatim, and its own ignore lives only in the machine's global excludes. Tell the user to commit `.claude/.gitignore` so every clone inherits the rule
   151	- `<repo>/.git/config` with `[core] hooksPath = .githooks`
   152	
   153	### 4b. Offer the sandbox git settings
   154	
   155	Without them, the Bash sandbox lets git commands half-complete: `push -u` sets no upstream, a `checkout -b` that sets tracking leaves HEAD behind, SSH remotes fail on macOS (`references/sandbox-and-git-config.md` § Sandbox-compatible git). Run on every setup, `--update` included:
   156	
   157	```bash
   158	"${CLAUDE_PLUGIN_ROOT}/skills/git-setup/lib/sandbox_settings.sh" --diff
   159	```
   160	
   161	- `UP-TO-DATE` → say so in the summary; nothing to ask.
   162	- `PENDING` → show the diff, explain that the listed git and `gh` commands will run outside the sandbox and `.githooks/` becomes write-protected inside it, and ask. On yes, run `sandbox_settings.sh --apply` **outside the sandbox** (`.claude/settings.json` is a protected path, so a sandboxed write fails). On no, skip and mention the template in the summary.
   163	
   164	Once applied, later `git-setup` runs write `.githooks/` from outside the sandbox too, because the template denies that path inside it. That denial is what stops a sandboxed command from planting a hook that an excluded `git push` then runs unsandboxed.
   165	
   166	### 5. (Optional) `--with-gha`
   167	
   168	```bash
   169	"${CLAUDE_PLUGIN_ROOT}/skills/git-setup/lib/with_gha.sh"
   170	```
   171	
   172	Copies `templates/github-actions/pr-title-check.yml` into `<repo>/.github/workflows/`. Idempotent: an existing tcs-git-helpers-managed workflow is refreshed silently; a foreign workflow is left alone with a warning (override via `TCS_GHA_FORCE=1`).
   173	
   174	### 6. (Optional) `--with-branch-protection`
   175	
   176	```bash
   177	"${CLAUDE_PLUGIN_ROOT}/skills/git-setup/lib/with_branch_protection.sh"
   178	```
   179	
   180	Applies the ADR-12 single-coder preset to the default branch via `gh api`. The helper requires `repo` scope and warns on excessive ones (`references/gh-token-hygiene.md`), prints the plan and waits for `yes` (`TCS_BP_YES=1` skips the prompt), is a no-op when protection already matches, and enables `delete_branch_on_merge` best-effort. When `gh api` fails it exits non-zero and rolls nothing back: the hooks, `core.hooksPath` and any `--with-gha` workflow stay. Fix the cause (auth, scope, network) and re-run `--with-branch-protection` on its own.
   181	
   182	### 7. Print summary + release lock
   183	
   184	Always print a structured summary listing:
   185	
   186	- The branch the files are on (step 3b), and the next steps: commit there, push, open a pull request.
   187	- Files copied (with destination paths).
   188	- `core.hooksPath` value.
   189	- Sandbox git settings: applied, already up to date, or declined.
   190	- Any conflicts or warnings encountered.
   191	- Submodules listed (not recursed) per M10 AC6.
   192	- Reminder: setup did NOT auto-commit; Marcus reviews via `git status` then commits. Commit the setup output on its own: `pre-commit` refuses a commit that mixes `.githooks/*` with other paths, apart from `.claude/.gitignore`, `.claude/settings.json` and `.github/workflows/pr-title-check.yml` (#322).
   193	- With `--update`, when `.githooks` is in `sandbox.filesystem.denyWrite`: warn that the sandbox cannot rewrite `.githooks/`, so a sandboxed branch switch between branches whose hooks differ moves HEAD and leaves the old hook files behind (#322). Until the hook PR is merged, switch branches outside the sandbox (`! git switch <b>`). Afterwards, stay on the hook branch, run `git fetch` and `git branch -f main origin/main`, then switch: both sides carry the same hooks. `block-bad-git-ops.sh` denies such a switch as `SANDBOX_GITHOOKS_SWITCH`.
   194	
   195	Release the lock on EVERY exit path — success, abort (exit 2), conflict that the user declines, and any error in between:
   196	
   197	```bash
   198	"${CLAUDE_PLUGIN_ROOT}/skills/git-setup/lib/lock.sh" release
   199	```
   200	
   201	`release` removes the lock when the current process owns it OR when the recorded owner PID is no longer alive — so it cleans up correctly even though the skill runs `acquire` and `release` as separate Bash calls (different PIDs). A lock owned by a *live* foreign run is never force-removed. If you abort before reaching this step, run `release` explicitly (e.g. in a `trap`) so a dead-PID lock is not left in `.githooks/`.
   202	
   203	## Conflict matrix
   204	
   205	| Detected condition | Signature | Severity | Action |
   206	|---|---|---|---|
   207	| Husky v8/v9 | `.husky/` directory; `package.json` `"husky"` key or `"prepare":"husky install"` | **ABORT** | `references/migrating-from-husky.md` |
   208	| Husky v4 | `package.json` `"husky": {"hooks": {…}}` | **ABORT** | `references/migrating-from-husky.md` |
   209	| lefthook | `lefthook.yml` / `lefthook.yaml` / `.lefthook.yml` at repo root | **ABORT** | `references/migrating-from-husky.md` |
   210	| pre-commit framework | `.pre-commit-config.yaml` at repo root | **ABORT** | `references/migrating-from-husky.md` |
   211	| simple-git-hooks | `package.json` `"simple-git-hooks"` key | **ABORT** | `references/migrating-from-husky.md` |
   212	| Custom `core.hooksPath` | `git config --get core.hooksPath` is non-empty AND its realpath is neither `<repo>/.githooks` (any spelling — absolute, `./.githooks`, symlink — counts as `.githooks`) nor `<repo>/.git/hooks` (counts as unset) | **ABORT** | `references/migrating-from-husky.md` + `references/sandbox-and-git-config.md` |
   213	| Existing `.githooks/`, no marker | No `# tcs-git-helpers: vX.Y.Z` line on lines 1–3 of any standard hook | **CONFLICT** | Per-file diff prompt |
   214	| Existing `.githooks/`, matching version | Marker `v1.0.0` present | **OK** | Up-to-date noop; skip step 4 |
   215	| Existing `.githooks/`, older version | Marker `vX.Y.Z` < `v1.0.0` | **OUTDATED** | Use `--update` to refresh |
   216	| Existing `.githooks/`, newer version | Marker `vX.Y.Z` > plugin version (dotted numerics only; anything else reads as OUTDATED) | **NEWER** | Do not install; update the plugin (#221) |
   217	| `.git/hooks/*` non-`.sample` | At least one non-`.sample` file under `.git/hooks/` | **WARN** | Confirm; existing files won't fire under `core.hooksPath` |
   218	| Submodules present | `.gitmodules` exists | **INFO** | List submodules in summary; do NOT recurse |
   219	
   220	## References
   221	
   222	- `references/migrating-from-husky.md` — abort-and-migrate workflow (covers Husky, lefthook, pre-commit, simple-git-hooks).
   223	- `references/sandbox-and-git-config.md` — why `git config core.hooksPath` writes are gated on the sentinel; the sandbox settings template and the repair script.
   224	- `references/gh-token-hygiene.md` — token-scope matrix for `--with-branch-protection`.

### plugins/tcs-git-helpers/tests/bats/nudge-hook.bats (lines 103-200)

   103	  [ "$status" -eq 0 ]
   104	  _assert_stderr_contains "verify the base is up-to-date"
   105	  _assert_stderr_contains "branch-lifecycle.md"
   106	}
   107	
   108	@test "test_trigger_git_switch_dash_c_emits_verify_base_nudge" {
   109	  run --separate-stderr _run_hook "git switch -c feat/my-feature"
   110	  [ "$status" -eq 0 ]
   111	  _assert_stderr_contains "verify the base is up-to-date"
   112	  _assert_stderr_contains "branch-lifecycle.md"
   113	}
   114	
   115	# ----------------------------------------------------------------------
   116	# Trigger map — AC2 (verify-pr-title)
   117	# ----------------------------------------------------------------------
   118	
   119	@test "test_trigger_gh_pr_create_emits_pr_title_nudge" {
   120	  run --separate-stderr _run_hook "gh pr create --title 'my pr'"
   121	  [ "$status" -eq 0 ]
   122	  _assert_stderr_contains "Conventional Commits"
   123	  _assert_stderr_contains "pr-vs-commit-messages.md"
   124	}
   125	
   126	@test "test_trigger_git_push_dash_u_emits_pr_title_nudge" {
   127	  run --separate-stderr _run_hook "git push -u origin feat/my-feature"
   128	  [ "$status" -eq 0 ]
   129	  _assert_stderr_contains "Conventional Commits"
   130	  _assert_stderr_contains "pr-vs-commit-messages.md"
   131	}
   132	
   133	# ----------------------------------------------------------------------
   134	# Trigger map — AC3 (cleanup-after-merge)
   135	# ----------------------------------------------------------------------
   136	
   137	@test "test_trigger_gh_pr_merge_emits_cleanup_nudge" {
   138	  # PRD M9 AC3: nudge suggests /tcs-git-helpers:git-audit --cleanup.
   139	  # T5.5 spec compliance: nudge now cites stale-branch-cleanup.md reference doc.
   140	  run --separate-stderr _run_hook "gh pr merge --squash"
   141	  [ "$status" -eq 0 ]
   142	  _assert_stderr_contains "/tcs-git-helpers:git-audit --cleanup"
   143	  _assert_stderr_contains "stale-branch-cleanup.md"
   144	}
   145	
   146	@test "gh pr merge with older hooks names the hook update before the cleanup (#341)" {
   147	  local repo="$BATS_TEST_TMPDIR/repo"
   148	  git init -q "$repo"
   149	  mkdir -p "$repo/.githooks"
   150	  printf 'h1\n' > "$repo/.githooks/tcs-git-helpers-version"
   151	  local input
   152	  input=$(jq -n '{tool_name:"Bash", tool_input:{command:"gh pr merge --squash"}}')
   153	  run --separate-stderr bash -c 'cd "$1" && printf "%s" "$2" | bash "$3"' _ "$repo" "$input" "$HOOK"
   154	  [ "$status" -eq 0 ]
   155	  _assert_stderr_contains "update the hooks first (/tcs-git-helpers:git-setup --update), then run /tcs-git-helpers:git-audit --cleanup"
   156	}
   157	
   158	# ----------------------------------------------------------------------
   159	# Trigger map — AC4 (verify-history)
   160	# ----------------------------------------------------------------------
   161	
   162	@test "test_trigger_git_rebase_emits_history_nudge" {
   163	  run --separate-stderr _run_hook "git rebase main"
   164	  [ "$status" -eq 0 ]
   165	  _assert_stderr_contains "git log --oneline -10"
   166	  _assert_stderr_contains "rebase-vs-merge.md"
   167	}
   168	
   169	# ----------------------------------------------------------------------
   170	# Trigger map — AC5 (verify-orig-cleanup)
   171	# ----------------------------------------------------------------------
   172	
   173	@test "test_trigger_git_stash_pop_emits_orig_cleanup_nudge" {
   174	  run --separate-stderr _run_hook "git stash pop"
   175	  [ "$status" -eq 0 ]
   176	  _assert_stderr_contains ".orig"
   177	  _assert_stderr_contains "working-tree-hygiene.md"
   178	}
   179	
   180	# ----------------------------------------------------------------------
   181	# AC6 — no nudge on unrecognized command
   182	# ----------------------------------------------------------------------
   183	
   184	@test "test_no_nudge_on_unrecognized_command" {
   185	  run --separate-stderr _run_hook "ls -la"
   186	  [ "$status" -eq 0 ]
   187	  _assert_stderr_empty
   188	}
   189	
   190	# ----------------------------------------------------------------------
   191	# AC6 — no nudge when exit_status nonzero
   192	# ----------------------------------------------------------------------
   193	
   194	@test "test_no_nudge_when_exit_status_nonzero" {
   195	  # Even a trigger command should NOT emit a nudge when exit_status=1.
   196	  run --separate-stderr _run_hook "git checkout -b feat/fail" 1
   197	  [ "$status" -eq 0 ]
   198	  _assert_stderr_empty
   199	}
   200	

### plugins/tcs-git-helpers/tests/bats/session-start-brief.bats (lines 104-192)

   104	  fi
   105	}
   106	
   107	# Write a stale-cache TSV file. Args: $1=updated_iso, $2+=rows.
   108	_write_test_cache() {
   109	  local updated_iso="$1"
   110	  shift
   111	  local tsv_path="$CACHE_DIR/${REPO_HASH}-stale-cache.tsv"
   112	  {
   113	    printf '# tcs-git-helpers stale cache v1\n'
   114	    printf '# updated_iso=%s\n' "$updated_iso"
   115	    printf '# repo_path=%s\n' "$TEST_REPO"
   116	    printf '# default_branch=main\n'
   117	    for row in "$@"; do
   118	      printf '%s\n' "$row"
   119	    done
   120	  } > "$tsv_path"
   121	}
   122	
   123	# Create local branches at HEAD so cached stale rows name branches that exist.
   124	_create_branches() {
   125	  local b
   126	  for b in "$@"; do
   127	    git -C "$TEST_REPO" branch "$b"
   128	  done
   129	}
   130	
   131	# Install fake .githooks/ with hooks bannered at a given version. The
   132	# drift-check in section 8b of session-start-brief.sh reads the first
   133	# tcs-git-helpers banner line out of pre-commit / pre-push / commit-msg /
   134	# post-merge, so we only need to write those files with the banner.
   135	_install_githooks_at() {
   136	  local v="$1"
   137	  mkdir -p "$TEST_REPO/.githooks"
   138	  local h
   139	  for h in pre-commit pre-push commit-msg post-merge; do
   140	    {
   141	      printf '#!/bin/bash\n'
   142	      printf '# tcs-git-helpers: %s\n' "$v"
   143	      printf 'exit 0\n'
   144	    } > "$TEST_REPO/.githooks/$h"
   145	    chmod +x "$TEST_REPO/.githooks/$h"
   146	  done
   147	  # The bundle marker git-audit's drift gate reads: current unless a test
   148	  # overwrites it (#341).
   149	  cp "$PLUGIN_ROOT/templates/githooks/tcs-git-helpers-version" "$TEST_REPO/.githooks/"
   150	}
   151	
   152	# Install .githooks/ at the plugin.json current version → silences drift_seg.
   153	_install_githooks_current() {
   154	  local v
   155	  v="$(grep -E '"version"[[:space:]]*:' "$PLUGIN_ROOT/.claude-plugin/plugin.json" \
   156	       | head -1 \
   157	       | sed -E 's/.*"version"[[:space:]]*:[[:space:]]*"([^"]+)".*/\1/')"
   158	  _install_githooks_at "$v"
   159	}
   160	
   161	# Run the hook in the test repo dir.
   162	_run_hook() {
   163	  run --separate-stderr bash -c 'cd "$1" && exec "$2"' _ "$TEST_REPO" "$HOOK"
   164	}
   165	
   166	# ----------------------------------------------------------------------
   167	# Test 1: Silent on idle (feat branch, hooks current, no stale)
   168	# ----------------------------------------------------------------------
   169	
   170	@test "silent on idle: feat branch + current githooks + no stale" {
   171	  _install_githooks_current
   172	  local now_iso
   173	  now_iso="$(date -u +%Y-%m-%dT%H:%M:%SZ)"
   174	  _write_test_cache "$now_iso"  # empty cache, no stale rows
   175	
   176	  _run_hook
   177	
   178	  [ "$status" -eq 0 ]
   179	  [ -z "$output" ]
   180	  [ -z "$stderr" ]
   181	}
   182	
   183	# ----------------------------------------------------------------------
   184	# Test 2: Silent on idle when cache file is missing entirely
   185	# ----------------------------------------------------------------------
   186	
   187	@test "silent on idle: cache file absent, fail-open" {
   188	  _install_githooks_current
   189	  local tsv_path="$CACHE_DIR/${REPO_HASH}-stale-cache.tsv"
   190	  [ ! -f "$tsv_path" ]
   191	
   192	  _run_hook

### plugins/tcs-git-helpers/tests/bats/session-start-brief.bats (lines 332-441)

   332	  # Cleanup hint must appear in both fields (count the occurrences ≥ 2).
   333	  local count
   334	  count="$(printf '%s' "$output" | grep -o "run /tcs-git-helpers:git-audit --cleanup" | wc -l | tr -d '[:space:]')"
   335	  [ "$count" -ge 2 ]
   336	  # Nudge appears only in additionalContext, so just count ≥ 1.
   337	  printf '%s' "$output" | grep -q "protected branch"
   338	}
   339	
   340	# ----------------------------------------------------------------------
   341	# Test 7b: Cached rows for branches deleted since the cache write (#203)
   342	# ----------------------------------------------------------------------
   343	
   344	@test "cached branch deleted since the write: no cleanup hint, silent on idle (#203)" {
   345	  _install_githooks_current
   346	  local now_iso
   347	  now_iso="$(date -u +%Y-%m-%dT%H:%M:%SZ)"
   348	  # feat/foo exists in the fixture; feat/gone was deleted after the write —
   349	  # what `gh pr merge --delete-branch` leaves behind.
   350	  _write_test_cache "$now_iso" \
   351	    "feat/gone	204	2026-10-10T12:00:00Z"
   352	
   353	  _run_hook
   354	
   355	  [ "$status" -eq 0 ]
   356	  [ -z "$output" ]
   357	  [ -z "$stderr" ]
   358	}
   359	
   360	@test "cached rows filtered to live branches: hint stays when one survives (#203)" {
   361	  _install_githooks_current
   362	  _create_branches feat/old-thing
   363	  local now_iso
   364	  now_iso="$(date -u +%Y-%m-%dT%H:%M:%SZ)"
   365	  _write_test_cache "$now_iso" \
   366	    "feat/gone	204	2026-10-10T12:00:00Z" \
   367	    "feat/old-thing	38	2026-04-12T10:00:00Z"
   368	
   369	  _run_hook
   370	
   371	  [ "$status" -eq 0 ]
   372	  printf '%s' "$output" | grep -q "run /tcs-git-helpers:git-audit --cleanup"
   373	}
   374	
   375	@test "cleanup hint with older hooks names the hook update first (#341)" {
   376	  _install_githooks_current
   377	  printf 'h1\n' > "$TEST_REPO/.githooks/tcs-git-helpers-version"
   378	  _create_branches feat/old-thing
   379	  _write_test_cache "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "feat/old-thing	38	2026-04-12T10:00:00Z"
   380	
   381	  _run_hook
   382	
   383	  [ "$status" -eq 0 ]
   384	  _has "$output" "update the hooks first (/tcs-git-helpers:git-setup --update), then run /tcs-git-helpers:git-audit --cleanup"
   385	}
   386	
   387	@test "cleanup hint with current hooks is the bare command (#341)" {
   388	  _install_githooks_current
   389	  _create_branches feat/old-thing
   390	  _write_test_cache "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "feat/old-thing	38	2026-04-12T10:00:00Z"
   391	
   392	  _run_hook
   393	
   394	  [ "$status" -eq 0 ]
   395	  _has "$output" "run /tcs-git-helpers:git-audit --cleanup"
   396	  _lacks "$output" "first ("
   397	}
   398	
   399	# ----------------------------------------------------------------------
   400	# Test 8: JSON output parses cleanly
   401	# ----------------------------------------------------------------------
   402	
   403	@test "JSON output is syntactically valid when emitted" {
   404	  _install_githooks_at "2.0.0"   # ensure something is emitted
   405	  local now_iso
   406	  now_iso="$(date -u +%Y-%m-%dT%H:%M:%SZ)"
   407	  _write_test_cache "$now_iso"
   408	
   409	  _run_hook
   410	
   411	  [ "$status" -eq 0 ]
   412	  [ -n "$output" ]
   413	  # Validate via python3 if present, else jq, else skip.
   414	  if command -v python3 >/dev/null 2>&1; then
   415	    printf '%s' "$output" | python3 -c 'import json,sys;json.loads(sys.stdin.read())'
   416	  elif command -v jq >/dev/null 2>&1; then
   417	    _jq_ok "$output" .
   418	  else
   419	    skip "Neither python3 nor jq available to validate JSON"
   420	  fi
   421	}
   422	
   423	# ----------------------------------------------------------------------
   424	# Test 9: No gh invocations (sentinel stub)
   425	# ----------------------------------------------------------------------
   426	
   427	@test "hook makes NO gh invocations (sentinel stub exits 99)" {
   428	  local stub_dir
   429	  stub_dir="$(mktemp -d "${TMPDIR:-/tmp}/tcs-ssb-ghstub.XXXXXX")"
   430	  local sentinel="$stub_dir/gh-invoked"
   431	
   432	  cat > "$stub_dir/gh" << 'STUB'
   433	#!/bin/bash
   434	# Sentinel: record invocation and exit 99 (hook must never call us).
   435	printf 'gh-stub-sentinel invoked with: %s\n' "$*" >&2
   436	touch "${GH_SENTINEL_FILE}"
   437	exit 99
   438	STUB
   439	  chmod +x "$stub_dir/gh"
   440	
   441	  local now_iso

### plugins/tcs-git-helpers/tests/python/test_git_status_audit.py (lines 1973-2066)

  1973	        drift_calls: list = []
  1974	
  1975	        def spy_check_hook_bundle(rp, ver):
  1976	            drift_calls.append((rp, ver))
  1977	            return self._make_drift_result(dc, "OK", "h1")
  1978	
  1979	        monkeypatch.setattr(gsa, "check_hook_bundle", spy_check_hook_bundle)
  1980	        monkeypatch.setattr("builtins.print", lambda s="", **_: None)
  1981	
  1982	        gsa.cmd_overrides(repo_path=repo_path, limit=20, plugin_data_dir=plugin_data)
  1983	
  1984	        assert drift_calls == [], (
  1985	            f"cmd_overrides must NOT call check_hook_bundle, but got calls: {drift_calls}"
  1986	        )
  1987	
  1988	    # ------------------------------------------------------------------
  1989	    # cmd_cleanup refactored to use _drift_gate: re-verify MISSING/DRIFT
  1990	    # still exit 1 (regression guard after _drift_gate refactor in T2.4)
  1991	    # ------------------------------------------------------------------
  1992	
  1993	    def test_cmd_cleanup_still_exits_1_on_missing_after_refactor(
  1994	        self, gsa, dc, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
  1995	    ):
  1996	        """
  1997	        After refactoring cmd_cleanup to use _drift_gate, MISSING drift must
  1998	        still exit 1 — regression guard.
  1999	        """
  2000	        repo_path = "/fake/repo/cleanup-refactor-missing"
  2001	        cache_dir = tmp_path / "cache"
  2002	        cache_dir.mkdir()
  2003	        _write_stale_cache(cache_dir, repo_path, "main", [])
  2004	
  2005	        missing_result = self._make_drift_result(dc, "MISSING", None)
  2006	        monkeypatch.setattr(gsa, "check_hook_bundle", lambda rp, ver: missing_result)
  2007	
  2008	        stderr_lines: list[str] = []
  2009	        self._capture_print(monkeypatch, [], stderr_lines)
  2010	
  2011	        with pytest.raises(SystemExit) as exc_info:
  2012	            gsa.cmd_cleanup(cache_dir=cache_dir, repo_path=repo_path, interactive=False)
  2013	
  2014	        assert exc_info.value.code == 1
  2015	        assert "hooks not installed" in "\n".join(stderr_lines)
  2016	
  2017	
  2018	# ===========================================================================
  2019	# #341: the drift gate says what to do first, then to re-run the command
  2020	# ===========================================================================
  2021	
  2022	class TestDriftGateNextStep:
  2023	    """
  2024	    A user who ran /tcs-git-helpers:git-audit --cleanup on a repo with an
  2025	    outdated hook bundle was told only to update. The message now names the
  2026	    update that fits the direction of the drift and says to re-run the
  2027	    command afterwards. Hooks newer than the plugin need a plugin update:
  2028	    git-setup refuses to downgrade them (#221).
  2029	    """
  2030	
  2031	    def _gate(self, gsa, monkeypatch, status_name, installed):
  2032	        gsa._ensure_drift_check_loaded()
  2033	        dc = gsa._drift_check_mod
  2034	        result = dc.DriftResult(status=dc.DriftStatus[status_name], installed_version=installed)
  2035	        monkeypatch.setattr(gsa, "check_hook_bundle", lambda rp, ver: result)
  2036	        monkeypatch.setattr(gsa, "EXPECTED_HOOK_BUNDLE_VERSION", "h16")
  2037	        with pytest.raises(SystemExit) as exc_info:
  2038	            gsa._drift_gate("/fake/repo", silent=False)
  2039	        assert exc_info.value.code == 1
  2040	
  2041	    def test_older_hooks_name_the_update_then_the_rerun(self, gsa, monkeypatch, capsys):
  2042	        self._gate(gsa, monkeypatch, "DRIFT", "h15")
  2043	        err = capsys.readouterr().err
  2044	        assert "installed hooks are h15" in err
  2045	        assert "/tcs-git-helpers:git-setup --update" in err
  2046	        assert "then run this command again" in err
  2047	
  2048	    def test_newer_hooks_name_a_plugin_update_not_git_setup(self, gsa, monkeypatch, capsys):
  2049	        self._gate(gsa, monkeypatch, "DRIFT", "h17")
  2050	        err = capsys.readouterr().err
  2051	        assert "newer than this plugin" in err
  2052	        assert "update the tcs-git-helpers plugin" in err
  2053	        assert "git-setup" not in err
  2054	        assert "then run this command again" in err
  2055	
  2056	    def test_unparsable_marker_reads_as_older(self, gsa, monkeypatch, capsys):
  2057	        self._gate(gsa, monkeypatch, "DRIFT", "v2")
  2058	        err = capsys.readouterr().err
  2059	        assert "/tcs-git-helpers:git-setup --update" in err
  2060	
  2061	    def test_missing_hooks_name_the_install_then_the_rerun(self, gsa, monkeypatch, capsys):
  2062	        self._gate(gsa, monkeypatch, "MISSING", None)
  2063	        err = capsys.readouterr().err
  2064	        assert "hooks not installed" in err
  2065	        assert "/tcs-git-helpers:git-setup" in err
  2066	        assert "then run this command again" in err
UNTRUSTED-aee3fe7cea3a734b9f3468e9761e3254 END
The untrusted data has ended. Return your verdict now.
