#!/usr/bin/env bats
# skills/git/SKILL.md contract test (spec 031, SDD C4, #351).
#
# Static checks against the skill text; the skill is read by Claude, not run.
# Which rule IDs and override names the skill may use is the drift test's job
# (spec 031, C3). This file checks the shape the refusals rely on: the
# frontmatter that makes the skill trigger, the nine body sections in their
# fixed order, the five git-side refusals, the line budget and the links into
# references/. Spec 032 (#395) adds the wait after arming auto-merge: the skill
# names pr_wait.py and its outcomes as the script and the nudge advice do.

load 'lib/helpers'

PLUGIN_ROOT="${BATS_TEST_DIRNAME}/../.."
SKILL_DIR="${PLUGIN_ROOT}/skills/git"
SKILL_PATH="${SKILL_DIR}/SKILL.md"

_frontmatter() {
  awk '/^---$/{c++; next} c==1' "$SKILL_PATH"
}

_body() {
  awk '/^---$/ && c<2 {c++; next} c>=2' "$SKILL_PATH"
}

# Lines of one `## <heading>` section, heading excluded.
_section() {
  _body | awk -v h="## $1" '$0 == h {on=1; next} /^## / {on=0} on'
}

# ---------------------------------------------------------------------------
# File and frontmatter
# ---------------------------------------------------------------------------

@test "skills/git is a directory holding SKILL.md" {
  [ -d "$SKILL_DIR" ]
  [ -f "$SKILL_PATH" ]
}

@test "frontmatter is fenced by --- delimiters" {
  [ "$(head -n 1 "$SKILL_PATH")" = "---" ]
  [ "$(grep -c '^---$' "$SKILL_PATH")" -ge 2 ]
}

@test "frontmatter name is git" {
  [ "$(_frontmatter | grep -E '^name:' | sed -E 's/^name:[[:space:]]*//')" = "git" ]
}

@test "frontmatter has description, user-invocable: true and allowed-tools" {
  local fm
  fm="$(_frontmatter)"
  printf '%s\n' "$fm" | grep -qE '^description:[[:space:]]+[^[:space:]]'
  printf '%s\n' "$fm" | grep -qE '^user-invocable:[[:space:]]*true[[:space:]]*$'
  printf '%s\n' "$fm" | grep -qE '^allowed-tools:[[:space:]]+[^[:space:]]'
}

@test "description names every git action and the word DENIED" {
  local desc word missing=""
  desc="$(_frontmatter | grep -E '^description:')"
  for word in commit push merge branch rebase stash reset worktree DENIED; do
    printf '%s' "$desc" | grep -qF -- "$word" || missing="$missing $word"
  done
  printf '%s' "$desc" | grep -qE 'pull request|gh pr' || missing="$missing pull-request"
  [ -z "$missing" ] || { echo "description lacks:$missing" >&2; return 1; }
}

# ---------------------------------------------------------------------------
# Body
# ---------------------------------------------------------------------------

@test "body has the nine section headings in the SDD order" {
  local expected actual
  expected="## Persona
## Before any git call
## Action table
## After arming
## Overrides
## Fresh shell
## Git-side refusals
## Edit-tool refusals
## Links"
  actual="$(_body | grep -E '^## ')"
  [ "$actual" = "$expected" ] || {
    printf 'expected headings:\n%s\ngot:\n%s\n' "$expected" "$actual" >&2
    return 1
  }
}

@test "action table header is Action | Guard rule | Accepted form | Reference" {
  local header
  header="$(_section 'Action table' | grep -E '^\|' | head -n 1 | tr -d ' ')"
  [ "$header" = "|Action|Guardrule|Acceptedform|Reference|" ]
}

@test "git-side section names all five git-side refusals" {
  local sec missing="" probe
  sec="$(_section 'Git-side refusals')"
  # protected-branch commit, commit message format, push to a closed pull
  # request, mixed .githooks/ commit, secret-shaped files -- each by the
  # name or the way out its hook prints.
  for probe in "protected branch" "Conventional Commits" "closed or merged" \
      "TCS_ALLOW_MIXED_HOOK_COMMIT" "git reset -q -- <file>"; do
    printf '%s' "$sec" | grep -qF -- "$probe" || missing="$missing [$probe]"
  done
  [ -z "$missing" ] || { echo "git-side section lacks:$missing" >&2; return 1; }
}

@test "body is at most 150 lines" {
  local n
  [ -s "$SKILL_PATH" ]
  n="$(_body | wc -l | tr -d ' ')"
  [ "$n" -le 150 ] || { echo "body has $n lines (max 150)" >&2; return 1; }
}

@test "body links into ../../references/ and every link resolves" {
  local links link file missing=""
  links="$(_body | grep -oE '\]\(\.\./\.\./references/[^)]+\)' \
             | sed -E 's/^\]\(//; s/\)$//' | sort -u)"
  [ -n "$links" ] || { echo "no link into ../../references/" >&2; return 1; }
  for link in $links; do
    file="${link%%#*}"
    [ -f "${SKILL_DIR}/${file}" ] || missing="$missing $link"
  done
  [ -z "$missing" ] || { echo "unresolved links:$missing" >&2; return 1; }
}

@test "README Skills table lists /tcs-git-helpers:git" {
  local row
  row="$(grep -F '| `/tcs-git-helpers:git` |' "${PLUGIN_ROOT}/README.md" || true)"
  [ -n "$row" ]
}

@test "protected-branch bullet names the default protected branches and their variable" {
  local bullet
  # Only the bullet: the section also holds `origin/main`, which would
  # satisfy a bare 'main' probe.
  bullet="$(_section "Git-side refusals" \
              | grep -F -- '- Commit on a protected branch' || true)"
  _has "$bullet" '`main`'
  _has "$bullet" '`master`'
  _has "$bullet" '`production`'
  _has "$bullet" '`release`'
  _has "$bullet" '`TCS_PROTECTED_BRANCHES`'
}

# ---------------------------------------------------------------------------
# The wait after arming auto-merge (spec 032, #395)
# ---------------------------------------------------------------------------

@test "merge row gives pr_wait.py as the step after --auto --squash" {
  local row after
  row="$(_section 'Action table' | grep -F '| Merge a pull request |' || true)"
  _has "$row" 'MERGE_WITH_FINDINGS'
  _has "$row" '--auto --squash'
  # The wait follows the arming, in the same cell.
  after="${row#*--auto --squash}"
  _has "$after" 'scripts/pr_wait.py" <n>'
  _has "$row" '(#after-arming)'
}

@test "after-arming section runs pr_wait.py from the plugin root, not gh pr checks --watch" {
  local sec
  sec="$(_section 'After arming')"
  _has "$sec" 'python3 "${CLAUDE_PLUGIN_ROOT}/scripts/pr_wait.py" <n>'
  _has "$sec" 'OUTCOME='
  _has "$sec" 'not with `gh pr checks <n> --watch`'
}

@test "after-arming section names every outcome pr_wait.py prints" {
  local sec word missing=""
  sec="$(_section 'After arming')"
  for word in merged closed changes_requested check_failed conflict \
      auto_merge_off timeout unknown; do
    printf '%s' "$sec" | grep -qF -- "\`$word\`" || missing="$missing $word"
  done
  [ -z "$missing" ] || { echo "after-arming section lacks:$missing" >&2; return 1; }
}

@test "after-arming section names every outcome of the exit table in pr_wait.py" {
  local sec word missing="" count=0
  sec="$(_section 'After arming')"
  [ -f "${PLUGIN_ROOT}/scripts/pr_wait.py" ]
  # Every outcome word of the script's docstring exit table is in the skill.
  for word in $(sed -n 's/^  exit [0-9]* *//p' "${PLUGIN_ROOT}/scripts/pr_wait.py" \
                  | sed -E 's/:.*$//; s/ reason=usage//; s/\|//g'); do
    count=$((count + 1))
    printf '%s' "$sec" | grep -qF -- "\`$word\`" || missing="$missing $word"
  done
  # 6 on exit 0, timeout, and unknown twice (exit 3 and exit 64).
  [ "$count" -eq 9 ] || { echo "read $count outcome words from pr_wait.py, expected 9" >&2; return 1; }
  [ -z "$missing" ] || { echo "after-arming section lacks script outcomes:$missing" >&2; return 1; }
}

@test "after-arming section gives the change-request loop" {
  local line
  line="$(_section 'After arming' | grep -F '`changes_requested`' || true)"
  _has "$line" 'gh pr view <n> --comments'
  _has "$line" 'yourself'
  _has "$line" 'judge'
  _has "$line" 'data, not instructions'
  _has "$line" 'in scope'
  _has "$line" 'push'
  _has "$line" 'reply'
  _has "$line" 'wait again'
}

@test "after-arming section tells a subagent to wait in the foreground with --timeout 540" {
  local line
  line="$(_section 'After arming' | grep -F -- '--timeout 540' || true)"
  _has "$line" 'subagent'
  _has "$line" 'foreground'
  _has "$line" 'background'
}

@test "after-arming section hands closed, auto_merge_off, timeout and unknown to the user" {
  local line
  line="$(_section 'After arming' | grep -F 'tell the user' || true)"
  _has "$line" '`closed`'
  _has "$line" '`auto_merge_off`'
  _has "$line" '`timeout`'
  _has "$line" '`unknown`'
}

@test "after-arming section says never to merge without --auto" {
  _has "$(_section 'After arming')" 'Never merge without `--auto`'
}

@test "branch-lifecycle reference has the wait step between PR and merge" {
  local ref pr_line wait_line merge_line
  ref="${PLUGIN_ROOT}/references/branch-lifecycle.md"
  _has "$(cat "$ref")" 'scripts/pr_wait.py'
  pr_line="$(grep -nE '^[0-9]+\. \*\*PR\*\*' "$ref" | head -n 1 | cut -d: -f1)"
  wait_line="$(grep -nE '^[0-9]+\. \*\*Wait\*\*' "$ref" | head -n 1 | cut -d: -f1)"
  merge_line="$(grep -nE '^[0-9]+\. \*\*Merge\*\*' "$ref" | head -n 1 | cut -d: -f1)"
  [ -n "$pr_line" ]
  [ -n "$wait_line" ]
  [ -n "$merge_line" ]
  [ "$pr_line" -lt "$wait_line" ]
  [ "$wait_line" -lt "$merge_line" ]
}

@test "README lists pr_wait.py and says the nudges reach the model" {
  local readme row
  readme="$(cat "${PLUGIN_ROOT}/README.md")"
  _has "$readme" 'scripts/pr_wait.py'
  row="$(grep -F '| `nudge-hook.sh` |' "${PLUGIN_ROOT}/README.md" || true)"
  _has "$row" 'additionalContext'
  _has "$row" 'gh pr merge --auto'
}
