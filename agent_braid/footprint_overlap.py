# SPDX-License-Identifier: AGPL-3.0-only
"""Overlap of two effect resources: conflict, disjoint or unknown.

The analyzer compares the resources two operations declare or are observed to
touch. This module decides one pair of resource strings. It reads no file
system and runs no Git; the answer depends on the two strings only.

Public contract
---------------

``overlap(left: str, right: str) -> str``
    One of ``CONFLICT``, ``DISJOINT``, ``UNKNOWN``. Symmetric in its arguments.

``compare(left: str, right: str) -> tuple[str, str]``
    The same decision with its cause, a token from ``CAUSES``.

``CONFLICT = "conflict"``
    The two resources are the same path, or one contains the other (a file
    against a directory above it). Causes: ``equal``, ``contains``.

``DISJOINT = "disjoint"``
    Neither path contains the other under every rule below. Cause: ``distinct``.

``UNKNOWN = "unknown"``
    The strings do not settle it. A caller must never treat this as disjoint.
    Causes, in ``UNKNOWN_CAUSES``:

    ``case-or-unicode``   the paths match only after case folding or Unicode
                          normalization; they are one file on a case-insensitive
                          or normalization-insensitive file system and two
                          files on others
    ``scheme``            two different path schemes (plain, ``repo://``,
                          ``git://``, ``git-unsupported://``, ``file://``)
    ``authority``         two different scopes of a scheme in ``SCOPED_SCHEMES``
    ``absolute-path``     an absolute path against a relative one
    ``parent-segment``    a ``..`` segment
    ``glob``              one of ``* ? [ ] { }``
    ``percent-encoding``  a ``%``
    ``backslash``         a backslash

Rules, in order
---------------

1. Identical strings conflict, whatever they contain.
2. A resource is ``scheme://authority/path`` or a plain path. Scheme names are
   compared in lower case.
3. Different schemes: unknown when both are in ``PATH_SCHEMES`` (a plain path,
   ``repo``, ``git``, ``git-unsupported``, ``file``), disjoint otherwise.
   Aliases across other schemes are not inferred.
4. ``git://`` paths are literal, as Git observed them: no fragment or query is
   cut and ``* ? [ ] { } % # \\`` and ``..`` are ordinary characters. Every
   other resource follows the general rules: the text after the first ``#``
   is dropped, and so is the text after the first ``?`` when the resource has
   a scheme; then a ``..`` segment, a glob character, ``%`` or a backslash
   makes the pair unknown.
5. ``repo://``, ``git://`` and ``git-unsupported://`` scopes that differ are
   unknown: the strings do not show whether two scopes are the same checkout.
   For any other scheme the authority is the first segment of the path.
6. Empty and ``.`` segments are dropped, so ``./a``, ``a/`` and ``a//b`` equal
   ``a`` and ``a/b``. A plain absolute path against a plain relative one is
   unknown.
7. Segments are then compared exactly, and again after Unicode normalization
   and case folding. Equal or containing under the exact comparison is a
   conflict; only under the folded comparison is unknown. The root (no
   segment left) contains every path of its scheme and scope.

Containment is the shared prefix rule of ``path_overlap.paths_overlap``.
"""

from __future__ import annotations

import re
import unicodedata

from .path_overlap import paths_overlap

CONFLICT = "conflict"
DISJOINT = "disjoint"
UNKNOWN = "unknown"
DECISIONS = (CONFLICT, DISJOINT, UNKNOWN)

CONFLICT_CAUSES = ("equal", "contains")
DISJOINT_CAUSES = ("distinct",)
UNKNOWN_CAUSES = ("case-or-unicode", "scheme", "authority", "absolute-path",
                  "parent-segment", "glob", "percent-encoding", "backslash")
CAUSES = CONFLICT_CAUSES + DISJOINT_CAUSES + UNKNOWN_CAUSES

LITERAL_SCHEMES = frozenset({"git"})
SCOPED_SCHEMES = frozenset({"repo", "git", "git-unsupported"})
# ``None`` is a plain path with no scheme.
PATH_SCHEMES = frozenset({None, "repo", "git", "git-unsupported", "file"})

_SCHEME = re.compile(r"^([A-Za-z][A-Za-z0-9+.-]*)://")
_GLOB = frozenset("*?[]{}")


def _fold(segment: str) -> str:
    """Canonical caseless form: equal for strings that differ by case or normalization only."""
    return unicodedata.normalize("NFC", unicodedata.normalize("NFD", segment).casefold())


def _parse(resource: str) -> tuple[str | None, str | None, bool, list[str], str | None]:
    """Scheme, scope, absolute flag, segments and the cause that makes the path ambiguous."""
    match = _SCHEME.match(resource)
    scheme = match.group(1).lower() if match else None
    rest = resource[match.end():] if match else resource
    scope = None
    if scheme in SCOPED_SCHEMES:
        scope, _, rest = rest.partition("/")
    ambiguous = None
    if scheme not in LITERAL_SCHEMES:
        rest = rest.split("#", 1)[0]
        if scheme is not None:
            rest = rest.split("?", 1)[0]
        if "\\" in rest:
            ambiguous = "backslash"
        elif "%" in rest:
            ambiguous = "percent-encoding"
        elif _GLOB & set(rest):
            ambiguous = "glob"
        elif ".." in rest.split("/"):
            ambiguous = "parent-segment"
    absolute = scheme is None and rest.startswith("/")
    segments = [segment for segment in rest.split("/") if segment not in ("", ".")]
    return scheme, scope, absolute, segments, ambiguous


def _contains(left: list[str], right: list[str]) -> bool:
    """One segment list is a prefix of the other; the empty list is the root."""
    return not left or not right or paths_overlap("/".join(left), "/".join(right))


def compare(left: str, right: str) -> tuple[str, str]:
    """Decide whether two effect resources overlap, with the cause of the decision."""
    if left == right:
        return CONFLICT, "equal"
    left_scheme, left_scope, left_absolute, left_segments, left_ambiguous = _parse(left)
    right_scheme, right_scope, right_absolute, right_segments, right_ambiguous = _parse(right)
    if left_scheme != right_scheme:
        if left_scheme in PATH_SCHEMES and right_scheme in PATH_SCHEMES:
            return UNKNOWN, "scheme"
        return DISJOINT, "distinct"
    if left_ambiguous or right_ambiguous:
        return UNKNOWN, left_ambiguous or right_ambiguous
    if left_scope != right_scope:
        return UNKNOWN, "authority"
    if left_absolute != right_absolute:
        return UNKNOWN, "absolute-path"
    if _contains(left_segments, right_segments):
        return CONFLICT, "equal" if left_segments == right_segments else "contains"
    if _contains([_fold(s) for s in left_segments], [_fold(s) for s in right_segments]):
        return UNKNOWN, "case-or-unicode"
    return DISJOINT, "distinct"


def overlap(left: str, right: str) -> str:
    """``CONFLICT``, ``DISJOINT`` or ``UNKNOWN`` for two effect resources."""
    return compare(left, right)[0]
