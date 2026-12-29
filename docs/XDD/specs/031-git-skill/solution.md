---
title: "Git skill: hook-compliant git commands on the first try"
status: complete
version: "1.0"
---

# Solution Design Document

## Validation Checklist

### CRITICAL GATES (Must Pass)

- [x] All required sections are complete
- [x] No [NEEDS CLARIFICATION] markers remain
- [x] Architecture pattern is clearly stated with rationale
- [x] **All architecture decisions confirmed by user**
- [x] Every interface has specification

### QUALITY CHECKS (Should Pass)

- [x] All context sources are listed with relevance ratings
- [x] Project commands are discovered from actual project files
- [x] Constraints → Strategy → Design → Implementation path is logical
- [x] Every component in diagram has directory mapping
- [x] Error handling covers all error types
- [x] Quality requirements are specific and measurable
- [x] Component names consistent across diagrams
- [x] A developer could implement from this design
- [x] Implementation examples use actual schema column names (not pseudocode), verified against migration files — not applicable, no database
- [x] Complex queries include traced walkthroughs with example data showing how the logic evaluates

---

## Output Schema

### SDD Status Report

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| specId | string | Yes | Spec identifier (NNN-name format) |
| architecture | ArchitectureSummary | Yes | Architecture overview |
| sections | SectionStatus[] | Yes | Status of each SDD section |
| adrs | ADRStatus[] | Yes | Architecture decision statuses |
| validationPassed | number | Yes | Validation items passed |
| validationPending | number | Yes | Validation items pending |
| nextSteps | string[] | Yes | Recommended next actions |

### ArchitectureSummary

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| pattern | string | Yes | Selected architecture pattern |
| keyComponents | string[] | Yes | Main system components |
| externalIntegrations | string[] | No | External services integrated |

### SectionStatus

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| name | string | Yes | Section name |
| status | enum: `COMPLETE`, `NEEDS_DECISION`, `IN_PROGRESS` | Yes | Current state |
| detail | string | No | What decision is needed or what's in progress |

### ADRStatus

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| id | string | Yes | ADR identifier (e.g., ADR-1) |
| name | string | Yes | Decision name |
| status | enum: `CONFIRMED`, `PENDING` | Yes | Confirmation state |

---

## Constraints

CON-1 **Shell portability.** Guard scripts run under `/bin/bash` 3.2 on macOS and bash 5 on Linux. No PCRE classes (`\s`, `\b`), no bounded `{m,n}` in `[[ =~ ]]`, no BSD `[[:<:]]` (`docs/ai/memory/active.md`). Tests run on both CI runners (`tests.yml`, `tests-macos.yml`).
CON-2 **No decision change.** Every command in `tests/fixtures/commands/destructive_corpus.txt` and every existing guard test keeps its decision. Only message text changes.
CON-3 **Message cap.** A refusal is cut to 15 lines (`block-bad-git-ops.sh:221`, SDD §Quality Requirements EC1 of the original guard spec). Anything that must survive goes before the cut.
CON-4 **On-demand context only.** The skill loads by description or by name; no startup line (`declined.md` 2026-09-05, user decision 2026-12-29).
CON-5 **Release by merge.** Versions come from `auto-bump-versions.yml`; a new skill is a minor bump, which needs the exact next-minor heading in `CHANGELOG.md` (ADR-6 in `docs/ai/memory/decisions.md`).
CON-6 **`.githooks/` templates untouched** (versioned bundle shipped to other repositories).

## Implementation Context

**IMPORTANT**: You MUST read and analyze ALL listed context sources to understand constraints, patterns, and existing architecture.

### Required Context Sources

#### Documentation Context
```yaml
- doc: docs/XDD/specs/031-git-skill/requirements.md
  relevance: CRITICAL
  why: "Features F1-F4 and their acceptance criteria"

- doc: docs/XDD/specs/031-git-skill/research.md
  relevance: HIGH
  why: "Refusal counts, retry sequences, rule interactions this design answers"

- doc: plugins/tcs-git-helpers/references/INDEX.md
  relevance: HIGH
  why: "Symptom-to-reference table; the skill links here instead of restating"

- doc: plugins/tcs-git-helpers/references/sandbox-and-git-config.md
  relevance: HIGH
  why: "SANDBOX_CHAINED_GIT / SANDBOX_GITHOOKS_SWITCH background and fixes (lines 183-363)"

- doc: docs/about/principles.md
  relevance: MEDIUM
  why: "§2.1 description is the activation contract; §2.3 what a subagent receives"

- doc: plugins/tcs-helper/skills/skill-author/SKILL.md
  relevance: MEDIUM
  why: "Skill audit that must run before the new skill is committed"
```

#### Code Context
```yaml
- file: plugins/tcs-git-helpers/scripts/block-bad-git-ops.sh
  relevance: CRITICAL
  why: "_record_deny (162), _maybe_deny (180), _emit_permission_decision_deny (206-235), rule call sites (296, 393, 437, 652, 784, 822, 834, 853-906)"

- file: plugins/tcs-git-helpers/scripts/lib/sandbox_chain.sh
  relevance: HIGH
  why: "Which forms write .git/config (_sc_branch_create_tracks: --no-track exempts) and what counts as a bare call"

- file: plugins/tcs-git-helpers/scripts/lib/pattern_match.sh
  relevance: HIGH
  why: "PATTERN_PUSH_UPSTREAM (183), PATTERN_BRANCH_UPSTREAM (186): what the compliant alternatives must avoid"

- file: plugins/tcs-git-helpers/scripts/lib/override.sh
  relevance: HIGH
  why: "Override position rules (79-96): first token, one leading cd allowed"

- file: plugins/tcs-git-helpers/scripts/worktree-exit-guard.sh
  relevance: MEDIUM
  why: "WORKTREE_EXIT_WITH_CHANGES (201-240), its own deny text"

- file: plugins/tcs-git-helpers/scripts/ask-guard.sh
  relevance: MEDIUM
  why: "ASK_<NAME> rules (120-151), user-configured, ask not deny"

- file: plugins/tcs-git-helpers/scripts/pre-edit-branch-check.sh
  relevance: MEDIUM
  why: "Main-branch edit refusal (no rule ID, override CLAUDE_ALLOW_MAIN_EDITS at relaunch)"

- file: plugins/tcs-git-helpers/scripts/protect-git-internals.sh
  relevance: MEDIUM
  why: "Edit/Write refusal on .githooks/, .git/config, .git/hooks/ (no rule ID)"

- file: plugins/tcs-git-helpers/templates/githooks/{pre-commit,commit-msg,pre-push}
  relevance: MEDIUM
  why: "Git-side refusals the skill describes (read only, not changed)"

- file: plugins/tcs-git-helpers/tests/bats/skill_git_audit.bats
  relevance: HIGH
  why: "Pattern for the skill contract test"

- file: plugins/tcs-git-helpers/tests/bats/block-bad-git-ops.bats, sandbox_chained_git.bats, command_corpus.bats
  relevance: HIGH
  why: "Existing assertions on refusal text that the message change must keep green or update deliberately"

- file: plugins/tcs-git-helpers/README.md, CHANGELOG.md
  relevance: MEDIUM
  why: "Skills table (line 9), changelog heading convention"
```

#### External APIs (if applicable)
Not applicable — no external service. The only consumer of the refusal text is Claude Code's PreToolUse `permissionDecisionReason`.

### Implementation Boundaries

- **Must Preserve**: every guard decision (CON-2); the JSON shape of the refusal; override semantics in `lib/override.sh`; the 15-line cap; the `[RULE] message` line format that existing tests and the transcript research parse.
- **Can Modify**: refusal text in `block-bad-git-ops.sh` (`_record_deny`, `_emit_permission_decision_deny`, the SANDBOX_CHAINED_GIT message, the MERGE_WITH_FINDINGS suffix); `worktree-exit-guard.sh`, `pre-edit-branch-check.sh` and `protect-git-internals.sh` refusal text (skill pointer only); `references/stale-branch-cleanup.md`; plugin README and CHANGELOG.
- **Must Not Touch**: `templates/githooks/*` (CON-6); `lib/pattern_match.sh` and `lib/sandbox_chain.sh` logic; `ask-guard.sh` (user-configured rules, messages come from the repo's config); tcs-helper skills (#384).

### External Interfaces

#### System Context Diagram

```mermaid
graph TB
    Agent[Agent: main session or subagent]
    Skill[skills/git/SKILL.md]
    Guard[PreToolUse guards]
    Refs[references/*.md]
    Drift[Drift test - bats]
    Scripts[Guard scripts - rule call sites]

    Agent -- loads by description or /tcs-git-helpers:git --> Skill
    Skill -- links --> Refs
    Agent -- Bash git/gh command --> Guard
    Guard -- refusal text naming the skill --> Agent
    Drift -- reads rule IDs --> Scripts
    Drift -- checks --> Skill
    Drift -- checks --> Refs
```

#### Interface Specifications

```yaml
inbound:
  - name: "Skill activation"
    type: Claude Code skill loader
    format: SKILL.md frontmatter description + /tcs-git-helpers:git
    data_flow: "Agent loads the guide before a git action"

  - name: "Guard refusal"
    type: PreToolUse hook output
    format: JSON {hookSpecificOutput: {permissionDecision: deny, permissionDecisionReason}}
    data_flow: "Rule-specific advice plus skill pointer back to the agent"

outbound: []

data:
  - name: "Rule call sites in guard scripts"
    type: Bash source text
    data_flow: "Read by the drift test to derive the rule-ID set"
```

### Cross-Component Boundaries (if applicable)

- **API Contracts**: the refusal JSON shape and the `[RULE] message` line prefix are relied on by tests and by transcript analysis; both stay.
- **Team Ownership**: single maintainer.
- **Shared Resources**: `references/` is cited by refusals, the git-audit skill and now the git skill.
- **Breaking Change Policy**: no consumer-visible break; text changes only.

### Project Commands

```bash
# Discovered from .github/workflows/tests.yml
Test (all plugins):   bats --formatter tap --recursive --print-output-on-failure plugins/*/tests/bats
Test (this plugin):   bats --recursive plugins/tcs-git-helpers/tests/bats
Test (one file):      bats plugins/tcs-git-helpers/tests/bats/skill_git.bats
Lint (hook scripts):  shellcheck -x -s bash --severity=warning plugins/tcs-git-helpers/scripts/*.sh
Build/Install:        none — plugin files are served as-is; release by merge + auto-bump
Local skill test:     cp -r plugins/tcs-git-helpers/skills/git into plugin cache and marketplace (CLAUDE.md), /reload-plugins
```

## Solution Strategy

- **Architecture Pattern:** documentation-as-code with a static drift check. One on-demand skill holds the action-to-rule guide; the guards keep enforcing and only change what they say; a bats test derives the rule set from the guard source and fails when the skill or references disagree.
- **Integration Approach:** the skill is a new directory under the existing plugin's `skills/`, picked up automatically wherever the plugin is enabled. Refusals gain a skill pointer in their first line and rule-aware override advice.
- **Justification:** the guards are already the single enforcement point and already cite references (precedent). A registry file would make the guards depend on a data file at runtime for a text-only gain (ADR-1). A short skill matches the on-demand constraint (CON-4) and the activation research (description plus refusal pointer).
- **Key Decisions:** ADR-1 to ADR-4 below.

## Building Block View

### Components

```mermaid
graph LR
    SK[C1 git skill] --> RF[references/]
    GM[C2 refusal messages] --> SK
    DT[C3 drift test] --> SK
    DT --> RF
    DT --> GS[guard scripts]
    GM -. lives in .-> GS
    ST[C4 skill contract test] --> SK
```

| Component | Responsibility (exclusive) | PRD features |
|---|---|---|
| C1 git skill (`skills/git/SKILL.md`) | The guide content: action → rule → compliant form, override placement, fresh-shell forms, git-side refusals, links | F1 |
| C2 refusal messages (`block-bad-git-ops.sh`, `worktree-exit-guard.sh`, `pre-edit-branch-check.sh`, `protect-git-internals.sh`) | What a refusal says: skill pointer, rule-aware override advice, rule-aware near-miss hint, rule's own reference | F2, F4 |
| C3 drift test (`tests/bats/rule_docs_drift.bats`) | Agreement between rule IDs emitted and rule IDs / override names documented | F3 |
| C4 skill contract test (`tests/bats/skill_git.bats`) | Shape of the skill: frontmatter, triggers, required sections, size budget | F1 (form) |

Docs (README row, CHANGELOG entry, reference fix) belong to C1's delivery and C3's first run respectively; they own no behaviour.

### Directory Map

**Component**: tcs-git-helpers
```
plugins/tcs-git-helpers/
├── skills/
│   └── git/
│       └── SKILL.md                      # NEW: C1
├── scripts/
│   ├── block-bad-git-ops.sh              # MODIFY: C2 (_record_deny, _emit_permission_decision_deny, SANDBOX_CHAINED_GIT text)
│   ├── worktree-exit-guard.sh            # MODIFY: C2 (skill pointer in refusal)
│   ├── pre-edit-branch-check.sh          # MODIFY: C2 (skill pointer in main-edit refusal)
│   └── protect-git-internals.sh          # MODIFY: C2 (skill pointer in refusal)
├── references/
│   └── stale-branch-cleanup.md           # MODIFY: wrong override name (F3 first run)
├── tests/bats/
│   ├── skill_git.bats                    # NEW: C4
│   ├── rule_docs_drift.bats              # NEW: C3
│   ├── block-bad-git-ops.bats            # MODIFY: assertions for pointer, rule-aware advice
│   ├── merge-with-findings.bats          # MODIFY: header/suffix assertions if affected
│   └── sandbox_chained_git.bats          # MODIFY: assertions for the new SANDBOX_CHAINED_GIT text
├── README.md                             # MODIFY: Skills table row
└── CHANGELOG.md                          # MODIFY: next-minor heading + entry
```

### Interface Specifications

#### Interface Documentation References

```yaml
interfaces:
  - name: "PreToolUse deny output"
    doc: Claude Code hooks reference (PreToolUse, permissionDecisionReason)
    relevance: HIGH
    why: "The reason string is what the agent reads; shape unchanged"
  - name: "Override token contract"
    doc: plugins/tcs-git-helpers/scripts/lib/override.sh (79-96)
    relevance: HIGH
    why: "Where an override is honoured; the advice text must match it"
```

#### Data Storage Changes
None.

#### Internal API Changes

**C1 — skill frontmatter**
```yaml
name: git
description: "Use before committing, pushing, branching, merging, opening or merging a pull request, rebasing, stashing, resetting, deleting a branch or leaving a worktree in a repo guarded by tcs-git-helpers — and after any 'tcs-git-helpers DENIED' refusal. Gives the form each guard accepts. Triggers on: git commit, git push, push -u, switch -c, checkout -b, branch -d, gh pr create, gh pr merge, rebase, stash, reset, worktree, DENIED, override."
user-invocable: true
allowed-tools: Read
```
The first ~50 characters carry the action words (principles §2.1). Final wording passes the skill-author audit.

**C1 — body sections (order fixed, ≤ 150 lines)**
1. Persona (one line, `Active skill: tcs-git-helpers:git`).
2. Before any git call — three rules: a `.git/config`-writing command runs alone; overrides are the first token; text that contains git commands goes through the Write tool, not a heredoc (#385).
3. Action table: `Action | Guard rule | Accepted form | Reference`. One row per action, every Claude-side rule ID appears at least once.
4. Overrides: position, one-shot, which rules cannot be overridden in the same call (SANDBOX_CHAINED_GIT and any rule combined with it, #386), master override is last resort.
5. Fresh shell (subagents): the cwd does not carry over; forms that need no chaining (`git push origin <b>` without `-u`, `git switch -c <b> --no-track origin/main`, `gh pr create --head <b>`).
6. Git-side refusals: protected-branch commit, Conventional Commits subject (types, ≤ 90 chars), push to closed PR, mixed `.githooks/` commit, secret-shaped files.
7. Edit-tool refusals: edits on main, edits to git internals.
8. Links: `references/INDEX.md` and the per-topic references.

**C2 — refusal text**

```
tcs-git-helpers DENIED: <n> rule(s) matched — compliant forms: /tcs-git-helpers:git
  - [RULE] <message> <override advice for RULE>
  ...
References: <rule-specific reference, else the three defaults>
Master override: CLAUDE_ALLOW_GIT_BAD_OPS=1 (loud warn; granular preferred)
⚠ <near-miss hint, rule-aware>              # only when an override token is present
```

Override advice per rule (`_record_deny` gains a lookup, default unchanged):

| Rule | Advice suffix |
|---|---|
| SANDBOX_CHAINED_GIT | `(a prefix keeps it sandboxed: use CLAUDE_ALLOW_SANDBOX_CHAINED_GIT=1 only if this session runs unsandboxed. Run the bare command alone from a shell already in the repo; from another dir push without -u, or put --no-track after -c <branch>)` |
| every other rule | `(override: prefix the command with CLAUDE_ALLOW_<RULE>=1)` — unchanged |

Near-miss hint: when SANDBOX_CHAINED_GIT is among the matched rules, the hint drops "a leading 'cd <path> &&' is fine" and says that in a sandboxed session neither a prefix nor a `cd` works for this command. Otherwise unchanged.

MERGE_WITH_FINDINGS builds its own suffix and appends to `DENY_REASONS` directly (`block-bad-git-ops.sh:675, 691`), bypassing `_record_deny`. Its suffix switches to `_override_advice` so that one function produces every override line.

`worktree-exit-guard.sh`: its refusal (first line `Cannot exit worktree:`) gains the same pointer sentence on its first line. `pre-edit-branch-check.sh` (main-edit refusal) and `protect-git-internals.sh`: each single-line reason gains the sentence ` See /tcs-git-helpers:git.` at its end. The main-edit reason is otherwise kept verbatim with the user-global hook's text (comment at `pre-edit-branch-check.sh:114`); the pointer is the only addition.

**C2 — rule-specific reference (F4, Could):** a `case` from rule ID to reference file in `_emit_permission_decision_deny`; the References line lists the distinct references of the mapped rules among those matched; unmapped rules add nothing. Only when none of the matched rules is mapped does it fall back to the three defaults (PRD F4 as amended). Example: RESET_HARD + MERGE_WITH_FINDINGS → `destructive-ops.md` only. Mapping: SANDBOX_*, HOOKSPATH_OVERRIDE → sandbox-and-git-config.md; FORCE_PUSH → force-push-safety.md; PUSH_TO_CLOSED_PR, RESUME_MERGED_BRANCH → squash-merge-trap.md; BRANCH_FROM_UNFINISHED → branch-lifecycle.md; RESET_HARD, CLEAN_FORCE, DESTRUCTIVE_*, STASH_DESTROY, REFLOG_EXPIRE, FORCE_BRANCH_DELETE, REMOTE_BRANCH_DELETE → destructive-ops.md; others unmapped.

**C3 — drift test contract**
```
RULES_EMITTED  = IDs found in plugins/tcs-git-helpers/scripts/{*,lib/*}.sh by four forms:
                   _maybe_deny <ID>
                   _maybe_check_setup_sentinel <ID>
                   rule="<ID>"   (local rule=… assignments)
                   _check_and_consume_override "<ID>"   (excluding ASK_$… dynamic names)
OVERRIDES_VALID = { CLAUDE_ALLOW_<ID> : ID ∈ RULES_EMITTED }
                  ∪ { CLAUDE_ALLOW_GIT_BAD_OPS, CLAUDE_ALLOW_MAIN_EDITS }
                  ∪ { tokens matching ^CLAUDE_ALLOW_ASK_[A-Z_]*$  (bare prefix included: references/ask-guard.md writes CLAUDE_ALLOW_ASK_<NAME>) }

T1: every ID in RULES_EMITTED occurs in skills/git/SKILL.md            → fail lists missing IDs
T2: every rule token in the SKILL.md action table's rule column, and every bracketed [RULE_ID] token in references/*.md, ∈ RULES_EMITTED; tokens starting ASK_ are exempt (user-configured family) → fail lists unknown with file
T3: every CLAUDE_ALLOW_[A-Z_]+ in SKILL.md and references/*.md ∈ OVERRIDES_VALID → fail lists unknown names with file
T4: RULES_EMITTED is non-empty and contains SANDBOX_CHAINED_GIT and BRANCH_FROM_UNFINISHED (guards the extractor itself)
```

**C4 — skill contract test:** file exists in a directory; frontmatter `name: git`, `description`, `user-invocable`, `allowed-tools`; description contains `commit`, `push`, `merge`, `branch`, `pull request` or `gh pr`, `rebase`, `stash`, `reset`, `worktree` and `DENIED`; body contains the eight section headings in order; the git-side section names all five git-side refusals (protected-branch commit, commit message format, push to a closed pull request, mixed `.githooks/` commit, secret-shaped files); body ≤ 150 lines; every relative link into `../../references/` resolves.

#### Application Data Models
None — no runtime data. The only structured data is the rule-ID set derived at test time (C3).

#### Integration Points

```yaml
- from: C2 refusal messages
  to: C1 git skill
    - protocol: text pointer in permissionDecisionReason
    - data_flow: "Skill name on the refusal's first line"
- from: C3 drift test
  to: guard scripts, C1, references/
    - protocol: file read (grep) at test time
    - data_flow: "Rule IDs and override names"
- from: C1 git skill
  to: references/
    - protocol: relative Markdown links (../../references/<file>.md)
    - data_flow: "Depth on demand"
```

### Implementation Examples

#### Example: rule-aware override advice in `_record_deny`

**Why this example**: the suffix is the one place where a generic string becomes wrong for one rule; this shows the shape without touching decisions.

```bash
# Override advice that is true for the rule that fired (spec 031, F2).
_override_advice() {
  case "$1" in
    SANDBOX_CHAINED_GIT)
      printf '%s' "(a prefix keeps it sandboxed: use CLAUDE_ALLOW_SANDBOX_CHAINED_GIT=1 only if this session runs unsandboxed. Run the bare command alone from a shell already in the repo; from another dir push without -u, or put --no-track after -c <branch>)" ;;
    *)
      printf '%s' "(override: prefix the command with CLAUDE_ALLOW_${1}=1)" ;;
  esac
}

_record_deny() {
  local rule="$1" msg="$2"
  DENY_REASONS+=("[${rule}] ${msg} $(_override_advice "$rule")")
  return 0
}
```

#### Example: drift test extraction (traced)

**Why this example**: the extractor must catch all four call forms; a miss passes T1 silently.

```bash
_rules_emitted() {
  local d="$PLUGIN_ROOT/scripts"
  {
    grep -hoE '_maybe_deny [A-Z][A-Z_]+' "$d"/*.sh "$d"/lib/*.sh | awk '{print $2}'
    grep -hoE '_maybe_check_setup_sentinel [A-Z][A-Z_]+' "$d"/*.sh "$d"/lib/*.sh | awk '{print $2}'
    grep -hoE 'rule="[A-Z][A-Z_]+"' "$d"/*.sh "$d"/lib/*.sh | sed -E 's/rule="([A-Z_]+)"/\1/'
    grep -hoE '_check_and_consume_override "[A-Z][A-Z_]+"' "$d"/*.sh "$d"/lib/*.sh | sed -E 's/.*"([A-Z_]+)"/\1/'
  } | sort -u
  # Verified 2026-12-29: yields exactly the 18 IDs below.
}
```

Traced against the current tree:

| Source line | Form | Yields |
|---|---|---|
| `block-bad-git-ops.sh:853` `_maybe_deny RESET_HARD …` | 1 | RESET_HARD |
| `block-bad-git-ops.sh:906` `_maybe_check_setup_sentinel HOOKSPATH_OVERRIDE …` | 2 | HOOKSPATH_OVERRIDE |
| `block-bad-git-ops.sh:296` `local rule="PUSH_TO_CLOSED_PR"` | 3 | PUSH_TO_CLOSED_PR |
| `block-bad-git-ops.sh:652` `local rule="MERGE_WITH_FINDINGS" json …` | 3 | MERGE_WITH_FINDINGS |
| `worktree-exit-guard.sh:201` `_check_and_consume_override "WORKTREE_EXIT_WITH_CHANGES"` | 4 | WORKTREE_EXIT_WITH_CHANGES |
| `ask-guard.sh:127` `_check_and_consume_override "ASK_$name"` | 4 | — (`$` stops the class; dynamic, excluded by design) |
| `block-bad-git-ops.sh:183` `_check_and_consume_override "$rule"` | 4 | — (variable) |

Expected set (18): RESET_HARD, CLEAN_FORCE, DESTRUCTIVE_CHECKOUT, DESTRUCTIVE_RESTORE, FORCE_BRANCH_DELETE, STASH_DESTROY, REFLOG_EXPIRE, NO_VERIFY, PUSH_TO_CLOSED_PR, FORCE_PUSH, REMOTE_BRANCH_DELETE, MERGE_WITH_FINDINGS, BRANCH_FROM_UNFINISHED, RESUME_MERGED_BRANCH, SANDBOX_GITHOOKS_SWITCH, SANDBOX_CHAINED_GIT, HOOKSPATH_OVERRIDE, WORKTREE_EXIT_WITH_CHANGES. (The research table's 19th entry is the dynamic `ASK_<NAME>` family, documented in the skill as a pattern.) Comment lines that mention an ID in one of these forms would also match; acceptable, since they name a real rule.

#### Test Examples as Interface Documentation

```bash
# In sandbox_chained_git.bats, reusing its sandboxed-settings fixture and its _hook helper (line ~48).
@test "SANDBOX_CHAINED_GIT advice limits the override to unsandboxed sessions" {
  _hook 'cd "$REPO" && git push -u origin feat/x'
  _has "$output" '[SANDBOX_CHAINED_GIT]'
  _lacks "$output" '(override: prefix the command with CLAUDE_ALLOW_SANDBOX_CHAINED_GIT=1)'
  _has "$output" 'only if this session runs unsandboxed'
  _has "$output" 'shell already in the repo'
}

# In block-bad-git-ops.bats, using _run_hook_with_cmd from tests/bats/lib/helpers.bash.
@test "every refusal's first line names the git skill" {
  _run_hook_with_cmd 'git reset --hard'
  _has "$output" 'rule(s) matched — compliant forms: /tcs-git-helpers:git'
}
```
(`_has`/`_lacks` from `tests/bats/lib/helpers.bash:17,22`. Bare `[[ ]]` assertions are rejected by the repo-root `tests/test_bats_blind_assertions.py`. Exact helper names and fixture setup: read the target file first.)

## Runtime View

### Primary Flow

#### Primary Flow: agent pushes a new branch
1. Agent's task reaches "push the branch and open a PR"; the skill description matches "push", the agent loads it.
2. The action table row for "push a new branch" says: run `git push -u origin <b>` alone; from another directory, `git -C <repo> push origin <b>` and `gh pr create --head <b>`.
3. Agent runs the bare form; the guard finds no rule; the push succeeds.

```mermaid
sequenceDiagram
    actor Agent
    participant Skill as git skill
    participant Guard as block-bad-git-ops.sh
    participant Git

    Agent->>Skill: load (description match: push)
    Skill-->>Agent: accepted form for "push a new branch"
    Agent->>Guard: git push -u origin feat/x (alone)
    Guard-->>Agent: allow
    Agent->>Git: push
```

#### Secondary flow: refusal and recovery
```mermaid
sequenceDiagram
    actor Agent
    participant Guard as block-bad-git-ops.sh
    participant Skill as git skill

    Agent->>Guard: cd repo && git push -u origin feat/x
    Guard-->>Agent: DENIED — compliant forms: /tcs-git-helpers:git; [SANDBOX_CHAINED_GIT] … no prefix override …
    Agent->>Skill: load by name
    Agent->>Guard: git push -u origin feat/x (alone)
    Guard-->>Agent: allow
```

### Error Handling

- **Skill not loaded before the call:** the refusal's first line names it (C2); the 15-line cap cannot cut it.
- **Several rules match:** each line carries its own advice; the generic suffix never appears on SANDBOX_CHAINED_GIT.
- **Override misplaced:** near-miss hint as today, rule-aware for SANDBOX_CHAINED_GIT.
- **Guard script without `CLAUDE_PLUGIN_ROOT`:** references fall back to `tcs-git-helpers/references/…` as today; the skill pointer is a slash-command name, not a path, so it needs no root.
- **Drift test extractor finds nothing (refactor broke the forms):** T4 fails with "no rule IDs extracted".
- **Rule added in a new call form:** T4 still passes and the new rule is invisible to T1 — see Gotchas, "Extractor blind spot".

### Complex Logic (if applicable)

```
ALGORITHM: compose refusal (C2)
INPUT: DENY_REASONS[] (rule, msg), CMD
1. header = "tcs-git-helpers DENIED: n rule(s) matched — compliant forms: /tcs-git-helpers:git"
2. for each (rule, msg): line = "  - [rule] msg " + override_advice(rule)
3. refs = distinct reference_for(rule) over matched rules; empty → three defaults   (F4)
4. append "References: " + refs, master-override line
5. if CMD contains CLAUDE_ALLOW_X=1:
     if SANDBOX_CHAINED_GIT matched → sandbox near-miss hint
     else → existing near-miss hint
6. cut to 15 lines; emit JSON
```

## Deployment View

### Single Application Deployment
- **Environment**: Claude Code plugin, wherever tcs-git-helpers is enabled; no per-repo install (git-setup does not copy skills).
- **Configuration**: none.
- **Dependencies**: none new.
- **Performance**: one extra `case` per refusal; refusals only, not the allow path.

### Multi-Component Coordination (if applicable)
No change: skill and guard ship in one plugin version, so a new guard never points at a missing skill.

## Cross-Cutting Concepts

### Pattern Documentation

```yaml
- pattern: plugins/tcs-git-helpers/tests/bats/skill_git_audit.bats
  relevance: HIGH
  why: "Static contract test per skill"
- pattern: plugins/tcs-git-helpers/tests/README.md (registration-locking)
  relevance: MEDIUM
  why: "Tests that lock documentation to code; the drift test follows the same idea"
- pattern: "references cited from refusals" (references/INDEX.md)
  relevance: HIGH
  why: "Refusal → document precedent the skill pointer extends"
```

### User Interface & UX (if applicable)
Not applicable — no UI. The "interface" is the refusal text and the skill text, both specified above.

### System-Wide Patterns
- Security: no change in enforcement; the skill never weakens a rule and lists the master override only as last resort.
- Error Handling: covered in Runtime View.
- Performance: negligible (refusal path only).
- i18n/L10n: English only (repo standard).
- Logging/Auditing: unchanged; override audit log untouched.

### Multi-Component Patterns (if applicable)
Not applicable — single plugin.

## Architecture Decisions

- [x] ADR-1 Rule source for the drift test: derive rule IDs from the guard scripts' call sites at test time; no registry file.
  - Rationale: guards stay unchanged and self-contained; the drift risk is in the docs, and a test catches it.
  - Trade-offs: a new call form needs a matching extractor line, or the rule is invisible to T1 (T4 guards the extractor only partly).
  - User confirmed: 2026-12-29

- [x] ADR-2 Skill name: `git` → `/tcs-git-helpers:git`, user-invocable and description-triggered.
  - Rationale: matches the issue; short to type after a refusal.
  - Trade-offs: generic name; the description must carry the specificity.
  - User confirmed: 2026-12-29

- [x] ADR-3 Skill shape: one SKILL.md, ≤ 150 lines, links to `references/` for depth.
  - Rationale: one read before a git call; on-demand constraint; avoids becoming a copy of references.
  - Trade-offs: the action table must stay terse; detail lives one click away.
  - User confirmed: 2026-12-29

- [x] ADR-4 Heredoc false positives: out of scope, follow-up #385; the skill advises the Write tool for text containing git commands. Override-vs-sandbox clash likewise out of scope, #386.
  - Rationale: both change guard decisions, which the PRD excludes.
  - Trade-offs: false refusals continue until #385 ships.
  - User confirmed: 2026-12-29

- [x] ADR-5 Skill pointer on the refusal's first line, not a trailing line.
  - Rationale: the 15-line cap cuts trailing lines when several rules match.
  - Trade-offs: a longer first line.
  - User confirmed: 2026-12-29 (PRD Business Rule 4, approved with the PRD)

## Quality Requirements

- **Size:** SKILL.md body ≤ 150 lines (C4 enforces).
- **Refusal length:** ≤ 15 lines unchanged; the first line of a multi-line refusal ≤ 120 characters (single-line edit-guard reasons are exempt; amended 2026-12-29).
- **Decision stability:** 100% of `destructive_corpus.txt` and all existing guard bats tests keep their decision.
- **Portability:** new bats files pass on ubuntu (bash 5) and macOS (bash 3.2).
- **Drift:** C3 runs in the existing `bats` CI job; zero failures on main.

## Acceptance Criteria

**Skill content [PRD F1]**
- [ ] THE SYSTEM SHALL ship `skills/git/SKILL.md` whose description names commit, push, branch, merge, pull request, rebase, stash, reset and worktree, and the word DENIED. (AC-1.1)
- [ ] THE SYSTEM SHALL list, per action, the guarding rule, a one-line reason and an accepted command form. (AC-1.2)
- [ ] THE SYSTEM SHALL name every Claude-side rule ID and every git-side refusal in the skill. (AC-1.3)
- [ ] WHERE an action can be overridden, THE SYSTEM SHALL state the token position; IF it cannot be overridden in the same call, THEN THE SYSTEM SHALL say so and give the two-call sequence. (AC-1.4)
- [ ] THE SYSTEM SHALL give, for each command that must run alone, a form usable from a fresh shell. (AC-1.5)
- [ ] WHERE a reference covers a topic, THE SYSTEM SHALL link it rather than restate it, within the 150-line budget. (AC-1.6)
- [ ] THE SYSTEM SHALL list the skill in the plugin README Skills table and the CHANGELOG. (AC-1.7)

**Refusal messages [PRD F2]**
- [ ] WHEN any Claude-side guard refuses (git/gh command, worktree exit, edit on the default branch, edit to git internals), THE SYSTEM SHALL name `/tcs-git-helpers:git`: on the first line of a multi-line refusal (git/gh, worktree exit), which stays ≤ 120 characters; at the end of a single-line refusal (the two edit guards), where no line cap applies. This is also the recovery path when the skill was not loaded beforehand (PRD F1, criterion 7). (AC-2.1)
- [ ] WHEN SANDBOX_CHAINED_GIT refuses, THE SYSTEM SHALL replace the generic override suffix with advice that a prefix keeps the command sandboxed and the override helps only in an unsandboxed session, and state the run-alone-from-the-repo requirement. (AC-2.2)
- [ ] IF a refused command carries an override token, THEN THE SYSTEM SHALL state the honoured position, and for SANDBOX_CHAINED_GIT that in a sandboxed session no prefix or `cd` works. (AC-2.3)
- [ ] WHEN several rules match, THE SYSTEM SHALL attach each rule's own advice and no advice contradicting another line. (AC-2.4)
- [ ] THE SYSTEM SHALL keep every decision in the command corpus and existing tests unchanged. (AC-2.5)

**Drift guard [PRD F3]**
- [ ] IF a rule ID emitted by a guard is missing from the skill, THEN THE SYSTEM SHALL fail the bats suite naming the ID. (AC-3.1)
- [ ] IF the skill's action table or a reference names an unknown rule ID (ASK_ family exempt), or the skill or a reference names an unknown override variable, THEN THE SYSTEM SHALL fail naming it and the file. (AC-3.2)
- [ ] WHEN skill and guards agree, THE SYSTEM SHALL pass. (AC-3.3)
- [ ] THE SYSTEM SHALL ship with `references/stale-branch-cleanup.md` corrected. (AC-3.4)

**Rule-specific reference [PRD F4, Could]**
- [ ] WHEN a mapped rule refuses, THE SYSTEM SHALL cite its reference, each distinct reference once; unmapped rules alongside it add nothing. (AC-4.1)
- [ ] IF none of the matched rules is mapped, THEN THE SYSTEM SHALL cite the three default references. (AC-4.2)

AC-4.1 and AC-4.2 match PRD F4 as amended 2026-12-29 (defaults only when no matched rule is mapped).

## Risks and Technical Debt

### Known Technical Issues
- Heredoc bodies are matched as commands (#385): false refusals, including on text in this very spec's workflow.
- Override prefix cannot combine with a `.git/config`-writing command (#386).
- `nudge-hook.sh` writes to stderr with exit 0; whether Claude sees it is unverified — not relied on here.

### Technical Debt
- Rule IDs and messages are inline strings at call sites; ADR-1 accepts this and tests the docs instead.
- Refusal text is duplicated in README lines 139-143 and references; only override names and rule IDs are drift-tested, not message wording.

### Implementation Gotchas
- **Existing assertions on refusal text.** As of 2026-12-29, `block-bad-git-ops.bats` and `merge-with-findings.bats` assert `override: prefix` or `rule(s) matched`; `sandbox_chained_git.bats` asserts the SANDBOX_CHAINED_GIT message. Re-run `rg -l "override: prefix|rule\(s\) matched|Run it alone|Override token present|References:" tests/` before changing text; update deliberately, never loosen to pass.
- **The header line is parsed.** Transcript research matched `tcs-git-helpers DENIED: N rule(s) matched`; keep that prefix verbatim and append after it.
- **Running the guard while writing this.** Commands whose text contains git verbs (bats fixtures in heredocs, commit messages) can be refused by the guard itself (#385). Write such files with the Write tool.
- **`gh pr create --head` without upstream.** The fresh-shell form assumes `gh pr create --head <b>` works when the branch was pushed without `-u`. Verify once in a scratch repo before writing it into the skill; if `gh` asks where to push, document `--head <owner>:<b>` instead.
- **Edit-guard reason texts.** `pre-edit-branch-check.sh` and `protect-git-internals.sh` tests may assert their reason text; grep `tests/bats/pre-edit-branch-check.bats` and `protect-git-internals.bats` before appending the pointer.
- **`--no-track` position.** `_sc_branch_create_tracks` skips tokens before `-b`/`-c`, so `git switch --no-track -c <b> origin/main` still counts as tracking. The skill writes `--no-track` after `-c <b>`.
- **`--no-track` does not lift BRANCH_FROM_UNFINISHED.** That rule checks the current branch (dirty, or ahead without a PR) whatever the start point; the skill says the current branch must be clean and finished first.
- **`push.autoSetupRemote`.** With `push.autoSetupRemote=true`, a plain `git push` writes `.git/config` too; the guard cannot see this setting. The skill carries a one-line caveat; verify in the T2.1 scratch repo.
- **Extractor blind spot.** A rule emitted through a fifth call form is not extracted; T4 still passes. Whoever adds a call form adds its grep line to C3.
- **`-C` and PUSH_TO_CLOSED_PR.** For `git -C <repo> push origin <b>`, PUSH_TO_CLOSED_PR checks the PR of the repo's checked-out branch, not of `<b>`; the skill's fresh-shell form pushes the checked-out branch.
- **Skill-author audit** must run before the skill is committed (repo rule), and local testing needs the cache + marketplace copy (CLAUDE.md).
- **bash 3.2:** the extractor uses `grep -E` and `sed -E` only; no `\s`.

## Glossary

### Domain Terms

| Term | Definition | Context |
|------|------------|---------|
| Guard | A tcs-git-helpers PreToolUse hook that can refuse a tool call | `block-bad-git-ops.sh` and siblings |
| Refusal | A guard's deny decision with its reason text | What C2 changes |
| Rule ID | Upper-case name in brackets in a refusal, e.g. `[SANDBOX_CHAINED_GIT]` | Drift test key |
| Override | One-shot `CLAUDE_ALLOW_<RULE>=1` first token that lets one refused command through | `lib/override.sh` |
| Fresh shell | A Bash call whose working directory did not carry over from earlier calls (subagents) | Skill section 5 |

### Technical Terms

| Term | Definition | Context |
|------|------------|---------|
| Sandbox exclusion | Settings entry that lets a matching bare command run outside the Bash sandbox | Why SANDBOX_CHAINED_GIT exists |
| Clause | One shell command after `_clausify` splits on separators and blanks quotes | Pattern matching unit |
| EARS | Easy Approach to Requirements Syntax | Acceptance Criteria format |

### API/Interface Terms

| Term | Definition | Context |
|------|------------|---------|
| `permissionDecisionReason` | Text field of a PreToolUse deny the agent reads | Carrier of C2 |
| `_maybe_deny` / `_record_deny` | Guard functions that consume an override or record a refusal | C2 change points, C3 extraction |
