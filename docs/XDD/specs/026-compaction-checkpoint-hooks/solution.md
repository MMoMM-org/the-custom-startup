---
title: "Compaction checkpoint hooks for context-bridge"
status: draft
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
- [x] Implementation examples use actual schema column names (not pseudocode), verified against migration files — n/a: no database; examples use the actual frontmatter keys and hook input fields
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
| status | enum: `COMPLETE`, `NEEDS_DECISION`, `IN_PROGRESS`, `PENDING` | Yes | Current state |
| detail | string | No | What decision is needed or what's in progress |

### ADRStatus

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| id | string | Yes | ADR identifier (e.g., ADR-1) |
| name | string | Yes | Decision name |
| status | enum: `CONFIRMED`, `PENDING` | Yes | Confirmation state |

---

## Constraints

CON-1 **Runtime.** Python 3 standard library only, compatible down to Python 3.8 (no `tomllib`; annotations only via `typing` or `from __future__ import annotations`; `datetime.fromisoformat` does not accept a trailing `Z` before 3.11, so replace it with `+00:00` first). CI runs 3.11 only, so 3.8 compatibility is enforced by review and by the `Z` test, not by CI; macOS and Linux; the scripts run as Claude Code command hooks from `plugins/tcs-helper/hooks/hooks.json` with `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/<name>.py"` (quoting enforced by `tests/test_hooks_plugin_root_quoting.py`, #175).

CON-2 **Hook contract (Claude Code docs, 2026-11-30).** PreCompact stdout on exit 0 becomes summary instructions, capped at 10,000 characters, and is parsed as JSON if it starts with `{` and ends with `}`; exit 2 or `decision: "block"` blocks compaction, and during reactive compaction fails the user's request. PostCompact receives `compact_summary` and has no decision control. SessionStart plain stdout is injected as context, shown in full only up to 10,000 characters. Hooks of one event run in parallel with no defined order; the order of PostCompact and SessionStart(`compact`) is undocumented. Matcher `auto` covers auto and idle compaction.

CON-3 **Fail open (ADR-10 of the memory bank).** Every hook exits 0 on any input and any fault; no hook sets `onFailure`. Data protection: the checkpoint may hold conversation content, so it is written only to a path git ignores, and only the checkpoint section is kept.

CON-4 **Compatibility.** The existing `/context-bridge` checkpoint (no `writer` key) and its restore on `clear` and `compact` keep working unchanged.

## Implementation Context

**IMPORTANT**: You MUST read and analyze ALL listed context sources to understand constraints, patterns, and existing architecture.

### Required Context Sources

#### Documentation Context
```yaml
- doc: docs/XDD/specs/026-compaction-checkpoint-hooks/requirements.md
  relevance: HIGH
  why: "PRD: 9 features, 32 acceptance criteria this design traces 1:1"

- doc: plugins/tcs-helper/skills/context-bridge/SKILL.md
  relevance: HIGH
  why: "Checkpoint file format, 5-minute overwrite rule, gitignore step (Features 8, 9 modify it)"

- doc: docs/ai/memory/decisions.md
  relevance: MEDIUM
  why: "ADR-1 native hooks.json loading; ADR-10 guards exit 0 on benign input"

- url: https://code.claude.com/docs/en/hooks.md
  relevance: HIGH
  why: "PreCompact / PostCompact / SessionStart input, output, exit codes, caps, parallelism"

- url: https://code.claude.com/docs/en/plugins-reference.md
  relevance: MEDIUM
  why: "CLAUDE_PLUGIN_ROOT / CLAUDE_PLUGIN_DATA; never store state under the plugin root"

- doc: https://github.com/MMoMM-org/the-custom-startup/issues/319
  relevance: HIGH
  why: "Analysis, benefits/risks, spike results (2026-11-30)"
```

#### Code Context
```yaml
- file: plugins/tcs-helper/scripts/session_start_context_bridge.py
  relevance: HIGH
  why: "Restore hook to be extended with the writer-aware restore matrix"

- file: plugins/tcs-helper/scripts/check_learnings.py
  relevance: MEDIUM
  why: "Existing PreCompact hook; prints nothing; the new PreCompact hook sits next to it"

- file: plugins/tcs-helper/hooks/hooks.json
  relevance: HIGH
  why: "Registration of the new PreCompact command and the new PostCompact event"

- file: plugins/tcs-helper/skills/prompt-author/scripts/prompt_eval.py
  relevance: LOW
  why: "Precedent for a stdlib [tcs] reader (config_paths, read_tcs_key); not fail-open, not reused"

- file: tests/tcs-helper/test_session_start_context_bridge.py
  relevance: HIGH
  why: "Test style: subprocess + inline stdin JSON; malformed-stdin test pins exit 0"

- file: tests/test_hooks_plugin_root_quoting.py
  relevance: MEDIUM
  why: "Every hooks.json command must be quoted and runnable from a plugin path with a space; it covers new entries automatically but accepts any exit code except 126/127, so it does not prove fail-open"

- file: scripts/ci/check-docs-sync.sh
  relevance: MEDIUM
  why: "Any change under plugins/ requires the root CHANGELOG.md to change"

- file: scripts/ci/check-changelog-version-sync.sh
  relevance: MEDIUM
  why: "The first `## [x.y.z]` heading of the plugin CHANGELOG sets the release version; plugin.json is bumped by the workflow, never by hand"
```

#### External APIs (if applicable)
```yaml
- service: Claude Code hook runtime
  doc: https://code.claude.com/docs/en/hooks.md
  relevance: HIGH
  why: "The only caller of all three hooks; defines stdin JSON and stdout semantics"
```

### Implementation Boundaries

- **Must Preserve**: restore of a checkpoint without `writer` (or `writer: skill`) on `clear` and `compact`, including the `.consumed-<ts>` rename; `check_learnings.py` behaviour; exit 0 everywhere.
- **Can Modify**: `session_start_context_bridge.py` (root resolution, restore matrix, preamble per writer); `context-bridge/SKILL.md` (writer key, overwrite question, ignore pattern); `hooks.json`; docs listed in the Directory Map.
- **Must Not Touch**: the repository's `.gitignore` from any hook; `check_learnings.py`; anything under `CLAUDE_PLUGIN_ROOT` at runtime (no state there).

### External Interfaces

#### System Context Diagram

```mermaid
graph TB
    CC[Claude Code hook runtime] -->|PreCompact stdin JSON| PRE[pre_compact_checkpoint.py]
    PRE -->|stdout: summary instructions| CC
    CC -->|PostCompact stdin JSON incl. compact_summary| POST[post_compact_checkpoint.py]
    CC -->|SessionStart stdin JSON incl. source| RST[session_start_context_bridge.py]
    RST -->|stdout: restored checkpoint| CC
    PRE & POST & RST --> LIB[lib/checkpoint.py]
    LIB -->|read| TOML[(.claude/startup.toml, ~/.claude/startup.toml)]
    LIB -->|git rev-parse / check-ignore| GIT[git]
    LIB -->|read/write/rename| CKPT[(.claude/.session-checkpoint.md)]
    LIB -->|append| LOG[(CLAUDE_PLUGIN_DATA/compaction-checkpoint.jsonl)]
    SKILL[/context-bridge skill/] -->|writes writer: skill| CKPT
```

#### Interface Specifications

```yaml
# Inbound Interfaces (what calls this system)
inbound:
  - name: "PreCompact hook"
    type: Claude Code command hook (stdin JSON)
    format: JSON
    data_flow: "session_id, transcript_path, cwd, hook_event_name, trigger (manual|auto), custom_instructions (string|null), prompt_id"
  - name: "PostCompact hook"
    type: Claude Code command hook (stdin JSON)
    format: JSON
    data_flow: "same common fields + trigger, compact_summary (string)"
  - name: "SessionStart hook"
    type: Claude Code command hook (stdin JSON)
    format: JSON
    data_flow: "common fields + source (startup|resume|clear|compact|fork)"

# Outbound Interfaces (what this system calls)
outbound:
  - name: "git"
    type: subprocess, 5 s timeout each
    format: exit code + stdout
    data_flow: "rev-parse --show-toplevel (repo root), rev-parse --abbrev-ref HEAD (branch), check-ignore -q <path> (ignore check)"
    criticality: MEDIUM (any failure → skip, never block)

# Data Interfaces
data:
  - name: "TCS config"
    type: TOML files, read-only
    connection: "<git root>/.claude/startup.toml, ~/.claude/startup.toml"
    data_flow: "[tcs] compaction_checkpoint = true|false"
  - name: "Checkpoint file"
    type: Markdown with YAML-style frontmatter
    connection: "<git root>/.claude/.session-checkpoint.md (+ .consumed-<ts>.md, .expired-<ts>.md)"
    data_flow: "written by PostCompact hook or skill; read/renamed by SessionStart hook"
  - name: "Outcome log"
    type: JSON Lines, append-only
    connection: "${CLAUDE_PLUGIN_DATA}/compaction-checkpoint.jsonl"
    data_flow: "one line per save or restore decision"
```

### Cross-Component Boundaries (if applicable)

- **API Contracts**: the checkpoint frontmatter (Data Models below) is the contract between the hook writer, the skill writer and the restore hook. A missing `writer` key means `skill`; unknown keys are ignored.
- **Team Ownership**: all in tcs-helper.
- **Shared Resources**: one checkpoint path per repository, shared by both writers and by concurrent sessions in the same checkout.
- **Breaking Change Policy**: frontmatter keys are additive; the restore hook must keep restoring files from older skill versions.

### Project Commands

```bash
# Core Commands (discovered from pytest.ini and .github/workflows/tests.yml)
Test:  pytest -q -rs                                    # perf tests excluded by pytest.ini
Focus: pytest -q tests/tcs-helper/test_compaction_checkpoint_lib.py tests/tcs-helper/test_pre_compact_checkpoint.py tests/tcs-helper/test_post_compact_checkpoint.py tests/tcs-helper/test_session_start_context_bridge.py tests/test_hooks_plugin_root_quoting.py
Smoke check (local only, not in CI; does not validate SKILL.md content): claude plugin validate plugins/tcs-helper
# No build step; Python scripts run directly. No database.
```

## Solution Strategy

- **Architecture Pattern:** event hooks over a shared library. Three thin command hooks (one per event) delegate every rule to `lib/checkpoint.py`, which owns configuration, root resolution, the file format, the writer marker, atomic writes, the ignore check and outcome logging (ADR-1).
- **Integration Approach:** additive registration in `hooks.json` (a second PreCompact command, a new PostCompact event); the existing restore hook gains a writer-aware restore matrix; the `/context-bridge` skill writes `writer: skill` and treats a hook-written file as freely replaceable.
- **Justification:** the spike showed the summary reproduces a requested section exactly, so capture is text extraction, not inference. Putting all rules in one module gives each PRD rule a single owner and lets the hooks be tested as thin I/O shells, while the module is unit-tested directly.
- **Key Decisions:** ADR-1 to ADR-9 below; all confirmed 2026-11-30.

## Building Block View

### Components

```mermaid
graph LR
    PRE[pre_compact_checkpoint.py<br/>Summary Steering] --> LIB
    POST[post_compact_checkpoint.py<br/>Checkpoint Capture] --> LIB
    RST[session_start_context_bridge.py<br/>Checkpoint Restore] --> LIB
    LIB[lib/checkpoint.py<br/>Checkpoint Core]
    SKILL[context-bridge SKILL.md<br/>Deliberate Checkpoint] -.->|same file contract| LIB
```

| Component | Single responsibility | PRD features owned |
|-----------|----------------------|--------------------|
| **Checkpoint Core** (`lib/checkpoint.py`) | Rules and I/O shared by all hooks: switch, root, branch, frontmatter parse/render, precedence, ignore check, atomic write, size cap, section extraction, outcome log | F1, F3 (format, cap, extraction), F4 (precedence predicate), F5, F7 (atomic write) |
| **Summary Steering** (`pre_compact_checkpoint.py`) | Print the checkpoint instructions when the switch is on | F2, F7 (PreCompact path) |
| **Checkpoint Capture** (`post_compact_checkpoint.py`) | Orchestrate the save decision after compaction | F3 (orchestration), F4 (applies predicate), F7 (save path) |
| **Checkpoint Restore** (`session_start_context_bridge.py`) | Decide restore / skip / expire per source and writer; inject and rename | F6, F7 (restore path) |
| **Deliberate Checkpoint** (`context-bridge/SKILL.md`) | User-run checkpoint: marks `writer: skill`, replaces hook files without asking, broad ignore rule | F8, F9 |

Responsibility matrix (one owner per feature; F7 is cross-cutting and owned per path): F1 Core · F2 Steering · F3 Capture (using Core) · F4 Core predicate, applied by Capture · F5 Core · F6 Restore · F7 PreCompact path Steering, save path Capture, restore path Restore, atomic write Core · F8 Skill · F9 Skill.

### Directory Map

**Component**: tcs-helper
```
plugins/tcs-helper/
├── hooks/hooks.json                         # MODIFY: 2nd PreCompact command; new PostCompact event (matcher "")
├── scripts/
│   ├── lib/checkpoint.py                    # NEW: Checkpoint Core
│   ├── pre_compact_checkpoint.py            # NEW: Summary Steering
│   ├── post_compact_checkpoint.py           # NEW: Checkpoint Capture
│   └── session_start_context_bridge.py      # MODIFY: git-root lookup, restore matrix, per-writer preamble, outcome log
├── skills/context-bridge/SKILL.md           # MODIFY: writer: skill; UTC created; 5-min question only for skill files; ignore pattern .claude/.session-checkpoint*
├── README.md                                # MODIFY: hook table rows (PreCompact, PostCompact), opt-in key
└── CHANGELOG.md                             # MODIFY: new `## [4.7.0] - <date>` heading, ### Added (sets the release version)
tests/tcs-helper/
├── test_compaction_checkpoint_lib.py        # NEW: Core unit tests
├── test_pre_compact_checkpoint.py           # NEW: Steering subprocess tests
├── test_post_compact_checkpoint.py          # NEW: Capture subprocess tests
├── test_session_start_context_bridge.py     # MODIFY: restore matrix tests
└── test_compaction_checkpoint_registration.py  # NEW: no tcs-helper hook sets onFailure; new hooks exit 0 on `{}` and on a broken lib
docs/reference/plugins.md                    # MODIFY: tcs-helper hook table (add missing context_bridge row + new rows)
CHANGELOG.md                                 # MODIFY: root changelog entry under [Unreleased] (required by scripts/ci/check-docs-sync.sh)
```

### Interface Specifications

#### Interface Documentation References

```yaml
- name: "Claude Code hooks"
  doc: https://code.claude.com/docs/en/hooks.md
  relevance: HIGH
  sections: [precompact, postcompact, sessionstart, exit-code-output, common-fields]
  why: "Only external contract of this feature"
```

#### Data Storage Changes

No database. File-level changes:

- **Checkpoint file** `<root>/.claude/.session-checkpoint.md` gains frontmatter keys (see Application Data Models). Path unchanged.
- **Renamed files:** `.session-checkpoint.consumed-<YYYYmmdd-HHMMSS>.md` (unchanged), new `.session-checkpoint.expired-<YYYYmmdd-HHMMSS>.md`.
- **Temp file during write:** `<root>/.claude/.session-checkpoint.tmp-<pid>`; removed on any failure.
- **Outcome log:** `${CLAUDE_PLUGIN_DATA}/compaction-checkpoint.jsonl` (new, append-only).

#### Internal API Changes

`lib/checkpoint.py` public functions (all exception-safe: they return a sentinel instead of raising). Return types below are descriptive; in code use `typing.Optional`/plain types or `from __future__ import annotations` (CON-1):

| Function | Returns | Behaviour |
|----------|---------|-----------|
| `repo_root(cwd) -> str \| None` | git top-level for `cwd`; `cwd` if git fails but `cwd` exists; `None` if neither | `git -C <cwd> rev-parse --show-toplevel`, 5 s timeout (ADR-4) |
| `in_git_repo(cwd) -> bool` | True only if `rev-parse` succeeded | used by Capture (F5 AC3) |
| `enabled(root) -> bool` | the switch | ADR-2 precedence; any fault → False |
| `checkpoint_path(root) -> str` | `<root>/.claude/.session-checkpoint.md` | |
| `current_branch(root) -> str \| None` | branch name; `None` on detached HEAD or git error | `git -C <root> rev-parse --abbrev-ref HEAD`, 5 s timeout |
| `is_ignored(root, path) -> bool` | True only if `git check-ignore -q` exits 0 | 5 s timeout; error → False (ADR-7) |
| `read_checkpoint(path) -> Checkpoint \| None` | parsed frontmatter + body; `None` if missing/unreadable | a file without `---` frontmatter yields empty meta and the whole file as body (existing tests write such files) |
| `writer_of(cp) -> "hook" \| "skill"` | `"hook"` only for `writer: hook`; anything else `"skill"` | PRD F4 AC2 |
| `age_seconds(cp, now) -> float \| None` | from `created`; `None` if missing/unparseable | accepts `Z` and `+00:00` on Python 3.8+ (replace `Z` before `fromisoformat`) |
| `extract_section(summary) -> str \| None` | text from the last `## Session checkpoint` heading to the end, minus a trailing `</summary>` tag and anything after it | |
| `render(meta, body) -> str` | frontmatter + body, body capped (ADR-6) | sets `created` (now, UTC, `Z`) and `truncated`; `meta` carries `writer`, `trigger`, `branch`, `section_found`. The cap applies to the extracted section or summary text only, not to the heading or notes |
| `write_atomic(root, text) -> bool` | temp file + `os.replace`; temp removed on failure | ADR-5 |
| `rename_aside(path, kind) -> None` | rename to `.consumed-<ts>` or `.expired-<ts>` | errors swallowed |
| `log_outcome(event: dict, note=None) -> None` | appends one JSON line with `ts` (allow-listed keys only); the file write is skipped if `CLAUDE_PLUGIN_DATA` is unset or not writable; exactly one stderr line is always written, carrying `note` when given | ADR-8 |
| `INSTRUCTIONS: str` | the PreCompact text | ADR-9 |

#### Application Data Models

```pseudocode
ENTITY: Checkpoint frontmatter (MODIFIED)
  FIELDS:
    created: ISO-8601 UTC timestamp           # existing; skill writes it today
    branch: string                            # existing
    recommendation: clear|compact             # existing, skill only
    recommendation_reason: string             # existing, skill only
    writer: hook|skill                        # NEW; absent => skill
    trigger: manual|auto                      # NEW, hook only
    section_found: true|false                 # NEW, hook only (false = full-summary fallback)
    truncated: true|false                     # NEW, hook only
  BODY (hook):
    "# Session Checkpoint (automatic)" heading,
    then the extracted "## Session checkpoint" section,
    or on fallback a note line "_Checkpoint section missing; full compaction summary follows._" and the summary,
    then, if truncated, "_Truncated to fit the restore limit._"

ENTITY: Outcome event (NEW, one JSON line)
  FIELDS:
    ts: ISO-8601 UTC
    event: save|restore
    repo: absolute repo root
    outcome: save → written | written-fallback | skipped-off | skipped-no-repo | skipped-not-ignored
                    | skipped-skill-precedence | skipped-empty | failed
             restore → restored | expired | skipped-after-compaction | skipped-source
    trigger: manual|auto            (save)
    source: startup|clear|compact|resume|fork   (restore)
    writer: hook|skill              (restore)
    age_seconds: number|null        (restore)
    truncated: bool                 (save, written and written-fallback)
```

The `skipped-no-repo` and `skipped-empty` save outcomes and the `skipped-source` restore outcome record PRD F5 AC3, the empty-summary edge case, and resume/fork; the PRD tracking table lists them too.

Restoring is not gated by the switch: a hook checkpoint that exists is handled by the matrix below even after a repository opts out, so it is restored at most once more or expires.

#### Integration Points

```yaml
# Inter-Component Communication
- from: post_compact_checkpoint.py
  to: lib/checkpoint.py
  protocol: Python import (sys.path insert of scripts/, as check_learnings.py does)
  data_flow: "root, switch, precedence, ignore check, render, atomic write, log"
- from: session_start_context_bridge.py
  to: lib/checkpoint.py
  protocol: Python import
  data_flow: "root, read, writer, age, rename, log"
- from: context-bridge skill
  to: checkpoint file
  protocol: file contract (frontmatter)
  data_flow: "writer: skill; reads writer before its 5-minute question"

# External System Integration
- Claude Code hook runtime: stdin JSON in, stdout text out, exit code always 0
- git: subprocess, read-only
```

### Implementation Examples

#### Example: Restore decision matrix (Checkpoint Restore)

**Why this example**: the PRD's precedence and restore rules meet here, and the undocumented PostCompact/SessionStart order must not change the outcome.

```python
# session_start_context_bridge.py — decision only; I/O and logging around it
def decide(source, cp, now):
    if cp is None:
        return 'none'                                # no output, not logged
    writer = writer_of(cp)
    if source in ('resume', 'fork'):
        return 'skipped-source'
    if writer == 'skill':
        return 'restored' if source in ('clear', 'compact') else 'skipped-source'
    # writer == 'hook'
    if source == 'compact':
        return 'skipped-after-compaction'          # summary already holds it
    if source in ('clear', 'startup'):
        age = age_seconds(cp, now)
        if age is None or age > 3 * 24 * 3600:
            return 'expired'                         # rename to .expired-<ts>
        return 'restored'                            # inject, rename to .consumed-<ts>
    return 'skipped-source'
```

**Traced walkthrough** (now = 2026-12-02T10:00Z):

| # | source | file | decide() | effect |
|---|--------|------|----------|--------|
| 1 | compact | `writer: hook`, created 2026-12-02T09:00Z | skipped-after-compaction | file stays for a later clear/startup |
| 2 | clear | same file | age 3,600 s ≤ 259,200 → restored | injected, renamed `.consumed-…` |
| 3 | startup | `writer: hook`, created 2026-11-28T09:00Z | age 349,200 s > 259,200 → expired | not injected, renamed `.expired-…` |
| 4 | compact | no `writer` key (old skill file) | writer skill → restored | today's behaviour |
| 5 | startup | no `writer` key | skipped-source | today's behaviour (skill files restore on clear/compact only) |
| 6 | clear | `writer: hook`, `created` missing | age None → expired | not injected |
| 7 | resume | any | skipped-source | nothing |

**Order independence**: in a compaction where a skill file exists, Capture skips (precedence) if it runs before Restore; Restore injects the skill file once and renames it. If Restore runs first and renames, Capture then finds no file and writes a hook file, which Restore of this compaction never sees and row 1 would skip anyway. Either order: the skill file is restored once and no hook file is restored after the compaction. Only the leftover differs: with Restore first, a hook file remains for a later `/clear` or startup; with Capture first, none does.

An unknown or missing `source` returns before any git or file I/O, so malformed input never touches the repository's checkpoint.

#### Example: Save decision (Checkpoint Capture)

```python
# post_compact_checkpoint.py — order of checks, first match wins
root = repo_root(cwd)                    # one git rev-parse
if not enabled(root):                    -> log skipped-off; exit 0
if not in_git_repo(cwd):                 -> log skipped-no-repo; exit 0
path = checkpoint_path(root)
if not is_ignored(root, path):           -> log skipped-not-ignored, note naming path + `.claude/.session-checkpoint*`; exit 0
existing = read_checkpoint(path)
if existing and writer_of(existing) == 'skill':
                                         -> log skipped-skill-precedence; exit 0
summary = data.get('compact_summary') or ''
if not summary.strip():                  -> log skipped-empty; exit 0
section = extract_section(summary)
text = render({'writer': 'hook', 'trigger': trigger, 'branch': current_branch(root),
               'section_found': section is not None},
              section or summary)
# re-check precedence immediately before the replace (ADR-5)
existing = read_checkpoint(path)
if existing and writer_of(existing) == 'skill': -> log skipped-skill-precedence; exit 0
ok = write_atomic(root, text)            -> log written | written-fallback | failed
exit 0
```

`enabled()` is checked right after root resolution, so repositories that did not opt in pay one `git rev-parse` and the config reads, and nothing more.

Two guards the pseudo-code leaves implicit: if `render` returns an empty string, nothing is written and the outcome is `failed` (a good checkpoint is never replaced by an empty file); a `trigger` other than `manual` or `auto` is stored as empty and logged as `null`, and the restore preamble then shows `trigger: unknown`.

#### Test Examples as Interface Documentation

```python
def test_post_compact_never_overwrites_unconsumed_skill_checkpoint(tmp_repo):
    write(tmp_repo / '.claude/.session-checkpoint.md',
          '---\ncreated: 2026-01-01T00:00:00Z\nbranch: x\n---\n# Session Checkpoint\n')
    enable(tmp_repo)                      # [tcs] compaction_checkpoint = true
    r = run_hook('post_compact_checkpoint.py',
                 {'cwd': str(tmp_repo), 'trigger': 'auto',
                  'compact_summary': '...\n## Session checkpoint\n- Branch: y\n</summary>'})
    assert r.returncode == 0
    assert 'writer: hook' not in read(tmp_repo / '.claude/.session-checkpoint.md')

def test_pre_compact_prints_nothing_when_switch_off(tmp_repo):
    r = run_hook('pre_compact_checkpoint.py', {'cwd': str(tmp_repo), 'trigger': 'manual'})
    assert r.returncode == 0 and r.stdout == ''
```

## Runtime View

### Primary Flow

#### Primary Flow: Idle compaction, then `/clear`

1. Claude Code starts an idle compaction (`trigger: auto`) and runs both PreCompact hooks in parallel.
2. Summary Steering finds the switch on and prints `INSTRUCTIONS`; `check_learnings.py` backs up the queue (no stdout).
3. Claude writes the summary, ending with `## Session checkpoint`.
4. Claude Code runs PostCompact (Capture) and SessionStart(`compact`) (Restore), order unknown.
5. Capture: switch on, in repo, path ignored, no skill file → extract section → write hook checkpoint → log `written`.
6. Restore(`compact`): hook file → `skipped-after-compaction` (or no file yet) → nothing injected.
7. The user returns and runs `/clear`. Restore(`clear`): hook file, 1 h old → inject with the automatic preamble → rename `.consumed-…` → log `restored`.

```mermaid
sequenceDiagram
    participant CC as Claude Code
    participant PRE as Summary Steering
    participant POST as Checkpoint Capture
    participant RST as Checkpoint Restore
    participant F as .session-checkpoint.md
    CC->>PRE: PreCompact {trigger: auto}
    PRE-->>CC: stdout INSTRUCTIONS
    CC->>CC: summarize (ends with "## Session checkpoint")
    par order undocumented
        CC->>POST: PostCompact {compact_summary}
        POST->>F: atomic write (writer: hook)
    and
        CC->>RST: SessionStart {source: compact}
        RST-->>CC: (nothing for writer: hook)
    end
    Note over CC: later, user runs /clear
    CC->>RST: SessionStart {source: clear}
    RST->>F: read, age ≤ 3 days
    RST-->>CC: stdout preamble + checkpoint
    RST->>F: rename .consumed-<ts>
```

Restore preamble for a hook file (factual wording, per the docs' advice): `**Restored from an automatic compaction checkpoint** (written <created>, trigger: <trigger>). It records where the previous session stood; use it when the user's next prompt needs it.` The skill preamble stays as today.

### Error Handling

| Error type | Where | Handling |
|-----------|-------|----------|
| Malformed / empty stdin | all hooks | treat as `{}` → switch lookup with `cwd = os.getcwd()`; no output; exit 0 |
| Config unreadable / bad value | Core `enabled()` | False (off); exit 0 |
| git missing, timeout, not a repo | Core | Capture: skipped-no-repo / skipped-not-ignored; Restore: falls back to `cwd`; never raises |
| Disk full / permission / rename failure during write | Core `write_atomic` | temp file removed, previous checkpoint untouched, log `failed` |
| Unparseable `created` | Restore | expired (not injected) |
| Unexpected exception, including an import error in `lib/checkpoint.py` | each hook | the `sys.path` insert and `from lib.checkpoint import …` sit **inside** the outer `try/except Exception` (unlike `check_learnings.py`, whose module-level import would exit 1), then `sys.exit(0)`; PreCompact prints nothing unless the instructions were fully determined (print happens last) |
| Log write failure | Core `log_outcome` | ignored |

No hook ever exits non-zero, returns JSON, or sets `onFailure`.

### Complex Logic (if applicable)

```
ALGORITHM: Switch precedence (ADR-2)
INPUT: root
1. repo_file = root/.claude/startup.toml ; home_file = ~/.claude/startup.toml
2. For file in (repo_file, home_file):
     if file missing: continue
     value = read [tcs].compaction_checkpoint
       - read/decoding error              → return False
       - key absent                       → continue
       - value is bare `true` / `false`   → return that value
       - any other value                  → return False
3. return False
```

The reader scans lines, tracks the current `[section]`, ignores comments and whitespace, and accepts only the bare TOML booleans; it never raises.

## Deployment View

### Single Application Deployment
- **Environment:** ships inside the tcs-helper plugin; Claude Code loads `hooks/hooks.json` natively when the plugin is enabled. No install step.
- **Configuration:** opt-in key `[tcs] compaction_checkpoint = true` in `.claude/startup.toml` (or `~/.claude/startup.toml`). Off by default, so the release changes nothing until a repository opts in (beyond the restore hook's root resolution and its writer-aware matrix, which behave as today for skill files).
- **Dependencies:** Python 3.8+, git on PATH (optional; absent → no checkpoint).
- **Performance:** PreCompact and PostCompact off-path: one `git rev-parse` plus one or two small file reads. PostCompact on-path: up to four git calls in total, each with a 5 s timeout. SessionStart: one `git rev-parse` whenever `source` is known.

### Multi-Component Coordination (if applicable)
- Release via merge to main and the auto-bump workflow; no ordering with other plugins.
- Rollback: switch off per repository; leftover hook files are restored at most once more and expire after 3 days.

## Cross-Cutting Concepts

### Pattern Documentation
```yaml
# Existing patterns used in this feature
- pattern: fail-open hook (outer try/except, sys.exit(0)) — check_learnings.py, session_start_context_bridge.py
  relevance: HIGH
  why: "CON-3"
- pattern: scripts/ on sys.path, import from lib/ — check_learnings.py
  relevance: MEDIUM
  why: "How the hooks reach lib/checkpoint.py"
- pattern: subprocess hook tests with inline stdin JSON — tests/tcs-helper/test_session_start_context_bridge.py
  relevance: HIGH
  why: "Test style for the three hooks"

# New patterns created for this feature
- pattern: writer marker in a shared state file
  relevance: MEDIUM
  why: "Lets two writers and one reader agree without ordering guarantees"
```

### User Interface & UX (if applicable)
Not applicable: no UI. The only user-facing text is the PreCompact instructions, the restore preamble, and the one-line stderr note for an unignored path.

### System-Wide Patterns
- **Security:** checkpoint written only where `git check-ignore` confirms; only the checkpoint section is kept (full summary only on fallback); no network; the outcome log holds no conversation text (repo path, outcome, timestamps only).
- **Error Handling:** see Runtime View; every path ends in exit 0.
- **Performance:** bounded subprocess timeouts; no transcript reads.
- **Logging/Auditing:** `compaction-checkpoint.jsonl` plus one stderr line per decision.

### Multi-Component Patterns (if applicable)
- **Communication Patterns:** shared file with a writer marker; no IPC.
- **Data Consistency:** `os.replace` makes each write all-or-nothing; last writer wins between concurrent sessions; precedence re-checked immediately before the replace.

## Architecture Decisions

- [x] ADR-1 Code structure: shared library `scripts/lib/checkpoint.py` plus thin hooks `pre_compact_checkpoint.py`, `post_compact_checkpoint.py`, and the modified `session_start_context_bridge.py`.
  - Rationale: one owner per rule; hooks stay small I/O shells; Core is unit-testable without subprocesses.
  - Trade-offs: three scripts plus a module instead of one dispatcher.
  - User confirmed: 2026-11-30

- [x] ADR-2 Opt-in switch: `[tcs] compaction_checkpoint = true|false`; the repository file's key, when present, overrides the global one; new fail-open bool reader in Core (any read or parse fault, or a non-boolean value = off).
  - Rationale: TCS configuration already lives in `startup.toml`; the existing string reader in `prompt_eval.py` raises on bad input and reads strings only.
  - Trade-offs: a second minimal TOML reader in the plugin (bools only).
  - User confirmed: 2026-11-30

- [x] ADR-3 File format: same path; frontmatter gains `writer`, `trigger`, `section_found`, `truncated`; a missing `writer` means `skill`.
  - Rationale: backward compatible with existing skill files; the writer marker makes precedence and restore rules order-independent.
  - Trade-offs: the skill must start writing `writer: skill` (Feature 8 touches it anyway).
  - User confirmed: 2026-11-30

- [x] ADR-4 Root resolution: all hooks and the skill use the git top-level of the hook's `cwd`, falling back to `cwd`.
  - Rationale: the skill already writes at the git root while the restore hook read from `cwd`; a session started in a subdirectory missed the checkpoint.
  - Trade-offs: restore behaviour changes for sessions whose `cwd` is a subdirectory (they now find the checkpoint); one extra git call in the restore hook.
  - User confirmed: 2026-11-30

- [x] ADR-5 Atomic write: temp file in `.claude/` plus `os.replace`; precedence re-checked immediately before the replace. The re-check is owned by Checkpoint Capture (`read_checkpoint` + `writer_of` right before calling `write_atomic`); `write_atomic` itself has no precedence logic.
  - Rationale: PRD F7 AC2 (no partial file) and concurrent sessions (one complete checkpoint).
  - Trade-offs: a narrow race remains between the re-check and the replace; a skill write landing in that window can be replaced (accepted; requires the user to run the skill during the compaction's few milliseconds).
  - User confirmed: 2026-11-30

- [x] ADR-6 Size cap: the stored body is capped at 9,000 characters, with a truncation note and `truncated: true`.
  - Rationale: the restore preamble plus frontmatter plus body must stay under the 10,000-character SessionStart limit so Claude sees it in full.
  - Trade-offs: a very long fallback summary loses its tail.
  - User confirmed: 2026-11-30

- [x] ADR-7 Ignore check: `git check-ignore -q <path>` with a 5 s timeout; not a repository or any git error = skip writing.
  - Rationale: honours all ignore sources (`.gitignore` at any level, `.git/info/exclude`, global excludes) without parsing them.
  - Trade-offs: requires git on PATH; no checkpoint outside git repositories.
  - User confirmed: 2026-11-30

- [x] ADR-8 Outcome log: one JSON line per save or restore decision in `${CLAUDE_PLUGIN_DATA}/compaction-checkpoint.jsonl`, plus one stderr line; the file write is skipped if the variable is unset, the stderr line is always written.
  - Rationale: durable, outside git, across repositories, no ignore rule needed; it can record the "not ignored" outcome safely.
  - Trade-offs: log lives in plugin data, not per repository; it grows unbounded (one short line per compaction).
  - User confirmed: 2026-11-30

- [x] ADR-9 Instructions and expiry: PreCompact prints plain text (never starting with `{`), worded as additional to any user `/compact` instructions; restore expiry uses frontmatter `created` (unparseable = expired); expired files are renamed `.session-checkpoint.expired-<ts>.md`.
  - Rationale: stdout starting with `{` would be parsed as JSON; `created` is already written by the skill; renaming keeps expired content inspectable without offering it again.
  - Trade-offs: how Claude Code combines user instructions with hook stdout is undocumented (verified in implementation, see Gotchas).
  - User confirmed: 2026-11-30

## Quality Requirements

- **Performance:** with the switch off, PreCompact and PostCompact make exactly one git call (`rev-parse`) and no writes. With it on, PostCompact makes at most 4 git calls, each bounded by a 5 s timeout. (Not a gated perf test; see the repository's perf-test policy.)
- **Usability:** a skipped save for an unignored path leaves exactly one stderr line naming the path and the fix (add `.claude/.session-checkpoint*` to `.gitignore`).
- **Security:** 0 hook writes to paths not confirmed ignored by git; 0 writes under `CLAUDE_PLUGIN_ROOT`; outcome log free of summary text.
- **Reliability:** 100% exit 0 across the malformed-input, missing-git, unreadable-config and disk-error tests; no partial checkpoint after an injected write failure.

## Acceptance Criteria

**F1 Opt-in [PRD/AC-1.1–1.4]**
- [ ] WHERE no `[tcs] compaction_checkpoint = true` is in effect, THE SYSTEM SHALL print nothing from PreCompact and write no checkpoint from PostCompact (AC-1.1)
- [ ] WHEN the global file sets the key `true` and the repository file has no such key, THE SYSTEM SHALL treat the switch as on (AC-1.2)
- [ ] WHEN the global file sets `true` and the repository file sets `false`, THE SYSTEM SHALL treat the switch as off (AC-1.3)
- [ ] IF a config file cannot be read or holds a non-boolean value for the key, THEN THE SYSTEM SHALL treat the switch as off and exit 0 (AC-1.4)

**F2 Summary steering [PRD/AC-2.1–2.4]**
- [ ] WHEN PreCompact fires with `trigger: manual` and the switch on, THE SYSTEM SHALL print the instructions asking for a final `## Session checkpoint` section with the six items (AC-2.1)
- [ ] WHEN PreCompact fires with `trigger: auto` and the switch on, THE SYSTEM SHALL print the same instructions (AC-2.2)
- [ ] WHEN `custom_instructions` is non-null, THE SYSTEM SHALL keep the user's instructions in effect: by wording its own as additional, or, if T3.3 shows hook stdout replaces the user's text, by echoing `custom_instructions` ahead of its own (AC-2.3)
- [ ] THE SYSTEM SHALL instruct that an item without content is stated explicitly as empty (AC-2.4)

**F3 Capture [PRD/AC-3.1–3.5]**
- [ ] WHEN PostCompact fires and the summary contains `## Session checkpoint`, THE SYSTEM SHALL write the extracted section with `created`, `branch`, `writer: hook`, `trigger`, `section_found: true` (AC-3.1)
- [ ] IF the section is missing, THEN THE SYSTEM SHALL write the full summary with `section_found: false` and the missing-section note (AC-3.2)
- [ ] IF the extracted section (or fallback summary) exceeds 9,000 characters, THEN THE SYSTEM SHALL cut it to 9,000, append the truncation note and set `truncated: true` (AC-3.3)
- [ ] WHEN a hook-written checkpoint already exists, THE SYSTEM SHALL replace it with the new one (AC-3.4)
- [ ] WHEN the section is found, THE SYSTEM SHALL write no summary text outside it (AC-3.5)

**F4 Precedence [PRD/AC-4.1–4.3]**
- [ ] IF the existing checkpoint has `writer: skill`, THEN THE SYSTEM SHALL leave it unchanged regardless of `created` and log `skipped-skill-precedence` (AC-4.1)
- [ ] IF the existing checkpoint has no `writer` key, THEN THE SYSTEM SHALL treat it as `writer: skill` (AC-4.2)
- [ ] WHEN no checkpoint file exists because the skill file was renamed `.consumed-…`, THE SYSTEM SHALL write the hook checkpoint (AC-4.3)

**F5 Ignore check [PRD/AC-5.1–5.3]**
- [ ] WHEN `git check-ignore -q` confirms the checkpoint path, THE SYSTEM SHALL write it (AC-5.1)
- [ ] IF the path is not ignored, THEN THE SYSTEM SHALL not write, log `skipped-not-ignored` with exactly one stderr line naming the path and the ignore pattern to add, and not modify any ignore file (AC-5.2)
- [ ] IF `cwd` is not inside a git repository, THEN THE SYSTEM SHALL not write and log `skipped-no-repo` (AC-5.3)

**F6 Restore [PRD/AC-6.1–6.6]**
- [ ] WHEN SessionStart fires with `source: clear` and a hook checkpoint at most 259,200 s old exists, THE SYSTEM SHALL print the automatic preamble and the file, then rename it `.consumed-<ts>` (AC-6.1)
- [ ] WHEN SessionStart fires with `source: startup` and such a checkpoint exists, THE SYSTEM SHALL do the same (AC-6.2)
- [ ] WHEN SessionStart fires with `source: compact` and a hook checkpoint exists, THE SYSTEM SHALL print nothing for it and leave the file in place (AC-6.3)
- [ ] IF a hook checkpoint is older than 259,200 s or its `created` is unparseable, THEN on `clear` or `startup` THE SYSTEM SHALL print nothing and rename it `.expired-<ts>` (AC-6.4)
- [ ] WHEN SessionStart fires with `source: resume` or `fork`, THE SYSTEM SHALL restore nothing (AC-6.5)
- [ ] WHEN SessionStart fires with `source: clear` or `compact` and a skill checkpoint exists, THE SYSTEM SHALL restore it with today's preamble and rename it `.consumed-<ts>`; on `startup` it SHALL leave it untouched (AC-6.6)

**F7 Fail open [PRD/AC-7.1–7.4]**
- [ ] IF PreCompact input is malformed or config/git fails, THEN THE SYSTEM SHALL exit 0 with empty stderr and with no stdout unless the instructions were fully determined (AC-7.1)
- [ ] IF a write fails at any point, THEN THE SYSTEM SHALL remove the temp file, leave any previous checkpoint byte-identical, exit 0 and log `failed` (AC-7.2)
- [ ] IF any restore step fails, THEN THE SYSTEM SHALL exit 0 (AC-7.3)
- [ ] THE SYSTEM SHALL never exit with code 2, never print a JSON `decision`, and never set `onFailure` in `hooks.json` (AC-7.4)

**F8 Skill replaces hook files [PRD/AC-8.1–8.2]**
- [ ] WHEN `/context-bridge` finds an existing checkpoint with `writer: hook`, THE SYSTEM SHALL overwrite it without the 5-minute question and write `writer: skill` (AC-8.1)
- [ ] WHEN it finds a checkpoint with `writer: skill` or no writer younger than 5 minutes, THE SYSTEM SHALL ask before overwriting, as today (AC-8.2)

**F9 Broad ignore rule [PRD/AC-9.1]**
- [ ] WHEN `/context-bridge` adds an ignore rule, THE SYSTEM SHALL add `.claude/.session-checkpoint*` so consumed and expired files are covered (AC-9.1)

## Risks and Technical Debt

### Known Technical Issues
- `docs/reference/plugins.md` already lacks the `session_start_context_bridge.py` row; fixed alongside the new rows.
- The skill's current ignore pattern `.claude/.session-checkpoint.md` does not cover `.consumed-*` files (Feature 9 fixes it for new installs; existing repositories keep their narrower line).
- The local Claude docs cache `docs/ai/external/claude/hooks.md` lacks PreCompact/PostCompact; not refreshed by this spec.

### Technical Debt
- Two minimal `[tcs]` readers in tcs-helper (`prompt_eval.py` strings, `checkpoint.py` bools). Consolidating them is out of scope; note in the module docstring.

### Implementation Gotchas
- **How Claude Code combines user `/compact` instructions with PreCompact stdout is undocumented.** Verify once during implementation with a manual `/compact <text>` and the switch on; if the hook stdout replaces the user's text, include `custom_instructions` in the printed text (AC-2.3 holds either way).
- **Spike harness inside the MiYo container:** a child `claude -p` can only persist transcripts under this repository's project directory: run it from the repository root and delete its transcript afterwards (harness in the #319 spike comment; the memory entry lands in `docs/ai/memory/tools.md` with PR #327). On macOS a scratch `HOME` cannot see the keychain login (`tools.md`, `claude -p` entries).
- **Python 3.8–3.10:** `datetime.fromisoformat('…Z')` raises; replace `Z` with `+00:00` first, or every hook checkpoint reads as expired. CI (3.11) does not catch it; the `Z` test must exercise the same code path.
- **macOS temp paths:** `git rev-parse --show-toplevel` returns `/private/var/…` for a `/var/…` temp dir; tests compare roots with `os.path.realpath` on both sides.
- **`compact_summary` wraps content in `<analysis>`/`<summary>` tags** (spike); extraction must take the *last* `## Session checkpoint` heading and drop a trailing `</summary>`.
- **SessionStart(`compact`) and PostCompact run in an undocumented order**; never rely on one having run before the other (walkthrough above). Observed on 2.1.332 (T3.3): SessionStart(`compact`) runs first. PreCompact stdout is added to the user's `/compact` instructions, not substituted (AC-2.3 holds without echoing `custom_instructions`).
- **`CLAUDE_PLUGIN_DATA` is unset in Bash-tool subprocesses and tests;** tests set it to a temp dir explicitly. No tcs-helper Python reads it yet; `checkpoint.py` is the first.
- **Release:** the tcs-helper CHANGELOG heading `## [4.7.0] - <date>` requests the minor bump (any other heading gets a patch bump); the root CHANGELOG needs an `[Unreleased]` entry or CI's docs-sync check fails.
- **Bats/locale gotchas from the memory bank do not apply** (pytest only), but every git subprocess in tests must use `git -C <tmp>` with `GIT_CONFIG_GLOBAL=/dev/null` to avoid touching the parent repository.

## Glossary

### Domain Terms

| Term | Definition | Context |
|------|------------|---------|
| Checkpoint | Short record of where a session stood: branch, spec, todos, decisions, files, next step | `.claude/.session-checkpoint.md` |
| Skill checkpoint | Checkpoint written by the user running `/context-bridge` | `writer: skill` or no writer |
| Hook checkpoint (automatic) | Checkpoint saved after a compaction | `writer: hook` |
| Consumed | A checkpoint already restored once, renamed `.consumed-<ts>` | never restored again |
| Expired | A hook checkpoint older than 3 days, renamed `.expired-<ts>` | never restored |

### Technical Terms

| Term | Definition | Context |
|------|------------|---------|
| Compaction | Claude Code replacing the conversation with a model-written summary | manual `/compact`, auto, idle |
| Idle compaction | Compaction after about an hour idle at ≥200k tokens (`idleCompaction`, default on) | fires PreCompact/PostCompact with `auto` |
| Fail open | On any fault, let the host action proceed and do nothing | all three hooks |

### API/Interface Terms

| Term | Definition | Context |
|------|------------|---------|
| `compact_summary` | PostCompact input field with the finished summary | Capture input |
| `custom_instructions` | PreCompact input: the text after `/compact`, or null | Steering input |
| `source` | SessionStart input: startup, resume, clear, compact, fork | Restore matrix |
| `CLAUDE_PLUGIN_DATA` | Per-plugin persistent data directory exported to hooks | outcome log location |
