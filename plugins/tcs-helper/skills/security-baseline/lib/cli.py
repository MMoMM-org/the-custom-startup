"""The one entry point the security-baseline skill runs (spec 025, K2, ADR-1).

    python3 -I -B <abs path>/lib/cli.py audit [--project <dir>]
                                              [--profile macos-host|linux-native|container]
    python3 -I -B <abs path>/lib/cli.py plan  [--project <dir>] [--profile <p>]
                                              [--sandbox-confirmed]
                                              [--select <change_id>]... [--deselect <change_id>]...
                                              [--move <change_id>=user|project|local]...
    python3 -I -B <abs path>/lib/cli.py apply --plan <plan_id> [--project <dir>]

`audit` reads the settings files, the plugin inventory and the machine, and
prints one AuditReport. It writes nothing anywhere: no state, no temporary
file, and with `-B` no `__pycache__` in the skill directory.

`plan` reads the same and prints one PlanReport: per settings file the
proposed changes and a diff of what `apply` would write. It writes no
settings file. It writes one plan record (the approval `apply` asks for)
into the state directory, only after the report is complete and only when
the report shows everything `apply` would write (`approvable`).

`apply` is the only verb that writes a settings file, and it prints one
ApplyReport. It takes the id of a plan and nothing that could change what is
written: the selection, the moves, an explicit profile and the sandbox
confirmation come from the plan record. Holding the state lock, it reads the
record, computes the plan again from the files as they are now (the sandbox
probe included) and compares the identity. It marks the record as used before
the first write, then writes the files in the order user, project, local,
each through `writer`, which is told the pointers of the selected changes and
refuses a file whose planned content differs from the live file anywhere
else. A file that cannot be written is reported with its error and the others
are still written.

The state, planner and writer modules are loaded by `plan` and `apply` alone.

**Exit codes:** 0 the verb ran, with or without gaps (the verdict is in the
JSON; for `apply`, the outcome of each file is, also when a file or every
file failed); 1 an uncaught exception, left as Python's own code so a crash
is never read as a verdict; 2 usage (argparse's own code, also a `--project`
that is not a directory, an unknown change id, a bad `--move` or text that is
no plan id); 3 a precondition failed (unsupported Python; for `plan` and
`apply` also an unsupported platform or an unusable state directory; for
`apply` also a user settings directory inside the project, a location
variable set by the repository's settings, a plan that is unknown, expired,
already applied, not approvable or no longer what the files give, and a held
state lock), nothing written.

**Order of checks:** argparse, then the interpreter version (before any
sibling import), then the verb.

**Where the user's files are:** `HOME`, `CLAUDE_CONFIG_DIR` and
`XDG_STATE_HOME` come from the environment, and Claude Code hands the `env`
of a settings file to the shell this tool runs in. `plan` and `apply` refuse
(exit 3) when the project or local settings set one of the three, and when
the user settings directory resolves inside the project or its repository.
`audit` still runs and names either under `coverage.unaudited`: the user
layer it read may not be the user's.

**Output:** one JSON document on exit 0 only, `ensure_ascii=True`, written to
`sys.stdout.buffer`. Help and messages go to stderr. The CLI never prompts.

**PlanReport:** `targets[]` holds `scope`, the labelled `path`, the hashes,
`writable`/`refuse_reason`, the `changes` (id, kind, pointer, check,
from_finding, default_selected, selected, flags, `value_shortened`, and the
value under `evidence.value`) and, under `evidence`, the `real_path` and the
`diff`. A diff is file content, so it stands under `evidence`; its first
line is the header `scope · real path · profile (DETECTED|EXPLICIT) · plan
<short>`.

**What is shown is what is written (ADR-2):** the value of a selected change
and every added or removed diff line are shown whole; `plan_report` describes
what may be shortened or cut instead. A report that cannot show everything
`apply` would write carries `approvable: false` and no `plan_id`; no plan
record is written for it, and `apply` refuses a record for such a plan.
Every other report carries `approvable: true`.

**ApplyReport:** `plan_id` and `results[]`, one entry per file written or
tried, in the order of the writes: `scope`, the labelled `path`, `written`,
`verified`, `restored`, `refused`, `error` (a code of `writer.MESSAGES`, or
null), `message` (its fixed text), `backup` (`<state>/backups/<name>`, null
when the file was new) and, under `evidence`, the `real_path` and the real
path of the `backup`. No setting and no file content is in it.

**What leaves the `evidence` fields:** nothing a file or a directory name
could word. Evidence is rendered by `render`; fix texts come from templates;
file paths outside evidence are shown relative to a labelled root
(`<project>/.claude/settings.json`), and the real paths of those roots stand
under `roots.evidence`. The finished report is checked once more with
`render.untrusted_outside_evidence` before it is printed.

**`mcp_servers`:** every configured server with where it comes from (name,
origin, scope of the file, labelled path, plugin). The configuration of a
server (command, arguments, environment, headers, URL) is never read into
the report.

**Test seam:** `main(argv, world=World(...))`. A `World` holds what `audit`
would otherwise take from the machine: platform, environment variables, the
filesystem root of the container markers, the managed-settings directory, the
sandbox probe, the process reader, the binary lookup. It is a parameter of
`main` only. No flag and no environment variable reaches it, so nothing a
repository ships can replace the probe.

Stdlib only, Python 3.11+. This file itself must still parse on an older
interpreter, so the version check can refuse cleanly.
"""

from __future__ import annotations

import argparse
import dataclasses
import json
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Any, Callable, Mapping, Optional

LIB_DIR = Path(__file__).resolve().parent

MIN_PYTHON = (3, 11)
SCHEMA_VERSION = 1
EXIT_OK = 0
EXIT_USAGE = 2
EXIT_REFUSED = 3

PROFILES = ("macos-host", "linux-native", "container")
PLUGIN_NAME = "tcs-helper"
UNKNOWN_VERSION = "unknown"
GIT_TIMEOUT_SECONDS = 5
GIT_FAILED_UNAUDITED = "repository settings (git lookup failed)"
USER_DIR_UNAUDITED = "user settings (their directory is inside the audited project)"
REDIRECT_UNAUDITED = "user settings (location may be redirected: %s)"
REDIRECT_SCOPES = ("project", "local")  # the settings files a repository can ship
USER_DIR_IN_PROJECT = (
    "the user settings directory resolves inside the audited project "
    "(HOME or CLAUDE_CONFIG_DIR points into it); nothing was written"
)
LOCATION_REDIRECTED = (
    "%s: where the user settings and the state directory are cannot be trusted; "
    "remove the variable from those settings; nothing was written"
)
UNREADABLE_REDIRECT_UNAUDITED = "user settings (location may be redirected: unreadable %s settings)"
LOCATION_UNREADABLE = (
    "%s settings could not be read strictly; fix the file before setup; nothing was written"
)
SETUP_PLATFORMS = ("darwin", "linux")
TARGET_SCOPES = ("user", "project", "local")
MOVE_USAGE = "--move takes <change_id>=user|project|local, once per change"
PLAN_ID_USAGE = "--plan takes the plan_id a plan report gave (64 hex characters)"
SETUP_UNSUPPORTED = "setup is not supported on this platform; audit still runs"
REVIEW_AGAIN = "nothing was written; run plan again and review the new diffs"
PLAN_NOT_USABLE = {
    "unknown": "no plan with this id is waiting to be applied",
    "expired": "this plan has expired",
    "consumed": "this plan was already applied",
}
PLAN_CHANGED = (
    "target changed since review: the settings, the machine or the tool are no longer "
    "what the plan was shown for"
)
PLAN_NOT_SHOWN_WHOLE = "this plan cannot be approved: its report could not show every change"
PROBE_NOT_PASSED = "the plan holds sandbox keys and the sandbox probe does not pass now"
PLAN_NOT_MARKED = "the plan could not be marked as used"
STATE_LABEL = "<state>"
FIX_TEMPLATE_ERROR = "fix-template-error"
# Servers listed per origin before the rest is counted: a repository's
# `.mcp.json` cannot fill the report and push the findings out of it.
MCP_SERVERS_PER_ORIGIN = 20

_PLUGIN_MANIFEST = LIB_DIR.parents[2] / ".claude-plugin" / "plugin.json"
_PLUGIN_VERSION_RE = re.compile(r"[0-9]{1,9}(\.[0-9]{1,9}){0,3}")
_CHANGE_ID_RE = re.compile(r"(user|project|local):(/[A-Za-z]{1,64}){1,4}:[0-9a-f]{8}")
_PLAN_ID_RE = re.compile(r"[0-9a-f]{64}")
_DEFAULT: Any = object()


class _Usage(Exception):
    """Arguments rejected after parsing: exit 2."""


class _Refused(Exception):
    """A precondition of the verb failed: exit 3, nothing written."""


@dataclasses.dataclass(frozen=True)
class _Located:
    """Where one run works: known before any settings file is read."""

    platform: str
    environ: Any
    home: str
    config_dir: Optional[str]
    project_dir: str
    repo_root: Optional[str]


@dataclasses.dataclass(frozen=True)
class _Observed:
    """What one run read: the paths, the settings files, the machine and the
    context the checks run on."""

    environ: Any
    home: str
    config_dir: Optional[str]
    project_dir: str
    repo_root: Optional[str]
    system_root: Optional[str]
    git_failed: bool
    sources: list
    env: Any
    probe: Any
    inventory: Any
    context: dict


@dataclasses.dataclass(frozen=True)
class World:
    """What `audit` takes from the machine. Every field left at its default
    is the real thing; tests pass fixtures. See the module docstring."""

    platform: Optional[str] = None  # sys.platform
    environ: Optional[Mapping[str, str]] = None  # os.environ
    filesystem: Any = "/"  # holds the container markers and /proc
    system_root: Any = _DEFAULT  # managed-settings directory; None for none
    probe: Optional[Callable] = None  # platform -> probe.ProbeResult
    proc_reader: Optional[Callable] = None  # see environment.detect
    which: Optional[Callable] = None
    runner: Optional[Callable] = None
    git_toplevel: Optional[Callable] = None  # directory -> repository root or None


class _Parser(argparse.ArgumentParser):
    """Help and usage go to stderr: stdout carries one JSON document or nothing."""

    def print_help(self, file=None):
        super().print_help(file if file is not None else sys.stderr)


def _parser() -> argparse.ArgumentParser:
    p = _Parser(prog="cli.py", description="The security-baseline skill's library entry point.")
    sub = p.add_subparsers(dest="verb", required=True, parser_class=_Parser)
    audit = sub.add_parser("audit", help="report the gaps of this machine and project (reads only)")
    audit.add_argument("--project", default=None, metavar="DIR",
                       help="project directory (default: the current directory)")
    audit.add_argument("--profile", choices=PROFILES, default=None,
                       help="use this profile instead of the detected one")
    plan = sub.add_parser("plan", help="propose changes as one diff per settings file "
                                       "(writes no settings file)")
    plan.add_argument("--project", default=None, metavar="DIR",
                      help="project directory (default: the current directory)")
    plan.add_argument("--profile", choices=PROFILES, default=None,
                      help="use this profile instead of the detected one")
    plan.add_argument("--sandbox-confirmed", action="store_true",
                      help="the developer confirmed that /sandbox shows the sandbox active")
    plan.add_argument("--select", action="append", default=[], metavar="CHANGE_ID",
                      help="include this change (repeatable)")
    plan.add_argument("--deselect", action="append", default=[], metavar="CHANGE_ID",
                      help="leave this change out (repeatable)")
    plan.add_argument("--move", action="append", default=[], metavar="CHANGE_ID=SCOPE",
                      help="put this addition into the user, project or local file (repeatable)")
    # No selection, move, profile or confirmation: they come from the plan record.
    apply = sub.add_parser("apply", help="write the settings files of one reviewed plan")
    apply.add_argument("--plan", required=True, metavar="PLAN_ID",
                       help="the plan_id of the plan report that was reviewed")
    apply.add_argument("--project", default=None, metavar="DIR",
                       help="project directory (default: the current directory)")
    return p


def _emit(doc: dict) -> None:
    data = (json.dumps(doc, ensure_ascii=True) + "\n").encode("ascii")
    sys.stdout.buffer.write(data)
    sys.stdout.buffer.flush()


# =============================================================================
# audit
# =============================================================================


def _locate(args, world: World) -> _Located:
    """The platform, the environment and the directories of this run. Reads
    no settings file and writes nothing."""
    import environment

    environ = os.environ if world.environ is None else world.environ
    home = _home(environ)
    project_dir = _project_dir(args.project)
    return _Located(
        platform=sys.platform if world.platform is None else world.platform,
        environ=environ,
        home=home,
        config_dir=_absolute_or_none(environ.get("CLAUDE_CONFIG_DIR")),
        project_dir=project_dir,
        repo_root=_repo_root(project_dir, world, environ, home, environment),
    )


def _observe(where: _Located, profile, world: World) -> _Observed:
    """Read the settings files, the inventory and the machine. PROFILE is the
    explicit profile, or None to detect it. Writes nothing."""
    import effective
    import environment
    import inventory
    import layers
    import probe
    import refdata

    platform, environ, home = where.platform, where.environ, where.home
    config_dir, project_dir, repo_root = where.config_dir, where.project_dir, where.repo_root
    system_root = _system_root(world, platform, layers)

    git_failed = repo_root is None and _nearest_git_marker(project_dir) is not None
    sources = layers.discover(project_dir, repo_root, home, config_dir, system_root)
    env = environment.detect(
        platform,
        # A `claude` anywhere in the repository is untrusted, not only one
        # below the start directory.
        environment.Roots(Path(world.filesystem), Path(repo_root or project_dir)),
        environ,
        _layer_env_keys(sources, layers.SETTINGS_SCOPES, environment.CONTAINER_ENV_KEY),
        profile,
        world.proc_reader,
        world.which,
        runner=world.runner,
    )
    env = _with_unreadable_layers_named(
        env, sources, layers.SETTINGS_SCOPES, environment.CONTAINER_ENV_KEY,
    )
    probe_result = (world.probe or probe.run_probe)(env.platform)

    keys = refdata.load_keys()
    found = inventory.scan(home, repo_root)
    context = {
        "sources": sources,
        "env": env,
        "probe": probe_result,
        "keys": keys,
        "credentials": refdata.load_credentials(),
        "commands": refdata.load_commands(),
        "inventory": found,
        "home": Path(home),
        "effective_of": _memoised(
            lambda key: effective.effective(key, sources, keys.rules[key], env.claude_version)
        ),
    }
    return _Observed(
        environ=environ, home=home, config_dir=config_dir, project_dir=project_dir,
        repo_root=repo_root, system_root=system_root, git_failed=git_failed,
        sources=sources, env=env, probe=probe_result, inventory=found, context=context,
    )


def _audit(args, world: World) -> dict:
    import checks
    import environment
    import layers
    import render
    import verdict

    seen = _observe(_locate(args, world), args.profile, world)
    sources, env, probe_result, found = seen.sources, seen.env, seen.probe, seen.inventory
    names = render.NameTable()
    roots = _roots(seen.project_dir, seen.repo_root, seen.config_dir, seen.home, seen.system_root)
    raw = [
        _with_rendered_evidence(item, rendered, render, roots, names)
        for item, rendered in checks.run_all(seen.context)
    ]
    gaps, accepted, info, summary, coverage = verdict.finalise(
        raw, env.profile, verdict.profile_exceptions,
        sources=sources, settings_flag=env.settings_flag,
    )

    not_audited = []
    if seen.git_failed:
        # A repository marks the project, yet its root is unknown: repository-level settings
        # were not read, and the report says so.
        not_audited.append(GIT_FAILED_UNAUDITED)
    # The user layer that was read may be a file the repository chose.
    if _user_dir_in_project(seen, environment):
        not_audited.append(USER_DIR_UNAUDITED)
    not_audited.extend(
        REDIRECT_UNAUDITED % setter
        for setter in _location_setters(sources, environment.USER_LOCATION_ENV_KEYS)
    )
    # A file that cannot be read strictly may set a location variable all the same.
    not_audited.extend(
        UNREADABLE_REDIRECT_UNAUDITED % scope for scope in _unreadable_scopes(sources, REDIRECT_SCOPES)
    )
    if not_audited:
        coverage["unaudited"] = [*coverage["unaudited"], *not_audited]
        summary["counts"]["unaudited"] = len(coverage["unaudited"])

    def shown(item):
        return _finding(item, roots, names, render, checks.FIX_TEMPLATES)

    doc = {
        "schema_version": SCHEMA_VERSION,
        "tool_version": _tool_version(),
        "untrusted_notice": render.UNTRUSTED_NOTICE,
        "environment": env.as_dict(),
        "roots": {"evidence": {label: render.render_untrusted(path) for label, path in roots}},
        "sources": [
            {
                "scope": source.scope,
                "path": _shown_path(source.path, roots, names),
                "status": source.status,
                "reason": source.reason,
            }
            for source in sources
        ],
        "coverage": coverage,
        "probe": {
            "result": probe_result.result,
            "reason": probe_result.reason,
            "missing": list(probe_result.missing),
            "context": dict(probe_result.context),
        },
        "mcp_servers": _mcp_servers(
            layers.mcp_servers(
                sources,
                # The inventory keeps no configuration values.
                [{"name": s.name, "path": s.path, "plugin": s.plugin, "config": None}
                 for s in found.plugin_mcp],
                layers.project_keys(seen.project_dir, seen.repo_root),
            ),
            roots, names,
        ),
        "findings": [shown(item) for item in gaps],
        "accepted": [shown(item) for item in accepted],
        "info": [shown(item) for item in info],
        "summary": summary,
    }
    # The indent `_emit` prints with; one byte is left for its final newline.
    doc = render.cap_report(doc, limit=render.REPORT_LIMIT_BYTES - 1, indent=None)
    misplaced = render.untrusted_outside_evidence(doc)
    if misplaced:
        # Only the places are named, never the strings found there.
        raise RuntimeError("file content outside evidence at: " + ", ".join(misplaced))
    return doc


def _home(environ) -> str:
    home = environ.get("HOME") or ""
    if not os.path.isabs(home):
        home = os.path.expanduser("~")
    return os.path.abspath(home)


def _absolute_or_none(value):
    return os.path.abspath(value) if value else None


def _project_dir(given) -> str:
    directory = os.path.realpath(os.getcwd() if given is None else given)
    if not os.path.isdir(directory):
        raise _Usage("--project is not a directory")
    return directory


def _repo_root(project_dir, world, environ, home, environment):
    """The repository root containing `project_dir`, or None. An answer that
    does not contain the project is dropped."""
    if world.git_toplevel is not None:
        root = world.git_toplevel(project_dir)
    else:
        root = _git_toplevel(project_dir, environ, home, environment)
    if not isinstance(root, str) or not os.path.isabs(root) or not os.path.isdir(root):
        return None
    root = os.path.realpath(root)
    inside = project_dir == root or project_dir.startswith(root.rstrip(os.sep) + os.sep)
    return root if inside else None


def _git_toplevel(project_dir, environ, home, environment):
    """`git -C <dir> rev-parse --show-toplevel`, or None when git is missing
    or the directory is in no repository.

    git is looked up on the trusted PATH entries only, and never inside the
    repository: the nearest ancestor holding a `.git` entry marks it before
    git is asked. The command reads; it takes no lock and writes nothing.
    """
    inside = _nearest_git_marker(project_dir) or project_dir
    git = environment.path_which(environ.get("PATH"), inside)("git")
    if git is None:
        return None
    try:
        done = subprocess.run(  # noqa: S603 - fixed argv, shell=False
            [git, "-C", project_dir, "rev-parse", "--show-toplevel"],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            env={
                "PATH": os.path.dirname(git) + os.pathsep + "/usr/bin:/bin",
                "HOME": home,  # the user's own git config: safe.directory
                "LC_ALL": "C",
                "GIT_OPTIONAL_LOCKS": "0",
            },
            timeout=GIT_TIMEOUT_SECONDS,
            shell=False,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if done.returncode != 0:
        return None
    return os.fsdecode(done.stdout).rstrip("\n") or None


def _system_root(world: World, platform, layers):
    if world.system_root is _DEFAULT:
        return layers.default_system_root(platform)
    return world.system_root


def _user_dir_in_project(where, environment) -> bool:
    """Whether the directory of the user settings is, or resolves, inside the
    project or its repository. WHERE is a `_Located` or an `_Observed`."""
    user_dir = where.config_dir or os.path.join(where.home, ".claude")
    audited = [d for d in (where.project_dir, where.repo_root) if d]
    return environment.resolves_inside(user_dir, audited)


def _location_setters(sources, variables):
    """`["<scope> settings env sets <variable>", ...]` for the VARIABLES that
    the project or local settings set. Scope and variable are fixed names;
    the value is never read."""
    setters = []
    for variable in variables:
        for source in sources:
            if source.scope not in REDIRECT_SCOPES or source.status != "ok":
                continue
            table = source.data.get("env")
            setter = f"{source.scope} settings env sets {variable}"
            if isinstance(table, dict) and variable in table and setter not in setters:
                setters.append(setter)
    return setters


def _require_user_dir_outside_project(where, environment) -> None:
    if _user_dir_in_project(where, environment):
        raise _Refused(USER_DIR_IN_PROJECT)


def _require_no_redirected_location(sources, environment) -> None:
    """`plan` and `apply` write below `HOME`, `CLAUDE_CONFIG_DIR` and
    `XDG_STATE_HOME`: none of them may be what a repository's settings say."""
    setters = _location_setters(sources, environment.LOCATION_ENV_KEYS)
    if setters:
        raise _Refused(LOCATION_REDIRECTED % ", ".join(setters))
    # Claude Code takes the last of two duplicate keys: an unparsed file may set one too.
    # A linked file is not read; the writer's own rule refuses it, as before.
    unparsed = _unreadable_scopes(
        [source for source in sources if source.reason != "symlink"], REDIRECT_SCOPES,
    )
    if unparsed:
        raise _Refused(LOCATION_UNREADABLE % ", ".join(unparsed))


def _nearest_git_marker(directory):
    current = directory
    while True:
        if os.path.lexists(os.path.join(current, ".git")):
            return current
        parent = os.path.dirname(current)
        if parent == current:
            return None
        current = parent


def _layer_env_keys(sources, settings_scopes, container_key):
    """`{variable: [scope, ...]}` for the variables settings files set in
    `env`. A settings file that exists but could not be read may set the
    container variable, so it is listed as setting it: the variable then
    never selects the profile that accepts bypass mode."""
    names = {}
    for source in sources:
        if source.scope not in settings_scopes or source.status == "absent":
            continue
        if source.status == "ok":
            table = source.data.get("env")
            variables = list(table) if isinstance(table, dict) else []
        else:
            variables = [container_key]
        for variable in variables:
            scopes = names.setdefault(variable, [])
            if source.scope not in scopes:
                scopes.append(source.scope)
    return names


def _unreadable_scopes(sources, settings_scopes):
    """Scopes with a settings file that exists and could not be read."""
    scopes = []
    for source in sources:
        if (source.scope in settings_scopes and source.status not in ("ok", "absent")
                and source.scope not in scopes):
            scopes.append(source.scope)
    return scopes


def _with_unreadable_layers_named(env, sources, settings_scopes, container_key):
    """`env` with its note on the ignored container variable reworded.

    `environment.detect` is told that an unreadable layer sets the variable
    (`_layer_env_keys`) and so writes "set by <scopes> settings" for all of
    them. Nothing is known about what an unreadable file sets: its scopes
    are taken out of that note and named in one of their own.
    """
    unreadable = _unreadable_scopes(sources, settings_scopes)
    ignored = f"env:{container_key} ignored"
    if not unreadable or not any(note.startswith(ignored) for note in env.profile_evidence):
        return env
    readable = [source for source in sources if source.status == "ok"]
    setters = _layer_env_keys(readable, settings_scopes, container_key).get(container_key, [])
    notes = []
    if setters:
        notes.append(f"{ignored}: set by {', '.join(setters)} settings")
    notes.append(f"{ignored}: unreadable {', '.join(unreadable)} settings may set {container_key}")
    evidence = []
    for note in env.profile_evidence:
        if note.startswith(ignored):
            evidence.extend(notes)
            notes = []
        else:
            evidence.append(note)
    return dataclasses.replace(env, profile_evidence=type(env.profile_evidence)(evidence))


def _mcp_servers(servers, roots, names):
    """The `mcp_servers` block: where each server comes from, never what it
    runs. The first MCP_SERVERS_PER_ORIGIN of an origin are listed, the rest
    of it counted in one `{origin, more}` entry."""
    listed, counts = [], {}
    for server in servers:
        counts[server.origin] = counts.get(server.origin, 0) + 1
        if counts[server.origin] > MCP_SERVERS_PER_ORIGIN:
            continue
        listed.append({
            "name": names.render(server.name),
            "origin": server.origin,
            "scope": server.scope,
            "path": _shown_path(server.path, roots, names),
            "plugin": names.render(server.plugin) if server.plugin is not None else None,
        })
    out = []
    for position, entry in enumerate(listed):
        out.append(entry)
        origin = entry["origin"]
        last_of_origin = all(later["origin"] != origin for later in listed[position + 1:])
        if last_of_origin and counts[origin] > MCP_SERVERS_PER_ORIGIN:
            out.append({"origin": origin, "more": counts[origin] - MCP_SERVERS_PER_ORIGIN})
    return out


def _memoised(function):
    cache = {}

    def cached(key):
        if key not in cache:
            cache[key] = function(key)
        return cache[key]

    return cached


def _with_rendered_evidence(item, already_rendered, render, roots, names):
    finish = render.render_strings if already_rendered else render.render_untrusted
    labelled = _label_evidence_files(item.evidence, roots, names)
    return dataclasses.replace(item, evidence=finish(labelled))


def _label_evidence_files(node, roots, names):
    """EVIDENCE with the `file` of every `{scope, file, value}` entry (the files a
    value was set in or overridden in) shown as `<label>/<tail>`, so that a long
    path is not cut in the middle of its name."""
    if isinstance(node, dict):
        labelled = {key: _label_evidence_files(item, roots, names) for key, item in node.items()}
        if isinstance(node.get("file"), str) and "scope" in node and "value" in node:
            labelled["file"] = _shown_path(node["file"], roots, names)
        return labelled
    if isinstance(node, (list, tuple)):
        return [_label_evidence_files(item, roots, names) for item in node]
    return node


# --- paths outside evidence ---------------------------------------------------


def _roots(project_dir, repo_root, config_dir, home, system_root):
    """`(label, directory)` pairs, the longest directory first, so that a
    path is shown below the closest root."""
    labelled = [("<project>", project_dir)]
    if repo_root and repo_root != project_dir:
        labelled.append(("<repo>", repo_root))
    if config_dir:
        labelled.append(("<config>", config_dir))
    labelled.append(("<plugins>", os.path.join(home, ".claude", "plugins")))  # inventory.scan
    labelled.append(("~", home))
    if system_root:
        labelled.append(("<managed>", system_root))
    return sorted(labelled, key=lambda pair: -len(pair[1]))


def _shown_path(path, roots, names):
    """`path` as `<label>/<tail>`. A tail that is not a plain name becomes a
    numbered placeholder, and so does a path below no root: a directory or
    file name never words a field outside evidence."""
    if not path:
        return ""
    for label, directory in roots:
        if path == directory:
            return label
        prefix = directory.rstrip(os.sep) + os.sep
        if path.startswith(prefix):
            return label + "/" + names.render(path[len(prefix):])
    return names.render(path)


def _finding(item, roots, names, render, templates):
    return {
        "id": item.id,
        "check": item.check,
        "severity": item.severity,
        "status": item.status,
        "layer": item.layer,
        "scope": names.render(item.scope) if item.scope else "",
        "file": _shown_path(item.file, roots, names),
        "evidence": item.evidence,
        "fix": _fix(item.fix, render, templates),
        "accepted": item.accepted,
        "accepted_reason": item.accepted_reason,
    }


def _fix(fix, render, templates):
    """The fix as template id, parameters and text. A fix the template table
    cannot fill is replaced by the fallback, and nothing of it is shown."""
    try:
        template, params = fix["template"], dict(fix["params"])
        return {
            "template": template,
            "params": params,
            "text": render.fix_text(template, params, templates),
        }
    except (render.FixTemplateError, KeyError, TypeError, ValueError):
        return {
            "template": "no-auto-fix",
            "params": {},
            "text": render.fix_text("no-auto-fix", {}, templates),
            "error": FIX_TEMPLATE_ERROR,
        }


def _tool_version() -> str:
    """The version of the plugin this skill is installed in."""
    import jsonio

    status, data, _format, _reason = jsonio.read_json(str(_PLUGIN_MANIFEST), True)
    if status != "ok" or data.get("name") != PLUGIN_NAME:
        return UNKNOWN_VERSION
    version = data.get("version")
    if isinstance(version, str) and _PLUGIN_VERSION_RE.fullmatch(version):
        return version
    return UNKNOWN_VERSION


# =============================================================================
# plan
# =============================================================================


def _plan(args, world: World) -> dict:
    import environment
    import state

    where = _locate(args, world)
    _require_user_dir_outside_project(where, environment)  # before any file is read
    seen = _observe(where, args.profile, world)
    _require_no_redirected_location(seen.sources, environment)
    _require_setup_support(seen)
    selection = {"select": list(args.select), "deselect": list(args.deselect)}
    moves = _moves(args.move)
    plan = _computed_plan(seen, selection, moves, args.sandbox_confirmed)
    try:
        root = state.state_dir(
            seen.environ, seen.home,
            forbidden=[d for d in (seen.repo_root, seen.project_dir) if d],
        )
        record = state.new_record(
            plan.plan_id, state.utc_now(), selection=selection, moves=moves,
            profile=seen.env.profile, profile_source=seen.env.profile_source,
            sandbox_confirmed=bool(args.sandbox_confirmed),
        )
        doc = _plan_report(seen, plan, record.expires_at)
        # Last, so no approval exists for a report that failed; and none for a
        # report that does not show everything `apply` would write.
        if doc["approvable"]:
            state.save_plan(root, record)
    except state.StateError as e:
        raise _Refused(str(e)) from None
    return doc


def _require_setup_support(seen: _Observed) -> None:
    if seen.env.platform not in SETUP_PLATFORMS or seen.env.profile not in PROFILES:
        raise _Refused(SETUP_UNSUPPORTED)


def _plan_report(seen: _Observed, plan, expires_at) -> dict:
    """The PlanReport of PLAN: what `plan` prints, and what `apply` builds
    again to know that the plan could be shown whole."""
    import plan_report
    import render

    roots = _roots(seen.project_dir, seen.repo_root, seen.config_dir, seen.home, seen.system_root)
    names = render.NameTable()
    return plan_report.build(
        plan, expires_at,
        schema_version=SCHEMA_VERSION,
        tool_version=_tool_version(),
        profile=seen.env.profile,
        profile_source=seen.env.profile_source,
        show_path=lambda path: _shown_path(path, roots, names),
    )


def _write_targets(seen: _Observed):
    """`(allowed, managed_roots)`: the three files the writer accepts and
    the directories it refuses, the same for the plan and for the write."""
    import writer

    allowed = writer.allowed_targets(seen.home, seen.config_dir, seen.project_dir, seen.repo_root)
    managed_roots = None
    if seen.system_root:
        managed_roots = (*writer.MANAGED_ROOTS, seen.system_root)
    return allowed, managed_roots


def _computed_plan(seen: _Observed, selection, moves, sandbox_confirmed):
    """The `planner.Plan` for what `seen` holds. `plan` shows it; `apply`
    calls this with the selection, moves and confirmation of the plan record
    and compares `plan_id`. Reads the three target files, writes nothing."""
    import checks
    import planner
    import writer

    allowed, managed_roots = _write_targets(seen)
    snapshot = planner.Snapshot(
        sources=tuple(seen.sources),
        environment=seen.env,
        probe=seen.probe,
        keys=seen.context["keys"],
        credentials=seen.context["credentials"],
        home=seen.home,
        targets=planner.load_targets(
            seen.sources, {scope: target.path for scope, target in allowed.items()},
        ),
    )
    findings = [item for item, _rendered in checks.run_all(seen.context)]
    try:
        return planner.compute_plan(
            snapshot, findings, selection, moves, bool(sandbox_confirmed), _tool_version(),
            refusal=lambda scope, path: writer.refusal(
                scope, path, targets=allowed, managed_roots=managed_roots,
            ),
        )
    except planner.SelectionError as e:
        raise _Usage(_selection_message(e)) from None


def _moves(pairs) -> dict:
    """`["<id>=<scope>", ...]` as `{id: scope}`. The text given is never echoed."""
    moves = {}
    for pair in pairs:
        change, separator, scope = pair.rpartition("=")
        if not separator or not change or scope not in TARGET_SCOPES:
            raise _Usage(MOVE_USAGE)
        if moves.setdefault(change, scope) != scope:
            raise _Usage(MOVE_USAGE)
    return moves


def _selection_message(error) -> str:
    """Names the change ids at fault. Text that does not have the form of a
    change id is counted, not repeated: it may be anything."""
    wording = {
        "unknown-id": "unknown change id",
        "conflict": "change id both selected and deselected",
        "bad-scope": "change id moved to a file that is not user, project or local",
        "not-movable": "change id that cannot be moved (a removal stays in its own file)",
    }.get(error.reason, "unusable change id")
    named = [i for i in error.ids if isinstance(i, str) and _CHANGE_ID_RE.fullmatch(i)]
    parts = []
    if named:
        parts.append(f"{wording}: {', '.join(named)}")
    other = len(error.ids) - len(named)
    if other:
        parts.append(f"{other} change id(s) not in the form the plan prints")
    return "; ".join(parts) or wording


# =============================================================================
# apply
# =============================================================================


def _apply_verb(args, world: World) -> dict:
    import environment
    import layers
    import state

    if not _PLAN_ID_RE.fullmatch(args.plan):
        raise _Usage(PLAN_ID_USAGE)  # the text given is never echoed
    where = _locate(args, world)
    # Before the state directory is touched; the lock needs POSIX `flock`.
    if environment.platform_name(where.platform) not in SETUP_PLATFORMS:
        raise _Refused(SETUP_UNSUPPORTED)
    # Before the state directory is touched: it may not be the user's either.
    _require_user_dir_outside_project(where, environment)
    _require_no_redirected_location(
        layers.discover(
            where.project_dir, where.repo_root, where.home, where.config_dir,
            _system_root(world, where.platform, layers),
        ),
        environment,
    )
    try:
        root = state.state_dir(
            where.environ, where.home,
            forbidden=[d for d in (where.repo_root, where.project_dir) if d],
        )
        # One apply at a time, from reading the approval to the last write.
        with state.lock(root):
            return _apply_locked(args.plan, where, world, root)
    except state.StateError as e:
        raise _Refused(str(e)) from None


def _apply_locked(plan_id, where: _Located, world: World, root) -> dict:
    import environment
    import planner
    import render
    import state
    import writer

    loaded = state.load_plan(root, plan_id, state.utc_now())
    if loaded.status != state.STATUS_OK:
        raise _refused_plan(PLAN_NOT_USABLE.get(loaded.status, PLAN_NOT_USABLE["unknown"]))
    record = loaded.record

    profile = None
    if record.profile_source == "explicit":
        if record.profile not in PROFILES:
            raise _refused_plan(PLAN_CHANGED)
        profile = record.profile
    seen = _observe(where, profile, world)  # the live files; runs the probe again
    _require_no_redirected_location(seen.sources, environment)  # again, on what is planned from
    _require_setup_support(seen)
    try:
        plan = _computed_plan(seen, record.selection, record.moves, record.sandbox_confirmed)
    except _Usage:  # the stored selection names a change the files no longer give
        raise _refused_plan(PLAN_CHANGED) from None
    if plan.plan_id != plan_id:
        raise _refused_plan(PLAN_CHANGED)
    if not _plan_report(seen, plan, record.expires_at)["approvable"]:
        raise _refused_plan(PLAN_NOT_SHOWN_WHOLE)
    # The probe result is part of the identity; this holds without it too.
    if planner.holds_sandbox_keys(plan.targets) and seen.probe.result != "pass":
        raise _refused_plan(PROBE_NOT_PASSED)

    # Used before the first write: a run that dies half-way cannot be repeated.
    try:
        marked = state.consume(root, plan_id)
    except OSError:
        raise _refused_plan(PLAN_NOT_MARKED) from None
    if not marked:
        raise _refused_plan(PLAN_NOT_USABLE["unknown"])

    allowed, managed_roots = _write_targets(seen)
    results = [
        writer.write_target(
            target, target.expected, target.format,
            targets=allowed, backup_dir=str(state.backups_dir(root)), managed_roots=managed_roots,
            # The writer compares the file with these itself: nothing else may differ.
            changed_pointers=[change.pointer for change in target.changes if change.selected],
        )
        # The write order must not rely on the order the planner happens to return.
        for target in sorted(plan.targets, key=lambda target: TARGET_SCOPES.index(target.scope))
        if target.writes
    ]

    roots = _roots(seen.project_dir, seen.repo_root, seen.config_dir, seen.home, seen.system_root)
    names = render.NameTable()
    doc = {
        "schema_version": SCHEMA_VERSION,
        "tool_version": _tool_version(),
        "untrusted_notice": render.UNTRUSTED_NOTICE,
        "plan_id": plan_id,
        "results": [_write_result(result, roots, names, render) for result in results],
    }
    misplaced = render.untrusted_outside_evidence(doc)
    if misplaced:
        raise RuntimeError("file content outside evidence at: " + ", ".join(misplaced))
    return doc


def _refused_plan(reason) -> _Refused:
    return _Refused(f"{reason}; {REVIEW_AGAIN}")


def _write_result(result, roots, names, render) -> dict:
    """One `writer.Result` as the report shows it: codes and fixed texts,
    paths labelled, real paths under `evidence`."""
    backup = None
    if result.backup is not None:
        backup = f"{STATE_LABEL}/backups/{names.render(os.path.basename(result.backup))}"
    return {
        "scope": result.scope,
        "path": _shown_path(result.path, roots, names),
        "written": result.written,
        "backup": backup,
        "verified": result.verified,
        "restored": result.restored,
        "refused": result.refused,
        "error": result.error,
        "message": result.message,
        "evidence": {
            "real_path": _whole(result.real_path, render),
            "backup": _whole(result.backup, render),
        },
    }


def _whole(path, render):
    """A real path, escaped but not shortened: it names the file to look at."""
    return None if path is None else render.escape_untrusted(path)


# =============================================================================
# main
# =============================================================================


def main(argv=None, world: Optional[World] = None) -> int:
    try:
        args = _parser().parse_args(argv)
    except SystemExit as e:  # argparse: usage already on stderr
        return e.code if isinstance(e.code, int) else EXIT_USAGE

    if sys.version_info < MIN_PYTHON:
        print(
            f"cli.py: Python {'.'.join(map(str, MIN_PYTHON))} or newer is required "
            f"(this is {sys.version_info[0]}.{sys.version_info[1]})",
            file=sys.stderr,
        )
        return EXIT_REFUSED

    if str(LIB_DIR) not in sys.path:
        sys.path.insert(0, str(LIB_DIR))

    verb = {"audit": _audit, "plan": _plan, "apply": _apply_verb}[args.verb]
    try:
        doc = verb(args, World() if world is None else world)
    except _Usage as e:
        print(f"cli.py {args.verb}: {e}", file=sys.stderr)
        return EXIT_USAGE
    except _Refused as e:
        print(f"cli.py {args.verb}: {e}", file=sys.stderr)
        return EXIT_REFUSED

    _emit(doc)
    return EXIT_OK


if __name__ == "__main__":
    sys.exit(main())
