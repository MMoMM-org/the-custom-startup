# Loop rules

Read at step 5 when a round returns `verdict=changes`. Every open finding ends in exactly one of: fixed, rejected, carried. Handle them all before the next `round` (SKILL.md step 5: with no commit since the round, `verdict` first).

## Fix a finding

1. **Reproduce it with a failing test first.** Write the test that shows the problem and run it: it must fail for the reason the finding names. When no test can show it (wording, a comment, a doc, a missing file), say why in one line in the message of the fix.
2. **Fix the class, not the instance.** Search for the same mistake in its siblings — the other callers, the other hooks, the other branches of the same condition — and fix each, with a test where one can show it.
3. **Run the test command** (`--test-cmd`, the same command as the baseline) in the foreground with a timeout of up to 600000 ms, and compare the failing set with the baseline as suite-gate.md does: by test id, not by count.
4. **Commit** only when the run shows no failure outside the baseline, and commit exactly what that run tested: that run is the one the next `round --tests` reports (SKILL.md step 4). Write the message with the Write tool to `<stateDir>/commit-msg.txt` and run `git commit -F <that file>`, in Conventional Commits form, naming the issue when `--issue` was given.

A fix whose run shows a failure outside the baseline is not committed: keep fixing, or restore the files and reject the finding with a reason that is not the test failure. `round` refuses a dirty worktree, so the tree is clean before the next round.

## Reject a finding

Reject when the finding is wrong, is out of scope for this change, or its fix would do more harm than the problem:

```
cd "<root>" && python3 "<script>" reject --id <id> --reason "<reason>"
```

- The reason says why, in one sentence a reviewer can check: "the caller already validates the path (hooks/x.sh:12)", not "not needed". The script refuses an empty one (`reason=empty_reason`).
- A reason holding a double quote, a backtick, a dollar sign, a backslash or an exclamation mark is reworded without them, so the shell (zsh rewrites `!`) passes it unchanged.
- "The test failed" is no reason: a failing fix is not a wrong finding.
- `R<N>-LIMIT` and `R<N>-P<P>-VERDICT` are findings like any other: fix the cause (split the change) or reject them with a reason; `R<N>-LIMIT` may also open with it listed (SKILL step 5). A recorded pass is never run again for them: `record` refuses a pass already recorded (`reason=recorded`), and the next round reviews anew.

## Both passes report the same finding

A finding both passes report in the same round (same path, same problem) is handled once: one fix covers both ids; a rejection gives both ids the same reason (reject each id). Repeats across rounds are the next section's case.

## Carry an earlier rejection

`record` prints `candidate=<id> same_as_maybe=<earlier id>` when a new finding sits on the same path and near the line of a finding rejected in an earlier round. Compare the two:

- Same problem, no new argument (the reviewer reworded it): `carry --id <id> --same-as <earlier id>`. The earlier reason is copied, and the summary shows both.
- A new argument, a new line of reasoning or new evidence: decide it fresh — fix it, or reject it with a reason that answers the new argument.

The script only proposes; the decision is yours, one `carry` or one new decision per `candidate=` line.

## What the next reviewer sees

Each round reviews the whole diff from the base at the new HEAD, with the title and body as they stand. Never put a rejection, its reason or a fix note where the next reviewer reads it — not in the title, the body, a code comment or any file in the diff — so each round judges the change fresh. Rejections reach the PR only through the `summary` block appended in step 7.

## YOLO

Nobody is asked: fix what a test can show, reject the rest with reasons, and at the limit open with the findings listed (`summary --yolo`, then `yolo-log` after the PR exists). An open finding is listed as open and logged, never called fixed.
