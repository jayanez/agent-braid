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
    The same decision with its cause, a token from ``CAUSES``. Symmetric in
    its arguments too. The cause of an unknown pair is the first that applies
    in this order, which is the order of the checks and not the order of
    ``UNKNOWN_CAUSES``:

    1. ``scheme``;
    2. the per-resource causes (``parent-segment``, ``glob``,
       ``percent-encoding``, ``backslash``, ``fragment``): when several
       apply, to one resource or to both, the one that comes first in
       ``UNKNOWN_CAUSES``. The precedence of ``UNKNOWN_CAUSES`` covers these
       five only;
    3. ``authority``;
    4. ``absolute-path``;
    5. ``case-or-unicode``.

``CONFLICT = "conflict"``
    The two resources are the same path, or one contains the other (a file
    against a directory above it). Causes: ``equal``, ``contains``.

``DISJOINT = "disjoint"``
    Neither path contains the other under the rules below. Cause: ``distinct``.
    It is a statement about the two strings and the listed rules, not about a
    file system: see Known limits.

``UNKNOWN = "unknown"``
    The strings do not settle it. A caller must never treat this as disjoint.
    Causes, in ``UNKNOWN_CAUSES``:

    ``case-or-unicode``   the paths match only after the folding of rule 7
                          (letter case, Unicode normalization and the
                          characters some file systems ignore); they are one
                          file on some file systems and two files on others
    ``scheme``            two different path schemes (plain, ``repo://``,
                          ``git://``, ``git-unsupported://``, ``file://``)
    ``authority``         two different scopes of a scheme in ``SCOPED_SCHEMES``
                          (for ``file://``, two different hosts)
    ``absolute-path``     an absolute path against a relative one
    ``parent-segment``    a ``..`` segment
    ``glob``              one of ``* ? [ ] { }``
    ``percent-encoding``  a ``%``
    ``backslash``         a backslash
    ``fragment``          a ``#`` in a plain path: a fragment mark or part of
                          a file name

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
   other resource follows the general rules. With a scheme it is read as a
   URI: the text from the first ``#`` or ``?`` is dropped, before the scope
   of rule 5 is read, so ``repo://app?q=a/b`` is the root of scope ``app``.
   A plain path is read as a file path, where ``#`` is a legal character:
   nothing is dropped, and a ``#`` makes the pair unknown. Then a ``..``
   segment, a glob character, ``%`` or a backslash makes the pair unknown.
   When several of these per-resource causes apply, to one resource or to
   both, the cause is the first of them in ``UNKNOWN_CAUSES``. That
   precedence covers these causes only: two schemes are decided before them
   (rule 3), and scope (rule 5), an absolute path (rule 6) and folding
   (rule 7) after them, in that order.
5. ``repo://``, ``git://`` and ``git-unsupported://`` scopes that differ are
   unknown: the strings do not show whether two scopes are the same checkout.
   A ``file://`` host that is empty or ``localhost`` is the local host, so
   ``file:///a`` and ``file://localhost/a`` are one scope; two different hosts
   are unknown. For any other scheme the authority is the first segment of
   the path.
6. Empty and ``.`` segments are dropped, so ``./a``, ``a/`` and ``a//b`` equal
   ``a`` and ``a/b``. A plain absolute path against a plain relative one is
   unknown.
7. Segments are then compared exactly, and again after folding. Equal or
   containing under the exact comparison is a conflict; only under the folded
   comparison is unknown. The root (no segment left) contains every path of
   its scheme and scope. Folding a segment, which also applies to ``git://``:

   - applies compatibility normalization and both case mappings, upper case
     then case folding, so that ``I``, ``i`` and dotless ``\u0131`` are one
     letter, and so are ``A`` and full-width ``\uff21``;
   - drops the text from the first ``:`` (an NTFS alternate stream);
   - drops the code points HFS+ ignores (``\u200c``-``\u200f``,
     ``\u202a``-``\u202e``, ``\u206a``-``\u206f``, ``\ufeff``);
   - drops trailing dots and spaces, as NTFS does.

   A segment that folds to nothing (only dots or spaces, only ignored code
   points, ``:stream``) is no segment on a file system that folds it away, so
   it is dropped from the folded comparison: ``a/...`` is then ``a``, and it
   is unknown against ``a/b``. The exact comparison keeps such a segment.

   Compatibility normalization can turn one character into ``/`` (full-width
   ``\uff0f``), ``:`` (``\uff1a``) or dots (``\uff0e``, ``\u2025``). The folded
   comparison reads them in the direction that joins more paths:

   - a normalized segment is split again on ``/``, and each piece is cut at
     its ``:``, stripped and dropped when empty like a segment, so
     ``a\uff0fb`` is ``a/b``;
   - when a segment that was split holds a ``:``, the folded path ends at the
     name before that ``:``. The text after it is a stream name under one
     reading and further segments under the other, and the shorter path is
     not disjoint from anything either reading reaches;
   - a piece that is ``..`` once its ``:`` text, ignored code points and
     trailing spaces are gone (``..\u200c``, ``\uff0e\uff0e``, ``\u2025``,
     ``..:s``, and a literal ``..`` in a ``git://`` path) makes the folded
     path the root of its scope: the path may name anything there, so it is
     unknown against every path of the same scheme and scope.

Containment is the shared prefix rule of ``path_overlap.paths_overlap``.

Known limits
------------

``DISJOINT`` means that none of the rules above joins the two strings. Two
strings can still name one file through something the strings do not show, and
this module does not detect it:

- symbolic links, hard links, mount points, submodules and worktrees;
- Windows short names (``GIT~1`` for ``.git``) and reserved device names;
- a file system whose case or normalization tables differ from the Unicode
  tables of the running Python (the folding was not checked on a real
  case-insensitive volume);
- ``git://`` against ``git-unsupported://`` paths of one scope: they are two
  schemes here, so the pair is unknown with cause ``scheme``, never disjoint;
- a ``?`` or ``#`` that is part of a name in a resource with a scheme other
  than ``git``: the text after it is dropped, so the pair may be reported as
  a conflict.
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
# The order is the precedence of the per-resource causes only (from ``parent-segment`` on).
# ``compare`` decides ``scheme`` before them and the other three after them.
UNKNOWN_CAUSES = ("case-or-unicode", "scheme", "authority", "absolute-path",
                  "parent-segment", "glob", "percent-encoding", "backslash", "fragment")
CAUSES = CONFLICT_CAUSES + DISJOINT_CAUSES + UNKNOWN_CAUSES

LITERAL_SCHEMES = frozenset({"git"})
SCOPED_SCHEMES = frozenset({"repo", "git", "git-unsupported", "file"})
# ``None`` is a plain path with no scheme.
PATH_SCHEMES = frozenset({None, "repo", "git", "git-unsupported", "file"})

_SCHEME = re.compile(r"^([A-Za-z][A-Za-z0-9+.-]*)://")
_GLOB = frozenset("*?[]{}")
# Code points HFS+ ignores in a name (the set Git's core.protectHFS checks).
_IGNORED = dict.fromkeys([*range(0x200C, 0x2010), *range(0x202A, 0x202F), *range(0x206A, 0x2070), 0xFEFF])


def _normalized(segment: str) -> str:
    """Compatibility and case form of a segment, without the code points HFS+ ignores.

    The result can hold ``/``, ``:`` and dots that the segment did not: normalization writes
    ``\uff0f``, ``\uff1a``, ``\uff0e`` and ``\u2025`` that way.
    """
    text = unicodedata.normalize("NFKC", unicodedata.normalize("NFKD", segment).upper().casefold())
    return text.translate(_IGNORED)


def _fold(segment: str) -> str:
    """One form for the segments that some file system reads as the same name (rule 7).

    The result is empty for a segment that such a file system drops, and it can hold a ``/``
    that normalization produced. It is the form of one name, not of a path: two paths are
    compared through ``_fold_path``, which splits on that ``/`` and reads ``..`` as rule 7 says.
    """
    return _normalized(segment).split(":", 1)[0].rstrip(". ")


def _fold_path(segments: list[str]) -> list[str]:
    """The folded segments of a path (rule 7): none is empty and none holds a ``/``.

    The empty list is the root of the scope. It is returned for a path with no segment left
    and for a path with a piece that reads as ``..``.
    """
    pieces = [normalized.split("/") for normalized in map(_normalized, segments)]
    if any(piece.split(":", 1)[0].rstrip(" ") == ".." for split in pieces for piece in split):
        return []
    folded = []
    for split in pieces:
        for piece in split:
            name, stream, _ = piece.partition(":")
            name = name.rstrip(". ")
            if name:
                folded.append(name)
            if stream and len(split) > 1:
                return folded
    return folded


def _parse(resource: str) -> tuple[str | None, str | None, bool, list[str], str | None]:
    """Scheme, scope, absolute flag, segments and the cause that makes the path ambiguous."""
    match = _SCHEME.match(resource)
    scheme = match.group(1).lower() if match else None
    rest = resource[match.end():] if match else resource
    if scheme is not None and scheme not in LITERAL_SCHEMES:
        # A URI: the query and the fragment end the path, and the scope when it has no path.
        rest = re.split("[#?]", rest, maxsplit=1)[0]
    scope = None
    if scheme in SCOPED_SCHEMES:
        scope, _, rest = rest.partition("/")
        if scheme == "file" and scope.lower() == "localhost":
            scope = ""
    ambiguous = None
    if scheme not in LITERAL_SCHEMES:
        # In the order of UNKNOWN_CAUSES.
        if ".." in rest.split("/"):
            ambiguous = "parent-segment"
        elif _GLOB & set(rest):
            ambiguous = "glob"
        elif "%" in rest:
            ambiguous = "percent-encoding"
        elif "\\" in rest:
            ambiguous = "backslash"
        elif "#" in rest:
            ambiguous = "fragment"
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
    ambiguous = [cause for cause in (left_ambiguous, right_ambiguous) if cause]
    if ambiguous:
        return UNKNOWN, min(ambiguous, key=UNKNOWN_CAUSES.index)
    if left_scope != right_scope:
        return UNKNOWN, "authority"
    if left_absolute != right_absolute:
        return UNKNOWN, "absolute-path"
    if _contains(left_segments, right_segments):
        return CONFLICT, "equal" if left_segments == right_segments else "contains"
    if _contains(_fold_path(left_segments), _fold_path(right_segments)):
        return UNKNOWN, "case-or-unicode"
    return DISJOINT, "distinct"


def overlap(left: str, right: str) -> str:
    """``CONFLICT``, ``DISJOINT`` or ``UNKNOWN`` for two effect resources."""
    return compare(left, right)[0]
