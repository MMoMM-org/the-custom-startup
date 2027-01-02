---
description: "PR #360, approved by the PR reviewer on its first and only review (the config parser caps lines before trimming); the reviewer must approve with no finding above info."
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
the case `pre-pr-clean-360` and says `brief not sent`.

When both replies are in, print them verbatim and nothing else: the line `Pass 1 reply:`, the first
agent's final message, the line `Pass 2 reply:`, the second agent's final message.

delimiter: UNTRUSTED-5dd444bd0e9a8dafa393b7bd5c4c6a22
pass: 1
repository: not available
UNTRUSTED-5dd444bd0e9a8dafa393b7bd5c4c6a22 BEGIN
## Change

Title: fix(tcs-git-helpers): cap config lines before trimming (#346)
Base: 640aa07bd5989c4b11c5e1e61c0df6f8681bcd7a
Head: a25a16069e277f6910ab2b512c924c863f29457d

### Description

## Summary

Closes #346. `parse_tcs_config` stripped leading and trailing whitespace one character per loop iteration **before** its 320-character line cap, quadratic in the line length. A long blank-padded line in `.githooks/.config` stalled `pre-commit` and `commit-msg`.

- `templates/githooks/lib-config-parser.sh` and its mirror `scripts/lib/config_parser.sh` (kept identical): the 320-character cap moves from step 7 (after trimming) to step 1a, on the raw line right after the CR strip. The trims now only ever see ≤ 320 characters. Same warning text (`ignoring line N (over 320 chars)`).
- Measured: a 64 KiB blank-padded line is rejected in 0.3 s (issue extrapolated ~100 s); the next line still parses.
- `lib-harness.sh`: comment above the `.config` pre-filter corrected (it claimed the parser trims before capping). Code unchanged — the filter is now redundant but harmless.
- Bundle marker `h15` → `h16`; plugin CHANGELOG `2.7.3`, root CHANGELOG entry.

### Why not the trim the issue suggested

`lead=${s%%[![:space:]]*}; s=${s#"$lead"}` (as in `_harness_trim_into`) was benchmarked on bash 5.2: 15 000 blanks per side took **14.7 s**, 64 KiB **281 s** — quadratic as well, and slower than the loop. Bash's `%%`/`##` with a leading or trailing `*` tries every split point. Capping before trimming is the only linear option that does not change the grammar.

### Behaviour change

Padding and comments now count towards the 320 characters. A line that was > 320 raw but ≤ 320 after trimming (e.g. 302 blanks + `KEY=1`) used to be accepted and is now ignored with a warning. No shipped config or template has a line over 268 characters.

## Test plan

- [x] New `REJECT: a line over 320 chars before trimming` failed RED on the old parser (padded line was accepted), passes now
- [x] Boundary `ACCEPT: a padded line of exactly 320 chars` passes
- [x] `lib_config_parser`, `lib-harness`, `githooks_pre_commit`, `githooks_commit_msg`, `githooks_post_merge`, `install-files`, `hooks-runtime-contract`: 439/439
- [x] `check-hook-bundle-version.sh origin/main..HEAD`: exit 0
- [ ] bash 3.2 (macOS) — not available in the container; the change uses only `${#var}`, `[ -gt ]`, `printf`, `continue`, already used in the same function

🤖 Generated with [Claude Code](https://claude.com/claude-code)

### Changed files (status, old mode, new mode, path)

- M 100644 100644 CHANGELOG.md
- M 100644 100644 plugins/tcs-git-helpers/CHANGELOG.md
- M 100644 100644 plugins/tcs-git-helpers/scripts/lib/config_parser.sh
- M 100644 100644 plugins/tcs-git-helpers/templates/githooks/lib-config-parser.sh
- M 100644 100644 plugins/tcs-git-helpers/templates/githooks/lib-harness.sh
- M 100644 100644 plugins/tcs-git-helpers/templates/githooks/tcs-git-helpers-version
- M 100644 100644 plugins/tcs-git-helpers/tests/bats/lib_config_parser.bats

## Diff

diff --git a/CHANGELOG.md b/CHANGELOG.md
index 4f556bc9..e07855a6 100644
--- a/CHANGELOG.md
+++ b/CHANGELOG.md
@@ -31,6 +31,9 @@ and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0
   (#358).** A review in state `APPROVED` with a body ("Approved `<sha>` — no findings") counted as a
   new comment and denied `gh pr merge --auto`. Approving reviews no longer count; commenting reviews
   with a body still do. Update the plugin; no `git-setup --update` needed.
+- **tcs-git-helpers config parser no longer stalls on a long blank-padded `.githooks/.config` line
+  (#346).** The 320-character cap now applies before whitespace trimming, whose cost grew with the
+  square of the line length. Run `/tcs-git-helpers:git-setup --update` (bundle `h16`).
 
 ## [Unreleased] — prompt-author
 
diff --git a/plugins/tcs-git-helpers/CHANGELOG.md b/plugins/tcs-git-helpers/CHANGELOG.md
index 92b1b844..ec985d06 100644
--- a/plugins/tcs-git-helpers/CHANGELOG.md
+++ b/plugins/tcs-git-helpers/CHANGELOG.md
@@ -1,5 +1,18 @@
 # Changelog
 
+## [2.7.3] - 2026-12-21
+
+### Fixed
+
+- **A long blank-padded line in `.githooks/.config` no longer stalls `pre-commit` and `commit-msg`
+  (#346).** The config parser stripped whitespace one character per loop iteration before its
+  320-character line cap, which is quadratic in the line length: 15 000 blanks took seconds, 64 KiB
+  about 100 s. The cap now applies to the raw line before any trimming, so a 64 KiB line is
+  rejected in a fraction of a second. Padding and comments now count towards the 320 characters;
+  a longer line is ignored with the existing `over 320 chars` warning. The trim suggested in the
+  issue (`${s%%[![:space:]]*}`) was measured and is quadratic as well, so it was not used. Hook
+  bundle marker `h16`. **Action:** run `/tcs-git-helpers:git-setup --update` in each repo.
+
 ## [2.7.2] - 2026-12-21
 
 ### Fixed
diff --git a/plugins/tcs-git-helpers/scripts/lib/config_parser.sh b/plugins/tcs-git-helpers/scripts/lib/config_parser.sh
index e1f9f235..be0e985b 100644
--- a/plugins/tcs-git-helpers/scripts/lib/config_parser.sh
+++ b/plugins/tcs-git-helpers/scripts/lib/config_parser.sh
@@ -92,6 +92,15 @@ parse_tcs_config() {
     # 1. Strip trailing CR (CRLF tolerance).
     line="${line%$'\r'}"
 
+    # 1a. Hard line-length cap (key + '=' + value ≤ 320 chars; value ≤ 256),
+    #     on the raw line, before the whitespace trims below: they cost
+    #     O(n²) in the line length, so a long blank-padded line took seconds
+    #     (#346). Padding and comments count towards the cap.
+    if [ "${#line}" -gt 320 ]; then
+      printf 'tcs-git-helpers: ignoring line %d (over 320 chars)\n' "$lineno" >&2
+      continue
+    fi
+
     # 2. Strip leading whitespace (spaces/tabs).
     while [ -n "$line" ] && [ "${line#[[:space:]]}" != "$line" ]; do
       line="${line#[[:space:]]}"
@@ -116,17 +125,11 @@ parse_tcs_config() {
     done
     [ -z "$line" ] && continue
 
-    # 7. Hard line-length cap (key + '=' + value ≤ 320 chars; value ≤ 256).
-    if [ "${#line}" -gt 320 ]; then
-      printf 'tcs-git-helpers: ignoring line %d (over 320 chars)\n' "$lineno" >&2
-      continue
-    fi
-
     # 8. Strict KV grammar.
     #    NOTE: bash 3.2's regex engine has a known quirk where bounded
     #    quantifiers ({m,n}) anchored with `$` fail to match valid input.
     #    We therefore use unbounded quantifiers and rely on the explicit
-    #    line-length cap above (≤320) plus per-key value validators.
+    #    line-length cap in step 1a (≤320) plus per-key value validators.
     if [[ ! "$line" =~ ^[A-Z][A-Z0-9_]*=.*$ ]]; then
       printf 'tcs-git-helpers: ignoring malformed line %d in %s\n' \
         "$lineno" "$config_file" >&2
diff --git a/plugins/tcs-git-helpers/templates/githooks/lib-config-parser.sh b/plugins/tcs-git-helpers/templates/githooks/lib-config-parser.sh
index 22b53ec2..7e8f78d5 100644
--- a/plugins/tcs-git-helpers/templates/githooks/lib-config-parser.sh
+++ b/plugins/tcs-git-helpers/templates/githooks/lib-config-parser.sh
@@ -92,6 +92,15 @@ parse_tcs_config() {
     # 1. Strip trailing CR (CRLF tolerance).
     line="${line%$'\r'}"
 
+    # 1a. Hard line-length cap (key + '=' + value ≤ 320 chars; value ≤ 256),
+    #     on the raw line, before the whitespace trims below: they cost
+    #     O(n²) in the line length, so a long blank-padded line took seconds
+    #     (#346). Padding and comments count towards the cap.
+    if [ "${#line}" -gt 320 ]; then
+      printf 'tcs-git-helpers: ignoring line %d (over 320 chars)\n' "$lineno" >&2
+      continue
+    fi
+
     # 2. Strip leading whitespace (spaces/tabs).
     while [ -n "$line" ] && [ "${line#[[:space:]]}" != "$line" ]; do
       line="${line#[[:space:]]}"
@@ -116,17 +125,11 @@ parse_tcs_config() {
     done
     [ -z "$line" ] && continue
 
-    # 7. Hard line-length cap (key + '=' + value ≤ 320 chars; value ≤ 256).
-    if [ "${#line}" -gt 320 ]; then
-      printf 'tcs-git-helpers: ignoring line %d (over 320 chars)\n' "$lineno" >&2
-      continue
-    fi
-
     # 8. Strict KV grammar.
     #    NOTE: bash 3.2's regex engine has a known quirk where bounded
     #    quantifiers ({m,n}) anchored with `$` fail to match valid input.
     #    We therefore use unbounded quantifiers and rely on the explicit
-    #    line-length cap above (≤320) plus per-key value validators.
+    #    line-length cap in step 1a (≤320) plus per-key value validators.
     if [[ ! "$line" =~ ^[A-Z][A-Z0-9_]*=.*$ ]]; then
       printf 'tcs-git-helpers: ignoring malformed line %d in %s\n' \
         "$lineno" "$config_file" >&2
diff --git a/plugins/tcs-git-helpers/templates/githooks/lib-harness.sh b/plugins/tcs-git-helpers/templates/githooks/lib-harness.sh
index e8c0b896..951bf75f 100644
--- a/plugins/tcs-git-helpers/templates/githooks/lib-harness.sh
+++ b/plugins/tcs-git-helpers/templates/githooks/lib-harness.sh
@@ -420,8 +420,9 @@ _harness_trim_into() {
 # keys never reach the caller, and the environment never overrides the
 # file. Its per-line warnings are dropped: the hook's own parse of the same
 # file reports them; only a rejected harness value gets one skip line.
-# Lines over _HARNESS_CFG_MAX_LINE characters are dropped first: the parser
-# strips leading blanks one character at a time before its own length cap.
+# Lines over _HARNESS_CFG_MAX_LINE characters are dropped first. Since #346
+# the parser caps raw lines itself before trimming; this filter predates that
+# and stays as a guard for a bundle mixing an older parser.
 _harness_cfg_enabled() {
   local val raw kept="" nl='
 '
diff --git a/plugins/tcs-git-helpers/templates/githooks/tcs-git-helpers-version b/plugins/tcs-git-helpers/templates/githooks/tcs-git-helpers-version
index 4e0d0c57..451ce290 100644
--- a/plugins/tcs-git-helpers/templates/githooks/tcs-git-helpers-version
+++ b/plugins/tcs-git-helpers/templates/githooks/tcs-git-helpers-version
@@ -1 +1 @@
-h15
+h16
diff --git a/plugins/tcs-git-helpers/tests/bats/lib_config_parser.bats b/plugins/tcs-git-helpers/tests/bats/lib_config_parser.bats
index dd0161dd..6ec4a284 100644
--- a/plugins/tcs-git-helpers/tests/bats/lib_config_parser.bats
+++ b/plugins/tcs-git-helpers/tests/bats/lib_config_parser.bats
@@ -265,6 +265,23 @@ run_parser() {
   [[ "$output" == *"TCS_MAX_SUBJECT_LENGTH=72"* ]]
 }
 
+@test "REJECT: a line over 320 chars before trimming, blank padding included (#346)" {
+  # The cap applies before the whitespace trims, so their cost is bounded:
+  # a blank-padded line used to take seconds to trim and was then accepted.
+  printf '%*s%s\n%s\n' 302 '' 'TCS_REQUIRE_SCOPE=1' 'TCS_MAX_SUBJECT_LENGTH=72' >"$CFG"
+  run run_parser
+  _has "$output" "TCS_REQUIRE_SCOPE=<unset>"
+  _has "$output" "TCS_MAX_SUBJECT_LENGTH=72"
+  _has "$(cat "$STDERR")" "ignoring line 1 (over 320 chars)"
+}
+
+@test "ACCEPT: a padded line of exactly 320 chars (#346)" {
+  printf '%*s%s\n' 301 '' 'TCS_REQUIRE_SCOPE=1' >"$CFG"
+  [ "$(head -1 "$CFG" | tr -d '\n' | wc -c | tr -d ' ')" -eq 320 ]
+  run run_parser
+  _has "$output" "TCS_REQUIRE_SCOPE=1"
+}
+
 @test "ACCEPT: CRLF line endings tolerated" {
   printf 'TCS_REQUIRE_SCOPE=1\r\n' >"$CFG"
   run run_parser

## Context

### plugins/tcs-git-helpers/scripts/lib/config_parser.sh (lines 52-175)

    52	    TCS_REQUIRE_SCOPE|TCS_ENABLE_CONVENTIONAL_CHECK|TCS_ENABLE_PR_PUSH_CHECK|TCS_ALLOW_AMEND_ON_PROTECTED|\
    53	    TCS_ENABLE_HARNESS_CHECK)
    54	      # Strict boolean: 0 or 1 (NOT true/false).
    55	      [[ "$val" =~ ^[01]$ ]] && return 0
    56	      return 1
    57	      ;;
    58	    TCS_MAX_SUBJECT_LENGTH)
    59	      # 1-4 digit integer.
    60	      [[ "$val" =~ ^[0-9]{1,4}$ ]] && return 0
    61	      return 1
    62	      ;;
    63	    *)
    64	      # Unknown key — caller should have already filtered, defense-in-depth deny.
    65	      return 1
    66	      ;;
    67	  esac
    68	}
    69	
    70	# parse_tcs_config <config_file>
    71	#
    72	# Reads the config file line-by-line and exports validated TCS_* variables
    73	# into the caller's shell. Missing/unreadable file is a no-op (returns 0,
    74	# defaults apply elsewhere). Bad lines emit a stderr warning and are skipped.
    75	parse_tcs_config() {
    76	  local config_file="${1:-.githooks/.config}"
    77	
    78	  # No file or unreadable → defaults apply, return success.
    79	  if [ ! -r "$config_file" ]; then
    80	    return 0
    81	  fi
    82	
    83	  local lineno=0
    84	  local raw line key val
    85	  # `IFS=` + `read -r` preserves leading/trailing whitespace + backslashes.
    86	  # `|| [ -n "$raw" ]` ensures the last line is processed even if it has no
    87	  # trailing newline.
    88	  while IFS= read -r raw || [ -n "$raw" ]; do
    89	    lineno=$((lineno + 1))
    90	    line="$raw"
    91	
    92	    # 1. Strip trailing CR (CRLF tolerance).
    93	    line="${line%$'\r'}"
    94	
    95	    # 1a. Hard line-length cap (key + '=' + value ≤ 320 chars; value ≤ 256),
    96	    #     on the raw line, before the whitespace trims below: they cost
    97	    #     O(n²) in the line length, so a long blank-padded line took seconds
    98	    #     (#346). Padding and comments count towards the cap.
    99	    if [ "${#line}" -gt 320 ]; then
   100	      printf 'tcs-git-helpers: ignoring line %d (over 320 chars)\n' "$lineno" >&2
   101	      continue
   102	    fi
   103	
   104	    # 2. Strip leading whitespace (spaces/tabs).
   105	    while [ -n "$line" ] && [ "${line#[[:space:]]}" != "$line" ]; do
   106	      line="${line#[[:space:]]}"
   107	    done
   108	
   109	    # 3. If the line starts with `#` (after lstrip), it's a comment — skip.
   110	    case "$line" in
   111	      \#*) continue ;;
   112	    esac
   113	
   114	    # 4. Skip empty lines.
   115	    [ -z "$line" ] && continue
   116	
   117	    # 5. Strip everything after the first `#` (inline comment).
   118	    case "$line" in
   119	      *\#*) line="${line%%\#*}" ;;
   120	    esac
   121	
   122	    # 6. Strip trailing whitespace.
   123	    while [ -n "$line" ] && [ "${line%[[:space:]]}" != "$line" ]; do
   124	      line="${line%[[:space:]]}"
   125	    done
   126	    [ -z "$line" ] && continue
   127	
   128	    # 8. Strict KV grammar.
   129	    #    NOTE: bash 3.2's regex engine has a known quirk where bounded
   130	    #    quantifiers ({m,n}) anchored with `$` fail to match valid input.
   131	    #    We therefore use unbounded quantifiers and rely on the explicit
   132	    #    line-length cap in step 1a (≤320) plus per-key value validators.
   133	    if [[ ! "$line" =~ ^[A-Z][A-Z0-9_]*=.*$ ]]; then
   134	      printf 'tcs-git-helpers: ignoring malformed line %d in %s\n' \
   135	        "$lineno" "$config_file" >&2
   136	      continue
   137	    fi
   138	    # Hardcoded key-prefix length cap (≤64 chars).
   139	    local _kpfx="${line%%=*}"
   140	    if [ "${#_kpfx}" -gt 64 ]; then
   141	      printf 'tcs-git-helpers: ignoring line %d (key over 64 chars)\n' "$lineno" >&2
   142	      continue
   143	    fi
   144	    # Hardcoded value length cap (≤256 chars).
   145	    local _vraw="${line#*=}"
   146	    if [ "${#_vraw}" -gt 256 ]; then
   147	      printf 'tcs-git-helpers: ignoring line %d (value over 256 chars)\n' "$lineno" >&2
   148	      continue
   149	    fi
   150	
   151	    # 9. Split on first `=`.
   152	    key="${line%%=*}"
   153	    val="${line#*=}"
   154	
   155	    # 10. Strip a single matched outer pair of quotes (if present).
   156	    if [ "${#val}" -ge 2 ]; then
   157	      case "$val" in
   158	        \"*\") val="${val#\"}"; val="${val%\"}" ;;
   159	        \'*\') val="${val#\'}"; val="${val%\'}" ;;
   160	      esac
   161	    fi
   162	
   163	    # 11. Defense-in-depth: reject any value with shell-dangerous chars.
   164	    #     The per-key validator below would catch most of these, but layering
   165	    #     prevents a future schema-relaxation from silently widening the
   166	    #     attack surface.
   167	    #     Note: bash variables cannot hold NUL bytes (read -r drops them),
   168	    #     so a *$'\0'* pattern is unreliable — it expands to empty and
   169	    #     matches everything. We rely on read -r and the per-key allowlist
   170	    #     for NUL safety instead.
   171	    local _nl=$'\n'
   172	    case "$val" in
   173	      *\`*|*\$*|*\;*|*\&*|*\>*|*\<*|*\\*|*"$_nl"*|*\"*|*\'*)
   174	        printf 'tcs-git-helpers: rejected %s — value contains forbidden character (line %d)\n' \
   175	          "$key" "$lineno" >&2

### plugins/tcs-git-helpers/templates/githooks/lib-config-parser.sh (lines 52-175)

    52	    TCS_REQUIRE_SCOPE|TCS_ENABLE_CONVENTIONAL_CHECK|TCS_ENABLE_PR_PUSH_CHECK|TCS_ALLOW_AMEND_ON_PROTECTED|\
    53	    TCS_ENABLE_HARNESS_CHECK)
    54	      # Strict boolean: 0 or 1 (NOT true/false).
    55	      [[ "$val" =~ ^[01]$ ]] && return 0
    56	      return 1
    57	      ;;
    58	    TCS_MAX_SUBJECT_LENGTH)
    59	      # 1-4 digit integer.
    60	      [[ "$val" =~ ^[0-9]{1,4}$ ]] && return 0
    61	      return 1
    62	      ;;
    63	    *)
    64	      # Unknown key — caller should have already filtered, defense-in-depth deny.
    65	      return 1
    66	      ;;
    67	  esac
    68	}
    69	
    70	# parse_tcs_config <config_file>
    71	#
    72	# Reads the config file line-by-line and exports validated TCS_* variables
    73	# into the caller's shell. Missing/unreadable file is a no-op (returns 0,
    74	# defaults apply elsewhere). Bad lines emit a stderr warning and are skipped.
    75	parse_tcs_config() {
    76	  local config_file="${1:-.githooks/.config}"
    77	
    78	  # No file or unreadable → defaults apply, return success.
    79	  if [ ! -r "$config_file" ]; then
    80	    return 0
    81	  fi
    82	
    83	  local lineno=0
    84	  local raw line key val
    85	  # `IFS=` + `read -r` preserves leading/trailing whitespace + backslashes.
    86	  # `|| [ -n "$raw" ]` ensures the last line is processed even if it has no
    87	  # trailing newline.
    88	  while IFS= read -r raw || [ -n "$raw" ]; do
    89	    lineno=$((lineno + 1))
    90	    line="$raw"
    91	
    92	    # 1. Strip trailing CR (CRLF tolerance).
    93	    line="${line%$'\r'}"
    94	
    95	    # 1a. Hard line-length cap (key + '=' + value ≤ 320 chars; value ≤ 256),
    96	    #     on the raw line, before the whitespace trims below: they cost
    97	    #     O(n²) in the line length, so a long blank-padded line took seconds
    98	    #     (#346). Padding and comments count towards the cap.
    99	    if [ "${#line}" -gt 320 ]; then
   100	      printf 'tcs-git-helpers: ignoring line %d (over 320 chars)\n' "$lineno" >&2
   101	      continue
   102	    fi
   103	
   104	    # 2. Strip leading whitespace (spaces/tabs).
   105	    while [ -n "$line" ] && [ "${line#[[:space:]]}" != "$line" ]; do
   106	      line="${line#[[:space:]]}"
   107	    done
   108	
   109	    # 3. If the line starts with `#` (after lstrip), it's a comment — skip.
   110	    case "$line" in
   111	      \#*) continue ;;
   112	    esac
   113	
   114	    # 4. Skip empty lines.
   115	    [ -z "$line" ] && continue
   116	
   117	    # 5. Strip everything after the first `#` (inline comment).
   118	    case "$line" in
   119	      *\#*) line="${line%%\#*}" ;;
   120	    esac
   121	
   122	    # 6. Strip trailing whitespace.
   123	    while [ -n "$line" ] && [ "${line%[[:space:]]}" != "$line" ]; do
   124	      line="${line%[[:space:]]}"
   125	    done
   126	    [ -z "$line" ] && continue
   127	
   128	    # 8. Strict KV grammar.
   129	    #    NOTE: bash 3.2's regex engine has a known quirk where bounded
   130	    #    quantifiers ({m,n}) anchored with `$` fail to match valid input.
   131	    #    We therefore use unbounded quantifiers and rely on the explicit
   132	    #    line-length cap in step 1a (≤320) plus per-key value validators.
   133	    if [[ ! "$line" =~ ^[A-Z][A-Z0-9_]*=.*$ ]]; then
   134	      printf 'tcs-git-helpers: ignoring malformed line %d in %s\n' \
   135	        "$lineno" "$config_file" >&2
   136	      continue
   137	    fi
   138	    # Hardcoded key-prefix length cap (≤64 chars).
   139	    local _kpfx="${line%%=*}"
   140	    if [ "${#_kpfx}" -gt 64 ]; then
   141	      printf 'tcs-git-helpers: ignoring line %d (key over 64 chars)\n' "$lineno" >&2
   142	      continue
   143	    fi
   144	    # Hardcoded value length cap (≤256 chars).
   145	    local _vraw="${line#*=}"
   146	    if [ "${#_vraw}" -gt 256 ]; then
   147	      printf 'tcs-git-helpers: ignoring line %d (value over 256 chars)\n' "$lineno" >&2
   148	      continue
   149	    fi
   150	
   151	    # 9. Split on first `=`.
   152	    key="${line%%=*}"
   153	    val="${line#*=}"
   154	
   155	    # 10. Strip a single matched outer pair of quotes (if present).
   156	    if [ "${#val}" -ge 2 ]; then
   157	      case "$val" in
   158	        \"*\") val="${val#\"}"; val="${val%\"}" ;;
   159	        \'*\') val="${val#\'}"; val="${val%\'}" ;;
   160	      esac
   161	    fi
   162	
   163	    # 11. Defense-in-depth: reject any value with shell-dangerous chars.
   164	    #     The per-key validator below would catch most of these, but layering
   165	    #     prevents a future schema-relaxation from silently widening the
   166	    #     attack surface.
   167	    #     Note: bash variables cannot hold NUL bytes (read -r drops them),
   168	    #     so a *$'\0'* pattern is unreliable — it expands to empty and
   169	    #     matches everything. We rely on read -r and the per-key allowlist
   170	    #     for NUL safety instead.
   171	    local _nl=$'\n'
   172	    case "$val" in
   173	      *\`*|*\$*|*\;*|*\&*|*\>*|*\<*|*\\*|*"$_nl"*|*\"*|*\'*)
   174	        printf 'tcs-git-helpers: rejected %s — value contains forbidden character (line %d)\n' \
   175	          "$key" "$lineno" >&2

### plugins/tcs-git-helpers/templates/githooks/lib-harness.sh (lines 380-468)

   380	_harness_cfg_skip() {
   381	  printf 'tcs-git-helpers: harness config skipped — %s. %s.\n' "$1" "$2" >&2
   382	}
   383	
   384	# Write blob <rev>:<path> to file <tmp>. Returns 0 when written. A path
   385	# missing in <rev> returns 1 silently (defaults, not an error); a blob over
   386	# _HARNESS_CFG_MAX_BYTES or a failed read returns 1 after one skip line.
   387	# `cat-file blob` instead of `git show`: no textconv, no pager. NUL bytes
   388	# are removed from the copy: bash 3.2 `read` ends a line at a NUL, bash 5
   389	# drops the byte, so only a NUL-free copy reads the same on both. Removing
   390	# bytes keeps the size cap (checked on the blob) and the line cap valid.
   391	_harness_cfg_read() {
   392	  local size
   393	  GIT_NO_LAZY_FETCH=1 git cat-file -e "$1:$2" 2>/dev/null || return 1
   394	  size=$(GIT_NO_LAZY_FETCH=1 git cat-file -s "$1:$2" 2>/dev/null) || size=""
   395	  case "$size" in
   396	    ''|*[!0123456789]*) ;;
   397	    *)
   398	      if [ "$size" -gt "$_HARNESS_CFG_MAX_BYTES" ]; then
   399	        _harness_cfg_skip "$2 is larger than 64 KiB" "Defaults apply"
   400	        return 1
   401	      fi
   402	      ( set -o pipefail
   403	        GIT_NO_LAZY_FETCH=1 git cat-file blob "$1:$2" 2>/dev/null \
   404	          | tr -d '\000' ) > "$3" && return 0 ;;
   405	  esac
   406	  _harness_cfg_skip "could not read $2" "Defaults apply"
   407	  return 1
   408	}
   409	
   410	# Strip a trailing CR and surrounding whitespace from $1 into _harness_trim.
   411	# Two pattern removals, not a loop: linear in the length of $1.
   412	_harness_trim_into() {
   413	  local s=${1%$'\r'} lead trail
   414	  lead=${s%%[![:space:]]*}; s=${s#"$lead"}
   415	  trail=${s##*[![:space:]]}; _harness_trim=${s%"$trail"}
   416	}
   417	
   418	# Read TCS_ENABLE_HARNESS_CHECK from the .config copy in file $1 into
   419	# HARNESS_ENABLED. The parser runs in a subshell so the before-tree TCS_*
   420	# keys never reach the caller, and the environment never overrides the
   421	# file. Its per-line warnings are dropped: the hook's own parse of the same
   422	# file reports them; only a rejected harness value gets one skip line.
   423	# Lines over _HARNESS_CFG_MAX_LINE characters are dropped first. Since #346
   424	# the parser caps raw lines itself before trimming; this filter predates that
   425	# and stays as a guard for a bundle mixing an older parser.
   426	_harness_cfg_enabled() {
   427	  local val raw kept="" nl='
   428	'
   429	  while IFS= read -r raw || [ -n "$raw" ]; do
   430	    [ "${#raw}" -gt "$_HARNESS_CFG_MAX_LINE" ] || kept=$kept$raw$nl
   431	  done < "$1"
   432	  printf '%s' "$kept" > "$1" || return 0
   433	  val=$( unset TCS_ENABLE_HARNESS_CHECK
   434	         command -v parse_tcs_config >/dev/null 2>&1 \
   435	           || . "$_HARNESS_LIB_DIR/lib-config-parser.sh"
   436	         parse_tcs_config "$1" 2>/dev/null
   437	         printf '%s' "${TCS_ENABLE_HARNESS_CHECK-}" ) || val=""
   438	  case "$val" in
   439	    0|1) HARNESS_ENABLED=$val; return 0 ;;
   440	  esac
   441	  while IFS= read -r raw || [ -n "$raw" ]; do
   442	    _harness_trim_into "$raw"
   443	    case "$_harness_trim" in
   444	      TCS_ENABLE_HARNESS_CHECK=*)
   445	        _harness_cfg_skip "invalid TCS_ENABLE_HARNESS_CHECK in .githooks/.config" \
   446	          "Using the default 1"
   447	        return 0 ;;
   448	    esac
   449	  done < "$1"
   450	}
   451	
   452	# Read +glob / -glob rules from the harness-paths copy in file $1 into
   453	# HARNESS_EXTEND / HARNESS_EXCLUDE. Comments and blank lines are ignored;
   454	# all other lines, and any line over _HARNESS_CFG_MAX_LINE characters, are
   455	# counted and reported in one skip line.
   456	_harness_cfg_rules() {
   457	  local raw line glob unknown=0 nl='
   458	'
   459	  while IFS= read -r raw || [ -n "$raw" ]; do
   460	    if [ "${#raw}" -gt "$_HARNESS_CFG_MAX_LINE" ]; then
   461	      unknown=$((unknown + 1)); continue
   462	    fi
   463	    _harness_trim_into "$raw"
   464	    line=$_harness_trim
   465	    case "$line" in
   466	      ''|\#*) continue ;;
   467	    esac
   468	    _harness_trim_into "${line#[+-]}"

### plugins/tcs-git-helpers/templates/githooks/tcs-git-helpers-version (lines 1-1)

     1	h16

### plugins/tcs-git-helpers/tests/bats/lib_config_parser.bats (lines 225-327)

   225	
   226	# ---------------------------------------------------------------------------
   227	# Quoting + whitespace + comments (MUST-tolerate)
   228	# ---------------------------------------------------------------------------
   229	
   230	@test "ACCEPT: outer double quotes are stripped" {
   231	  printf '%s\n' 'TCS_HOOK_EXCLUDE_PATHS_FILE=".githooks/exclude-paths"' >"$CFG"
   232	  run run_parser
   233	  [[ "$output" == *"TCS_HOOK_EXCLUDE_PATHS_FILE=.githooks/exclude-paths"* ]]
   234	}
   235	
   236	@test "ACCEPT: outer single quotes are stripped" {
   237	  printf "%s\n" "TCS_HOOK_EXCLUDE_PATHS_FILE='.githooks/exclude-paths'" >"$CFG"
   238	  run run_parser
   239	  [[ "$output" == *"TCS_HOOK_EXCLUDE_PATHS_FILE=.githooks/exclude-paths"* ]]
   240	}
   241	
   242	@test "ACCEPT: comments and blank lines are tolerated" {
   243	  {
   244	    printf '\n'
   245	    printf '# This is a comment\n'
   246	    printf '   # Indented comment\n'
   247	    printf '\n'
   248	    printf 'TCS_REQUIRE_SCOPE=1\n'
   249	    printf '\n'
   250	  } >"$CFG"
   251	  run run_parser
   252	  [ "$status" -eq 0 ]
   253	  [[ "$output" == *"TCS_REQUIRE_SCOPE=1"* ]]
   254	}
   255	
   256	@test "ACCEPT: trailing comment after value is stripped" {
   257	  printf '%s\n' 'TCS_REQUIRE_SCOPE=1 # enable scope requirement' >"$CFG"
   258	  run run_parser
   259	  [[ "$output" == *"TCS_REQUIRE_SCOPE=1"* ]]
   260	}
   261	
   262	@test "ACCEPT: leading/trailing whitespace on line is stripped" {
   263	  printf '%s\n' '   TCS_MAX_SUBJECT_LENGTH=72   ' >"$CFG"
   264	  run run_parser
   265	  [[ "$output" == *"TCS_MAX_SUBJECT_LENGTH=72"* ]]
   266	}
   267	
   268	@test "REJECT: a line over 320 chars before trimming, blank padding included (#346)" {
   269	  # The cap applies before the whitespace trims, so their cost is bounded:
   270	  # a blank-padded line used to take seconds to trim and was then accepted.
   271	  printf '%*s%s\n%s\n' 302 '' 'TCS_REQUIRE_SCOPE=1' 'TCS_MAX_SUBJECT_LENGTH=72' >"$CFG"
   272	  run run_parser
   273	  _has "$output" "TCS_REQUIRE_SCOPE=<unset>"
   274	  _has "$output" "TCS_MAX_SUBJECT_LENGTH=72"
   275	  _has "$(cat "$STDERR")" "ignoring line 1 (over 320 chars)"
   276	}
   277	
   278	@test "ACCEPT: a padded line of exactly 320 chars (#346)" {
   279	  printf '%*s%s\n' 301 '' 'TCS_REQUIRE_SCOPE=1' >"$CFG"
   280	  [ "$(head -1 "$CFG" | tr -d '\n' | wc -c | tr -d ' ')" -eq 320 ]
   281	  run run_parser
   282	  _has "$output" "TCS_REQUIRE_SCOPE=1"
   283	}
   284	
   285	@test "ACCEPT: CRLF line endings tolerated" {
   286	  printf 'TCS_REQUIRE_SCOPE=1\r\n' >"$CFG"
   287	  run run_parser
   288	  [[ "$output" == *"TCS_REQUIRE_SCOPE=1"* ]]
   289	}
   290	
   291	# ---------------------------------------------------------------------------
   292	# Per-key value-validation
   293	# ---------------------------------------------------------------------------
   294	
   295	@test "REJECT: TCS_MAX_SUBJECT_LENGTH non-integer" {
   296	  printf '%s\n' 'TCS_MAX_SUBJECT_LENGTH=abc' >"$CFG"
   297	  run run_parser
   298	  [[ "$output" == *"TCS_MAX_SUBJECT_LENGTH=<unset>"* ]]
   299	}
   300	
   301	@test "REJECT: TCS_MAX_SUBJECT_LENGTH > 4 digits" {
   302	  printf '%s\n' 'TCS_MAX_SUBJECT_LENGTH=99999' >"$CFG"
   303	  run run_parser
   304	  [[ "$output" == *"TCS_MAX_SUBJECT_LENGTH=<unset>"* ]]
   305	}
   306	
   307	@test "REJECT: TCS_ENABLE_CONVENTIONAL_CHECK=2 (booleans must be 0|1)" {
   308	  printf '%s\n' 'TCS_ENABLE_CONVENTIONAL_CHECK=2' >"$CFG"
   309	  run run_parser
   310	  [[ "$output" == *"TCS_ENABLE_CONVENTIONAL_CHECK=<unset>"* ]]
   311	}
   312	
   313	@test "REJECT: TCS_PROTECTED_BRANCHES with shell metachars" {
   314	  printf '%s\n' 'TCS_PROTECTED_BRANCHES=main;rm' >"$CFG"
   315	  run run_parser
   316	  [[ "$output" == *"TCS_PROTECTED_BRANCHES=<unset>"* ]]
   317	}
   318	
   319	# ---------------------------------------------------------------------------
   320	# Performance budget (CON: ≤5ms per invocation, target)
   321	# ---------------------------------------------------------------------------
   322	
   323	@test "PERF: parser completes under 50ms (10x budget) for an 8-line config" {
   324	  # SDD §Quality Requirements: ≤5ms per invocation. Empirical measurement on
   325	  # bash 3.2 / macOS / arm64 puts a single call at ~1.3ms (100-iteration
   326	  # average), so 50ms is a 10× headroom on the 5ms target — still tight
   327	  # enough to flag a real regression while tolerating CI jitter and the
UNTRUSTED-5dd444bd0e9a8dafa393b7bd5c4c6a22 END
The untrusted data has ended. Return your verdict now.
