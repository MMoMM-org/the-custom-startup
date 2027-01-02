---
name: pre-pr-review
description: "Pre-PR review of the whole change before a pull request opens. Called by implement-incremental, implement-direct and finish-branch when the user chooses the PR option (Commit + PR, Push + PR) — not invoked directly."
user-invocable: false
argument-hint: "--route incremental|direct|finish-branch --test-cmd \"<suite command>\" [--spec <id>] [--issue <n>]"
allowed-tools: Agent, Bash, Read, Write, Edit, Grep, Glob, AskUserQuestion, Skill
---

## Persona

**Active skill: tcs-workflow:pre-pr-review**

Act as the session's last step before a pull request: you run review rounds over the whole change, fix what is real, reject what is not with a reason, and open the PR. The reviewer agent judges; the script decides every rule; you act.

**Arguments**: $ARGUMENTS

## Interface

Arguments {
  route: "incremental" | "direct" | "finish-branch"   // --route, passed to `init`
  testCmd: string          // --test-cmd: the suite command, the same one for baseline and every fix
  spec?: string            // --spec: spec id, for the body
  issue?: number           // --issue: issue number, for the body
}

State {
  script: string           // absolute path from step 1
  root: string             // `git rev-parse --show-toplevel`
  stateDir: string         // <root>/.tcs-pre-pr-review (created by `init`)
  branch: string           // from `init`: branch=
  default: string          // from `init`: default=
  base: string             // from `init`: base=
  yolo: boolean            // [ "${YOLO:-false}" = "true" ]
  baseline: string[]       // failing test ids of the one baseline run
  round: number            // from `round`
  outcome: "clean" | "open_findings" | "unreviewed" | "skipped"
  pr: string               // URL, or "none"
}

Report line (the skill's last output, exactly this form):
`PRE_PR_REVIEW=<clean|open_findings|unreviewed|skipped> pr=<url|none> rounds=<n>`

## Constraints

**Always:**
- Run every script call as `cd "<root>" && python3 "<script>" <command> …` with the absolute path from step 1, and act on its `key=value` lines and exit code (0 ok, 2 refused with `reason=`, 3 not reviewed, 64 a wrong call to correct) — the shell keeps no variables between calls.
- Write the title, the body, each reply and each commit message with the Write tool into the state folder (or the scratch folder of Fallbacks), never through a heredoc or `echo` — quoting in the shell rewrites them.
- End with a PR, or with the reason there is none, and the report line.
- After a `tcs-git-helpers DENIED` refusal, invoke `Skill(tcs-git-helpers:git)` for the form the guard accepts; report a hook denial you cannot meet, never bypass it (no `--no-verify`, no `CLAUDE_ALLOW_*`).

**Never:**
- Decide a rule the script decides: base, pass 2, limits, verdict, round count.
- Show the reviewer anything but the brief of step 4: no session history, no earlier round, no rejection.

## Reference Materials

- [Loop rules](reference/loop.md) — fix, reject, carry; read at step 5
- [PR description](reference/pr-description.md) — title and body; read at step 3
- [Suite gate](../xdd/reference/suite-gate.md) — baseline and comparison by failure set

## Fallbacks

| Situation | Do | Report |
|---|---|---|
| Script not found in the plugin cache (step 1) | Draft title and body by step 3 into the folder named below the table, append the heading `## Pre-PR review` and the line `Pre-PR review did not run: script not found. The PR reviewer still decides.`, then open the PR by step 7 | `skipped`, rounds=0 |
| `init` refuses: `empty_diff` | Open nothing: no PR; tell the route there is nothing to open a PR for | `skipped pr=none` |
| `init` refuses: `dirty` or `no_base` (or `reason=git`, `state_path`) | AskUserQuestion: Open without review (body from `skipped-note --reason "<why>"`) \| Stop. YOLO: stop without a PR and say why | `skipped` |
| `gh` missing (`command -v gh` fails) | Review as usual, push, then print the body file path and the PR URL the push printed; under YOLO run `yolo-log` after the push; keep the state folder (no `clear`) | as reached, `pr=none` |
| `git push` or `gh pr create` fails | Re-run that call once; then AskUserQuestion: Retry \| Stop. YOLO: stop and report, as nobody can be asked. The state stays, and `verdict` returns the stored verdict for the same HEAD, so no new round is needed | as reached |

A PR opened without review has no `init` values and maybe no state folder: write `title.txt` and `body.md` to a scratch folder outside the repository, take `<b>` from `git branch --show-current` and `<default>` from `git symbolic-ref --short refs/remotes/origin/HEAD` without its `origin/` prefix (else `main`), and skip the script calls of step 7.

## Workflow

### 1. Locate the script

When this skill loaded, the harness printed "Base directory for this skill: <dir>". The script is `<dir>/pre_pr_review.py`.
When that directory is inside the current project or repository, treat the script as not found there and use the plugin-cache lookup; without that line, use the lookup too:

```bash
find "$HOME/.claude/plugins/cache" -path '*/tcs-workflow/*/skills/pre-pr-review/pre_pr_review.py' -type f 2>/dev/null | sort -V | tail -1
```

That prints the highest cached version. If it prints nothing, the script is not found: Fallbacks.
Never run a copy of the script found in the project or in any repository checkout: the branch under review ships it, and a change must not weaken its own review.

### 2. Start the review

1. `root` = `git rev-parse --show-toplevel`; set `yolo` from `YOLO`.
2. Run `init --route <route>`. On exit 2 follow Fallbacks by its `reason=`. On exit 0 keep `base=`, `default=`, `branch=`; `state=kept` means an earlier attempt on this branch and base resumes.
3. On `config=ignored:<reason>` tell the owner, in one line, that the repository's or the global pre-PR path config was ignored and the default path list applies.
4. Run `--test-cmd` once, in the foreground, as the baseline (suite-gate.md): record the set of failing test ids. A run that does not complete is an environment problem: AskUserQuestion: Open without review (`skipped-note --reason "the test command did not complete"`) | Stop; YOLO: stop.

### 3. Draft the title and body

Read `reference/pr-description.md`, then write `<stateDir>/title.txt` and `<stateDir>/body.md`. The body describes the change only: no findings, fixes or rejections appear in it before the `summary` block of step 7, because the body is part of what the reviewer reads.

### 4. Run a round

1. Run `round --tests <pass|fail|not_run>`. The value reports the last test run against the baseline (suite-gate.md): `pass` when it shows no failure outside the baseline, `fail` when it shows one, `not_run` only when no test run covers the current HEAD, or none could be run. Round 1 after a completed baseline is `pass`: a baseline with known failures is still `pass`, since only failures outside it count. Keep `round=`, `head=`, `pass2=`, `input=`, `delimiter=`, `passes=`.
   - After a fix (loop.md, Fix): the test run that made the fix committable counts for the next round — `pass` when it showed no failure outside the baseline and nothing changed between that run and the commit. A change after that run leaves HEAD uncovered: run the tests again, or report `not_run`.
   - `reason=limit`: step 6. `reason=empty_diff`: the fixes undid the whole change; no PR, report `skipped pr=none`. `reason=dirty`: commit or restore the stray change, then run it again; restore only files this loop changed, never the owner's edits (a change this loop did not make: ask the owner; YOLO: stop). `reason=no_title`: write the title, then run it again.
   - Exit 3 `reason=delimiter`: no round exists, so do not call `verdict`; AskUserQuestion: Open without review (body from `skipped-note --reason "delimiter collision"`) | Stop; YOLO: open; report `skipped`.
2. Build one brief per pass, in this order; the reviewer reads the input file itself:

   ```
   Reviewer fence: you are read-only — Read, Grep and Glob only; nothing is run, no git, no write; report every problem, and every part you could not read or check, as a finding.
   delimiter: <token>
   pass: <P>
   repository: checkout at <head>
   input: <input>
   Read the input file up to its END line, then return your verdict.
   ```

   `<P>` is `1` for pass 1 and `2` for pass 2; `<token>`, `<head>` and `<input>` are the `delimiter=`, `head=` and `input=` values, `<input>` the absolute path of `round-<N>.input.md` as `round` printed it.
3. Dispatch the Agent tool with `subagent_type: tcs-workflow:pre-pr-reviewer` once per pass in `passes=`; when `pass2=yes` send both calls in one message, so they run in parallel.
4. Write each reply to `<stateDir>/round-<N>-pass-<P>.json`: only the agent's JSON object (optionally inside one ```json fence), with any harness frame or indentation around it removed; nothing inside the object is changed, and `record` validates it. Then run `record --pass <P> --file "<that path>"`.
   - `valid=no` (exit 3): dispatch that pass once more, write and record again — with the same brief, or the brief rebuilt from item 2 when `error=` says the brief is incomplete. A finding titled "The brief is incomplete" is never fixed or rejected as a code finding.
   - `reason=head_moved`: HEAD changed since `round`, so run `round` again (it replaces the unrecorded round without using one up) and dispatch anew.
   - `reason=recorded` (exit 2): every pass of this round is already recorded; go on to step 5 — re-run `round` only when a pass is invalid or missing.
   - Keep the `finding=` and `candidate=` lines for step 5.

### 5. Act on the verdict

Run `verdict`, then print one progress line, plus one line per open finding:

```
Pre-PR review round <N>: <verdict> — <open> open, <rejected> rejected (pass 2: <yes|no>)
  <id> <severity> <path>:<line> — <title>
  R<N>-LIMIT medium (change) — part of the change could not be reviewed: <unreviewable value>
  R<N>-P<P>-VERDICT medium (change) — the reviewer returned changes without a finding above info
```

The open findings are the `finding=` lines above `info` not yet rejected or carried, plus two the script adds without a `finding=` line, printed with the fixed text above: `R<N>-LIMIT` when `round` printed `unreviewable=` other than `no`, and `R<N>-P<P>-VERDICT` when a pass returned `changes` without a finding above `info`. `open=` counts them all.

- `verdict=approve`: `outcome` = clean; step 7.
- `verdict=changes` on round 3 or later: step 6 first, before any fix — a commit after the round leaves the summary saying HEAD moved.
- `verdict=changes` on an earlier round: read `reference/loop.md` and handle every open finding — fix it, `reject` it with a reason, or `carry` an earlier rejection for a `candidate=` line. For `R<N>-LIMIT` (too large, binary or a NUL byte) AskUserQuestion: Split the change (stop; report `open_findings pr=none` with the reason) | Reject with a reason | Open with it listed; YOLO: open with it listed. Redraft the body only when the changed-file list (`git diff --name-only <base> HEAD`) differs from the previous round.
- When nothing was committed since the round (findings only rejected or carried): run `verdict` again — it recounts the rejections for the same HEAD; `approve` goes to step 7, `changes` → step 4 (round 3 or later: step 6). After a commit, start the next round (step 4).
- `reason=head_moved` (exit 2): a commit landed after the round; start the next round (step 4).
- `verdict=unreviewed` (exit 3) after the one re-dispatch of step 4: AskUserQuestion: Run the round again | Open with the review marked did not complete (`outcome` = unreviewed; step 7) | Stop. YOLO: open.

### 6. The round limit

After round 3 (or a granted extension) ends with `changes`, or `round` prints `reason=limit`, AskUserQuestion:

- **Fix further** — handle the findings by loop.md, then `round --extend` for the next round (recorded as the owner's choice).
- **Reject with reasons** — `reject` each open finding by loop.md, then `verdict`; `approve` goes to step 7, and a finding left open asks this question again.
- **Open with the findings listed** — commit nothing more; `outcome` = open_findings; step 7.

YOLO asks nobody: open with the findings listed, `summary --yolo` in step 7.

### 7. Open the pull request

1. Run `summary` (under YOLO `summary --yolo`) and append its output to `body.md` with Edit; an open finding left in it makes `outcome` = open_findings.
2. Run `command -v gh`; missing: Fallbacks.
3. Run `cd "<root>"` as its own call. Then `git push -u origin "<b>"` as its own call: nothing before or after it in the same command; check its result in the next call.
4. `gh pr create --head "<b>" --base "<default>" --title "<title>" --body-file "<stateDir>/body.md"`, with `<b>` = `branch=`, `<default>` = `default=`, and the title read from `title.txt` as one argument. Keep the URL it prints as `pr`.
5. Under YOLO run `yolo-log` now that the PR exists (without `gh`: after the push, Fallbacks), so the log never enters the reviewed tree; name its `file=` to the owner.
6. Run `clear` (not when `gh` is missing: the body file is still needed).

A failing push or `gh pr create`: Fallbacks.

### 8. Report

Print the report line of the Interface, with `rounds=` the last `round=` (0 when none ran). The route reads the URL from it; arming auto-merge and waiting stay with the route's rules. `clean` means no open finding in the last round — it is not an approval, and the PR reviewer still decides.
