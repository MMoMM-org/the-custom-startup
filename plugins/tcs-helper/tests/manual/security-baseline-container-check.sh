#!/bin/bash
# tests/manual/security-baseline-container-check.sh — run the security-baseline
# CLI end to end on a copy of this machine's user settings, then check that
# Claude Code still starts with the result (spec 025, #298).
#
#   /bin/bash plugins/tcs-helper/tests/manual/security-baseline-container-check.sh [--no-claude]
#
#   --no-claude   skip `claude --version` and the `claude -p` smoke prompts
#
# Manual, not CI. Needs python3 >= 3.11 and claude on PATH (claude not with
# --no-claude). Copies the user settings.json (and settings.local.json) into a
# scratch home, runs `audit`, `plan`, `apply` and `audit` on that copy against
# an empty scratch git project, then runs `claude --version` and a `claude -p`
# prompt with YOLO on and off. On Linux with bwrap installed it compares the
# audit's sandbox probe with a real bwrap run. HOME, CLAUDE_CONFIG_DIR and
# XDG_STATE_HOME point into the scratch dir for every call; the scratch dir is
# removed on exit. On Linux the Claude credentials file is copied in at mode
# 0600 (nothing else secret). On macOS the login lives in the keychain, which
# Claude Code cannot find under the scratch HOME/CLAUDE_CONFIG_DIR: export
# CLAUDE_CODE_OAUTH_TOKEN (from `claude setup-token`) or ANTHROPIC_API_KEY
# first, or the `claude -p` checks report a missing prerequisite. The real
# user settings are hashed before and after: a change is a failure.
#
# Exit: 0 all passed, 1 a check failed, 2 a prerequisite is missing.

set -u

HERE="$(cd "$(dirname "$0")" && pwd -P)"
PLUGIN_ROOT="$(cd "$HERE/../.." && pwd -P)"
CLI="$PLUGIN_ROOT/skills/security-baseline/lib/cli.py"
GH_TEMPLATE="$PLUGIN_ROOT/../tcs-git-helpers/templates/claude-settings/sandbox-git.json"
CLAUDE_TIMEOUT=120

RUN_CLAUDE=1
for arg in "$@"; do
  case "$arg" in
    --no-claude) RUN_CLAUDE=0 ;;
    -h|--help) sed -n '2,21p' "$0"; exit 0 ;;
    *) printf 'unknown option: %s\n' "$arg" >&2; exit 2 ;;
  esac
done

# --- 1. prerequisites ---------------------------------------------------------
command -v python3 >/dev/null 2>&1 || { printf 'MISSING python3\n'; exit 2; }
python3 -c 'import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)' \
  || { printf 'MISSING python3 >= 3.11 (found %s)\n' "$(python3 --version 2>&1)"; exit 2; }
if [ "$RUN_CLAUDE" -eq 1 ]; then
  command -v claude >/dev/null 2>&1 || { printf 'MISSING claude (or pass --no-claude)\n'; exit 2; }
fi
[ -f "$CLI" ] || { printf 'MISSING %s\n' "$CLI"; exit 2; }

OS="$(uname -s)"
REAL_HOME="$HOME"
REAL_CFG="${CLAUDE_CONFIG_DIR:-$REAL_HOME/.claude}"

printf 'os:      %s\n' "$OS"
printf 'bash:    %s\n' "$BASH_VERSION"
printf 'python3: %s (%s)\n' "$(python3 --version 2>&1)" "$(command -v python3)"
printf 'claude:  %s\n' "$(command -v claude 2>/dev/null || printf 'not on PATH')"
printf 'config:  %s\n\n' "$REAL_CFG"

WORK="$(mktemp -d "${TMPDIR:-/tmp}/tcs-sb-check.XXXXXX")" || exit 2
_cleanup() {
  rm -f "$WORK/home/.claude/.credentials.json" 2>/dev/null
  rm -rf "$WORK"
}
trap '_cleanup' EXIT
trap '_cleanup; exit 130' INT
trap '_cleanup; exit 143' TERM
WORK="$(cd "$WORK" && pwd -P)"

S_HOME="$WORK/home"
S_CFG="$S_HOME/.claude"
S_STATE="$WORK/state"
S_PROJECT="$WORK/project"
OUT="$WORK/out"
mkdir -p "$S_CFG" "$S_STATE" "$S_PROJECT" "$OUT" || exit 2
chmod 700 "$S_HOME" "$S_CFG"

# JSON and hashing helpers, in one file so no interpreter code sits in argv.
HELPER="$WORK/helper.py"
cat > "$HELPER" <<'PY'
import hashlib, json, sys

def load(path):
    with open(path, "rb") as f:
        return json.loads(f.read().decode("utf-8"))

def get(doc, dotted):
    for part in dotted.split("."):
        if isinstance(doc, list):
            doc = doc[int(part)]
        elif isinstance(doc, dict):
            doc = doc.get(part)
        else:
            return None
        if doc is None:
            return None
    return doc

def main(cmd, args):
    if cmd == "valid":  # FILE: exit 0 when FILE is one JSON object
        try:
            return 0 if isinstance(load(args[0]), dict) else 1
        except Exception:
            return 1
    if cmd == "get":  # FILE PATH: print a scalar ("" for null)
        value = get(load(args[0]), args[1])
        print("" if value is None else (json.dumps(value) if isinstance(value, (dict, list)) else value))
        return 0
    if cmd == "sha":  # FILE...: one digest over the files ("-" for an absent one)
        h = hashlib.sha256()
        for path in args:
            try:
                with open(path, "rb") as f:
                    h.update(hashlib.sha256(f.read()).digest())
            except FileNotFoundError:
                h.update(b"-")
        print(h.hexdigest())
        return 0
    if cmd == "selected":  # PLAN: number of selected changes
        doc = load(args[0])
        print(sum(1 for t in doc.get("targets") or [] for c in t.get("changes") or [] if c.get("selected")))
        return 0
    if cmd == "results":  # APPLY: one line per result; exit 1 unless each is verified or explained
        bad = 0
        results = load(args[0]).get("results") or []
        for r in results:
            ok = r.get("verified") is True or bool(r.get("message"))
            bad += 0 if ok else 1
            print("%s %s written=%s verified=%s error=%s message=%s" % (
                "ok " if ok else "BAD", r.get("scope"), r.get("written"), r.get("verified"),
                r.get("error"), r.get("message")))
        return 0 if results and bad == 0 else 1
    if cmd == "ghrules":  # TEMPLATE SETTINGS...: the git-helpers keys of each file, as JSON
        pointers = ("sandbox.excludedCommands", "sandbox.filesystem.denyWrite", "permissions.ask")
        try:
            template = load(args[0])
        except Exception:
            template = {}
        wanted = set()
        for p in pointers:
            wanted.update(v for v in (get(template, p) or []) if isinstance(v, str))
        snapshot, hits = {}, 0
        for path in args[1:]:
            try:
                doc = load(path)
            except Exception:
                doc = {}
            for p in pointers:
                value = get(doc, p)
                if value is not None:
                    snapshot["%s#%s" % (path, p)] = value
                    if isinstance(value, list):
                        hits += sum(1 for v in value if v in wanted)
        print(json.dumps({"template_entries": hits, "keys": snapshot}, sort_keys=True))
        return 0
    return 2

sys.exit(main(sys.argv[1], sys.argv[2:]))
PY
_py() { python3 -I -B "$HELPER" "$@"; }

FAILED=0
MISSING=0
N_PASS=0
N_FAIL=0
N_SKIP=0
_check() { # name, condition result (0 = pass), detail
  if [ "$2" -eq 0 ]; then
    printf 'PASS %s\n' "$1"
    N_PASS=$((N_PASS + 1))
  else
    printf 'FAIL %s\n%s\n' "$1" "$3" | sed '2,$s/^/     /'
    FAILED=1
    N_FAIL=$((N_FAIL + 1))
  fi
}
_skip() { # name, reason
  printf 'SKIP %s — %s\n' "$1" "$2"
  N_SKIP=$((N_SKIP + 1))
}
_missing() { # name, reason: a prerequisite of this check is missing
  printf 'SKIP %s — prerequisite missing: %s\n' "$1" "$2"
  MISSING=1
  N_SKIP=$((N_SKIP + 1))
}

# Run a command with a time limit; bash 3.2 and macOS have no `timeout`.
# The watcher's output goes to /dev/null so neither it nor its `sleep` holds
# the caller's `$( )` pipe open, and its TERM trap kills the `sleep`, so a fast
# command returns at once and leaves no stray process behind. The command runs
# in its own process group (`set -m`), and the limit kills that whole group, so
# a child of the command cannot keep the pipe open past the limit either.
_with_timeout() { # seconds, command...
  local secs="$1" pid watcher rc monitor=0
  shift
  case "$-" in *m*) monitor=1 ;; esac
  set -m
  "$@" </dev/null &
  pid=$!
  [ "$monitor" -eq 1 ] || set +m
  (
    sleep "$secs" &
    sleeper=$!
    trap 'kill "$sleeper" 2>/dev/null; exit 0' TERM
    wait "$sleeper" && { kill -TERM -- "-$pid" 2>/dev/null || kill -TERM "$pid" 2>/dev/null; }
  ) >/dev/null 2>&1 </dev/null &
  watcher=$!
  wait "$pid"
  rc=$?
  kill "$watcher" 2>/dev/null
  wait "$watcher" 2>/dev/null
  return "$rc"
}

# --- real-settings guard (taken before anything else runs) -------------------
REAL_FILES=("$REAL_CFG/settings.json" "$REAL_CFG/settings.local.json")
REAL_SHA_BEFORE="$(_py sha "${REAL_FILES[@]}")"

# --- 2. copy the user settings into the scratch config dir --------------------
copied=""
for name in settings.json settings.local.json; do
  if [ -f "$REAL_CFG/$name" ]; then
    cp "$REAL_CFG/$name" "$S_CFG/$name" && chmod 600 "$S_CFG/$name" && copied="$copied $name"
  fi
done
if [ -n "$copied" ]; then
  printf 'PASS copy user settings (%s ) into scratch home\n' "$copied"
  N_PASS=$((N_PASS + 1))
else
  _skip "copy user settings" "no settings.json in $REAL_CFG; running against an empty user layer"
fi

HAVE_AUTH=0
if [ "$RUN_CLAUDE" -eq 1 ]; then
  if [ "$OS" = "Darwin" ]; then
    : # the keychain login is not visible under the scratch HOME; env token only
  else
    if [ -f "$REAL_CFG/.credentials.json" ]; then
      cred_src="$REAL_CFG/.credentials.json"
    elif [ -f "$REAL_HOME/.claude/.credentials.json" ]; then
      cred_src="$REAL_HOME/.claude/.credentials.json"
    else
      cred_src=""
    fi
    if [ -n "$cred_src" ]; then
      (umask 077 && cp "$cred_src" "$S_CFG/.credentials.json") && chmod 600 "$S_CFG/.credentials.json" \
        && HAVE_AUTH=1
    fi
  fi
  [ -n "${CLAUDE_CODE_OAUTH_TOKEN:-}" ] && HAVE_AUTH=1
  [ -n "${ANTHROPIC_API_KEY:-}" ] && HAVE_AUTH=1
fi

# From here on every CLI, git and claude call sees only scratch locations.
export HOME="$S_HOME" CLAUDE_CONFIG_DIR="$S_CFG" XDG_STATE_HOME="$S_STATE"
export GIT_CONFIG_GLOBAL=/dev/null GIT_CONFIG_NOSYSTEM=1

git -C "$S_PROJECT" init -q || { printf 'MISSING git (scratch project init failed)\n'; exit 2; }
cd "$S_PROJECT" || exit 2

SCRATCH_FILES=("$S_CFG/settings.json" "$S_PROJECT/.claude/settings.json" "$S_PROJECT/.claude/settings.local.json")
_cli() { # verb args...: stdout to $OUT/<verb>.json, stderr to $OUT/<verb>.err
  local verb="$1"
  python3 -I -B "$CLI" "$@" >"$OUT/$verb.json" 2>"$OUT/$verb.err"
}

printf '\n'
# --- 3. audit -----------------------------------------------------------------
_cli audit --project "$S_PROJECT"; rc=$?
[ "$rc" -eq 0 ] && _py valid "$OUT/audit.json"
_check "audit: exit 0 and one JSON document" $? "rc=$rc
$(cat "$OUT/audit.json" "$OUT/audit.err" 2>/dev/null | head -20)"
AUDIT_OK=$rc
cp "$OUT/audit.json" "$OUT/audit-before.json" 2>/dev/null
if [ "$AUDIT_OK" -eq 0 ]; then
  printf '     verdict: %s\n' "$(_py get "$OUT/audit-before.json" summary.verdict_line)"
  printf '     probe:   %s (%s)\n' "$(_py get "$OUT/audit-before.json" probe.result)" \
    "$(_py get "$OUT/audit-before.json" probe.reason)"
fi

# --- 4. plan ------------------------------------------------------------------
PLAN_ID=""
APPLY_SKIP=""
_cli plan --project "$S_PROJECT"; rc=$?
[ "$rc" -eq 0 ] && _py valid "$OUT/plan.json"
_check "plan: exit 0 and one JSON document" $? "rc=$rc
$(cat "$OUT/plan.json" "$OUT/plan.err" 2>/dev/null | head -20)"
if [ "$rc" -eq 0 ] && _py valid "$OUT/plan.json"; then
  approvable="$(_py get "$OUT/plan.json" approvable)"
  selected="$(_py selected "$OUT/plan.json")"
  PLAN_ID="$(_py get "$OUT/plan.json" plan_id)"
  printf '     approvable=%s selected=%s plan=%s\n' "$approvable" "$selected" "${PLAN_ID:-none}"
  if [ "$approvable" != "True" ]; then
    APPLY_SKIP="plan is not approvable: $(_py get "$OUT/plan.json" message)"
  elif [ "$selected" = "0" ]; then
    APPLY_SKIP="nothing selected: the copied settings have no gap the plan can close"
  elif [ -z "$PLAN_ID" ]; then
    APPLY_SKIP="no usable plan_id"
  fi
else
  APPLY_SKIP="plan did not run"
fi

# --- 5. apply (and the snapshot step 10 compares against) ---------------------
GH_BEFORE="$(_py ghrules "$GH_TEMPLATE" "${SCRATCH_FILES[@]}")"
SCRATCH_SHA_BEFORE="$(_py sha "${SCRATCH_FILES[@]}")"
APPLIED=0
if [ -n "$APPLY_SKIP" ]; then
  _skip "apply" "$APPLY_SKIP"
else
  _cli apply --plan "$PLAN_ID" --project "$S_PROJECT"; rc=$?
  [ "$rc" -eq 0 ] && _py valid "$OUT/apply.json"
  _check "apply: exit 0 and one JSON document" $? "rc=$rc
$(cat "$OUT/apply.json" "$OUT/apply.err" 2>/dev/null | head -20)"
  if [ "$rc" -eq 0 ]; then
    APPLIED=1
    res="$(_py results "$OUT/apply.json")"
    _check "apply: every result verified or explained" $? "$res"
    printf '%s\n' "$res" | sed 's/^/     /'
    SCRATCH_SHA_AFTER="$(_py sha "${SCRATCH_FILES[@]}")"
    [ "$SCRATCH_SHA_AFTER" != "$SCRATCH_SHA_BEFORE" ]
    _check "apply: the scratch settings changed" $? "sha before=$SCRATCH_SHA_BEFORE after=$SCRATCH_SHA_AFTER"
  fi
fi

# --- 6. audit again -----------------------------------------------------------
_cli audit --project "$S_PROJECT"; rc=$?
[ "$rc" -eq 0 ] && _py valid "$OUT/audit.json"
_check "audit after apply: exit 0 and one JSON document" $? "rc=$rc
$(cat "$OUT/audit.json" "$OUT/audit.err" 2>/dev/null | head -20)"
if [ "$rc" -eq 0 ]; then
  printf '     verdict: %s\n' "$(_py get "$OUT/audit.json" summary.verdict_line)"
fi

# --- 7. claude --version ------------------------------------------------------
if [ "$RUN_CLAUDE" -eq 0 ]; then
  _skip "claude --version" "--no-claude"
else
  out="$(_with_timeout 30 claude --version 2>&1)"; rc=$?
  [ "$rc" -eq 0 ] && [ -n "$out" ]
  _check "claude --version with the scratch settings ($out)" $? "rc=$rc
$out"
fi

# --- 8. claude -p smoke prompt, YOLO on and off -------------------------------
_smoke() { # label, extra claude args...
  local label="$1" out rc hint=""
  shift
  out="$(_with_timeout "$CLAUDE_TIMEOUT" claude -p "Reply with exactly OK and nothing else." "$@" 2>&1)"
  rc=$?
  if printf '%s' "$out" | grep -Eiq 'log ?in|api key|auth'; then
    hint="
hint: the output mentions authentication; check CLAUDE_CODE_OAUTH_TOKEN or ANTHROPIC_API_KEY"
  fi
  [ "$rc" -eq 0 ] && printf '%s' "$out" | grep -q 'OK'
  _check "claude -p starts and answers ($label)" $? "rc=$rc
$(printf '%s' "$out" | head -20)$hint"
}
if [ "$RUN_CLAUDE" -eq 0 ]; then
  _skip "claude -p (YOLO on)" "--no-claude"
  _skip "claude -p (YOLO off)" "--no-claude"
elif [ "$HAVE_AUTH" -eq 0 ]; then
  _missing "claude -p (YOLO on)" "no credentials file, CLAUDE_CODE_OAUTH_TOKEN or ANTHROPIC_API_KEY (macOS: export one; the keychain is not visible)"
  _missing "claude -p (YOLO off)" "no credentials file, CLAUDE_CODE_OAUTH_TOKEN or ANTHROPIC_API_KEY (macOS: export one; the keychain is not visible)"
else
  _smoke "YOLO on" --dangerously-skip-permissions
  _smoke "YOLO off"
fi

# --- 9. probe vs a real bwrap run (Linux) -------------------------------------
if [ "$OS" != "Linux" ]; then
  _skip "probe vs real bwrap" "not Linux"
elif ! command -v bwrap >/dev/null 2>&1; then
  _skip "probe vs real bwrap" "bwrap not installed"
elif [ "$AUDIT_OK" -ne 0 ]; then
  _skip "probe vs real bwrap" "first audit failed, no probe result"
else
  probe="$(_py get "$OUT/audit-before.json" probe.result)"
  err="$(cd / && env -i PATH=/usr/bin:/bin:/usr/local/bin LANG=C \
    bwrap --ro-bind / / --dev /dev --proc /proc --unshare-net --tmpfs /tmp /bin/true 2>&1 </dev/null)"
  brc=$?
  real="fail"
  if [ "$brc" -eq 0 ] && command -v socat >/dev/null 2>&1; then real="pass"; fi
  case "$probe" in
    pass) [ "$real" = "pass" ] ;;
    fail) [ "$real" = "fail" ] ;;
    *) [ "$real" != "pass" ] ;; # inconclusive is only wrong when the sandbox really starts
  esac
  _check "probe ($probe) agrees with a real bwrap run ($real)" $? "bwrap rc=$brc socat=$(command -v socat || printf 'missing')
$err"
fi

# --- 10. git-helpers rules unchanged by apply ---------------------------------
if [ "$APPLIED" -eq 0 ]; then
  _skip "git-helpers rules intact" "apply did not run"
else
  GH_AFTER="$(_py ghrules "$GH_TEMPLATE" "${SCRATCH_FILES[@]}")"
  entries="$(printf '%s' "$GH_BEFORE" | python3 -I -B -c 'import json,sys; print(json.load(sys.stdin)["template_entries"])')"
  if [ "$GH_BEFORE" = '{"keys": {}, "template_entries": 0}' ]; then
    _skip "git-helpers rules intact" "the copied settings hold no sandbox.excludedCommands, sandbox.filesystem.denyWrite or permissions.ask"
  else
    [ "$GH_AFTER" = "$GH_BEFORE" ]
    _check "git-helpers rules intact ($entries template entries)" $? "before=$GH_BEFORE
after=$GH_AFTER"
  fi
fi

# --- real-settings guard ------------------------------------------------------
REAL_SHA_AFTER="$(_py sha "${REAL_FILES[@]}")"
[ "$REAL_SHA_AFTER" = "$REAL_SHA_BEFORE" ]
_check "real user settings unchanged ($REAL_CFG)" $? "sha before=$REAL_SHA_BEFORE after=$REAL_SHA_AFTER"

printf '\n%d passed, %d failed, %d skipped\n' "$N_PASS" "$N_FAIL" "$N_SKIP"
if [ "$FAILED" -ne 0 ]; then
  printf 'FAILURES above\n'
  exit 1
fi
if [ "$MISSING" -ne 0 ]; then
  printf 'PREREQUISITE MISSING for a check above\n'
  exit 2
fi
printf 'ALL PASSED\n'
exit 0
