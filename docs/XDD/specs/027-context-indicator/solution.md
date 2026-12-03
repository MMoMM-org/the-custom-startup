---
title: "Context indicator that survives AskUserQuestion and the 400K auto-compact default"
status: approved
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
- [x] Implementation examples use actual schema column names (not pseudocode), verified against migration files
- [x] Complex queries include traced walkthroughs with example data showing how the logic evaluates

---

## Constraints

CON-1 Python code is stdlib-only and runs on Python 3.8+ (`from __future__ import annotations`, no `str | None`, no `datetime.fromisoformat` on `Z` strings), like `plugins/tcs-helper/scripts/lib/checkpoint.py`.
CON-2 Statusline scripts stay bash 3.2 compatible: no `declare -A`, no PCRE classes in `[[ =~ ]]`, `${#var}` instead of bounded regex (see `docs/ai/memory/active.md`).
CON-3 Hooks fail open (ADR-10 in `docs/ai/memory/decisions.md`): exit 0 on any fault, never print a `deny`/`block` decision; jq-free Python, exceptions swallowed.
CON-4 Main-session context is precious (`docs/ai/memory/declined.md` 2026-09-05): context injected by TCS is at most one sentence and only when switched on.
CON-5 `CLAUDE_PLUGIN_ROOT`/`CLAUDE_PLUGIN_DATA` reach only harness-spawned plugin code (hooks, skill `!` commands), not statusline scripts or Bash-tool subprocesses (`docs/ai/memory/active.md`).
CON-6 The session transcript JSONL format is undocumented and may lag the live conversation by one response (Claude Code hooks docs). The `--autocompact` launch flag is not observable.
CON-7 tcs-workflow and tcs-helper are separately installable plugins; tcs-workflow must keep working without tcs-helper.

## Implementation Context

### Required Context Sources

#### Documentation Context
```yaml
- doc: docs/XDD/specs/027-context-indicator/requirements.md
  relevance: HIGH
  why: "PRD v1.0: 5 features, 27 acceptance criteria traced below"

- doc: docs/XDD/specs/026-compaction-checkpoint-hooks/solution.md
  relevance: HIGH
  why: "Shared lib, fail-open hook pattern, outcome log, [tcs] switch reader this spec generalises"

- doc: docs/ai/memory/decisions.md
  relevance: MEDIUM
  why: "ADR-1 plugin hooks.json, ADR-4 additionalContext precedent, ADR-10 fail-open hooks"

- doc: docs/ai/memory/declined.md
  relevance: MEDIUM
  why: "2026-09-05: do not fill main/agent context needlessly — bounds the nudge"

- doc: docs/guides/statusline.md
  relevance: MEDIUM
  why: "User docs for the statusline variants and thresholds; must be updated"

- url: https://code.claude.com/docs/en/model-config.md#set-the-auto-compact-window
  relevance: HIGH
  why: "Window precedence, auto=400K on native 1M models, compaction at ~367K / ~967K"

- url: https://code.claude.com/docs/en/settings-reference.md#modelsettings
  relevance: HIGH
  why: "modelSettings key matching (alias, date suffix, [1m], provider IDs)"

- url: https://code.claude.com/docs/en/statusline.md#context-window-fields
  relevance: HIGH
  why: "Payload fields; used_percentage is input-only against the full window; current_usage null/zero after /compact"

- url: https://code.claude.com/docs/en/hooks.md
  relevance: HIGH
  why: "transcript_path, agent_id, additionalContext on UserPromptSubmit and PostToolBatch"

- url: https://code.claude.com/docs/en/skills.md#available-string-substitutions
  relevance: HIGH
  why: "${CLAUDE_SESSION_ID} and ${CLAUDE_PLUGIN_ROOT} in plugin-skill `!` commands and allowed-tools rules"
```

#### Code Context
```yaml
- file: plugins/tcs-helper/scripts/lib/checkpoint.py
  relevance: HIGH
  why: "switch reader and enabled() (lines 28-87) move to lib/tcs_config.py; debt note (lines 8-11) updated; log_outcome pattern"

- file: plugins/tcs-helper/scripts/session_start_context_bridge.py
  relevance: MEDIUM
  why: "Hook import pattern (sys.path + lib.*), lines 43-49"

- file: plugins/tcs-helper/hooks/hooks.json
  relevance: HIGH
  why: "Register context_nudge.py on UserPromptSubmit and PostToolBatch"

- file: plugins/tcs-helper/skills/context-bridge/SKILL.md
  relevance: MEDIUM
  why: "Invoked by /implement's checkpoint option; unchanged"

- file: plugins/tcs-workflow/skills/implement-incremental/SKILL.md
  relevance: HIGH
  why: "Phase-loop question (lines 125-135) and phase summary question (line 295)"

- file: scripts/the-custom-startup-statusline-lib.sh
  relevance: HIGH
  why: "Shared bash helpers, thresholds (lines 164-209); new tcs_context_status function"

- file: scripts/the-custom-startup-statusline-standard.sh
  relevance: HIGH
  why: "format_context (lines 147-171) with the +45000 buffer to remove"

- file: scripts/the-custom-startup-statusline-enhanced.sh
  relevance: HIGH
  why: "CTX_PCT from used_percentage (lines 42, 69, 124-126)"

- file: scripts/the-custom-startup-statusline-starship.sh
  relevance: HIGH
  why: "CLAUDE_CONTEXT export (line 72)"

- file: scripts/the-custom-startup-configure-statusline.sh
  relevance: HIGH
  why: "fetch_file/fetch_lib (lines 118-147) — add the provider copy"

- file: tests/test_statusline.py
  relevance: HIGH
  why: "Existing statusline test harness (bash subprocess, JSON stdin)"

- file: tests/tcs-helper/conftest.py
  relevance: MEDIUM
  why: "Adds plugins/tcs-helper/scripts to sys.path"
```

#### External APIs (if applicable)
```yaml
- service: Claude Code (host application)
  doc: https://code.claude.com/docs/en/
  relevance: HIGH
  why: "Statusline stdin payload, hook stdin input, skill substitutions, settings files, session transcript"
```

### Implementation Boundaries

- **Must Preserve**: context-bridge skill behaviour and checkpoint format; spec 026 hook behaviour (`compaction_checkpoint` semantics, outcome log file and fields); statusline output layout and `statusline.toml` keys; `implement-incremental` resume-from-phase-status behaviour; the semantics of the Continue and Pause choices (Review output and Address issues merge into one option per ADR-10).
- **Can Modify**: `lib/checkpoint.py` switch reader (moves to `lib/tcs_config.py`, `enabled()` keeps its signature and results); statusline context computation in all three variants; the phase-boundary question text and options in `implement-incremental`.
- **Must Not Touch**: `.githooks/`, `.github/workflows/`, `implement-direct`, `implement` router, statusline copies outside the repo (e.g. `~/.claude/the-custom-startup-statusline-docker.sh`).

### External Interfaces

#### System Context Diagram

```mermaid
graph TB
    Dev[Developer] --> CC[Claude Code]
    CC -->|stdin JSON payload| SL[TCS statusline script]
    CC -->|hook stdin JSON| Nudge[context_nudge.py hook]
    CC -->|"! command at skill load"| Skill[tcs-helper:context-status skill]
    Impl[implement-incremental skill] -->|Skill tool| Skill
    Impl -->|Skill tool| Bridge[tcs-helper:context-bridge]
    SL --> Prov[context_status provider]
    Nudge --> Prov
    Skill --> Prov
    Prov -->|read| Settings[(settings.json files + env)]
    Prov -->|tail read| Transcript[(session transcript JSONL)]
    Nudge -->|read/write| State[(CLAUDE_PLUGIN_DATA/context-nudge/)]
    Nudge -->|append| Log[(CLAUDE_PLUGIN_DATA/context-status.jsonl)]
    Skill -->|append| Log
```

#### Interface Specifications

```yaml
inbound:
  - name: "Statusline payload"
    type: stdin
    format: JSON (Claude Code statusline schema)
    data_flow: "model.id, workspace.project_dir, context_window.{context_window_size,current_usage,used_percentage}"
  - name: "Hook input (UserPromptSubmit, PostToolBatch)"
    type: stdin
    format: JSON (Claude Code hook schema)
    data_flow: "session_id, transcript_path, cwd, agent_id (absent in main session)"
  - name: "Skill substitution"
    type: string substitution
    format: "${CLAUDE_SESSION_ID}, ${CLAUDE_PLUGIN_ROOT}, ${CLAUDE_PLUGIN_DATA}"
    data_flow: "Session identity and plugin paths for the `!` command"

outbound:
  - name: "Hook output"
    type: stdout
    format: JSON {"hookSpecificOutput": {"hookEventName": <event>, "additionalContext": <one sentence>}}
    criticality: LOW
  - name: "Skill injected text"
    type: stdout of `!` command
    format: "one plain-text status line"
    criticality: MEDIUM

data:
  - name: "Claude Code settings files (read-only)"
    type: JSON files
    data_flow: "autoCompactWindow, modelSettings.<model>.autoCompactWindow per scope"
  - name: "Session transcript (read-only)"
    type: JSONL
    data_flow: "last main-chain assistant usage and model; compact_boundary markers"
  - name: "Nudge state"
    type: JSON file per session under $CLAUDE_PLUGIN_DATA/context-nudge/
    data_flow: "thresholds already nudged in the current cycle"
  - name: "Status event log"
    type: JSONL $CLAUDE_PLUGIN_DATA/context-status.jsonl
    data_flow: "caller, result, source — no conversation text"
```

### Cross-Component Boundaries (if applicable)

- **API Contracts**: the provider CLI output (JSON object, `line` format) is a contract between tcs-helper and the statusline copy installed from the same repo revision; the `tcs-helper:context-status` skill name is a contract with tcs-workflow.
- **Team Ownership**: single maintainer; tcs-helper owns the provider, skill and hook; `scripts/` owns the statusline; tcs-workflow owns `/implement`.
- **Shared Resources**: `$CLAUDE_PLUGIN_DATA` (tcs-helper's), shared with spec 026's `compaction-checkpoint.jsonl` (different file).
- **Breaking Change Policy**: provider output gains fields only; a statusline copy older than the plugin keeps using `used_percentage`.

### Project Commands

```bash
Install: ./install.sh  (statusline: scripts/the-custom-startup-configure-statusline.sh)
Test:    pytest -q -rs                       # .github/workflows/tests.yml:87
Bats:    bats plugins/tcs-helper/tests/bats  # tests.yml bats job
Lint:    shellcheck scripts/*.sh (existing statusline lint tests in tests/test_statusline.py)
Build:   none (plugins ship as files; version bumped by the release workflow on merge)
```

## Solution Strategy

- Architecture Pattern: **single provider, three thin adapters.** One self-contained Python module computes the context status; the statusline, a skill, and a hook adapt it to their surface.
- Integration Approach: the provider is plugin code in tcs-helper; the statusline installer copies the same file next to the statusline scripts (CON-5); `/implement` reaches it through a tcs-helper skill (CON-7); the nudge is a tcs-helper hook.
- Justification: the user asked for one source for both consumers; a single file that is both importable and executable is the only shape that crosses all three boundaries (hook import, skill `!` command, copied statusline helper) without a second implementation.
- Key Decisions: ADR-1 to ADR-10 below.

## Building Block View

### Components

```mermaid
graph LR
    subgraph tcs-helper
        Prov[lib/context_status.py<br/>provider + CLI]
        Cfg[lib/tcs_config.py<br/>tcs reader]
        CP[lib/checkpoint.py]
        Nudge[context_nudge.py<br/>hook]
        Skill[skills/context-status]
    end
    subgraph scripts
        Lib[statusline-lib.sh<br/>tcs_context_status]
        V1[standard] & V2[enhanced] & V3[starship]
        Conf[configure-statusline.sh]
    end
    subgraph tcs-workflow
        Impl[implement-incremental]
    end
    Nudge --> Prov
    Nudge --> Cfg
    CP --> Cfg
    Skill --> Prov
    Impl --> Skill
    Impl --> Bridge[context-bridge]
    V1 & V2 & V3 --> Lib --> Copy[the-custom-startup-context-status.py<br/>installed copy of Prov]
    Conf -. copies .-> Copy
```

| Component | Responsibility (exactly one) | PRD features |
|-----------|------------------------------|--------------|
| Provider `lib/context_status.py` | Compute the context status (tokens, window, compaction point, percent, source) and format it | F1, F5 (line format) |
| `lib/tcs_config.py` | Read `[tcs]` keys from repo then global `startup.toml` | F4 config; spec 026 switch |
| Nudge hook `context_nudge.py` | Decide whether to inject the one-sentence nudge; keep per-session nudge state | F4 |
| Skill `tcs-helper:context-status` | Expose the status line to Claude (on request and to `/implement`); log the request | F3 data, F5 |
| Statusline adapter `tcs_context_status` + variants | Render the bar against the compaction point, with fallback | F2 |
| Configure script | Install the provider copy next to the statusline | F2 delivery |
| `implement-incremental` phase boundary | Show the status in the question; offer and route "Checkpoint + /compact" | F3 |

### Directory Map

**Component**: tcs-helper
```
plugins/tcs-helper/
├── scripts/
│   ├── lib/
│   │   ├── context_status.py      # NEW: provider + CLI (__main__), self-contained, stdlib
│   │   ├── tcs_config.py          # NEW: [tcs] reader (moved from checkpoint.py)
│   │   └── checkpoint.py          # MODIFY: enabled() delegates to tcs_config
│   └── context_nudge.py           # NEW: UserPromptSubmit + PostToolBatch hook
├── skills/
│   └── context-status/
│       └── SKILL.md               # NEW: `!` command runs the provider for this session
├── hooks/hooks.json               # MODIFY: register context_nudge.py on two events
├── README.md                      # MODIFY: skill, hook, [tcs] context_nudge key
└── CHANGELOG.md                   # MODIFY: entry
```

**Component**: statusline
```
scripts/
├── the-custom-startup-statusline-lib.sh        # MODIFY: tcs_context_status()
├── the-custom-startup-statusline-standard.sh   # MODIFY: use it, drop +45000
├── the-custom-startup-statusline-enhanced.sh   # MODIFY: use it
├── the-custom-startup-statusline-starship.sh   # MODIFY: use it for CLAUDE_CONTEXT
└── the-custom-startup-configure-statusline.sh  # MODIFY: fetch provider copy
docs/guides/statusline.md                       # MODIFY: context % now relative to auto-compact
```

**Component**: tcs-workflow
```
plugins/tcs-workflow/skills/implement-incremental/SKILL.md  # MODIFY: phase-boundary question (both places)
plugins/tcs-workflow/CHANGELOG.md                           # MODIFY: entry
```

**Component**: repo docs and inventories
```
AGENTS.md                      # MODIFY: context-status/ in the skill tree (tests/test_agents_md_tree.py)
CHANGELOG.md                   # MODIFY: root entry (check-docs-sync rule A)
scripts/statusline.toml        # MODIFY: context threshold comment — % of the auto-compact point (docs-map)
docs/reference/plugins.md      # MODIFY: skill row, UserPromptSubmit/PostToolBatch hook rows
```

**Component**: tests
```
tests/tcs-helper/test_context_status_lib.py      # NEW: resolver, transcript reader, formatting
tests/tcs-helper/test_context_status_cli.py      # NEW: CLI modes, never-fail
tests/tcs-helper/test_context_nudge.py           # NEW: thresholds, re-arm, subagent, fail-open
tests/tcs-helper/test_tcs_config.py              # NEW: reader (incl. spec 026 switch results unchanged)
tests/tcs-helper/test_context_status_registration.py  # NEW: hooks.json + skill frontmatter
tests/tcs-helper/fixtures/transcripts/*.jsonl    # NEW: synthetic transcripts in the real line shape
tests/test_statusline.py                         # MODIFY: variants against the compaction point, fallback
```

### Interface Specifications

#### Interface Documentation References

```yaml
interfaces:
  - name: "Claude Code statusline payload"
    doc: https://code.claude.com/docs/en/statusline.md
    relevance: CRITICAL
    sections: [context-window-fields]
    why: "Input of statusline mode"
  - name: "Claude Code hook input/output"
    doc: https://code.claude.com/docs/en/hooks.md
    relevance: CRITICAL
    sections: [common-input-fields, UserPromptSubmit, PostToolBatch, add-context-for-claude]
    why: "Nudge hook contract"
  - name: "Claude Code auto-compact window"
    doc: https://code.claude.com/docs/en/model-config.md
    relevance: CRITICAL
    sections: [set-the-auto-compact-window, default-auto-compact-thresholds]
    why: "Resolver rules"
```

#### Data Storage Changes

No database. Two new files under `$CLAUDE_PLUGIN_DATA` (tcs-helper's plugin data directory):

```yaml
File: context-nudge/<session_id>.json       # per session, rewritten atomically
  nudged: [int]        # thresholds nudged in the current cycle, e.g. [75]
  updated: string      # ISO-8601 UTC "YYYY-MM-DDTHH:MM:SSZ"
  # Files older than 7 days are deleted opportunistically by the hook, on the write path only
  # (just before a nudge is recorded), so silent invocations stay cheap.

File: context-status.jsonl                  # append-only, one object per line
  ts: string           # ISO-8601 UTC
  caller: "skill" | "nudge"
  result: "known" | "unknown"
  source: "env" | "model_setting" | "global_setting" | "default" | null
  scope: "managed" | "local" | "project" | "user" | null
  percent: int | null
  nudged: int | null   # threshold, nudge events only
  # No conversation text, no paths, no model output.
  # Each line is written with one os.write on an O_APPEND descriptor and stays under 4 KB,
  # so concurrent sessions never interleave partial lines.
```

#### Internal API Changes

Provider CLI (`python3 context_status.py ...`, also the installed copy `the-custom-startup-context-status.py`):

```yaml
Command: statusline mode
  Args: --statusline [--format json|percent]
  Stdin: Claude Code statusline payload
  Output (json): ContextStatus as one JSON object
  Output (percent): "<percent> <source>" e.g. "84 default", or empty when unknown
  Exit: always 0

Command: session mode
  Args: --session <session_id> | --transcript <path>  [--project-dir <dir>] [--format json|line] [--log <caller>]
  Output (line): "Context: 310K of ~367K until auto-compact (84%) — limit 400K from default"
                 settings sources render with their scope, e.g. "… — limit 1000K from model setting (user)" or "… from global setting (project)"; env renders as "from env"
                 or "Context: unknown (<reason>)"
  Exit: always 0
```

Skill `tcs-helper:context-status`: body contains
`` !`python3 "${CLAUDE_PLUGIN_ROOT}/scripts/lib/context_status.py" --session "${CLAUDE_SESSION_ID}" --format line --log skill` ``
and `allowed-tools` holds the matching `Bash(python3 "${CLAUDE_PLUGIN_ROOT}/scripts/lib/context_status.py" *)` rule. The skill tells Claude to relay the line verbatim and stop. Output that does not start with `Context:` (for example the policy placeholder `[shell command execution disabled by policy]`, or nothing) is relayed as `Context: unknown (status not available)`.

`lib/tcs_config.py`:
```yaml
read_tcs_value(root: Optional[str], key: str) -> Optional[str]   # repo .claude/startup.toml, then ~/.claude/startup.toml; raw string or None
read_tcs_bool(root, key) -> Optional[bool]                       # 'true'/'false' only; used by checkpoint.enabled()
read_tcs_int(root, key, lo, hi) -> Optional[int]                 # used by the nudge (context_nudge, 1..100)
```

#### Application Data Models

```pseudocode
ENTITY: ContextStatus (NEW, provider output)
  FIELDS:
    status: "known" | "unknown"
    reason: string | null          # unknown only: no_usage | after_compaction | no_transcript | no_model | read_error
    tokens: int | null             # input + cache_creation_input + cache_read_input of latest main-chain response
    window: int | null             # effective auto-compact window (capped at context_window)
    context_window: int | null     # model's full window
    compact_at: int | null         # window - COMPACT_MARGIN
    percent: int | null            # half-up integer of tokens * 100 / compact_at; may exceed 100
    source: "env" | "model_setting" | "global_setting" | "default" | null
    scope: "managed" | "local" | "project" | "user" | null
    model: string | null           # raw model id

ENTITY: WindowResolution (NEW, internal)
  FIELDS: window:int|null, source, scope
  BEHAVIOR: resolve(model_id, context_window, env, settings_files) -> WindowResolution
```

#### Integration Points

```yaml
- from: statusline variants
  to: installed provider copy
    - protocol: subprocess, stdin JSON → stdout "<percent> <source>"
    - data_flow: "payload in, percent out; fallback to used_percentage on empty output, missing file or missing python3"

- from: implement-incremental
  to: tcs-helper:context-status / tcs-helper:context-bridge
    - protocol: Skill tool
    - data_flow: "status line text into the question; checkpoint written by the bridge"

- from: context_nudge.py
  to: provider (import lib.context_status)
    - protocol: in-process call
    - data_flow: "hook input transcript_path → ContextStatus"

Claude_Code:
  - integration: "reads settings files and the session transcript; never writes them"
  - critical_data: [autoCompactWindow, modelSettings, message.usage, message.model, isSidechain, compact_boundary]
```

### Implementation Examples

#### Example: Window resolution

**Why this example**: precedence across env, scopes and per-model keys is the core rule and easy to get subtly wrong.

```python
COMPACT_MARGIN = 33_000          # ~367K at 400K, ~967K at 1M (model-config docs)
MIN_WINDOW = 100_000
NATIVE_1M_FROM = {'fable': (0, 0), 'sonnet': (5, 0), 'haiku': (5, 5), 'opus': (4, 7)}  # family -> first native-1M version; one place to maintain
AUTO_ON_NATIVE_1M = 400_000

def family_version(key):
    """'claude-opus-4-7' -> ('opus', (4, 7)); 'claude-sonnet-6' -> ('sonnet', (6, 0));
    legacy 'claude-3-7-sonnet' -> ('sonnet', (3, 7)); anything else -> (None, None)."""
    m = re.match(r'^claude-(fable|sonnet|haiku|opus)-(\d+)(?:-(\d{1,2}))?$', key) \
        or re.match(r'^claude-(\d+)(?:-(\d{1,2}))?-(sonnet|haiku|opus)$', key)   # minor ≤ 2 digits: a date is never a minor version
    ...

def is_native_1m(key):
    family, version = family_version(key)
    return family is not None and version >= NATIVE_1M_FROM.get(family, (99, 0))

def parse_size(value):
    """int, or a string like '200000', '200k', '1M' -> int; anything else (bool, float,
    negative, garbage) -> None."""

def clamp(v, context_window):
    # Claude Code raises a too-small value to the 100K minimum and caps at the model window
    return min(max(v, MIN_WINDOW), context_window) if context_window else max(v, MIN_WINDOW)

def normalise(model_id):
    m = model_id.lower()
    m = re.sub(r'\[1m\]$', '', m)
    m = re.sub(r'^(?:[a-z0-9-]+/|(?:us|eu|apac|global)\.anthropic\.|anthropic\.)', '', m)
    m = re.sub(r'(?:-v\d+(?::\d+)?|@\d{8}|-\d{8})$', '', m)   # repeated until stable: Bedrock ids carry -YYYYMMDD-v1:0
    return m

def resolve(model_id, context_window, env, scopes):
    # scopes: ordered [('managed', d), ('local', d), ('project', d), ('user', d)], missing files skipped
    # context_window may be None in session mode for an unrecognised model
    v = parse_size(env.get('CLAUDE_CODE_AUTO_COMPACT_WINDOW'))   # 200000, 200k, 1M
    if v is not None and v > 0:                                  # usable: raised to 100K, capped
        return clamp(v, context_window), 'env', None
    key = normalise(model_id)
    for scope, data in scopes:                                   # highest scope with a parseable window wins
        per_model = parse_size(lookup_model_setting(data.get('modelSettings'), key))  # keys normalised too
        if per_model is not None and per_model > 0:
            return clamp(per_model, context_window), 'model_setting', scope
        top = parse_size(data.get('autoCompactWindow'))
        if top is not None and top > 0:
            return clamp(top, context_window), 'global_setting', scope
        # a scope holding only unparseable values is skipped (assumption, checked in T3.2)
    family, _ = family_version(key)
    if family is None or context_window is None:
        return None, None, None                                  # -> unknown(no_model)
    if context_window >= 1_000_000 and is_native_1m(key):
        return AUTO_ON_NATIVE_1M, 'default', None
    return context_window, 'default', None
```

Traced walkthrough (this machine, 2026-12-03): model `claude-opus-5-5`, payload `context_window_size` 1,000,000, no env var, user `modelSettings["claude-opus-5-5"].autoCompactWindow = 1000000`.
- env: unset → skip. managed/local/project: no file or no key → skip. user: per-model 1,000,000 → `window=1,000,000, source=model_setting, scope=user`.
- `compact_at = 967,000`; at 129,000 tokens `percent = 13`.
Same model with the user entry removed: no scope sets a window → `default`: 1M window and native-1M version (opus 5.5 ≥ 4.7) → `window=400,000`, `compact_at=367,000`; at 310,000 tokens `percent = 84`; at 367,000 → 100.
Model `claude-sonnet-4-6` (200K): default → `window=200,000`, `compact_at=167,000`.
`CLAUDE_CODE_AUTO_COMPACT_WINDOW=50000` on `claude-opus-5-5`: parsed 50,000 → raised to 100,000 → `window=100,000, source=env`, `compact_at=67,000`.
Model `claude-sonnet-6` with no settings: native-1M by version (6 ≥ 5) → `window=400,000`.
Model `gateway-custom-model` with no env or settings window: family unknown → `unknown(no_model)` in both modes; the status line falls back to `used_percentage`.

**Numeric rules (all surfaces):** `percent = (tokens * 100 + compact_at // 2) // compact_at` (half up); K values `= (n + 500) // 1000`; a threshold is reached when `percent >= threshold` (statusline warn/danger and the nudge alike).

#### Example: Transcript reader

**Why this example**: the format is undocumented; the reader must stay strict about what it accepts.

```python
def latest_usage(path, max_bytes=4 * 1024 * 1024, block=64 * 1024):
    """Scan backwards. Return (tokens, model) from the newest main-chain assistant
    line with usage, or a reason. A compact_boundary seen BEFORE such a line
    (i.e. newer) means the newest usage predates compaction -> 'after_compaction'."""
    for line in reverse_lines(path, block, max_bytes):
        try:
            rec = json.loads(line)
        except ValueError:
            continue                                   # partial first line of a block, or garbage
        if rec.get('isSidechain'):
            continue                                   # subagent lines, including their own compact_boundary
        if rec.get('type') == 'system' and rec.get('subtype') == 'compact_boundary':
            return None, None, 'after_compaction'
        if rec.get('type') != 'assistant':
            continue
        msg = rec.get('message') or {}
        u = msg.get('usage') or {}
        tokens = sum(int(u.get(k) or 0) for k in
                     ('input_tokens', 'cache_creation_input_tokens', 'cache_read_input_tokens'))
        if tokens > 0:
            return tokens, msg.get('model'), None
    return None, None, 'no_usage'
```

Real line shape (verified against this session's transcript, 2026-12-03): `{"type":"assistant","isSidechain":false,"message":{"model":"claude-opus-5-5","usage":{"input_tokens":4,"cache_creation_input_tokens":4706,"cache_read_input_tokens":128823,...}}}` → tokens 133,533.

Session mode locates the transcript as the first match of `<config_dir>/projects/*/<session_id>.jsonl`, where `config_dir` is `$CLAUDE_CONFIG_DIR` or `~/.claude`. Hook mode uses `transcript_path` directly.

Session mode has no payload, so `context_window` comes from the model: 1,000,000 when the normalised id is native-1M by version or the raw id ends in `[1m]`; 200,000 for another recognised family; `None` for an unrecognised id (then only an env or settings window can yield a known status, uncapped); `CLAUDE_CODE_DISABLE_1M_CONTEXT=1` forces 200,000 and wins over the `None` rule, so with it set even an unrecognised id gets a 200,000 window and env/settings windows are capped there. The cap is applied in exactly one place (`_status`), so `resolve` expects an already-capped window.

#### Test Examples as Interface Documentation

```python
def test_auto_default_on_native_1m_reaches_100_at_compaction(tmp_path):
    status = provider.status_from_payload(payload(model='claude-opus-5-5', size=1_000_000, tokens=367_000),
                                          env={}, scopes=[])
    assert (status.window, status.compact_at, status.percent, status.source) == (400_000, 367_000, 100, 'default')

def test_usage_older_than_compact_boundary_is_unknown(tmp_path):
    t = write_transcript(tmp_path, [assistant(tokens=380_000), compact_boundary()])
    assert provider.status_from_transcript(t, env={}, scopes=[]).reason == 'after_compaction'
```

## Runtime View

### Primary Flow

#### Primary Flow: phase boundary in /implement
1. `implement-incremental` finishes validating a phase.
2. It invokes `Skill(tcs-helper:context-status)`; Claude Code runs the `!` command, which prints the status line; the skill logs a `skill` event.
3. The phase-boundary AskUserQuestion carries that line in its question text and offers: Continue to next phase | Checkpoint + /compact | Pause | Review / address issues.
4. On "Checkpoint + /compact": `Skill(tcs-helper:context-bridge)` writes the checkpoint; `/implement` stops and tells the user to run `/compact`, then `/implement` (resume picks the next pending phase from frontmatter).

```mermaid
sequenceDiagram
    actor User
    participant Impl as implement-incremental
    participant CS as tcs-helper:context-status
    participant Prov as context_status.py
    participant Bridge as tcs-helper:context-bridge
    Impl->>CS: Skill()
    CS->>Prov: ! --session ${CLAUDE_SESSION_ID} --format line --log skill
    Prov-->>CS: "Context: 310K of ~367K until auto-compact (84%) — limit 400K from default"
    CS-->>Impl: status line
    Impl->>User: AskUserQuestion(status line + options)
    User-->>Impl: Checkpoint + /compact
    Impl->>Bridge: Skill()
    Bridge-->>Impl: checkpoint written
    Impl-->>User: "Run /compact, then /implement to resume"
```

#### Secondary flow: statusline render
1. Claude Code runs the variant with the payload.
2. `tcs_context_status` pipes the payload to `the-custom-startup-context-status.py --statusline --format percent` (located next to the lib).
3. Non-empty output → percent and colour against warn/danger; empty output, missing file or missing `python3` → `used_percentage` (today's behaviour). The standard variant has a third tier: with no `used_percentage` either, it computes `current_usage * 100 / context_window_size` (its old formula, without the buffer). The starship variant sources the lib only when present and otherwise uses a no-op `tcs_context_status`.

#### Secondary flow: nudge
1. UserPromptSubmit or PostToolBatch fires; the hook reads stdin.
2. Exit silently if `agent_id` is present, the event is not UserPromptSubmit or PostToolBatch, `session_id` fails the `[A-Za-z0-9][A-Za-z0-9._-]*` check (it names the state file), `[tcs] context_nudge` is unset/0/invalid, or `CLAUDE_PLUGIN_DATA` is unset.
3. Compute status from `transcript_path`. Unknown → exit silently.
4. If `percent < threshold`: remove `threshold` from `nudged` (re-arm, covers "after compaction") and exit.
5. If `percent >= threshold` and not yet nudged: write state, log a `nudge` event, print one sentence as `additionalContext`, e.g. "Context is at 84% of the auto-compact point (310K of ~367K). If a natural break is near, suggest /context-bridge and /compact to the user."

### Error Handling

- Unreadable/malformed settings file: that scope is skipped; resolution continues with the next scope.
- Window values: a parseable value below 100K is raised to 100K (documented for the env var; assumed for settings, checked in T3.2); an unparseable value is treated as unset at that level; above the model window: capped.
- Missing/unreadable transcript, no usage, usage before the latest compact_boundary: `unknown` with a reason.
- Unknown model id and no env/settings window: `unknown` (`no_model`) in both modes; the statusline then shows `used_percentage`.
- Any exception in CLI, hook or adapter: caught at the top level; CLI prints `unknown`/empty and exits 0; hook prints nothing and exits 0; statusline falls back to `used_percentage`.
- tcs-helper not installed: `Skill(tcs-helper:context-status)` fails → `/implement` writes "context: unknown"; "Checkpoint + /compact" skips the bridge and says to run `/compact` and resume from phase status.

### Complex Logic (if applicable)

```
ALGORITHM: context status
INPUT: source = payload | transcript, env, settings scopes
OUTPUT: ContextStatus

1. tokens, model, context_window:
   payload    -> current_usage input+cache_creation+cache_read; null/all zero -> unknown(no_usage);
                 model.id; context_window_size
   transcript -> latest_usage(); model from that line; context_window from model table
2. window, source, scope = resolve(model, context_window, env, scopes)   # see example; None -> unknown(no_model)
3. compact_at = max(window - COMPACT_MARGIN, 1)
4. percent = (tokens * 100 + compact_at // 2) // compact_at   # half up
5. return known status (percent may exceed 100; renderers cap the bar at 100)
```

## Deployment View

### Single Application Deployment
- **Environment**: developer machine (macOS, Linux, Docker); runs inside Claude Code.
- **Configuration**: `[tcs] context_nudge = <1..100>` in `.claude/startup.toml` or `~/.claude/startup.toml` (absent = off). No new statusline keys; existing `[thresholds.context]` now applies to the compaction point.
- **Dependencies**: `python3` (≥3.8) for the provider; statusline falls back without it.
- **Performance**: see Quality Requirements.

### Multi-Component Coordination (if applicable)
- **Deployment Order**: tcs-helper (provider, skill, hook) and tcs-workflow ship in the same merge; the auto-bump release workflow versions each plugin.
- **Version Dependencies**: `/implement` degrades to "context: unknown" without tcs-helper ≥ the release carrying the skill.
- **Feature Flags**: nudge via `[tcs] context_nudge`; statusline change takes effect when the user re-runs the configure script.
- **Rollback Strategy**: revert the merge; installed statusline copies keep working (fallback path).
- **Data Migration Sequencing**: none.

## Cross-Cutting Concepts

### Pattern Documentation

```yaml
- pattern: plugins/tcs-helper/scripts/lib/checkpoint.py (stdlib lib + thin hooks, fail open)
  relevance: HIGH
  why: "Same structure and error policy for the provider and nudge"
- pattern: hookSpecificOutput.additionalContext (ADR-4 in docs/ai/memory/decisions.md)
  relevance: HIGH
  why: "Nudge delivery"
- pattern: skill `!` command with ${CLAUDE_PLUGIN_ROOT} + matching allowed-tools rule (NEW in this repo)
  relevance: HIGH
  why: "Cross-plugin access to plugin scripts without path guessing or permission prompts"
```

### User Interface & UX (if applicable)

**Information Architecture:** the status appears in three places: statusline bar (always), the `/implement` phase-boundary question text, and on request via `/context-status`.

**Interaction Design:** phase-boundary question:
```
┌──────────────────────────────────────────────────────────────────┐
│ Phase 2 complete. Context: 310K of ~367K until auto-compact (84%) │
│ — limit 400K from default. How do you want to continue?           │
├──────────────────────────────────────────────────────────────────┤
│ > Continue to next phase                                          │
│   Checkpoint + /compact                              ← NEW        │
│   Pause                                                           │
│   Review / address issues                            ← MERGED     │
└──────────────────────────────────────────────────────────────────┘
```
AskUserQuestion allows at most 4 options, so "Review output" and "Address issues" merge into one option (ADR-10): it presents the details and then asks whether to fix.

### System-Wide Patterns
- Security: read-only access to settings and transcript; nothing from the transcript beyond token counts and model id leaves the provider; the log holds no conversation text or paths.
- Error Handling: fail open everywhere (CON-3); "unknown" instead of guesses.
- Performance: tail read bounded to 4 MB; settings files are small JSON.
- i18n/L10n: English output only.
- Logging/Auditing: `context-status.jsonl` (ADR-9); the statusline does not log.

### Multi-Component Patterns (if applicable)
- **Communication Patterns**: synchronous subprocess (statusline, skill), in-process import (hook), Skill tool (implement).
- **Shared Code**: one provider file; the statusline gets an installed copy of it.
- Other subsections: not applicable.

## Architecture Decisions

- [x] ADR-1 Single provider file: `plugins/tcs-helper/scripts/lib/context_status.py`, stdlib, Python 3.8, importable and executable (`__main__` CLI), modes `--statusline` and `--session/--transcript`, same ContextStatus for all callers.
  - Rationale: user asked for one source for both consumers; one file crosses hook import, skill command and statusline copy.
  - Trade-offs: the file must not import other lib modules (it is copied alone); logging lives in it but is a no-op without `CLAUDE_PLUGIN_DATA`.
  - User confirmed: 2026-12-03

- [x] ADR-2 Statusline reaches the provider through an installed copy: the configure script copies it as `the-custom-startup-context-status.py` next to the lib (local: `$SCRIPT_DIR/../plugins/tcs-helper/scripts/lib/context_status.py`; remote: `${SOURCE_URL%/scripts}/plugins/tcs-helper/scripts/lib/context_status.py`). Missing copy or `python3` → `used_percentage`.
  - Rationale: statusline scripts do not see `CLAUDE_PLUGIN_ROOT` (CON-5); a copy keeps one source in the repo.
  - Trade-offs: copies go stale until the user re-runs the configure script; the fallback keeps stale installs working.
  - User confirmed: 2026-12-03

- [x] ADR-3 `/implement` gets the status through a new skill `tcs-helper:context-status` whose body runs the provider via a `!` command with `${CLAUDE_SESSION_ID}` and `${CLAUDE_PLUGIN_ROOT}`; it also serves PRD Feature 5 (on request).
  - Rationale: the Skill tool is the only cross-plugin call that resolves the plugin path; `!` runs deterministically without a Bash permission prompt.
  - Trade-offs: a new skill to maintain and audit; `disableSkillShellExecution` turns the line into a placeholder → treated as unknown.
  - User confirmed: 2026-12-03

- [x] ADR-4 Window resolution: `CLAUDE_CODE_AUTO_COMPACT_WINDOW` (a parseable value is raised to 100K and capped, as Claude Code does) → highest settings scope that sets a parseable window (managed → `.claude/settings.local.json` → `.claude/settings.json` → user `settings.json` under `$CLAUDE_CONFIG_DIR` or `~/.claude`), per-model key before top-level key within a scope → model default (400K on native-1M models, else the model window). Ids normalised on both sides (`[1m]`, date/version suffix, provider prefix); native-1M decided by family and version (fable any, sonnet ≥ 5, haiku ≥ 5.5, opus ≥ 4.7); unrecognised family → unknown. Values < 100K raised to 100K, values > window capped. `CLAUDE_CODE_DISABLE_1M_CONTEXT=1` → 200K window. Managed paths: `/Library/Application Support/ClaudeCode/managed-settings.json` (macOS), `/etc/claude-code/managed-settings.json` (Linux).
  - Rationale: mirrors the documented precedence.
  - Trade-offs: `--autocompact` invisible; managed drop-in directories and server-managed settings not read; the native-1M prefix table needs updates for new families.
  - User confirmed: 2026-12-03

- [x] ADR-5 Compaction point = window − 33,000 (one constant); percent relative to it.
  - Rationale: both documented points (367K/400K, 967K/1M) fit a fixed 33K margin; 100% then means "compaction now".
  - Trade-offs: an undocumented rule; a live check at a real compaction verifies it before release.
  - User confirmed: 2026-12-03

- [x] ADR-6 Session tokens from the transcript: backward tail read (≤ 4 MB), newest non-sidechain assistant line with non-zero usage; a newer `compact_boundary` → unknown; model id from the same line.
  - Rationale: user chose the transcript as the in-conversation source; it needs no statusline.
  - Trade-offs: undocumented format; can lag one response; fixture tests in the real shape flag drift.
  - User confirmed: 2026-12-03

- [x] ADR-7 Nudge hook `context_nudge.py` on UserPromptSubmit and PostToolBatch; opt-in `[tcs] context_nudge = <1..100>`; per-session state in `$CLAUDE_PLUGIN_DATA/context-nudge/`; re-armed when the percent drops below the threshold (which happens only through compaction); silent when `agent_id` is present; one sentence via `additionalContext`.
  - Rationale: covers autonomous runs (PostToolBatch) and chat (UserPromptSubmit); re-arm by level avoids tracking compaction events.
  - Trade-offs: two invocations per turn when tools run (each a bounded tail read); no state dir → no nudge.
  - User confirmed: 2026-12-03

- [x] ADR-8 Shared `[tcs]` reader in `lib/tcs_config.py`; `checkpoint.enabled()` delegates to it with identical results.
  - Rationale: removes the second-reader debt noted in `checkpoint.py` instead of adding a third.
  - Trade-offs: touches spec 026 code; its tests must stay green unchanged.
  - User confirmed: 2026-12-03

- [x] ADR-9 Tracking: skill and nudge append to `$CLAUDE_PLUGIN_DATA/context-status.jsonl`; the statusline does not log; the phase-boundary choice is not logged; compaction-with-checkpoint comes from spec 026's existing outcome log.
  - Rationale: a write per statusline render is too costly; `/implement` is Markdown with no logging hook.
  - Trade-offs: PRD tracking rows "Status requested (statusline)" and "Phase-boundary choice" are not measured.
  - User confirmed: 2026-12-03

- [x] ADR-10 Phase-boundary options become Continue to next phase | Checkpoint + /compact | Pause | Review / address issues (both question sites in `implement-incremental`).
  - Rationale: AskUserQuestion allows at most 4 options; reviewing and addressing issues are one follow-up path.
  - Trade-offs: one extra step when the user only wants to review.
  - User confirmed: 2026-12-03

## Quality Requirements

- Performance: statusline adapter adds ≤ 80 ms per render on the maintainer's machine (one `python3` start, no transcript read); session mode ≤ 150 ms for a 4 MB tail. Not a gating test (perf tests are opt-in, `pytest -m perf`).
- Usability: the status line text is ≤ 100 characters; numbers in K with no decimals; "~" marks the approximate compaction point.
- Security: no conversation text, file paths or secrets in output or logs; read-only access to Claude Code files.
- Reliability: zero non-zero exits from hook or CLI in the test matrix; every fault path tested to yield unknown/empty/fallback.

## Acceptance Criteria

**Feature 1 — context status (PRD/AC-1.1 … 1.10)**
- [x] 1.1 WHEN no window is configured and the model is native-1M, THE SYSTEM SHALL resolve window 400,000, compact_at 367,000, and report 100 (±2) at 367,000 tokens. — evidence: `tests/tcs-helper/test_context_status_lib.py`
- [x] 1.2 WHEN a per-model window of 1,000,000 applies, THE SYSTEM SHALL resolve window 1,000,000 and compact_at 967,000. — evidence: `tests/tcs-helper/test_context_status_lib.py`; live T3.2 (a)
- [x] 1.3 IF `CLAUDE_CODE_AUTO_COMPACT_WINDOW` holds a value ≥ 100K, THEN THE SYSTEM SHALL use it over every settings value (source `env`). — evidence: `tests/tcs-helper/test_context_status_lib.py`
- [x] 1.4 IF one scope sets both a per-model and a top-level window, THEN THE SYSTEM SHALL use the per-model one. — evidence: `tests/tcs-helper/test_context_status_lib.py`; live ADR-4 precedence (T3.2 g)
- [x] 1.5 WHEN the model window is 200K, THE SYSTEM SHALL resolve window 200,000. — evidence: `tests/tcs-helper/test_context_status_lib.py`
- [x] 1.6 WHEN called in statusline mode, THE SYSTEM SHALL take tokens from `current_usage`. — evidence: `tests/tcs-helper/test_context_status_lib.py`
- [x] 1.7 WHEN called in session or hook mode, THE SYSTEM SHALL take tokens from the newest non-sidechain assistant line of the transcript. — evidence: `tests/tcs-helper/test_context_status_transcript.py`
- [x] 1.8 IF a `compact_boundary` is newer than the newest usage, THEN THE SYSTEM SHALL report unknown (`after_compaction`). — evidence: `tests/tcs-helper/test_context_status_transcript.py`; live after a real compaction (T3.2)
- [x] 1.9 IF settings, transcript or usage cannot be read, THEN THE SYSTEM SHALL report unknown and exit 0. — evidence: `tests/tcs-helper/test_context_status_transcript.py, tests/tcs-helper/test_context_status_cli.py`
- [x] 1.10 THE SYSTEM SHALL include `source` (and `scope` for settings) in every known status. — evidence: `tests/tcs-helper/test_context_status_lib.py`

**Feature 2 — statusline (PRD/AC-2.1 … 2.4)**
- [x] 2.1 WHEN any variant renders a payload for a native-1M model on default at 367,000 tokens, THE SYSTEM SHALL show 98–100%. — evidence: `tests/test_statusline.py`
- [x] 2.2 WHEN the percent crosses warn/danger, THE SYSTEM SHALL use the warn/danger colour. — evidence: `tests/test_statusline.py`
- [x] 2.3 IF the provider copy or `python3` is missing or prints nothing, THEN THE SYSTEM SHALL show `used_percentage` without error output. — evidence: `tests/test_statusline.py`
- [x] 2.4 THE SYSTEM SHALL NOT add the 45,000-token buffer in the standard variant. — evidence: `tests/test_statusline.py`

**Feature 3 — /implement (PRD/AC-3.1 … 3.6)**
- [x] 3.1 WHEN a phase completes, THE SYSTEM SHALL put the context-status line into the phase-boundary question text. — evidence: `tests/test_implement_phase_boundary.py::test_question_text_carries_the_status_line`
- [x] 3.2 THE SYSTEM SHALL offer "Checkpoint + /compact" in that question. — evidence: `tests/test_implement_phase_boundary.py::test_the_four_options_are_defined_exactly_once`
- [x] 3.3 WHEN "Checkpoint + /compact" is chosen and tcs-helper is installed, THE SYSTEM SHALL invoke `tcs-helper:context-bridge` and stop with "/compact, then /implement". — evidence: `tests/test_implement_phase_boundary.py::test_checkpoint_invokes_the_bridge_and_stops_with_compact_then_implement`
- [x] 3.4 IF tcs-helper is not installed, THEN THE SYSTEM SHALL stop with "/compact, then resume from the plan's phase status" and write no checkpoint. — evidence: `tests/test_implement_phase_boundary.py::test_checkpoint_falls_back_without_tcs_helper`
- [x] 3.5 IF the status is unknown or the skill is unavailable, THEN THE SYSTEM SHALL write "context: unknown" and keep all options. — evidence: `tests/test_implement_phase_boundary.py::test_unknown_status_is_named_when_the_skill_is_unavailable`
- [x] 3.6 WHEN `/implement` resumes after compaction, THE SYSTEM SHALL continue with the next pending phase (existing behaviour, re-verified). — evidence: resume logic unchanged (implement-incremental step 1 skips completed phases); live re-check at the next real /implement (T3.2 deviation)

**Feature 4 — nudge (PRD/AC-4.1 … 4.6)**
- [x] 4.1 WHERE `context_nudge` is unset, 0 or invalid, THE SYSTEM SHALL emit nothing. — evidence: `tests/tcs-helper/test_context_nudge.py`
- [x] 4.2 WHEN the percent first reaches the threshold, THE SYSTEM SHALL emit one `additionalContext` sentence and log a `nudge` event. — evidence: `tests/tcs-helper/test_context_nudge.py`
- [x] 4.3 WHILE the percent stays at or above the threshold, THE SYSTEM SHALL emit nothing further. — evidence: `tests/tcs-helper/test_context_nudge.py`
- [x] 4.4 WHEN the percent has dropped below the threshold and reaches it again, THE SYSTEM SHALL emit again. — evidence: `tests/tcs-helper/test_context_nudge.py`
- [x] 4.5 IF the status is unknown or any fault occurs, THEN THE SYSTEM SHALL emit nothing and exit 0. — evidence: `tests/tcs-helper/test_context_nudge.py`
- [x] 4.6 IF the hook input carries `agent_id`, THEN THE SYSTEM SHALL emit nothing. — evidence: `tests/tcs-helper/test_context_nudge.py, tests/tcs-helper/test_context_status_registration.py`

**Feature 5 — on request (PRD/AC-5.1)**
- [x] 5.1 WHEN `/context-status` is invoked, THE SYSTEM SHALL show tokens, compaction point, percent and limit source in one line. — evidence: `tests/tcs-helper/test_context_status_skill.py`; live T3.2 (a)

## Risks and Technical Debt

### Known Technical Issues
- `--autocompact` flag is invisible: the indicator may be wrong for sessions launched with it.
- Transcript may lag by one response; status at a phase boundary can be one response old.
- Claude Code reads settings-file windows only at session start (T3.2 (g), live); the resolver reads them on every call, so a mid-session settings edit shows the new window until restart. `/autocompact <value>` applies live and is persisted to user settings, so it stays in step.
- `disableSkillShellExecution` (and Cowork sessions) replace the skill's `!` line with `[shell command execution disabled by policy]` → unknown.
- Claude Code keeps some `auto` sessions above 400K (resumed past 400K, system prompt above ~180K tokens, scheduled and self-hosted runs); the resolver still reports 400K, so the percentage exceeds 100.
- Not read: the `--settings` launch scope, an `env` block inside settings files (only the process environment is read), server-managed settings, managed drop-in directories, and the Windows managed path (Windows is out of scope).

### Technical Debt
- The native-1M version table (`NATIVE_1M_FROM`) and the 33K margin are maintained by hand.
- `lib/tcs_config.py` replaces checkpoint's reader, but `skills/prompt-author/scripts/prompt_eval.py` keeps its own `[tcs]` reader; the debt note in `checkpoint.py` moves to `tcs_config.py` and names it.
- `~/.claude/the-custom-startup-statusline-docker.sh` is an untracked fork of enhanced (legacy `the-agentic-startup` config path); it does not get this change.
- `TODO.md:189` claims "/usage matches I+O only", contradicting the input-only formula documented for `used_percentage`; this spec follows the documentation.

### Implementation Gotchas
- The provider file is copied alone: no `from lib import ...` inside it.
- `!` commands in SKILL.md bodies run at skill load; quote `${CLAUDE_PLUGIN_ROOT}` (paths may contain spaces, e.g. `/Volumes/Moon`).
- zsh history expansion in the Bash tool mangles `!` in inline test commands (general.md) — write test helpers to files.
- PostToolBatch fires inside subagents too; check `agent_id` first.
- After `/compact` the statusline payload's `current_usage` is null or zeros → unknown → fallback to `used_percentage` (also 0) until the next response.
- Bats/pytest fixtures must not create commits in the parent repo (`git -C`, `GIT_CONFIG_GLOBAL=/dev/null`).

## Glossary

### Domain Terms

| Term | Definition | Context |
|------|------------|---------|
| Auto-compact window | Token size Claude Code treats as the session's limit for automatic compaction | Resolved by ADR-4 |
| Compaction point | Token count at which compaction fires: window − 33K | 100% of the indicator |
| Checkpoint | `.claude/.session-checkpoint.md` written by context-bridge or spec 026 hooks | "Checkpoint + /compact" option |
| Nudge | One sentence added to Claude's context when the threshold is crossed | Feature 4 |

### Technical Terms

| Term | Definition | Context |
|------|------------|---------|
| Native-1M model | Model with a 1M context window by default (Fable, Sonnet 5+, Haiku 5.5, Opus 4.7+) | Default window 400K |
| Main chain | Transcript lines with `isSidechain: false` | Excludes subagent activity |
| `compact_boundary` | Transcript system line marking a compaction | Staleness check |

### API/Interface Terms

| Term | Definition | Context |
|------|------------|---------|
| `additionalContext` | Hook output text Claude reads on its next request, invisible in the UI | Nudge delivery |
| `!` command | Shell command in a skill body, run at load, output inlined | context-status skill |
| `${CLAUDE_SESSION_ID}` | Skill substitution with the current session id | Locating the transcript |
