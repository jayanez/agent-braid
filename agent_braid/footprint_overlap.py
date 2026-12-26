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

    1. ``scheme``, for two different schemes;
    2. the per-resource causes (``scheme`` for a resource like ``file:`` with
       no ``//``, unless rule 2 calls the pair a conflict, then
       ``parent-segment``, ``glob``, ``percent-encoding``,
       ``backslash``, ``fragment``): when several apply, to one resource or
       to both, the one that comes first in ``UNKNOWN_CAUSES``. The
       precedence of ``UNKNOWN_CAUSES`` covers these only;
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
                          (letter case, Unicode normalization, the
                          characters some file systems ignore, and white
                          space or quotation marks around a segment); they
                          are one file on some file systems or under one
                          reading, and two files otherwise. Also two paths
                          that part at one such name in two spellings
                          (rule 8): one directory there, and two otherwise
    ``scheme``            two different path schemes (plain, ``repo://``,
                          ``git://``, ``git-unsupported://``, ``file://``),
                          the name of such a scheme and a colon with no
                          ``//`` (``file:a``, ``repo:a``), or a plain
                          path that shows another scheme behind a mark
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
   compared in lower case. ``file:path`` with no ``//`` is a file URI of the
   local host under one reading and a plain name with a colon under the
   other. It is taken as a ``file`` resource of the local host, and it is
   unknown, with cause ``scheme``, against every other resource of a path
   scheme: against the plain ``a.py`` and against ``file:///a.py`` alike.
   Two such resources conflict when both readings say so, and only then:
   the text after ``file:`` has none of the per-resource causes of rule 4,
   and the whole strings, split on ``/`` with empty and ``.`` segments
   dropped, are equal or one starts the other. ``file:src`` and
   ``file:src/a.py`` conflict, and so do ``file:docs/`` and ``file:docs``.
   ``file:a.py`` and ``file:b.py`` are unknown, and so are ``file:./a`` and
   ``file:a``, ``FILE:a`` and ``file:a``, ``file:/a`` and ``file:a``, which
   one reading joins and the other does not. The names of the other path
   schemes are read the same way: ``repo:src/a.py``, ``git:src/a.py`` and
   ``git-unsupported:src/a.py`` are a resource of that scheme with no scope
   under one reading and a plain name with a colon under the other, so each
   is unknown, with cause ``scheme``, against every other resource of a path
   scheme (``repo:src/a.py`` against the plain ``src/a.py``), and two of one
   scheme conflict as two ``file:`` resources do. No other word before a
   colon is read as a scheme: ``report:a`` is a plain name.
3. Different schemes: unknown when both are in ``PATH_SCHEMES`` (a plain path,
   ``repo``, ``git``, ``git-unsupported``, ``file``), disjoint otherwise.
   Aliases across other schemes are not inferred. One case is unknown all
   the same, with cause ``scheme``: a string that reads as a plain path only
   because white space, a quotation mark (``"``, ``'``, a backtick) or a
   control or format character comes before its scheme, against any
   resource of that scheme. ``"s3://bucket/key"`` and `` s3://bucket/key``
   are unknown against ``s3://bucket/key`` and against every other ``s3``
   resource. No other mark before a scheme is read.
4. ``git://`` paths are literal, as Git observed them: no fragment or query is
   cut and ``* ? [ ] { } % # \\`` and ``..`` are ordinary characters. Every
   other resource follows the general rules. With a scheme it is read as a
   URI: the text from the first ``#`` or ``?`` is dropped, before the scope
   of rule 5 is read, so ``repo://app?q=a/b`` is the root of scope ``app``.
   A plain path is read as a file path, where ``#`` is a legal character:
   nothing is dropped, and a ``#`` makes the pair unknown. Then a ``..``
   segment, a glob character, ``%`` or a backslash makes the pair unknown,
   and so does ``file:`` with no ``//`` (rule 2), which comes first.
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
   - drops control and format characters (Unicode categories ``Cc`` and
     ``Cf``): a tab, a line break, zero-width characters and the code points
     HFS+ ignores;
   - drops white space at both ends, a no-break space included, and
     trailing dots and spaces, as NTFS does. White space inside a segment
     stays;
   - drops quotation marks (``"``, ``'`` and a backtick) at both ends, with
     the white space and dots between them and the name. A writer that
     quotes a path, in a shell or in Markdown, leaves them there, so
     ``"src/a.py"`` and ``src/`a.py`.`` are unknown against ``src/a.py``.
     A mark inside a name stays;
   - drops the closing punctuation ``,``, ``;`` and ``)`` after a closing
     quotation mark, with the dots and white space among it, and then that
     mark: an item of a list or a quotation in a sentence. ``"src/a.py",``
     and `` `src/a.py`, `` are unknown against ``src/a.py``. The same
     punctuation with no mark before it stays (``a.py,``). No other
     decoration is read: see Known limits.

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
     the white space and quotation marks around it are gone (``..\u200c``,
     ``\uff0e\uff0e``, ``\u2025``, ``..:s``, ``"..``, ``"..",``, and a
     literal ``..`` in a ``git://`` path) makes the folded
     path the root of its scope: the path may name anything there, so it is
     unknown against every path of the same scheme and scope.

8. Two paths that rule 7 leaves disjoint are unknown, with cause
   ``case-or-unicode``, when they part at one name in two spellings: from
   the first segments that differ, both go on with the same folded name.
   ``Lib/a.txt`` and ``lib/b.txt`` are two files in one directory on a file
   system that ignores letter case and in two directories elsewhere, so the
   strings do not say whether the two writers share a directory entry. Two
   paths under one spelling (``lib/a.txt`` and ``lib/b.txt``) are disjoint.
   The folded name is read as in rule 7, in the direction that joins more
   paths: ``a\uff0fb`` goes on with the name ``a``, so it is unknown against
   ``a/c``, and so is ``"src/a.py",`` against ``src/b.py``, whose first
   segments are ``"src`` and ``src``.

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
  a conflict;
- any decoration of a path that the rules do not name. A note after the path
  and a space (``a.py (lines 1-3)``), punctuation after it with no closing
  quotation mark before it (``a.py,``, ``a.py;``, ``a.py)``), brackets or
  quotation marks of another kind around it (``(a.py)``, ``<a.py>``,
  typographic quotes), a revision or version mark (``a.py@v2``,
  ``a.py;1``), a variable or a home-directory mark (``$HOME/a.py``,
  ``~/a.py``) and a quotation mark that is not at the end of a segment are
  all part of the name: such a path against the plain path is disjoint;
- a resource of a scheme outside ``PATH_SCHEMES`` with any other mark before
  its scheme (``(s3://b/k)``, ``<s3://b/k>``, ``see s3://b/k``), with a mark or an
  invisible character inside or right after the scheme name, or with a
  scheme name that only compatibility normalization shows: it is a plain
  path, disjoint from the resources of that scheme.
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
# The order is the precedence of the per-resource causes only: ``scheme`` of a ``file:``
# resource with no ``//``, then the causes from ``parent-segment`` on. ``compare`` decides two
# different schemes before them and the other three causes after them.
UNKNOWN_CAUSES = ("case-or-unicode", "scheme", "authority", "absolute-path",
                  "parent-segment", "glob", "percent-encoding", "backslash", "fragment")
CAUSES = CONFLICT_CAUSES + DISJOINT_CAUSES + UNKNOWN_CAUSES

LITERAL_SCHEMES = frozenset({"git"})
SCOPED_SCHEMES = frozenset({"repo", "git", "git-unsupported", "file"})
# ``None`` is a plain path with no scheme.
PATH_SCHEMES = frozenset({None, "repo", "git", "git-unsupported", "file"})

_SCHEME = re.compile(r"^([A-Za-z][A-Za-z0-9+.-]*)://")
# The name of a path scheme and a colon with no ``//`` after it (rule 2).
_BARE = re.compile(r"^(file|repo|git|git-unsupported):", re.IGNORECASE)
_GLOB = frozenset("*?[]{}")
# Control and format characters: never a visible part of a name. The code points HFS+ ignores
# (the set Git's core.protectHFS checks) are among them.
_INVISIBLE = ("Cc", "Cf")
# Marks a writer puts around a path and that are seldom part of a name.
_QUOTES = "\"'`"
# Dropped from the end of a name: the dots and spaces NTFS drops, and those marks.
_TRAILING = ". " + _QUOTES
# Punctuation that closes a quotation, dropped after a closing mark. A ``:`` is cut before.
_CLOSING = ",;)"
_CLOSING_SET = frozenset(_CLOSING)


def _normalized(segment: str) -> str:
    """Compatibility and case form of a segment, without control and format characters.

    The result can hold ``/``, ``:`` and dots that the segment did not: normalization writes
    ``\uff0f``, ``\uff1a``, ``\uff0e`` and ``\u2025`` that way.
    """
    text = unicodedata.normalize("NFKC", unicodedata.normalize("NFKD", segment).upper().casefold())
    if not text.isascii() or not text.isprintable():
        text = "".join(character for character in text if unicodedata.category(character) not in _INVISIBLE)
    return text


def _closed(name: str) -> str:
    """``name`` up to the quotation mark that closes it, when only closing punctuation follows.

    ``a.py",`` gives ``a.py"``; a name with no such mark, or with none of that punctuation after
    it, is returned as it is.
    """
    end = len(name)
    while end and (name[end - 1] in _CLOSING or name[end - 1] in ". " or name[end - 1].isspace()):
        end -= 1
    return name[:end] if end and name[end - 1] in _QUOTES and _CLOSING_SET & set(name[end:]) else name


def _stripped(name: str, trailing: str) -> str:
    """A name without the marks around it: quotation marks and white space at the start, those
    and the characters of ``trailing`` at the end, and closing punctuation after a closing mark."""
    while True:
        while name and (name[-1] in _QUOTES or name[-1] in trailing or name[-1].isspace()):
            name = name[:-1]
        while name and (name[0] in _QUOTES or name[0].isspace()):
            name = name[1:]
        closed = _closed(name)
        if closed == name:
            return name
        name = closed


def _bare(name: str) -> str:
    """A name without the white space and the quotation marks around it."""
    return _stripped(name, "")


def _name(piece: str) -> str:
    """The folded name of one piece of a normalized segment; empty when nothing is left."""
    return _stripped(piece.split(":", 1)[0], _TRAILING)


def _fold(segment: str) -> str:
    """One form for the segments that some file system reads as the same name (rule 7).

    The result is empty for a segment that such a file system drops, and it can hold a ``/``
    that normalization produced. It is the form of one name, not of a path: two paths are
    compared through ``_fold_path``, which splits on that ``/`` and reads ``..`` as rule 7 says.
    """
    return _name(_normalized(segment))


def _fold_path(segments: list[str]) -> list[str]:
    """The folded segments of a path (rule 7): none is empty and none holds a ``/``.

    The empty list is the root of the scope. It is returned for a path with no segment left
    and for a path with a piece that reads as ``..``.
    """
    pieces = [normalized.split("/") for normalized in map(_normalized, segments)]
    if any(_bare(piece.split(":", 1)[0]) == ".." for split in pieces for piece in split):
        return []
    folded = []
    for split in pieces:
        for piece in split:
            name = _name(piece)
            if name:
                folded.append(name)
            if ":" in piece and len(split) > 1:
                return folded
    return folded


def _first_names(segments: list[str]) -> list[str | None]:
    """For each position, the first folded name of the path from that segment on (rule 8).

    Item ``i`` is ``_fold_path(segments[i:])[0]``, or ``None`` when that list is empty. One pass
    from the end, so the work grows with the length of the path and not with its square.
    """
    names: list[str | None] = [None] * len(segments)
    following = None
    for position in range(len(segments) - 1, -1, -1):
        pieces = _normalized(segments[position]).split("/")
        if any(_bare(piece.split(":", 1)[0]) == ".." for piece in pieces):
            break  # from here back every rest of the path reads as the root
        first, ended = None, False
        for piece in pieces:
            first = _name(piece)
            ended = ":" in piece and len(pieces) > 1
            if first or ended:
                break
        following = names[position] = first or (None if ended else following)
    return names


def _respelled(left: list[str], right: list[str]) -> bool:
    """Whether two paths part at one folded name in two spellings (rule 8).

    True when, from the first segments that differ, both paths go on with the same folded name:
    on a file system that folds names they go through one directory, and elsewhere through two.
    """
    shared = 0
    while shared < min(len(left), len(right)) and left[shared] == right[shared]:
        shared += 1
    if shared == len(left) or shared == len(right):
        return False
    first = _fold_path(left[shared:])[:1]
    return bool(first) and first == _fold_path(right[shared:])[:1]


def _doubt(rest: str) -> str | None:
    """The first per-resource cause, in the order of ``UNKNOWN_CAUSES``, that a path text has."""
    if ".." in rest.split("/"):
        return "parent-segment"
    if _GLOB & set(rest):
        return "glob"
    if "%" in rest:
        return "percent-encoding"
    if "\\" in rest:
        return "backslash"
    if "#" in rest:
        return "fragment"
    return None


def _literal(resource: str) -> list[str] | None:
    """The segments of a resource like ``file:`` with no ``//``, read as a plain name (rule 2).

    ``None`` when the text after the colon has a per-resource cause of its own. Two such lists
    that are equal or where one starts the other are one path, or one inside the other, under
    the URI reading too: the first segment holds the scheme name as it is written and the text
    up to the first ``/``.
    """
    if _doubt(resource.partition(":")[2]):
        return None
    return [segment for segment in resource.split("/") if segment not in ("", ".")]


def _veiled(resource: str) -> str | None:
    """The scheme a plain path shows once the marks before it are gone (rule 3); else ``None``.

    The marks are white space, quotation marks and control and format characters. ``"s3://b/k"``
    gives ``s3``; a resource that starts with its scheme, and a plain path with none, give ``None``.
    """
    if "://" not in resource:
        return None
    start = 0
    while start < len(resource) and (resource[start] in _QUOTES or resource[start].isspace()
                                     or unicodedata.category(resource[start]) in _INVISIBLE):
        start += 1
    match = _SCHEME.match(resource[start:]) if start else None
    return match.group(1).lower() if match else None


def _parse(resource: str) -> tuple[str | None, str | None, bool, list[str], str | None]:
    """Scheme, scope, absolute flag, segments and the cause that makes the path ambiguous."""
    match = _SCHEME.match(resource)
    scheme = match.group(1).lower() if match else None
    rest = resource[match.end():] if match else resource
    if scheme is not None and scheme not in LITERAL_SCHEMES:
        # A URI: the query and the fragment end the path, and the scope when it has no path.
        rest = re.split("[#?]", rest, maxsplit=1)[0]
    scope = None
    ambiguous = None
    bare = None if match else _BARE.match(resource)
    if bare:
        # A resource of that scheme with no scope, or a plain name with a colon: the string does not say.
        scheme, scope, rest, ambiguous = bare.group(1).lower(), "", resource[bare.end():], "scheme"
    elif scheme in SCOPED_SCHEMES:
        scope, _, rest = rest.partition("/")
        if scheme == "file" and scope.lower() == "localhost":
            scope = ""
    if scheme not in LITERAL_SCHEMES and not ambiguous:
        ambiguous = _doubt(rest)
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
        if (left_scheme is None and _veiled(left) == right_scheme
                or right_scheme is None and _veiled(right) == left_scheme):
            return UNKNOWN, "scheme"
        return DISJOINT, "distinct"
    if left_ambiguous == right_ambiguous == "scheme":
        # Two resources like ``file:`` with no ``//``: a conflict when both readings give one.
        names = _literal(left), _literal(right)
        if None not in names and _contains(*names):
            return CONFLICT, "equal" if names[0] == names[1] else "contains"
    ambiguous = [cause for cause in (left_ambiguous, right_ambiguous) if cause]
    if ambiguous:
        return UNKNOWN, min(ambiguous, key=UNKNOWN_CAUSES.index)
    if left_scope != right_scope:
        return UNKNOWN, "authority"
    if left_absolute != right_absolute:
        return UNKNOWN, "absolute-path"
    if _contains(left_segments, right_segments):
        return CONFLICT, "equal" if left_segments == right_segments else "contains"
    if _contains(_fold_path(left_segments), _fold_path(right_segments)) or _respelled(left_segments, right_segments):
        return UNKNOWN, "case-or-unicode"
    return DISJOINT, "distinct"


def overlap(left: str, right: str) -> str:
    """``CONFLICT``, ``DISJOINT`` or ``UNKNOWN`` for two effect resources."""
    return compare(left, right)[0]
