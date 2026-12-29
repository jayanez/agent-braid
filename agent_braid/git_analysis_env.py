# SPDX-License-Identifier: AGPL-3.0-only
"""The environment of every Git command a Git analysis runs.

``analysis_environment()`` builds the environment from an allowlist. Nothing
else is inherited, so a ``GIT_DIR``, ``GIT_WORK_TREE``, ``GIT_INDEX_FILE`` or
``GIT_OBJECT_DIRECTORY`` set by a hook or a parent process cannot point the
analysis at another repository. ``closed_environment()`` gives the environment of
a caller the same fixed values, so no caller can run an analysis without them.

What the environment does
-------------------------

- Inherits only the variables in ``INHERITED`` (the program search path and
  the temporary-directory variables).
- Reads no system or user configuration and no user attributes file: ``HOME``
  and ``XDG_CONFIG_HOME`` are the null device, ``GIT_CONFIG_GLOBAL`` is the
  null device, and ``GIT_CONFIG_NOSYSTEM`` and ``GIT_ATTR_NOSYSTEM`` are set.
  A filter, external diff, textconv or merge driver defined at user level is
  therefore not defined for the analysis.
- Overrides repository configuration through ``GIT_CONFIG_COUNT``:
  ``core.fsmonitor=false``, ``core.hooksPath`` and ``core.attributesFile`` set
  to the null device, ``core.splitIndex=false``.
- Treats every pathspec literally (``GIT_LITERAL_PATHSPECS=1``), ignores
  replace refs, fetches no missing object (and allows no transport protocol,
  for a Git that does not know that setting), takes no optional lock and
  never prompts. ``git diff`` of a working tree writes the index again all
  the same when only the dates of a file changed, so the adapter gives it a
  private copy (``git_adapter._private_index``).

What it does not do
-------------------

The repository's own configuration is still read. A clean or process filter
defined there would run when Git reads working-tree files, so the adapter
refuses a worktree source of such a repository (``git_adapter``); commit
sources never read the working tree. The same holds for a hook that the
configuration itself defines (``hook.<name>.command``, or ``hook.command``), which
``core.hooksPath`` does not turn off: Git starts it when it writes the index. A repository that Git accepts only
through a user-level ``safe.directory`` entry fails its first command.

Because user configuration is not read, a filter or a line-ending setting
defined only there (a standard Git LFS installation, a user-level
``core.autocrlf``) is not applied: a working-tree file it would normalize
compares as changed when Git has to read its content.

The version of Git
------------------

All of this needs a Git that knows the variables. ``git_refusal()`` gives the
reason, a constant of ``REFUSALS``, why the Git of an environment is not used,
and every analysis, replay, private run, hook check and registration asks it
before its first command in a repository:

- before 2.31 Git does not read ``GIT_CONFIG_COUNT``, so it would start the file
  system monitor and the hooks of the repository. Such a Git is refused, and so
  is one that does not give its version;
- before 2.45.1 ``GIT_NO_LAZY_FETCH`` does not stop every fetch of a missing
  object (2.45.0 knows it, but its ``git pack-objects`` still asks for the
  objects that it sends). An analysis allows no transport, so there nothing
  starts. A replay and a private run fetch from the repository with the ``file``
  transport, and ``git upload-pack`` and ``git pack-objects`` then run under the
  configuration of the repository alone: they fetch a missing object from a
  promisor remote, with the program that the remote names. Git makes a promisor
  remote of three settings only (``PROMISOR``), so these callers name the
  repository (``fetch_from``) and are refused when it has any of them, whatever
  its value. Without one a missing object is an error and starts nothing.
  The question must be about the repository that the fetch opens. Git looks for
  a repository in the directories above too, and leaves out the settings of one
  of another user without an error. ``git upload-pack`` does neither: for ``x``
  it takes the first Git directory of ``x/.git``, ``x``, ``x.git/.git`` and
  ``x.git``, and an older one does not look at the owner. So the question names
  the Git directory (``GIT_DIR``), which is ``x/.git`` when there is such an
  entry and else ``x``; then Git searches nowhere and accepts every owner. It
  also asks for a setting that every repository has (``FORMAT``): without that
  one in the answer, Git did not read a repository there, and the caller is
  refused. So a directory inside a repository is refused; a fetch from it fails,
  or opens another repository.

Some distributions correct an older Git and keep its number. The rule goes by
the number, so there it refuses a partial clone that would be safe.

``asked_once()`` keeps the answer of ``git version`` for one analysis: a tool
call or a replay is several analyses and merges, and asks once. The question
counts in the budget of the caller. Nothing is kept longer, because the Git of a
running server can be replaced.

The user's ignore file
----------------------

``user_excludes_file()`` is the one value taken from user configuration. It
runs ``git config --global --includes`` once, outside the analysis
environment, and returns the path of the user's ignore file
(``core.excludesFile``, or Git's default location) when that file exists.
``--includes`` is needed because Git follows no ``include`` directive when a
single configuration file is named; with it, a setting in a file that the
user configuration includes unconditionally (``include.path``) is found.

Conditional includes (``includeIf``) are a known difference from Git. The
command runs in the temporary directory, not in the analysed repository, so
a condition is evaluated there: ``gitdir:`` and ``onbranch:`` have no
repository to match and ``hasconfig:remote.*.url:`` sees no remote. Such a
condition normally does not match, and an ignore file named only in a
conditionally included file is then not applied, although Git would apply it
inside a matching repository. A file ignored only there is reported as a
change.

The adapter passes the path to the command that lists untracked files, and
only when the repository configuration names no ignore file of its own, as
Git does. No other user setting reaches the analysis.

The commands
------------

The environment cannot stop a program that the repository's own
configuration names: an external diff (``diff.external``,
``diff.<driver>.command``), a textconv filter, a signature checker
(``gpg.program``), or the same settings of a checked-out submodule, where
Git starts a second ``git diff`` that keeps none of the options of the first.
So the commands are restricted instead. ``analysis_command()`` builds the
arguments of every Git command of an analysis, of a merge as text and of a
hook check:

- only the commands of ``READ_COMMANDS`` are accepted. None of them shows a
  commit or a tag, and file contents are read by object id
  (``git cat-file``), which applies no attribute. ``git show``, ``git log``
  and ``git status`` are not among them;
- ``git diff`` and ``git diff-tree`` always get ``DIFF_OPTIONS``: no external
  diff, no textconv, and a submodule as the two commit ids of its entry,
  whatever an ignore setting of that submodule says;
- an option that would undo that is refused (``UnsafeGitCommand``).

A repository that needs such a program for an honest answer gets ``unknown``
for the path, or a refusal with its reason, from the caller.

One caller is not an analysis in this sense: the ownership audit
(``ownership_cli``) borrows the adapter's command runner. The user runs it on the user's own repository, under the
user's own Git configuration and not under ``analysis_environment()``. For it the runner turns off
the file system monitor and the hook files, which no answer needs, and the fetch of a missing object. An answer can need that
object in a partial clone; the command then refuses, or says ``unknown``, until the user fetches it. What stays: a clean or
process filter, which a comparison of the user's files can need, a hook that the
configuration itself defines, and what ``git status`` starts in a submodule. Its three other
commands are accepted in exactly the forms of ``AUDIT_FORMS``. No analysis,
merge or hook check uses them (``tests/test_git_repository_programs.py``).
"""

from __future__ import annotations

from contextlib import contextmanager
from contextvars import ContextVar
import os
from pathlib import Path
import re
import tempfile
import time

from .git_process import (GitCommandBudget, GitExecutionCancelled, GitExecutionTimeout, GitProcessStartFailure,
                          run_git)

INHERITED = ("PATH", "TMPDIR", "TEMP", "TMP", "SystemRoot", "PATHEXT")

CONFIG_OVERRIDES = (
    ("core.fsmonitor", "false"),
    ("core.hooksPath", os.devnull),
    ("core.attributesFile", os.devnull),
    # An index is only written as a private copy; a split one would put its shared part in the Git directory.
    ("core.splitIndex", "false"),
    # The names of a request are asked with it on, in ``git_adapter._resolve``. Elsewhere a commit id is given, and a ref of
    # that name, which anybody can push, would only add a message that blocks the answer.
    ("core.warnAmbiguousRefs", "false"),
)

FIXED = {
    "HOME": os.devnull,
    "XDG_CONFIG_HOME": os.devnull,
    "LC_ALL": "C",
    "GIT_CONFIG_NOSYSTEM": "1",
    "GIT_CONFIG_GLOBAL": os.devnull,
    "GIT_ATTR_NOSYSTEM": "1",
    "GIT_TERMINAL_PROMPT": "0",
    "GIT_OPTIONAL_LOCKS": "0",
    "GIT_NO_REPLACE_OBJECTS": "1",
    "GIT_NO_LAZY_FETCH": "1",
    "GIT_LITERAL_PATHSPECS": "1",
    # For a Git that does not know GIT_NO_LAZY_FETCH. It is a list of the transports that may run, so a plain word would
    # allow a helper or an alias of that name; no helper or alias that we tried can have a line break in its name.
    "GIT_ALLOW_PROTOCOL": "no\ntransport",
    "GIT_PROTOCOL_FROM_USER": "0",
}

# Git commands that start no program named by the repository configuration, given DIFF_OPTIONS.
READ_COMMANDS = frozenset({
    "cat-file", "config", "diff", "diff-tree", "for-each-ref", "init", "ls-files", "merge-base",
    "merge-tree", "rev-list", "rev-parse", "symbolic-ref", "version",
})
# "dirty" compares the commit of a submodule, whatever `diff.ignoreSubmodules` or `submodule.<name>.ignore` say (also in
# .gitmodules, which a clone brings), and starts nothing inside it. "none" would, for a diff of a working tree.
DIFF_OPTIONS = ("--no-ext-diff", "--no-textconv", "--submodule=short", "--ignore-submodules=dirty")
_REFUSED_OPTIONS = ("--ext-diff", "--textconv", "--filters", "--submodule", "--ignore-submodules")
# The ownership audit only; `git status` enters submodules and is no command of an analysis.
AUDIT_FORMS = (
    ("ls-tree", "-r", "-z", "--full-tree"),
    ("worktree", "list", "--porcelain", "-z"),
    ("status", "--porcelain=v1", "-z", "--untracked-files=all"),
)


_BELOW: ContextVar[Path | None] = ContextVar("temporary_below", default=None)


@contextmanager
def temporary_below(place: Path):
    """Within it, ``temporary_directory`` makes its directories in ``place``.

    A new entry in the temporary directory of the system changes the times of that directory, and a checkout can be
    directly in it: there it would count as a sign of an exchange (``git_place``).
    """
    token = _BELOW.set(place)
    try:
        yield
    finally:
        _BELOW.reset(token)


def temporary_directory(prefix: str) -> tempfile.TemporaryDirectory:
    return tempfile.TemporaryDirectory(prefix=prefix, dir=_BELOW.get())


def check_budget(budget: GitCommandBudget | None) -> None:
    """Stop work between two Git commands when the call was cancelled or its time is over."""
    if budget is not None and budget.cancel_event is not None and budget.cancel_event.is_set():
        raise GitExecutionCancelled("Git execution was cancelled")
    if budget is not None and time.monotonic() - budget.started_at > budget.wall_seconds:
        raise GitExecutionTimeout(f"end-to-end Git budget exceeded ({budget.wall_seconds:g} seconds)")


class UnsafeGitCommand(ValueError):
    """A Git command that could start a program which the repository names; a fault of the caller."""


def analysis_command(args) -> tuple[str, ...]:
    """The arguments after ``git -C <directory>`` for one command of an analysis; see "The commands"."""
    args = tuple(args)
    if any(args[:len(form)] == form for form in AUDIT_FORMS):
        return args
    start = 0
    while args[start:start + 1] == ("-c",):
        start += 2
    name = args[start] if start < len(args) else None
    if name not in READ_COMMANDS:
        raise UnsafeGitCommand(f"Git command is not allowed in an analysis: {name}")
    options = args[start + 1:args.index("--") if "--" in args else len(args)]
    for option in options:
        given = option.partition("=")[0]
        # `git cat-file` also accepts the first letters of a long option; the diff commands do not.
        short = name == "cat-file" and len(given) > 2 and any(full.startswith(given) for full in _REFUSED_OPTIONS)
        trees = name == "diff-tree" and option == "--ignore-submodules=none"  # two trees: no submodule is entered
        if (short or given in _REFUSED_OPTIONS) and option not in DIFF_OPTIONS and not trees:
            raise UnsafeGitCommand(f"Git option is not allowed in an analysis: {option}")
    if name not in ("diff", "diff-tree"):
        return args
    named = {option.partition("=")[0] for option in options}  # a value that was given and accepted above stays the only one
    return (*args[:start + 1], *(option for option in DIFF_OPTIONS if option.partition("=")[0] not in named), *args[start + 1:])


USER_LOCATION = ("HOME", "XDG_CONFIG_HOME", "GIT_CONFIG_GLOBAL", "USERPROFILE", "HOMEDRIVE", "HOMEPATH")


def absolute_search_path(value: str | None) -> str:
    """``PATH`` without its relative and empty entries: they name a directory below the current one, which can be a
    repository that carries a ``git`` of its own. The packaged ``launch`` and ``install.sh`` do the same."""
    return os.pathsep.join(entry for entry in (value or "").split(os.pathsep) if os.path.isabs(entry)) or os.defpath


def user_excludes_file(budget: GitCommandBudget | None = None) -> str | None:
    """Absolute path of the user's Git ignore file, or ``None`` when there is none to apply.

    A cancellation or a limit of the caller's ``budget`` is raised; a command of its own that
    fails or takes more than ten seconds gives ``None``, and then more files count as changed.
    """
    env = {name: os.environ[name] for name in (*INHERITED, *USER_LOCATION) if name in os.environ}
    env["PATH"] = absolute_search_path(env.get("PATH"))
    env.update({"LC_ALL": "C", "GIT_CONFIG_NOSYSTEM": "1", "GIT_TERMINAL_PROMPT": "0"})
    try:
        with temporary_directory("agent-braid-config-") as place:
            process = run_git(Path(place), ("config", "--global", "--includes", "--type=path", "--get", "core.excludesFile"),
                              env=env, budget=budget or GitCommandBudget(temp_root=Path(place)), allow_failure=True,
                              command_timeout=10.0)
    except GitProcessStartFailure:
        return None
    except GitExecutionTimeout:
        if budget is not None and time.monotonic() - budget.started_at >= budget.wall_seconds:
            raise
        return None
    if process.returncode == 0:
        path = os.fsdecode(process.stdout).rstrip("\n")
    elif process.returncode == 1 and (env.get("XDG_CONFIG_HOME") or env.get("HOME")):
        # Unset: Git's default is $XDG_CONFIG_HOME/git/ignore, or ~/.config/git/ignore.
        path = os.path.join(env.get("XDG_CONFIG_HOME") or os.path.join(env["HOME"], ".config"),
                            "git", "ignore")
    else:
        return None
    return path if os.path.isabs(path) and os.path.isfile(path) else None


def closed_environment(env: dict[str, str]) -> dict[str, str]:
    """``env`` with the fixed values and the overrides of an analysis.

    Settings that the caller gave with ``GIT_CONFIG_COUNT`` stay, before the overrides: Git takes the last one.
    ``GIT_CONFIG_PARAMETERS`` (``git -c`` of a parent process) would come after them, so it goes.
    """
    env = {name: value for name, value in env.items() if name != "GIT_CONFIG_PARAMETERS"}
    env.update(FIXED)
    given = int(env.get("GIT_CONFIG_COUNT") or 0)
    env["GIT_CONFIG_COUNT"] = str(given + len(CONFIG_OVERRIDES))
    for index, (key, value) in enumerate(CONFIG_OVERRIDES, given):
        env[f"GIT_CONFIG_KEY_{index}"] = key
        env[f"GIT_CONFIG_VALUE_{index}"] = value
    return env


def analysis_environment() -> dict[str, str]:
    """Return a new environment for the Git commands of one analysis."""
    env = {name: os.environ[name] for name in INHERITED if name in os.environ}
    env["PATH"] = absolute_search_path(env.get("PATH"))
    return closed_environment(env)


MINIMUM_GIT = (2, 31)  # the first that reads GIT_CONFIG_COUNT
NO_LAZY_FETCH_GIT = (2, 45, 1)  # the first that fetches no missing object at all under GIT_NO_LAZY_FETCH
GIT_UNREADABLE = "Git did not give its version; Git 2.31 or later is needed"
GIT_TOO_OLD = ("Git is older than 2.31: it does not know the variables that turn off the hooks and the file system monitor of a "
               "repository; install Git 2.31 or later and put it first on PATH")
GIT_FETCHES = ("Git is older than 2.45.1 and the repository is a partial clone or names a promisor remote: this Git could start the "
               "program of that remote for a missing object; install Git 2.45.1 or later, or use a complete clone")
GIT_CONFIGURATION = ("Git is older than 2.45.1 and did not show the settings of a repository in exactly this directory, so a fetch could "
                     "open a partial clone; give the top directory of the repository, or install Git 2.45.1 or later")
REFUSALS = (GIT_UNREADABLE, GIT_TOO_OLD, GIT_FETCHES, GIT_CONFIGURATION)
FORMAT = "core.repositoryformatversion"  # `git init` and `git clone` write it
# What makes a promisor remote (promisor-remote.c). Git compares with the section and the last part in lower case.
PROMISOR = r"remote\.(.*\.)?(promisor|partialclonefilter)|extensions\.partialclone"
_VERSION = re.compile(rb"git version (\d+)\.(\d+)(?:\.(\d+))?")
_ASKED: ContextVar[dict | None] = ContextVar("git_version_asked", default=None)


@contextmanager
def asked_once():
    """Within it, also nested, Git is asked for its version once for each search path. It works as a decorator too."""
    token = _ASKED.set({}) if _ASKED.get() is None else None
    try:
        yield
    finally:
        if token is not None:
            _ASKED.reset(token)


def parse_git_version(output: bytes) -> tuple[int, ...] | None:
    match = _VERSION.match(output)
    return tuple(int(part or 0) for part in match.groups()) if match else None


def _no_scratch() -> GitCommandBudget:
    return GitCommandBudget(temp_root=Path(os.devnull))  # for commands that write nothing: no directory to measure


def git_version(env: dict[str, str], budget: GitCommandBudget | None = None) -> tuple[int, ...] | None:
    """The three numbers of the Git that ``env`` finds, or ``None`` when it does not give them. It reads no repository."""
    asked, path = _ASKED.get(), env.get("PATH")
    if asked is not None and path in asked:
        return asked[path]
    budget = budget or _no_scratch()
    place = budget.temp_root if budget.temp_root.is_dir() else Path(os.path.abspath(os.sep))
    found = run_git(place, analysis_command(("version",)), env=env, budget=budget, allow_failure=True)
    version = parse_git_version(found.stdout) if found.returncode == 0 else None
    if asked is not None:
        asked[path] = version
    return version


def git_refusal(env: dict[str, str], budget: GitCommandBudget | None = None, *,
                fetch_from: Path | None = None) -> str | None:
    """Why the Git of ``env`` is not used, one of ``REFUSALS``, or ``None``; see "The version of Git".

    ``fetch_from`` is the path that the caller is about to fetch from with the ``file`` transport.
    """
    version = git_version(env, budget)
    if version is None:
        return GIT_UNREADABLE
    if version < MINIMUM_GIT:
        return GIT_TOO_OLD
    if fetch_from is None or version >= NO_LAZY_FETCH_GIT:
        return None
    if not fetch_from.is_absolute():
        return GIT_CONFIGURATION  # the fetch starts in another directory
    entry = fetch_from / ".git"
    found = run_git(fetch_from, analysis_command(("config", "-z", "--name-only", "--get-regexp",
                                                  f"^({re.escape(FORMAT)}|{PROMISOR})$")),
                    env={**closed_environment(env), "GIT_DIR": str(entry if os.path.exists(entry) else fetch_from)},
                    budget=budget or _no_scratch(), allow_failure=True)
    names = set(found.stdout.split(b"\0")) - {b""}
    if found.returncode or FORMAT.encode() not in names:
        return GIT_CONFIGURATION
    return GIT_FETCHES if len(names) > 1 else None
