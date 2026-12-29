# SPDX-License-Identifier: AGPL-3.0-only
"""The two checks of `plugin hook-check`: the end-of-turn report (H1) and the notice at integration (H2), SPEC-094.

A check answers with a reason code and the text of a closed template, or None for nothing to say. The text of H1 is
built, checked and thrown away: in this delivery the report is recorded and not sent. What could not be compared is
unknown and never counts as clean, and no answer says that two pieces of work do not affect each other.

Both ask the same question about a pair of commits: which files did each side change since the merge base of the pair.
H1 asks it first and merges only the pairs that share a file. `git` gets commit ids that `git` printed, never a name or a
word of the command.
"""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from itertools import combinations
from math import comb
import os
from pathlib import Path
import re
import threading

from . import plugin_notices as notices
from .git_process import GitCommandBudget, GitCommandFailure, GitInfrastructureFailure
from .plugin_hook_check import MAX_GIT_COMMANDS, Failure, Workspace, failure_code

MAX_CANDIDATES = 8
MAX_NAMED_PAIRS = 4
MERGES_AT_ONCE = 4  # each one writes files; with more, none of several large ones ends within the time
MAX_TEXT = 600

REPORT = ('Agent Braid notice (experimental, advisory). git merge-tree reports a textual conflict for {c} pair(s) of agent '
          'branches in this workspace, by tip commit: {pairs}{more}. {s} other pair(s) change the same files and merge '
          'cleanly; that does not show they are independent. {u} pair(s) could not be analysed. Nothing was blocked.')
NOTICE = ('Agent Braid notice (experimental, advisory). git merge-tree reports a textual conflict between the current HEAD '
          'and one local branch. Branch tip commit: {tip}.{replay} This notice arrived together with the result of the '
          'command and did not block it.')
REPLAY = ' The check compared branch tips; a replay of single commits can differ.'
_TIP = '[0-9a-f]{12}'
_FIELDS = {'c': r'\d+', 's': r'\d+', 'u': r'\d+', 'tip': _TIP, 'more': r'(?: and \d+ more)?',
           'pairs': f'{_TIP}/{_TIP}(?:, {_TIP}/{_TIP}){{0,{MAX_NAMED_PAIRS - 1}}}', 'replay': f'(?:{re.escape(REPLAY)})?'}

# The accepted commands, whole: `git merge` or `git rebase`, one operand, and options of this closed list before or after
# it. By the Git documentation none of them changes which commit is merged, into what, or the merged content: they set how
# the result is committed, its message and what is printed. `-m` belongs to `merge` only: for `rebase` it is `--merge`, and
# the text after it would be the operand. A quoted text has no character that a shell expands or that could end it.
_OPTIONS = {
    'merge': '--no-ff|--ff|--no-edit|--edit|--no-commit|--commit|--stat|-n|--no-stat|-q|--quiet|-v|--verbose|--signoff',
    'rebase': '--no-ff|--force-rebase|-f|--stat|-n|--no-stat|-q|--quiet|-v|--verbose|--signoff'}
_TEXT = r'[^$`\\!"\'\x00-\x1f\x7f-\x9f\u2028\u2029\ud800-\udfff]+'
_MESSAGE = re.compile(rf'(?:-m |--message[ =])(?:"{_TEXT}"|\'{_TEXT}\')')
_OPTIONS['merge'] += f'|{_MESSAGE.pattern}'
_COMMANDS = [re.compile(rf'git ({verb})(?: (?:{options}))* ([A-Za-z0-9._/][A-Za-z0-9._/-]*)(?: (?:{options}))*')
             for verb, options in _OPTIONS.items()]
_COMMIT_ID = re.compile(r'[0-9a-fA-F]{40}|[0-9a-fA-F]{64}')

# Why a merge was not made, when the reason is a failure of this run. Any other reason only means "unknown".
_LOST = {'timeout': 'timeout', 'output-limit': 'over-bound', 'scratch-limit': 'over-bound', 'command-limit': 'over-bound',
         'merge-limit': 'over-bound', 'file-too-large': 'over-bound', 'process-start-failure': 'git-unavailable'}


def _fill(template: str, **values) -> str:
    """The text of a template, only if it matches the expression of that template."""
    text = template.format(**values)
    parts = re.split(r'\{(\w+)\}', template)
    expression = ''.join(_FIELDS[part] if index % 2 else re.escape(part) for index, part in enumerate(parts))
    if len(text) > MAX_TEXT or not re.fullmatch(expression, text):
        raise Failure('internal')
    return text


class _Limit(threading.Event):
    """Set when the run was stopped or when the time for checks is over."""

    def __init__(self, workspace: Workspace):
        super().__init__()
        self.workspace = workspace

    def is_set(self) -> bool:
        return self.workspace.budget.cancel_event.is_set() or self.workspace.left() <= 0


def _directories(workspace: Workspace) -> tuple[Path, Path] | None:
    """The Git directory of the workspace and the common one.

    None for a shallow clone or a grafts file: `git` then shows a commit without parents that it has, or with others.
    """
    lines = workspace.git('rev-parse', '--path-format=absolute', '--git-dir', '--git-common-dir',
                          '--is-shallow-repository').split(b'\n')
    if len(lines) != 4 or lines[2] != b'false':
        return None
    own, common = (Path(os.fsdecode(line)) for line in lines[:2])
    return None if os.path.lexists(common / 'info' / 'grafts') else (own, common)


def _merge_base(workspace: Workspace, left: str, right: str) -> str | None:
    """The one merge base of two commits. None with several, with none and when `git` fails: then the pair is unknown."""
    try:
        bases = workspace.git('merge-base', '--all', left, right).decode('ascii').split()
    except GitCommandFailure:
        return None
    return bases[0] if len(bases) == 1 else None


def _changed(workspace: Workspace, base: str, side: str) -> tuple[set[bytes], set[bytes]] | None:
    """The files that `side` changed since `base`, and every directory above one of them. None when `git` fails.

    `diff-tree` compares object ids: it reads no file and ignores the settings of `git diff`, except the one that hides
    submodules.
    """
    try:
        names = workspace.git('diff-tree', '-r', '--ignore-submodules=none', '--name-only', '-z', base, side, '--')
    except GitCommandFailure:
        return None
    files = set(names.split(b'\0')) - {b''}
    above, level = set(), files
    while level:
        level = {name.rpartition(b'/')[0] for name in level} - {b''} - above
        above |= level
    return files, above


def _meet(mine: tuple[set[bytes], set[bytes]], theirs: tuple[set[bytes], set[bytes]]) -> bool:
    """Whether both changed one file, or one has a file where the other has a directory."""
    return not (mine[0].isdisjoint(theirs[0]) and mine[0].isdisjoint(theirs[1]) and mine[1].isdisjoint(theirs[0]))


def _share_a_file(workspace: Workspace, left: str, right: str) -> bool:
    """Whether H2 records a clean merge. When it is not known, or one side contains the other, there is nothing to record."""
    base = _merge_base(workspace, left, right)
    if base in (None, left, right):
        return False
    sides = [_changed(workspace, base, side) for side in (left, right)]
    return None not in sides and _meet(*sides)


def _compare(workspace: Workspace, pairs: list[tuple[str, str]]) -> tuple[dict[tuple[str, str], str], str | None]:
    """Pair -> `conflict`, `clean` (it shares a file and merges) or `apart` (no file in common, or one contains the other).

    A pair that is missing from the answer is unknown, whatever the cause. The second value is the failure of this run
    that made one unknown, if there was one. Every step runs in the pool, which has one thread more than one slow branch
    can hold: one for its files and one for each pair that waits for them.
    Merges have a smaller limit, so a branch whose merges are slow can still hold those of the others.
    """
    timed = replace(workspace, budget=GitCommandBudget(temp_root=workspace.budget.temp_root, max_commands=MAX_GIT_COMMANDS,
                                                       cancel_event=_Limit(workspace)))
    lost, found, turn = [], {}, threading.Semaphore(MERGES_AT_ONCE)

    def attempt(step, *args):
        try:
            return step(*args)
        except GitInfrastructureFailure as exc:
            lost.append(failure_code(exc))
            return None

    def judge(pair, base, sides):
        if base in pair:
            return 'apart'
        changed = [side.result() for side in sides]
        if None in changed:
            return None
        if not _meet(*changed):
            return 'apart'
        with turn:
            merge = merger.merge(*pair, base)
        if merge.get('reason') in _LOST:
            lost.append(_LOST[merge['reason']])
        return merge['status'] if merge['status'] in ('conflict', 'clean') else None

    with ThreadPoolExecutor(MAX_CANDIDATES + 1) as pool:
        bases = dict(zip(pairs, pool.map(lambda pair: attempt(_merge_base, timed, *pair), pairs)))
        # All of these are in the queue before the first pair that waits for one, so no pair can wait for ever.
        files = {(base, side): pool.submit(attempt, _changed, timed, base, side) for pair, base in bases.items()
                 if base is not None and base not in pair for side in pair}
        with workspace.textual_merge() as merger:
            asked = {pair: pool.submit(attempt, judge, pair, base, [files.get((base, side)) for side in pair])
                     for pair, base in bases.items() if base is not None}
            for pair, answer in asked.items():
                if answer.result() is not None:
                    found[pair] = answer.result()
    return found, next(iter(lost), None)


def stop_report(workspace: Workspace) -> tuple[str, str | None] | None:
    """H1: compare the branches that other worktrees of this repository have checked out and HEAD does not have.

    The branches come from the repository; nothing in those worktrees is read. Two branches at one commit are one.
    """
    if not workspace.fields['idle']:
        return None
    workspace.confirm()
    head = workspace.head()
    if head is None:
        return None
    listed = workspace.git('for-each-ref', '--sort=-committerdate', f'--no-merged={head}',
                           '--format=%(if)%(worktreepath)%(then)%(objectname)%(end)', 'refs/heads/')
    tips = list(dict.fromkeys(listed.decode('ascii').split()))
    if len(tips) < 2 or _directories(workspace) is None or workspace.git('for-each-ref', '--count=1', 'refs/replace/'):
        return None
    pairs = list(combinations(tips[:MAX_CANDIDATES], 2))
    found, lost = _compare(workspace, pairs)
    conflicts = [pair for pair in pairs if found.get(pair) == 'conflict']
    shared = list(found.values()).count('clean')
    if conflicts:
        named = ', '.join(f'{left[:12]}/{right[:12]}' for left, right in conflicts[:MAX_NAMED_PAIRS])
        rest = len(conflicts) - MAX_NAMED_PAIRS
        text = _fill(REPORT, c=len(conflicts), pairs=named, more=f' and {rest} more' if rest > 0 else '', s=shared,
                     u=comb(len(tips), 2) - len(found))
        return (notices.CONFLICT_AND_SHARED if shared else notices.CONFLICT), text
    if shared:
        return notices.SHARED, None
    if lost:
        raise Failure(lost)
    return None


def accepted_form(command: str) -> tuple[str, str] | None:
    """`merge` or `rebase` and the operand, when the whole command is one of the accepted forms."""
    match = next(filter(None, (form.fullmatch(command.strip(' \t')) for form in _COMMANDS)), None)
    return match.groups() if match and len(_MESSAGE.findall(command)) < 2 else None


def _branch_tip(workspace: Workspace, operand: str) -> str | None:
    """The commit of the local branch `operand`, or None when Git could read that word as something else.

    Git tries a ref of that name outside `refs/`, `refs/<name>` and a tag before a branch. A disk can ignore the case of
    those names. With a replace ref in the repository Git shows other commits than the ones compared here.
    """
    if operand.upper() == 'HEAD' or operand.upper().endswith('_HEAD') or _COMMIT_ID.fullmatch(operand):
        return None
    workspace.confirm()
    branch = f'refs/heads/{operand}'.encode()
    before = {f'{place}{operand}'.lower().encode() for place in ('refs/', 'refs/tags/')}
    tip = None
    for line in workspace.git('for-each-ref', '--format=%(objectname) %(refname)').split(b'\n'):
        commit, _, name = line.partition(b' ')
        if name.lower() in before or name.startswith(b'refs/replace/'):
            return None
        if name == branch:
            tip = commit.decode('ascii')
    directories = _directories(workspace) if tip else None
    # A ref outside `refs/` is a file here, or an entry of a reftable, which `for-each-ref` does not list.
    if directories is None or any(os.path.lexists(place / name) for place in directories for name in (operand, 'reftable')):
        return None
    return tip


def integration_notice(workspace: Workspace) -> tuple[str, str | None] | None:
    """H2: compare HEAD with the local branch that an accepted `git merge` or `git rebase` names."""
    form = accepted_form(workspace.fields['command'])
    if form is None:
        return None
    command, operand = form
    tip = _branch_tip(workspace, operand)
    head = workspace.head() if tip else None
    if head is None or head == tip:
        return None
    with workspace.textual_merge() as merger:
        merge = merger.merge(head, tip)
    if merge['status'] == 'conflict':
        return notices.CONFLICT, _fill(NOTICE, tip=tip[:12], replay=REPLAY if command == 'rebase' else '')
    if merge['status'] == 'clean':
        return (notices.SHARED, None) if _share_a_file(workspace, head, tip) else None
    if merge['reason'] in _LOST:
        raise Failure(_LOST[merge['reason']])
    return None
