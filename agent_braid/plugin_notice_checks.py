# SPDX-License-Identifier: AGPL-3.0-only
"""The two checks of `plugin hook-check`: the end-of-turn report (H1) and the notice at integration (H2), SPEC-094.

A check answers with a reason code and the text of a closed template, or None for nothing to say. The text of H1 is
built, checked and thrown away: in this delivery the report is recorded and not sent. What could not be compared is
unknown and never counts as clean, and no answer says that two pieces of work do not affect each other.

Merges come first and one by one, so a conflict is known even when the comparison of changed files does not fit in the
time that is left. `git` gets commit ids that `git` printed, never a name or a word of the command. The analysis of H1
also passes the names of changed files to `git`, as `git_adapter` does for every caller.
"""
from __future__ import annotations

from itertools import combinations
from math import comb
import re
import threading
import time

from . import plugin_notices as notices
from .git_process import GitCommandBudget, GitInfrastructureFailure
from .plugin_hook_check import MAX_GIT_COMMANDS, Failure, Workspace, failure_code

MAX_CANDIDATES = 8
MAX_NAMED_PAIRS = 4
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

# The two accepted forms, whole. An option, a second operand, a quote or another command would need Git's own reading.
_COMMAND = re.compile(r'git (merge|rebase) ([A-Za-z0-9._/][A-Za-z0-9._/-]*)')
_COMMIT_ID = re.compile(r'[0-9a-fA-F]{40}|[0-9a-fA-F]{64}')

# Why a merge was not made, when the reason is a failure of this run. Any other reason only means "unknown".
_LOST = {'timeout': 'timeout', 'output-limit': 'over-bound', 'scratch-limit': 'over-bound', 'command-limit': 'over-bound',
         'merge-limit': 'over-bound', 'process-start-failure': 'git-unavailable'}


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


def _changed_files(workspace: Workspace, head: str, tips: list[str]) -> tuple[dict[str, set[str]], str | None]:
    """Tip -> the files that it changed since its merge base with HEAD, from the `kind: git` analysis.

    A tip that is missing from the answer is unknown; the second value is the failure that caused it, if one did.
    One analysis of eight branches takes longer than the whole budget, so they run two by two at the same time.
    """
    from concurrent.futures import ThreadPoolExecutor

    from .analysis import InvalidAnalysis
    from .git_adapter import REQUEST_VERSION, analyze_git_with_provenance

    budget = GitCommandBudget(temp_root=workspace.budget.temp_root, max_commands=MAX_GIT_COMMANDS,
                              cancel_event=_Limit(workspace))

    def analyse(group: list[str]) -> dict[str, set[str]]:
        request = {'gitAnalysisRequestVersion': REQUEST_VERSION, 'repository': str(workspace.root), 'baseRevision': head,
                   'operations': [{'instanceId': tip, 'attemptId': tip, 'source': {'kind': 'commit', 'revision': tip},
                                   'dependencies': [], 'uncertainPaths': []} for tip in group]}
        try:
            # With an environment of its own the analysis does not ask for the user's Git configuration.
            _, seen = analyze_git_with_provenance(request, env=workspace.env, budget=budget, allow_moved_base=True)
        except InvalidAnalysis:
            return {}
        return {row['instanceId']: {change['path'] for change in row['changes']}
                for row in seen['operations'] if 'mergeBase' in row}

    groups = [tips[index:index + 2] for index in range(0, len(tips), 2)]
    if len(groups[-1]) == 1:
        groups[-1].append(tips[0])  # an analysis needs two
    changed, failure = {}, None
    with ThreadPoolExecutor(len(groups)) as pool:
        for future in [pool.submit(analyse, group) for group in groups]:
            try:
                changed.update(future.result())
            except GitInfrastructureFailure as exc:
                failure = failure_code(exc)
    return changed, failure


def stop_report(workspace: Workspace) -> tuple[str, str | None] | None:
    """H1: compare the branches that other worktrees of this repository have checked out and HEAD does not have.

    The branches come from the repository; nothing in those worktrees is read. Two branches at one commit are one.
    """
    if not workspace.fields['idle']:
        return None
    head = workspace.head()
    if head is None:
        return None
    listed = workspace.git('for-each-ref', '--sort=-committerdate', f'--no-merged={head}',
                           '--format=%(if)%(worktreepath)%(then)%(objectname)%(end)', 'refs/heads/')
    tips = list(dict.fromkeys(listed.decode('ascii').split()))
    if len(tips) < 2:
        return None
    with workspace.textual_merge() as merger:
        merges = {pair: merger.merge(*pair) for pair in combinations(tips[:MAX_CANDIDATES], 2)}
    conflicts = [pair for pair, merge in merges.items() if merge['status'] == 'conflict']
    clean = [pair for pair, merge in merges.items() if merge['status'] == 'clean']
    lost = next((_LOST[merge['reason']] for merge in merges.values() if merge.get('reason') in _LOST), None)
    changed = {}
    if clean:
        changed, failure = _changed_files(workspace, head, sorted({tip for pair in clean for tip in pair}))
        lost = lost or failure
    compared = [changed[left] & changed[right] for left, right in clean if left in changed and right in changed]
    shared = sum(map(bool, compared))
    if conflicts:
        named = ', '.join(f'{left[:12]}/{right[:12]}' for left, right in conflicts[:MAX_NAMED_PAIRS])
        rest = len(conflicts) - MAX_NAMED_PAIRS
        text = _fill(REPORT, c=len(conflicts), pairs=named, more=f' and {rest} more' if rest > 0 else '', s=shared,
                     u=comb(len(tips), 2) - len(conflicts) - len(compared))
        return (notices.CONFLICT_AND_SHARED if shared else notices.CONFLICT), text
    if shared:
        return notices.SHARED, None
    if lost:
        raise Failure(lost)
    return None


def _branch_tip(workspace: Workspace, operand: str) -> str | None:
    """The commit of the local branch `operand`, or None when Git could read that word as something else.

    Git tries `HEAD` and its like, `refs/<name>` and a tag before a branch. A disk can ignore the case of those names.
    """
    if operand.upper() == 'HEAD' or operand.upper().endswith('_HEAD') or _COMMIT_ID.fullmatch(operand):
        return None
    branch = f'refs/heads/{operand}'.encode()
    before = {f'{place}{operand}'.lower().encode() for place in ('refs/', 'refs/tags/')}
    tip = None
    for line in workspace.git('for-each-ref', '--format=%(objectname) %(refname)').split(b'\n'):
        commit, _, name = line.partition(b' ')
        if name.lower() in before:
            return None
        if name == branch:
            tip = commit.decode('ascii')
    return tip


def _share_a_file(workspace: Workspace, left: str, right: str) -> bool:
    """Whether both sides changed one file since their merge base. With several merge bases it is not known.

    This is what the `kind: git` analysis compares, asked with commit ids only and without reading the files: the model's
    command waits for this handler, and the analysis starts four processes for each changed file.
    """
    bases = workspace.git('merge-base', '--all', left, right).decode('ascii').split()
    if len(bases) != 1 or bases[0] in (left, right):
        return False
    mine, theirs = (set(workspace.git('diff', '--no-ext-diff', '--no-textconv', '--no-renames', '--name-only', '-z',
                                      bases[0], side, '--').split(b'\0')) - {b''} for side in (left, right))
    return not mine.isdisjoint(theirs)


def integration_notice(workspace: Workspace) -> tuple[str, str | None] | None:
    """H2: compare HEAD with the local branch that `git merge <branch>` or `git rebase <branch>` names."""
    match = _COMMAND.fullmatch(workspace.fields['command'].strip(' \t'))
    if match is None:
        return None
    command, operand = match.groups()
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
