# SPDX-License-Identifier: AGPL-3.0-only
"""Read-only Git snapshots translated to AIM 0.2 records.

``analyze_git_with_provenance(request, *, env=None, budget=None,
allow_moved_base=False, textual_merge=False)`` returns ``(report, provenance)``.

``env``
    Environment of every Git command. ``None`` means
    ``git_analysis_env.analysis_environment()``: nothing but an allowlist is
    inherited, and the user's ignore file is still applied to untracked files
    (``git_analysis_env.user_excludes_file``). The environment of a caller
    gets the fixed values of an analysis (``closed_environment``) and no
    ignore file: replay, the runtime and the integration prototype pass one.
    The tool surface calls with ``env=None`` and passes the two options below
    as keywords. A Git that does not know those values is refused before it
    reads the repository (``git_refusal``).

Submodules
    Every diff has ``--ignore-submodules=dirty`` (``git_analysis_env``), which
    goes before ``diff.ignoreSubmodules`` and ``submodule.<name>.ignore``: a
    submodule at another commit is a change of its path in a commit source, a
    worktree source and a base that moved, whatever the repository, or a
    ``.gitmodules`` that came with a clone, says.

Worktree sources
    Git does not run a status inside a submodule, so nothing a submodule
    configures runs, and uncommitted changes inside a submodule are not
    observed: a submodule that is checked out is a hidden path (below).
    Every command that reads the index reads a private copy of it
    (``_private_index``), so no analysis writes in the Git directory of the
    working tree, its objects included, or takes the lock of its index. A repository clean or process filter
    is refused. Every report with a worktree source carries
    ``WORKTREE_LIMIT``, the submodule sentence: it holds whatever environment
    is used. ``USER_CONFIGURATION_LIMIT`` is added only when the caller passed
    no environment: it describes that environment, and says nothing of one
    the caller built.

What Git does not compare in a working tree
    ``git diff`` and the list of untracked files leave out what the working
    tree hides, so the adapter asks for it (``_hidden``) and a pair is
    ``independent-candidate`` only when neither source hides a path that the
    other changes:

    - an index entry marked assume-unchanged or skip-worktree
      (``HIDDEN_INDEX_MARK``). Git takes such a file as unchanged without a
      look at it, whether the file is there, edited, deleted or renamed. In
      a sparse checkout a skip-worktree entry with no file is the normal
      state: nothing is written there, and it is not counted. A sparse
      checkout is a working tree with ``core.sparseCheckout`` true and a
      pattern file of its own; the setting alone is none;
    - a change that only the index holds (``HIDDEN_STAGED``): a path that
      differs between the index and the commit the source is compared from,
      while the files show no change of it. Staged and then undone on disk,
      or a staged new file that was deleted: the next commit of that
      working tree carries it. A working tree whose ``HEAD`` is past the base
      and whose files undo a committed change is the same case;
    - a file that an ignore rule hides (``HIDDEN_UNTRACKED``):
      ``.gitignore``, the repository's ``info/exclude``, and the user's
      ignore file when it applies;
    - another repository or worktree below the working tree
      (``HIDDEN_NESTED``), which Git names and does not read. It used to be
      refused; now its path is hidden;
    - a path that a commit of the working tree changes and that its index and
      its files put back (``HIDDEN_COMMITTED``): the files show no change of
      it, and a merge of the ``HEAD`` carries it;
    - a submodule whose directory is not empty (``HIDDEN_SUBMODULE``): it
      may hold work that is not committed. Two working trees that both hold
      files there are not independent, and neither are two that hold a
      nested repository or a directory that Git could not open on one path;
    - a directory that Git could not open (``HIDDEN_UNREADABLE``). Git lists
      nothing of it, writes a warning and succeeds. Any other message beside
      a listing that succeeds makes every pair of the source ``unknown``
      (``WORKTREE_UNREAD``), except the ones that hide nothing (``_HARMLESS``);
    - anything else on disk that no listing names (``HIDDEN_ON_DISK``), such
      as an empty directory or a named pipe where the other source writes.

    These paths are no change of the source: the record, its digests and the
    provenance are as without them. When a changed path of the other source
    meets one of them under the rule of ``footprint_overlap`` (the same path,
    one inside the other, or a spelling that some file system joins), the
    pair gets the sentence of the cause, an ``independent-candidate`` becomes
    ``unknown``, and the resources of those changes are added to
    ``sharedResources``, which is where the caller reads the path. A path
    that the other source holds in its index only, by a mark or by a staged
    change, counts like one it changes: two working trees that hide one path
    in their indexes are treated the same way, and so is an ignored file or
    a nested repository of one on a path that only the index of the other
    holds. Ignored files of two working trees are not compared with each
    other: a build directory in each is normal. Each sentence names its
    remedy; after it the pair is answered from the files.

    A directory that is ignored as a whole (``node_modules/``, ``.claude/``)
    is one hidden name. A changed path inside it is looked for on disk and is
    hidden only when something is there (``_hidden_pairs``, ``_Disk``): no
    link is followed for that look, and nothing outside the working tree is
    read. A name in another letter case or normalization form where the
    path stops is something there too, on every file system: the directory
    is listed and its names are folded as ``footprint_overlap`` folds them.
    The ignored names of a source are indexed once (``_Paths``), whatever
    the number of paths the other source changes below such a directory.

    The hidden paths are listed once for each source, between its two
    observations. A working tree in use gains and loses ignored files
    while it is read (caches, logs), and that is no change of the source.
    A mark or an ignore rule that is taken away before the listing shows a
    change to the second observation, and the call is refused as for any
    source that changed; one taken away later was listed.

    A working tree that a command left midway (``WORKTREE_MIDWAY``): a
    merge that is not committed, a rebase, a patch series, a cherry-pick or
    a revert that stopped, a bisect. Its Git directory still holds the file
    or the directory of that command (``MIDWAY``). The next commit of a
    pending merge has the merged commit as a parent, and a rebase that
    stopped has commits it has not replayed; neither shows in a diff. So no
    pair of such a source is ``independent-candidate``: every one is
    ``unknown`` with that sentence, until the command is finished or
    aborted. ``unknown`` and not ``ordered`` for a pending merge, because a
    merge that is not committed can still be given up.

    Stat data that the repository tells Git not to trust (``core.trustctime``,
    ``core.checkStat``) is compared all the same.

    Still not observed, and said in ``UNOBSERVED_LIMIT`` of every report with
    a worktree source: a hidden file on a path that no other source of the
    request changes or holds in its index, except a marked file that is not
    on disk and a path that the commits or the index delete while the files
    hold it: a directory can have been renamed there, and every pair of that
    source is ``unknown``; in a sparse checkout, a file
    deleted behind its skip-worktree mark; a directory with more than
    ``DIRECTORY_NAMES`` entries is not compared by spelling and counts as
    holding the name; a change of the executable bit alone where the
    repository sets ``core.fileMode`` to false. Also not observed: an edit
    that keeps the size of a file and sets its modification time back, when
    its change time falls in the same second as the one the index holds
    (Git compares whole seconds on some builds).

Sources that share history
    Every source is compared from the base, so a commit that two sources
    share and the base does not hold is counted in both, and a later change
    that undoes it leaves no path at all: ``B`` made on ``A``, restoring what
    ``A`` changed and adding a file, has no path in common with ``A``. So
    the adapter asks which commits each source reaches and the base does not
    (``_related``, one ``git rev-list`` for the request):

    - the tip of a commit source is the tip of the other source or one of
      its own commits: the other holds the whole of it. The pair is
      ``ordered`` with ``SOURCE_ANCESTRY``, whatever its paths say, also
      where they said ``conflicting``: the later source was made on the
      earlier one. For a working tree the tip is its ``HEAD``, so a working
      tree checked out on a commit source or past it is ordered after it.
      The pair does not say which source is the earlier one: the provenance
      gives the commit of each, and ``git merge-base --is-ancestor`` tells
      it. Its reasons do not keep "footprints are disjoint";
    - any other pair with such a commit in common is never
      ``independent-candidate``: it becomes ``unknown`` with
      ``SHARED_HISTORY``. Two branches made on one unmerged commit, and a
      commit made on the ``HEAD`` of a working tree, whose uncommitted files
      that commit does not hold;
    - a source whose tip the base reaches has no commit of its own and is
      related to nothing: the base itself as a source, a working tree on
      the base, and a source behind a moved base.

    ``ordered`` and not ``unknown`` for the first case, because the report
    has that class for a pair with a fixed order, the reason table had the
    sentence and the episode contract already reads such a pair as ordered
    with no declared dependency. Its constraint is ``serialize-or-isolate``:
    ``preserve-dependency-order`` would name a dependency that nobody
    declared. The rule holds with and without the two options below.

    The rule needs the real parents. With a grafts file or a replace ref a
    commit can show others, so no pair of sources whose tips are not the base
    is ``independent-candidate``: it has the reason ``HISTORY_INCOMPLETE``,
    and it is ``unknown`` unless a conflict or a declared dependency already
    gives it another class. In a shallow clone a commit can show none, and
    the same holds for a pair of which one source reaches such a commit past
    the base.

``allow_moved_base`` (analysis only)
    By default ``baseRevision`` must be an ancestor of every source, because
    replay and the runtime rebuild the exact patch from it; a source that
    does not descend from it is refused with its reason. With this option a
    source is compared from its merge base with ``baseRevision`` instead. Then:

    - the base changes since that merge base are compared with the source's
      own changes (``footprint_overlap``); an overlap gives ``BASE_DRIFT``,
      and a file that the source adds to a directory that the base removed
      gives ``DIRECTORY_REMOVED``;
    - a commit source is merged with the base tip (``git_textual_merge``); a
      conflict gives ``BASE_TEXTUAL_CONFLICT``. A merge that is not available
      (a worktree source, old Git, a limit, a failure) gives
      ``TEXTUAL_UNAVAILABLE``: not available never counts as clean;
    - a commit source with no change of its own gives ``SOURCE_MERGED``,
      several merge bases give ``MERGE_BASE_AMBIGUOUS``, a grafts file or a
      replace ref gives ``HISTORY_INCOMPLETE``, and so does a shallow clone
      when the base is not a visible ancestor of the source. The grafts file
      and the replace refs are not read: one replace ref anywhere in the
      repository, whatever object it replaces, gives ``HISTORY_INCOMPLETE``
      for every source;
    - no pair with such a source is ``independent-candidate``: it becomes
      ``unknown`` and carries the reason. No common ancestor is refused.

    Each operation of the provenance then carries ``mergeBase`` (when one was
    determined) and ``baseTextualMerge`` (when the base has moved for it).

``textual_merge``
    Every pair gets a ``textualMerge`` result and its reason. A conflict
    makes the pair ``conflicting`` unless a dependency orders it. A clean
    result never changes a classification, and neither does an unavailable
    one: two sources that start at different commits of the base are asked
    about what the base did since, with the merge or without it
    (``_base_in_doubt``, ``BASE_BETWEEN``). The provenance gains a
    ``textualMerge`` list.

A source with no change
    The adapter tells the analyzer that its records are observations
    (``analyze(..., observed=True)``; no other caller does), so a source whose
    diff is empty is a fact and not a missing declaration: its pairs can be
    ``independent-candidate``. That holds only where the adapter observed the
    whole of it, which is a source that descends from ``baseRevision`` and
    has no uncertain path. Otherwise the pair is never independent:

    - an uncertain path makes the coverage ``partial``, and a history that
      settles no merge base makes it ``unknown`` (``HISTORY_INCOMPLETE``,
      ``MERGE_BASE_AMBIGUOUS``);
    - behind a moved base (``allow_moved_base``) a source with no change of
      its own gives ``NO_EFFECTS``: the empty diff is against an older
      commit and says nothing of the base tip. ``SOURCE_MERGED`` and an
      unavailable merge with the base tip (``TEXTUAL_UNAVAILABLE``) apply as
      for any other source;
    - the pair's own merge (``textual_merge``) that is not available counts
      for an empty source as for any other (above).

    One empty source gets two answers by option. A commit source that is
    ``baseRevision`` itself is an observed fact without ``allow_moved_base``,
    and its pairs can be ``independent-candidate``; with the option it gives
    ``SOURCE_MERGED`` and its pairs are ``unknown``. A working tree on the
    base with no change is the same: an observed fact without the option,
    and ``WORKTREE_UNCHANGED`` with it, so its pairs are ``unknown``. The
    answer with the option is the more conservative of the two.

    Why ``unknown`` and not a reason beside ``independent-candidate``: the
    option is the one of the tool surface, where the question comes before or
    during the work. A working tree with nothing written says nothing of the
    work that will be written there, and "footprints are disjoint" about an
    empty footprint reads as leave to run it beside anything. A caller acts
    on the class and on the counts of the summary, not on a second reason
    line. The same question about a branch already answered ``unknown``
    (``SOURCE_MERGED``), so one rule now holds for both kinds of source.
    Nothing is lost: a working tree that will stay empty needs no ordering.
    Replay and the runtime call without the option, on records of finished
    work, and keep the observed fact.

Number of commands
    One observation of a source runs a bounded number of Git commands, not a
    number for each changed file. For a commit source the modes and object ids
    come from one ``git diff --raw``, the sizes from one ``git cat-file
    --batch-check`` and the contents from ``git cat-file --batch``, which gets
    object ids on its standard input and never a path; for a worktree source
    the index entries come from ``git ls-files --stage``, one command for each
    ``INDEX_PATH_BYTES`` of changed paths, and the sizes of the files that it changes or
    deletes, as the start commit has them, from one ``git cat-file --batch-check``. Each source is still observed
    twice, by separate commands. What a working tree hides is asked once,
    between the two, in seven commands: ``core.sparseCheckout``, the Git
    directory of the working tree, the place of its index and its objects, ``git ls-files -v
    --stage``, ``git diff --cached`` against the start commit, the ignored
    files with a directory of them as one name, and, when the ``HEAD`` is not
    the start commit, the diff of the two. A working tree in a pair that is
    ``independent-candidate`` until then has its index asked once more for the
    paths of the other sources that are on its disk. A source behind a moved base costs a
    diff of the base, and one more when it deletes a path. Each pair of such
    sources that starts at two different commits and is
    ``independent-candidate`` until then costs up to three between them, so
    this grows with the number of pairs. ``git ls-files -v`` has one line
    for each index entry and is the only output that grows with the size of
    the repository; it is read as a stream of which only the marked entries
    are kept (``_Marks``), under no output limit, so a large index or a
    sparse checkout of one is answered. The marked names are refused past
    8 MB, and so is a list of ignored names past the limit of one command:
    about 200,000 ignored files that lie outside any ignored directory. One
    more command for the request lists the commits of the sources that the
    base does not hold (``_related``), 82 bytes for each commit of a line of
    history, read as a stream too: no number of commits is refused. A
    batch holds at most ``BATCH_BYTES`` of contents, so that is what is
    in memory at a time. A file that does not fit in a batch is read by
    a command of its own (``git cat-file blob``), under the same limit
    as any other output (8 MB). A changed file above ``FILE_BYTES`` (8 MB), before or after
    the change, is refused before Git makes the diff, because Git can need almost 30 times
    its size as memory (``_require_small``).

Programs that the repository names
    Every command is built by ``git_analysis_env.analysis_command``: no
    command shows a commit, and every diff has no external diff, no textconv
    and a submodule as its two commit ids, whatever the repository or a
    submodule configures. A file entry of a tree that names a commit, a tag
    or a tree is a binary change (``B``), so its pairs are ``unknown``; an
    entry whose object is missing is refused.

A reason that changes a pair's class is listed before the path sentences.

With both options off the report and the provenance have the fields they had
before the options existed. Added reasons come from ``analysis_reasons``.
"""

from __future__ import annotations

from contextlib import contextmanager
from functools import cache
import hashlib
from itertools import combinations
import json
import os
from pathlib import Path, PurePosixPath
import re
import stat
import subprocess
import sys
import threading
import time

from . import analysis_reasons as reasons
from . import git_place
from .analysis import InvalidAnalysis, analyze, exact_keys, _canonical, _digest
from .footprint_overlap import _first_names, _fold_path
from .git_analysis_env import (analysis_command, analysis_environment, asked_once, check_budget as _check_budget,
                               closed_environment, git_refusal, temporary_directory, user_excludes_file)
from .git_process import (GitCommandBudget, GitCommandFailure, GitExecutionCancelled, GitExecutionTimeout,
                          GitOutputLimitExceeded, GitProcessStartFailure, _kill, run_git)
from .git_textual_merge import ATTRIBUTES_LIMIT, FILE_BYTES, TextualMerge


REQUEST_VERSION = "0.1.0-alpha"
MAX_GIT_OUTPUT = 8_000_000
BATCH_BYTES = 4_000_000  # contents that one `git cat-file --batch` returns
INDEX_PATH_BYTES = 64_000  # path bytes on the command line of one `git ls-files --stage`
INDEX_BYTES = 512 * 1024 * 1024  # of the index of a working tree: about five million files
MOVED_BASE_LIMIT = (
    "A moved base is accepted for analysis only; replay and execution need a base revision "
    "that is an ancestor of every source."
)
WORKTREE_LIMIT = (
    "A working-tree source is read without entering submodules: uncommitted changes inside a "
    "submodule are not observed. A pair is unknown when both sources hold files in the directory of one "
    "submodule, or when the other source changes that submodule."
)
USER_CONFIGURATION_LIMIT = (
    "A working-tree source is read without user Git configuration other than the ignore file: a "
    "file that a user-level filter or line-ending setting would normalize can count as changed."
)
UNOBSERVED_LIMIT = (
    "In a working-tree source Git does not compare ignored files, nested repositories, index entries marked "
    "assume-unchanged or skip-worktree, a change that only the index holds, a directory that it cannot open, or a "
    "commit whose change the index and the files put back: a pair is unknown when the other "
    "source changes such a path or holds it in its index only, and such a file anywhere else is not observed. A marked "
    "file that is not on disk, and a path that the commits or the index delete while the files hold it, make every pair "
    "of that working tree unknown, because a directory may have been renamed. "
    "Ignored files of two working trees are not compared with each other. All of these are listed once, at the "
    "time of the call: one that is not there at that moment is not observed. A working tree in the middle of a merge, "
    "a rebase, a patch series, a cherry-pick, a revert or a bisect is unknown against every other source. In a "
    "sparse checkout (the setting and a pattern file of the working tree) a skip-worktree entry with no file counts "
    "as not checked out. Where the repository sets core.fileMode to false, a change of the executable bit alone is "
    "not observed either, and neither is a change that Git itself takes away on commit, such as line endings. The "
    "repository's own Git configuration is still read, except what would start a program or hide a submodule."
)
# What the repository tells Git not to compare of a file's stat data is compared all the same: a
# difference only makes Git read the file, so a setting can no longer hide an edit that kept size and time.
_STRICT_STAT = ("-c", "core.trustctime=true", "-c", "core.checkStat=default")
# The time limit of a Git command without a budget and of one read as a stream; ``run_git`` has its own, the same.
COMMAND_SECONDS = 30.0
_EMPTY_SNAPSHOT = hashlib.sha256(b"").hexdigest()


class InvalidGitAnalysis(InvalidAnalysis):
    """The Git request or observed repository state is unsupported.

    ``fixed`` says that the whole text is made of constants of this module, with no path, request
    value or Git output in it, so a tool surface can show it as the reason of the refusal. It is
    true for every refusal of ``_require`` and false for one raised with what Git printed.
    """

    fixed = False


def _require(condition: bool, message: str, *, pointer: str | None = None,
             expected: str | None = None) -> None:
    """Refuse with a message made of constants: never a path, a request value or Git output."""
    if not condition:
        error = InvalidGitAnalysis(message, pointer=pointer, expected=expected)
        error.fixed = True
        raise error


def _command_name(args) -> str:
    """The Git command for a message, without the ``-c`` options before it."""
    start = 0
    while args[start] == "-c":
        start += 2
    return args[start]


def _git_result(cwd: Path, *args: str, env: dict[str, str] | None = None,
                budget: GitCommandBudget | None = None,
                allow_failure: bool = False, input_bytes: bytes | None = None):
    args = analysis_command(args)  # the one place that decides what a Git command of an analysis may be
    if "GIT_CONFIG_COUNT" not in (env or {}):  # no caller can run a command without the values of an analysis
        env = closed_environment(env) if env else analysis_environment()
    if budget is not None:
        try:
            return run_git(cwd, args, env=env, budget=budget,
                           allow_failure=allow_failure, input_bytes=input_bytes)
        except GitCommandFailure as exc:
            raise InvalidGitAnalysis(f"Git observation failed: {_command_name(args)}") from exc
    try:
        return subprocess.run(
            ["git", "-C", str(cwd), *args], capture_output=True, check=False,
            env=env, timeout=COMMAND_SECONDS, input=input_bytes,
        )
    except subprocess.TimeoutExpired as exc:
        raise InvalidGitAnalysis(f"Git observation failed: {_command_name(args)} timed out") from exc


def _git(cwd: Path, *args: str, env: dict[str, str] | None = None,
         budget: GitCommandBudget | None = None, input_bytes: bytes | None = None,
         messages: list[bytes] | None = None) -> bytes:
    """The output of a command that succeeded; ``messages`` gets what it wrote beside it (``_unread``)."""
    process = _git_result(cwd, *args, env=env, budget=budget, input_bytes=input_bytes)
    if messages is not None:
        messages.extend(process.stderr.splitlines())
    if process.returncode:
        reason = process.stderr.decode("utf-8", "replace").strip()
        raise InvalidGitAnalysis(f"Git observation failed: {reason or _command_name(args)}")
    _require(len(process.stdout) <= MAX_GIT_OUTPUT, "Git observation exceeds 8 MB")
    return process.stdout


def _decode(output: bytes, label: str) -> str:
    try:
        return output.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise InvalidGitAnalysis(f"invalid UTF-8 in {label}") from exc


def _text(output: bytes, label: str) -> str:
    return _decode(output, label).strip()


def _name(raw: bytes) -> str:
    """A path that is only compared and never reported: bytes that are not UTF-8 are kept as they are."""
    return raw.decode("utf-8", "surrogateescape")


def _git_stream(cwd: Path, *args: str, env: dict[str, str] | None, budget: GitCommandBudget | None, sink) -> None:
    """Run one Git command and hand its output to ``sink`` piece by piece: nothing of it is kept here.

    The output is under no output limit and is not counted in a budget, so what ``sink`` keeps is
    its own to bound. The command counts in the budget, and its time limit, the time and scratch
    limits of the budget, its cancellation and its address-space limit hold as in ``run_git``;
    Git gets no input, a Git that cannot start is the failure it is there, and the processor
    time and memory of the command are added to the budget. ``git_process`` is not changed for
    this: its bytes are bound by earlier evidence.
    """
    command = ["git", "-C", str(cwd), *analysis_command(args)]
    timeout = COMMAND_SECONDS
    if budget is not None:
        timeout = budget.begin_command(timeout)
        env = env or os.environ.copy()
        if budget.max_process_address_space_bytes is not None:
            command = [sys.executable, str(Path(__file__).with_name("git_exec.py")),
                       str(budget.max_process_address_space_bytes), *command]
    try:
        process = subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                   stderr=subprocess.DEVNULL, env=env, start_new_session=os.name == "posix")
    except OSError as exc:
        if budget is not None:
            raise GitProcessStartFailure(f"Git could not start ({type(exc).__name__})") from exc
        raise InvalidGitAnalysis("Git observation failed: Git could not start") from exc
    finished, stopped = threading.Event(), []
    cancel = budget.cancel_event if budget is not None else None

    def watch() -> None:
        deadline = time.monotonic() + timeout
        while not finished.wait(0.05):
            if time.monotonic() >= deadline or cancel is not None and cancel.is_set():
                stopped.append("cancelled" if cancel is not None and cancel.is_set() else "timeout")
                _kill(process)
                return

    watcher = threading.Thread(target=watch, daemon=True)
    watcher.start()
    try:
        with process.stdout:
            for chunk in iter(lambda: process.stdout.read(64 * 1024), b""):
                sink(chunk)
    except BaseException:
        _kill(process)
        raise
    finally:
        process.wait()
        finished.set()
        watcher.join()
        if budget is not None:
            budget._sample_child_usage()
    if stopped and budget is not None:
        raise (GitExecutionCancelled("Git execution was cancelled") if stopped[0] == "cancelled"
               else GitExecutionTimeout("Git command exceeded its time limit"))
    _require(not stopped, "Git observation failed: a listing timed out")
    _require(process.returncode == 0, "Git observation failed: a listing could not be made")


def _listing(cwd: Path, *args: str, env: dict[str, str] | None, budget: GitCommandBudget | None) -> list[bytes]:
    """The names of a listing that is read once, with the limits of ``_git``.

    ``run_git`` waits one second for the threads that read its output and returns what they have. A
    source is read twice, so a listing that was cut there does not agree with the other one; one
    that is read only once comes through ``_git_stream``, which reads to the end.
    """
    found = bytearray()

    def keep(chunk: bytes) -> None:
        if budget is None:
            _require(len(found) + len(chunk) <= MAX_GIT_OUTPUT, "Git observation exceeds 8 MB")
        elif len(found) + len(chunk) > budget.max_command_output_bytes or not budget.record_output(len(chunk)):
            raise GitOutputLimitExceeded("Git stdout/stderr exceeded the bounded output budget")
        found.extend(chunk)
    _git_stream(cwd, *args, env=env, budget=budget, sink=keep)
    return [item for item in bytes(found).split(b"\0") if item]


_OBJECT = "%(objecttype) %(objectsize)"


def _objects(root: Path, objects: list[str], env: dict[str, str] | None, budget: GitCommandBudget | None) -> list[bytes]:
    """The type and the size of each object, as Git prints them; a missing object has another line."""
    if not objects:
        return []
    headers = _git(root, "cat-file", "--buffer", f"--batch-check={_OBJECT}", env=env, budget=budget,
                   input_bytes="".join(f"{name}\n" for name in objects).encode()).splitlines()
    _require(len(headers) == len(objects), "malformed Git object listing")
    return headers


def _require_small(headers) -> None:
    """Refuse a diff of a file above ``FILE_BYTES``, before Git makes it.

    For a file of very short lines Git needs almost 30 times its size as memory. No system limit does the same on macOS
    and Linux (``git_process`` can set one for address space, which macOS does not have), so the size decides. A new
    version of that size was refused before too, once Git had made the diff.
    """
    sizes = (header.rpartition(b" ")[2] for header in headers)
    _require(all(int(size) <= FILE_BYTES for size in sizes if size.isdigit()),
             "Git observation failed: a changed file exceeds 8 MB before or after the change")


def _nul_in_blobs(root: Path, objects: list[str], env: dict[str, str] | None = None,
                  budget: GitCommandBudget | None = None, headers: list[bytes] | None = None) -> list[bool]:
    """Whether each object is not text: a blob with a NUL byte, or no blob at all. In the order of ``objects``.

    ``headers`` is what ``_objects`` gives for them, when the caller asked already.
    """
    form = _OBJECT
    if headers is None:
        headers = _objects(root, objects, env, budget)
    limit = BATCH_BYTES if budget is None else min(BATCH_BYTES, budget.max_command_output_bytes // 2)
    found: list[bool] = []
    batch: list[tuple[str, bytes, int]] = []

    def read_batch() -> None:
        if not batch:
            return
        output = _git(root, "cat-file", "--buffer", f"--batch={form}", env=env, budget=budget,
                      input_bytes="".join(f"{name}\n" for name, _, _ in batch).encode())
        start = 0
        for _, header, size in batch:
            content = start + len(header) + 1
            end = content + size
            _require(output[start:content] == header + b"\n" and output[end:end + 1] == b"\n",
                     "malformed Git object contents")
            found.append(output.find(b"\0", content, end) != -1)
            start = end + 1
        _require(start == len(output), "malformed Git object contents")
        batch.clear()

    used = 0
    for name, header in zip(objects, headers):
        kind, _, digits = header.partition(b" ")
        _require(kind in {b"blob", b"commit", b"tag", b"tree"} and digits.isdigit(),
                 "Git observation failed: an object of the source is missing")
        size = int(digits)
        cost = size + len(header) + 2
        alone = kind != b"blob" or cost > limit
        if alone or used + cost > limit:
            read_batch()  # what comes first in path order is also refused first
            used = 0
        if kind != b"blob":
            # A file entry that names a commit, a tag or a tree. It is not text, and no command is asked to print
            # it: `git show` would run the textconv filter and the signature checker that the repository names.
            found.append(True)
        elif alone:
            # Too large for a batch: read alone, by object id, which applies no attribute of a path.
            _require(budget is not None or size <= MAX_GIT_OUTPUT, "Git observation exceeds 8 MB")
            found.append(b"\0" in _git(root, "cat-file", "blob", name, env=env, budget=budget))
        else:
            batch.append((name, header, size))
            used += cost
    read_batch()
    return found


def _index_modes(worktree: Path, paths: list[str], env: dict[str, str] | None = None,
                 budget: GitCommandBudget | None = None) -> dict[str, str]:
    """Mode of the first index entry at or below each path; a path with no entry is left out."""
    env = {**(os.environ if env is None else env), "GIT_LITERAL_PATHSPECS": "1"}
    groups: list[list[str]] = []
    used = INDEX_PATH_BYTES
    for path in paths:
        length = len(path.encode()) + 1
        if used + length > INDEX_PATH_BYTES:
            groups.append([])
            used = 0
        groups[-1].append(path)
        used += length
    modes: dict[str, str] = {}
    for group in groups:
        output = _git(worktree, "ls-files", "--stage", "-z", "--", *group, env=env, budget=budget)
        first: dict[bytes, str] = {}
        for entry in output.split(b"\0")[:-1]:
            header, separator, name = entry.partition(b"\t")
            mode = header.split(b" ", 1)[0]
            _require(bool(separator) and mode.isdigit(), "malformed index entry")
            while name:  # the entry itself, then each directory above it
                first.setdefault(name, mode.decode("ascii"))
                name = name.rpartition(b"/")[0]
        modes.update((path, first[path.encode()]) for path in group if path.encode() in first)
    return modes


def _read_bounded(path: Path) -> bytes:
    """The file, or one byte more than ``MAX_GIT_OUTPUT`` of a larger one."""
    with path.open("rb") as stream:
        return stream.read(MAX_GIT_OUTPUT + 1)


def _require_git(env: dict[str, str], budget: GitCommandBudget | None) -> None:
    refusal = git_refusal(env, budget)
    _require(refusal is None, refusal or "")


def confirm_place(root: Path, shared: Path, budget: GitCommandBudget) -> None:
    """Ask Git which repository it reads in `root`; ``git_place.Elsewhere`` unless it is the one of ``git_place.place``."""
    env = analysis_environment()
    _require_git(env, budget)
    git_place.confirm(root, shared, _git(root, *git_place.QUESTION, env=env, budget=budget))


def _repo_root(path: Path, env: dict[str, str] | None = None, budget: GitCommandBudget | None = None, *,
               ask_place: bool = True, pointer: str | None = None) -> Path:
    """The top directory of the checkout that holds ``path``, refused where another user can change the place.

    Every command that reads a repository of the user comes through here, so one that is added later asks too. Give
    ``path`` as it was typed: a link that another user put there can lead to a place that is in order, and nothing of
    it is left in a resolved path. ``ask_place=False`` is for a caller that looked itself and holds the place
    (``git_place.Held``), and for one whose answer cannot depend on an exchange; it says why.
    """
    if ask_place:
        try:
            top, shared, path = git_place.given(path)
            root = git_place.confirm(top, shared, _git(path, *git_place.QUESTION, env=env, budget=budget), path)
        except git_place.Elsewhere as exc:
            error = InvalidGitAnalysis(f"Git checkout{f' at {pointer}' if pointer else ''} is not accepted: {exc}")
            error.fixed = True  # the reasons of ``git_place`` are constants too
            raise error from exc
    else:
        path = path.expanduser().resolve()
        root = Path(_text(_git(path, "rev-parse", "--show-toplevel", env=env, budget=budget), "repository root"))
    _require(root.is_absolute() and root.is_dir(), "repository must be a non-bare worktree")
    root = root.resolve()
    # `core.worktree` can name the checkout of another repository, and every later command runs in `root`. It can also name
    # another directory of this one, and then the files of `path` would not be the ones that are read.
    _require(root == path or _git_directory(root, env, budget) == _git_directory(path, env, budget),
             "the Git data of the directory names a working tree of another repository")
    asked = path.resolve()  # "." has no parents
    _require(any(os.path.samefile(root, place) for place in (asked, *asked.parents)),
             "the Git data of the directory names a working tree that does not hold it")
    return root


def _new_entry(path: Path) -> None:
    """``git_place.new_entry`` for the ownership commands, which reach the package only through this module."""
    try:
        git_place.new_entry(path)
    except git_place.Elsewhere as exc:
        error = InvalidGitAnalysis(str(exc))
        error.fixed = True
        raise error from exc


@contextmanager
def _private_index(worktree: Path, env: dict[str, str] | None, budget: GitCommandBudget | None):
    """An environment in which Git reads and writes a private copy of the index of a working tree.

    ``git diff`` writes the index again when only the dates of a file changed, whatever
    ``GIT_OPTIONAL_LOCKS`` says, and holds its lock meanwhile: a ``git add`` of the user could fail.
    The copy keeps the date of the index to the nanosecond, because Git reads again the files that
    are not older than its index: a later date would hide an edit that kept the size of a file. A
    working tree with no index has none here either. The Git directory gets no file: the shared part
    of a split index is only read (``core.splitIndex`` is off, see ``git_analysis_env``). Git also
    writes the directories of an index as tree objects when it expands a sparse one, so new objects
    go to a private directory too, and the ones of the repository are read as its alternate.

    The copy ends with the call: it is made in pieces, with a look at the cancellation and the time
    before each one, and an index above ``INDEX_BYTES`` is refused before any copy.
    """
    env = dict(os.environ if env is None else env)
    places = re.fullmatch(r"(.*/index)\n(.*/objects)\n", _decode(
        _git(worktree, "rev-parse", "--git-path", "index", "--git-path", "objects", env=env, budget=budget), "index path"),
        re.DOTALL)
    _require(places is not None, "the index of the working tree has no known place")
    index, objects = (worktree / place for place in places.groups())  # an absolute one stays as it is
    with temporary_directory("agent-braid-index-") as scratch:
        private = Path(scratch) / "index"
        (Path(scratch) / "objects").mkdir()
        try:
            # Git replaces an index and never writes in it, so what is open here is one whole index.
            with open(os.open(index, os.O_RDONLY | getattr(os, "O_NONBLOCK", 0)), "rb") as stream:
                seen = os.fstat(stream.fileno())
                _require(stat.S_ISREG(seen.st_mode), "the index of the working tree is not a file")
                _require(seen.st_size <= INDEX_BYTES, "the index of the working tree exceeds 512 MB")
                with private.open("xb") as copy:
                    while piece := stream.read(1024 * 1024):
                        _check_budget(budget)
                        copy.write(piece)
            os.utime(private, ns=(seen.st_atime_ns, seen.st_mtime_ns))
        except FileNotFoundError:
            pass
        except OSError as exc:
            error = InvalidGitAnalysis("the index of the working tree could not be copied")
            error.fixed = True
            raise error from exc
        alternate = os.fspath(objects).replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")
        yield {**env, "GIT_INDEX_FILE": str(private), "GIT_OBJECT_DIRECTORY": str(Path(scratch) / "objects"),
               "GIT_ALTERNATE_OBJECT_DIRECTORIES": f'"{alternate}"'}


# What Git writes beside a listing that succeeds: a directory it left out; and what hides nothing: advice, line endings, a
# bad line in an attributes file, and an ignore or attributes file that it does not read, without which more files show.
_NOT_OPENED = re.compile(rb"warning: could not open directory '(.+)/': ")
_HARMLESS = re.compile(rb"hint: |warning: (in the working copy of '.*', )?(LF|CRLF) will be replaced by |"
                           rb"The file will have its original line endings |"
                           rb"ignoring [A-Z].{3} extension|"  # of the index; one that matters has a lower-case name
                           rb"warning: Negative patterns are ignored in git attributes|Use '\\!' for literal leading exclamation|"
                           rb"\S+ is not a valid attribute name: |\[attr\].* not allowed: |"
                           rb"warning: ignoring overly long attributes line \d+|"
                           rb"warning: unable to access '(.*/)?\.git(ignore|attributes)': ")


def _unread(messages: list[bytes]) -> tuple[list[str], bool]:
    """The directories that Git could not open, and whether it said anything else that may hide a change.

    Git puts a question mark for a control character in a name, so a name with one is not
    compared: it counts as "anything else", as every message does that is not known here.
    """
    closed, other = [], False
    for message in messages:
        found = _NOT_OPENED.match(message)
        if found and b"?" not in found[1]:
            closed.append(_name(found[1]))
        elif not _HARMLESS.match(message):
            other = True
    return sorted(set(closed)), other


def _git_directory(path: Path, env: dict[str, str] | None, budget: GitCommandBudget | None) -> Path:
    return Path(_text(_git(path, "rev-parse", "--absolute-git-dir", env=env, budget=budget),
                      "Git directory")).resolve()


def _common_identity(root: Path, base: str, env: dict[str, str] | None = None,
                     budget: GitCommandBudget | None = None) -> str:
    roots = _text(_git(root, "rev-list", "--max-parents=0", base, "--", env=env, budget=budget),
                  "root commits").splitlines()
    _require(bool(roots), "repository has no root commit")
    return hashlib.sha256("\n".join(sorted(roots)).encode()).hexdigest()


def _checked(items, budget: GitCommandBudget | None):
    """The items, with a look at the cancellation and the time before each one: a list from Git can be very long."""
    for item in items:
        _check_budget(budget)
        yield item


def _one_ref(revision: str, messages: bytes) -> bool:
    """Whether Git had one meaning for the revision: it takes a tag before a branch of the same name and only warns, and the
    caller most likely means the branch. A full commit id is always the commit, also when a ref has that name."""
    return b"ambiguous" not in messages or re.fullmatch("[0-9a-fA-F]{40}", revision) is not None


def _resolve(root: Path, revision: str, env: dict[str, str] | None = None,
             budget: GitCommandBudget | None = None, pointer: str | None = None) -> str:
    _require(isinstance(revision, str) and revision.strip() and "\0" not in revision, "invalid Git revision",
             pointer=pointer, expected="a non-blank string without a null character" if pointer is not None else None)
    if pointer is None:
        messages: list[bytes] = []
        output = _git(root, "-c", "core.warnAmbiguousRefs=true", "rev-parse", "--verify", f"{revision}^{{commit}}",
                      env=env, budget=budget, messages=messages)
        # HEAD is the one of the working tree, also when a ref has that name.
        _require(revision == "HEAD" or _one_ref(revision, b"\n".join(messages)), "revision is ambiguous: more than one ref has this name")
    else:
        # The revision is a request value: the refusal names its place, never the value or Git's message.
        found = {"pointer": pointer, "expected": "an existing local branch, tag or commit"}
        _require(not revision.startswith("-"), "revision not found", **found)
        process = _git_result(root, "-c", "core.warnAmbiguousRefs=true", "rev-parse", "--verify", f"{revision}^{{commit}}",
                              env=env, budget=budget, allow_failure=True)
        _require(process.returncode == 0, "revision not found", **found)
        _require(_one_ref(revision, process.stderr),
                 "revision is ambiguous: more than one ref has this name", pointer=pointer,
                 expected="a full commit id, or a full name such as refs/heads/ followed by the name of the branch")
        output = process.stdout
    value = _text(output, "revision")
    _require(len(value) == 40 and all(char in "0123456789abcdef" for char in value),
             "revision did not resolve to a commit")
    return value


def _is_ancestor(root: Path, base: str, source: str,
                 env: dict[str, str] | None = None,
                 budget: GitCommandBudget | None = None) -> bool:
    process = _git_result(root, "merge-base", "--is-ancestor", base, source,
                          env=env, budget=budget, allow_failure=True)
    _require(process.returncode in {0, 1}, "Git ancestry observation failed")
    return process.returncode == 0


def _merge_bases(root: Path, base: str, tip: str, env: dict[str, str] | None = None,
                 budget: GitCommandBudget | None = None) -> list[str]:
    process = _git_result(root, "merge-base", "--all", base, tip, env=env, budget=budget,
                          allow_failure=True)
    _require(process.returncode in {0, 1}, "Git ancestry observation failed")
    return sorted(_decode(process.stdout, "merge bases").split())


def _history_cut(where: Path, env: dict[str, str] | None = None,
                 budget: GitCommandBudget | None = None) -> bool:
    """A shallow clone: parents are missing, so a merge base may not be the real one."""
    return _text(_git(where, "rev-parse", "--is-shallow-repository", env=env, budget=budget),
                 "shallow state") != "false"


def _history_rewritten(where: Path, env: dict[str, str] | None = None,
                       budget: GitCommandBudget | None = None) -> bool:
    """A grafts file or a replace ref: a commit can show parents it does not have."""
    grafts = Path(_text(_git(where, "rev-parse", "--git-path", "info/grafts", env=env, budget=budget),
                        "grafts path"))
    grafts = grafts if grafts.is_absolute() else where / grafts
    if grafts.exists():
        return True
    return bool(_git(where, "for-each-ref", "--count=1", "refs/replace/", env=env, budget=budget).strip())


def _start(where: Path, base: str, tip: str, label: str, *, env: dict[str, str] | None,
           budget: GitCommandBudget | None, pointer: str | None, history: dict | None,
           commit: bool) -> str | None:
    """Commit the source is compared from, or ``None`` when the history does not settle one.

    ``history`` is ``None`` for the strict rule (the base is an ancestor of the source). Otherwise
    it is filled with ``mergeBase`` and with the ``reason`` that keeps the source from being
    independent of anything.
    """
    if history is None:
        _require(_is_ancestor(where, base, tip, env, budget),
                 f"base revision is not an ancestor of the {label}", pointer=pointer,
                 expected="a source that descends from baseRevision, or moved-base analysis")
        return base
    history.clear()
    # Rewritten parents can make any commit look like an ancestor, so this comes first.
    if _history_rewritten(where, env, budget):
        history["reason"] = reasons.HISTORY_INCOMPLETE
        return None
    if _is_ancestor(where, base, tip, env, budget):
        merge_base = base
    elif _history_cut(where, env, budget):
        history["reason"] = reasons.HISTORY_INCOMPLETE
        return None
    else:
        bases = _merge_bases(where, base, tip, env, budget)
        _require(bool(bases), f"the {label} shares no history with the base revision",
                 pointer=pointer, expected="a source with a common ancestor with baseRevision")
        if len(bases) > 1:
            history["reason"] = reasons.MERGE_BASE_AMBIGUOUS
            return None
        merge_base = bases[0]
    history["mergeBase"] = merge_base
    if commit and merge_base == tip:
        history["reason"] = reasons.SOURCE_MERGED
    return merge_base


def _folded(path: str) -> tuple[str, ...]:
    """The folded path ``footprint_overlap`` compares; the empty tuple is the root.

    No element is empty or holds a ``/``: ``_fold_path`` splits a segment on the separator that
    normalization produces, and returns the root for a path with a piece that reads as ``..``.
    """
    return tuple(_fold_path([segment for segment in path.split("/") if segment not in ("", ".")]))


def _segments(path: str) -> list[str]:
    return [segment for segment in path.split("/") if segment not in ("", ".")]


def _spellings(path: str):
    """``((directory, folded name), segment)`` for each directory of a path and the name by which the path goes on."""
    segments = _segments(path)
    for position, name in enumerate(_first_names(segments)):
        if name is not None:
            yield (tuple(segments[:position]), name), segments[position]


# How much memory one ``_Paths`` may take, in bytes as ``__init__`` estimates them.
INDEX_SIZE = 500_000_000


class _Paths:
    """Git paths, indexed to ask whether a path is not disjoint from one of them under ``footprint_overlap``.

    Two Git paths are not disjoint there when the folded segments of one are a prefix of the
    other's (the same file, a directory above it, or a case or normalization variant), or when
    they part at one folded name in two spellings (``Lib/a`` and ``lib/b``). A path whose
    segments all fold to nothing, or with a piece that folds to ``..``, is the root, a prefix of
    every path. ``tests/test_git_adapter_moved_base.py`` holds ``meets`` equal to one ``overlap``
    call for each pair, on listed and on random paths.
    """

    def __init__(self, paths, budget: GitCommandBudget | None = None) -> None:
        self.files, self.above, self.spelled = {}, {}, {}
        self.size = 0  # an estimate of the memory that the tables take, meant to stay above the real use
        for path in _checked(paths, budget):
            # A name can fold to many segments (U+FF0F is a slash there), so the key decides and not the text.
            key = _folded(path)
            known, depth = len(self.above) + len(self.spelled), max(len(key), path.count("/") + 1)
            fits = self.size + 8 * depth ** 2 <= INDEX_SIZE  # the keys of this path alone can take gigabytes
            if fits:
                self._count(path, key, self.files, self.above, self.spelled)
                # A directory, or a spelling of one, not seen before is a key as long as its depth; a shared one is there once.
                # Each name is kept twice, as written and folded, and one that is not ASCII takes more for itself.
                self.size += (200 + (70 if path.isascii() else 140) * depth + 4 * (len(path) + sum(map(len, key)))
                              + (len(self.above) + len(self.spelled) - known) * (500 + 8 * depth))
            _require(fits and self.size <= INDEX_SIZE,
                     "the changed or ignored paths of a source lie in too many nested directories")

    @staticmethod
    def _count(path: str, key: tuple[str, ...], files: dict, above: dict, spelled: dict) -> None:
        """Add what one path, folded to ``key``, puts in the three tables: how many paths stand behind each key."""
        files[key] = files.get(key, 0) + 1
        for length in range(len(key)):
            above[key[:length]] = above.get(key[:length], 0) + 1
        for place, segment in _spellings(path):
            segments = spelled.setdefault(place, {})
            segments[segment] = segments.get(segment, 0) + 1

    def meets(self, path: str, without=()) -> bool:
        """Whether ``path`` is not disjoint from one of the paths, other than those of ``without``.

        ``without`` names paths of the index, each once. The answer is the one of an index built
        from the rest, at the cost of the few paths left out and not of the whole index.
        """
        files, above, spelled = {}, {}, {}
        for name in without:
            self._count(name, _folded(name), files, above, spelled)
        key = _folded(path)
        if (self.above.get(key, 0) > above.get(key, 0)
                or any(self.files.get(key[:length], 0) > files.get(key[:length], 0) for length in range(len(key) + 1))):
            return True
        # Another spelling than the one of the path that is left when the paths of ``without`` go. The spellings are
        # counted and not visited: there can be thousands, and as many paths to ask for.
        for place, segment in _spellings(path):
            known = self.spelled.get(place, {})
            gone = sum(count >= known.get(other, 0) for other, count in spelled.get(place, {}).items() if other != segment)
            if len(known) - (segment in known) > gone:
                return True
        return False


def _paths_overlap(left: list[str], right: list[str], budget: GitCommandBudget | None = None) -> bool:
    """True unless every pair of observed Git paths is disjoint under ``footprint_overlap`` (``_Paths``)."""
    index = _Paths(right, budget)
    return any(index.meets(path) for path in _checked(left, budget))


# Entries of one directory that are compared by spelling; a larger directory counts as holding the name.
DIRECTORY_NAMES = 100_000


class _Disk:
    """What is on disk below a working tree, asked by path and never through a link.

    ``holds(path)`` is true when a file, a link or a directory is at the path, and also when a
    file or a link stands where the path goes on. Such a link is not followed, so no file
    outside the working tree is looked at: the path is taken as held. What cannot be read is
    taken as held too. The kind of each directory on the way is remembered, so the absent
    entries of a sparse checkout cost one look for each directory that is not there.

    The look is by the exact name, and a file system that tells letter cases or normalization
    forms apart answers "not there" for ``build/out.o`` beside a ``build/Out.o``. With
    ``spellings`` the directory where the path stops is listed, once, and a name in it that
    folds like the missing one (``footprint_overlap``) holds the path too. So the answer does
    not depend on the file system. The entries of a sparse checkout are asked without it: Git
    writes them by their exact names.
    """

    def __init__(self, root: Path) -> None:
        self.root, self.kinds, self.names = os.fsencode(root), {}, {}

    def _spelled(self, directory: bytes, part: bytes) -> bool:
        """Whether ``directory``, which is no link, holds a name that folds like ``part``."""
        if directory not in self.names:
            found: set | None = set()
            try:
                with os.scandir(directory) as entries:
                    for entry in entries:
                        if len(found) >= DIRECTORY_NAMES:
                            found = None
                            break
                        found.add(_folded(os.fsdecode(entry.name)))
            except OSError:
                found = None
            self.names[directory] = found
        found = self.names[directory]
        key = _folded(os.fsdecode(part))
        return found is None or not key or key in found

    def holds(self, path: str | bytes, spellings: bool = False) -> bool:
        if isinstance(path, str):
            path = path.encode("utf-8", "surrogateescape")
        parts = [part for part in path.split(b"/") if part]
        if b".." in parts:
            return True
        current = self.root
        for position, part in enumerate(parts):
            above, current = current, os.path.join(current, part)
            last = position == len(parts) - 1
            kind = None if last else self.kinds.get(current)
            if kind is None:
                try:
                    kind = "directory" if stat.S_ISDIR(os.lstat(current).st_mode) else "other"
                except (FileNotFoundError, NotADirectoryError):
                    kind = "absent"
                except OSError:
                    kind = "other"
                if not last:
                    self.kinds[current] = kind
            if kind != "directory":
                return kind == "other" or spellings and self._spelled(above, part)
        return True


# What a command that stopped leaves in the Git directory of its working tree until it is finished or aborted.
MIDWAY = ("MERGE_HEAD", "CHERRY_PICK_HEAD", "REVERT_HEAD", "REBASE_HEAD", "BISECT_LOG", "rebase-merge",
          "rebase-apply", "sequencer")


class _Marks:
    """The index entries that Git takes as unchanged without a look at the file, from ``git ls-files -v --stage -z``.

    It is the sink of that listing, which has one line for each index entry: only the marked
    names are kept, so memory grows with the marks and not with the index. A lower-case tag is
    assume-unchanged and ``S`` is skip-worktree. ``disk`` is given for a sparse checkout, where
    a skip-worktree entry with no file is the normal state and is left out. ``submodules`` are the
    entries of a submodule whose directory is not empty, checked out or not, whatever their mark.
    """

    def __init__(self, root: Path, disk: _Disk | None) -> None:
        self.root, self.disk, self.rest, self.size = os.fsencode(root), disk, b"", 0
        self.names, self.submodules, self.gone = [], [], False

    def _keep(self, names: list[str], name: bytes) -> None:
        self.size += len(name)
        _require(self.size <= MAX_GIT_OUTPUT, "the marked index entries exceed 8 MB")
        names.append(_name(name))

    def _filled(self, name: bytes) -> bool:
        path, above = os.path.join(self.root, name), os.path.dirname(name)
        if os.path.realpath(os.path.dirname(path)) != os.path.normpath(os.path.join(os.path.realpath(self.root), above)):
            return True  # behind a link: what is there is not of this working tree, and it is not looked at
        try:
            with os.scandir(path) as entries:
                return any(True for _ in entries)
        except OSError:
            return os.path.lexists(path)  # it is there and cannot be listed

    def __call__(self, chunk: bytes) -> None:
        entries = (self.rest + chunk).split(b"\0")
        self.rest = entries.pop()
        for entry in entries:
            header, separator, name = entry.partition(b"\t")  # "H 100644 <object id> 0<TAB>name"
            _require(bool(separator), "malformed index entry")
            tag = header[:1]
            if tag.islower() or tag == b"S" and (self.disk is None or self.disk.holds(name)):
                self._keep(self.names, name)
                # Both marks, in a sparse checkout: the file is not there because it was not checked out.
                self.gone |= not (tag == b"s" and self.disk) and not os.path.lexists(os.path.join(self.root, name))
            if header[2:9] == b"160000 " and self._filled(name):
                self._keep(self.submodules, name)


def _marks(worktree: Path, directory: Path, disk: _Disk, env: dict[str, str], budget: GitCommandBudget | None) -> _Marks:
    """The marks of a working tree; ``directory`` is its Git directory and ``env`` has its private index."""
    sparse = _git_result(worktree, "config", "--type=bool", "--get", "core.sparseCheckout", env=env,
                         budget=budget, allow_failure=True)
    _require(sparse.returncode in {0, 1}, "Git configuration observation failed")
    marks = _Marks(worktree, disk if sparse.stdout.strip() == b"true" and (directory / "info" / "sparse-checkout").is_file()
                   else None)
    _git_stream(worktree, "ls-files", "-v", "--stage", "-z", env=env, budget=budget, sink=marks)
    return marks


def _hidden(place: dict, changed: dict[str, str], env: dict[str, str] | None,
            budget: GitCommandBudget | None) -> dict:
    """What a working tree holds that Git does not compare, by cause; seven commands whatever the size.

    ``place`` is what ``_snapshot`` found: the working tree, the commit it is compared from, its
    ``HEAD``, the ignore options, the nested repositories and what Git wrote beside its listings.
    ``changed`` has the status of each path of its changes.

    ``marked``
        Index entries marked assume-unchanged or skip-worktree (``_Marks``). Outside a sparse
        checkout a skip-worktree entry counts whether its file is there or not: the file can
        have been deleted or renamed behind the mark. A sparse checkout is a working tree with
        ``core.sparseCheckout`` true and a pattern file of its own (``info/sparse-checkout`` in
        its Git directory): the setting alone, left over or set for another working tree, is
        none.
    ``staged``
        Paths that differ between the index and the start commit and are no change of the
        files: staged and then undone on disk, or a staged new file that was deleted.
    ``ignored``
        The names that an ignore rule hides. A directory with nothing but such files is one
        name, so a build directory costs one line; those names are also in ``directories``.
    ``nested``
        Other repositories and working trees below this one.
    ``committed``
        Paths that the commits of the working tree change and that its index and its files put
        back: a merge of its ``HEAD`` carries them.
    ``undone``
        True when the commits delete a path that the files hold, as it was or edited: they can have
        renamed a directory, and then a file that the other source adds to it conflicts at a path
        that is in no list.
    ``displaced``
        The same for a path that only the index deletes.
    ``gone``
        True when a marked file is not on disk, outside what a sparse checkout left out: it was
        deleted or moved behind the mark, and a move can be the rename of a directory.
    ``submodules``
        Submodules whose directory is not empty. Git is not asked for uncommitted work inside one,
        because its own configuration could start a program, so it may hold some. Nor does it name
        a file in the directory of a submodule that was not checked out.
    ``unreadable``
        Directories that Git could not open: it writes a warning and lists nothing of them.
    ``unread``
        True when Git wrote anything else that may hide a change (``_unread``).
    ``midway``
        True when a merge, a rebase, a patch series, a cherry-pick, a revert or a bisect was
        started in the working tree and not finished (``MIDWAY``): its Git directory still holds
        the file or the directory of that command. The ``HEAD`` and the files are then not the
        whole of its work. A merge that is not committed has the merged commit as a parent to
        be, which no diff shows; a rebase that stopped has commits it has not replayed.

    The names are compared and never reported, so one that is not UTF-8 is kept as it is.
    """
    worktree = place["worktree"]
    directory = _git_directory(worktree, env, budget)
    disk = _Disk(worktree)
    with _private_index(worktree, env, budget) as private:
        marks = _marks(worktree, directory, disk, private, budget)
        staged = _listing(worktree, "diff", "--cached", "--name-status", "-z", "--no-renames", place["start"], "--",
                          env=private, budget=budget)
        ignored = [_name(item) for item in _listing(
            worktree, *place["ignore"], "ls-files", "-z", "--others", "--ignored", "--exclude-standard", "--directory",
            env=private, budget=budget)]
    committed = [] if place["head"] == place["start"] else _listing(
        worktree, "diff", "--name-status", "-z", "--no-renames", place["start"], place["head"], "--", env=env, budget=budget)
    committed, staged = (list(zip(listed[::2], map(_name, listed[1::2]))) for listed in (committed, staged))
    staged_only = [name for _, name in staged if name not in changed]
    unreadable, unread = _unread(place["messages"])
    midway = any(os.path.lexists(directory / name) for name in MIDWAY)
    if not midway and (directory / "reftable").is_dir():
        # There a cherry-pick or a revert that stopped is a ref and not a file.
        midway = any(_git_result(worktree, "rev-parse", "--verify", "--quiet", name, env=env, budget=budget,
                                 allow_failure=True).returncode == 0 for name in ("CHERRY_PICK_HEAD", "REVERT_HEAD"))
    return {
        "marked": marks.names,
        "staged": staged_only,
        "committed": sorted({name for _, name in committed if name not in changed} - set(staged_only)),
        "undone": any(status == b"D" and changed.get(name) != "D" for status, name in committed),
        "displaced": any(status == b"D" and changed.get(name) != "D" for status, name in staged),
        "gone": marks.gone,
        "submodules": marks.submodules,
        "unreadable": unreadable,
        "unread": unread,
        "ignored": [name.rstrip("/") for name in ignored],
        "directories": {name.rstrip("/") for name in ignored if name.endswith("/")},
        "nested": place["nested"],
        "midway": midway,
        "disk": disk,
        "worktree": worktree,
    }


def _parse_name_status(output: bytes) -> list[tuple[str, str]]:
    parts = output.split(b"\0")
    if parts and parts[-1] == b"":
        parts.pop()
    _require(len(parts) % 2 == 0, "malformed Git name-status output")
    changes = []
    for index in range(0, len(parts), 2):
        status = _decode(parts[index], "change status")
        path = _decode(parts[index + 1], "changed path")
        _require(path and not path.startswith("/") and "\x00" not in path,
                 "unsafe changed path")
        changes.append((status, path))
    return changes


def _parse_raw(output: bytes):
    """New mode, new id, status, path and the ids of the files of each entry of a raw diff.

    The files are the old and the new one, without a side that is absent, a submodule, or a file of a working tree,
    which has no id.
    """
    for header, path in _parse_name_status(output):
        fields = header.split(" ")  # :<old mode> <new mode> <old id> <new id> <status>
        _require(len(fields) == 5 and header.startswith(":"), "malformed Git raw diff output")
        old_mode, mode, old, name, status = fields
        yield mode, name, status, path, [version for kind, version in ((old_mode[1:], old), (mode, name))
                                         if kind not in {"000000", "160000"} and version.strip("0")]


def _require_no_program(worktree: Path, env: dict[str, str] | None, budget: GitCommandBudget | None,
                        pointer: str | None = None) -> None:
    """Refuse a working tree whose files Git cannot read without a program that the repository configures.

    Git runs clean and process filters when it reads working-tree files, and a hook that the
    configuration defines when it writes the index; commit sources do neither.
    """
    for setting, label, thing in ((r"^filter\..*\.(clean|process)$", "clean or process filter", "filter"),
                                  (r"^hook\.(.*\.)?command$", "hook command", "hook in its configuration")):
        programs = _git_result(worktree, "config", "-z", "--get-regexp", setting,
                               env=env, budget=budget, allow_failure=True)
        _require(programs.returncode in {0, 1}, "Git configuration observation failed")
        _require(not any(entry.partition(b"\n")[2].strip() for entry in programs.stdout.split(b"\0")),
                 f"worktree source has a repository {label}", pointer=pointer,
                 expected=f"a commit source, or a repository without such a {thing}")


def _ignore_options(worktree: Path, excludes: str | None, env: dict[str, str] | None,
                    budget: GitCommandBudget | None) -> tuple[str, ...]:
    """The options of a listing of ignored or untracked files; ``excludes`` is the user's ignore file."""
    # The user's ignore file counts as in Git: only when the repository configuration names none.
    # `core.ignoreCase` stays when a repository moves to a file system that tells letter cases apart, and there
    # it hides a new file whose name differs from a tracked one only in them.
    ignore: tuple[str, ...] = () if os.path.lexists(worktree / ".GIT") else ("-c", "core.ignoreCase=false")
    if excludes is not None:
        own = _git_result(worktree, "config", "--get", "core.excludesFile", env=env, budget=budget,
                          allow_failure=True)
        _require(own.returncode in {0, 1}, "Git configuration observation failed")
        if own.returncode == 1:
            ignore = (*ignore, "-c", f"core.excludesFile={excludes}")
    return ignore


def _untracked(worktree: Path, ignore: tuple[str, ...], env: dict[str, str], budget: GitCommandBudget | None,
               messages: list[bytes] | None = None) -> list[bytes]:
    """The untracked names of a working tree that no rule ignores; ``env`` has its private index.

    A name that ends in a slash is another repository or worktree below this one.
    """
    # No option against the cache of untracked files: `git ls-files` reads the directories whatever
    # `core.untrackedCache` says (only `git status` uses that cache), and a test holds it.
    listed = _git(worktree, *ignore, "ls-files", "-z", "--others", "--exclude-standard",
                  env=env, budget=budget, messages=messages)
    # A temporary directory below this working tree holds the copy of the index, which is no change of anybody.
    scratch = os.path.relpath(os.path.realpath(os.path.dirname(env["GIT_INDEX_FILE"])), os.path.realpath(worktree))
    return [item for item in listed.split(b"\0") if item and not item.startswith(os.fsencode(scratch) + b"/")]


def _uncommitted(worktree: Path, head: str, ignore: tuple[str, ...], env: dict[str, str],
                 budget: GitCommandBudget | None) -> bool | None:
    """Whether a working tree holds work that its ``HEAD`` does not, or ``None`` when that cannot be told.

    It takes the place of ``git status``, which starts a second Git inside each submodule under the configuration of that
    submodule. So nothing is told of a working tree with a submodule whose directory is not empty, nor of one with a
    marked index entry (``_Marks``), whose file Git does not look at.
    """
    with _private_index(worktree, env, budget) as private:
        marks = _marks(worktree, _git_directory(worktree, env, budget), _Disk(worktree), private, budget)
        if marks.submodules or marks.names:
            return None
        # The second one for a change that is staged and undone in the files.
        return any(_git(worktree, *_STRICT_STAT, "diff", *cached, "--raw", "-z", "--no-renames", head, "--", env=private,
                        budget=budget) for cached in ((), ("--cached",))) or bool(_untracked(worktree, ignore, private, budget))


def _snapshot(root: Path, base: str, source: dict,
              env: dict[str, str] | None = None,
              budget: GitCommandBudget | None = None,
              pointer: str | None = None,
              history: dict | None = None,
              excludes: str | None = None,
              place: dict | None = None,
              ask_place: bool = True) -> tuple[list[tuple[str, str]], str, str]:
    """Changes, resolved source and fingerprint of one source.

    ``place``, when given, is filled for a worktree source whose history settles a start commit:
    the working tree, that commit, the ignore options and the nested repositories among the
    untracked paths. It is what ``_hidden`` needs. ``ask_place`` is the one of ``_repo_root``.
    """
    kind = source.get("kind")
    here = pointer or ""
    _require(kind in {"commit", "worktree"}, "unsupported Git source kind",
             pointer=f"{here}/kind" if pointer is not None else None,
             expected="one of commit, worktree")
    if pointer is None:
        _require(set(source) == ({"kind", "revision"} if kind == "commit" else {"kind", "path"}),
                 "invalid Git source")
    else:
        exact_keys(source, {"kind", "revision"} if kind == "commit" else {"kind", "path"},
                   "invalid Git source", here)
    if kind == "commit":
        resolved = _resolve(root, source["revision"], env, budget,
                            f"{here}/revision" if pointer is not None else None)
        start = _start(root, base, resolved, "commit source", env=env, budget=budget,
                       pointer=f"{here}/revision" if pointer is not None else None,
                       history=history, commit=True)
        if start is None:
            return [], resolved, _EMPTY_SNAPSHOT
        raw = _git(root, "diff", "--no-ext-diff", "--no-textconv", "--raw", "--no-abbrev", "-z",
                   "--no-renames", start, resolved, "--", env=env, budget=budget)
        changes, blobs, files = [], {}, {}
        for position, (mode, name, status, path, versions) in enumerate(_parse_raw(raw)):
            files.update(dict.fromkeys(versions))
            if status in {"A", "M"}:
                if mode in {"120000", "160000"}:
                    status = "B"
                else:
                    blobs[position] = name
            changes.append((status, path))
        files = dict(zip(files, _objects(root, list(files), env, budget)))
        _require_small(files.values())
        payload = _git(root, "diff", "--no-ext-diff", "--no-textconv", "--binary",
                       "--no-renames", start, resolved, "--", env=env, budget=budget)
        for position, binary in zip(blobs, _nul_in_blobs(root, list(blobs.values()), env, budget,
                                                         [files[name] for name in blobs.values()])):
            if binary:
                changes[position] = ("B", changes[position][1])
        return changes, resolved, hashlib.sha256(payload).hexdigest()
    _require(kind == "worktree", "unsupported Git source kind")
    at_path = f"{here}/path" if pointer is not None else None
    worktree = _repo_root(Path(source["path"]), env, budget, ask_place=ask_place, pointer=at_path)
    head = _resolve(worktree, "HEAD", env, budget)
    common_root = _text(_git(root, "rev-parse", "--git-common-dir", env=env, budget=budget),
                        "common directory")
    common_worktree = _text(
        _git(worktree, "rev-parse", "--git-common-dir", env=env, budget=budget),
        "common directory",
    )
    common_root_path = (root / common_root).resolve() if not Path(common_root).is_absolute() else Path(common_root).resolve()
    common_worktree_path = ((worktree / common_worktree).resolve()
                            if not Path(common_worktree).is_absolute() else Path(common_worktree).resolve())
    _require(common_root_path == common_worktree_path,
             "worktree does not belong to the declared repository", pointer=at_path,
             expected="a worktree of the declared repository")
    _require_no_program(worktree, env, budget, at_path)
    start = _start(worktree, base, head, "worktree HEAD", env=env, budget=budget, pointer=at_path,
                   history=history, commit=False)
    if start is None:
        return [], f"worktree:{head}", _EMPTY_SNAPSHOT
    with _private_index(worktree, env, budget) as private:
        changes, fingerprint = _read_worktree(worktree, start, head, private, budget, excludes, place)
    return changes, f"worktree:{head}", fingerprint


def _read_worktree(worktree: Path, start: str, head: str, env: dict[str, str], budget: GitCommandBudget | None,
                   excludes: str | None, place: dict | None) -> tuple[list[tuple[str, str]], str]:
    """Changes and fingerprint of a working tree from the commit ``start``; ``env`` has its private index."""
    messages: list[bytes] = []
    # Without --ignore-submodules Git runs a status in every checked-out submodule, under that
    # submodule's own configuration (its filters included). "dirty" still compares its commit.
    raw = _git(worktree, *_STRICT_STAT, "diff", "--no-ext-diff", "--no-textconv", "--ignore-submodules=dirty",
               "--raw", "--no-abbrev", "-z", "--no-renames", start, "--", env=env, budget=budget, messages=messages)
    ignore = _ignore_options(worktree, excludes, env, budget)
    untracked = _untracked(worktree, ignore, env, budget, messages)
    changes, files = [], {}
    for _, _, status, path, versions in _parse_raw(raw):
        changes.append((status, path))
        files.update(dict.fromkeys(versions))
    _require_small(_objects(worktree, list(files), env, budget))  # the files on disk are looked at below
    untracked_paths = [_decode(item, "untracked path") for item in untracked]
    # A name that ends in a slash is another repository or worktree below this one. Git does not read
    # its files, and they are not a change of this source: the path is unobserved, like an ignored one.
    nested = [path.rstrip("/") for path in untracked_paths if path.endswith("/")]
    untracked_paths = [path for path in untracked_paths if not path.endswith("/")]
    if place is not None:
        place.clear()
        place.update(worktree=worktree, start=start, head=head, ignore=ignore, nested=nested, messages=messages)
    changes.extend(("A", path) for path in untracked_paths)
    modes = _index_modes(worktree, [path for status, path in changes if status in {"A", "M"}],
                         env, budget)
    classified = []
    for status, path in changes:
        candidate = worktree / path
        if status in {"A", "M"}:
            if candidate.is_symlink() or modes.get(path) in {"120000", "160000"}:
                status = "B"
            elif candidate.is_file():
                resolved_candidate = candidate.resolve()
                _require(resolved_candidate.is_relative_to(worktree), "changed path escapes worktree")
                data = _read_bounded(resolved_candidate)
                _require(len(data) <= MAX_GIT_OUTPUT, "changed file exceeds 8 MB")
                if b"\0" in data:
                    status = "B"
            else:
                status = "B"
        classified.append((status, path))
    changes = classified
    payload = _git(worktree, *_STRICT_STAT, "diff", "--no-ext-diff", "--no-textconv", "--ignore-submodules=dirty",
                   "--binary", "--no-renames", start, "--", env=env, budget=budget)
    hashes = []
    for name in sorted(untracked_paths):
        candidate = worktree / name
        if candidate.is_symlink():
            data = os.readlink(candidate).encode("utf-8", "surrogateescape")
        else:
            candidate = candidate.resolve()
            _require(candidate.is_relative_to(worktree) and candidate.is_file(),
                     "unsafe or non-file untracked path")
            data = _read_bounded(candidate)
        _require(len(data) <= MAX_GIT_OUTPUT, "untracked file exceeds 8 MB")
        hashes.append((name, hashlib.sha256(data).hexdigest()))
    return changes, hashlib.sha256(payload + _canonical(hashes)).hexdigest()


def _record(operation: dict, repo_id: str, base: str, root: Path,
            env: dict[str, str] | None = None,
            budget: GitCommandBudget | None = None, pointer: str | None = None,
            moved: bool = False, excludes: str | None = None, ask_place: bool = True) -> tuple[dict, dict]:
    """Return the AIM record and its observation; with ``moved`` the observation has a ``history``.

    The observation also has ``hidden`` (``_hidden``; empty for a commit source) and ``resources``,
    the resource of each changed path; the caller takes both out before the observation is stored.

    The source is observed twice and must not have changed between. What it hides is listed
    once, between the two: it is no part of the record, and a working tree that is in use gains
    and loses ignored files all the time. A path that stops being hidden before the listing is
    a change that the second observation sees, and one that stops after it was listed. A hidden
    file that appears after the listing is like one that appears after the call.
    """
    required = {"instanceId", "attemptId", "source", "dependencies", "uncertainPaths"}
    here = pointer or ""
    at = (lambda name: f"{here}/{name}") if pointer is not None else (lambda name: None)
    if pointer is None:
        _require(set(operation) == required, "invalid Git operation fields")
    else:
        exact_keys(operation, required, "invalid Git operation fields", here)
    for name in ("instanceId", "attemptId"):
        _require(isinstance(operation[name], str) and operation[name].strip(), f"invalid {name}",
                 pointer=at(name), expected="a non-blank string" if pointer is not None else None)
    dependencies = operation["dependencies"]
    uncertain = operation["uncertainPaths"]
    for name, items in (("dependencies", dependencies), ("uncertainPaths", uncertain)):
        _require(isinstance(items, list), f"invalid {name}", pointer=at(name),
                 expected="an array of nonempty strings" if pointer is not None else None)
        for index, item in enumerate(items):
            _require(isinstance(item, str) and bool(item), f"invalid {name}",
                     pointer=at(f"{name}/{index}"),
                     expected="a nonempty string" if pointer is not None else None)
    _require(isinstance(operation["source"], dict), "invalid Git source", pointer=at("source"),
             expected="an object describing a commit or worktree source" if pointer is not None else None)
    place: dict = {}
    history, again = ({}, {}) if moved else (None, None)
    before = _snapshot(root, base, operation["source"], env, budget, at("source"), history, excludes, place,
                       ask_place=ask_place)
    changes, resolved, snapshot = before
    hidden = _hidden(place, {path: status for status, path in changes}, env, budget) if place else {}
    after = _snapshot(root, base, operation["source"], env, budget, at("source"), again, excludes, ask_place=ask_place)
    _require(history == again and before == after, "Git source changed during observation; ask again when nothing writes to it")
    undetermined = False
    if history is not None:
        merge_base = history.get("mergeBase")
        undetermined = merge_base is None
        history["reasons"] = [history.pop("reason")] if "reason" in history else []
        history["commit"] = None if resolved.startswith("worktree:") else resolved
        history["baseMoved"] = merge_base not in {None, base}
        if history["baseMoved"]:
            drift = _listing(root, "diff", "--name-status", "-z", "--no-renames", merge_base, base, "--", env=env,
                             budget=budget)
            # Only a file that is added can meet a directory that the base renamed: one that is edited is still there.
            added = [path for status, path in changes if status == "A"] + hidden.get("committed", []) + hidden.get("staged", [])
            history["added"], history["paths"], history["drift"] = added, [path for _, path in changes], frozenset(drift[1::2])
            # With -t a directory that is gone is an entry of its own, beside its files.
            history["gone"] = {_name(item) for item in _listing(
                root, "diff-tree", "-r", "-t", "-z", "--name-only", "--no-renames", "--diff-filter=D", merge_base, base, "--",
                env=env, budget=budget)} if b"D" in drift[::2] else set()
            if _paths_overlap([_decode(item, "changed path") for item in drift[1::2]], history["paths"], budget):
                history["reasons"].append(reasons.BASE_DRIFT)
            if _below(added, history["gone"], budget):
                # The files that were there are the first half of a rename. When the other source brings the second
                # half, a file like one of them, Git moves what this one adds, or stops: only the third merge shows it.
                history["reasons"].append(reasons.DIRECTORY_REMOVED)
            if not changes:
                # Nothing of its own behind a base that moved: not a fact about the base tip.
                history["reasons"].append(reasons.NO_EFFECTS)
        elif not changes and not undetermined and history["commit"] is None:
            # A working tree on the base with nothing written: the work has not started, or it is hidden.
            history["reasons"].append(reasons.WORKTREE_UNCHANGED)
    effects = []
    resources = {}
    partial = False
    for status, path in sorted(changes, key=lambda item: (item[1], item[0])):
        resource = f"git://{repo_id}/{path}"
        if path in uncertain or status not in {"A", "M", "D"}:
            resource = f"git-unsupported://{repo_id}/{path}?operation={operation['instanceId']}"
            kind, partial = "unknown", True
        elif status == "D":
            resource = f"git-unsupported://{repo_id}/{path}?operation={operation['instanceId']}"
            kind, partial = "unknown", True
        else:
            kind = "write"
        effects.append({"kind": kind, "resource": resource})
        resources[path] = resource
    if uncertain:
        partial = True
    observation = {
        "base": base, "resolvedSource": resolved, "snapshot": f"sha256:{snapshot}",
        "changes": changes, "uncertainPaths": sorted(uncertain),
    }
    if history is not None:
        observation["mergeBase"] = history.get("mergeBase")
    record = {
        "aimVersion": "0.2.0-draft",
        "instanceId": operation["instanceId"],
        "attemptId": operation["attemptId"],
        "definition": {"id": "git-change-set", "digest": _digest(observation)},
        "inputDigest": _digest({"operation": operation, "observation": observation}),
        "dependencies": dependencies,
        "readVersions": {},
        "effects": {
            "declared": [], "inferred": [], "observed": effects,
            "coverage": {
                "status": "unknown" if undetermined else "partial" if partial else "complete",
                "domain": "Git tracked and non-ignored untracked path mutations",
                "method": "read-only Git snapshot",
            },
        },
        "evidence": [{
            "property": "independence", "method": "declared",
            "domain": "syntactic Git path identity only",
            "assumptions": ["Git observations are stable", "Hidden semantic effects are outside coverage"],
            "observationContract": "Resolved commits, diff bytes, and untracked content hashes",
            "executionContract": "No execution authorization; read-only analysis only",
            "assuranceClass": 1,
        }],
    }
    observation = {**observation, "hidden": hidden, "resources": resources}
    if history is not None:
        observation["history"] = history
    return record, observation


_HIDDEN = (("marked", reasons.HIDDEN_INDEX_MARK), ("staged", reasons.HIDDEN_STAGED),
           ("ignored", reasons.HIDDEN_UNTRACKED), ("nested", reasons.HIDDEN_NESTED),
           ("committed", reasons.HIDDEN_COMMITTED), ("submodules", reasons.HIDDEN_SUBMODULE),
           ("unreadable", reasons.HIDDEN_UNREADABLE))
_IN_THE_INDEX = ("marked", "staged", "committed")
_BELOW = ("nested", "submodules", "unreadable")  # what one holds there Git does not list, so two of them on one path are not compared


def _hidden_pairs(report: dict, sources: dict[str, dict], env: dict[str, str] | None,
                  budget: GitCommandBudget | None) -> dict[tuple[str, str], list[str]]:
    """The reasons of each pair in which one source changes a path that the other hides.

    ``sources`` maps an operation to its ``hidden`` paths (``_hidden``) and to the ``resources``
    of its changed paths. The resources of the changes that met a hidden path are added to the
    pair's ``sharedResources``: that is where the caller reads which path it is. A path that
    the other source hides in its index, by a mark or by a staged change, counts like a path it
    changes: its next commit can carry it. So two sources that both hide one path in the index
    get the reason, and so does an ignored file or a nested repository of one on a path that
    only the index of the other holds. Ignored files of two working trees are not compared with
    each other: each tree has its own. A source that a command left midway (``_hidden``) gives
    ``WORKTREE_MIDWAY`` to every pair it is in.

    A path meets a hidden one under the rule of ``footprint_overlap`` (``_Paths``). One case is
    looked at on disk: a changed path inside a directory that is ignored as a whole. Everything
    in such a directory is hidden, so the path is hidden when something is there
    (``_Disk.holds``) and not otherwise; `.claude/` ignored as a whole does not hide a
    `.claude/settings.json` that is not there. The look also finds a name in another spelling
    where the path stops, whatever the file system joins. A path that meets the directory
    itself only through another spelling is not looked up: it stays hidden. A path with
    nothing on disk is still hidden when it meets another ignored name; the ignored names of a
    source are indexed once for that, not once for each path.

    A pair that is ``independent-candidate`` after all this gets one more look, at the disk (and at the
    index, once for each working tree): a path that the other source changes, that the index of a working tree does not hold
    and that is there all the same is something no listing named (an empty directory, a named pipe,
    a name that the file system joins with another).
    """
    indexes: dict[tuple[str, str], _Paths] = {}
    untracked: dict[str, set[str]] = {}

    def beside(name: str) -> set[str]:
        """The paths of all the other sources that are on disk in this working tree and not in its index, asked once."""
        if name not in untracked:
            hidden = sources[name]["hidden"]
            there = sorted({path for other, source in sources.items() if other != name
                            for path in _checked(source["resources"], budget)
                            if hidden["disk"].holds(path)})
            if there:
                with _private_index(hidden["worktree"], env, budget) as private:
                    there = set(there) - set(_index_modes(hidden["worktree"], there, private, budget))
            untracked[name] = set(there)
        return untracked[name]

    def meets(name: str, cause: str, path: str) -> bool:
        _check_budget(budget)
        hidden = sources[name]["hidden"]
        if (name, cause) not in indexes:
            indexes[name, cause] = _Paths(set(hidden[cause]), budget)
        index = indexes[name, cause]
        if not index.meets(path):
            return False
        if cause != "ignored":
            return True
        around = {path[:cut] for cut, character in enumerate(path) if character == "/"} & hidden["directories"]
        if not around or hidden["disk"].holds(path, spellings=True):
            return True
        return index.meets(path, around)

    found = {}
    for interaction in report["interactions"]:
        shared = set()
        added = [sentence for name in (interaction["left"], interaction["right"])
                 for state, sentence in (("midway", reasons.WORKTREE_MIDWAY), ("unread", reasons.WORKTREE_UNREAD),
                                         ("undone", reasons.HIDDEN_COMMITTED),
                                         ("displaced", reasons.HIDDEN_STAGED), ("gone", reasons.HIDDEN_INDEX_MARK))
                 if sources[name]["hidden"].get(state)]
        for mine, theirs in ((interaction["left"], interaction["right"]), (interaction["right"], interaction["left"])):
            for cause, sentence in _HIDDEN:
                others = (*_IN_THE_INDEX, *(_BELOW if cause in _BELOW else ()))
                if not sources[mine]["hidden"].get(cause):
                    continue
                met = [resource for path, resource in sources[theirs]["resources"].items() if meets(mine, cause, path)]
                shared.update(met)
                if met or any(meets(mine, cause, path) for other in others
                              for path in sources[theirs]["hidden"].get(other, ())):
                    added.append(sentence)
            if not added and interaction["classification"] == "independent-candidate" and sources[mine]["hidden"]:
                paths = sources[theirs]["resources"]
                there = beside(mine) & set(paths)
                if there:
                    shared.update(paths[path] for path in there)
                    added.append(reasons.HIDDEN_ON_DISK)
        if added:
            found[interaction["left"], interaction["right"]] = list(dict.fromkeys(added))
            interaction["sharedResources"] = sorted({*interaction["sharedResources"], *shared})
    return found


class _Reach:
    """Which sources reach each commit, from ``git rev-list --topo-order --parents``; the sink of that listing.

    The order puts a commit after everything made on it, so the set of sources that reach a
    commit is complete when its line is read, and only the parents still to come are kept.
    A source is one bit. ``sets`` holds each different set of sources that some commit has,
    ``tips`` the set of the tip of each source, and ``open`` the sources that reach a commit
    which shows no parent.
    """

    def __init__(self, bits: dict[str, int]) -> None:
        self.bits, self.waiting, self.rest = bits, dict(bits), b""
        self.sets: set[int] = set()
        self.tips: dict[str, int] = {}
        self.open = 0

    def __call__(self, chunk: bytes) -> None:
        lines = (self.rest + chunk).split(b"\n")
        self.rest = lines.pop()
        for line in lines:
            commit, *parents = line.decode("ascii").split(" ")
            _require(commit in self.waiting, "malformed Git commit listing")
            sources = self.waiting.pop(commit)
            self.sets.add(sources)
            if commit in self.bits:
                self.tips[commit] = sources
            if not parents:
                self.open |= sources
            for parent in parents:
                self.waiting[parent] = self.waiting.get(parent, 0) | sources


def _related(root: Path, base: str, tips: dict[str, tuple[str, bool]], env: dict[str, str] | None,
             budget: GitCommandBudget | None) -> dict[tuple[str, str], str]:
    """The reason of each pair of sources that commits past the base relate, or that they may relate.

    ``tips`` maps an operation to the commit of its source (the ``HEAD`` of a working tree) and to
    whether the source is that commit. The commits of a source's own are the ones its tip
    reaches and the base does not: one listing gives them for all the sources (``_Reach``). A
    pair has ``SOURCE_ANCESTRY`` when the tip of a commit source is among the other's own
    commits, or is the other's tip: the other source holds the whole of it. Any other pair
    with a commit in common has ``SHARED_HISTORY``. A source whose tip the base reaches has no
    commit of its own and is related to nothing.

    A history that does not show its real parents settles neither: with a grafts file or a
    replace ref every pair of sources whose tips are not the base has ``HISTORY_INCOMPLETE``,
    without a listing, which would show the rewritten parents. So has, in a shallow clone, a
    pair of which one source reaches a commit that shows no parent.
    """
    own = sorted({commit for commit, _ in tips.values()} - {base})
    names = sorted(name for name, (commit, _) in tips.items() if commit != base)
    if len(names) < 2:
        return {}
    if _history_rewritten(root, env, budget):
        return dict.fromkeys(combinations(names, 2), reasons.HISTORY_INCOMPLETE)
    reach = _Reach({commit: 1 << position for position, commit in enumerate(own)})
    _git_stream(root, "rev-list", "--topo-order", "--parents", *own, "--not", base, "--", env=env, budget=budget, sink=reach)
    cut = reach.open if reach.open and _history_cut(root, env, budget) else 0
    found = {}
    for left, right in combinations(names, 2):
        (mine, left_whole), (theirs, right_whole) = tips[left], tips[right]
        if mine not in reach.tips or theirs not in reach.tips:
            continue  # the base reaches one of them
        one, other = reach.bits[mine], reach.bits[theirs]
        if left_whole and reach.tips[mine] & other or right_whole and reach.tips[theirs] & one:
            found[left, right] = reasons.SOURCE_ANCESTRY
        elif any(sources & one and sources & other for sources in reach.sets):
            found[left, right] = reasons.SHARED_HISTORY
        elif cut & (one | other):
            found[left, right] = reasons.HISTORY_INCOMPLETE
    return found


def _below(paths: list[str], directories: set[str], budget: GitCommandBudget | None = None) -> bool:
    """Whether a path is inside one of the directories."""
    return bool(directories) and any(
        str(above) in directories for path in _checked(paths, budget) for above in PurePosixPath(path).parents)


def _base_between(root: Path, one: str, other: str, env: dict[str, str] | None,
                  budget: GitCommandBudget | None) -> tuple[str, list[bytes]] | None:
    """The earlier of two commits and what changes from it to the other, or ``None`` when they are not in line."""
    for older, newer in ((one, other), (other, one)):
        if _is_ancestor(root, older, newer, env, budget):
            return older, _listing(root, "diff", "--name-status", "-z", "--no-renames", older, newer, "--", env=env,
                                   budget=budget)
    return None


def _base_in_doubt(left: dict, right: dict, merged: bool, base_between, budget: GitCommandBudget | None = None) -> bool:
    """Whether what the base did since the first of two starts can hide a conflict of sources with no path in common.

    It is asked for a pair with no other reason, so neither source meets what the base changed up to its tip, adds to
    a directory that is gone there (``DIRECTORY_REMOVED``) or deletes a path. Files that are added or edited on
    disjoint paths then merge, in any order with the base, when one source starts at the tip or both at one commit.
    Otherwise the later source carries what the base changed between the two starts (``base_between``), and the base
    can have put it back or gone on from it. The pair is in doubt

    - when a path that changed there is one that the earlier source changes too. What is still changed at the tip was
      compared with that source already, so only what was put back is;
    - when the earlier source adds a file to a directory that the base removed after the later start: the directory
      can be one that was not there yet where the earlier source starts;
    - when a path was deleted there and the earlier source adds a file, which can go to a directory that was renamed.
      The merge of the pair shows that one, so it counts only without it;
    - when the two starts are not in line.
    """
    if not (left.get("baseMoved") and right.get("baseMoved")) or left["mergeBase"] == right["mergeBase"]:
        return False
    found = base_between(*sorted((left["mergeBase"], right["mergeBase"])))
    if found is None:
        return True
    older, changes = found
    earlier, later = (left, right) if left["mergeBase"] == older else (right, left)
    if _below(earlier["added"], later["gone"], budget) or not merged and earlier["added"] and b"D" in changes[::2]:
        return True
    put_back = set(changes[1::2]) - earlier["drift"]
    return bool(put_back) and _paths_overlap([_decode(item, "changed path") for item in put_back], earlier["paths"], budget)


def _amend(report: dict, histories: dict[str, dict], base: str, root: Path,
           env: dict[str, str], budget: GitCommandBudget | None, textual_merge: bool,
           hidden: dict[tuple[str, str], list[str]], related: dict[tuple[str, str], str]) -> list[dict]:
    """Run the textual merges and apply their results, the history reasons, the reasons of hidden
    paths (``_hidden_pairs``) and the shared history of two sources (``_related``) to the pairs.

    Returns the pair results for the provenance. An ``ordered`` pair keeps its class. A source
    that holds the whole of the other makes the pair ``ordered`` whatever its class was: the
    paths of both were read from the base, and the later source already holds what the earlier
    one did, so there is an order and nothing to run side by side or to isolate. A textual
    conflict makes any other pair ``conflicting``; a history reason, a hidden path or shared
    commits make an ``independent-candidate`` pair ``unknown``. A source behind a moved base
    whose merge with the base tip is not available has such a reason: only a completed, clean
    merge leaves it without one. Nothing here makes a pair ``independent-candidate``.
    """
    worktree = {"status": "unavailable", "reason": "worktree-source"}
    pairs: list[dict] = []
    if textual_merge or any(history["baseMoved"] for history in histories.values()):
        with TextualMerge(root, env=env,
                          cancel_event=budget.cancel_event if budget is not None else None) as merger:
            for _, history in sorted(histories.items()):
                if history["baseMoved"]:
                    result = merger.merge(history["commit"], base, history["mergeBase"]) if history["commit"] else dict(worktree)
                    history["baseTextualMerge"] = result
                    if result["status"] == "conflict":
                        history["reasons"].append(reasons.BASE_TEXTUAL_CONFLICT)
                    elif result["status"] != "clean":
                        history["reasons"].append(reasons.TEXTUAL_UNAVAILABLE)
            for interaction in report["interactions"] if textual_merge else ():
                mine, theirs = (histories.get(interaction[side], {}) for side in ("left", "right"))
                left, right = mine.get("commit"), theirs.get("commit")
                # Two sources with no commit of their own in common that leave the base at one commit have it as their base.
                start = mine.get("mergeBase") if mine.get("mergeBase") == theirs.get("mergeBase") and (
                    interaction["left"], interaction["right"]) not in related else None
                result = merger.merge(left, right, start) if left and right else dict(worktree)
                interaction["textualMerge"] = result
                pairs.append({"left": interaction["left"], "right": interaction["right"], **result})
        report["limits"].append(ATTRIBUTES_LIMIT)
    base_between = cache(lambda one, other: _base_between(root, one, other, env, budget))
    sentence = {"clean": reasons.TEXTUAL_CLEAN, "conflict": reasons.TEXTUAL_CONFLICT,
                "unavailable": reasons.TEXTUAL_UNAVAILABLE}
    for interaction in report["interactions"]:
        _check_budget(budget)
        pair = interaction["left"], interaction["right"]
        shared = [related[pair]] if pair in related else []
        added = shared + hidden.get(pair, []) + [
            reason for name in pair for reason in histories.get(name, {}).get("reasons", [])]
        merge = interaction.get("textualMerge")
        current = interaction["classification"]
        if current == "independent-candidate" and not added and _base_in_doubt(
                *(histories.get(name, {}) for name in pair), merge is not None and merge["status"] == "clean", base_between, budget):
            added.append(reasons.BASE_BETWEEN)
        changed = None
        if related.get(pair) == reasons.SOURCE_ANCESTRY and current != "ordered":
            changed = ("ordered", "serialize-or-isolate")
        elif merge is not None and merge["status"] == "conflict" and current in {
                "independent-candidate", "unknown"}:
            changed = ("conflicting", "serialize-or-isolate")
        elif added and current == "independent-candidate":
            changed = ("unknown", "serialize-unless-stronger-evidence")
        if merge is not None:
            added.append(sentence[merge["status"]])
        added = list(dict.fromkeys(added))
        if changed is not None:
            interaction["classification"], constraint = changed
            interaction["constraints"] = sorted(
                (set(interaction["constraints"]) - {"requires-execution-contract-before-parallelism",
                                                    "serialize-unless-stronger-evidence"}) | {constraint})
            interaction["evidence"]["assuranceClass"] = 0
            interaction.pop("completenessBasis", None)
            # What changed the class comes first; the path sentences it overrules follow. An ordered pair
            # does not keep "footprints are disjoint": it reads as leave to run the two side by side.
            interaction["reasons"] = added + [reason for reason in interaction["reasons"] if reason not in added
                                              and (changed[0] != "ordered" or reason != reasons.PATHS_DISJOINT)]
        else:
            interaction["reasons"].extend(
                reason for reason in added if reason not in interaction["reasons"])
    counts = report["summary"]["classifications"]
    for name in counts:
        counts[name] = sum(item["classification"] == name for item in report["interactions"])
    return pairs


@asked_once()
def analyze_git_with_provenance(value: object, *, env: dict[str, str] | None = None,
                                budget: GitCommandBudget | None = None,
                                allow_moved_base: bool = False,
                                textual_merge: bool = False,
                                ask_place: bool = True) -> tuple[dict, dict]:
    """Return a report plus its separate, structured Git observation artifact.

    ``allow_moved_base`` and ``textual_merge`` are analysis options (see the module text); replay
    and the runtime leave them off. ``ask_place`` is the one of ``_repo_root``.
    """
    own_environment = env is None
    excludes = user_excludes_file(budget) if own_environment else None
    env = analysis_environment() if own_environment else closed_environment(env)
    _require(isinstance(value, dict), "Git analysis request must be an object",
             pointer="", expected="an object")
    exact_keys(value, {"gitAnalysisRequestVersion", "repository", "baseRevision", "operations"},
               "invalid Git analysis request fields", "")
    _require(value["gitAnalysisRequestVersion"] == REQUEST_VERSION,
             "unsupported Git analysis request version", pointer="/gitAnalysisRequestVersion",
             expected="the constant " + REQUEST_VERSION)
    _require(isinstance(value["repository"], str) and value["repository"].strip(),
             "invalid repository", pointer="/repository", expected="a non-blank string")
    _require(isinstance(value["baseRevision"], str) and value["baseRevision"].strip(),
             "invalid Git revision", pointer="/baseRevision", expected="a non-blank string")
    operations = value["operations"]
    _require(isinstance(operations, list) and len(operations) >= 2,
             "at least two Git operations are required", pointer="/operations",
             expected="an array of at least two operations")
    for index, operation in enumerate(operations):
        _require(isinstance(operation, dict), "Git operations must be objects",
                 pointer=f"/operations/{index}", expected="an operation object")
    _require_git(env, budget)
    root = _repo_root(Path(value["repository"]), env, budget, ask_place=ask_place, pointer="/repository")
    base = _resolve(root, value["baseRevision"], env, budget, "/baseRevision")
    repo_id = _common_identity(root, base, env, budget)
    records, observations = [], []
    for index, operation in enumerate(operations):
        record, observation = _record(operation, repo_id, base, root, env, budget,
                                      f"/operations/{index}", moved=allow_moved_base,
                                      excludes=excludes, ask_place=ask_place)
        records.append(record)
        observations.append((operation["instanceId"], observation))
    histories = {identifier: observation.pop("history") for identifier, observation in observations
                 if "history" in observation}
    sources = {identifier: {name: observation.pop(name) for name in ("hidden", "resources")}
               for identifier, observation in observations}
    tips = {identifier: (observation["resolvedSource"].removeprefix("worktree:"),
                         not observation["resolvedSource"].startswith("worktree:"))
            for identifier, observation in observations}
    if textual_merge:
        for (identifier, observation), operation in zip(observations, operations):
            histories.setdefault(identifier, {
                "reasons": [], "baseMoved": False,
                "commit": observation["resolvedSource"] if operation["source"]["kind"] == "commit" else None,
            })
    report = analyze({
        "analysisInputVersion": "0.1.0-alpha",
        "source": {"kind": "git-worktree-adapter", "description": "Stable read-only Git snapshots"},
        "operations": records,
    }, observed=True, check=lambda: _check_budget(budget))
    report["limits"].append(
        "Git coverage is syntactic and excludes ignored files, hidden effects, and undeclared semantics."
    )
    if any(operation["source"]["kind"] == "worktree" for operation in operations):
        report["limits"].append(WORKTREE_LIMIT)
        report["limits"].append(UNOBSERVED_LIMIT)
        if own_environment:
            report["limits"].append(USER_CONFIGURATION_LIMIT)
    hidden = _hidden_pairs(report, sources, env, budget)
    related = _related(root, base, tips, env, budget)
    merges = []
    if histories or hidden or related:
        if allow_moved_base:
            report["limits"].append(MOVED_BASE_LIMIT)
        merges = _amend(report, histories, base, root, env, budget, textual_merge, hidden, related)
    report["analysisId"] = _digest({**report, "analysisId": None})
    provenance = {
        "gitAnalysisProvenanceVersion": REQUEST_VERSION,
        "reportInputDigest": report["inputDigest"],
        "repositoryId": f"sha256:{repo_id}",
        "baseCommit": base,
        "operations": [
            {
                "instanceId": identifier,
                "resolvedSource": observation["resolvedSource"],
                "snapshot": observation["snapshot"],
                "changes": [
                    {"status": status, "path": path}
                    for status, path in observation["changes"]
                ],
                "uncertainPaths": observation["uncertainPaths"],
                **{name: histories[identifier][name] for name in ("mergeBase", "baseTextualMerge")
                   if histories.get(identifier, {}).get(name) is not None},
            }
            for identifier, observation in sorted(observations, key=lambda item: item[0])
        ],
        **({"textualMerge": merges} if textual_merge else {}),
        "observationContract": "Resolved commits, read-only diff bytes, and non-ignored untracked content hashes.",
        "executionAuthorization": False,
    }
    return report, provenance


def analyze_git(value: object) -> dict:
    """Analyze stable Git snapshots and discard the separate provenance artifact."""
    return analyze_git_with_provenance(value)[0]
