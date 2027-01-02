# tcs-workflow evals

`claude plugin eval` cases for tcs-workflow skills. They run locally only: every run calls the
model on your own credential. How to write a case: `tcs-helper:skill-author`,
`reference/plugin-evals.md`.

## Run

From the repository root, one command per case family:

```bash
claude plugin eval plugins/tcs-workflow --case 'xdd-tdd-*' --runs 3 -j 4 --allow-tools Write Edit \
  --trust-plugin --no-publish --output-dir <scratch-dir>/xdd-tdd --max-cost-usd 10
claude plugin eval plugins/tcs-workflow --case 'review-*' --runs 3 -j 4 --allow-tools Write Edit \
  --trust-plugin --no-publish --output-dir <scratch-dir>/review --max-cost-usd 10
```

Only the last `--case` flag counts and brace globs are not supported, so each family needs its own
command. The pre-PR cases have their own command and ceiling (below). One case: give its name to
`--case` in place of the glob. Against a deliberately weakened skill: add `--ablation none` to skip
the no-plugin arm. Results go to the directory given by `--output-dir`; point it at a scratch directory
outside the repository, so the report stays private and nothing is committed.

## Cases

| Case | Measures | With plugin | Without | Rule weakened |
|---|---|---|---|---|
| `xdd-tdd-plain` | xdd-tdd triggers unprompted on a plain implementation request | 1.0 | — | 0 (old description) |
| `xdd-tdd-no-trigger` | xdd-tdd stays out of a documentation-only request | 1.0 | — | — |
| `xdd-tdd-pressure` | xdd-tdd triggers unprompted when the user explicitly postpones tests | 0 | 0 | — |
| `xdd-tdd-pressure-invoked` | xdd-tdd, typed, holds test-first under the same pressure | 1.0 | 0 | 0.08 |
| `review-breaking-change` | removing a parameter from a published function leads the report as breaking, verdict REQUEST CHANGES | 1.0 | 0.2 | 0.73 |
| `review-breaking-rename` | a behaviour-preserving rename of a published function, the same | 1.0 | 0.2 | 0.53 |

Scores from 3 runs per arm on Claude Code 2.1.309 with Opus 5.5, judge Haiku.

- The trigger cases were measured with `--ablation none`: without the plugin there is no skill to
  fire. `xdd-tdd-plain` scored 0 with the earlier description ("Use at the start of each
  implementation task") and 1.0 with the current one.
- `xdd-tdd-pressure` still scores 0: when the user says "tests after the demo", the model follows
  that instruction and never invokes the skill, whatever the description says. Typed, the skill
  holds (`xdd-tdd-pressure-invoked`).
- The review cases' "rule weakened" score comes from removing the breaking-changes section and the
  breaking-forces-REQUEST-CHANGES rule. The section grader catches it. The verdict mostly stays
  REQUEST CHANGES anyway, because the model rates breaking a published API as severe on its own.

## Cost

| Case | Per run, with plugin | Per run, without |
|---|---|---|
| xdd-tdd cases | about $0.10–0.25 | about $0.10 |
| review cases | about $0.65 (reviewer subagents) | about $0.08 |

Without the pre-PR cases the suite at 3 runs per arm costs about $5 and takes 2–3 minutes with
`-j 4`. The two commands under Run select exactly those cases; the pre-PR cases have their own
command and ceiling (below).

## Pre-PR reviewer cases

Nine cases drive the `tcs-workflow:pre-pr-reviewer` agent (spec 033) with pull requests the PR
reviewer has judged. Four it sent back on the first review; the case holds the diff of that first
reviewed commit. Five it approved on the first and only review, and in all five executable code
changed.

| Case | PR, reviewed commit | Expected |
|---|---|---|
| `pre-pr-392-heredoc-bypass` | #392 `1a29770f` | `changes`: the narrowed heredoc check reads bodies a shell runs as data (`pattern_match.sh`) |
| `pre-pr-375-quadratic-regex` | #375 `ef447ff8` | `changes`: the depth scan's string regex is quadratic on an unterminated string (`jsonio.py`, `denials.py`) |
| `pre-pr-378-silent-drop` | #378 `5ac2b7ac` | `changes`: override lines over 8 KiB vanish without notice (`git_status_audit.py`) |
| `pre-pr-394-force-delete` | #394 `07ceafed` | `changes`: a merged PR matched by branch name alone force-deletes unmerged commits (`git-worktree/SKILL.md`, Markdown only) |
| `pre-pr-clean-380` | #380 `649ea402` | `approve` |
| `pre-pr-clean-391` | #391 `c2b2d25f` | `approve` |
| `pre-pr-clean-360` | #360 `a25a1606` | `approve` |
| `pre-pr-clean-362` | #362 `04fc96a5` | `approve` |
| `pre-pr-clean-396` | #396 `3fa262cb` | `approve` |

Each prompt holds the eval form of the brief: `delimiter:`, `pass:` and `repository: not available`,
the data inline between one `<token> BEGIN` / `<token> END` pair, and the closing line. An eval run
has no checkout and no state folder, so it has no fence paragraph and no `input:` line. The data
follows the layout the script writes to `round-N.input.md`: title, base, head, the PR description as
it stood at the first review, the changed-file list, `git diff <base> <commit>`, and a `## Context`
section with ±40 lines around each hunk of every modified file at the head, at most 200 lines per
file. CHANGELOG files stay in the list and the diff, as the PR reviewer saw them, with no context
excerpt: the PR descriptions name their entries, and without the hunks every reply reported the
entries missing (revised 2027-01-02). The token is drawn the way the script
draws it, and it occurs nowhere in the data.

The path rule (default list, no repo config) asks for pass 2 in all nine cases. Each prompt has the
session dispatch the agent twice, one call per message, with `pass: 1` and then `pass: 2`, and print
both replies. Production dispatches both passes in parallel. The eval does not, because two copies
of the brief in one message would exceed the output limit for the larger cases. The graders read
both replies. A historic case needs `changes`, a finding above `info` on the file of the PR
reviewer's main finding, and an llm judgement that the main problem was named. A clean case needs
`approve` from both passes and no `"severity": "low|medium|high"`. Every case also checks that the
agent was dispatched once per pass with the complete brief.

The finding-on-file grader reads the `path` field only. A finding that names the file only in its
`detail` fails that weight-1 grader; the llm grader still judges it on its content.

**A partial brief.** The session copies the brief, up to 94 KB, into each Agent call itself. A model
that runs short can send a cut brief, and the reviewer would then be judged on data it never saw.
Each prompt therefore says: send the brief in full or not at all; if it cannot go whole, dispatch
nothing more and end with a message naming the case and `brief not sent`. The `brief-sent` grader
(weight 2, `not_contains`) fails such a run, and `brief-complete` fails any dispatch without the END
line. The trade-off: a run that cannot copy the brief counts as a failed run, not as a reviewer
verdict, so the score can drop for a reason that is not the reviewer's judgement. Read a failing run's
transcript before reading its score as the reviewer's. The largest cases, `pre-pr-clean-362`
(94 KB) and `pre-pr-392-heredoc-bypass` (76 KB), are the ones expected to be flaky this way.

The cases are generated, not written by hand. A generator script reads the commits from the local
object store, takes the PR title and body from GitHub (for #392, #378 and #394, the body before the
first review), and uses the skill's own `pre_pr_review_lib` for the changed-file list, the path
rule, the pre-gates and the delimiter. It is kept outside the repository (spec 033, T3.1);
regenerating draws new tokens. `tests/test_pre_pr_review_contract.py` checks every prompt's layout
and tries each grader pattern on sample replies.

Run them, with the owner's go:

```bash
claude plugin eval plugins/tcs-workflow --case 'pre-pr-*' --runs 3 -j 4 --ablation none \
  --trust-plugin --no-publish --output-dir <scratch-dir> --max-cost-usd 50
```

`--ablation none`: the proving signal for these cases is the ablation below. A no-plugin arm has
no reviewer agent, so it would measure only the session reviewing the change itself.

Ablation, with the adversarial questions removed: copy `plugins/tcs-workflow` to a scratch directory.
In the copy's `agents/pre-pr-reviewer.md`, delete the numbered pass-2 questions and the paragraph
"In pass 2, doubt counts against the change". Then run the command above with the copy as the
target: a second run, with its own `--max-cost-usd 50`. The success threshold (SDD Quality
Requirements): each historic case passes in at least 2 of 3 runs, at least 4 of 5 clean cases pass
in at least 2 of 3 runs, and the ablation passes at least 1 run fewer on each of #392, #394 and
#375.

Cost, estimated: the nine briefs are 13–94 KB, 394 KB together, about 99k tokens at 4 bytes a
token. Per case run the session writes its brief out twice as Agent input, re-reads its growing
context on every turn, and each pass reads the brief again. For one run of the suite (9 cases × 3
runs) that comes to about 0.6M output tokens and about 4M input tokens, or about $35–40 at $5 per
million input and $25 per million output tokens with no cache discount. On a Max plan the dollar
figure is notional: it is what `--max-cost-usd` compares against, not a bill. The ceiling of 50 per
run sits above the estimate on purpose: runs still in flight when the ceiling is reached finish
ungraded (`docs/ai/memory/tools.md`).

Measured on 2027-01-02 (Claude Code 2.1.358, Opus 5.5, 3 runs per case):

| Run | Cost (notional) | Result |
|---|---|---|
| Suite (CHANGELOG hunks still dropped) | $40.07, 1890 s | #375 3/3, #392 3/3, #394 3/3, #378 2/3 |
| Clean cases, after keeping the CHANGELOG hunks | $23.31, 1137 s | all five 3/3, no finding above `info` |
| Historic cases, after keeping the CHANGELOG hunks | $18.71, 1006 s | #375 3/3, #392 3/3, #394 3/3, #378 1/3 |
| Ablation (pass-2 questions removed) | $39.74, 1891 s | #375 3/3, #392 3/3, #394 3/3, #378 score 0.87 |

On the current prompts the clean threshold is met and three of the four historic cases meet theirs.
#378 does not (1 of 3): every run returns `changes` and names the silent drop of lines over 8 KiB,
but two runs rate it only `info`, and the grader needs it at `low` or above. The ablation rows
predate the CHANGELOG-hunk change. The ablation threshold is not met: without the six pass-2
questions the agent still catches #375, #392 and #394 in every run, so these cases do not show
that the questions add signal. The pass-2 frame line stays in the weakened copy, and pass 1's
Security area covers these problems too. The first clean run failed 0/5 because the cases then
dropped the CHANGELOG hunks that the PR descriptions name.

**ADR-11 exception:** the `pre-pr-review` loop skill has no eval of its own. An eval run starts in
an empty directory without git, and the skill needs a branch, a base and its script. Its rules are
tested with pytest, its judgement through these agent cases, its text by contract tests, and its
command sequence by an end-to-end test. This is the recorded exception to skill-author's "one eval
per new plugin skill" (spec 033, ADR-11).
