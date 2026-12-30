# SPDX-License-Identifier: AGPL-3.0-only
"""`plugin hook-check`: one Claude Code hook input in, one JSON line out (SPEC-094, piece 1).

It is the only command that the notices companion starts. It decides nothing: the answer is `{}` or one closed
template as `additionalContext`. It fails open: whatever goes wrong, the answer is `{}`, the exit status is 0 and the
record gets one failure line. It answers only for a registered workspace that contains the `cwd` of the input, and it
tests that before it starts `git` or opens anything there.

What a handler computes is in `CHECKS`: the end-of-turn report (H1), which is recorded and not sent, and the notice at
integration (H2), both in `plugin_notice_checks`. H3 to H6 (T010) have no check: `_InboxRun` reduces the input to the
closed envelope of the SPEC-061 inbox amendment and hands it to `view_forward`, the only code here that opens a socket.
The input of H4 has a question, so that run writes no core file.

One process runs one check: it changes its working directory and its temporary directory and does not restore them.
"""
from __future__ import annotations

from contextlib import suppress
from dataclasses import dataclass
from functools import partial
import json
import os
from pathlib import Path
import re
import resource
import shutil
import signal
import stat
import sys
import tempfile
import threading
import time

from . import git_place
from . import plugin_notices as notices
from . import plugin_registry as registry
from .git_analysis_env import analysis_command, analysis_environment, asked_once, git_refusal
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


def _output_or_none(found) -> bytes:
    """What `git` printed when it may also answer that there is none, which is status 1 without a message.

    With a message status 1 is a failure too, such as the one of the macOS `git` without its developer tools.
    """
    if found.returncode not in (0, 1) or found.returncode and found.stderr:
        raise Failure('git-unavailable')
    return found.stdout


def _confirm(root: Path, shared: Path, env: dict, budget: GitCommandBudget) -> None:
    """The first commands of every check: a Git that would start the hooks of the root is as good as none."""
    if git_refusal(env, budget) is not None:
        raise Failure('git-unavailable')
    found = run_git(root, analysis_command(git_place.QUESTION), env=env, budget=budget, allow_failure=True)
    git_place.confirm(root, shared, _output_or_none(found))


@dataclass(frozen=True)
class Workspace:
    """What a check may use: the closed fields of the input, and `git` in the registered root."""
    root: Path  # the string of the registry, never the `cwd` of the input
    fields: dict
    env: dict
    budget: GitCommandBudget
    until: float  # `time.monotonic()` at which a check stops its own work
    shared: Path  # the Git directory that the files of the root name (`git_place.place`)

    def left(self) -> float:
        return max(0.0, self.until - time.monotonic())

    def git(self, *args: str) -> bytes:
        return run_git(self.root, analysis_command(args), env=self.env, budget=self.budget).stdout

    def confirm(self) -> None:
        """The first command of every check: `git_place.Elsewhere` when `git` reads another repository in the root."""
        _confirm(self.root, self.shared, self.env, self.budget)

    def head(self) -> str | None:
        """The commit of HEAD, or None before the first commit."""
        found = run_git(self.root, analysis_command(('rev-parse', '--verify', '--quiet', 'HEAD^{commit}')), env=self.env,
                        budget=self.budget, allow_failure=True)
        return _output_or_none(found).decode('ascii').strip() or None

    def textual_merge(self) -> TextualMerge:
        """Merges two commits in the temporary directory of this run; the repository gets no object."""
        return TextualMerge(self.root, env=self.env, cancel_event=self.budget.cancel_event, wall_seconds=self.left())


def _stop_report(workspace: Workspace):
    from .plugin_notice_checks import stop_report  # here, so that a run that ends before the check does not load it
    return stop_report(workspace)


def _integration_notice(workspace: Workspace):
    from .plugin_notice_checks import integration_notice
    return integration_notice(workspace)


# With one of these the command of the model is about other commits, refs or files than the ones of the registered root:
# Git obeys them, and `analysis_environment` drops them.
_ELSEWHERE = ('GIT_DIR', 'GIT_WORK_TREE', 'GIT_COMMON_DIR', 'GIT_INDEX_FILE', 'GIT_NAMESPACE', 'GIT_OBJECT_DIRECTORY',
              'GIT_ALTERNATE_OBJECT_DIRECTORIES', 'GIT_REPLACE_REF_BASE', 'GIT_GRAFT_FILE', 'GIT_SHALLOW_FILE',
              'GIT_REFERENCE_BACKEND')

# Handler -> check. A check returns None for nothing to say, or a reason code of the record and the notice (or None).
CHECKS: dict = {'H1': _stop_report, 'H2': _integration_notice}


def _need(condition) -> None:
    if not condition:
        raise Failure('malformed-input')


def _input() -> bytes:
    """What the host sends, which can hold a command, a question or a message: from here on a crash writes no file with it."""
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    return sys.stdin.buffer.read(MAX_INPUT + 1)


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


def _roots(home: Path) -> tuple[dict[str, frozenset[str]], set[str]]:
    """The workspace and worktree roots that are usable now, each with the roots of its workspace, and every registered
    one, read from disk."""
    try:
        return registry.registered_roots(home)
    except (registry.RegistryError, OSError):
        raise Failure('registry-unreadable') from None


def _own_data(root: str, together: frozenset[str]) -> tuple[str, Path] | None:
    """The kind of `root` and its Git directory, if its files show that it is inside a root of the same workspace.

    That is a `.git` directory of `root` itself, or a linked worktree of a main checkout of that workspace, as the two
    links that Git wrote prove it (`git_place`). A `.git` file that names any other Git directory would make `git`
    read the refs and objects of a repository that nobody registered; so does a linked worktree that is registered
    without its main checkout, a submodule and a separate Git directory. All of them are silent. Before a check uses
    what `git` says there, `git` confirms that it reads this directory (`_confirm`).
    """
    def inside(shared: Path) -> bool:
        return shared.name == '.git' and str(shared.parent) in together

    try:
        # The path in the file first: of a repository outside the workspace nothing is opened and no directory is listed.
        if not os.path.isdir(os.path.join(root, '.git')) and not inside(git_place.shared_by_name(Path(root))):
            return None
        kind, where = git_place.place(Path(root))
        if kind != 'own':
            if not inside(where):
                return None
            git_place.own_refs(where)
        return kind, where
    except (git_place.Elsewhere, OSError):
        return None


def _registered_root(roots: dict[str, frozenset[str]], cwd: str) -> tuple[str, git_place.Held] | None:
    """The registered root whose checkout holds `cwd`, and the place of its Git data, from the files of a checkout only.

    Being below a registered root is not enough: a worktree, a clone or a submodule there has its own HEAD. The first
    directory with a `.git` entry, going up, must itself be registered, and its Git data must be its own (`_own_data`).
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
                found = str(directory)
                held = git_place.Held(directory, partial(_own_data, found, roots[found])) if found in roots else None
                return (found, held) if held and held.found else None
    except (OSError, ValueError):  # `git_place.Elsewhere` is one too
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
        fields = _fields(self.handler, _input())
        if self.handler == 'H1' and (fields['continuation'] or fields['subagent']):
            return None
        if self.handler == 'H2' and any(name in os.environ for name in _ELSEWHERE):
            return None
        usable, registered = _roots(self.home)
        with suppress(OSError):  # only here: before this, it is not known what is inside a workspace
            notices.sweep(registered)
        found = _registered_root(usable, fields['cwd'])
        check = CHECKS.get(self.handler)
        if found is None or check is None:
            return None
        root, held = found
        # `git` inherits both directories, and so does every temporary directory that the Git modules make.
        self.temporary = notices.new_temporary(registered)
        tempfile.tempdir = os.environ['TMPDIR'] = str(self.temporary)
        os.chdir(root)
        budget = GitCommandBudget(temp_root=self.temporary, wall_seconds=DEADLINE, max_commands=MAX_GIT_COMMANDS,
                                  cancel_event=self.stopped)
        with suppress(git_place.Elsewhere):  # silent, as a root whose files already show it
            held.renew()  # the temporary directory can be the one that holds the checkout, and it has a new entry now
            result = check(Workspace(Path(root), fields, analysis_environment(), budget, self.until, held.found[1]))
            held.check()  # before anything of the result is recorded or sent
            return result
        return None

    def answer(self, home: Path | None) -> str:
        """The one line to print. It does not raise."""
        result = None
        try:
            self.home = registry.home_path(home)
            self.mode = notices.setting(self.home, notices.MODE)[0]
            if self.mode == 'off':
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


MAX_TEXT = 2000  # characters, as `view_inbox.MAX_TEXT_LENGTH`; that module is loaded only to send
INBOX_DEADLINE = 1.5  # seconds, for H3 to H6
INBOX_GRACE = 0.2  # after it, instead of GRACE: with the start of Python, the process ends within 2 s
# Handler -> its event, and the envelope fields it adds with their names in the hook input, as the host probe fixed them
# (O4.5). The text of a question is not among them: it is added only with the user's switch on (`_question_text`).
ENVELOPES = {
    'H3': ('Stop', {}),
    'H4': ('PreToolUse', {'toolName': 'tool_name', 'toolUseId': 'tool_use_id', 'agentId': 'agent_id'}),
    'H5': ('PermissionRequest', {'toolName': 'tool_name'}),
    'H6': ('Notification', {'notificationType': 'notification_type'}),
}
# What a code of `view_forward.CODES` is in the record. The inbox amendment stops without a viewer and with several of
# them, so neither is a failure. The codes that are not named here have no code of their own in the record: `internal`.
_NO_FAILURE = ('sent', 'no-viewer', 'several-viewers')
_FAILURES = {'timeout': 'timeout', 'invalid': 'malformed-input'}


def _question_text(call) -> str | None:
    """The question strings of an `AskUserQuestion` call and nothing else of it, or None: without them the row still matters."""
    questions = call.get('questions') if isinstance(call, dict) else None
    asked = [item['question'] for item in questions if isinstance(item, dict) and isinstance(item.get('question'), str)
             ] if isinstance(questions, list) else []
    return '\n'.join(asked)[:MAX_TEXT] or None


def _envelope(handler: str, raw: bytes, with_text: bool) -> tuple[str, dict]:
    """The `cwd` of the input and the envelope without its branch. The sender checks the values, by the viewer's rules."""
    if len(raw) > MAX_INPUT:
        raise Failure('over-bound')
    try:
        value = json.loads(raw.decode('utf-8'))
    except (ValueError, RecursionError):
        raise Failure('malformed-input') from None  # the cause would quote the input
    event, names = ENVELOPES[handler]
    _need(isinstance(value, dict) and value.get('hook_event_name') == event and isinstance(value.get('cwd'), str))
    fields = {field: value[name] for field, name in {'sessionId': 'session_id', **names}.items()
              if value.get(name) is not None}
    if with_text and handler == 'H4' and (text := _question_text(value.get('tool_input'))) is not None:
        fields['text'] = text
    return value['cwd'], {'v': 1, 'handler': handler, 'event': event, **fields}


class _InboxRun(_Run):
    """H3 to H6: the same frame with its own time limit and switch, and nothing to say to the model."""

    def __init__(self, handler: str):
        super().__init__(handler)
        self.until = time.monotonic() + INBOX_DEADLINE

    def watch(self) -> None:
        super().watch()
        signal.setitimer(signal.ITIMER_REAL, INBOX_DEADLINE)

    def _stop(self, number, frame) -> None:
        first = not self.stopped.is_set()
        super()._stop(number, frame)
        if first:
            signal.setitimer(signal.ITIMER_REAL, INBOX_GRACE)

    def _check(self) -> None:
        if notices.setting(self.home, notices.INBOX)[0] != 'on':
            return
        cwd, envelope = _envelope(self.handler, _input(), notices.setting(self.home, notices.INBOX_TEXT)[0] == 'on')
        usable, registered = _roots(self.home)
        with suppress(OSError):
            notices.sweep(registered)
        found = _registered_root(usable, cwd)
        if found is None:
            return
        root, held = found
        os.chdir(root)
        try:
            envelope['branch'] = self._branch(root, held.found[1])
            held.check()  # before it is sent
        except git_place.Elsewhere:
            return
        from .view_forward import forward  # here, so that only an event that is sent pays for the viewer modules
        code = forward(envelope, self.until)
        if code not in _NO_FAILURE:
            raise Failure(_FAILURES.get(code, 'internal'))

    def _branch(self, root: str, shared: Path) -> str | None:
        """The branch of HEAD, also before its first commit; None when detached, or for a name that the inbox cannot show."""
        budget = GitCommandBudget(temp_root=Path(os.devnull), wall_seconds=INBOX_DEADLINE, max_commands=3,
                                  cancel_event=self.stopped)  # these commands write nothing, so there is no directory
        env = analysis_environment()
        _confirm(Path(root), shared, env, budget)
        found = run_git(Path(root), analysis_command(('symbolic-ref', '--quiet', 'HEAD')), env=env, budget=budget,
                        allow_failure=True)
        name = _output_or_none(found).removesuffix(b'\n')
        if not name.startswith(b'refs/heads/'):
            return None
        from .view_hooks import _text  # the free-text rule of the viewer
        return _text(name.removeprefix(b'refs/heads/').decode('utf-8', 'surrogateescape'))


def _print(line: str) -> None:
    with suppress(OSError):  # nobody reads it any more
        os.write(1, line.encode() + b'\n')


def refuse(_message: str):
    """`error` of the argument parser: a wrong or missing handler is silent too, without a line, which names its handler."""
    _print(SILENT)
    raise SystemExit(0)


@asked_once()
def main(handler: str, home: Path | None = None) -> int:
    run = (_InboxRun if handler in ENVELOPES else _Run)(handler)
    run.watch()
    _print(run.answer(home))
    return 0
