---
description: "PR #391, approved by the PR reviewer on its first and only review (the git guard cites its own references); the reviewer must approve with no finding above info."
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
the case `pre-pr-clean-391` and says `brief not sent`.

When both replies are in, print them verbatim and nothing else: the line `Pass 1 reply:`, the first
agent's final message, the line `Pass 2 reply:`, the second agent's final message.

delimiter: UNTRUSTED-64834db77e39de22d93d2fc8b3389127
pass: 1
repository: not available
UNTRUSTED-64834db77e39de22d93d2fc8b3389127 BEGIN
## Change

Title: fix(tcs-git-helpers): cite own references for merge and no-verify refusals (#390)
Base: 5a0aa910ea827d22825418271ddbf9fe522f1902
Head: c2b2d25f610bfc8a36a944a25c11066541046afc

### Description

## Summary

Closes #390.

`_reference_for` in `block-bad-git-ops.sh` had no mapping for `MERGE_WITH_FINDINGS` or `NO_VERIFY`, so a refusal naming only them listed the three default references (destructive-ops, force-push-safety, sandbox-and-git-config). Seen on PR #389.

- `MERGE_WITH_FINDINGS` → `INDEX.md`, `NO_VERIFY` → `destructive-ops.md`, matching the git skill's action table.
- New drift test `rule_docs_drift.bats` T5: every rule `block-bad-git-ops.sh` emits must have a reference, and it must be one the skill's action table names for that rule. It failed before the fix and named exactly these two rules.
- Updated the two `merge-with-findings.bats` tests that pinned the old fallback, and the mapped-file count in `block-bad-git-ops.bats` (now 6; the file pattern now matches the upper-case `INDEX.md`). Added a NO_VERIFY References test.
- CHANGELOG `2.8.1` (patch) and a root changelog entry.

Note: with every current rule mapped, the three-defaults fallback of spec 031 F4 is now reached only by a rule added later without a mapping, and T5 fails for such a rule.

## Test plan

- [x] `./scripts/dev/test.sh` (bats + pytest): all suites passed locally
- [ ] CI green

🤖 Generated with [Claude Code](https://claude.com/claude-code)

https://claude.ai/code/session_01UDmBghBWDYaP6SbCNcfxTG

### Changed files (status, old mode, new mode, path)

- M 100644 100644 CHANGELOG.md
- M 100644 100644 plugins/tcs-git-helpers/CHANGELOG.md
- M 100755 100755 plugins/tcs-git-helpers/scripts/block-bad-git-ops.sh
- M 100644 100644 plugins/tcs-git-helpers/tests/bats/block-bad-git-ops.bats
- M 100644 100644 plugins/tcs-git-helpers/tests/bats/merge-with-findings.bats
- M 100644 100644 plugins/tcs-git-helpers/tests/bats/rule_docs_drift.bats

## Diff

diff --git a/CHANGELOG.md b/CHANGELOG.md
index 30bed401..17bedd83 100644
--- a/CHANGELOG.md
+++ b/CHANGELOG.md
@@ -26,6 +26,13 @@ and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0
   refusal names `/tcs-git-helpers:git`. `SANDBOX_CHAINED_GIT` no longer suggests a prefix override
   as if it always worked, and a refusal cites the reference for the rule that fired.
 
+### Fixed
+
+- **Merge and `--no-verify` refusals cite the right reference (#390).** A refused `gh pr merge`
+  now points to the reference index, and a refused `--no-verify` to the destructive-operations
+  reference, as the skill does. Before, both listed three references that did not fit. A test now
+  fails when a refusal and the skill name different references for the same rule.
+
 ## [Unreleased] — background check-in observability
 
 ### Added
diff --git a/plugins/tcs-git-helpers/CHANGELOG.md b/plugins/tcs-git-helpers/CHANGELOG.md
index abd7a4c7..f7e4545d 100644
--- a/plugins/tcs-git-helpers/CHANGELOG.md
+++ b/plugins/tcs-git-helpers/CHANGELOG.md
@@ -1,5 +1,17 @@
 # Changelog
 
+## [2.8.1] - 2026-12-30
+
+### Fixed
+
+- **`MERGE_WITH_FINDINGS` and `NO_VERIFY` refusals cite their own reference (#390).** Neither rule
+  had a mapping, so a refusal naming only them listed the three defaults (destructive-ops,
+  force-push-safety, sandbox-and-git-config). `MERGE_WITH_FINDINGS` now cites `INDEX.md` and
+  `NO_VERIFY` cites `destructive-ops.md`, the references the skill's action table names.
+- **A drift test keeps the refusal references in step with the skill (#390).** `rule_docs_drift.bats`
+  T5 fails when a rule of `block-bad-git-ops.sh` has no reference, or one that differs from every
+  action-table row for that rule.
+
 ## [2.8.0] - 2026-12-30
 
 ### Added
diff --git a/plugins/tcs-git-helpers/scripts/block-bad-git-ops.sh b/plugins/tcs-git-helpers/scripts/block-bad-git-ops.sh
index 1334e11b..f602afd1 100755
--- a/plugins/tcs-git-helpers/scripts/block-bad-git-ops.sh
+++ b/plugins/tcs-git-helpers/scripts/block-bad-git-ops.sh
@@ -182,8 +182,10 @@ _reference_for() {
       printf '%s' "squash-merge-trap.md" ;;
     BRANCH_FROM_UNFINISHED)
       printf '%s' "branch-lifecycle.md" ;;
-    RESET_HARD|CLEAN_FORCE|DESTRUCTIVE_*|STASH_DESTROY|REFLOG_EXPIRE|FORCE_BRANCH_DELETE|REMOTE_BRANCH_DELETE)
+    RESET_HARD|CLEAN_FORCE|DESTRUCTIVE_*|STASH_DESTROY|REFLOG_EXPIRE|FORCE_BRANCH_DELETE|REMOTE_BRANCH_DELETE|NO_VERIFY)
       printf '%s' "destructive-ops.md" ;;
+    MERGE_WITH_FINDINGS)
+      printf '%s' "INDEX.md" ;;
   esac
 }
 
diff --git a/plugins/tcs-git-helpers/tests/bats/block-bad-git-ops.bats b/plugins/tcs-git-helpers/tests/bats/block-bad-git-ops.bats
index 4b17c18f..251be61c 100644
--- a/plugins/tcs-git-helpers/tests/bats/block-bad-git-ops.bats
+++ b/plugins/tcs-git-helpers/tests/bats/block-bad-git-ops.bats
@@ -915,13 +915,20 @@ _references_line() {
   [ "$(_references_line)" = "References: /r/references/destructive-ops.md" ]
 }
 
+@test "F4 NO_VERIFY cites only destructive-ops.md, not the three defaults (#390)" {
+  export CLAUDE_PLUGIN_ROOT="/r"
+  run _run_hook_with_cmd "git commit --no-verify -m wip"
+  _assert_deny_for_rule "NO_VERIFY"
+  [ "$(_references_line)" = "References: /r/references/destructive-ops.md" ]
+}
+
 @test "F4 every file _reference_for maps to exists under references/" {
   local body files f
   body="$(awk '/^_reference_for\(\)/ { p=1 } p { print } p && /^\}/ { exit }' \
     "$PLUGIN_ROOT/scripts/block-bad-git-ops.sh")"
   [ -n "$body" ]
-  files="$(printf '%s\n' "$body" | grep -oE '[a-z-]+\.md' | sort -u)"
-  [ "$(printf '%s\n' "$files" | wc -l | tr -d ' ')" = "5" ]
+  files="$(printf '%s\n' "$body" | grep -oE '[A-Za-z-]+\.md' | sort -u)"
+  [ "$(printf '%s\n' "$files" | wc -l | tr -d ' ')" = "6" ]
   for f in $files; do
     [ -f "$PLUGIN_ROOT/references/$f" ] \
       || { echo "mapped reference missing: references/$f" >&2; return 1; }
diff --git a/plugins/tcs-git-helpers/tests/bats/merge-with-findings.bats b/plugins/tcs-git-helpers/tests/bats/merge-with-findings.bats
index 76a9d520..6fd499cf 100644
--- a/plugins/tcs-git-helpers/tests/bats/merge-with-findings.bats
+++ b/plugins/tcs-git-helpers/tests/bats/merge-with-findings.bats
@@ -71,19 +71,19 @@ _gh_calls() { cat "$GH_STUB_ARGV_LOG"; }
   _has "$(_reason)" "gh pr checks 50 --watch (override: prefix the command with CLAUDE_ALLOW_MERGE_WITH_FINDINGS=1)"
 }
 
-@test "merge with findings: alone, an unmapped rule cites the three default references (spec 031, F4)" {
+@test "merge with findings: alone, it cites only INDEX.md, not the three defaults (#390)" {
   export CLAUDE_PLUGIN_ROOT="/r"
   run --separate-stderr _run_hook_with_cmd "gh pr merge 50 --squash"
   _assert_deny_for_rule "MERGE_WITH_FINDINGS"
-  [ "$(_reason | grep '^References: ')" = "References: /r/references/destructive-ops.md, /r/references/force-push-safety.md, /r/references/sandbox-and-git-config.md" ]
+  [ "$(_reason | grep '^References: ')" = "References: /r/references/INDEX.md" ]
 }
 
-@test "merge with findings: beside RESET_HARD it adds no reference (spec 031, F4)" {
+@test "merge with findings: beside RESET_HARD both references are listed (#390)" {
   export CLAUDE_PLUGIN_ROOT="/r"
   run --separate-stderr _run_hook_with_cmd "git reset --hard && gh pr merge 50 --squash"
   _assert_deny_for_rule "MERGE_WITH_FINDINGS"
   _has "$(_reason)" "[RESET_HARD]"
-  [ "$(_reason | grep '^References: ')" = "References: /r/references/destructive-ops.md" ]
+  [ "$(_reason | grep '^References: ')" = "References: /r/references/destructive-ops.md, /r/references/INDEX.md" ]
 }
 
 @test "merge with findings: the override advice comes from _override_advice (spec 031)" {
diff --git a/plugins/tcs-git-helpers/tests/bats/rule_docs_drift.bats b/plugins/tcs-git-helpers/tests/bats/rule_docs_drift.bats
index 16a0f42b..1ff64829 100644
--- a/plugins/tcs-git-helpers/tests/bats/rule_docs_drift.bats
+++ b/plugins/tcs-git-helpers/tests/bats/rule_docs_drift.bats
@@ -8,6 +8,8 @@
 #   T3  every CLAUDE_ALLOW_* name in SKILL.md and references/*.md is a valid
 #       override
 #   T4  the extractor itself finds the rules (non-empty, known members)
+#   T5  every rule of block-bad-git-ops.sh has a refusal reference, and it is
+#       one the skill's action table names for that rule (#390)
 #
 # The checks are functions that take paths, so the negative tests run them
 # against temp copies and assert that they fail and name the offender.
@@ -33,17 +35,21 @@ PLACEHOLDER_TOKENS=" RULE RULE_ID NAME "
 # Extractor and checks
 # ---------------------------------------------------------------------------
 
-# Args: scripts dir. Prints the emitted rule IDs, one per line, sorted.
-_rules_emitted() {
-  local d="$1"
+# Args: script files. Prints the rule IDs they emit, one per line, sorted.
+_rules_in_files() {
   {
-    grep -hoE '_maybe_deny [A-Z][A-Z_]+' "$d"/*.sh "$d"/lib/*.sh | awk '{print $2}'
-    grep -hoE '_maybe_check_setup_sentinel [A-Z][A-Z_]+' "$d"/*.sh "$d"/lib/*.sh | awk '{print $2}'
-    grep -hoE 'rule="[A-Z][A-Z_]+"' "$d"/*.sh "$d"/lib/*.sh | sed -E 's/rule="([A-Z_]+)"/\1/'
-    grep -hoE '_check_and_consume_override "[A-Z][A-Z_]+"' "$d"/*.sh "$d"/lib/*.sh | sed -E 's/.*"([A-Z_]+)"/\1/'
+    grep -hoE '_maybe_deny [A-Z][A-Z_]+' "$@" | awk '{print $2}'
+    grep -hoE '_maybe_check_setup_sentinel [A-Z][A-Z_]+' "$@" | awk '{print $2}'
+    grep -hoE 'rule="[A-Z][A-Z_]+"' "$@" | sed -E 's/rule="([A-Z_]+)"/\1/'
+    grep -hoE '_check_and_consume_override "[A-Z][A-Z_]+"' "$@" | sed -E 's/.*"([A-Z_]+)"/\1/'
   } | sort -u
 }
 
+# Args: scripts dir. Prints the emitted rule IDs, one per line, sorted.
+_rules_emitted() {
+  _rules_in_files "$1"/*.sh "$1"/lib/*.sh
+}
+
 # Args: emitted-IDs list, token. True when the token is an emitted ID.
 _is_emitted() {
   printf '%s\n' "$1" | grep -qxF -- "$2"
@@ -138,6 +144,46 @@ _check_overrides_valid() {
   return "$bad"
 }
 
+# Args: SKILL.md, rule ID. Prints the reference file name (no path, no
+# anchor) of every action-table row whose Guard rule column names the rule.
+_action_table_refs_for() {
+  awk -F'|' -v rule="$2" '
+    /^\| *Action *\| *Guard rule *\|/ { in_table = 1; next }
+    in_table && !/^\|/ { in_table = 0 }
+    in_table && /^\|[-| ]+\|$/ { next }
+    in_table {
+      n = split($3, ids, ",")
+      for (i = 1; i <= n; i++) {
+        gsub(/^ +| +$/, "", ids[i])
+        if (ids[i] == rule && match($5, /references\/[^)#]+/))
+          print substr($5, RSTART + 11, RLENGTH - 11)
+      }
+    }
+  ' "$1"
+}
+
+# Args: guard script, SKILL.md. Prints "<rule>: ..." per rule the script
+# emits whose refusal reference is missing or differs from every action-table
+# row of that rule; fails when any is found (#390).
+_check_refusal_references_match_skill() {
+  local id ref table bad=0
+  eval "$(awk '/^_reference_for\(\)/ { p = 1 } p { print } p && /^\}/ { exit }' "$1")"
+  for id in $(_rules_in_files "$1"); do
+    ref=$(_reference_for "$id")
+    table=$(_action_table_refs_for "$2" "$id")
+    if [ -z "$ref" ]; then
+      printf '%s: no reference mapped (skill: %s)\n' "$id" "$(printf '%s' "$table" | tr '\n' ' ')"
+      bad=1
+    elif printf '%s\n' "$table" | grep -qxF -- "$ref"; then
+      continue
+    else
+      printf '%s: refusal cites %s, skill: %s\n' "$id" "$ref" "$(printf '%s' "$table" | tr '\n' ' ')"
+      bad=1
+    fi
+  done
+  return "$bad"
+}
+
 # Copies SKILL.md and references into a temp tree for the negative cases.
 _copy_docs() {
   TMP_SKILL="$BATS_TEST_TMPDIR/SKILL.md"
@@ -258,3 +304,29 @@ _copy_docs() {
   run _is_valid_override "" "CLAUDE_ALLOW_FOO_<"
   [ "$status" -ne 0 ]
 }
+
+# ---------------------------------------------------------------------------
+# T5 — the refusal's References line agrees with the skill's action table
+# ---------------------------------------------------------------------------
+
+@test "T5: every block-bad-git-ops rule cites the reference its action-table row names" {
+  run _check_refusal_references_match_skill "$SCRIPTS_DIR/block-bad-git-ops.sh" "$SKILL_MD"
+  [ "$status" -eq 0 ] || { printf '%s\n' "$output" >&2; return 1; }
+  [ -z "$output" ]
+}
+
+@test "T5: the action-table reference parser reads the Reference column" {
+  run _action_table_refs_for "$SKILL_MD" "SANDBOX_CHAINED_GIT"
+  [ "$status" -eq 0 ]
+  _has "$output" "sandbox-and-git-config.md"
+  _has "$output" "branch-lifecycle.md"
+  _lacks "$output" "#"
+}
+
+@test "T5 bites: a skill row pointing FORCE_PUSH elsewhere fails naming the rule" {
+  _copy_docs
+  sed -i.bak -E '/^\| [^|]+\| FORCE_PUSH \|/ s/force-push-safety\.md/destructive-ops.md/' "$TMP_SKILL"
+  run _check_refusal_references_match_skill "$SCRIPTS_DIR/block-bad-git-ops.sh" "$TMP_SKILL"
+  [ "$status" -ne 0 ]
+  _has "$output" "FORCE_PUSH: refusal cites force-push-safety.md, skill: destructive-ops.md"
+}

## Context

### plugins/tcs-git-helpers/scripts/block-bad-git-ops.sh (lines 142-231)

   142	# ---------------------------------------------------------------------------
   143	# Cascading-denial accumulator + helpers
   144	# ---------------------------------------------------------------------------
   145	
   146	DENY_REASONS=()
   147	_STATE_INITIALIZED=0
   148	
   149	# Lazily populate BRANCH_NAME / BRANCH_STATE / BRANCH_AHEAD / PR_STATE etc.
   150	# Only the M1 push and M2 branch-create paths need this; M7 destructive
   151	# patterns and M3 resume-merged use cheaper helpers.
   152	_ensure_branch_state() {
   153	  if [ "${_STATE_INITIALIZED:-0}" = "1" ]; then
   154	    return 0
   155	  fi
   156	  _get_branch_state 2>/dev/null || true
   157	  _STATE_INITIALIZED=1
   158	  return 0
   159	}
   160	
   161	# Override advice that is true for the rule that fired (spec 031, F2). In a
   162	# sandboxed session a prefix keeps SANDBOX_CHAINED_GIT's command sandboxed, so
   163	# its advice names when the override helps and what works instead.
   164	_override_advice() {
   165	  case "$1" in
   166	    SANDBOX_CHAINED_GIT)
   167	      printf '%s' "(a prefix keeps it sandboxed: use CLAUDE_ALLOW_SANDBOX_CHAINED_GIT=1 only if this session runs unsandboxed. Run the bare command alone from a shell already in the repo; from another dir push without -u, or put --no-track after -c <branch>)" ;;
   168	    *)
   169	      printf '%s' "(override: prefix the command with CLAUDE_ALLOW_${1}=1)" ;;
   170	  esac
   171	}
   172	
   173	# The reference file under references/ that explains a rule (spec 031, F4).
   174	# Prints nothing for a rule without its own reference.
   175	_reference_for() {
   176	  case "$1" in
   177	    SANDBOX_*|HOOKSPATH_OVERRIDE)
   178	      printf '%s' "sandbox-and-git-config.md" ;;
   179	    FORCE_PUSH)
   180	      printf '%s' "force-push-safety.md" ;;
   181	    PUSH_TO_CLOSED_PR|RESUME_MERGED_BRANCH)
   182	      printf '%s' "squash-merge-trap.md" ;;
   183	    BRANCH_FROM_UNFINISHED)
   184	      printf '%s' "branch-lifecycle.md" ;;
   185	    RESET_HARD|CLEAN_FORCE|DESTRUCTIVE_*|STASH_DESTROY|REFLOG_EXPIRE|FORCE_BRANCH_DELETE|REMOTE_BRANCH_DELETE|NO_VERIFY)
   186	      printf '%s' "destructive-ops.md" ;;
   187	    MERGE_WITH_FINDINGS)
   188	      printf '%s' "INDEX.md" ;;
   189	  esac
   190	}
   191	
   192	# Append a denial reason to the cascading-denial accumulator. Always 0.
   193	_record_deny() {
   194	  local rule="$1" msg="$2" advice
   195	  advice="$(_override_advice "$rule")"
   196	  DENY_REASONS+=("[${rule}] ${msg} ${advice}")
   197	  return 0
   198	}
   199	
   200	# Pattern-match dispatcher entry: if no override is set, accumulate the
   201	# denial; if an override is set, override.sh consumes it (audit + sentinel)
   202	# and we silently allow. ALWAYS returns 0 so set -e wouldn't abort even if
   203	# the pattern dispatch chain were rewritten to use it.
   204	#
   205	# Several patterns can name one rule (`git restore --staged .` matches two
   206	# DESTRUCTIVE_RESTORE patterns; `git checkout . && git checkout -- x` matches
   207	# twice). The override is consumed once per command: a second consume inside
   208	# the 5 s double-tap window is refused, which used to deny a command its
   209	# override had just allowed. A rule already overridden in this invocation is
   210	# therefore allowed again without consuming.
   211	_OVERRIDDEN_RULES=" "
   212	_maybe_deny() {
   213	  local rule="$1" msg="$2"
   214	  case "$_OVERRIDDEN_RULES" in *" $rule "*) return 0 ;; esac
   215	  if _check_and_consume_override "$rule"; then
   216	    _OVERRIDDEN_RULES="${_OVERRIDDEN_RULES}${rule} "
   217	    return 0
   218	  fi
   219	  _record_deny "$rule" "$msg"
   220	  return 0
   221	}
   222	
   223	# Variant for git config core.hooksPath: allowed silently when the
   224	# /tcs-git-helpers:git-setup skill has set the sentinel env-var; otherwise
   225	# fall through to standard override / deny semantics.
   226	_maybe_check_setup_sentinel() {
   227	  local rule="$1" msg="$2"
   228	  if [ "${TCS_GIT_HELPERS_SETUP_ACTIVE:-0}" = "1" ]; then
   229	    return 0
   230	  fi
   231	  if _check_and_consume_override "$rule"; then

### plugins/tcs-git-helpers/tests/bats/block-bad-git-ops.bats (lines 875-974)

   875	}
   876	
   877	# ----------------------------------------------------------------------
   878	# Rule-specific References line (spec 031, F4 — SDD AC-4.1 / AC-4.2)
   879	# ----------------------------------------------------------------------
   880	
   881	# The References line of the denial, read from the JSON (stderr notes mix in).
   882	_references_line() {
   883	  printf '%s\n' "$output" | grep -F '"hookSpecificOutput"' \
   884	    | jq -r '.hookSpecificOutput.permissionDecisionReason // empty' \
   885	    | grep '^References: '
   886	}
   887	
   888	@test "F4 FORCE_PUSH cites only force-push-safety.md" {
   889	  export CLAUDE_PLUGIN_ROOT="/r"
   890	  run _run_hook_with_cmd "git push --force origin main"
   891	  _assert_deny_for_rule "FORCE_PUSH"
   892	  [ "$(_references_line)" = "References: /r/references/force-push-safety.md" ]
   893	}
   894	
   895	@test "F4 HOOKSPATH_OVERRIDE cites only sandbox-and-git-config.md" {
   896	  export CLAUDE_PLUGIN_ROOT="/r"
   897	  run _run_hook_with_cmd "git config core.hooksPath .githooks"
   898	  _assert_deny_for_rule "HOOKSPATH_OVERRIDE"
   899	  [ "$(_references_line)" = "References: /r/references/sandbox-and-git-config.md" ]
   900	}
   901	
   902	@test "F4 RESET_HARD + FORCE_PUSH list both references, each once, first-matched first" {
   903	  export CLAUDE_PLUGIN_ROOT="/r"
   904	  run _run_hook_with_cmd "git reset --hard && git push --force origin main"
   905	  _assert_deny_for_rule "RESET_HARD"
   906	  _has "$output" "[FORCE_PUSH]"
   907	  [ "$(_references_line)" = "References: /r/references/destructive-ops.md, /r/references/force-push-safety.md" ]
   908	}
   909	
   910	@test "F4 two rules sharing a reference cite it once" {
   911	  export CLAUDE_PLUGIN_ROOT="/r"
   912	  run _run_hook_with_cmd "git reset --hard && git clean -fd"
   913	  _assert_deny_for_rule "RESET_HARD"
   914	  _has "$output" "[CLEAN_FORCE]"
   915	  [ "$(_references_line)" = "References: /r/references/destructive-ops.md" ]
   916	}
   917	
   918	@test "F4 NO_VERIFY cites only destructive-ops.md, not the three defaults (#390)" {
   919	  export CLAUDE_PLUGIN_ROOT="/r"
   920	  run _run_hook_with_cmd "git commit --no-verify -m wip"
   921	  _assert_deny_for_rule "NO_VERIFY"
   922	  [ "$(_references_line)" = "References: /r/references/destructive-ops.md" ]
   923	}
   924	
   925	@test "F4 every file _reference_for maps to exists under references/" {
   926	  local body files f
   927	  body="$(awk '/^_reference_for\(\)/ { p=1 } p { print } p && /^\}/ { exit }' \
   928	    "$PLUGIN_ROOT/scripts/block-bad-git-ops.sh")"
   929	  [ -n "$body" ]
   930	  files="$(printf '%s\n' "$body" | grep -oE '[A-Za-z-]+\.md' | sort -u)"
   931	  [ "$(printf '%s\n' "$files" | wc -l | tr -d ' ')" = "6" ]
   932	  for f in $files; do
   933	    [ -f "$PLUGIN_ROOT/references/$f" ] \
   934	      || { echo "mapped reference missing: references/$f" >&2; return 1; }
   935	  done
   936	}
   937	
   938	@test "M3 squash-merge-trap reference resolves \$CLAUDE_PLUGIN_ROOT" {
   939	  export CLAUDE_PLUGIN_ROOT="/sentinel/plugin/root"
   940	  cd "$REPOS_ROOT/squash-merged"
   941	  # Switch to main first so the branch-resume regex fires (mirrors M3 fixture
   942	  # test convention at line 614).
   943	  git checkout -q main
   944	  run _run_hook_with_cmd "git checkout feat/squashed"
   945	  [ "$status" -eq 0 ]
   946	  [[ "$output" == *"/sentinel/plugin/root/references/squash-merge-trap.md"* ]] \
   947	    || { echo "expected resolved squash-merge-trap path, got: $output" >&2; return 1; }
   948	  [[ "$output" != *'${CLAUDE_PLUGIN_ROOT}'* ]] \
   949	    || { echo "found unresolved literal in output: $output" >&2; return 1; }
   950	}
   951	
   952	# ----------------------------------------------------------------------
   953	# Performance smoke — non-push ≤ 80ms p99 budget (loose check, single run)
   954	# ----------------------------------------------------------------------
   955	
   956	@test "perf: non-push pattern completes under 1s smoke threshold" {
   957	  # Loose smoke; not statistical p99. Asserts we're not catastrophically slow
   958	  # (e.g., accidentally running gh on every invocation). Uses perl for
   959	  # subsecond precision since `date +%s` rounds to whole seconds and would
   960	  # report 1000ms whenever the call straddles a second boundary.
   961	  cd "$REPOS_ROOT/clean-unmerged"
   962	  local t0 t1 elapsed_ms
   963	  t0=$(perl -MTime::HiRes -e 'printf "%d", Time::HiRes::time()*1000')
   964	  _run_hook_with_cmd "git reset --hard" >/dev/null 2>&1 || true
   965	  t1=$(perl -MTime::HiRes -e 'printf "%d", Time::HiRes::time()*1000')
   966	  elapsed_ms=$((t1 - t0))
   967	  [ "$elapsed_ms" -lt "$(_perf_budget 1000)" ] \
   968	    || { echo "non-push hook took ${elapsed_ms}ms (>1000ms smoke threshold)" >&2; return 1; }
   969	}
   970	
   971	# ----------------------------------------------------------------------
   972	# T1.2: _is_ahead_of_merged helper unit tests (ADR-8 / M1-AC2)
   973	#
   974	# _is_ahead_of_merged <branch> <merged_sha> lives in block-bad-git-ops.sh.

### plugins/tcs-git-helpers/tests/bats/merge-with-findings.bats (lines 31-129)

    31	  AUDIT_FILE="$CLAUDE_PLUGIN_DATA/audit/overrides.jsonl"
    32	  GH_STUB_ARGV_LOG="$BATS_TEST_TMPDIR/gh-argv"
    33	  : > "$GH_STUB_ARGV_LOG"
    34	  PATH="$FIXTURE_DIR/gh_stubs:$PATH"
    35	  GH_STUB_SCENARIO="merge-findings"
    36	  export CLAUDE_PLUGIN_DATA GH_STUB_ARGV_LOG PATH GH_STUB_SCENARIO
    37	  unset CLAUDE_ALLOW_MERGE_WITH_FINDINGS CLAUDE_ALLOW_GIT_BAD_OPS
    38	  cd "$REPOS_ROOT/clean-unmerged"
    39	}
    40	
    41	teardown() {
    42	  cd /
    43	  if [ -n "${CLAUDE_PLUGIN_DATA:-}" ] && [ -d "$CLAUDE_PLUGIN_DATA" ]; then
    44	    rm -rf "$CLAUDE_PLUGIN_DATA"
    45	  fi
    46	}
    47	
    48	load 'lib/helpers'
    49	
    50	_reason() {
    51	  printf '%s' "$output" | jq -r '.hookSpecificOutput.permissionDecisionReason // empty'
    52	}
    53	
    54	_gh_calls() { cat "$GH_STUB_ARGV_LOG"; }
    55	
    56	# --- deny ---------------------------------------------------------------
    57	
    58	@test "merge with findings: denies and counts every kind" {
    59	  run --separate-stderr _run_hook_with_cmd "gh pr merge 50 --squash"
    60	  _assert_deny_for_rule "MERGE_WITH_FINDINGS"
    61	  reason="$(_reason)"
    62	  _has "$reason" "PR #50 is not ready"
    63	  _has "$reason" "1 unresolved thread(s), 1 change request(s), 1 code scanning alert(s), 1 new comment(s), 2 running check(s)"
    64	  _has "$reason" "CLAUDE_ALLOW_MERGE_WITH_FINDINGS=1"
    65	  _has "$reason" "gh pr checks 50 --watch"
    66	}
    67	
    68	@test "merge with findings: the override advice keeps its wording" {
    69	  run --separate-stderr _run_hook_with_cmd "gh pr merge 50 --squash"
    70	  _assert_deny_for_rule "MERGE_WITH_FINDINGS"
    71	  _has "$(_reason)" "gh pr checks 50 --watch (override: prefix the command with CLAUDE_ALLOW_MERGE_WITH_FINDINGS=1)"
    72	}
    73	
    74	@test "merge with findings: alone, it cites only INDEX.md, not the three defaults (#390)" {
    75	  export CLAUDE_PLUGIN_ROOT="/r"
    76	  run --separate-stderr _run_hook_with_cmd "gh pr merge 50 --squash"
    77	  _assert_deny_for_rule "MERGE_WITH_FINDINGS"
    78	  [ "$(_reason | grep '^References: ')" = "References: /r/references/INDEX.md" ]
    79	}
    80	
    81	@test "merge with findings: beside RESET_HARD both references are listed (#390)" {
    82	  export CLAUDE_PLUGIN_ROOT="/r"
    83	  run --separate-stderr _run_hook_with_cmd "git reset --hard && gh pr merge 50 --squash"
    84	  _assert_deny_for_rule "MERGE_WITH_FINDINGS"
    85	  _has "$(_reason)" "[RESET_HARD]"
    86	  [ "$(_reason | grep '^References: ')" = "References: /r/references/destructive-ops.md, /r/references/INDEX.md" ]
    87	}
    88	
    89	@test "merge with findings: the override advice comes from _override_advice (spec 031)" {
    90	  # One function writes every override line: the literal appears once in
    91	  # the hook, inside _override_advice.
    92	  run grep -cF "(override: prefix the command with" "$HOOK"
    93	  [ "$output" = "1" ]
    94	}
    95	
    96	@test "merge with findings: names the findings, at most five, then a pointer" {
    97	  run --separate-stderr _run_hook_with_cmd "gh pr merge 50 --squash"
    98	  reason="$(_reason)"
    99	  _has "$reason" "unresolved thread scripts/live-open.mjs:36 github-advanced-security: CodeQL / Improper code sanitization"
   100	  _has "$reason" "changes requested by alice"
   101	  _has "$reason" "code scanning alert #2 js/bad-code-sanitization scripts/live-open.mjs:36"
   102	  _has "$reason" "comment by bob after the last commit: Heads-up"
   103	  _has "$reason" "check still running: Analyze (javascript-typescript)"
   104	  _has "$reason" "and 1 more (gh pr view 50 --comments)"
   105	  _lacks "$reason" "ci/legacy"
   106	}
   107	
   108	@test "merge with findings: resolved, outdated, own, earlier, hidden and finished items do not count" {
   109	  run --separate-stderr _run_hook_with_cmd "gh pr merge 50"
   110	  reason="$(_reason)"
   111	  _lacks "$reason" "resolved.mjs"
   112	  _lacks "$reason" "outdated.mjs"
   113	  _lacks "$reason" "own note by the author"
   114	  _lacks "$reason" "old remark before the fix"
   115	  _lacks "$reason" "hidden spam"
   116	  _lacks "$reason" "Analyze (actions)"
   117	  _lacks "$reason" "review by github-advanced-security"
   118	}
   119	
   120	@test "merge with findings: an approving review with a body is not a finding, a commenting one is (#358)" {
   121	  export GH_STUB_SCENARIO="merge-review-bodies"
   122	  run --separate-stderr _run_hook_with_cmd "gh pr merge 52 --auto --squash"
   123	  _assert_deny_for_rule "MERGE_WITH_FINDINGS"
   124	  reason="$(_reason)"
   125	  _has "$reason" "PR #52 is not ready: 1 new comment(s)"
   126	  _has "$reason" "review by erin after the last commit: Consider renaming the helper."
   127	  _lacks "$reason" "dave"
   128	}
   129	

### plugins/tcs-git-helpers/tests/bats/rule_docs_drift.bats (lines 1-95)

     1	#!/usr/bin/env bats
     2	# Drift guard between the rule IDs the guards emit and the docs that name them
     3	# (spec 031, SDD C3, issue #351).
     4	#
     5	#   T1  every emitted rule ID occurs in skills/git/SKILL.md
     6	#   T2  every rule ID in the skill's action-table "Guard rule" column, and every
     7	#       bracketed [RULE_ID] in references/*.md, is emitted (ASK_ family exempt)
     8	#   T3  every CLAUDE_ALLOW_* name in SKILL.md and references/*.md is a valid
     9	#       override
    10	#   T4  the extractor itself finds the rules (non-empty, known members)
    11	#   T5  every rule of block-bad-git-ops.sh has a refusal reference, and it is
    12	#       one the skill's action table names for that rule (#390)
    13	#
    14	# The checks are functions that take paths, so the negative tests run them
    15	# against temp copies and assert that they fail and name the offender.
    16	#
    17	# Extractor blind spot: a rule emitted through a fifth call form is not
    18	# extracted and T4 still passes. Whoever adds a call form adds its grep line
    19	# to _rules_emitted (and to SDD C3).
    20	#
    21	# bash 3.2: grep -E / sed -E / awk only.
    22	
    23	load 'lib/helpers'
    24	
    25	PLUGIN_ROOT="${BATS_TEST_DIRNAME}/../.."
    26	SCRIPTS_DIR="${PLUGIN_ROOT}/scripts"
    27	SKILL_MD="${PLUGIN_ROOT}/skills/git/SKILL.md"
    28	REFS_DIR="${PLUGIN_ROOT}/references"
    29	
    30	# Bracketed upper-case tokens in references that are documented placeholders,
    31	# not rule IDs.
    32	PLACEHOLDER_TOKENS=" RULE RULE_ID NAME "
    33	
    34	# ---------------------------------------------------------------------------
    35	# Extractor and checks
    36	# ---------------------------------------------------------------------------
    37	
    38	# Args: script files. Prints the rule IDs they emit, one per line, sorted.
    39	_rules_in_files() {
    40	  {
    41	    grep -hoE '_maybe_deny [A-Z][A-Z_]+' "$@" | awk '{print $2}'
    42	    grep -hoE '_maybe_check_setup_sentinel [A-Z][A-Z_]+' "$@" | awk '{print $2}'
    43	    grep -hoE 'rule="[A-Z][A-Z_]+"' "$@" | sed -E 's/rule="([A-Z_]+)"/\1/'
    44	    grep -hoE '_check_and_consume_override "[A-Z][A-Z_]+"' "$@" | sed -E 's/.*"([A-Z_]+)"/\1/'
    45	  } | sort -u
    46	}
    47	
    48	# Args: scripts dir. Prints the emitted rule IDs, one per line, sorted.
    49	_rules_emitted() {
    50	  _rules_in_files "$1"/*.sh "$1"/lib/*.sh
    51	}
    52	
    53	# Args: emitted-IDs list, token. True when the token is an emitted ID.
    54	_is_emitted() {
    55	  printf '%s\n' "$1" | grep -qxF -- "$2"
    56	}
    57	
    58	# Args: scripts dir, SKILL.md. Prints "<skill>: missing <ID>" per emitted ID
    59	# the skill does not name; fails when any is missing.
    60	_check_skill_names_every_rule() {
    61	  local rules id bad=0
    62	  rules=$(_rules_emitted "$1")
    63	  for id in $rules; do
    64	    if grep -qE "(^|[^A-Z_])${id}([^A-Z_]|\$)" "$2"; then
    65	      continue
    66	    fi
    67	    printf '%s: missing %s\n' "$2" "$id"
    68	    bad=1
    69	  done
    70	  return "$bad"
    71	}
    72	
    73	# Args: SKILL.md. Prints the tokens of the action table's "Guard rule" column.
    74	_action_table_rules() {
    75	  awk -F'|' '
    76	    /^\| *Action *\| *Guard rule *\|/ { in_table = 1; next }
    77	    in_table && !/^\|/ { in_table = 0 }
    78	    in_table && /^\|[-| ]+\|$/ { next }
    79	    in_table { print $3 }
    80	  ' "$1" | tr ',' '\n' | sed -E 's/^ +//; s/ +$//' | grep -v '^$'
    81	}
    82	
    83	# Args: references dir. Prints "<file>\t<token>" for every bracketed
    84	# upper-case token that is not a Markdown link label.
    85	_reference_bracket_tokens() {
    86	  local f
    87	  for f in "$1"/*.md; do
    88	    grep -oE '\[[A-Z][A-Z_]{3,}\]\(?' "$f" \
    89	      | grep -vE '\($' \
    90	      | sed -E 's/^\[//; s/\]$//' \
    91	      | awk -v f="$f" '{print f "\t" $0}'
    92	  done
    93	}
    94	
    95	# Args: scripts dir, SKILL.md, references dir. Prints "<file>: unknown rule

### plugins/tcs-git-helpers/tests/bats/rule_docs_drift.bats (lines 104-208)

   104	    bad=1
   105	  done
   106	  while IFS="$(printf '\t')" read -r file tok; do
   107	    [ -n "$tok" ] || continue
   108	    case "$tok" in ASK_*) continue ;; esac
   109	    case "$PLACEHOLDER_TOKENS" in *" $tok "*) continue ;; esac
   110	    _is_emitted "$rules" "$tok" && continue
   111	    printf '%s: unknown rule %s\n' "$file" "$tok"
   112	    bad=1
   113	  done <<EOF
   114	$(_reference_bracket_tokens "$3")
   115	EOF
   116	  return "$bad"
   117	}
   118	
   119	# Args: emitted-IDs list, override name (a trailing "<" marks a placeholder
   120	# such as CLAUDE_ALLOW_<RULE>). True when the name is a valid override.
   121	_is_valid_override() {
   122	  local name="$2"
   123	  case "$name" in
   124	    CLAUDE_ALLOW_\<) return 0 ;;            # CLAUDE_ALLOW_<RULE>, <OP>, ...
   125	    CLAUDE_ALLOW_ASK_*) return 0 ;;          # user-configured ASK_ family
   126	    *\<) return 1 ;;                         # placeholder with a bogus prefix
   127	    CLAUDE_ALLOW_GIT_BAD_OPS|CLAUDE_ALLOW_MAIN_EDITS) return 0 ;;
   128	  esac
   129	  _is_emitted "$1" "${name#CLAUDE_ALLOW_}"
   130	}
   131	
   132	# Args: scripts dir, SKILL.md, references dir. Prints "<file>: unknown
   133	# override <NAME>" per invalid override name; fails when any is found.
   134	_check_overrides_valid() {
   135	  local rules f name bad=0
   136	  rules=$(_rules_emitted "$1")
   137	  for f in "$2" "$3"/*.md; do
   138	    for name in $(grep -oE 'CLAUDE_ALLOW_[A-Z_]*<?' "$f" | sort -u); do
   139	      _is_valid_override "$rules" "$name" && continue
   140	      printf '%s: unknown override %s\n' "$f" "$name"
   141	      bad=1
   142	    done
   143	  done
   144	  return "$bad"
   145	}
   146	
   147	# Args: SKILL.md, rule ID. Prints the reference file name (no path, no
   148	# anchor) of every action-table row whose Guard rule column names the rule.
   149	_action_table_refs_for() {
   150	  awk -F'|' -v rule="$2" '
   151	    /^\| *Action *\| *Guard rule *\|/ { in_table = 1; next }
   152	    in_table && !/^\|/ { in_table = 0 }
   153	    in_table && /^\|[-| ]+\|$/ { next }
   154	    in_table {
   155	      n = split($3, ids, ",")
   156	      for (i = 1; i <= n; i++) {
   157	        gsub(/^ +| +$/, "", ids[i])
   158	        if (ids[i] == rule && match($5, /references\/[^)#]+/))
   159	          print substr($5, RSTART + 11, RLENGTH - 11)
   160	      }
   161	    }
   162	  ' "$1"
   163	}
   164	
   165	# Args: guard script, SKILL.md. Prints "<rule>: ..." per rule the script
   166	# emits whose refusal reference is missing or differs from every action-table
   167	# row of that rule; fails when any is found (#390).
   168	_check_refusal_references_match_skill() {
   169	  local id ref table bad=0
   170	  eval "$(awk '/^_reference_for\(\)/ { p = 1 } p { print } p && /^\}/ { exit }' "$1")"
   171	  for id in $(_rules_in_files "$1"); do
   172	    ref=$(_reference_for "$id")
   173	    table=$(_action_table_refs_for "$2" "$id")
   174	    if [ -z "$ref" ]; then
   175	      printf '%s: no reference mapped (skill: %s)\n' "$id" "$(printf '%s' "$table" | tr '\n' ' ')"
   176	      bad=1
   177	    elif printf '%s\n' "$table" | grep -qxF -- "$ref"; then
   178	      continue
   179	    else
   180	      printf '%s: refusal cites %s, skill: %s\n' "$id" "$ref" "$(printf '%s' "$table" | tr '\n' ' ')"
   181	      bad=1
   182	    fi
   183	  done
   184	  return "$bad"
   185	}
   186	
   187	# Copies SKILL.md and references into a temp tree for the negative cases.
   188	_copy_docs() {
   189	  TMP_SKILL="$BATS_TEST_TMPDIR/SKILL.md"
   190	  TMP_REFS="$BATS_TEST_TMPDIR/references"
   191	  cp "$SKILL_MD" "$TMP_SKILL"
   192	  mkdir -p "$TMP_REFS"
   193	  cp "$REFS_DIR"/*.md "$TMP_REFS"/
   194	}
   195	
   196	# ---------------------------------------------------------------------------
   197	# T4 — the extractor
   198	# ---------------------------------------------------------------------------
   199	
   200	@test "T4: extractor finds the emitted rules, including both call-form edge cases" {
   201	  run _rules_emitted "$SCRIPTS_DIR"
   202	  [ "$status" -eq 0 ]
   203	  [ -n "$output" ]
   204	  _has "$output" "SANDBOX_CHAINED_GIT"
   205	  _has "$output" "BRANCH_FROM_UNFINISHED"
   206	  _has "$output" "HOOKSPATH_OVERRIDE"
   207	  _has "$output" "WORKTREE_EXIT_WITH_CHANGES"
   208	  _has "$output" "MERGE_WITH_FINDINGS"
UNTRUSTED-64834db77e39de22d93d2fc8b3389127 END
The untrusted data has ended. Return your verdict now.
