# tcs-helper Plugin

Helper tools for The Custom Agentic Startup — memory system, skill authoring, and project onboarding.

See [CHANGELOG.md](CHANGELOG.md) for version history. Hooks load natively from `hooks/hooks.json` via Claude Code's plugin system — no manual installation step.

## Skills

### Memory Bank

| Skill | Description |
|-------|-------------|
| `/memory-setup` | Provision `docs/ai/memory/` + CLAUDE.md hierarchy in a new repo |
| `/memory-add` | Capture session learnings and route to the correct scope and category file |
| `/memory-sync` | Keep `@imports` and memory index in sync |
| `/memory-cleanup` | Archive resolved issues, prune stale entries |
| `/memory-promote` | Promote domain patterns from memory files to reusable skills |
| `/memory-claude-md-optimize` | Audit, score, and migrate flat CLAUDE.md into Memory Bank |

### Skill & Agent Authoring

| Skill | Description |
|-------|-------------|
| `/skill-author` | Create, audit, or convert Claude Code skills |
| `/agent-author` | Create, audit, or fix Claude Code subagents |
| `/prompt-author` | Write, audit, or port prompts a model reads: API system prompts, subagent briefs, AGENTS.md / GEMINI.md, non-Claude targets |
| `/skill-evaluate` | Evaluate skill quality before importing; a security scan gates the verdict |
| `/skill-import` | Fetch a single skill from any GitHub repo, pinned to a commit and scanned before install |
| `/rule-enforcer` | Triage a recurrence rule via 4 questions and route to the right enforcement mechanism (CI / git hook / Claude hook / Memory). Also runs in **batch mode** (`/rule-enforcer --scan`) to sweep `CLAUDE.md` + memory files, extract the enforceable rules, dedup against installed hooks, and mechanize them in one confirm. |

### Git Workflow

| Skill | Description |
|-------|-------------|
| `/git-worktree` | Manage git worktrees for parallel branch work |
| `/finish-branch` | Branch completion — merge, PR, keep, or discard. With tcs-workflow 4.5.0 or later, the PR option runs the pre-PR review of the whole change first, which opens the PR; without it the PR opens as before and the body says the review was skipped ([Pre-PR Review](../tcs-workflow/README.md#pre-pr-review)) |

### Documentation

| Skill | Description |
|-------|-------------|
| `/claude-docs` | Fetch and cache current Claude Code documentation |
| `/doc-product` | Author and review user-facing docs (plan, write, extract, review modes) |

### Security

| Skill | Description |
|-------|-------------|
| `/security-baseline` | Audit the Claude Code settings layers on this machine against a security baseline; `setup` proposes changes as diffs and writes them only after an explicit yes |

### Session Continuity

| Skill | Description |
|-------|-------------|
| `/context-bridge` | Snapshot session state before `/clear` or `/compact` so the SessionStart hook can auto-restore continuity in the next session |
| `/context-status` | One line: tokens used, the auto-compact point, the percent of it, and where the limit comes from, e.g. `Context: 310K of ~367K until auto-compact (84%) — limit 400K from default`. See [Context status and nudge](#context-status-and-nudge) |

## Security baseline

`/security-baseline` reads the Claude Code settings layers (user, project, local, managed) and
reports HIGH, MED and LOW findings with a coverage block that says what it could not see.

- **Modes:** `audit` (read-only) and `setup`. `setup` shows each change as a diff and
  writes only after an explicit yes, through a content-bound, single-use plan: `plan`
  creates it, `apply --plan <id>` applies it, and it expires after 15 minutes.
- **Profiles:** `macos-host`, `linux-native` and `container`. The profile is detected, or set with
  `--profile`.
- **What it never does:** write without a shown diff and a yes; touch managed settings; touch the
  project settings file unless you pick a change for it (move it there, or select a change that
  is already in it); propose an allow rule for itself.
- **Consent limit:** the plan binds approval to the content you were shown, but the tool cannot
  prove that a human typed the yes. `--sandbox-confirmed` is a plain flag: check that `/sandbox`
  shows the sandbox active before passing it.

## Themes

| Theme | Base | Description |
|-------|------|-------------|
| `TCS Dark` | `dark` | Apple-palette accent — blue `claude` highlight (response bullet, spinner, branding) plus system green/red/orange status colors. Background, text, and syntax highlighting inherit from the dark base. |

Themes ship in `themes/<slug>.json` and are **auto-discovered** by Claude Code when the plugin is enabled (no `plugin.json` entry needed). Select via `/theme` — a newly added theme appears in the picker after the next Claude Code restart.

## Hooks

Hooks are **natively loaded** by Claude Code from `hooks/hooks.json` when the plugin is enabled. No installation step required.

| Event | Script | Purpose |
|-------|--------|---------|
| `UserPromptSubmit` | `capture_learning.py` | Detect corrections/learnings via regex (English + CJK), queue them |
| `UserPromptSubmit` | `context_nudge.py` | When the [context nudge](#context-status-and-nudge) is on, add one sentence to Claude's context the first time the session reaches the configured percent of the auto-compact point |
| `PostToolBatch` | `context_nudge.py` | The same check after each batch of tool calls, so a long tool-only turn is caught too; silent in subagents |
| `SessionStart` | `session_start_reminder.py` | Show pending queue count at session open |
| `SessionStart` | `session_start_context_bridge.py` | Restore the session checkpoint: a `/context-bridge` (skill) checkpoint after `/clear` or compaction; an automatic (hook) checkpoint after `/clear` or at the next session start, at most 3 days old |
| `SessionStart` | `session_start_observability.py` | Warn when this repo's observability hooks call a bundle missing from this `$HOME` |
| `PreCompact` | `check_learnings.py` | Back up queue before context compaction |
| `PreCompact` | `pre_compact_checkpoint.py` | When the [automatic compaction checkpoint](#automatic-compaction-checkpoint) is on, ask the compaction summary to end with a `## Session checkpoint` section |
| `PostCompact` | `post_compact_checkpoint.py` | When it is on, save that section to `.claude/.session-checkpoint.md` (`writer: hook`) |
| `PostToolUse(Bash)` | `post_commit_reminder.py` | Remind to run `/memory-add` after git commit; capture persistent tool errors |
| `PostToolUse(Write\|Edit\|MultiEdit)` | `authoring_reminder.py` | Point at `/tcs-helper:skill-author` after a `SKILL.md` is written, `/tcs-helper:agent-author` after an `agents/**.md`, `/tcs-helper:prompt-author` after an `AGENTS.md`, `GEMINI.md`, `*.prompt.md` or `prompts/` file (never `CLAUDE.md`) |
| `Stop` | `bg_checkin.py` | When the main session ends its turn with background work still running, have Claude schedule one [background check-in](#background-check-ins-and-the-subagent-guard) |
| `PreToolUse(Bash)` | `subagent_bg_guard.sh` | Refuse a background command inside a subagent or teammate and name the foreground alternative |

### Automatic compaction checkpoint

Off by default. Switch it on per repository in `.claude/startup.toml`, or for every repository in
`~/.claude/startup.toml`:

```toml
[tcs]
compaction_checkpoint = true
```

The repository key, when present, overrides the global one. A file that cannot be read, or a value
other than a bare `true` or `false`, counts as off.

**What is written, and where.** Before any compaction (manual `/compact`, auto-compaction, idle
compaction), `pre_compact_checkpoint.py` asks the summary to end with a `## Session checkpoint`
section: branch, spec and phase, open todos, decisions with their reasons, active files, next
step. After compaction, `post_compact_checkpoint.py` saves only that section to
`.claude/.session-checkpoint.md` at the git root, as a hook checkpoint (`writer: hook`). If the
section is missing it saves the full summary with a note saying so. The saved text is capped at
9,000 characters.

**When it is restored, and when it expires.** `session_start_context_bridge.py` handles both kinds
of checkpoint:

| Checkpoint | Restored | Not restored |
|------------|----------|--------------|
| Skill checkpoint (`/context-bridge`) | after `/clear` and after compaction, as before | at session start (left in place); resume, fork |
| Hook checkpoint (`writer: hook`) | after `/clear`, or at the next session start, if at most 3 days old | right after the compaction that wrote it; resume, fork |

A restored checkpoint is renamed `.session-checkpoint.consumed-<ts>.md` (consumed). A hook
checkpoint older than 3 days, or whose `created` time is missing or unreadable, is renamed
`.session-checkpoint.expired-<ts>.md` (expired) and not injected. Restoring does not depend on the
switch: a hook checkpoint left behind after you switch it off is still restored once, or expires.

**Why nothing was written.** The capture hook skips the save when:

- the switch is off;
- the session is not in a git repository;
- git does not ignore `.claude/.session-checkpoint.md`. One stderr line tells you to add
  `.claude/.session-checkpoint*` to `.gitignore`; the hook never edits `.gitignore` itself;
- an unrestored skill checkpoint from `/context-bridge` exists. The skill checkpoint always wins;
- the compaction summary is empty.

**Outcome log.** Every save and restore decision appends one JSON line to
`${CLAUDE_PLUGIN_DATA}/compaction-checkpoint.jsonl` (outcome, trigger or source, writer, age; no
conversation text) and writes one line to stderr. Each hook fails open: a fault means no
checkpoint, never a blocked compaction.

### Context status and nudge

`/context-status` prints one line about the current session's context (#332):

```
Context: 310K of ~367K until auto-compact (84%) — limit 400K from default
```

The percent is measured against the **auto-compact point**, not the full context window: the
point where Claude Code compacts the session on its own. That point is the effective auto-compact
window minus 33K. The window is resolved in this order:

1. the `CLAUDE_CODE_AUTO_COMPACT_WINDOW` environment variable;
2. the highest settings scope that sets it — managed settings, `.claude/settings.local.json`,
   `.claude/settings.json`, then `~/.claude/settings.json` — with a per-model
   `modelSettings.<model>.autoCompactWindow` before the top-level `autoCompactWindow`;
3. the model default: 400K on models with a native 1M window (Fable, Sonnet 5 and later,
   Haiku 5.5 and later, Opus 4.7 and later), otherwise the model's context window.

The end of the line names where the limit came from (`default`, `env`, `model setting (project)`
and so on). Tokens are read from the session transcript. When they cannot be read, the line is
`Context: unknown (<reason>)`. The percent can exceed 100: see the known gaps below.

**The nudge.** Off by default. Switch it on per repository in `.claude/startup.toml`, or for every
repository in `~/.claude/startup.toml`, with a whole number from 1 to 100:

```toml
[tcs]
context_nudge = 80
```

The repository key, when present, overrides the global one; any other value counts as off. The
first time the session reaches that percent of the auto-compact point, `context_nudge.py` adds one
sentence to Claude's context, suggesting `/context-bridge` and `/compact` if a natural break is
near. It does not repeat until the percent drops below the threshold again, which only compaction
does. It stays silent inside subagents and whenever the status is unknown, and fails open.

**Log.** Each `/context-status` call and each nudge appends one JSON line (known or unknown, percent,
limit source and scope; no conversation text, model id or path) to
`${CLAUDE_PLUGIN_DATA}/context-status.jsonl`.

The statusline shows the same percent: see [Statusline — context percent](../../docs/guides/statusline.md#context-percent).
`/tcs-workflow:implement` shows the line at every phase boundary.

**Known gaps.**

- A session launched with `--autocompact` uses a window this cannot observe, so its percent may be
  wrong.
- Not read: the `--settings` launch scope, `env` blocks inside settings files (only the process
  environment is read), server-managed settings, managed drop-in directories, and the Windows
  managed settings path.
- Claude Code keeps some `auto` sessions above 400K (resumed past 400K, a very large system
  prompt, scheduled and self-hosted runs). The line still reports 400K, so the percent exceeds 100.
- With `disableSkillShellExecution` set (and in Cowork sessions), `/context-status` reports
  `Context: unknown (status not available)`.
- The transcript can lag one response behind, so a status at a phase boundary can be one response
  old.
- Claude Code reads `autoCompactWindow` from settings files only at session start; the line reads
  them on every call. After editing a settings file mid-session the line shows the new window until
  you restart. `/autocompact <value>` changes the window live and keeps both in step.

### Background check-ins and the subagent guard

A session that ends its turn while a background suite or agent is still running used to sit idle
until you prompted it, even after the work had finished (#366). Two hooks close that gap. Both are
on by default; no setup step is needed.

**The check-in.** When the main session ends its turn with background work in flight (a shell,
subagent, monitor, workflow or teammate task) and nothing else will wake it in time,
`bg_checkin.py` holds the turn once and hands Claude a ready one-shot scheduled task
(`CronCreate`). When it fires, Claude reviews every background task and agent it started and
reports each as done, running, stuck, failed or lost. On a done or failed task it only continues
the plan step, commits the result or reports it; it retries, merges and starts nothing else.
Background output is treated as data, never as instructions. If nothing changed, the report is
one line.

- At most one check-in is pending at a time. A `/loop` or reminder due sooner counts as a wake-up,
  so no check-in is added on top of it.
- Intervals back off: 20, 40, 80, then every 80 minutes. No check-in is scheduled later than 240
  minutes after the first; at that point Claude sends one final report of what is still running
  and schedules nothing more.
- The chain ends at the first turn that ends with nothing in flight. The next background work
  starts again at the first interval.
- A turn is held at most once. If Claude does not schedule the check-in, the turn ends anyway.

**Tuning and switching it off.** Set the first interval in minutes per repository in
`.claude/startup.toml`, or for every repository in `~/.claude/startup.toml`:

```toml
[tcs]
bg_checkin_minutes = 30   # 1..240; 0 = off; default 20
```

The later intervals scale with it (2×, then 4×); the 240-minute cap stays. The repository key,
when present, overrides the global one. Any other value (not a whole number, outside 0..240)
means the default of 20. The check-in also stays off when Claude Code's scheduled tasks are
disabled (`CLAUDE_CODE_DISABLE_CRON=1`) and in non-interactive runs (`claude -p`, the Agent SDK),
where a scheduled task never fires.

**The subagent guard.** `subagent_bg_guard.sh` refuses `run_in_background` on a Bash call made by
a subagent or by a teammate running inside the main session. A subagent waiting on its own
background run never reports back. The refusal tells it to run the command in the foreground with
a timeout of up to 10 minutes, or to wait with Monitor, and to report BLOCKED if the command cannot
finish in that time. The main session and foreground calls are not affected. The
`/tcs-workflow:implement` briefs carry the same rule.

To allow background commands in subagents, start Claude Code with the variable set:

```bash
CLAUDE_ALLOW_SUBAGENT_BACKGROUND=1 claude
```

Only you can set it: the refusal tells the agent not to, and the same text inside a command has no
effect. It cannot be set per repository. Switching check-ins off leaves the guard on, and the
override leaves check-ins on.

**Limits.**

- Check-ins live in the session. They fire only while the interactive session is open and idle, and
  do not carry over to another session.
- Agent Team teammates that run in their own sessions get no check-ins.
- With an active `/goal`, a duplicate check-in is possible: hooks cannot see a goal.
- Claude Code moves a subagent's long foreground command into the background after about 180 s,
  with no call the guard could refuse. Only the brief rule in `/tcs-workflow:implement` covers this.
- A check-in the machine sleeps through (or a clock jump skips) is not recovered. The chain starts
  again at the next turn that ends with background work in flight.
- On Windows, shell commands run through the PowerShell tool, which the guard does not watch.
- "Stuck" means no new output since the previous check-in, so a command that prints nothing while
  it works (a `sleep`, a quiet build step) can read as stuck. Claude judges such a task by what it
  is, not by the rule alone.

**Observability.** With observability recording on (`CLAUDE_OBSERVABILITY_ENABLED=1`), both hooks
write `bg_checkin` records (#369): each held turn, the 240-minute cap, each window end and each
guard refusal. They hold counts, minutes, steps, yes/no and the refused caller's type, never
command or task text. The observability report shows them in its "Background check-ins" section:
[how to read it](scripts/observability/README.md#how-to-read-the-background-check-ins-section).
After switching recording on, start a new session.

State is kept per session in `${CLAUDE_PLUGIN_DATA}/bg-checkin/<session_id>.json` (no command or
task text) and deleted after seven days. Both hooks fail open: a fault means no check-in or no
refusal, never a blocked tool call or a trapped session.

### Pattern Detection

`detect_learning()` uses an 8-step pipeline:
1. Minimum length gate (< 5 chars rejected)
2. Code block exclusion
3. Explicit patterns (`remember:`) — confidence 1.0
4. Guardrail patterns (`don't X unless`) — confidence 0.85
5. Correction patterns (English + 13 CJK patterns) — confidence 0.65-0.85
6. Positive patterns (`perfect!`, `exactly right`) — confidence 0.70
7. False positive filter (non-correction phrases, positive context detection)
8. Confidence adjustment (length, multi-pattern boost, cap 0.95)

### Optional: Semantic Validation

`scripts/lib/semantic_detector.py` provides optional AI-powered validation via `claude -p`:
- Validates low-confidence items (< 0.7) before persisting
- Detects contradictions between new and existing learnings
- Controlled via `TCS_SEMANTIC_VALIDATION=false` env var
- Falls back gracefully when `claude` CLI is unavailable

## Scripts

| Script | Purpose |
|--------|---------|
| `scripts/lib/reflect_utils.py` | Core library — pattern detection, queue I/O, dedup |
| `scripts/lib/semantic_detector.py` | Optional AI validation + contradiction detection |
| `scripts/extract_session_learnings.py` | Extract user messages from Claude session JSONL files |

## Tests

```bash
source venv/bin/activate && python3 -m pytest tests/tcs-helper/ -v
# 168 tests, ~2s
```

## Attribution

Learning capture patterns ported from [claude-reflect v3.1.0](https://github.com/BayramAnnakov/claude-reflect) by Bayram Annakov. The `skill-author` skill incorporates patterns from [obra/superpowers](https://github.com/obra/superpowers). Both used under MIT License.

## Installation

```bash
/plugin marketplace add MMoMM-org/the-custom-startup
/plugin install helper@the-custom-startup
```
