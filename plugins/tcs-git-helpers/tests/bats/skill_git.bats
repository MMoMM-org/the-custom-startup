#!/usr/bin/env bats
# skills/git/SKILL.md contract test (spec 031, SDD C4, #351).
#
# Static checks against the skill text; the skill is read by Claude, not run.
# Which rule IDs and override names the skill may use is the drift test's job
# (spec 031, C3). This file checks the shape the refusals rely on: the
# frontmatter that makes the skill trigger, the eight body sections in their
# fixed order, the five git-side refusals, the line budget and the links into
# references/.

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

@test "body has the eight section headings in the SDD order" {
  local expected actual
  expected="## Persona
## Before any git call
## Action table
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
