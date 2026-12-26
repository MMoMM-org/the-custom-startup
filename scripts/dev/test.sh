#!/usr/bin/env bash
#
# scripts/dev/test.sh — run the whole test suite locally.
#
#   ./scripts/dev/test.sh            # provision if needed, then run both suites
#   ./scripts/dev/test.sh pytest     # python suites only
#   ./scripts/dev/test.sh bats       # bats suites only
#   ./scripts/dev/test.sh setup      # provision .venv and exit
#
# Provisions everything into .venv/ (gitignored): pytest and PyYAML via pip,
# bats via npm. Re-running is cheap — provisioning is skipped when the tools
# are already there.
#
# Why bats lands in .venv too: it is a bash program, not a pip package, so npm
# installs it under .venv/node_modules and we symlink it into .venv/bin. That
# keeps a single directory to activate and a single directory to throw away.
#
# Note for the Docker dev container: .venv/ is a bind mount shared with the
# macOS host, so a venv built on one side has an interpreter path that does not
# exist on the other. This script detects that and rebuilds in place rather
# than failing with `bad interpreter`.
#
# Every pytest/bats run also writes a log to .test-logs/<stamp>-<target>-<pid>/
# (gitignored): env.txt (commit, OS, the bash bats runs under, tool versions),
# pytest.log, bats.tap and summary.txt with just the failures. .test-logs/latest
# points at the newest run; the last 20 runs are kept. The repo is shared with
# the dev container, so a run on the host can be read from inside it.
#
# bash 3.2 compatible (macOS default /bin/bash).

set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
VENV="$REPO_ROOT/.venv"
BATS_VERSION="1.13.0"
LOG_ROOT="$REPO_ROOT/.test-logs"
LOG_KEEP=20
LOG_DIR=""

cd "$REPO_ROOT"

_log() { printf '\033[1m==>\033[0m %s\n' "$*"; }
_err() { printf 'error: %s\n' "$*" >&2; }

# ---------------------------------------------------------------------------
# Provisioning
# ---------------------------------------------------------------------------

_venv_is_usable() {
  [ -x "$VENV/bin/python" ] && "$VENV/bin/python" -c 'pass' >/dev/null 2>&1
}

_provision() {
  if ! _venv_is_usable; then
    if [ -d "$VENV" ]; then
      # Empty it rather than remove it: in the dev container .venv is a bind
      # mount and cannot be removed, only emptied. `python3 -m venv` on a
      # half-populated directory leaves a dangling bin/python in place, so the
      # wipe has to happen first.
      _log "clearing unusable .venv"
      find "$VENV" -mindepth 1 -maxdepth 1 -exec rm -rf {} +
    fi
    _log "creating .venv"
    python3 -m venv "$VENV"
  fi

  if ! "$VENV/bin/python" -c 'import pytest, yaml' >/dev/null 2>&1; then
    _log "installing python test dependencies"
    "$VENV/bin/python" -m pip install --quiet --disable-pip-version-check \
      -r "$REPO_ROOT/requirements-dev.txt"
  fi

  if [ ! -x "$VENV/bin/bats" ]; then
    if ! command -v npm >/dev/null 2>&1; then
      _err "npm is required to install bats (see https://bats-core.readthedocs.io for alternatives)"
      return 1
    fi
    _log "installing bats ${BATS_VERSION}"
    npm install --silent --prefix "$VENV" --no-save "bats@${BATS_VERSION}"
    ln -sf ../node_modules/.bin/bats "$VENV/bin/bats"
  fi
}

# ---------------------------------------------------------------------------
# Suites
# ---------------------------------------------------------------------------

# Collected from the repo root, not from tests/ — the root conftest.py sets the
# collection rules and several suites live next to the code they cover.
_run_pytest() {
  _log "pytest"
  # pipefail (set above) makes the pipeline return pytest's status, not tee's.
  "$VENV/bin/pytest" -q "$@" 2>&1 | tee "$LOG_DIR/pytest.log"
}

_run_bats() {
  _log "bats"
  # The bats suites shell out to `python3` for YAML validation, so the venv has
  # to be on PATH — not just referenced by absolute path.
  PATH="$VENV/bin:$PATH" \
    "$VENV/bin/bats" --recursive --print-output-on-failure \
      --report-formatter tap --output "$LOG_DIR" "$@" plugins/*/tests/bats
  local rc=$?
  [ -f "$LOG_DIR/report.tap" ] && mv "$LOG_DIR/report.tap" "$LOG_DIR/bats.tap"
  return "$rc"
}

# ---------------------------------------------------------------------------
# Run log
# ---------------------------------------------------------------------------

_first_line() { "$@" 2>&1 | head -n 1 || true; }

_start_log() {
  local name
  name="$(date +%Y%m%d-%H%M%S)-${target}-$$"
  LOG_DIR="$LOG_ROOT/$name"
  mkdir -p "$LOG_DIR"
  # Relative target, so the link resolves on the host and in the container.
  ln -sfn "$name" "$LOG_ROOT/latest"
  {
    printf 'date:       %s\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)"
    printf 'command:    %s %s\n' "$target" "$*"
    printf 'commit:     %s on %s\n' \
      "$(git rev-parse --short HEAD 2>/dev/null || echo '?')" \
      "$(git rev-parse --abbrev-ref HEAD 2>/dev/null || echo '?')"
    printf 'dirty:      %s\n' "$(git status --porcelain 2>/dev/null | wc -l | tr -d ' ') path(s)"
    printf 'os:         %s\n' "$(uname -srm)"
    # bats starts through `env bash`, so this is the bash the bats suites use.
    printf 'bats bash:  %s (%s)\n' \
      "$(PATH="$VENV/bin:$PATH" _first_line bash --version)" \
      "$(PATH="$VENV/bin:$PATH" command -v bash)"
    printf '/bin/bash:  %s\n' "$(_first_line /bin/bash --version)"
    printf 'bats:       %s\n' "$(_first_line "$VENV/bin/bats" --version)"
    printf 'python:     %s\n' "$(_first_line "$VENV/bin/python" --version)"
    if command -v shellcheck >/dev/null 2>&1; then
      printf 'shellcheck: %s\n' "$(shellcheck --version | sed -n 's/^version: //p')"
    else
      printf 'shellcheck: not installed\n'
    fi
  } > "$LOG_DIR/env.txt"
}

# Failures only: pytest's short summary lines and bats' "not ok" lines.
_summarize() {
  local summary="$LOG_DIR/summary.txt" count
  {
    [ -f "$LOG_DIR/pytest.log" ] && grep -E '^(FAILED|ERROR) ' "$LOG_DIR/pytest.log" | sed 's/^/pytest: /'
    [ -f "$LOG_DIR/bats.tap" ] && grep -E '^not ok ' "$LOG_DIR/bats.tap" | sed 's/^/bats:   /'
  } > "$summary" || true
  count=$(wc -l < "$summary" | tr -d ' ')
  if [ "$count" -gt 0 ]; then
    _log "failures ($count)"
    cat "$summary"
  fi
  _log "log: ${LOG_DIR#"$REPO_ROOT"/} (also .test-logs/latest)"
}

_prune_logs() {
  local name n=0
  # Run directories start with a sortable timestamp; newest first.
  ls -1 "$LOG_ROOT" 2>/dev/null | grep -E '^[0-9]{8}-' | sort -r | while IFS= read -r name; do
    n=$((n + 1))
    if [ "$n" -gt "$LOG_KEEP" ]; then rm -rf "${LOG_ROOT:?}/$name"; fi
  done
  return 0
}

# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

target="${1:-all}"
[ "$#" -gt 0 ] && shift

case "$target" in
  setup)
    _provision
    _log "ready — .venv/bin/{pytest,bats}"
    exit 0
    ;;
  pytest|bats|all) ;;
  *)
    _err "unknown target '$target' (expected: all, pytest, bats, setup)"
    exit 2
    ;;
esac

_provision
_start_log "$@"

rc=0
case "$target" in
  pytest) _run_pytest "$@" || rc=1 ;;
  bats)   _run_bats "$@" || rc=1 ;;
  all)
    # Run both even if the first fails, so one red suite does not hide the
    # state of the other. Exit non-zero if either did.
    _run_pytest || rc=1
    _run_bats || rc=1
    ;;
esac

_summarize
_prune_logs
if [ "$rc" -ne 0 ]; then
  _err "test suites failed"
elif [ "$target" = all ]; then
  _log "all suites passed"
fi
exit "$rc"
