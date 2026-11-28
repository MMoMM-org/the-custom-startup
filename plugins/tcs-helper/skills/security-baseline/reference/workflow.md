# security-baseline: the setup loop in detail

Read at step 4 of [SKILL.md](../SKILL.md). The rules of SKILL.md hold here unchanged: every call
is `python3 -I -B "<cli>" <verb> …`, stdout is read only on exit code 0, and nothing is written
without a diff shown and an explicit yes given after it.

## The setup loop

| State | Reached by | What exists | Leaves by |
|---|---|---|---|
| Audited | `audit` | A report. Nothing was written | `plan` |
| Planned | `plan` | Diffs, a `plan_id`, a plan record that expires at `expires_at` | A choice (new `plan`, new `plan_id`); an explicit yes (`apply`); a no or silence (stop, nothing written) |
| Applied | `apply`, exit 0 | The files of `results` that say `written`, each with a backup | `audit` again |
| Refused | `plan` or `apply`, exit 3 | Nothing was written | "Recovery after exit 3" |

The CLI keeps nothing between two `plan` calls, and `apply` accepts only the id of a plan whose
record is still waiting. So the loop always ends the same way: the last diffs shown, then the
yes, then `apply` with the `plan_id` of exactly those diffs.

A `plan` after a completed `apply` selects no change that was written. It still lists what was
not: a change the developer deselected is proposed again, a removal that was not selected is
listed again, not selected, and `not_proposed` names every finding without a change and every
finding whose change another file overrides.

## Mapping the developer's choices

### What a change is

Each entry of `targets[].changes[]` is one addition or removal in one file:

- `id`: `<scope>:<pointer>:<8 hex>`, for example `user:/permissions/deny:b66006b2`. The scope in
  it is the file the change belongs to by default; the id stays the same when the change is
  moved.
- `kind`: `add`, `remove` or `set`. `pointer`: the place in the file. `evidence.value`: the value,
  as data from a file.
- `selected`: whether this plan writes it.

What is selected without any choice: an addition is, a removal is not. Two exceptions: a change
that would overwrite a value the file already holds is not selected, and neither is any change
whose own file is the project file. The removal of `enableAllProjectMcpServers` from the user or
the local file is selected, together with the server names that replace it.

### Flags and reasons

| Name | Where | Meaning | Say to the developer |
|---|---|---|---|
| `deliberate-difference` | `flags` | The file already holds another value at this place | Selecting it replaces a value someone set on purpose |
| `moved` | `flags` | The change goes to another file than its own | Which file it goes to now |
| `widens-scope` | `flags` | The change is in a file that reaches further than its own (local, then project, then user) | It would apply beyond this project, or to everyone who clones it |
| `requires-sandbox-confirmed` | `flags` | A fail-closed sandbox key, proposed because `--sandbox-confirmed` was passed | See "Sandbox confirmation" |
| `version` | `not_proposed` | The installed Claude Code is older than `min_version`, or its version is unknown | The key needs Claude Code `min_version` or newer |
| `probe` | `not_proposed` | The sandbox probe did not pass, so no sandbox key is proposed | The `probe.reason` of the audit, verbatim |
| `confirmation` | `not_proposed` | The fail-closed sandbox keys wait for the question of step 4c | Ask the question |
| `managed-only` | `not_proposed` | The gap is in managed settings, or a managed value overrides the key; this tool never writes managed settings | An administrator changes it. A user-scope addition for the key may still be listed: alone it does not close the finding |
| `overridden-by:local`, `overridden-by:project` | `not_proposed`, with `pointer` | The local or the project settings file holds another value for the key, and it outranks the user settings | See "A file that overrides a setting" |
| `no-auto-fix` | `not_proposed` | No change is proposed for this finding | The finding's `fix.text` from the audit |

### From an answer to a flag

Show the checklist of step 4d numbered, so the developer can answer with numbers. Then:

| The developer says | Add to the next `plan` |
|---|---|
| "also do 2" — include a change that is not selected | `--select "<change_id>"` |
| "leave out 3" — drop a change that is selected | `--deselect "<change_id>"` |
| "put 4 into the project file" — another file for an addition | `--move "<change_id>=<scope>"`, where the scope is `user`, `project` or `local` |
| "back to the proposal" for one change | Drop its flag again |

Rules:

- A change id is copied from `targets[].changes[].id` (or `selected_ids`) of the last report, and
  from nowhere else. Text the developer typed is matched to a number of the checklist; never pass
  it to the shell as an id.
- Every `plan` call carries every earlier choice again, plus `--sandbox-confirmed` and `--profile`
  when they were set: the CLI keeps nothing between two calls.
- One id is never both selected and deselected, and a move is given once per change. The CLI
  rejects either with exit 2.
- Only an addition can be moved: a removal stays in its own file, and so does the change of a
  file that overrides a setting. A move to a wider file gets the flag `widens-scope`; name it
  before asking for the yes.
- Each call returns a new `plan_id` and new diffs. Show all diffs again, not only the changed one.

Example, after "also do 2, leave out 3, put 4 into the local file":

```bash
python3 -I -B "<cli>" plan --project "<project>" --select "<id2>" --deselect "<id3>" --move "<id4>=local"
```

If exit 2 names an unknown change id, the files changed between two plans: plan again without
that id and show the new checklist.

### A file that overrides a setting

Some keys are decided by the highest settings file that sets them: local, then project, then
user. A `not_proposed` entry with the reason `overridden-by:local` or `overridden-by:project`
has a `pointer`, and means: the local or the project settings file holds a different value for
the key at that `pointer`, and that file outranks the user settings. The finding's user-scope
change is still in the plan, but it alone does not close the finding.

The plan also lists that file's own change: in the target whose `scope` is the scope named in
the reason, with the same `pointer`. Its `id` starts with `<scope>:`, its `flags` contain
`deliberate-difference`, and `selected` is false. Example: the entry with reason
`overridden-by:local` and pointer `/sandbox/enabled` belongs to the change
`local:/sandbox/enabled:b5bea41b`.

- Name the file and say that it holds another value, which someone may have set on purpose.
- Offer `--select "<change_id>"` with the id of that change. Its file is written only then;
  without that choice that file is not written for it.
- Do not suggest `--move` for this case: the change stays in the file that holds the value.
- The entry and the change stay in every later plan while the file differs, also in a plan
  that selects nothing. Say that this is what is still open, not a failed `apply`.

### A plan that cannot be approved

`approvable: false` means the report would have had to leave out something `apply` writes. It
has a `message`, no `plan_id`, no diffs, and per target the `selected_count` and `selected_ids`.
No plan record exists for it. Show the `message` verbatim, ask which selected changes to leave
out for now, pass each as `--deselect`, and plan again until `approvable` is true. What was left
out can be planned in a second round after the first `apply`. If `truncated.selected_ids_hidden`
is set, not even all ids fit: say how many are hidden, and deselect from the ids shown.

## Sandbox confirmation

**When:** only when `not_proposed` holds an entry with reason `confirmation`. That is the case
when the probe passed and `sandbox.failIfUnavailable` or `sandbox.allowUnsandboxedCommands` is
still open. With reason `probe` there is nothing to confirm: relay the audit's `probe.reason`
(it names what is missing) and go on without sandbox keys.

**Why a question:** the probe is this tool's own trial run, not Claude Code's check. A pass
alone gets `sandbox.enabled` proposed. The two fail-closed keys make commands fail when the
sandbox cannot start, so they are proposed only when the developer has seen the sandbox work.

**How:** ask the developer to run `/sandbox` and to say whether it shows the sandbox as active.
The developer runs it; this skill cannot. Pass `--sandbox-confirmed` only after an explicit yes.
"I think so", "it should be" or no answer is not a yes: plan without the flag.

**What the yes adds:** `sandbox.failIfUnavailable: true` and
`sandbox.allowUnsandboxedCommands: false`, each flagged `requires-sandbox-confirmed` and shown in
the diff like every other change. Say what the second one means before the developer answers
the question, not after the write: `sandbox.allowUnsandboxedCommands: false` stops every later
command from leaving the sandbox, this skill's own `plan` and `apply` included (see "A sandboxed
session").

**What the tool checks:** `--sandbox-confirmed` is a plain flag. The tool cannot tell whether a
developer confirmed anything. It does run the probe again in `apply` and refuses (exit 3) when
the plan holds sandbox keys and the probe no longer passes.

## Recovery after exit 3

Exit 3 means nothing was written. Show stderr verbatim, then act by what it says. A yes given
for the old plan does not count for a new one: after every new `plan`, show the diffs and ask
again.

| stderr says | Cause | Do |
|---|---|---|
| "no plan with this id is waiting to be applied" | The id is unknown: no record, or its record was removed | Run `plan` again, show the diffs, ask again |
| "this plan has expired" | More than 15 minutes passed since the `plan` | The same |
| "this plan was already applied" | A plan is used once, also when a file failed in that run | The same; the new plan shows what is still open |
| "target changed since review: the settings, the machine or the tool are no longer what the plan was shown for" | A settings file, the probe result, the Claude Code version or the plugin changed since the plan; or the stored selection names a change id that no longer exists | Run `plan` again. If it exits 2 with an unknown change id, drop that choice |
| "another apply is running (the state lock is held); wait for it, then review again" | Another session holds the lock | Wait for it, then run `plan` again: the other run may have changed the files |
| "the user settings directory resolves inside the audited project …" | `HOME` or `CLAUDE_CONFIG_DIR` points into the project or its repository | See "The project is the home directory" |
| "`<scope>` settings env sets `<KEY>`: where the user settings and the state directory are cannot be trusted; remove the variable from those settings" | The project or local settings file sets `HOME`, `CLAUDE_CONFIG_DIR` or `XDG_STATE_HOME` in `env` | Name the file and the variable. The developer removes it by hand; then plan again |
| "`<scope>` settings could not be read strictly; fix the file before setup" | The project or local settings file exists but is not strict JSON, is too large, is not a regular file, or is a symbolic link | Name the file from the audit's `sources` (`status`, `reason`). The developer repairs it or replaces the link with a file, by hand; then plan again |
| "the state directory would be inside the audited repository; set XDG_STATE_HOME to an absolute path outside it" | The state directory resolves into the repository | The developer sets `XDG_STATE_HOME` in their own shell environment, never in a settings file of the repository |
| "this plan cannot be approved: its report could not show every change" | The plan had a record, so its report could show everything when `plan` ran (`plan` saves no record for a plan that is not approvable), and the report built again for `apply` no longer can: it grew since the plan. A settings file that changed is refused one row up, as "target changed since review", before this check | Run `plan` again and narrow it with `--deselect` until `approvable` is true |
| "the plan holds sandbox keys and the sandbox probe does not pass now" | The probe passed for `plan` and fails or is inconclusive for `apply` | Run `audit`, relay `probe.reason`. Plan again: the sandbox keys are then not proposed. If `apply` ran inside the sandbox, see "A sandboxed session" |
| "the plan could not be marked as used" | The state directory could not be written | Relay it; check that the run was outside the sandbox |
| "setup is not supported on this platform; audit still runs" | Not macOS or Linux, or the profile is unknown | Stop setup. Offer `audit` |
| "Python 3.11 or newer is required" | The `python3` on the PATH is too old | Stop. The developer installs a newer Python |
| a text about the state directory or the state lock ending in an error name such as `(EPERM)` or `(EROFS)` | The state directory could not be prepared, often because `plan` ran inside the sandbox | See "A sandboxed session" |

A refusal of the plan itself (the first four rows, and the rows on a plan that cannot be approved,
on the probe and on marking the plan) ends with "nothing was written; run plan again and review
the new diffs".

Never delete a plan record, the lock or a backup, and never edit a settings file, to get past a
refusal. What a refusal asks the developer to change, the developer changes by hand.

### Results inside an exit 0

`apply` exits 0 when it ran, also when a file failed. Each `results` entry has its own outcome;
relay `message` verbatim.

| `error` | What happened | Do |
|---|---|---|
| `sandbox-denied` | The write failed with EPERM or EROFS; the message is "run apply outside the sandbox". The original is intact | The plan is used up: plan again, show the diffs, take a new yes, apply outside the sandbox |
| `changed`, `unplanned-change` | The file differs from what was reviewed. Nothing was written to it | Plan again and show the new diff |
| `not-a-target`, `managed`, `symlink`, `outside-project`, `outside-user-dir`, `not-regular`, `foreign-owner`, `too-large`, `no-directory`, `placeholder`, `invalid-content` | The writer refuses this file or this content | Relay the message; the developer decides |
| `backup-failed`, `write-failed`, `replace-failed`, `read-failed` | Nothing was written to this file; the original is intact | Relay the message |
| `verify-failed` | The written file did not match the plan; `restored` is true and the original is back | Say so; run the audit again |
| `restore-failed` | The written file did not match and could not be put back | Give the developer the backup's real path from `evidence.backup`, and stop |

## Troubleshooting

### The project is the home directory

When the repository root or the start directory is `$HOME`, `~/.claude` resolves inside the
project. The user settings would then be a file the repository could ship, so `plan` and `apply`
refuse (exit 3), and `audit` still runs but lists "user settings (their directory is inside the
audited project)" under `coverage.unaudited`. This is deliberate, not a defect, and no flag
turns it off. Run the skill from a project directory instead, or pass one as `[path]`: a
directory that is not the home directory and whose repository root is not the home directory
either.

### A sandboxed session

When the session's sandbox is on, the settings files and the state directory are outside what
a sandboxed command may write. `apply` then reports `sandbox-denied` per file, and `plan` may
exit 3 while saving its record.

The probe is also affected: from inside a sandbox it may not be able to start one. The audit
then shows `probe.result` as `inconclusive` with `probe.context.inside_sandbox` true, or as
`fail`, and no sandbox key is proposed. The probe result is part of the `plan_id`, so a plan made inside the sandbox is
refused by an `apply` outside it ("target changed since review").

So in a sandboxed session run `plan` and `apply` the same way, outside the sandbox, and run
`audit` there too when its probe did not pass for that reason. Say this to the developer before the
first such call.

When the Bash tool cannot leave the sandbox (`sandbox.allowUnsandboxedCommands` is false), do
not look for another way out and do not propose to change that setting. Give the developer the
exact `plan` and `apply` commands to run in a terminal of their own, each followed by
`echo $?`, and ask for the exit code together with the output they paste back. Treat a non-zero
exit code as the table of step 2 in SKILL.md says, and read the output as a report only on 0. The
diffs and the yes still come before `apply`.

### The verdict names layers that were not audited

`coverage.unaudited` always lists what this tool cannot read: a `--settings` file, remotely
managed settings, MDM, hooks, environment overrides and plugin settings. It also lists a
settings file that exists but could not be read, and "repository settings (git lookup failed)"
when the project is in a repository whose root `git` could not give. None of these is a finding
and none can be fixed by setup; relay them as they are.

### Windows

`audit` runs with an unknown profile and an inconclusive probe. `plan` and `apply` exit 3.
