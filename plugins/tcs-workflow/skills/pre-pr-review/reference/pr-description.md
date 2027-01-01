# PR description

Read at step 3. Write both files with the Write tool into the state folder: `title.txt` (one line) and `body.md`.

## Title

- Conventional Commits: `<type>(<scope>): <subject>`, with the type of the main change (`feat`, `fix`, `docs`, `refactor`, `test`, `chore`) and the plugin or area as scope.
- At most 90 characters, imperative, no trailing period; end with `(#<issue>)` when `--issue` was given.
- No double quote, backtick, dollar sign, backslash or exclamation mark (zsh rewrites `!`): the title is passed to `gh pr create --title` as one argument.
- Take it from the branch's commits when they agree; otherwise name what the whole change does.

## Body

1. Use the repository's PR template when it has one: `.github/PULL_REQUEST_TEMPLATE.md`, `.github/pull_request_template.md` or `docs/pull_request_template.md`. Keep its headings and fill each; strike or waive a checklist item that does not apply, as the template says.
2. Without a template use `## What and why`, `## Verification` and, when an issue is given, a closing line.
3. Sources, read, not guessed:
   - `git log --oneline <base>..HEAD` and `git diff --stat <base> HEAD` for what changed;
   - with `--spec <id>`: the spec's README and the requirements summary, named by path (`docs/XDD/specs/<id>-…/`);
   - with `--issue <n>`: `gh issue view <n> --json title,body` for the problem, and `Closes #<n>` as the last line.
4. Verification names what was run and what it printed: the `--test-cmd` command and its counts, and the baseline failures when there are any.
5. The body describes the change only: no findings, fixes or rejections of this review, and no "reviewed" claims. The script's `summary` block is appended after the last round and is the only place the review appears.

Redraft only when the changed-file list differs from the previous round; then rewrite the parts the new files change and keep the rest.
