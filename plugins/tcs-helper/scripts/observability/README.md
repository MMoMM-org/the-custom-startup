# Observability of what loads and fires

This is a small, off-by-default recorder for four things Claude Code does that are otherwise
invisible from inside a session: which instruction files get loaded, which skills fire (called by
the model or typed as a slash command), which subagents get dispatched, and which git operations
that are not read-only run. It exists so a later question — "is anyone actually using this memory
file / skill / agent?" — has real data to answer from, instead of a guess.

It writes nothing anywhere unless you turn it on.

## The two switches

Both are environment variables and both default off. Where you set them decides whether this
feature is usable at all, so read the next section before the table.

### Where to put the switch

**Put it in the `env` block of `.claude/settings.local.json`.** That file is per repository and
untracked, so the choice is yours alone and cannot travel to anyone else:

```json
{
  "env": {
    "CLAUDE_OBSERVABILITY_ENABLED": "1"
  }
}
```

**Why `settings.local.json`, and not the plain `settings.json` this section used to name.**
`settings.json` is version-controlled in most of the repositories this feature has actually been
rolled out to, and every one of them has a remote — a switch set there would show up in a diff,
could be committed, and once pushed would silently start recording for anyone who clones the
repository next. `settings.local.json` is the untracked local layer: same `env` block, same effect
once the harness reads it, but nothing about the choice can leave your own machine. This is ADR-1
from spec-019's solution design, and it is also where the `observability-setup` skill's `install`
verb writes this switch for you (see "Setting this up automatically", below) — hand-editing the
file yourself is still a legitimate route, just aim it at the file that stays yours.

**Verified, not assumed (2026-09-08):** a value set this way does reach a hook the harness spawns —
checked by pointing `CLAUDE_OBSERVABILITY_DATA` at a scratch directory from the settings file alone
and confirming that the next instruction load wrote its record there instead of the usual path.
The change was also picked up in the running session, without a restart.

The alternative — exporting it in your shell profile, or typing
`CLAUDE_OBSERVABILITY_ENABLED=1 claude` at launch — works too, and is the right choice for a single
deliberate measurement session. It is the wrong choice for the question this feature exists to
answer. "Which of our instruction files and skills are actually used?" needs weeks of ordinary
sessions, and a switch you have to remember at every launch is a switch that is off. The
`settings.local.json` route is set once and then simply true.

Neither route weakens the safety property. Recording is still off until you take an explicit
action, and that action is editing your own configuration file — nothing a plugin update can do
for you.

| Variable | Effect |
|---|---|
| `CLAUDE_OBSERVABILITY_ENABLED=1` | Turns recording on at all. Unset (or anything other than `1`): nothing is recorded, no directory or file is ever created. |
| `CLAUDE_OBSERVABILITY_DETAIL=1` | Adds a handful of more sensitive fields to each record (see "What is recorded", below). **Has no effect unless `CLAUDE_OBSERVABILITY_ENABLED=1` is also set** — it is a second, independent affirmative step, not an upgrade you can flip on its own. |

Turning `ENABLED` off again does not delete anything already written — it just stops new records
from being added. See "How to delete it", below, for actually clearing the record.

## What this costs

Registering a hook is not free even when it records nothing. On macOS, a registered hook costs
roughly **3–5 ms per matching event** whether or not `CLAUDE_OBSERVABILITY_ENABLED` is set — this
is measured on macOS specifically, not Linux (see the wrapper's own, considerably more detailed
Linux/macOS split under "Caveats, stated plainly", far below, for a tool that measures one hook
in isolation rather than the fleet of registered hooks this figure describes).

**This is a platform floor, not something this design got wrong, and two obvious fixes were tried
and refuted** (spec-018 README, Decisions Log, 2026-09-07): shrinking the hook script and moving
its early-exit check earlier both changed nothing measurable. The cost is macOS running a
code-signature check on every `exec`, before the script's own body ever runs at all — a script
whose entire body is `exec "$@"` already pays it, and Linux does not pay it at all. This design
cannot reduce that floor; it can only decide where to spend it, which is why "Registering the
hooks" (below) wires up only the four events this recorder actually needs, and why the report of
which repositories to register it in (see "Setting this up automatically", below) names them
explicitly rather than matching everything.

`PreToolUse` matches `Skill|Agent|Bash`, so that floor is paid on every Bash call. A Bash call whose
command does not contain `git` leaves `log_tool.sh` after one `cat`, before any library is loaded.

## Where the record lives

One file per repository, named `events.jsonl`, one JSON object per line (JSONL — newline-delimited
JSON). It lives **outside this repository's working tree**, so `git add -A` cannot reach it and it
never ends up in a commit or a diff by accident.

**Two shapes, because `$HOME` is not always the same directory.** Both use the same formula —
`$HOME` plus a fixed suffix built from `<repo-name>`, this repository's git toplevel basename — but
which `$HOME` applies depends on where the session that wrote the record actually ran:

- **Worked on the host**, where `$HOME` is your ordinary home directory:
  ```
  $HOME/.claude/plugins/data/observability-<repo-name>/observability/events.jsonl
  ```
- **Worked inside a container** with its own `$HOME` (for example, a repository's
  `claude-docker-home` mount), the identical formula applies against the *container's* `$HOME` —
  a different filesystem location, same suffix:
  ```
  <container's $HOME>/.claude/plugins/data/observability-<repo-name>/observability/events.jsonl
  ```

`<repo-name>` is the git toplevel's basename in both cases, so the `repo` field inside every record
is the same either way — that is what makes these one source with two record locations, not two
unrelated sources. A repository worked in both places has **two** record files, and reading only
one of them under-counts: whichever environment you didn't check looks silent, even while it is
actually recording. See "Watching several repositories at once" (below) for the config that reports
both locations together instead of one at a time.

`<repo-name>` is this repository's directory name (its git toplevel's basename) — for this repo,
that resolves to `$HOME/.claude/plugins/data/observability-the-custom-startup/observability/events.jsonl`
on the host.

If you ever need the exact path without doing that arithmetic by hand, run `selfcheck.sh` (below)
— it prints it as the first thing it does, whether or not recording is on, for whichever `$HOME`
the session running it actually has.

You can override where it lives entirely by setting `CLAUDE_OBSERVABILITY_DATA` to a directory of
your choosing; the file then lives at `<that directory>/observability/events.jsonl`. Ordinary use
does not need this — it exists mainly so tests can point recording at an isolated, disposable
directory.

The file rotates once it passes roughly 1 MB: the current file becomes `events.jsonl.1`, the
previous `.1` becomes `.2`, the previous `.2` becomes `.3`, and anything older than that is
discarded. There is never an `events.jsonl.4` or beyond.

## How to read it

It's plain JSONL — one JSON object per line, readable with anything that reads JSON lines. A few
ways, from simplest to most capable:

```bash
# Print it as-is (each line is already a complete, readable JSON object):
cat "$HOME/.claude/plugins/data/observability-the-custom-startup/observability/events.jsonl"

# Pretty-print each line, if you have jq:
jq . "$HOME/.claude/plugins/data/observability-the-custom-startup/observability/events.jsonl"

# Filter to just skill firings:
jq 'select(.kind == "skill")' "$HOME/.claude/plugins/data/observability-the-custom-startup/observability/events.jsonl"
```

Every line carries four fields no matter what kind of event it is — `ts` (UTC timestamp), `kind`
(what happened — `instruction`, `skill`, `dispatch`, `agent`, `git`, `bg_checkin`, `state`, or
`hook`), `session` (the session it happened in), and `repo` (this repo's name, never an absolute
path) — plus a handful of fields specific to that `kind`. A line may also carry `"truncated":true`
if one of its fields was cut down to the 256-byte-per-field limit.

### The fields each kind carries

The wrapper's `kind: hook` record is enumerated separately, under "Privacy: what is, and is not, in
that record". These are the others:

| `kind` | Fields beyond the four common ones |
|---|---|
| `instruction` | `path` (relative to this repo, or a bare filename when the file lives outside it), `scope` (the payload's `memory_type` — `Project` or `User`), `reason` (`session_start`, `include`, `nested_traversal` or `path_glob_match`), and `bytes` (the loaded file's size as a quoted string, absent when it could not be measured). Plus exactly one of `parent` (when `reason` is `include`) or `trigger` (when it is `path_glob_match`) — never both, and neither on any other reason. |
| `skill` | `skill` — the skill's name, e.g. `tcs-workflow:verify` — and `route`: `tool` (a `Skill` tool call) or `typed` (a slash command; `skill` is then the command name). A typed record also carries `args_present` (`yes`/`no` — never the arguments) and `source` (the command's source, e.g. `plugin`). A record written before spec 021 has no `route` and is read as `tool`. |
| `dispatch` | One per `Agent` tool call: `subagent_type` (the agent's type), `name` (the spawn name, `""` when none was given), `tool_use_id`, and `caller` — `main`, or `subagent` with `caller_agent_type` and `caller_agent_id`. Never the prompt; the description only as `detail:description`, with `DETAIL` on. |
| `agent` | `agent_type` (the subagent type, qualified, e.g. `tcs-workflow:code-quality-reviewer`; for a caller-named ad-hoc agent it is that caller-supplied name, which matches no shipped entry on purpose) and `agent_id` (the harness's identifier for that one dispatch). |
| `git` | One per git invocation that is not read-only: `subcommand` (a git command name, or `?` when unknown, an alias or undeterminable), `action` (a sub-verb from a closed list, e.g. `stash drop`, else `""`), `flags` (flag names only — `-mX` is `-m`, `--o=X` is `--o`; `(executor)` when the command ran through `bash -c` or `eval`; `(oversize)`, with subcommand `?`, when the command was longer than the 4096-byte parse cap), `overrides` (the `CLAUDE_ALLOW_*` names assigned `=1` in that clause), `override_first` (the override in first position of the whole command, so every record of that command carries it), the same caller fields as `dispatch`, and `tool_use_id`. Never values, paths, messages, URLs or the command line. Among the invocations not recognised, and so not recorded: git behind `xargs`, `find -exec`, a script file, or a wrapper other than `env sudo time nice timeout nohup exec command`. |
| `bg_checkin` | One per background check-in event, written by tcs-helper's check-in `Stop` hook (`bg_checkin.py`) and its subagent guard (`subagent_bg_guard.sh`). `event` says which, and the other fields follow it: `armed` (a turn was held for a check-in) with `step` (1 for the first check-in of a window), `interval_min` (minutes until it fires) and `tasks_shell`, `tasks_subagent`, `tasks_other` (background tasks in flight, by type); `capped` (the 240-minute cap was reached and a final report requested) with `tasks_running` and `window_min`; `window_end` (the first stop with nothing in flight) with `last_step`, `capped` (`yes`/`no`) and `window_min`, absent when the window's start is unknown; `guard_refused` (the guard refused a background command) with `caller_type` (the subagent's type if it matches `[A-Za-z0-9_:.-]{1,64}`, else `unknown`). Numbers are written as strings of digits. The report ignores a value that is not 1 to 9 digits; the record still counts. Never command, task or prompt text, cron text, ids or paths. |
| `state` | `enabled` and `detail` (each switch as it stood at that moment) and `note`, which carries the self-check's probe nonce — that nonce is the whole mechanism by which the check confirms *this* run's write landed rather than some earlier one's. |

Every one of those is a name, a reason, a size, a count or a switch position. None of them is a
file's contents, a command line, or an absolute path.

### Is it actually working right now?

Run the self-check script — it answers "is this actually recording?" honestly, including the case
that's easy to get wrong: an empty log with recording turned on is not the same thing as recording
being off, and this script says which one you're looking at rather than guessing from whether a
file happens to exist yet.

```bash
plugins/tcs-helper/scripts/observability/selfcheck.sh
```

It prints whether each switch is on, the record's path, and whether recording is confirmed working
(it proves this by writing a small check-in record and reading it back — not by assuming success).
Exit status is `0` when recording is off (a choice) or confirmed working, and `1` when it's turned
on but genuinely cannot write (for example, an unwritable directory) — so `selfcheck.sh || echo
"observability is broken"` is a reasonable thing to put in a script.

Running it while recording is on adds one more line to the log, of `kind: state` — that's the
check-in record itself, and it's the mechanism the script uses to prove writing actually works,
not an accident.

## How to read the coverage figure

`report.py` prints a line like `Coverage: 13/84 fired.` and a list headed *"Never fired -- unused,
not missing"*. Both are narrower claims than they look. None of the points below is a defect; each
is a property of where the record comes from.

**Typed skills count only from spec 021's registration on.** A typed `/plugin:skill-name` makes no
tool call; it is recorded through `UserPromptExpansion` as a `skill` record with `route: typed`.
Both routes count toward the skill, and the report shows the split under *"Fired skills by route
(record counts; tool = Skill tool call, typed = slash command)"*, one line per fired skill such as
`tcs-issues:issue [skill]: tool=2, typed=1`. A typed record credits an entry only by its exact
qualified name: a project or personal command such as `/test` arrives as the bare `test`, never
counts, and is listed as not in the inventory. Records from before the repository's registration
was brought forward (see "Setting this up automatically") hold no typed route, so for that period
"never fired" still cannot tell *unused* apart from *only ever typed*.

**A subagent given a `name:` is credited through its dispatch.** `SubagentStart`'s `agent_type`
carries the agent's *name* when one was given, not its type. The `dispatch` record written for the
same `Agent` tool call carries both, so the report credits the dispatch's `subagent_type`, and an
`agent` record naming that dispatch's spawn name in the same session adds nothing. An `agent`
record that names neither an inventory entry, a built-in agent type (`general-purpose`, `Explore`,
`Plan`, `statusline-setup`, `claude-code-guide`, `fork`) nor a dispatched type is listed under
*"N agent record(s) named neither an inventory entry, a built-in agent type nor a dispatched type
-- uncreditable (may be a spawn name); not counted"*. These are typically records written before
dispatch recording, or a spawn whose dispatch record is missing. Built-in types are listed with
the names *"not found in this inventory at all"*, not as uncreditable.

**A per-source gap is an absence of records.** The per-source detail says an entry is *absent from
that source's records*, never that it did not run there. Both effects above hit the per-source
figure harder than the union, because the union only needs an entry to fire once, anywhere, under
its own name.

What the figure *does* support, stated the way it should be quoted:

> Of 84 shipped skills and agents, 13 left a record naming them, across four repositories over the
> collection period. The other 71 left none.

What it does not support is "71 of our skills are unused": a record missing is not a run missing.
For any part of the period before the typed route was recorded, a user-invocable skill with no
record may still have been typed.

## How to read the git section

Each source's section lists its `git` records under *"Git operations (N record(s), grouped by
session, then caller)"*: per session, per caller (`main`, or the subagent's
`<caller_agent_type> <caller_agent_id>`), one line per distinct operation, e.g.

```
  session 058f9767-…:
    main:
      push -- flags: --force; overrides: CLAUDE_ALLOW_FORCE_PUSH (first position)
      commit -- flags: -m (3 records)
```

The subcommand is followed by the action when there is one (`stash drop`). `(executor)` and
`(oversize)` are shown as they were recorded, and `[truncated]` marks a record with a field cut at
256 bytes. An override that stands in first position of the whole command but was set on another
clause is shown as `(first position, on another clause)`. With several sources, each keeps its own
list; git records are never pooled across sources.

A source with no git records says *"no git activity was recorded. That is not proof none
happened"*: read-only commands are never recorded, some invocations are not recognised, and a
session whose `PreToolUse` registration does not cover `Bash` records none.

## How to read the Background check-ins section

Each source's section has one block for its `bg_checkin` records, e.g.

```
Background check-ins: 5 arm(s), 1 cap hit(s), 3 window end(s), 2 guard refusal(s)
  arms by step: 1: 3, 2: 2
  window length (minutes to the first stop with nothing running): median 25, longest 240
  guard refusals by caller: tcs-team:the-developer:build-feature: 2
  (a window length is the time to the first stop with nothing running, not the end of the work)
  (refusals are not recorded while CLAUDE_ALLOW_SUBAGENT_BACKGROUND=1 is set)
```

- **The first line** counts records: `armed` records as arms, `capped` records as cap hits,
  `window_end` records as window ends, and `guard_refused` records as guard refusals. A cap hit is
  counted from `capped` records only, so a window end with `capped=yes` is not counted twice.
- **Arms by step** shows how often each check-in step was reached: step 1 is the first check-in of
  a window, step 2 the second, and so on. Many arms at step 1 and few later means most background
  work finished before the second check-in.
- **Window length** is the median and the longest `window_min` of the window ends. A window starts
  at the first held turn and ends at the first stop with nothing running. That stop can come long
  after the work finished, if nobody prompted the session, so the length is not how long the work
  took. A window end without a known start has no length; it still counts on the first line.
- **Guard refusals by caller** lists the subagent types the guard refused, most first. A type that
  does not match the guard's allow-list is shown as `unknown`.
- **The two notes** are always printed. The first is the window-length caveat above. The second:
  while you run Claude Code with `CLAUDE_ALLOW_SUBAGENT_BACKGROUND=1`, the guard refuses nothing,
  so it records nothing.

A source with no `bg_checkin` record says *"Background check-ins: none recorded. That is not proof
none happened -- recording may be off or check-ins did not arm."* Check-ins do not arm when the
check-in is switched off (`bg_checkin_minutes = 0`), in non-interactive runs (`claude -p`, the
Agent SDK), or when no turn ended with background work in flight.

After switching recording on, start a new session. Both hooks read `CLAUDE_OBSERVABILITY_ENABLED`
from the hook environment, and whether `/reload-plugins` refreshes that environment is not
documented. A new session is the safe path.

## What is recorded, and what is deliberately not

By default (`DETAIL` off), each record keeps only what is needed to know *that* something loaded or
fired, and roughly what it was — never its content:

- **Kept:** which instruction file loaded and why, which skill or agent ran, file paths (made
  relative to this repo, or reduced to just a filename if outside it), the size of a loaded file,
  and — for a git operation — only names: subcommand, action, flag names and override names, never
  values or the command line. Other Bash calls are not recorded at all. A background check-in keeps
  only counts, minutes, steps, yes/no and the refused caller's type.
- **Dropped:** command-line arguments, file contents, the full text of any Write/Edit change,
  `transcript_path`, your absolute home-directory path, and any prompt or response text.

Setting `CLAUDE_OBSERVABILITY_DETAIL=1` (on top of `ENABLED=1`) adds the dropped fields back in.
Turn it on only when you specifically need that level of detail, and turn it back off afterward —
it is the one switch that can put sensitive command lines or file contents into the log.

## How to delete it

There's no special command for this — it's an ordinary file. Stop recording first if you don't want
more lines added while you're doing this (`unset CLAUDE_OBSERVABILITY_ENABLED` or set it to
anything other than `1`), then remove the file or the whole per-repo directory:

```bash
# Just the log (rotated backups included):
rm -f "$HOME/.claude/plugins/data/observability-the-custom-startup/observability/events.jsonl"*

# Or the whole per-repo data directory:
rm -rf "$HOME/.claude/plugins/data/observability-the-custom-startup"
```

Nothing else in the repository references this directory, and it was never part of the git working
tree, so deleting it cannot break anything else.

## Registering the hooks

This is the by-hand route. Most repositories should use the `observability-setup` skill instead
(see "Setting this up automatically", below) — it does exactly what this section describes, plus
the checks a hand edit cannot perform on itself, like whether version control actually ignores
what it is about to write. Read this section anyway if you want to understand what that skill is
doing, or if you're registering somewhere the skill can't reach.

The recorder only sees anything once the four hooks below are registered in **this repository's
own** `.claude/settings.local.json` (not a plugin's `hooks.json`, and not the shared
`.claude/settings.json` — see the caveat right after the snippet for why `$CLAUDE_PROJECT_DIR`
matters, and "Where to put the switch," above, for why the *local* layer specifically). Merge this
into the `"hooks"` object of that file, alongside anything already there for the same event names:

```json
{
  "hooks": {
    "InstructionsLoaded": [
      {
        "matcher": "",
        "hooks": [
          {
            "type": "command",
            "command": "\"$CLAUDE_PROJECT_DIR/plugins/tcs-helper/scripts/observability/log_instructions.sh\""
          }
        ]
      }
    ],
    "PreToolUse": [
      {
        "matcher": "Skill|Agent|Bash",
        "hooks": [
          {
            "type": "command",
            "command": "\"$CLAUDE_PROJECT_DIR/plugins/tcs-helper/scripts/observability/log_tool.sh\""
          }
        ]
      }
    ],
    "SubagentStart": [
      {
        "matcher": "",
        "hooks": [
          {
            "type": "command",
            "command": "\"$CLAUDE_PROJECT_DIR/plugins/tcs-helper/scripts/observability/log_agent.sh\""
          }
        ]
      }
    ],
    "UserPromptExpansion": [
      {
        "matcher": "",
        "hooks": [
          {
            "type": "command",
            "command": "\"$CLAUDE_PROJECT_DIR/plugins/tcs-helper/scripts/observability/log_expansion.sh\""
          }
        ]
      }
    ]
  }
}
```

`InstructionsLoaded`'s matcher is not a tool name — for this event, the *load reason*
(`session_start`, `compact`, `include`, and so on) doubles as the matcher, so an empty string here
means "every load, regardless of reason," which is what this recorder wants. `PreToolUse`'s matcher
of `Skill|Agent|Bash` means this hook fires for those three tools only; `log_tool.sh` records a
`Skill` call as `skill`, an `Agent` call as `dispatch`, and a Bash call only when it runs git.
`SubagentStart` and `UserPromptExpansion` take no matcher here, hence the empty string; for
`UserPromptExpansion`, `log_expansion.sh` records only slash commands.

The `observability-setup` skill writes the same four entries with the command
`"$HOME/.claude/observability/<script>"` instead, pointing at the bundle it installs. It recognises
only that path as its own: a hand-made entry under one of these event names that points elsewhere is
a foreign hook to it, and `install` stops rather than touch it.

**Why `$CLAUDE_PROJECT_DIR`, not `$CLAUDE_PLUGIN_ROOT`.** A hook registered by a *plugin's own*
`hooks.json` gets `$CLAUDE_PLUGIN_ROOT` set for it automatically. A hook registered in a
*repository's own* `.claude/settings.local.json` — which is what these four are — does **not**; that
variable simply isn't set at invocation time for this kind of registration. `$CLAUDE_PROJECT_DIR`
(or a plain absolute path) is what actually resolves regardless of the current working directory at
the moment the hook fires.

**A caveat worth knowing before you register `InstructionsLoaded` in particular.** Claude Code only
does its eager instruction-loading bookkeeping at all when *some* `InstructionsLoaded` hook is
registered — with none registered, it skips that work entirely. Registering the hook above switches
that bookkeeping on, as a fixed cost of registration, independent of whether `CLAUDE_OBSERVABILITY_ENABLED`
is set. In other words: recording being off means no *records* are written, not that the hook costs
nothing to have registered at all. If that eager-load cost matters to you and you are not currently
recording, the honest move is to not register the `InstructionsLoaded` hook until you actually want
to turn recording on.

## Setting this up automatically: the observability-setup skill

There's a companion skill, `observability-setup`, backed by a dispatcher script at
`plugins/tcs-helper/skills/observability-setup/lib/setup.sh`. It does everything "Registering the
hooks" (above) walks through by hand, plus one thing a hand edit cannot check for itself: whether
version control actually ignores what it is about to write. The skill documents the owner-only
permissions `install` applies to existing record files, including under `CLAUDE_OBSERVABILITY_DATA`.

Three verbs, each taking `--target <path>` (the repository, or a subdirectory of one, to act on):

| Verb | Does |
|---|---|
| `install` | installs the script bundle into `$HOME/.claude/observability/` and registers the four hooks and the `CLAUDE_OBSERVABILITY_ENABLED` switch in the target's `.claude/settings.local.json` |
| `remove` | takes this feature's own entries back out of that file |
| `status` | reports whether the target is recording, configured but silent, or not configured at all — plus whether the installed script bundle is current |

`install` and `remove` write nothing by default: they print the plan and stop there. Only `--yes`
actually applies it (and `--plan` forces the report-only behaviour even with `--yes`, for scripting
a dry run). That plan-first shape stands in for a confirmation prompt — the skill that drives this
script shows the plan and waits for an explicit `y`/`yes` before it ever passes `--yes` through.

A few things worth knowing before running it:

- **A target with a foreign hook under one of these four event names is stopped, not failed.** If
  something else already owns an entry under `InstructionsLoaded`, `PreToolUse`, `SubagentStart` or
  `UserPromptExpansion` in the target's local settings — regardless of that entry's own matcher —
  `install` exits `0`, changes nothing, and says so. In a target this feature already registered, a
  foreign hook does not stop `install`; one under an event whose entry is missing or outdated is
  named in the `OURS-INCOMPLETE` line. A foreign hook under any *other* event name is not a conflict at all
  and does not stop anything. Either way, this feature will never overwrite another tool's
  registration or merge into it by force.
- **A target whose version control does not ignore every path this feature would write is
  refused.** Before writing anything, `install` checks that `.claude/settings.local.json` (and its
  backup, and its lock file) are actually git-ignored in the target repository — checked, never
  assumed. If any of them are not, it refuses and writes nothing, naming exactly which path failed.
- **`remove` takes out only what this feature itself registered, and it never deletes a record.**
  Stopping recording and discarding what was already recorded are two separate acts; `remove` only
  ever performs the first. Use "How to delete it" (above) if discarding records is what you
  actually want.
- **After updating the plugin, re-run `install` in every registered repository.** One run replaces
  outdated entries, adds missing ones, and leaves other entries and any foreign ones alone. The
  `OURS-INCOMPLETE` reading and what it means: see the `observability-setup` skill.

## Watching several repositories at once: the locations config

`scripts/observability/report.py`, run with no arguments, reads a locations config at
`.claude/observability-sources.toml` in this repository and reports every listed repository side by
side instead of just this one. The file is never committed — `.claude/` is gitignored wholesale
here — so the names and paths inside it can be real without ever reaching a diff. The example below
uses placeholder names for exactly that reason: put your own repositories in the real, gitignored
file, never in this README.

```toml
# .claude/observability-sources.toml -- never committed
[[source]]
label     = "repo-one"
repo_root = "/abs/path/to/repo-one"
# no `homes` -- the real $HOME applies

[[source]]
label     = "repo-two"
repo_root = "/abs/path/to/repo-two"
homes     = ["/abs/path/to/repo-two/claude-docker-home", "~"]
```

- `label` — what the report prints for this source.
- `repo_root` — the repository's path; also the root the instruction-inventory walk uses for it.
- `homes` — optional. Each entry is a `$HOME` this repository has actually been worked from — see
  "Where the record lives" (above) for why a repository worked in both a container and the host
  needs both listed.

**`homes` replaces the default `$HOME`; it does not add to it.** Omit it, and the report looks
under the real `$HOME` (the ordinary case). List it, and the report looks *only* at what you
listed — the real `$HOME` is no longer checked unless you name it too (as `"~"` in the `repo-two`
example above). A repository worked in both a container and the host that lists only the
container's home has the report look only there: the host's records sit unread, and the source
reports its recording state as `UNKNOWN` even though it is actually recording — just in the
location the config didn't name. This is not a hypothetical: it caught the rollout itself. List
every home a repository has actually been worked from, or the report will confidently tell you the
wrong thing.

Listing two or more homes also turns on a per-home breakdown beneath the source's headline
verdict — one line per configured home, not just the merged answer. That is what makes a home that
quietly stopped recording visible, rather than absorbed into an otherwise-healthy headline (the
headline itself reads "recording" if *any* home is; with only one home listed there is nothing a
sub-line would add, so none renders).

**`repo_root` basenames must be unique across every source in the file.** The record file's
directory name and the `repo` field inside every record it holds are both built from `repo_root`'s
basename alone, never its full path — two sources whose paths differ but share a basename would
write to the same record file and be reported under the same `repo` value, indistinguishably. The
config loader rejects a file that does this at load time, rather than let it quietly corrupt the
split.

## Denials

Claude Code writes no event when a hook denies a tool call, when a rule blocks it, or when you
answer "no" to a permission prompt. The only trace is the session transcript: an error tool result
whose text is the deny message. The denials section reads those results and counts them per
category, per hook rule, per week and per main-session or subagent, so you can see which rules fire
most and whether a rule change helped.

### Turn it on

It is off by default. Add `denials = true` to a source in `.claude/observability-sources.toml`:

```toml
[[source]]
label     = "repo-one"
repo_root = "/abs/path/to/repo-one"
denials   = true
```

An absent key means off. Anything other than `true` or `false` is a config error, reported at load
time. A source without it prints one line saying the section is not enabled and how to enable it.
Each source gets its own section; nothing is pooled across repositories.

### What each category means

Every denial is counted under one category. Confidence says how sure the match is that the text
really came from that mechanism.

| Category | What it is | Owner | Confidence |
|---|---|---|---|
| `hook deny` | A hook refused the tool call | the hook, as `<plugin>/<hook>` | high for the TCS hooks, medium for `external:` |
| `classifier block` | The auto mode classifier refused it; the reason category (such as `Data Exfiltration`) is kept | Claude Code | high |
| `safety check` | A built-in Claude Code safety check refused the command | Claude Code | high |
| `permission denied` | A permission rule refused the tool | Claude Code | medium |
| `worktree isolation` | An agent or session isolated in a worktree tried to leave it | Claude Code | high |
| `prompt rejected` | You answered "no" to a permission prompt. Rejecting `AskUserQuestion` or `ExitPlanMode` is answering a question, not stopping an action, and is not counted | you | high |
| `sandbox: filesystem` | Text such as "Operation not permitted" or "Read-only file system" | the sandbox, probably | low |
| `sandbox: network` | A proxy `CONNECT ... 403` | the sandbox, probably | low |

Hook owners the report knows: `tcs-git-helpers/block-bad-git-ops` (counted per rule, such as
`RESET_HARD`), `tcs-git-helpers/pre-edit-branch-check`, `tcs-git-helpers/protect-git-internals`,
`tcs-git-helpers/worktree-exit-guard`, `tcs-patterns/block-eslint-disable`,
`tcs-issues/require-issue-comments` and `tcs-helper/subagent_bg_guard`. Two hooks that are not
from this repository are shown as `external: dangerous flag` and `external: critical rm`; those
labels are fixed strings chosen here, not the hook's real name.

A hook deny whose text matches no known opening is kept as `unattributed` under `hook deny`, not
dropped. A rising `unattributed` count means a hook changed its wording or a new hook appeared;
the report cannot say which.

The two sandbox categories are low confidence because the text is generic. A normal file error
outside any sandbox can read the same, so treat these counts as an upper bound.

### What it cannot see

- Settings deny rules.
- A "no" to a hook's ask prompt as its own kind; it is counted as `prompt rejected`.
- Denials in sessions whose transcripts were removed.
- Sandbox blocks that surface as no tool error.

An empty result is not proof that nothing was denied; it only means nothing observable was found.

### Privacy

The section reads only your local session transcripts and the local override log. It never prints
command text, tool input or message text. It prints fixed category labels and identifiers parsed
from the message (a rule name, a classifier reason category) and only when they have the expected
shape; anything else shows as `(unrecognised)`. Nothing leaves the machine.

### Choose the period

By default the report covers the last 28 days. Two options change that, and they exclude each other:

```bash
python3 scripts/observability/report.py --denials-weeks 8
python3 scripts/observability/report.py --denials-since 2026-11-01
```

`--denials-weeks N` covers N calendar weeks, starting on a Monday (UTC) N-1 weeks before this
week's, so the last one is the current, partial week; `--denials-since YYYY-MM-DD` covers that day
(UTC) up to now. Weekly rows start on Monday and use UTC, so a denial late in the evening can land on the
next day's week locally. A week the period cuts into is marked partial.

### Known limits

- The transcript format is internal to Claude Code. The classification was checked against Claude
  Code 2.1.71 to 2.1.332. Transcripts from other versions are still read, the report lists those
  versions, and their denials may go unclassified.
- A transcript line that cannot be read is skipped and counted; the report shows the count.
- Override counts (how often you used a `CLAUDE_ALLOW_*` switch to get past a rule) come only from
  the current `overrides.jsonl`. The rotated `overrides.jsonl.1` to `.3` are not read, so a long
  period can undercount them.
- The override log directory is named after the repository folder. Two repositories with the same
  folder name share one log, and their overrides are counted for both.
- The same naming applies inside a git worktree. When a git hook records an override there, the
  log is named after the worktree folder, not the main repository, and the report does not count it.

## Investigating one slow hook: `timed-wrapper.sh`

The adapters above answer "did X load/fire" questions. They cannot answer "which specific hook
is slow" — and neither can the harness's own telemetry. The spec's README (its T1.4 section) measured
six hook configurations directly and found per-hook duration is not recoverable from configuration
alone: hooks sharing one `(event, matcher)` pair collapse into a single measurement group no matter
how many distinct matcher strings are registered, and hooks within a group run in parallel, so
subtracting the group total does not recover an individual hook's duration either.

`timed-wrapper.sh` exists to answer that one question directly, by standing in for the real hook
command while you investigate. It is not meant to stay installed — put it in place for the duration
of one investigation, read what it wrote, then take it back out (see "How to remove it", below).

### How to install it

Wrap the real hook command in this repository's own `.claude/settings.local.json` — the same file
the "Registering the hooks" snippet above uses, and for the same two reasons: a repo's own
registration gets no `$CLAUDE_PLUGIN_ROOT`, and the local layer is the one nobody else's clone can
ever pick up (ADR-1, "Where to put the switch," above). Say you want to know whether a
`PreToolUse`/`Bash` hook at
`/abs/path/to/real-hook.sh` is the slow one:

```json
{
  "hooks": {
    "PreToolUse": [
      {
        "matcher": "Bash",
        "hooks": [
          {
            "type": "command",
            "command": "\"$CLAUDE_PROJECT_DIR/plugins/tcs-helper/scripts/observability/timed-wrapper.sh\" --event PreToolUse --matcher Bash -- /abs/path/to/real-hook.sh"
          }
        ]
      }
    ]
  }
}
```

The CLI shape is fixed: `timed-wrapper.sh --event <hook_event> --matcher <matcher> -- <real hook
command> [args...]`. `--event` and `--matcher` are what label the resulting record, and they arrive as
command-line arguments — never read from the hook's own payload — because the wrapper must never
touch stdin at all: a hook's JSON payload arrives there, and consuming any of it would silently hand
the wrapped command an empty payload for as long as the wrapper stayed installed. Everything after
`--` is the real hook command, run exactly as it would have run directly, with its own stdin, stdout,
stderr and exit status passed through unchanged.

Recording also needs `CLAUDE_OBSERVABILITY_ENABLED=1` set, the same switch the adapters use —
without it, the wrapper runs the real hook command transparently and writes nothing.

### What it records, and where

Each invocation writes one `kind: hook` record, carrying the four common fields "Where the record
lives" and "How to read it" (above) already describe — `ts`, `kind`, `session`, `repo` — plus:

| Field | Value |
|---|---|
| `hook_event` | whatever you passed to `--event` |
| `matcher` | whatever you passed to `--matcher` |
| `ms` | the wrapped command's own wall-clock duration, in whole milliseconds (an integer string, e.g. `"504"` for roughly half a second) |
| `exit` | the wrapped command's own exit status |
| `scope_note` | always `single` — see below |

It lands in the same `events.jsonl` everything else in this recorder writes to, at the path "Where
the record lives" describes, with the same rotation and the same `CLAUDE_OBSERVABILITY_DATA`
override. There is no separate file for wrapper records.

### Privacy: what is, and is not, in that record

Everything this records stays on this machine: the record is a line appended to a file under your
home directory, and nothing about it is transmitted anywhere. What the record does **not** contain —
the real hook command's own command line, any of its arguments, or anything from the hook payload
(the wrapper never reads that payload; see "How to install it"). Each hook record contains nine
fields: `ts` (UTC timestamp), `kind` (fixed as `"hook"`), `session` (the session identifier from
`$CLAUDE_CODE_SESSION_ID` — see "Caveats, stated plainly" below for its unverified status), `repo`
(the repository's directory name only, not its full path — deliberate redaction per the spec's R-3
rule), `hook_event` (from `--event`), `matcher` (from `--matcher`), `ms` (duration in whole milliseconds),
`exit` (exit status), and `scope_note` (always `"single"`). The only strings that come from what you
yourself typed are `hook_event` and `matcher`; all other fields are system-generated, measurements,
or fixed labels. Nothing is copied or inferred from the wrapped command. Every one of these claims
is checkable directly against `timed-wrapper.sh`'s own source: it contains no `read` and no
`cat` of stdin, and never touches file descriptor 0.

### `scope_note: single` — read this before trusting a number

Every record `timed-wrapper.sh` writes carries `scope_note: single`: the duration is one hook
invocation's own wall-clock time, not pooled with anything else. The record schema's `scope_note`
field also has a `batch` value in its enum, but this design never writes it — `batch` exists only as
a label for the harness's own aggregate `hook_execution_complete` figure, the number the T1.4 spike
found cannot be split into per-hook durations by configuration alone. If you ever see `batch`
attached to a duration, it describes several hooks' combined time, not one hook's; reading it as one
hook's own cost is exactly the misreading this whole mechanism exists to prevent, which is why every
duration in the report is labelled with which kind it is rather than left for you to guess.

### How to remove it

Edit `.claude/settings.local.json` again and put the original hook command back exactly where the wrapped
one was — that is the entire removal procedure. There is nothing else to undo: `timed-wrapper.sh` is
not a daemon, it installs nothing outside that one registration line, and it leaves no running
process or cached state behind. Once the registration is reverted, nothing of it remains anywhere in
the hook execution path. The only trace left behind is the records it already wrote while it was
installed — ordinary `kind: hook` lines in `events.jsonl`, no different in kind from the records the
adapters above write, and removed the same way (see "How to delete it").

### Caveats, stated plainly

- **`session` is verified (2026-09-08).** The `session` field comes from the
  `$CLAUDE_CODE_SESSION_ID` environment variable, not from the hook payload — the wrapper never
  reads the payload at all. This entry previously warned that two things about that variable were
  unconfirmed: whether it reaches a hook the harness itself spawns, and whether its value matches
  the payload's own `session_id`. Both are now confirmed, by one observation rather than by
  argument. With the wrapper registered on `InstructionsLoaded`, a real hook run produced these two
  lines at the same timestamp — the wrapped adapter's record, whose session comes from the payload,
  and the wrapper's own, whose session comes from the variable:

  ```
  {"ts":"2026-09-08T07:59:22Z","kind":"instruction","session":"058f9767-…","path":"docs/CLAUDE.md",…}
  {"ts":"2026-09-08T07:59:22Z","kind":"hook","session":"058f9767-…","hook_event":"InstructionsLoaded",…}
  ```

  One event, two independent sources, the same id. When the variable is absent the field is still
  left empty rather than filled with a guess, so such a hook record simply fails to join to that
  session's other records — it never silently joins to the wrong one.
- **Overhead is two different numbers, and only one of them is specific to this wrapper.** The
  wrapper's own marginal cost — what it adds on top of running the real hook directly — was measured
  at roughly 0.85 ms on Linux (aarch64), against this feature's 1 ms budget. That is not the same
  number as the cost of actually writing a record: using the same shared writer path this wrapper also
  calls, the measured end-to-end cost of writing one record (measured for an instruction-load event,
  in the same research pass) came out close to 13 ms — `solution.md`'s Quality Requirements section
  has the full breakdown.
- **On macOS the wrapper costs several times more, and the 1 ms budget is not reachable there at
  all.** Measured on Darwin arm64 under bash 3.2 (200–300 iterations per configuration): running the
  hook directly ~1.5 ms, wrapped with recording off ~4.5 ms, wrapped with recording on ~41 ms — so
  the wrapper adds roughly 3 ms with recording off and roughly 39.5 ms with it on, against Linux's
  0.24 ms and 12.2 ms.

  This is **not** something a smaller or better-ordered script fixes, and both of those were tested:
  stripping the file from 15 KB to 2 KB changed nothing, and hoisting the early exit to the second
  line made it slightly worse. The cost is spawning a shell interpreter at all — a script whose
  entire body is `exec "$@"` already costs ~4 ms — because macOS runs a code-signature check on every
  exec and Linux does not.

  What this means in practice: **on macOS, treat a wrapped hook's recorded duration as the hook's own
  time, not the wrapper's, and do not read small differences between wrapped hooks as meaningful.**
  The wrapper is still the right tool for finding a hook that takes *hundreds* of milliseconds, which
  is what it was built for. It is the wrong tool for telling a 2 ms hook from a 5 ms one on this
  platform.
