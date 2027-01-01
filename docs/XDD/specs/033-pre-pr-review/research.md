# Research — 033 pre-PR review (#397)

Three parallel research passes, 2027-01-01. Facts only; decisions are in README.md.

## 1. Evidence: what the PR reviewer found first

Reviewer login `mmomm-reviewer[bot]`. No inline comments: every finding is in the review body as `[severity] path:line — title`. All SHAs below are in the local object store.

| PR | First reviewed commit | Base | Diff | Main finding | Question class |
|---|---|---|---|---|---|
| #392 | `1a29770f12bd2e2ab75570e2fe2ffba367cf4f6c` | `bdc7a82a62c9a7229be2817751a66115ad70e636` | 10 files, +266/-14 | The narrowed heredoc check reads bodies a shell runs (`\|& bash`, `<(...)`, `$(...)`, backticks, groups) as data; the old whole-line check caught them (high, `pattern_match.sh:674`, `:666`). Rounds 2–4 found further forms of the same class, then new false refusals (`.` read as `source`). | check weakened; input reaching a shell; R4: does what it says |
| #375 | `ef447ff89e2225fd8ac4f194a45c7ce8769b2db7` | `1e10cb4fbf5cb461885780f5981e12fac4a37052` | 6 files, +171/-15 | New string regex in the depth scan is quadratic on an unterminated string with escaped quotes (medium, `jsonio.py:214`, `denials.py:222`). | malformed input; input reaching a regex |
| #378 | `5ac2b7ac7703b424f19d14ed87f76b6b803435e5` | `83293fdb7fd72911fed65f25e48e5972794ec8de` | 5 files, +128/-30 | Override events over 8 KiB vanish from the listing without notice (medium, `git_status_audit.py:972`); unreadable log reported as "no overrides" (low, `:978`). | dropped silently; huge input |
| #394 | `07ceafed66d3d40aefae6674a3e27206feb93128` | `b38b056f4331f4099d83b1d3f8833e8f2579b959` | 4 files, +32/-4, **Markdown only** | A merged PR matched by branch name alone can force-delete unmerged commits (medium, `git-worktree/SKILL.md:168`). | what runs now; dropped silently |

Diff command: `git diff <base> <first reviewed commit>`.

Observation: #394 changed only skill Markdown, and its finding is adversarial (a destructive command now runs). Skill text that tells an agent to run commands has to trigger the adversarial pass.

### Negative cases (approved on the first and only review, executable code changed)

| PR | Head | Base | Change |
|---|---|---|---|
| #380 | `649ea402c12687b090b34095310ad37ca9c49f40` | `1dcbbded9bae…` | `audit_log.sh` +23/-3, bats |
| #391 | `c2b2d25f610bfc8a36a944a25c11066541046afc` | `5a0aa910ea82…` | `block-bad-git-ops.sh` +3/-1, bats |
| #360 | `a25a16069e277f6910ab2b512c924c863f29457d` | `640aa07bd598…` | config parser cap, 3 shell libs |
| #362 | `04fc96a5ef395a7cfd949a8294ef80319ca69f3e` | `32eb227a9a09…` | new `cleanup_hint.sh`, 4 scripts |
| #396 | `3fa262cb5360a86d6838a653786ebb8b4d1363ba` | `447ea0f379aa…` | one message string in `pre-commit` |

### Review format

Header `Changes requested — N findings on <sha7>` or `Approved <sha7> — no findings above info.`; a prose paragraph (what it does, whether it matches the description, main risk, "nothing was run"), then `[severity] path:line — title` lines. Severities `high|medium|low|info`.

## 2. The PR reviewer (`~/Kouzou/pr-reviewer/`)

- Runs `claude -p` with tools `Read,Grep,Glob` only, hooks disabled, `--max-turns 30`, JSON schema output, no `--model` (subscription default).
- Verdict schema: `{verdict: approve|changes, summary ≤600, findings: [{severity: info|low|medium|high, path, line?, title ≤120, detail ≤600}]}`. An `approve` with a finding above `info` is downgraded to `changes` in code (`job/verdict.js:92-95`).
- Pass 1 (`runner/prompts/review.md`): correctness ("does the change do what its title and description say, and only that?"), scope, security, hidden behaviour, tests. "Approving means: you read all of it and found nothing above `info`."
- Pass 2 (`runner/prompts/second.md`): assumes a hostile author; what runs now and with whose rights, what reaches shell/eval/paths, where secrets go, which check became weaker, what hides its purpose. "An unexplained change to executable code is a finding of at least severity `medium`." "Doubt counts against the change." Approval needs both passes.
- Pass 2 trigger (`job/secondpass.js`): a changed path (current or previous name) matches `reviewer.executablePaths` in `~/Kouzou/mmomm-repos/baseline.json` — `*.sh, *.bash, *.zsh, scripts/**, bin/**, hooks/**, **/auth/**, Makefile` — or a new file is executable from its first commit; an unreadable mode counts as executable. The list has no `*.py` and no skill or agent Markdown.
- PR diff between random delimiters; text inside addressing a reviewer is a `high` finding.
- Diffs over 1500 lines / 50 files / 200 000 bytes per file are not reviewed by the model.

## 3. Routes to a PR today

- **implement-incremental** Step 7: validate (comparison) → Finalize (`xdd-meta finalize`, wants the PR # in shippingNotes) → summary → `AskUserQuestion: Commit + PR | Commit only | Skip`. Per-task reviews only (4f, 4g); after a phase it prints "Run `/verify` then `/review`". YOLO block at L285-289.
- **implement-direct** Step 5: Finalize → summary → same question. No review by design: "cheaper in ceremony, not in safety"; Never list forbids the per-task review chain (L61).
- **finish-branch** (tcs-helper): `allowed-tools: Bash, AskUserQuestion` — cannot dispatch an agent today. Tests → YOLO shortcut (`YOLO_FINISH=pr|merge`) → menu → `git push -u` + `gh pr create --fill` (title and body from commits).
- **/review**: user-invocable, five always-on perspectives, verdict APPROVE / APPROVE WITH COMMENTS / REQUEST CHANGES, severities CRITICAL…LOW. No adversarial pass. No skill calls it.

## 4. Building blocks

- Agents: flat `.md` with frontmatter (`name, description, user-invocable, model, color, tools`), in `plugins/tcs-workflow/agents/` (`code-quality-reviewer` sonnet, `spec-compliance-reviewer` sonnet, `tdd-guardian` haiku). The model ladder covers implementers only; reviewers take the model from frontmatter.
- Reviewer fence text: `implement-incremental/SKILL.md:246-254` (read-only git, mutation checks in a `git archive` copy, no `CLAUDE_ALLOW_*`, foreground long commands).
- YOLO check `[ "${YOLO:-false}" = "true" ]`; violations go to `docs/ai/memory/yolo-review.md` (format from memory-add L142-147), warned at session start by `session_start_reminder.py`.
- Config: `plugins/tcs-helper/scripts/lib/tcs_config.py` (`read_tcs_value/bool/int`, repo then global, fails open) — the one Python reader; skills use the sed pattern. No `[tcs]` key lists executable paths. Nearest lists: tcs-git-helpers `lib-harness.sh:52-66` tiers with `.githooks/harness-paths` `+glob/-glob`; CODEOWNERS from baseline `sensitivePaths`.
- Existing path rules: `tests-macos.yml:70-88` (docs and root `*.md` skip; "Markdown under plugins/ is skill and agent content and does count"); `check-docs-sync.sh` Rule A.
- xdd-sdd: no validation item asks which inputs a replaced check stops catching. Candidate homes: `validation.md` Architecture Decisions (L66-69), Cross-Cutting Concerns (L52-56), SKILL.md step 5 Coverage analysis.
- declined.md: nothing blocks a whole-diff pre-PR review.

## 5. Evals

- `claude plugin eval`, by hand only, never in CI (`skill-author/reference/plugin-evals.md:5`). Case = `prompt.md` (frontmatter `description, tags, runs, max_turns, timeout_seconds, allowed_tools, expected_outcome`; unknown keys are an error) + `graders/*.md` (`regex`, `llm`, `file_exists`, `tool_used`).
- Runs start in an empty directory; fixtures are unreliable, so the diff is inlined in a fenced block (as in `tcs-workflow/evals/review-breaking-change/`).
- Proving signal: weaken the rule, re-run with `--ablation none`, record both scores in the evals README. `--max-cost-usd` above the expected cost, `--no-publish`, long runs via `setsid nohup`.
- No eval targets a plugin agent directly yet; the review cases drive the skill, which dispatches agents (~$0.65 per run).
- Skill-text tests: bats `_section`/`_has`/`_lacks` (`tcs-git-helpers/tests/bats/skill_git.bats`), pytest contract tests (`tests/test_review_brief_contract.py`, `tests/test_skill_body_size.py`). Suite: `./scripts/dev/test.sh`.
