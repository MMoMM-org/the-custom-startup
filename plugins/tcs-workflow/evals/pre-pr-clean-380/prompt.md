---
description: "PR #380, approved by the PR reviewer on its first and only review (the audit log writer enforces its field cap); the reviewer must approve with no finding above info."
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
the case `pre-pr-clean-380` and says `brief not sent`.

When both replies are in, print them verbatim and nothing else: the line `Pass 1 reply:`, the first
agent's final message, the line `Pass 2 reply:`, the second agent's final message.

delimiter: UNTRUSTED-22dec35d8a1ebb14584a2e10233720ef
pass: 1
repository: not available
UNTRUSTED-22dec35d8a1ebb14584a2e10233720ef BEGIN
## Change

Title: fix(tcs-git-helpers): enforce the audit log's field cap in the writer (#379)
Base: 1dcbbded9baefbe1bd74ea1029ee8e1c8a13d7c3
Head: 649ea402c12687b090b34095310ad37ca9c49f40

### Description

Fixes #379.

SDD §Audit Log Schema caps `command` and `pattern` at 256 single-line ASCII characters, but `audit_log.sh` only asked callers to do it in a comment, and `ask-guard.sh` passes the whole Bash command. Rows grew without bound, and on the printf fallback (no jq) a newline in the command broke the JSONL line.

`_audit_log` now enforces the cap itself, for every caller:

- `_audit_log_flatten`: tab, CR and LF become spaces, any other byte outside 0x20-0x7e becomes `?` (`LC_ALL=C tr`, bash 3.2 and BSD tr safe);
- both fields are cut to 256 characters; a cut `command` sets `tool_input_truncated: true`.

**Tests** (`lib_audit_log.bats`, 19 ok): long command cut to 256 and marked truncated; long pattern cut; short command unchanged; multi-line command stays one valid line on the printf path; non-ASCII and an ANSI escape become `?`. Four were red before. Full bats: only the known container failure `test_degraded_mode_when_gh_missing`.

Release: tcs-git-helpers `## [2.7.10]`, root CHANGELOG Unreleased entry.

🤖 Generated with [Claude Code](https://claude.com/claude-code)

https://claude.ai/code/session_01UDmBgheTDPkB6iCac1zcLv

### Changed files (status, old mode, new mode, path)

- M 100644 100644 CHANGELOG.md
- M 100644 100644 plugins/tcs-git-helpers/CHANGELOG.md
- M 100644 100644 plugins/tcs-git-helpers/scripts/lib/audit_log.sh
- M 100644 100644 plugins/tcs-git-helpers/tests/bats/lib_audit_log.bats

## Diff

diff --git a/CHANGELOG.md b/CHANGELOG.md
index b088a0d6..71b9d568 100644
--- a/CHANGELOG.md
+++ b/CHANGELOG.md
@@ -11,6 +11,8 @@ and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0
 
 ### Fixed
 
+- **Override audit rows stay short and on one line (#379).** The audit writer cuts commands to
+  256 characters and flattens them, whichever hook logs them.
 - **`git-audit --overrides` survives a damaged or crafted log (#363).** Bad lines are skipped,
   terminal escapes are shown as `?`, and rotated log files are listed too.
 - **tcs-git-helpers no longer blocks an agent's auto-merge over its own comments (#376).** On a
diff --git a/plugins/tcs-git-helpers/CHANGELOG.md b/plugins/tcs-git-helpers/CHANGELOG.md
index 717ea7aa..997f43b4 100644
--- a/plugins/tcs-git-helpers/CHANGELOG.md
+++ b/plugins/tcs-git-helpers/CHANGELOG.md
@@ -1,5 +1,16 @@
 # Changelog
 
+## [2.7.10] - 2026-12-27
+
+### Fixed
+
+- **Override audit rows keep the 256-character, single-line field cap (#379).** `_audit_log` now
+  enforces it itself instead of trusting callers: `command` and `pattern` are flattened to one
+  line (tab, CR and LF as spaces, other bytes outside printable ASCII as `?`) and cut to 256
+  characters, and a cut command sets `tool_input_truncated`. `ask-guard.sh` passed the whole
+  command, so rows could grow without bound and, without jq, a multi-line command broke the JSONL
+  line.
+
 ## [2.7.9] - 2026-12-27
 
 ### Fixed
diff --git a/plugins/tcs-git-helpers/scripts/lib/audit_log.sh b/plugins/tcs-git-helpers/scripts/lib/audit_log.sh
index 0626f15e..f8d78a36 100644
--- a/plugins/tcs-git-helpers/scripts/lib/audit_log.sh
+++ b/plugins/tcs-git-helpers/scripts/lib/audit_log.sh
@@ -65,9 +65,19 @@ _rotate_if_oversized() {
   return 0
 }
 
-# Minimal JSON string escape: backslash and double-quote.
-# Callers pre-truncate command/pattern to single-line ASCII (CON: 256 chars
-# max per SDD §Audit Log Schema), so embedded newlines/CR are out of scope.
+# Field cap per SDD §Audit Log Schema: command and pattern are single-line
+# ASCII of at most 256 characters. Enforced here, not left to callers:
+# ask-guard.sh passes the whole command (#379).
+_AUDIT_LOG_FIELD_MAX=256
+
+# Tab, CR and LF become spaces, any other byte outside 0x20-0x7e becomes "?",
+# so the printf fallback below never has to escape a control character.
+_audit_log_flatten() {
+  printf '%s' "$1" | LC_ALL=C tr '\t\r\n' '   ' | LC_ALL=C tr -c ' -~' '?'
+}
+
+# Minimal JSON string escape: backslash and double-quote. Input has been
+# through _audit_log_flatten, so it holds no control characters.
 _audit_log_json_escape() {
   printf '%s' "$1" | LC_ALL=C sed -e 's|\\|\\\\|g' -e 's|"|\\"|g'
 }
@@ -135,6 +145,16 @@ _audit_log() {
     esac
   done
 
+  command="$(_audit_log_flatten "$command")"
+  pattern="$(_audit_log_flatten "$pattern")"
+  if [ "${#command}" -gt "$_AUDIT_LOG_FIELD_MAX" ]; then
+    command="${command:0:$_AUDIT_LOG_FIELD_MAX}"
+    trunc="true"
+  fi
+  if [ "${#pattern}" -gt "$_AUDIT_LOG_FIELD_MAX" ]; then
+    pattern="${pattern:0:$_AUDIT_LOG_FIELD_MAX}"
+  fi
+
   local ts repo branch
   ts="$(date -u +%Y-%m-%dT%H:%M:%SZ 2>/dev/null)"
   [ -z "$ts" ] && ts="1970-01-01T00:00:00Z"
diff --git a/plugins/tcs-git-helpers/tests/bats/lib_audit_log.bats b/plugins/tcs-git-helpers/tests/bats/lib_audit_log.bats
index 1dcb11d4..07a7c54e 100644
--- a/plugins/tcs-git-helpers/tests/bats/lib_audit_log.bats
+++ b/plugins/tcs-git-helpers/tests/bats/lib_audit_log.bats
@@ -105,6 +105,46 @@ teardown() {
   [ "$output" = 'git commit -m "hello \\ world"' ]
 }
 
+# ---------- Field cap: single-line ASCII, 256 chars (#379) ----------
+
+@test "a command over 256 chars is cut to 256 and marked truncated" {
+  long="git commit -m $(printf 'x%.0s' $(seq 1 400))"
+  _audit_log hook=ask-guard env_var=E master=false command="$long" pattern=p
+  run jq -r '.command | length' "$AUDIT_FILE"
+  [ "$output" = "256" ]
+  run jq -r '.tool_input_truncated' "$AUDIT_FILE"
+  [ "$output" = "true" ]
+}
+
+@test "a pattern over 256 chars is cut to 256 as well" {
+  _audit_log hook=H env_var=E command=c pattern="$(printf 'p%.0s' $(seq 1 300))"
+  run jq -r '.pattern | length' "$AUDIT_FILE"
+  [ "$output" = "256" ]
+}
+
+@test "a short command is kept as is and not marked truncated" {
+  _audit_log hook=H env_var=E command="git push --force" pattern=p tool_input_truncated=false
+  run jq -r '.command + "|" + (.tool_input_truncated | tostring)' "$AUDIT_FILE"
+  [ "$output" = "git push --force|false" ]
+}
+
+@test "a multi-line command stays one valid JSONL line on the printf path" {
+  jq() { return 127; }
+  export -f jq
+  _audit_log hook=H env_var=E command="$(printf 'echo a\necho b\tc')" pattern=p
+  unset -f jq
+  run wc -l < "$AUDIT_FILE"
+  [ "${output// /}" = "1" ]
+  run jq -r '.command' "$AUDIT_FILE"
+  [ "$output" = "echo a echo b c" ]
+}
+
+@test "bytes outside printable ASCII become ?" {
+  _audit_log hook=H env_var=E command="$(printf 'echo \303\244 \033[31m')" pattern=p
+  run jq -r '.command' "$AUDIT_FILE"
+  [ "$output" = "echo ?? ?[31m" ]
+}
+
 # ---------- Rotation ----------
 
 @test "rotation triggered at 1024000 bytes: existing .jsonl moves to .1" {

## Context

### plugins/tcs-git-helpers/scripts/lib/audit_log.sh (lines 25-198)

    25	
    26	# Resolve the canonical audit-file path.
    27	# shellcheck source=./plugin_data.sh disable=SC1091
    28	. "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/plugin_data.sh"
    29	
    30	_audit_log_path() {
    31	  local data_dir
    32	  data_dir="$(_plugin_data_dir)" || return 1
    33	  printf '%s/audit/overrides.jsonl' "$data_dir"
    34	}
    35	
    36	# Portable file size in bytes. Returns 0 if the file is missing.
    37	_audit_log_size() {
    38	  local f="$1"
    39	  [ -f "$f" ] || { printf '0'; return 0; }
    40	  if stat -f%z "$f" 2>/dev/null; then
    41	    return 0
    42	  fi
    43	  stat -c%s "$f" 2>/dev/null || printf '0'
    44	}
    45	
    46	# Rotate when size >= 1024000 bytes (1 MB threshold per ADR-7).
    47	# Chain: .jsonl -> .1 -> .2 -> .3 (oldest). On rotation, the existing
    48	# .3 is overwritten (i.e. removed before the cascade); no .4+ is ever
    49	# produced. Failures are absorbed — caller must not block on rotation.
    50	_rotate_if_oversized() {
    51	  local f="$1"
    52	  [ -f "$f" ] || return 0
    53	  local size
    54	  size="$(_audit_log_size "$f")"
    55	  case "$size" in
    56	    ''|*[!0-9]*) return 0 ;;
    57	  esac
    58	  if [ "$size" -lt 1024000 ]; then
    59	    return 0
    60	  fi
    61	  [ -f "$f.3" ] && rm -f "$f.3" 2>/dev/null
    62	  [ -f "$f.2" ] && mv "$f.2" "$f.3" 2>/dev/null
    63	  [ -f "$f.1" ] && mv "$f.1" "$f.2" 2>/dev/null
    64	  mv "$f" "$f.1" 2>/dev/null
    65	  return 0
    66	}
    67	
    68	# Field cap per SDD §Audit Log Schema: command and pattern are single-line
    69	# ASCII of at most 256 characters. Enforced here, not left to callers:
    70	# ask-guard.sh passes the whole command (#379).
    71	_AUDIT_LOG_FIELD_MAX=256
    72	
    73	# Tab, CR and LF become spaces, any other byte outside 0x20-0x7e becomes "?",
    74	# so the printf fallback below never has to escape a control character.
    75	_audit_log_flatten() {
    76	  printf '%s' "$1" | LC_ALL=C tr '\t\r\n' '   ' | LC_ALL=C tr -c ' -~' '?'
    77	}
    78	
    79	# Minimal JSON string escape: backslash and double-quote. Input has been
    80	# through _audit_log_flatten, so it holds no control characters.
    81	_audit_log_json_escape() {
    82	  printf '%s' "$1" | LC_ALL=C sed -e 's|\\|\\\\|g' -e 's|"|\\"|g'
    83	}
    84	
    85	# Normalize bool-ish input to literal `true` or `false`.
    86	_audit_log_normalize_bool() {
    87	  case "$1" in
    88	    true|1|TRUE|True|yes|YES) printf 'true' ;;
    89	    *)                        printf 'false' ;;
    90	  esac
    91	}
    92	
    93	# Build JSON via jq -c -n (preferred path).
    94	_audit_log_build_jq() {
    95	  local ts="$1" repo="$2" branch="$3" hook="$4" env_var="$5"
    96	  local master="$6" command="$7" pattern="$8" trunc="$9"
    97	  jq -c -n \
    98	    --arg     ts                   "$ts" \
    99	    --arg     repo                 "$repo" \
   100	    --arg     branch               "$branch" \
   101	    --arg     hook                 "$hook" \
   102	    --arg     env_var              "$env_var" \
   103	    --argjson master               "$master" \
   104	    --arg     command              "$command" \
   105	    --arg     pattern              "$pattern" \
   106	    --argjson tool_input_truncated "$trunc" \
   107	    '{ts:$ts,repo:$repo,branch:$branch,hook:$hook,env_var:$env_var,master:$master,command:$command,pattern:$pattern,tool_input_truncated:$tool_input_truncated}'
   108	}
   109	
   110	# Build JSON via printf-escape (fallback when jq is unavailable).
   111	# Field order matches the canonical schema exactly.
   112	_audit_log_build_printf() {
   113	  local ts="$1" repo="$2" branch="$3" hook="$4" env_var="$5"
   114	  local master="$6" command="$7" pattern="$8" trunc="$9"
   115	  local ts_e repo_e branch_e hook_e env_e cmd_e pat_e
   116	  ts_e="$(_audit_log_json_escape "$ts")"
   117	  repo_e="$(_audit_log_json_escape "$repo")"
   118	  branch_e="$(_audit_log_json_escape "$branch")"
   119	  hook_e="$(_audit_log_json_escape "$hook")"
   120	  env_e="$(_audit_log_json_escape "$env_var")"
   121	  cmd_e="$(_audit_log_json_escape "$command")"
   122	  pat_e="$(_audit_log_json_escape "$pattern")"
   123	  printf '{"ts":"%s","repo":"%s","branch":"%s","hook":"%s","env_var":"%s","master":%s,"command":"%s","pattern":"%s","tool_input_truncated":%s}' \
   124	    "$ts_e" "$repo_e" "$branch_e" "$hook_e" "$env_e" \
   125	    "$master" "$cmd_e" "$pat_e" "$trunc"
   126	}
   127	
   128	# Public entry point. Always returns 0; emits stderr on any failure.
   129	_audit_log() {
   130	  local hook="" env_var="" master="false"
   131	  local command="" pattern="" trunc="false"
   132	
   133	  local kv key val
   134	  for kv in "$@"; do
   135	    key="${kv%%=*}"
   136	    val="${kv#*=}"
   137	    case "$key" in
   138	      hook)                 hook="$val" ;;
   139	      env_var)              env_var="$val" ;;
   140	      master)               master="$(_audit_log_normalize_bool "$val")" ;;
   141	      command)              command="$val" ;;
   142	      pattern)              pattern="$val" ;;
   143	      tool_input_truncated) trunc="$(_audit_log_normalize_bool "$val")" ;;
   144	      *) ;; # unknown keys are silently dropped — caller bug, not ours
   145	    esac
   146	  done
   147	
   148	  command="$(_audit_log_flatten "$command")"
   149	  pattern="$(_audit_log_flatten "$pattern")"
   150	  if [ "${#command}" -gt "$_AUDIT_LOG_FIELD_MAX" ]; then
   151	    command="${command:0:$_AUDIT_LOG_FIELD_MAX}"
   152	    trunc="true"
   153	  fi
   154	  if [ "${#pattern}" -gt "$_AUDIT_LOG_FIELD_MAX" ]; then
   155	    pattern="${pattern:0:$_AUDIT_LOG_FIELD_MAX}"
   156	  fi
   157	
   158	  local ts repo branch
   159	  ts="$(date -u +%Y-%m-%dT%H:%M:%SZ 2>/dev/null)"
   160	  [ -z "$ts" ] && ts="1970-01-01T00:00:00Z"
   161	  repo="$(git rev-parse --show-toplevel 2>/dev/null)"
   162	  [ -z "$repo" ] && repo="${PWD:-}"
   163	  branch="$(git symbolic-ref --short HEAD 2>/dev/null)"
   164	  [ -z "$branch" ] && branch="<detached>"
   165	
   166	  local audit_file audit_dir
   167	  audit_file="$(_audit_log_path)"
   168	  audit_dir="${audit_file%/*}"
   169	
   170	  if ! mkdir -p "$audit_dir" 2>/dev/null; then
   171	    printf 'audit_log: cannot create audit dir %s — skipping write\n' \
   172	      "$audit_dir" >&2
   173	    return 0
   174	  fi
   175	
   176	  _rotate_if_oversized "$audit_file"
   177	
   178	  local line=""
   179	  if command -v jq >/dev/null 2>&1; then
   180	    # `|| true` keeps a jq failure (non-zero exit, mocked binary, etc.) from
   181	    # tripping a caller's `set -e` via the assignment's command-substitution
   182	    # exit status. We fall through to the printf path on empty output.
   183	    line="$(_audit_log_build_jq \
   184	      "$ts" "$repo" "$branch" "$hook" "$env_var" \
   185	      "$master" "$command" "$pattern" "$trunc" 2>/dev/null || true)"
   186	  fi
   187	  if [ -z "$line" ]; then
   188	    line="$(_audit_log_build_printf \
   189	      "$ts" "$repo" "$branch" "$hook" "$env_var" \
   190	      "$master" "$command" "$pattern" "$trunc" || true)"
   191	  fi
   192	
   193	  if ! printf '%s\n' "$line" >>"$audit_file" 2>/dev/null; then
   194	    printf 'audit_log: failed to append to %s\n' "$audit_file" >&2
   195	  fi
   196	
   197	  return 0
   198	}

### plugins/tcs-git-helpers/tests/bats/lib_audit_log.bats (lines 65-190)

    65	  keys="$(jq -c 'keys_unsorted' "$AUDIT_FILE")"
    66	  [ "$keys" = '["ts","repo","branch","hook","env_var","master","command","pattern","tool_input_truncated"]' ]
    67	}
    68	
    69	@test "printf fallback emits canonical field order on disk (jq masked)" {
    70	  # Mask jq with a function that returns non-zero with no output. The lib's
    71	  # `command -v jq` succeeds (functions are visible), but the empty result
    72	  # forces the printf fallback path. We then assert the raw on-disk line —
    73	  # NOT a jq-parsed AST — to verify the printf path itself freezes order.
    74	  jq() { return 127; }
    75	  export -f jq
    76	
    77	  _audit_log hook=H env_var=E master=true command=cmd pattern=pat tool_input_truncated=false
    78	
    79	  unset -f jq
    80	
    81	  run head -n 1 "$AUDIT_FILE"
    82	  [ "$status" -eq 0 ]
    83	  # Strict regex: all 9 keys present in canonical order, master/trunc as
    84	  # JSON booleans (no quotes), caller fields literal.
    85	  [[ "$output" =~ ^\{\"ts\":\"[^\"]+\",\"repo\":\"[^\"]+\",\"branch\":\"[^\"]+\",\"hook\":\"H\",\"env_var\":\"E\",\"master\":true,\"command\":\"cmd\",\"pattern\":\"pat\",\"tool_input_truncated\":false\}$ ]]
    86	}
    87	
    88	@test "master and tool_input_truncated are JSON booleans (not strings)" {
    89	  _audit_log hook=H env_var=E master=true command=c pattern=p tool_input_truncated=false
    90	  run jq -r '.master | type' "$AUDIT_FILE"
    91	  [ "$status" -eq 0 ]
    92	  [ "$output" = "boolean" ]
    93	  run jq -r '.tool_input_truncated | type' "$AUDIT_FILE"
    94	  [ "$output" = "boolean" ]
    95	}
    96	
    97	@test "embedded double-quotes and backslashes are JSON-escaped" {
    98	  _audit_log hook=H env_var=E master=false \
    99	             command='git commit -m "hello \\ world"' \
   100	             pattern='nope' tool_input_truncated=false
   101	  run jq -e -c . "$AUDIT_FILE"
   102	  [ "$status" -eq 0 ]
   103	  run jq -r '.command' "$AUDIT_FILE"
   104	  # Two literal backslashes in input ('\\' inside single quotes) round-trip intact.
   105	  [ "$output" = 'git commit -m "hello \\ world"' ]
   106	}
   107	
   108	# ---------- Field cap: single-line ASCII, 256 chars (#379) ----------
   109	
   110	@test "a command over 256 chars is cut to 256 and marked truncated" {
   111	  long="git commit -m $(printf 'x%.0s' $(seq 1 400))"
   112	  _audit_log hook=ask-guard env_var=E master=false command="$long" pattern=p
   113	  run jq -r '.command | length' "$AUDIT_FILE"
   114	  [ "$output" = "256" ]
   115	  run jq -r '.tool_input_truncated' "$AUDIT_FILE"
   116	  [ "$output" = "true" ]
   117	}
   118	
   119	@test "a pattern over 256 chars is cut to 256 as well" {
   120	  _audit_log hook=H env_var=E command=c pattern="$(printf 'p%.0s' $(seq 1 300))"
   121	  run jq -r '.pattern | length' "$AUDIT_FILE"
   122	  [ "$output" = "256" ]
   123	}
   124	
   125	@test "a short command is kept as is and not marked truncated" {
   126	  _audit_log hook=H env_var=E command="git push --force" pattern=p tool_input_truncated=false
   127	  run jq -r '.command + "|" + (.tool_input_truncated | tostring)' "$AUDIT_FILE"
   128	  [ "$output" = "git push --force|false" ]
   129	}
   130	
   131	@test "a multi-line command stays one valid JSONL line on the printf path" {
   132	  jq() { return 127; }
   133	  export -f jq
   134	  _audit_log hook=H env_var=E command="$(printf 'echo a\necho b\tc')" pattern=p
   135	  unset -f jq
   136	  run wc -l < "$AUDIT_FILE"
   137	  [ "${output// /}" = "1" ]
   138	  run jq -r '.command' "$AUDIT_FILE"
   139	  [ "$output" = "echo a echo b c" ]
   140	}
   141	
   142	@test "bytes outside printable ASCII become ?" {
   143	  _audit_log hook=H env_var=E command="$(printf 'echo \303\244 \033[31m')" pattern=p
   144	  run jq -r '.command' "$AUDIT_FILE"
   145	  [ "$output" = "echo ?? ?[31m" ]
   146	}
   147	
   148	# ---------- Rotation ----------
   149	
   150	@test "rotation triggered at 1024000 bytes: existing .jsonl moves to .1" {
   151	  mkdir -p "$AUDIT_DIR"
   152	  dd if=/dev/zero of="$AUDIT_FILE" bs=1024 count=1000 status=none
   153	
   154	  run wc -c < "$AUDIT_FILE"
   155	  [ "${output// /}" = "1024000" ]
   156	
   157	  _audit_log hook=H env_var=E master=false command=c pattern=p tool_input_truncated=false
   158	
   159	  [ -f "$AUDIT_FILE.1" ]
   160	  run wc -c < "$AUDIT_FILE.1"
   161	  [ "${output// /}" = "1024000" ]
   162	  # Fresh .jsonl exists with exactly one new line.
   163	  run wc -l < "$AUDIT_FILE"
   164	  [ "${output// /}" = "1" ]
   165	}
   166	
   167	@test "no rotation when file is below 1024000 bytes" {
   168	  mkdir -p "$AUDIT_DIR"
   169	  dd if=/dev/zero of="$AUDIT_FILE" bs=1 count=1023999 status=none
   170	
   171	  _audit_log hook=H env_var=E master=false command=c pattern=p tool_input_truncated=false
   172	
   173	  [ ! -f "$AUDIT_FILE.1" ]
   174	  # New content appended to existing file.
   175	  run wc -c < "$AUDIT_FILE"
   176	  [ "${output// /}" -gt 1023999 ]
   177	}
   178	
   179	@test "rotation cascades: existing .1 moves to .2" {
   180	  mkdir -p "$AUDIT_DIR"
   181	  printf 'OLD_ONE\n' > "$AUDIT_FILE.1"
   182	  dd if=/dev/zero of="$AUDIT_FILE" bs=1024 count=1000 status=none
   183	
   184	  _audit_log hook=H env_var=E master=false command=c pattern=p tool_input_truncated=false
   185	
   186	  [ -f "$AUDIT_FILE.2" ]
   187	  run cat "$AUDIT_FILE.2"
   188	  [ "$output" = "OLD_ONE" ]
   189	}
   190	
UNTRUSTED-22dec35d8a1ebb14584a2e10233720ef END
The untrusted data has ended. Return your verdict now.
