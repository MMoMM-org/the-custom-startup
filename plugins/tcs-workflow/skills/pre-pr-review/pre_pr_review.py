#!/usr/bin/env python3
"""The rules of the pre-PR review that the model must not decide (spec 033, C3).

    python3 <plugin>/skills/pre-pr-review/pre_pr_review.py <command> [options]

Commands: init, round, record, reject, carry, verdict, summary, yolo-log,
skipped-note, clear. Every command prints `key=value` lines, one per fact
(summary and skipped-note print a Markdown block), and exits 0 on success,
2 on a refusal the skill must act on (with `reason=`), 3 when a round is not
reviewed, 64 on a usage error or missing state. The refusals (`reason=`):
init `dirty`, `no_base`, `empty_diff`, `state_path`; round `dirty`, `limit`,
`empty_diff`, `no_title` (and exit 3 `delimiter`); record `head_moved`,
`recorded` (that pass already holds a valid reply; an invalid or missing
pass is recorded again); reject `empty_reason`; carry `no_reason`; verdict
`head_moved`; yolo-log `state_path`, `yolo_log`; clear `state_path`; any
command `git`. Paths and model text in the output are escaped (`\\xNN` for
control and non-UTF-8 bytes); on a line with several fields (`finding=`,
`candidate=`) a free-text value also has `=` as `\\x3d`, so every `=` on such
a line is a separator.

Run from the installed plugin, never from the checkout under review (ADR-4).
Standard library only; Python 3.11+.
"""

from __future__ import annotations

import argparse
import datetime
import hashlib
import os
import sys
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))

from pre_pr_review_lib import paths, state  # noqa: E402
from pre_pr_review_lib.paths import GitError, escape_field, escape_path  # noqa: E402
from pre_pr_review_lib.verdict import (  # noqa: E402
    PassResult, Rejection, is_brief_incomplete, is_usable, parse_reply,
)

EXIT_OK = 0
EXIT_REFUSED = 2
EXIT_UNREVIEWED = 3
EXIT_USAGE = 64

YOLO_LOG = Path("docs") / "ai" / "memory" / "yolo-review.md"


class Usage(Exception):
    """A usage error or missing state: exit 64."""


class Refused(Exception):
    """A refusal the skill must act on: exit 2 with `reason=`."""

    def __init__(self, reason: str, **facts: str):
        super().__init__(reason)
        self.reason = reason
        self.facts = facts


class _Parser(argparse.ArgumentParser):
    def error(self, message):  # argparse would exit 2, which means "refused" here
        raise Usage(message)


def out(key: str, value) -> None:
    print(f"{key}={value}")


# ---------------------------------------------------------------------------
# git


def git(root, *args: str, what: str) -> str:
    return paths._git(root, list(args), what).decode("utf-8", "surrogateescape")


def worktree_root() -> Path | None:
    try:
        top = git(Path.cwd(), "rev-parse", "--show-toplevel", what="rev-parse").strip()
    except GitError:
        return None
    return Path(top) if top else None


def head_of(root) -> str:
    return git(root, "rev-parse", "--verify", "HEAD^{commit}", what="rev-parse HEAD").strip()


def is_dirty(root) -> bool:
    """Tracked changes only (CON-3)."""
    return git(root, "status", "--porcelain", "--untracked-files=no", what="status").strip() != ""


def default_branch(root) -> str:
    try:
        ref = git(root, "symbolic-ref", "--quiet", "refs/remotes/origin/HEAD", what="symbolic-ref").strip()
    except GitError:
        return "main"
    prefix = "refs/remotes/origin/"
    return ref[len(prefix):] if ref.startswith(prefix) and len(ref) > len(prefix) else "main"


def current_branch(root) -> str:
    try:
        return git(root, "symbolic-ref", "--quiet", "--short", "HEAD", what="symbolic-ref HEAD").strip()
    except GitError:
        return "HEAD"  # detached


def resolve_base(root, default: str) -> str:
    try:
        return git(root, "merge-base", f"refs/remotes/origin/{default}", "HEAD", what="merge-base").strip()
    except GitError:
        raise Refused("no_base") from None


def need_root() -> Path:
    root = worktree_root()
    if root is None:
        raise Usage("not inside a git worktree")
    return root


def need_state(root) -> state.ReviewState:
    try:
        loaded = state.load(root)
    except state.StateError as exc:
        raise Usage(str(exc)) from None
    if loaded is None:
        raise Usage("no state: run init first")
    return loaded


def need_round(st: state.ReviewState, n: int | None) -> state.Round:
    rnd = st.last_round() if n is None else st.get_round(n)
    if rnd is None:
        raise Usage("no such round")
    return rnd


# ---------------------------------------------------------------------------
# Commands


def cmd_init(args) -> int:
    root = worktree_root()
    if root is None:
        raise Refused("no_base")
    if is_dirty(root):
        raise Refused("dirty")
    default = default_branch(root)
    base = resolve_base(root, default)
    branch = current_branch(root)
    if not paths.changed_entries(root, base, "HEAD"):
        raise Refused("empty_diff")
    config = paths.load_config(root, base)

    try:
        previous = state.load(root)
    except state.StateError:
        previous = None
    kept = previous is not None and previous.branch == branch and previous.base == base
    try:
        state.prepare_dir(root, reset=not kept)
    except state.StateError:
        raise Refused("state_path") from None
    if kept:
        st = previous
        st.route, st.default = args.route, default
    else:
        st = state.ReviewState(route=args.route, branch=branch, default=default, base=base)
    st.config = {"status": config.status, "add": list(config.add), "remove": list(config.remove)}
    if config.reason is not None:
        st.config["reason"] = config.reason
    state.save(root, st)

    out("base", base)
    out("default", escape_path(default))
    out("branch", escape_path(branch))
    print(config.status_line())
    out("state", "kept" if kept else "new")
    return EXIT_OK


def _read_text(path: Path, label: str) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="surrogateescape")
    except OSError:
        raise Usage(f"{label}: unreadable") from None


def _optional_text(given: str | None, fallback: Path, label: str) -> str:
    if given is not None:
        return _read_text(Path(given), label)
    return _read_text(fallback, label) if fallback.is_file() else ""


def _config_of(st: state.ReviewState) -> paths.Config:
    cfg = st.config or {}
    if cfg.get("status") != "ok":
        return paths.Config()
    return paths.Config(add=list(cfg.get("add", [])), remove=list(cfg.get("remove", [])), status="ok")


def cmd_round(args) -> int:
    root = need_root()
    st = need_state(root)
    folder = state.state_dir(root)
    if is_dirty(root):
        raise Refused("dirty")
    head = head_of(root)

    last = st.last_round()
    # An incomplete round (a dispatched pass not recorded valid) is replaced (same N);
    # only complete rounds use up the limit.
    replace = last is not None and not last.is_complete()
    n = last.n if replace else len(st.rounds) + 1
    beyond = n > state.ROUND_LIMIT
    if beyond and not args.extend:
        raise Refused("limit", round=str(n))

    entries = paths.changed_entries(root, st.base, head)
    if not entries:
        raise Refused("empty_diff")
    hits = paths.pass2_paths(entries, paths.effective_patterns(_config_of(st)))
    blocked = paths.unreviewable(root, st.base, head, entries)

    title = _optional_text(args.title_file, folder / "title.txt", "title file")
    if not title.strip():
        raise Refused("no_title")  # the body may be empty; a change without a title is not reviewable
    body = _optional_text(args.body_file, folder / "body.md", "body file")
    files = state.file_list(entries)
    diff = git(root, "diff", "--no-color", "--no-ext-diff", "--no-textconv", "--no-renames",
               "--submodule=short", "--src-prefix=a/", "--dst-prefix=b/", "--end-of-options",
               st.base, head, what="diff")
    token = state.choose_delimiter([title, body, files, diff])
    if token is None:
        print("reason=delimiter")
        return EXIT_UNREVIEWED

    text = state.build_input(token, title, body, st.base, head, files, diff)
    data = text.encode("utf-8", "surrogateescape")
    input_path = folder / f"round-{n}.input.md"
    state.atomic_write(input_path, text)
    if replace:
        for key in ("1", "2"):
            stale = folder / f"round-{n}-pass-{key}.json"
            if stale.is_file() and not stale.is_symlink():
                stale.unlink()
        st.rounds.pop()
        st.rejections = [r for r in st.rejections if r.round != n]
        if last.extended:
            st.extended -= 1

    rnd = state.Round(n=n, head=head, input_sha256=hashlib.sha256(data).hexdigest(), pass2=bool(hits),
                      pass2_paths=hits, unreviewable=blocked, tests=args.tests, extended=beyond)
    st.rounds.append(rnd)
    if beyond:
        st.extended += 1
    state.save(root, st)

    out("round", n)
    out("head", head)
    out("pass2", "yes" if rnd.pass2 else "no")
    out("pass2_paths", len(hits))
    out("unreviewable", blocked if blocked else "no")
    out("input", escape_path(str(input_path.resolve())))
    out("delimiter", token)
    out("passes", ",".join(rnd.dispatched()))
    return EXIT_OK


def cmd_record(args) -> int:
    root = need_root()
    st = need_state(root)
    rnd = need_round(st, args.round)
    key = str(args.pass_no)
    if key not in rnd.dispatched():
        raise Usage(f"round {rnd.n} does not dispatch pass {key}")
    if head_of(root) != rnd.head:
        raise Refused("head_moved")
    if is_usable(rnd.passes.get(key)):
        # A valid reply is kept: recording over it would renumber findings the
        # session may already have rejected. Only an invalid or missing pass is
        # recorded again.
        raise Refused("recorded", round=str(rnd.n), **{"pass": key})
    try:
        raw = Path(args.file).read_bytes()
    except OSError:
        raise Usage("reply file: unreadable") from None
    try:
        result = parse_reply(raw.decode("utf-8"))
    except UnicodeDecodeError:
        result = PassResult(valid=False, error="output: not UTF-8")
    if result.valid and is_brief_incomplete(result):
        # The reviewer reviewed nothing: the brief is rebuilt and the pass re-dispatched.
        result = PassResult(valid=False, error="reply: the brief is incomplete")
    state.assign_ids(result, rnd.n, key)
    rnd.passes[key] = result
    rnd.verdict = None
    state.save(root, st)

    out("pass", key)
    out("valid", "yes" if result.valid else "no")
    if not result.valid:
        out("error", escape_path(result.error or ""))
        return EXIT_UNREVIEWED
    out("downgraded", "yes" if result.downgraded else "no")
    out("findings", len(result.findings))
    for f in result.findings:
        line = f.line if f.line is not None else "-"
        print(f"finding={escape_field(f.id)} severity={escape_field(f.severity)} path={escape_field(f.path)} "
              f"line={line} title={state.one_line(f.title, field=True)}")
    for new_id, earlier in state.candidates(st, rnd.n, result.findings):
        print(f"candidate={escape_field(new_id)} same_as_maybe={escape_field(earlier)}")
    return EXIT_OK


def _current_ids(rnd: state.Round) -> set[str]:
    return {f.id for f in state.round_findings(rnd) if f.id is not None}


def cmd_reject(args) -> int:
    root = need_root()
    st = need_state(root)
    rnd = need_round(st, None)
    if not args.reason.strip():
        raise Refused("empty_reason")
    if args.id not in _current_ids(rnd):
        raise Usage("unknown finding id")
    st.set_rejection(Rejection(id=args.id, reason=args.reason.strip(), round=rnd.n))
    rnd.verdict = None
    state.save(root, st)
    out("rejected", args.id)
    return EXIT_OK


def cmd_carry(args) -> int:
    root = need_root()
    st = need_state(root)
    rnd = need_round(st, None)
    if args.id not in _current_ids(rnd):
        raise Usage("unknown finding id")
    index = st.finding_index()
    if args.same_as not in index or index[args.same_as][1] >= rnd.n:
        raise Usage("unknown earlier finding id")
    earlier = st.rejection(args.same_as)
    if earlier is None or not earlier.reason.strip():
        raise Refused("no_reason")
    st.set_rejection(Rejection(id=args.id, reason=earlier.reason, round=rnd.n, same_as=args.same_as))
    rnd.verdict = None
    state.save(root, st)
    out("carried", args.id)
    out("same_as", args.same_as)
    return EXIT_OK


def cmd_verdict(args) -> int:
    root = need_root()
    st = need_state(root)
    rnd = need_round(st, args.round)
    # A verdict covers the round's head only: new code needs a new round.
    if head_of(root) != rnd.head:
        raise Refused("head_moved")
    # Computed from the stored passes and rejections only, so a re-run without a
    # new round returns the stored verdict; `record`, `reject` and `carry` reset it.
    verdict, open_ = state.evaluate(st, rnd)
    if rnd.verdict != verdict:
        rnd.verdict = verdict
        state.save(root, st)
    out("verdict", verdict)
    out("round", rnd.n)
    out("head", rnd.head)
    out("open", len(open_))
    out("rejected", sum(1 for r in st.rejections if r.round == rnd.n))
    out("pass2", "yes" if rnd.pass2 else "no")
    return EXIT_UNREVIEWED if verdict == "unreviewed" else EXIT_OK


def cmd_summary(args) -> int:
    root = need_root()
    st = need_state(root)
    sys.stdout.write(state.summary_text(st, yolo=args.yolo, head=head_of(root)))
    return EXIT_OK


def _log_target(root: Path) -> Path:
    """The YOLO log under `root`, its missing folders created as real ones.
    A branch can commit `docs`, a folder below it or the log itself as a
    symlink (or as a file where a folder belongs): refuse, never follow it."""
    current = Path(root)
    parts = YOLO_LOG.parts
    try:
        for depth, part in enumerate(parts, start=1):
            current = current / part
            last = depth == len(parts)
            if current.is_symlink():
                raise Refused("state_path")
            if not current.exists():
                if not last:
                    current.mkdir()
                continue
            if (last and not current.is_file()) or (not last and not current.is_dir()):
                raise Refused("state_path")
        if not current.resolve().is_relative_to(Path(root).resolve()):
            raise Refused("state_path")
    except OSError:
        raise Refused("yolo_log") from None
    return current


def _append_log(target: Path, text: str) -> None:
    try:
        fd = os.open(target, os.O_RDWR | os.O_APPEND | os.O_CREAT | getattr(os, "O_NOFOLLOW", 0), 0o644)
    except OSError:
        raise Refused("yolo_log") from None
    with os.fdopen(fd, "r+b") as handle:
        try:
            existing = handle.read().decode("utf-8")
        except UnicodeDecodeError:
            raise Refused("yolo_log") from None
        except OSError:
            raise Refused("yolo_log") from None
        prefix = "\n" if existing and not existing.endswith("\n") else ""
        try:
            handle.write((prefix + text).encode("utf-8"))
        except OSError:
            raise Refused("yolo_log") from None


def cmd_yolo_log(args) -> int:
    root = need_root()
    st = need_state(root)
    entries = state.yolo_entries(st, datetime.date.today().isoformat())
    if entries:
        _append_log(_log_target(root), "".join(entries))
    out("logged", len(entries))
    out("file", escape_path(str(YOLO_LOG)))
    return EXIT_OK


def cmd_skipped_note(args) -> int:
    if not args.reason.strip():
        raise Usage("empty reason")
    sys.stdout.write(state.skipped_text(args.reason))
    return EXIT_OK


def cmd_clear(args) -> int:
    root = worktree_root()
    if root is None:
        out("cleared", "no")
        return EXIT_OK
    try:
        removed = state.remove_dir(root)
    except state.StateError:
        raise Refused("state_path") from None
    out("cleared", "yes" if removed else "no")
    return EXIT_OK


# ---------------------------------------------------------------------------
# Entry point


def build_parser() -> _Parser:
    parser = _Parser(prog="pre_pr_review.py", description="Rules of the pre-PR review.")
    sub = parser.add_subparsers(dest="command", parser_class=_Parser)

    p = sub.add_parser("init")
    p.add_argument("--route", required=True, choices=state.ROUTES)
    p.set_defaults(func=cmd_init)

    p = sub.add_parser("round")
    p.add_argument("--title-file")
    p.add_argument("--body-file")
    p.add_argument("--tests", choices=state.TEST_RESULTS, default="not_run")
    p.add_argument("--extend", action="store_true")
    p.set_defaults(func=cmd_round)

    p = sub.add_parser("record")
    p.add_argument("--round", type=int)
    p.add_argument("--pass", dest="pass_no", type=int, choices=(1, 2), required=True)
    p.add_argument("--file", required=True)
    p.set_defaults(func=cmd_record)

    p = sub.add_parser("reject")
    p.add_argument("--id", required=True)
    p.add_argument("--reason", required=True)
    p.set_defaults(func=cmd_reject)

    p = sub.add_parser("carry")
    p.add_argument("--id", required=True)
    p.add_argument("--same-as", dest="same_as", required=True)
    p.set_defaults(func=cmd_carry)

    p = sub.add_parser("verdict")
    p.add_argument("--round", type=int)
    p.set_defaults(func=cmd_verdict)

    p = sub.add_parser("summary")
    p.add_argument("--yolo", action="store_true")
    p.set_defaults(func=cmd_summary)

    sub.add_parser("yolo-log").set_defaults(func=cmd_yolo_log)

    p = sub.add_parser("skipped-note")
    p.add_argument("--reason", required=True)
    p.set_defaults(func=cmd_skipped_note)

    sub.add_parser("clear").set_defaults(func=cmd_clear)
    return parser


def main(argv: list[str] | None = None) -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="backslashreplace")
    except (AttributeError, ValueError):
        pass
    parser = build_parser()
    try:
        args = parser.parse_args(argv)
        if getattr(args, "func", None) is None:
            raise Usage("no command")
        return args.func(args)
    except Usage as exc:
        print(f"usage error: {exc}", file=sys.stderr)
        parser.print_usage(sys.stderr)
        return EXIT_USAGE
    except Refused as exc:
        out("reason", exc.reason)
        for key, value in exc.facts.items():
            out(key, value)
        return EXIT_REFUSED
    except GitError as exc:
        out("reason", "git")
        out("error", escape_path(str(exc)))
        return EXIT_REFUSED
    except state.StateError as exc:
        print(f"usage error: {exc}", file=sys.stderr)
        return EXIT_USAGE


if __name__ == "__main__":
    sys.exit(main())
