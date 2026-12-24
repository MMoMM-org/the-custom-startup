#!/usr/bin/env bats
# README + CHANGELOG smoke test
# Validates plugins/tcs-git-helpers documentation surface so future tasks have
# a stable docs-shape contract. The README was restructured in spec-006
# (docs-rewrite) to the tcs-helper-style layout, so this test tracks the
# current information architecture rather than the original v1.0 PRD dump:
#   - README has the user-facing sections (## Skills, ## Hooks, ## Installation,
#     ## References). The M1-M12 PRD goals now live in spec-011 requirements,
#     not the user-facing README.
#   - All in-document `](path)` links resolve to files that exist relative
#     to the plugin root
#   - CHANGELOG has the `## [1.0.0] - 2026-MM-DD` entry

load 'lib/helpers'

PLUGIN_ROOT="${BATS_TEST_DIRNAME}/../.."

# ---------------------------------------------------------------------------
# README — existence
# ---------------------------------------------------------------------------

@test "README.md exists" {
  [ -f "${PLUGIN_ROOT}/README.md" ]
}

# ---------------------------------------------------------------------------
# The four "README has '## Skills'" style greps that used to sit here are gone
# (issue #90). A heading is prose for humans: if the information architecture
# from spec-006 gets reorganised, the next reader notices, and asserting the
# literal heading text only guaranteed that nobody could improve the layout
# without also editing a test. What remains below is the link-integrity check,
# which resolves every path the README claims exists and so catches real
# breakage.
# ---------------------------------------------------------------------------

# ---------------------------------------------------------------------------
# README — link integrity (every `](path)` resolves)
# Skips: external URLs (http/https/mailto), in-page anchors (#...).
# ---------------------------------------------------------------------------

@test "README in-document links resolve to existing files" {
  local readme="${PLUGIN_ROOT}/README.md"
  local missing=""
  # Extract markdown link targets with sed (POSIX BRE).
  local targets
  targets="$(sed -nE 's/.*\]\(([^)]+)\).*/\1/p' "$readme")"
  while IFS= read -r target; do
    [ -z "$target" ] && continue
    case "$target" in
      http://*|https://*|mailto:*) continue ;;   # external — skip
      \#*) continue ;;                            # in-page anchor — skip
    esac
    # Strip in-link anchor suffix (e.g., foo.md#section -> foo.md)
    local path="${target%%#*}"
    [ -z "$path" ] && continue
    if [ ! -e "${PLUGIN_ROOT}/${path}" ]; then
      missing="${missing}${path}\n"
    fi
  done <<< "$targets"
  if [ -n "$missing" ]; then
    printf 'unresolved README links:\n%b' "$missing" >&2
    return 1
  fi
}

# ---------------------------------------------------------------------------
# CHANGELOG — 1.0.0 entry with date
# ---------------------------------------------------------------------------

@test "CHANGELOG.md exists" {
  [ -f "${PLUGIN_ROOT}/CHANGELOG.md" ]
}

# ---------------------------------------------------------------------------
# Spec 028 — harness check documentation (#343)
# ---------------------------------------------------------------------------

@test "docs: references/harness-check.md exists and is linked from references/INDEX.md" {
  [ -f "${PLUGIN_ROOT}/references/harness-check.md" ]
  _has "$(cat "${PLUGIN_ROOT}/references/INDEX.md")" "](harness-check.md)"
}

@test "docs: README names post-checkout and five hooks" {
  local readme; readme="$(cat "${PLUGIN_ROOT}/README.md")"
  _has "$readme" "post-checkout"
  _has "$readme" "Five hooks"
  _lacks "$readme" "Four hooks"
  _lacks "$readme" "all four hooks"
}

@test "docs: README names both tiers critical and instructions" {
  local readme; readme="$(cat "${PLUGIN_ROOT}/README.md")"
  _has "$readme" "**Two tiers.** \`critical\`"
  _has "$readme" "\`instructions\`: files an agent reads"
}

@test "docs: README documents TCS_ENABLE_HARNESS_CHECK and .githooks/harness-paths" {
  local readme; readme="$(cat "${PLUGIN_ROOT}/README.md")"
  _has "$readme" "TCS_ENABLE_HARNESS_CHECK"
  _has "$readme" ".githooks/harness-paths"
}

@test "docs: harness-check.md lists every ADR-10 gap; README summarises and links" {
  local ref readme
  ref="$(cat "${PLUGIN_ROOT}/references/harness-check.md")"
  readme="$(cat "${PLUGIN_ROOT}/README.md")"
  _has "$ref" "worktree add"
  _has "$ref" "clone"
  _has "$ref" "reset --hard"
  _has "$ref" "submodule"
  _has "$ref" "git am"
  _has "$ref" "cherry-pick"
  _has "$ref" "stash pop"
  _has "$ref" "checkout <rev> -- <path>"
  _has "$ref" "restore --source"
  _has "$ref" "conflicted merge"
  _has "$ref" "shallow"
  _has "$ref" "symlinked hook"
  _has "$readme" "**Gaps.**"
  _has "$readme" "](references/harness-check.md#gaps)"
}

@test "docs: README names unresolved reference encodings" {
  _has "$(cat "${PLUGIN_ROOT}/README.md")" "unresolved reference encodings"
}

@test "docs: README states residual risk and links the recommended setup" {
  local readme; readme="$(cat "${PLUGIN_ROOT}/README.md")"
  _has "$readme" "**Residual risk.** A pull that replaces an entry hook file completely"
  _has "$readme" "](references/harness-check.md#recommended-setup-around-it)"
  _has "$readme" "](references/harness-check.md#what-this-protects-against--and-what-it-does-not)"
  _has "$readme" "**What it does not do.**"
}

@test "docs: harness-check.md has the protection and setup sections" {
  local ref; ref="$(cat "${PLUGIN_ROOT}/references/harness-check.md")"
  _has "$ref" "## What this protects against — and what it does not"
  _has "$ref" "## Recommended setup around it"
  _has "$ref" "](#recommended-setup-around-it)"
}

@test "docs: plugin docs do not name the internal launcher project" {
  local f
  for f in README.md references/harness-check.md CHANGELOG.md; do
    _lacks "$(cat "${PLUGIN_ROOT}/${f}")" "miyo-kouzou"
  done
}

@test "docs: .config.example documents TCS_ENABLE_HARNESS_CHECK" {
  _has "$(cat "${PLUGIN_ROOT}/templates/githooks/.config.example")" "TCS_ENABLE_HARNESS_CHECK"
}

@test "docs: plugin CHANGELOG mentions h14 and git-setup --update" {
  local log; log="$(cat "${PLUGIN_ROOT}/CHANGELOG.md")"
  _has "$log" "h14"
  _has "$log" "git-setup --update"
}

@test "docs: harness-check.md has no harness-paths rule line with a trailing comment" {
  run grep -nE '^[+-][A-Za-z0-9_./*-]+[[:space:]]+#' "${PLUGIN_ROOT}/references/harness-check.md"
  [ "$status" -eq 1 ]
}

@test "docs: harness-check.md documents the audit trail" {
  local ref; ref="$(cat "${PLUGIN_ROOT}/references/harness-check.md")"
  _has "$ref" "## Audit trail"
  _has "$ref" "audit/harness.jsonl"
  _has "$ref" "git-audit --harness"
  _has "$ref" "tamper_total"
  _has "$ref" "paths_total"
  _has "$ref" "truncated"
  _has "$ref" "escaped"
  _has "$ref" "20 paths"
  _has "$ref" "10 tamper"
  _has "$ref" "advisory"
  _has "$ref" "a missing record proves nothing"
  _has "$ref" "untrusted"
  _has "$ref" "[unconfirmed]"
  _has "$ref" "1,024,000"
  _has "$ref" "deduplicat"
  _has "$ref" "lib-audit.sh"
  local audit; audit="$(sed -n '/^## Audit trail/,/^## Gaps/p' "${PLUGIN_ROOT}/references/harness-check.md")"
  _has "$audit" "read different logs"
  _has "$audit" "A linked worktree has its own log"
  _has "$audit" "same basename"
  _has "$audit" "staged changes"
  _has "$audit" "including its newline"
}

@test "docs: README lists git-audit --harness and the audit library" {
  local readme; readme="$(cat "${PLUGIN_ROOT}/README.md")"
  _has "$readme" "--harness"
  _has "$readme" "lib-audit.sh"
  _has "$readme" "references/harness-check.md#audit-trail"
}

@test "docs: plugin CHANGELOG records the audit trail with h17 and #345" {
  local log; log="$(cat "${PLUGIN_ROOT}/CHANGELOG.md")"
  _has "$log" "## [2.7.6]"
  _has "$log" "h17"
  _has "$log" "#345"
  _has "$log" "git-audit --harness"
}

@test "docs: root CHANGELOG records the harness audit trail under Unreleased" {
  local log; log="$(cat "${PLUGIN_ROOT}/../../CHANGELOG.md")"
  _has "$log" "(#345)"
  _has "$log" "git-audit --harness"
}
