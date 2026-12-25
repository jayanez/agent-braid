# SPDX-License-Identifier: AGPL-3.0-only
"""`plugin hook-check`: one Claude Code hook input in, one JSON line out (SPEC-094, piece 1).

It is the only command that the notices companion starts. It decides nothing: the answer is `{}` or one closed
template as `additionalContext`. It fails open: whatever goes wrong, the answer is `{}`, the exit status is 0 and the
record gets one failure line. It answers only for a registered workspace that contains the `cwd` of the input, and it
tests that before it starts `git` or opens anything there.

What a handler computes is in `CHECKS`: the end-of-turn report (H1), which is recorded and not sent, and the notice at
integration (H2), both in `plugin_notice_checks`. H3 to H6 are the inbox handlers of T010 and do nothing yet.

One process runs one check: it changes its working directory and its temporary directory and does not restore them.
"""
from __future__ import annotations

from contextlib import suppress
from dataclasses import dataclass
import json
import os
from pathlib import Path
import re
import shutil
import signal
import stat
import sys
import tempfile
import threading
import time

from . import plugin_notices as notices
from . import plugin_registry as registry
from .git_analysis_env import analysis_environment
from .git_process import (GitCommandBudget, GitCommandFailure, GitCommandLimitExceeded, GitExecutionCancelled,
                          GitExecutionTimeout, GitOutputLimitExceeded, GitProcessStartFailure, GitScratchLimitExceeded, run_git)
from .git_textual_merge import TextualMerge

MAX_INPUT = 1024 * 1024
DEADLINE = 2.0  # seconds, for H1 and H2
RESERVE = 0.4  # before the deadline, for a check that stops its own work and still says what it found
GRACE = 0.5  # after the deadline or a signal, for `git` to stop and the temporary directory to go
# So a run takes at most DEADLINE + GRACE, and the start of the interpreter before it.
MAX_GIT_COMMANDS = 256
SILENT = '{}'
_NOTICE = re.compile(r'[A-Za-z0-9 .,;:()/-]{1,600}')  # what the wrapper of the companion accepts


class Failure(Exception):
    """A step failed; the argument is one of the closed codes of `plugin_notices.ERRORS`."""


# Failures of a check that have a code of their own. Everything else is `internal`.
_CODES = ((GitProcessStartFailure, 'git-unavailable'), (GitCommandFailure, 'git-unavailable'),
          (GitExecutionTimeout, 'timeout'), (GitExecutionCancelled, 'timeout'),
          (GitOutputLimitExceeded, 'over-bound'), (GitCommandLimitExceeded, 'over-bound'),
          (GitScratchLimitExceeded, 'over-bound'))


def failure_code(exc: Exception) -> str:
    return next((code for kind, code in _CODES if isinstance(exc, kind)), 'internal')


@dataclass(frozen=True)
class Workspace:
    """What a check may use: the closed fields of the input, and `git` in the registered root."""
    root: Path  # the string of the registry, never the `cwd` of the input
    fields: dict
    env: dict
    budget: GitCommandBudget
    until: float  # `time.monotonic()` at which a check stops its own work

    def left(self) -> float:
        return max(0.0, self.until - time.monotonic())

    def git(self, *args: str) -> bytes:
        return run_git(self.root, args, env=self.env, budget=self.budget).stdout

    def head(self) -> str | None:
        """The commit of HEAD, or None before the first commit."""
        found = run_git(self.root, ('rev-parse', '--verify', '--quiet', 'HEAD^{commit}'), env=self.env, budget=self.budget,
                        allow_failure=True)
        if found.returncode not in (0, 1):
            raise Failure('git-unavailable')
        return found.stdout.decode('ascii').strip() or None

    def textual_merge(self) -> TextualMerge:
        """Merges two commits in the temporary directory of this run; the repository gets no object."""
        return TextualMerge(self.root, env=self.env, cancel_event=self.budget.cancel_event, wall_seconds=self.left())


def _stop_report(workspace: Workspace):
    from .plugin_notice_checks import stop_report  # here, so that a run that ends before the check does not load it
    return stop_report(workspace)


def _integration_notice(workspace: Workspace):
    from .plugin_notice_checks import integration_notice
    return integration_notice(workspace)


# Handler -> check. A check returns None for nothing to say, or a reason code of the record and the notice (or None).
CHECKS: dict = {'H1': _stop_report, 'H2': _integration_notice}


def _need(condition) -> None:
    if not condition:
        raise Failure('malformed-input')


def _fields(handler: str, raw: bytes) -> dict:
    """The fields of the handler and no other. Session, transcript, message, prompt and tool answers are not read."""
    if len(raw) > MAX_INPUT:
        raise Failure('over-bound')
    try:
        value = json.loads(raw.decode('utf-8'))
    except (ValueError, RecursionError):
        raise Failure('malformed-input') from None  # the cause would quote the input
    _need(isinstance(value, dict) and value.get('hook_event_name') == {'H1': 'Stop', 'H2': 'PreToolUse'}[handler])
    _need(isinstance(value.get('cwd'), str))
    if handler == 'H1':
        tasks = value.get('background_tasks')
        return {'cwd': value['cwd'], 'continuation': value.get('stop_hook_active', False) is not False,
                'subagent': 'agent_id' in value, 'idle': isinstance(tasks, list) and not tasks}
    call = value.get('tool_input')
    _need(value.get('tool_name') == 'Bash' and isinstance(call, dict) and isinstance(call.get('command'), str))
    return {'cwd': value['cwd'], 'command': call['command']}


def _roots(home: Path) -> tuple[set[str], set[str]]:
    """The workspace and worktree roots that are usable now, and every registered one, read from disk."""
    try:
        return registry.registered_roots(home)
    except (registry.RegistryError, OSError):
        raise Failure('registry-unreadable') from None


def _registered_root(roots: set[str], cwd: str) -> str | None:
    """The registered root whose checkout holds `cwd`, from `lstat` only.

    Being below a registered root is not enough: a worktree, a clone or a submodule there has its own HEAD. The first
    directory with a `.git` entry, going up, must itself be registered.
    """
    try:
        if not os.path.isabs(cwd) or os.path.realpath(cwd) != cwd:
            return None
        path = Path(cwd)
        if not any(path.is_relative_to(root) for root in roots) or not stat.S_ISDIR(path.lstat().st_mode):
            return None
        for directory in (path, *path.parents):
            with suppress(FileNotFoundError):
                (directory / '.git').lstat()
                return str(directory) if str(directory) in roots else None
    except (OSError, ValueError):
        pass  # not readable, or not a path at all
    return None


class _Run:
    """One check with its deadline, its temporary directory and its single record line."""

    def __init__(self, handler: str):
        self.handler = handler
        self.home: Path | None = None
        self.mode = 'off'
        self.temporary: Path | None = None
        self.stopped = threading.Event()
        self.until = time.monotonic() + DEADLINE - RESERVE

    def watch(self) -> None:
        for name in ('SIGALRM', 'SIGTERM', 'SIGINT', 'SIGHUP'):
            signal.signal(getattr(signal, name), self._stop)
        signal.setitimer(signal.ITIMER_REAL, DEADLINE)

    def _stop(self, number, _frame) -> None:
        """First stop `git`, which polls the event. If the run has not ended after the grace time, end it here.

        Only the timer ends it: a repeated `TERM` would leave `git` running.
        """
        if self.stopped.is_set():
            if number != signal.SIGALRM:
                return
            self._discard()
            self._record('guard-error:timeout')
            _print(SILENT)
            os._exit(0)
        self.stopped.set()
        signal.setitimer(signal.ITIMER_REAL, GRACE)

    def _settle(self) -> None:
        """From here on nothing interrupts: one line and one answer. The wrapper still bounds the process."""
        signal.setitimer(signal.ITIMER_REAL, 0)
        for name in ('SIGALRM', 'SIGTERM', 'SIGINT', 'SIGHUP'):
            signal.signal(getattr(signal, name), signal.SIG_IGN)

    def _discard(self) -> None:
        if self.temporary is not None:
            shutil.rmtree(self.temporary, ignore_errors=True)

    def _record(self, code: str, notified: bool = False) -> bool:
        try:
            notices.append(self.home, self.handler, self.mode, code, notified=notified)
        except Exception:
            return False
        return True

    def _check(self):
        fields = _fields(self.handler, sys.stdin.buffer.read(MAX_INPUT + 1))
        if self.handler == 'H1' and (fields['continuation'] or fields['subagent']):
            return None
        usable, registered = _roots(self.home)
        with suppress(OSError):  # only here: before this, it is not known what is inside a workspace
            notices.sweep(registered)
        root = _registered_root(usable, fields['cwd'])
        check = CHECKS.get(self.handler)
        if root is None or check is None:
            return None
        # `git` inherits both directories, and so does every temporary directory that the Git modules make.
        self.temporary = notices.new_temporary(registered)
        tempfile.tempdir = os.environ['TMPDIR'] = str(self.temporary)
        os.chdir(root)
        budget = GitCommandBudget(temp_root=self.temporary, wall_seconds=DEADLINE, max_commands=MAX_GIT_COMMANDS,
                                  cancel_event=self.stopped)
        return check(Workspace(Path(root), fields, analysis_environment(), budget, self.until))

    def answer(self, home: Path | None) -> str:
        """The one line to print. It does not raise."""
        result = None
        try:
            self.home = registry.home_path(home)
            self.mode = notices.setting(self.home, notices.MODE)[0]
            if self.mode == 'off' or self.handler not in ('H1', 'H2'):
                return SILENT
            result = self._check()
            if result is not None and result[1] is not None and not _NOTICE.fullmatch(result[1]):
                raise Failure('internal')
        except Failure as exc:
            result = f'guard-error:{exc}', None
        except Exception as exc:
            result = f'guard-error:{failure_code(exc)}', None
        self._discard()
        if self.stopped.is_set():
            result = 'guard-error:timeout', None
        self._settle()
        if result is None:
            return SILENT
        code, text = result
        notified = (self.handler == 'H2' and self.mode == 'warn' and text is not None
                    and code in (notices.CONFLICT, notices.CONFLICT_AND_SHARED))
        # A notice that could not be recorded is not sent.
        if not self._record(code, notified) or not notified:
            return SILENT
        return json.dumps({'hookSpecificOutput': {'hookEventName': 'PreToolUse', 'additionalContext': text}},
                          separators=(',', ':'))


def _print(line: str) -> None:
    with suppress(OSError):  # nobody reads it any more
        os.write(1, line.encode() + b'\n')


def refuse(_message: str):
    """`error` of the argument parser: a wrong or missing handler is silent too, without a line, which names its handler."""
    _print(SILENT)
    raise SystemExit(0)


def main(handler: str, home: Path | None = None) -> int:
    run = _Run(handler)
    run.watch()
    _print(run.answer(home))
    return 0
