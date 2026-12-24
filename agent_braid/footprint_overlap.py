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
    its arguments too: when both resources are ambiguous, the cause is the one
    that comes first in ``UNKNOWN_CAUSES``.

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
   compared in lower case. ``file:path`` with no ``//`` is a ``file`` resource
   of the local host, so ``file:a.py`` and ``file:b.py`` are two paths and
   ``file:a.py`` against the plain ``a.py`` is two schemes.
3. Different schemes: unknown when both are in ``PATH_SCHEMES`` (a plain path,
   ``repo``, ``git``, ``git-unsupported``, ``file``), disjoint otherwise.
   Aliases across other schemes are not inferred.
4. ``git://`` paths are literal, as Git observed them: no fragment or query is
   cut and ``* ? [ ] { } % # \\`` and ``..`` are ordinary characters. Every
   other resource follows the general rules. With a scheme it is read as a
   URI: the text from the first ``#`` or ``?`` is dropped. A plain path is
   read as a file path, where ``#`` is a legal character: nothing is dropped,
   and a ``#`` makes the pair unknown. Then a ``..`` segment, a glob
   character, ``%`` or a backslash makes the pair unknown. When several of
   these apply, to one resource or to both, the cause is the first of them in
   ``UNKNOWN_CAUSES``.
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
   - drops control and format characters (Unicode categories ``Cc`` and
     ``Cf``): a tab, a line break, zero-width characters and the code points
     HFS+ ignores;
   - drops white space at both ends, a no-break space included, and then
     trailing dots and spaces, as NTFS does. White space inside a segment
     stays.

   Two segments that fold to nothing are the same segment.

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
# The order is the precedence of the per-resource causes (from ``parent-segment`` on).
UNKNOWN_CAUSES = ("case-or-unicode", "scheme", "authority", "absolute-path",
                  "parent-segment", "glob", "percent-encoding", "backslash", "fragment")
CAUSES = CONFLICT_CAUSES + DISJOINT_CAUSES + UNKNOWN_CAUSES

LITERAL_SCHEMES = frozenset({"git"})
SCOPED_SCHEMES = frozenset({"repo", "git", "git-unsupported", "file"})
# ``None`` is a plain path with no scheme.
PATH_SCHEMES = frozenset({None, "repo", "git", "git-unsupported", "file"})

_SCHEME = re.compile(r"^([A-Za-z][A-Za-z0-9+.-]*)://")
_GLOB = frozenset("*?[]{}")
# Control and format characters: never a visible part of a name. The code points HFS+ ignores
# (the set Git's core.protectHFS checks) are among them.
_INVISIBLE = ("Cc", "Cf")


def _fold(segment: str) -> str:
    """One form for the segments that some file system reads as the same name (rule 7)."""
    text = unicodedata.normalize("NFKC", unicodedata.normalize("NFKD", segment).upper().casefold())
    text = text.split(":", 1)[0]
    if not text.isascii() or not text.isprintable():
        text = "".join(character for character in text if unicodedata.category(character) not in _INVISIBLE)
    return text.strip().rstrip(". ")


def _parse(resource: str) -> tuple[str | None, str | None, bool, list[str], str | None]:
    """Scheme, scope, absolute flag, segments and the cause that makes the path ambiguous."""
    match = _SCHEME.match(resource)
    scheme = match.group(1).lower() if match else None
    rest = resource[match.end():] if match else resource
    scope = None
    if not match and resource[:5].lower() == "file:":
        scheme, scope, rest = "file", "", resource[5:]
    elif scheme in SCOPED_SCHEMES:
        scope, _, rest = rest.partition("/")
        if scheme == "file" and scope.lower() == "localhost":
            scope = ""
    ambiguous = None
    if scheme not in LITERAL_SCHEMES:
        if scheme is not None:
            rest = re.split("[#?]", rest, maxsplit=1)[0]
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
    if _contains([_fold(s) for s in left_segments], [_fold(s) for s in right_segments]):
        return UNKNOWN, "case-or-unicode"
    return DISJOINT, "distinct"


def overlap(left: str, right: str) -> str:
    """``CONFLICT``, ``DISJOINT`` or ``UNKNOWN`` for two effect resources."""
    return compare(left, right)[0]
