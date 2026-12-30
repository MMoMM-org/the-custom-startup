# Research — 031 git-skill (#351)

Collected 2026-12-29 by three research agents (requirements, technical, integration). Paths relative to `plugins/tcs-git-helpers/` unless absolute.

## Denial frequency (from session transcripts — no log records denials)

785 unique hook denials across all repos (`~/.claude/projects/**/*.jsonl`, deduplicated by tool_use_id). The override log (`audit/overrides.jsonl`) records only used overrides; the observability log records no denials.

| Rule | All time | Since 2026-10-30 |
|---|---|---|
| BRANCH_FROM_UNFINISHED | 183 | 74 |
| SANDBOX_CHAINED_GIT | 157 | 150 |
| FORCE_BRANCH_DELETE | 116 | 58 |
| DESTRUCTIVE_CHECKOUT | 84 | 19 |
| REMOTE_BRANCH_DELETE | 49 | 15 |
| MERGE_WITH_FINDINGS | 44 | 43 |
| RESET_HARD | 33 | 13 |
| HOOKSPATH_OVERRIDE | 28 | 12 |
| PUSH_TO_CLOSED_PR | 27 | 12 |
| DESTRUCTIVE_RESTORE | 20 | 10 |

Below 16: NO_VERIFY 15, STASH_DESTROY 11, CLEAN_FORCE 4, FORCE_PUSH 3, SANDBOX_GITHOOKS_SWITCH 1, REFLOG_EXPIRE 1. 36 denials unparseable (older format).

SANDBOX_CHAINED_GIT triggers: `push -u` 83, `checkout -b`/`switch -c` 28, upstream set/unset 9; 100 of 157 started with `cd <path> &&`. Retries typically took two steps (drop pipe, then drop `cd`).

Not measured: retries per denial; subagent vs. main session (spec 024 research says "mostly subagents").

## Rule inventory

- 19 Claude-side rule IDs (`scripts/block-bad-git-ops.sh:853-906`, `worktree-exit-guard.sh`, `ask-guard.sh`), plus un-IDed denials in `pre-edit-branch-check.sh` and `protect-git-internals.sh`, plus stderr nudges in `nudge-hook.sh`.
- Git-side: pre-commit (protected branch, secrets, mixed `.githooks/` commit), commit-msg (Conventional Commits, ≤90 chars), pre-push (closed/merged PR).
- No single source of truth: regexes in `scripts/lib/pattern_match.sh`, IDs and messages inline at call sites, copied by hand into README and `references/`. Existing drift: `references/stale-branch-cleanup.md:123` names `CLAUDE_ALLOW_BRANCH_FORCE_DELETE` (real: `FORCE_BRANCH_DELETE`).
- Only machine-readable list: `tests/fixtures/commands/destructive_corpus.txt` (11 pattern rules).
- References cover most rules; none cover MERGE_WITH_FINDINGS, REMOTE_BRANCH_DELETE (`gh api DELETE` form), protect-git-internals paths. Deny message cites three fixed references whatever rule fired (`block-bad-git-ops.sh:215`).

## Rule interactions and message gaps

- Override must be a leading `CLAUDE_ALLOW_X=1` token, but a `VAR=` prefix or leading `cd` is exactly what SANDBOX_CHAINED_GIT forbids — an override cannot combine with `push -u`/`switch -c`. 8 denials hit this. The generic "(override: prefix …)" text is wrong advice for SANDBOX_CHAINED_GIT.
- BRANCH_FROM_UNFINISHED + SANDBOX_CHAINED_GIT on one call: 7×; only fix is meeting the precondition.
- "Override token present but not applied" hint fired 55× — override placed mid-command.
- SANDBOX_CHAINED_GIT message does not say the shell must already be in the repo (cwd from an earlier call); subagent cwd behaviour not stated.
- Cleanup loops produce double denials (local + remote delete in one call).

## Activation and distribution

- `docs/about/principles.md` §2.1: description is the activation contract; expect under-triggering. "About to run git" is never user phrasing. No trigger eval exists.
- Push channels: SessionStart ctx (`scripts/session-start-brief.sh` §9b, Claude-only additionalContext, main session only); deny message (already cites references — precedent); PostToolUse nudge (stderr; visibility to Claude unverified).
- Subagents get hooks but not SessionStart context; `skills:` frontmatter preloads.
- Plugin skills ship wherever the plugin is enabled; auto-bump sets version; README `## Skills` row, CHANGELOG entry, a `tests/bats/skill_<name>.bats` contract test per skill.

## Conflicts in existing skills

- `plugins/tcs-helper/skills/finish-branch/SKILL.md:291` runs `git branch -D` (trips FORCE_BRANCH_DELETE).
- `plugins/tcs-helper/skills/git-worktree/SKILL.md:166-167` escalates to `-D` after asking.

## Design constraints from the bank

- `docs/ai/memory/declined.md` 2026-09-05: no always-loaded material in main/agent contexts → short, description-triggered skill.
- `declined.md` 2026-10-28: deny-with-reason is the accepted model → the skill prevents denials, it does not replace hooks.
