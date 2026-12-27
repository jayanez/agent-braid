# SPDX-License-Identifier: AGPL-3.0-only
"""Fixed reason sentences and rule-set names shared by the analyzer and the Git adapter.

An interaction's ``reasons`` are fixed English sentences. The System One shadow
observer maps each sentence to a reason code through an exact table
(``system_one_shadow.REASON_TABLE``); one sentence that is not in the table
makes the observer skip every pair of that analysis. So a module that adds a
reason to a report takes it from here, byte for byte, and never builds one from
a request value, a path or a Git message. ``REASON_CODES`` is the whole
table: every sentence a report of either rule set can carry is a constant of
this module, and ``tests/test_system_one_shadow.py`` holds the observer's
table equal to it.

Rule sets
---------

``RULE_SET_EXACT = "exact-resource-footprints-v1"``
    Resources are shared only when their strings are equal.

``RULE_SET_PATHS = "path-overlap-footprints-v2"``
    Resources are compared with ``footprint_overlap.compare``. The report
    schema accepts both names.

``EVIDENCE_METHODS`` maps each rule set to the ``evidence.method`` of its
interactions: ``exact-resource-footprint`` and ``path-overlap-footprint``. The
schema accepts both values and cannot tie them to a rule set, so the analyzer
writes ``EVIDENCE_METHODS[rule_set]`` and one rule-set name in both
``analyzer.ruleSet`` and every ``evidence.ruleSet`` of a report.
``evidence_disagreements(report)`` lists where a report breaks that: an
unknown rule set, an ``evidence.ruleSet`` other than ``analyzer.ruleSet``, or
a method that is not the one of its rule set. It is empty for every report
the analyzer and the Git adapter write. The Git provenance names no rule set
and no method: it is bound to its report by ``reportInputDigest`` only.

Sentences of the analyzer (``analysis._interaction``)
-----------------------------------------------------

==============================  ====================  ======================
Constant                        Reason code           Class of the pair
==============================  ====================  ======================
``DEPENDENCY_ORDER``            ``dependency-order``  ``ordered``
``PARTIAL_COVERAGE``            ``partial-coverage``  ``unknown``
``EXTERNAL_EFFECT``             ``external-effect``   ``unknown``
``READ_VERSION``                ``read-version``      unchanged
``OVERLAPPING_WRITE``           ``overlap-write``     ``conflicting``
``PATHS_DISJOINT``              ``disjoint``          ``independent-candidate``
``PATHS_NO_WRITE_CONFLICT``     ``shared-read-only``  ``independent-candidate``
``NO_EFFECTS``                  ``no-effects``        ``unknown``
``PATH_COLLISION``              ``path-collision``    ``unknown``
``AMBIGUOUS_PATH[cause]``       ``ambiguous-path``    ``unknown``
==============================  ====================  ======================

``UNDECIDED_PATH`` maps every cause in ``footprint_overlap.UNKNOWN_CAUSES`` to
its sentence: ``case-or-unicode`` gives ``PATH_COLLISION`` and the other eight
give their ``AMBIGUOUS_PATH`` sentence. The first four rows are the sentences
both rule sets write. ``PATH_COLLISION`` is also the sentence of a pair joined
by white space or quotation marks around a segment, which no file system
ignores: the wording is narrower than the rule.

Sentences of rule set ``exact-resource-footprints-v1`` only
-----------------------------------------------------------

The analyzer no longer writes them. They stay here and stay mapped so that a
stored report of that rule set can still be read.

==============================  ====================  ======================
Constant                        Reason code           Class of the pair
==============================  ====================  ======================
``EXACT_SHARED_WRITE``          ``shared-write``      ``conflicting``
``EXACT_DISJOINT``              ``disjoint``          ``independent-candidate``
``EXACT_NO_WRITE_CONFLICT``     ``shared-read-only``  ``independent-candidate``
==============================  ====================  ======================

Sentences of the Git adapter (``kind`` ``git``)
-----------------------------------------------

==============================  =========================  =================
Constant                        Reason code                Class of the pair
==============================  =========================  =================
``BASE_DRIFT``                  ``base-drift``             never independent
``DIRECTORY_REMOVED``           ``base-drift``             never independent
``BASE_TEXTUAL_CONFLICT``       ``base-textual-conflict``  never independent
``TEXTUAL_CONFLICT``            ``textual-conflict``       ``conflicting``
``TEXTUAL_CLEAN``               ``textual-clean``          unchanged
``TEXTUAL_UNAVAILABLE``         ``textual-unavailable``    unchanged
``RENAME_UNCHECKED``            ``textual-unavailable``    never independent
``SOURCE_MERGED``               ``source-merged``          ``unknown``
``MERGE_BASE_AMBIGUOUS``        ``merge-base-ambiguous``   ``unknown``
``HISTORY_INCOMPLETE``          ``history-incomplete``     ``unknown``
``SOURCE_ANCESTRY``             ``source-ancestry``        ``ordered``
``SHARED_HISTORY``              ``source-ancestry``        never independent
``HIDDEN_INDEX_MARK``           ``external-effect``        never independent
``HIDDEN_STAGED``               ``external-effect``        never independent
``HIDDEN_UNTRACKED``            ``external-effect``        never independent
``HIDDEN_NESTED``               ``external-effect``        never independent
``HIDDEN_COMMITTED``            ``external-effect``        never independent
``HIDDEN_SUBMODULE``            ``external-effect``        never independent
``HIDDEN_UNREADABLE``           ``external-effect``        never independent
``HIDDEN_ON_DISK``              ``external-effect``        never independent
``WORKTREE_UNCHANGED``          ``no-effects``             never independent
``WORKTREE_MIDWAY``             ``history-incomplete``     never independent
``WORKTREE_UNREAD``             ``external-effect``        never independent
==============================  =========================  =================

The adapter also writes ``NO_EFFECTS`` for a source with no change of its own
behind a moved base; the pair is then never ``independent-candidate``.

``SOURCE_ANCESTRY`` and ``SHARED_HISTORY`` are about two sources that share
commits which the base revision does not hold (``git_adapter``, "Sources that
share history"). The first makes the pair ``ordered`` whatever its paths; its
constraint is ``serialize-or-isolate``, because no dependency was declared.
The second takes the code of the first: the relation is one of ancestry, and
the set of codes is closed. The sentence of ``SOURCE_ANCESTRY`` is older than
this use and is kept as it was stored: it also stands for two sources at one
commit and for a working tree checked out on a commit source or past it, where
"ancestor" reads "the same commit or an ancestor". It does not say which
source is the earlier one. The provenance gives the commit of each source
(``resolvedSource``), and ``git merge-base --is-ancestor`` on the two tells
it. An ``ordered`` pair of the adapter does not carry ``PATHS_DISJOINT``.

The last eleven rows are about a working-tree source (``git_adapter``, "What
Git does not compare in a working tree"). They have no code of their own: the
set of codes is closed by the episode contract, and a new sentence takes an
existing one. ``external-effect``, ``no-effects`` and ``source-ancestry`` are
not among the codes for which the System One rule answers
``likely-independent`` (``system_one_dp1_rule.ALLOWED_REASON_CODES``);
``partial-coverage`` is, so it was not used. The eight ``HIDDEN`` sentences end
with the remedy. They do not say which of the two sources hides the path: with
one working tree in the pair it is that one, and with two the caller reads the
path in ``sharedResources`` and looks in both. That list has the changed paths
only: it is empty when both sources hide the path and neither changes it.

``WORKTREE_MIDWAY`` is for a working tree that a merge, a rebase or another
command of that kind left unfinished. It takes ``history-incomplete``: what
is missing is the history its next commit will have. Every pair of that
source gets it, whatever the other source changes. So does every pair of a
source with ``WORKTREE_UNREAD``: Git wrote a message that names no directory
the adapter can compare, and it is not dropped in silence.

``TEXTUAL_UNAVAILABLE`` is one sentence with two effects, by the merge that
was not available. For the merge of the pair's two sources (``textual_merge``)
the class is unchanged, as the table says, unless ``RENAME_UNCHECKED`` stands
beside it. For the merge of a source with the base tip (a moved base) no pair with that source is
``independent-candidate``: it becomes ``unknown``. The sentence does not say which one applied; the
provenance does: ``operations[].baseTextualMerge`` with status
``MERGE_UNAVAILABLE`` is the second effect, and ``textualMerge`` (of the pair)
is the first.

``REASON_CODES`` maps every sentence of this module to its code. The class
column is the intended use; the table itself only fixes the sentence and the
code. Constraint tokens are a closed vocabulary too
(``system_one_shadow.CONSTRAINTS``): a new reason is paired with one of the
five existing tokens, never with a new one.

Textual merge fields
--------------------

Optional members of the report and provenance schemas (``schemas/0.1.0-alpha``).
An artifact without them stays valid.

``report.interactions[].textualMerge``
    ``{"status": ..., "reason": ...}`` for the pair's two sources.

``provenance.textualMerge``
    A list of ``{"left": instanceId, "right": instanceId, "status": ...,
    "reason": ...}``, one item per pair that was checked.

``provenance.operations[].mergeBase``
    The 40-hex commit the source was compared from, when there is exactly one.

``provenance.operations[].baseTextualMerge``
    ``{"status": ..., "reason": ...}`` for the source against the base tip.

``status`` is one of ``TEXTUAL_MERGE_STATUSES``: ``MERGE_CLEAN``,
``MERGE_CONFLICT`` or ``MERGE_UNAVAILABLE``. Anything that is not a completed
merge with a result is ``MERGE_UNAVAILABLE``, never ``MERGE_CLEAN``. ``reason``
is optional and is a lower-case token matching ``^[a-z][a-z0-9-]{0,63}$``
(why a check was unavailable); it is never a path or a Git message.
"""

from __future__ import annotations

RULE_SET_EXACT = "exact-resource-footprints-v1"
RULE_SET_PATHS = "path-overlap-footprints-v2"
RULE_SETS = (RULE_SET_EXACT, RULE_SET_PATHS)
EVIDENCE_METHODS = {RULE_SET_EXACT: "exact-resource-footprint", RULE_SET_PATHS: "path-overlap-footprint"}

MERGE_CLEAN = "clean"
MERGE_CONFLICT = "conflict"
MERGE_UNAVAILABLE = "unavailable"
TEXTUAL_MERGE_STATUSES = (MERGE_CLEAN, MERGE_CONFLICT, MERGE_UNAVAILABLE)

DEPENDENCY_ORDER = "An explicit dependency path orders the operations."
PARTIAL_COVERAGE = "At least one effect footprint is partial or unknown."
EXTERNAL_EFFECT = "External, transforming, destructive, or unknown effects require adapter semantics."
READ_VERSION = "Read-version preconditions remain point-of-use obligations."
EXACT_SHARED_WRITE = "At least one exact shared resource has a write-like effect."
EXACT_DISJOINT = "Complete exact-resource footprints are disjoint."
EXACT_NO_WRITE_CONFLICT = "Complete exact-resource footprints have no write conflict."
OVERLAPPING_WRITE = "At least one overlapping resource path has a write-like effect."
PATHS_DISJOINT = "Complete path-aware footprints are disjoint."
PATHS_NO_WRITE_CONFLICT = "Complete path-aware footprints have no write conflict."
NO_EFFECTS = "At least one operation has no declared, inferred, or observed effect."
PATH_COLLISION = "At least one pair of resource paths differs only in ways that some file systems ignore, such as letter case."
AMBIGUOUS_PATH = {
    "scheme": "At least one pair of resource paths mixes path schemes that cannot be compared.",
    "authority": "At least one pair of resource paths names two different repository scopes.",
    "absolute-path": "At least one pair of resource paths mixes an absolute path with a relative one.",
    "parent-segment": "At least one resource path has a parent-directory segment.",
    "glob": "At least one resource path has glob characters.",
    "percent-encoding": "At least one resource path has a percent escape.",
    "backslash": "At least one resource path has a backslash.",
    "fragment": "At least one resource path has a number sign that may start a fragment.",
}
UNDECIDED_PATH = {"case-or-unicode": PATH_COLLISION, **AMBIGUOUS_PATH}

BASE_DRIFT = "The base changed paths that a source changes; rebase first."
DIRECTORY_REMOVED = (
    "A source adds a file to a directory that the base has removed since that source started, so merging one source can "
    "change how Git merges the other; bring that source up to date with the base, then ask again."
)
BASE_TEXTUAL_CONFLICT = "Git reports a textual merge conflict between a source and the base tip."
TEXTUAL_CONFLICT = "Git reports a textual merge conflict between the two sources."
TEXTUAL_CLEAN = "Git reports a clean textual merge; that does not show the operations are independent."
TEXTUAL_UNAVAILABLE = "The textual merge check was not available."
RENAME_UNCHECKED = (
    "The two sources started at different commits of the base, between which it deleted or renamed a path or changed one"
    " and put it back, or which are not in line, and the two were not merged as text, so a conflict is not ruled out;"
    " bring both up to date with the base or ask with fewer sources, then ask again."
)
SOURCE_MERGED = "A source is already merged into the base and shows no change of its own."
MERGE_BASE_AMBIGUOUS = "A source has more than one merge base with the base revision."
HISTORY_INCOMPLETE = "The Git history needed to compare a source with the base is incomplete."
SOURCE_ANCESTRY = "One source commit is an ancestor of the other."
HIDDEN_INDEX_MARK = (
    "One working-tree source marks a path as assume-unchanged or skip-worktree, so Git does not compare its file "
    "there, and the other source changes that path, marks it too or can meet it through a renamed directory; clear "
    "the mark with git update-index "
    "--no-assume-unchanged or with git update-index --no-skip-worktree, then ask again."
)
HIDDEN_STAGED = (
    "One working-tree source holds a change of a path in its index that its files do not show, and the other source "
    "changes that path, hides it in its own index or can meet it through a renamed directory; make the files and the index agree on it (commit the "
    "files as they are, or take a staged change back with git restore --staged), then ask again."
)
HIDDEN_UNTRACKED = (
    "One working-tree source holds an ignored file, which Git does not read, on a path that the other source "
    "changes or holds in its index only; remove it, move it or stop ignoring it, then ask again."
)
HIDDEN_NESTED = (
    "One working-tree source holds another repository or working tree, which Git does not read, on a path that the "
    "other source changes, holds in its index only or holds one on too; ask about that working tree as a source of its "
    "own, or move it, then ask again."
)
HIDDEN_COMMITTED = (
    "One working-tree source is on a commit that changes a path which its files and its index put back, and the other "
    "source changes that path, hides it in its own index or can meet it through a renamed directory; commit the files "
    "as they are, or ask about that commit as a source, then ask again."
)
HIDDEN_SUBMODULE = (
    "One working-tree source holds files in the directory of a submodule, where Git is not asked for uncommitted work, "
    "and the other source changes that submodule or holds files there too; commit the work of the submodule and of the "
    "working tree, then ask with the commits as sources."
)
HIDDEN_UNREADABLE = (
    "One working-tree source holds a directory that Git could not open, on a path that the other source changes, "
    "holds in its index only or cannot show either; give your user access to it or move it, then ask again."
)
HIDDEN_ON_DISK = (
    "One working-tree source holds something that no listing of Git names, such as an empty directory, a named pipe or "
    "a name in another letter case, on a path that the other source changes; move it or remove it, then ask again."
)
WORKTREE_UNREAD = (
    "Git reported a problem while it read a working-tree source, so its changes may not all show; run git status "
    "there, correct what it names, then ask again."
)
SHARED_HISTORY = (
    "The two sources share commits that the base revision does not hold, so their changes from the base do not show "
    "what each did after those commits; order them, or ask with a base revision that holds those commits."
)
WORKTREE_UNCHANGED = (
    "A working-tree source shows no change yet, so there is nothing to compare; ask again when it holds the work."
)
WORKTREE_MIDWAY = (
    "A working-tree source is in the middle of a merge, a rebase, a patch series, a cherry-pick, a revert or a "
    "bisect, so its HEAD and its files do not show the whole of its work; finish that command or abort it, then ask "
    "again."
)

REASON_CODES = {
    DEPENDENCY_ORDER: "dependency-order",
    EXACT_SHARED_WRITE: "shared-write",
    PARTIAL_COVERAGE: "partial-coverage",
    EXTERNAL_EFFECT: "external-effect",
    EXACT_DISJOINT: "disjoint",
    EXACT_NO_WRITE_CONFLICT: "shared-read-only",
    READ_VERSION: "read-version",
    OVERLAPPING_WRITE: "overlap-write",
    PATHS_DISJOINT: "disjoint",
    PATHS_NO_WRITE_CONFLICT: "shared-read-only",
    NO_EFFECTS: "no-effects",
    PATH_COLLISION: "path-collision",
    **{sentence: "ambiguous-path" for sentence in AMBIGUOUS_PATH.values()},
    BASE_DRIFT: "base-drift",
    DIRECTORY_REMOVED: "base-drift",
    BASE_TEXTUAL_CONFLICT: "base-textual-conflict",
    TEXTUAL_CONFLICT: "textual-conflict",
    TEXTUAL_CLEAN: "textual-clean",
    TEXTUAL_UNAVAILABLE: "textual-unavailable",
    RENAME_UNCHECKED: "textual-unavailable",
    SOURCE_MERGED: "source-merged",
    MERGE_BASE_AMBIGUOUS: "merge-base-ambiguous",
    HISTORY_INCOMPLETE: "history-incomplete",
    SOURCE_ANCESTRY: "source-ancestry",
    SHARED_HISTORY: "source-ancestry",
    HIDDEN_INDEX_MARK: "external-effect",
    HIDDEN_STAGED: "external-effect",
    HIDDEN_UNTRACKED: "external-effect",
    HIDDEN_NESTED: "external-effect",
    HIDDEN_COMMITTED: "external-effect",
    HIDDEN_SUBMODULE: "external-effect",
    HIDDEN_UNREADABLE: "external-effect",
    HIDDEN_ON_DISK: "external-effect",
    WORKTREE_UNCHANGED: "no-effects",
    WORKTREE_MIDWAY: "history-incomplete",
    WORKTREE_UNREAD: "external-effect",
}


def evidence_disagreements(report: dict) -> list[str]:
    """Where a report's rule set and evidence methods disagree; empty when they agree.

    Each item is a fixed token, with the index of the interaction where one is meant:
    ``analyzer-rule-set`` (not in ``RULE_SETS``), ``rule-set:<index>`` (``evidence.ruleSet`` is
    not ``analyzer.ruleSet``) and ``method:<index>`` (``evidence.method`` is not the method of
    ``evidence.ruleSet``).
    """
    rule_set = report["analyzer"]["ruleSet"]
    found = [] if rule_set in RULE_SETS else ["analyzer-rule-set"]
    for index, interaction in enumerate(report["interactions"]):
        evidence = interaction["evidence"]
        if evidence["ruleSet"] != rule_set:
            found.append(f"rule-set:{index}")
        if EVIDENCE_METHODS.get(evidence["ruleSet"]) != evidence["method"]:
            found.append(f"method:{index}")
    return found
