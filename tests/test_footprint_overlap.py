# SPDX-License-Identifier: AGPL-3.0-only
"""Overlap of two effect resources: every listed spelling, and never a doubtful disjoint."""

from __future__ import annotations

import unittest

from agent_braid import footprint_overlap
from agent_braid.footprint_overlap import CONFLICT, DISJOINT, UNKNOWN, compare, overlap

GIT = "git://" + "a" * 64 + "/"
UNSUPPORTED = "git-unsupported://" + "a" * 64 + "/"

# (left, right, decision, cause)
CASES = (
    # Equality and spelling of the same path.
    ("src/a.py", "src/a.py", CONFLICT, "equal"),
    ("./src/a.py", "src/a.py", CONFLICT, "equal"),
    ("src//a.py", "src/./a.py", CONFLICT, "equal"),
    ("src/", "src", CONFLICT, "equal"),
    ("repo://app/docs/a.md#intro", "repo://app/docs/a.md", CONFLICT, "equal"),
    ("repo://app//a", "repo://app/a", CONFLICT, "equal"),
    ("file://localhost/srv/a.py", "file:///srv/a.py", CONFLICT, "equal"),
    ("FILE://LocalHost/srv/a.py", "file:///srv/a.py", CONFLICT, "equal"),
    ("repo://app/src/a.py", "repo://app/./src/a.py/", CONFLICT, "equal"),
    ("repo://app/a.md?rev=1", "repo://app/a.md?rev=2", CONFLICT, "equal"),
    ("REPO://app/a.md", "repo://app/a.md", CONFLICT, "equal"),
    # A query or fragment is cut before the scope is read, so it never becomes part of the scope.
    ("repo://app?q=a/b", "repo://app?q=a/c", CONFLICT, "equal"),
    ("repo://app?q=a/b", "repo://app", CONFLICT, "equal"),
    ("file://localhost?x=1/a", "file:///", CONFLICT, "equal"),
    ("*.py", "*.py", CONFLICT, "equal"),
    # Containment: a file against a directory above it.
    ("src", "src/a.py", CONFLICT, "contains"),
    ("src/auth/", "src/auth/login/form.py", CONFLICT, "contains"),
    (".", "src/a.py", CONFLICT, "contains"),
    ("repo://app", "repo://app/src/a.py", CONFLICT, "contains"),
    ("repo://app#f", "repo://app/a", CONFLICT, "contains"),
    ("repo://app?q=a/b", "repo://app/a/c", CONFLICT, "contains"),
    ("tool://search?q=a/b", "tool://search/web", CONFLICT, "contains"),
    ("/srv/app", "/srv/app/a.py", CONFLICT, "contains"),
    ("tool://search", "tool://search/web", CONFLICT, "contains"),
    ("file://localhost/srv", "file:///srv/a.py", CONFLICT, "contains"),
    (UNSUPPORTED + "docs?operation=one", UNSUPPORTED + "docs/a.md?operation=two", CONFLICT, "contains"),
    (GIT + "docs", GIT + "docs/guide.md", CONFLICT, "contains"),
    # Distinct paths.
    ("src/a.py", "src/b.py", DISJOINT, "distinct"),
    ("src", "src2/a.py", DISJOINT, "distinct"),
    ("src/a.py", "src/a.pyc", DISJOINT, "distinct"),
    ("a..b", "a", DISJOINT, "distinct"),
    (".env", "env", DISJOINT, "distinct"),
    ("a..b/c", "a/c", DISJOINT, "distinct"),
    ("x!", "y", DISJOINT, "distinct"),
    ("file:///srv/a.py", "file:///srv/b.py", DISJOINT, "distinct"),
    ("repo://app/src/a.py", "repo://app/tests/a.py", DISJOINT, "distinct"),
    ("tool://search", "tool://fetch", DISJOINT, "distinct"),
    ("tool://search", "db://search", DISJOINT, "distinct"),
    ("tool://search", "search", DISJOINT, "distinct"),
    (GIT + "docs/a.md", GIT + "docs/b.md", DISJOINT, "distinct"),
    # Case and Unicode normalization: one file on some file systems, two on others.
    ("Foo.txt", "foo.txt", UNKNOWN, "case-or-unicode"),
    ("Docs", "docs/guide.md", UNKNOWN, "case-or-unicode"),
    ("caf\u00e9.md", "cafe\u0301.md", UNKNOWN, "case-or-unicode"),
    ("stra\u00dfe.md", "STRASSE.md", UNKNOWN, "case-or-unicode"),
    (GIT + "Foo.txt", GIT + "foo.txt", UNKNOWN, "case-or-unicode"),
    (GIT + "caf\u00e9", GIT + "cafe\u0301/menu.md", UNKNOWN, "case-or-unicode"),
    # The same letter under upper-casing only: dotless i against I and i.
    ("\u0131.txt", "I.txt", UNKNOWN, "case-or-unicode"),
    ("\u0131.txt", "i.txt", UNKNOWN, "case-or-unicode"),
    # Compatibility forms, code points HFS+ ignores, and NTFS trailing characters and streams.
    ("\uff21.txt", "A.txt", UNKNOWN, "case-or-unicode"),
    (".g\u200cit/config", ".git/config", UNKNOWN, "case-or-unicode"),
    (GIT + ".g\u200cit/config", GIT + ".git/config", UNKNOWN, "case-or-unicode"),
    ("a\ufeff/b", "a", UNKNOWN, "case-or-unicode"),
    ("a.", "a", UNKNOWN, "case-or-unicode"),
    ("a ", "a", UNKNOWN, "case-or-unicode"),
    ("a. .", "a/b", UNKNOWN, "case-or-unicode"),
    ("a/b:stream", "a/b", UNKNOWN, "case-or-unicode"),
    (GIT + "a/b:stream", GIT + "a/b:other", UNKNOWN, "case-or-unicode"),
    # White space at the ends of a segment, and control and format characters anywhere in it.
    (" src/a.py", "src/a.py", UNKNOWN, "case-or-unicode"),
    ("src/ a.py", "src/a.py", UNKNOWN, "case-or-unicode"),
    ("src/a.py\n", "src/a.py", UNKNOWN, "case-or-unicode"),
    ("\tsrc", "src/a.py", UNKNOWN, "case-or-unicode"),
    ("src/a.py\u00a0", "src/a.py", UNKNOWN, "case-or-unicode"),
    ("src/a\u200b.py", "src/a.py", UNKNOWN, "case-or-unicode"),
    ("src/a\u00ad.py", "src/a.py", UNKNOWN, "case-or-unicode"),
    (GIT + " a.py", GIT + "a.py", UNKNOWN, "case-or-unicode"),
    ("a b.py", "ab.py", DISJOINT, "distinct"),
    # Quotation marks around a segment: a writer that quotes a path leaves them there.
    ('"src/a.py"', "src/a.py", UNKNOWN, "case-or-unicode"),
    ("'src/a.py'", "src", UNKNOWN, "case-or-unicode"),
    ("`src/a.py`", "src/a.py", UNKNOWN, "case-or-unicode"),
    ("src/`a.py`.", "src/a.py", UNKNOWN, "case-or-unicode"),
    ('src/"a.py" ', "src/A.py", UNKNOWN, "case-or-unicode"),
    ('"src"/a.py', "src/b.py/c", UNKNOWN, "case-or-unicode"),  # one directory under one reading, two under the other
    ('"src', "src/a.py", UNKNOWN, "case-or-unicode"),
    ('"../a.py"', "b.py", UNKNOWN, "case-or-unicode"),
    ("a/\"\"/b", "a/b", UNKNOWN, "case-or-unicode"),
    (GIT + '"a.py"', GIT + "a.py", UNKNOWN, "case-or-unicode"),
    ("repo://app/`a.py`", "repo://app/a.py", UNKNOWN, "case-or-unicode"),
    ('"a.py"', '"a.py"/b', CONFLICT, "contains"),
    ('"a.py"', "b.py", DISJOINT, "distinct"),
    # Closing punctuation after a closing mark goes with it: an item of a list, a quotation in prose.
    ('"src/a.py",', "src/a.py", UNKNOWN, "case-or-unicode"),
    ("`src/a.py`,", "src/a.py", UNKNOWN, "case-or-unicode"),
    ("'src/a.py';", "src/a.py", UNKNOWN, "case-or-unicode"),
    ('("src/a.py")', '"src/a.py', DISJOINT, "distinct"),
    ('src/"a.py").', "src/a.py", UNKNOWN, "case-or-unicode"),
    ('src/"a.py", ', "src/a.py", UNKNOWN, "case-or-unicode"),
    ('"src",/a.py', "src/a.py", UNKNOWN, "case-or-unicode"),
    ('src/"a.py",;),', "src/a.py/b", UNKNOWN, "case-or-unicode"),
    ('src/a.py",', 'src/a.py",.', UNKNOWN, "case-or-unicode"),
    (GIT + "`a.py`,", GIT + "a.py", UNKNOWN, "case-or-unicode"),
    ('"..",', "a", UNKNOWN, "case-or-unicode"),
    ('"src/a.py",', "src/b.py", UNKNOWN, "case-or-unicode"),
    # A resource of another scheme with white space, an invisible character or a quotation mark
    # before it reads as a plain path; it is never disjoint from the resources of that scheme.
    ('"s3://bucket/key"', "s3://bucket/key", UNKNOWN, "scheme"),
    (" s3://bucket/key", "s3://bucket/key", UNKNOWN, "scheme"),
    ("\u200bs3://bucket/key", "s3://bucket/key", UNKNOWN, "scheme"),
    ("\t`S3://bucket/key`", "s3://bucket/other", UNKNOWN, "scheme"),
    ("\ufeff'tool://search'", "TOOL://fetch", UNKNOWN, "scheme"),
    (' "s3://bucket/../key*', "s3://bucket/key", UNKNOWN, "scheme"),
    ('"s3://bucket/key"', " s3://bucket/key", UNKNOWN, "case-or-unicode"),
    ('"s3://bucket/key"', "gs://bucket/key", DISJOINT, "distinct"),
    ('"s3://bucket/key"', "src/a.py", DISJOINT, "distinct"),
    ("x s3://bucket/key", "s3://bucket/key", DISJOINT, "distinct"),
    # A mark inside a name is part of the name, and so is every other decoration (Known limits).
    ("it's.md", "its.md", DISJOINT, "distinct"),
    ("a.py,", "a.py", DISJOINT, "distinct"),
    ("a.py (lines 1-3)", "a.py", DISJOINT, "distinct"),
    ("(a.py)", "a.py", DISJOINT, "distinct"),
    ("a.py@v2", "a.py", DISJOINT, "distinct"),
    ("a.py;1", "a.py", DISJOINT, "distinct"),
    ("$HOME/a.py", "a.py", DISJOINT, "distinct"),
    ("~/a.py", "a.py", DISJOINT, "distinct"),
    ("\u201ca.py\u201d", "a.py", DISJOINT, "distinct"),
    # ``file:`` with no ``//``: a file URI of the local host or a plain name with a colon. Two of
    # them conflict when both readings say so; every other pair with a path scheme is unknown.
    ("file:a.py", "file:a.py", CONFLICT, "equal"),
    ("file:src", "file:src/a.py", CONFLICT, "contains"),
    ("file:docs/", "file:docs", CONFLICT, "equal"),
    ("file:a.py", "file:a.py/", CONFLICT, "equal"),
    ("file:/srv", "file:/srv//app/./a.py", CONFLICT, "contains"),
    ("file:./a", "file:./a/b", CONFLICT, "contains"),
    ("FILE:src", "FILE:src/a.py", CONFLICT, "contains"),
    ("file:a.py", "file:b.py", UNKNOWN, "scheme"),
    ("file:src/a.py", "file:src/b.py", UNKNOWN, "scheme"),
    # The name of any other path scheme with no // reads the same two ways.
    ("repo:src/cart.py", "src/cart.py", UNKNOWN, "scheme"),
    ("repo:src/cart.py", "repo://app/src/cart.py", UNKNOWN, "scheme"),
    ("REPO:src/cart.py", "docs/a.md", UNKNOWN, "scheme"),
    ("git:src/a.py", GIT + "src/a.py", UNKNOWN, "scheme"),
    ("git-unsupported:a.py", "a.py", UNKNOWN, "scheme"),
    ("repo:src", "repo:src/a.py", CONFLICT, "contains"),
    ("repo:src/a.py", "repo:src/b.py", UNKNOWN, "scheme"),
    ("repo:src/a.py", "file:src/a.py", UNKNOWN, "scheme"),
    ("report:src/a.py", "src/a.py", DISJOINT, "distinct"),
    # Two paths that part at one directory name in two spellings: one directory on some file systems.
    ("Lib/a.txt", "lib/b.txt", UNKNOWN, "case-or-unicode"),
    (GIT + "Lib/a.txt", GIT + "lib/b.txt", UNKNOWN, "case-or-unicode"),
    ("src/Lib/deep/a.txt", "src/lib/other/b.txt", UNKNOWN, "case-or-unicode"),
    ("src/caf\u00e9/a", "src/cafe\u0301/b", UNKNOWN, "case-or-unicode"),
    ("lib./a.txt", "lib/b.txt", UNKNOWN, "case-or-unicode"),
    ("lib/a.txt", "lib/b.txt", DISJOINT, "distinct"),
    ("Lib/a.txt", "Lib/b.txt", DISJOINT, "distinct"),
    ("Lib/a.txt", "libs/b.txt", DISJOINT, "distinct"),
    # One reading joins them and the other does not.
    ("FILE:a.py", "file:a.py", UNKNOWN, "scheme"),
    ("FILE:a.py", "file:./a.py", UNKNOWN, "scheme"),
    ("file:./a", "file:a", UNKNOWN, "scheme"),
    ("file:/a", "file:a", UNKNOWN, "scheme"),
    ("file:", "file:a", UNKNOWN, "scheme"),
    ("file:A", "file:a", UNKNOWN, "scheme"),
    # The text after ``file:`` is itself doubtful.
    ("file:a/../b", "file:a/../b/c", UNKNOWN, "scheme"),
    ("file:a*", "file:a*/b", UNKNOWN, "scheme"),
    ("file:a%20", "file:a%20/b", UNKNOWN, "scheme"),
    ("file:a\\b", "file:a\\b/c", UNKNOWN, "scheme"),
    ("file:a#x", "file:a#x/b", UNKNOWN, "scheme"),
    ("file:a?x", "file:a?x/b", UNKNOWN, "scheme"),
    ("file:/srv/a.py", "file:///srv/a.py", UNKNOWN, "scheme"),
    ("file:a.py", "file:///b.py", UNKNOWN, "scheme"),
    ("file:a.py", "a.py", UNKNOWN, "scheme"),
    ("file:a.py", "file", UNKNOWN, "scheme"),
    ("file:../a*", "file:b", UNKNOWN, "scheme"),
    ("file:a.py", "tool://search", DISJOINT, "distinct"),
    # A segment that folds to nothing is no segment on a file system that folds it away, so the
    # path may be the directory above it: never disjoint from what that directory contains.
    ("...", "a", UNKNOWN, "case-or-unicode"),
    (":a", "b", UNKNOWN, "case-or-unicode"),
    ("a/...", "a/b", UNKNOWN, "case-or-unicode"),
    ("a/ ", "a/b", UNKNOWN, "case-or-unicode"),
    ("a/.../b", "a/b", UNKNOWN, "case-or-unicode"),
    ("a/\u200c/b", "a/b", UNKNOWN, "case-or-unicode"),
    ("a/:stream/b", "a/b/c", UNKNOWN, "case-or-unicode"),
    ("\u200c", "\u200d/b", UNKNOWN, "case-or-unicode"),
    (GIT + "a/...", GIT + "a/b", UNKNOWN, "case-or-unicode"),
    (GIT + "...", GIT + "a", UNKNOWN, "case-or-unicode"),
    # Compatibility normalization can turn one character into a separator (full-width solidus),
    # a stream mark (full-width colon) or dots: the pieces are compared as segments.
    ("a\uff0fb", "a/b", UNKNOWN, "case-or-unicode"),
    ("a\uff0f", "a", UNKNOWN, "case-or-unicode"),
    ("\uff0f", "a", UNKNOWN, "case-or-unicode"),
    (GIT + "a\uff0fb", GIT + "a/b", UNKNOWN, "case-or-unicode"),
    (GIT + "a\uff0f", GIT + "a", UNKNOWN, "case-or-unicode"),
    (GIT + "\uff0f", GIT + "a", UNKNOWN, "case-or-unicode"),
    ("a\uff0fb", "a\uff0fb/c", CONFLICT, "contains"),
    ("a\uff0fb\uff0f\uff0fc.", "a/b/c/d", UNKNOWN, "case-or-unicode"),
    ("a.\uff0fb", "a/b", UNKNOWN, "case-or-unicode"),
    ("a\uff0f.\uff0fb", "a/b", UNKNOWN, "case-or-unicode"),
    ("a\uff0fb", "a/c", UNKNOWN, "case-or-unicode"),  # the directory a, written inside one segment and as one
    ("a\uff0fb", "c", DISJOINT, "distinct"),
    # A stream mark in a segment that also holds such a separator: the path ends at the name
    # before the mark, so neither reading of the rest can make a pair disjoint.
    ("a:s\uff0fb/c", "a/c/d", UNKNOWN, "case-or-unicode"),
    ("a:s\uff0fb/c", "a/b/c", UNKNOWN, "case-or-unicode"),
    ("a\uff1as\uff0fb", "a/c", UNKNOWN, "case-or-unicode"),
    ("x\uff0fa:s\uff0fb", "x/a/c", UNKNOWN, "case-or-unicode"),
    ("x\uff0fa:s\uff0fb", "x/c", UNKNOWN, "case-or-unicode"),
    ("a\uff1as/c", "a/c", UNKNOWN, "case-or-unicode"),
    ("a\uff1as/c", "a/d", UNKNOWN, "case-or-unicode"),
    # A segment that folds to ".." before its trailing dots are dropped may name anything in its scope.
    ("..\u200c", "a", UNKNOWN, "case-or-unicode"),
    ("\uff0e\uff0e", "a", UNKNOWN, "case-or-unicode"),
    ("\u2025", "a", UNKNOWN, "case-or-unicode"),
    ("..:s", "a", UNKNOWN, "case-or-unicode"),
    (".. ", "a", UNKNOWN, "case-or-unicode"),
    ("x/y/\u2025/z", "q/r", UNKNOWN, "case-or-unicode"),
    ("x\uff0f\uff0e\uff0e\uff0fz", "q", UNKNOWN, "case-or-unicode"),
    ("x:s\uff0f\u2025", "q", UNKNOWN, "case-or-unicode"),
    (GIT + "..\u200c", GIT + "a", UNKNOWN, "case-or-unicode"),
    (GIT + "\uff0e\uff0e", GIT + "a", UNKNOWN, "case-or-unicode"),
    (GIT + "\u2025", GIT + "a", UNKNOWN, "case-or-unicode"),
    (GIT + "..:s", GIT + "a", UNKNOWN, "case-or-unicode"),
    (GIT + "x/../y", GIT + "q", UNKNOWN, "case-or-unicode"),
    (GIT + "x/\u2025", "git://" + "b" * 64 + "/q", UNKNOWN, "authority"),
    # The exact comparison is unchanged: such a segment still tells two paths apart from a third.
    ("a/.../b", "a/.../b/c", CONFLICT, "contains"),
    ("a/.../b", "c/b", DISJOINT, "distinct"),
    ("a/...", "b/...", DISJOINT, "distinct"),
    # Parent segments.
    ("src/../a.py", "a.py", UNKNOWN, "parent-segment"),
    ("../a.py", "b.py", UNKNOWN, "parent-segment"),
    # Globs.
    ("src/*.py", "src/a.py", UNKNOWN, "glob"),
    ("src/*.py", "docs/a.md", UNKNOWN, "glob"),
    ("src/a?.py", "src/ab.py", UNKNOWN, "glob"),
    ("src/[ab].py", "src/a.py", UNKNOWN, "glob"),
    ("src/{a,b}.py", "src/a.py", UNKNOWN, "glob"),
    ("x]", "y", UNKNOWN, "glob"),
    ("x}", "y", UNKNOWN, "glob"),
    (UNSUPPORTED + "docs/*.md?operation=one", UNSUPPORTED + "src/a.py?operation=two", UNKNOWN, "glob"),
    # Percent escapes and backslashes.
    ("src/a%20b.py", "src/a b.py", UNKNOWN, "percent-encoding"),
    ("a%2Fb", "a/b", UNKNOWN, "percent-encoding"),
    ("src\\a.py", "src/a.py", UNKNOWN, "backslash"),
    # A number sign in a plain path: a fragment mark or part of a file name.
    ("docs/a.md#intro", "docs/a.md", UNKNOWN, "fragment"),
    ("#x", "b", UNKNOWN, "fragment"),
    ("c#/x.cs", "c/y.cs", UNKNOWN, "fragment"),
    ("notes#1", "notes#2", UNKNOWN, "fragment"),
    # Two ambiguities: the cause is the first in UNKNOWN_CAUSES, whichever side has it.
    ("a\\b", "c*", UNKNOWN, "glob"),
    ("../a%20b", "c\\d#e", UNKNOWN, "parent-segment"),
    ("a%20b#c", "d\\e", UNKNOWN, "percent-encoding"),
    ("a\\b#c", "d#e", UNKNOWN, "backslash"),
    # That precedence covers these per-resource causes only. Two schemes are decided before them;
    # scope, absolute path and folding after them.
    ("repo://app/../a", "b*", UNKNOWN, "scheme"),
    ("repo://app/a*", "repo://other/b", UNKNOWN, "glob"),
    ("repo://app#f/x", "repo://other/b", UNKNOWN, "authority"),
    ("/a\\b", "c", UNKNOWN, "backslash"),
    ("/A*", "a", UNKNOWN, "glob"),
    ("A%20", "a%20", UNKNOWN, "percent-encoding"),
    # Schemes and scopes.
    ("repo://app/src/a.py", "src/a.py", UNKNOWN, "scheme"),
    ("repo://app/src/a.py", GIT + "src/a.py", UNKNOWN, "scheme"),
    ("file:///srv/app/a.py", "/srv/app/a.py", UNKNOWN, "scheme"),
    (GIT + "docs", "docs/guide.md", UNKNOWN, "scheme"),
    ("git-unsupported://" + "a" * 64 + "/docs?operation=one", GIT + "docs/guide.md", UNKNOWN, "scheme"),
    ("repo://app/src/a.py", "repo://other/src/a.py", UNKNOWN, "authority"),
    ("repo://app/src/a.py", "repo://other/tests/b.py", UNKNOWN, "authority"),
    ("git://" + "b" * 64 + "/a.py", GIT + "a.py", UNKNOWN, "authority"),
    ("git-unsupported://" + "b" * 64 + "/a.py?operation=one", UNSUPPORTED + "b.py?operation=two", UNKNOWN, "authority"),
    ("file://one.example/srv/a.py", "file:///srv/a.py", UNKNOWN, "authority"),
    ("file://one.example/srv/a.py", "file://two.example/srv/b.py", UNKNOWN, "authority"),
    ("/src/a.py", "src/a.py", UNKNOWN, "absolute-path"),
    ("/src/a.py", "docs/a.md", UNKNOWN, "absolute-path"),
)

# Git paths are literal: these characters are part of the file name.
GIT_LITERAL = (
    ("docs/[id].md", "docs/i.md", DISJOINT),
    ("docs/*.md", "docs/a.md", DISJOINT),
    ("a%2Fb", "a/b", DISJOINT),
    ("notes#1", "notes", DISJOINT),
    ("notes#1", "notes#2", DISJOINT),
    ("what?.md", "what", DISJOINT),
    ("a\\b", "a/b", DISJOINT),
    ("pages/[id]", "pages/[id]/index.tsx", CONFLICT),
    ("100%/a", "100%", CONFLICT),
)


class FootprintOverlapTests(unittest.TestCase):
    def test_every_case_has_its_decision_and_cause_in_both_orders(self):
        for left, right, decision, cause in CASES:
            with self.subTest(left=left, right=right):
                self.assertEqual(compare(left, right), (decision, cause))
                self.assertEqual(compare(right, left), (decision, cause))
                self.assertEqual(overlap(left, right), decision)

    def test_git_paths_are_literal(self):
        for left, right, decision in GIT_LITERAL:
            with self.subTest(left=left, right=right):
                self.assertEqual(overlap(GIT + left, GIT + right), decision)
                self.assertEqual(overlap(GIT + right, GIT + left), decision)

    def test_the_same_spellings_outside_git_are_never_disjoint(self):
        for left, right, _ in GIT_LITERAL:
            with self.subTest(left=left, right=right):
                self.assertNotEqual(overlap(left, right), DISJOINT)
                self.assertNotEqual(overlap("repo://app/" + left, "repo://app/" + right), DISJOINT)

    def test_causes_come_from_the_closed_vocabulary_of_their_decision(self):
        causes = {CONFLICT: footprint_overlap.CONFLICT_CAUSES, DISJOINT: footprint_overlap.DISJOINT_CAUSES,
                  UNKNOWN: footprint_overlap.UNKNOWN_CAUSES}
        seen = set()
        for left, right, decision, cause in CASES:
            self.assertIn(cause, causes[decision])
            seen.add(cause)
        self.assertEqual(seen, set(footprint_overlap.CAUSES))
        self.assertEqual(set(footprint_overlap.DECISIONS), set(causes))

    def test_a_doubtful_pair_is_never_disjoint(self):
        # Every pair below names the same file under some reading of the two strings.
        same = ("src/a.py", "./src/a.py", "src//a.py", "src/a.py/", "SRC/A.PY", "src/a.py#L1", "src/x/../a.py",
                "src/*.py", "src/a%2Epy", "src\\a.py", "/src/a.py", "repo://app/src/a.py", "src", "src/", ".",
                GIT + "src/a.py", GIT + "src", GIT + "SRC/a.py", "file:///src/a.py", "file://localhost/src/a.py",
                "file://LOCALHOST/SRC/A.PY", "src/a.py.", "src/a.py ", "src/a.py:stream", "s\u200crc/a.py",
                "\uff53rc/a.py", " src/a.py", "src/a.py\n", "src/\u200ba.py", "src/a.py:12", "src/a.py::name",
                "file:src/a.py", "src/#a.py#", "src#/a.py", UNSUPPORTED + "src/a.py?operation=one",
                UNSUPPORTED + "src?operation=two", GIT + "src/a.py.", GIT + "src/a.py:stream")
        for left in same:
            for right in same:
                with self.subTest(left=left, right=right):
                    self.assertNotEqual(overlap(left, right), DISJOINT)

    def test_the_cause_of_two_ambiguous_resources_follows_one_precedence(self):
        ambiguous = {"parent-segment": "../a", "glob": "b*", "percent-encoding": "c%20", "backslash": "d\\e",
                     "fragment": "f#g"}
        order = [cause for cause in footprint_overlap.UNKNOWN_CAUSES if cause in ambiguous]
        self.assertEqual(len(order), len(ambiguous))
        for first in order:
            for second in order:
                expected = (UNKNOWN, min(first, second, key=order.index))
                with self.subTest(first=first, second=second):
                    # One resource with both, and one resource with each.
                    both = ambiguous[first] + "/" + ambiguous[second]
                    self.assertEqual(compare(both, "plain"), expected)
                    self.assertEqual(compare("plain", both), expected)
                    if first != second:
                        self.assertEqual(compare(ambiguous[first], ambiguous[second]), expected)

    def test_folding_joins_every_case_and_normalization_form_of_a_letter(self):
        import unicodedata
        fold = footprint_overlap._fold
        for point in (*range(0x80, 0x3000), *range(0xA640, 0xAC00), *range(0xF900, 0x10000), *range(0x10400, 0x11000),
                      *range(0x1D400, 0x1F200)):
            letter = chr(point)
            forms = {letter.upper(), letter.lower(), letter.casefold(),
                     *(unicodedata.normalize(form, letter) for form in ("NFC", "NFD", "NFKC", "NFKD"))}
            for form in forms:
                if fold("a" + form) != fold("a" + letter):
                    self.fail(f"U+{point:04X} folds apart from {form!r}")

    def test_every_code_point_hfs_ignores_is_folded_away_and_its_neighbours_are_not(self):
        # The first and last code point of each range, and the code points next to them.
        # They are format characters, and every control and format character is folded away:
        # U+200B and U+2069, next to two of the ranges, are format characters too.
        ignored = (0x200C, 0x200F, 0x202A, 0x202E, 0x206A, 0x206F, 0xFEFF, 0x200B, 0x2069, 0x0009, 0x00AD)
        kept = (0x2010, 0x2029, 0x202F, 0x2070, 0xFEFE, 0xFF00)
        for point in ignored:
            with self.subTest(point=f"U+{point:04X}"):
                self.assertEqual(compare(f".g{chr(point)}it/config", ".git/config"), (UNKNOWN, "case-or-unicode"))
                self.assertEqual(compare(GIT + f"a{chr(point)}", GIT + "a/b"), (UNKNOWN, "case-or-unicode"))
                self.assertEqual(compare(f"a/{chr(point)}", "a/b"), (UNKNOWN, "case-or-unicode"))
        for point in kept:
            with self.subTest(point=f"U+{point:04X}"):
                self.assertEqual(compare(f".g{chr(point)}it/config", ".git/config"), (DISJOINT, "distinct"))

    def test_a_segment_that_folds_to_nothing_never_makes_a_pair_disjoint(self):
        # Under the reading that drops the segment, every left path is "a", "a/b" or the root.
        empty = ("...", " ", ". .", "\u200c", "\u200f\u202a\u202e\u206a\u206f\ufeff", ":stream", ".:s", "\u200d. ")
        for name in empty:
            for left, right in ((f"a/{name}", "a/b"), (f"a/{name}/b", "a/b"), (name, "a"), (f"{name}/a", "a/b"),
                                (f"{name}/{name}", "a"), (f"a/{name}/{name}/b", "a/b/c")):
                for prefix in ("", "repo://app/", GIT):
                    with self.subTest(left=left, right=right, prefix=prefix):
                        if set(name) & set("%#?*[]{}\\") and prefix != GIT:
                            continue
                        self.assertEqual(compare(prefix + left, prefix + right), (UNKNOWN, "case-or-unicode"))
                        self.assertEqual(compare(prefix + right, prefix + left), (UNKNOWN, "case-or-unicode"))

    def test_a_separator_or_stream_mark_from_normalization_never_makes_a_pair_disjoint(self):
        # Writing "/" as U+FF0F or ":" as U+FF1A in either path of a pair that is not disjoint.
        import itertools
        import random
        rng = random.Random(20261224)
        alphabet = ["a", "b", "A", "/", "/", ":", ".", " ", "\u200c"]
        swap = {"/": "\uff0f", ":": "\uff1a", ".": "\uff0e"}
        checked = 0
        for _ in range(4000):
            left = "".join(rng.choice(alphabet) for _ in range(rng.randrange(1, 9)))
            right = "".join(rng.choice(alphabet) for _ in range(rng.randrange(1, 9)))
            if overlap(GIT + left, GIT + right) == DISJOINT:
                continue
            for text, other in ((left, right), (right, left)):
                places = [index for index, char in enumerate(text) if char in swap]
                for index in places:
                    changed = text[:index] + swap[text[index]] + text[index + 1:]
                    checked += 1
                    self.assertNotEqual(overlap(GIT + changed, GIT + other), DISJOINT, (changed, other))
                    self.assertNotEqual(overlap(GIT + other, GIT + changed), DISJOINT, (other, changed))
        self.assertGreater(checked, 2000)

    def test_the_first_name_of_every_rest_of_a_path_is_the_one_of_its_folded_form(self):
        # Rule 8 reads the name by which a path goes on; the index of the analyzer gets it in one pass.
        import random
        rng = random.Random(20261226)
        alphabet = ["a", "A", "b", "a.", "a:1", "...", " a", "\uff0f", "\u2025", "a\uff0fb", ":s\uff0fq", "..", "D:\uff0fx",
                    '"a"', "\u200c", "lib", "Lib"]
        for _ in range(5000):
            segments = [rng.choice(alphabet) for _ in range(rng.randrange(0, 7))]
            expected = [(footprint_overlap._fold_path(segments[start:])[:1] or [None])[0] for start in range(len(segments))]
            self.assertEqual(footprint_overlap._first_names(segments), expected, segments)

    def test_two_spellings_of_one_directory_are_never_disjoint_in_either_order_or_scheme(self):
        for one, other in (("Lib", "lib"), ("lib", "lib."), ("caf\u00e9", "cafe\u0301"), ("src", '"src'), ("a", "\uff41")):
            for prefix in ("", "repo://app/", GIT, "top/"):
                for left, right in ((f"{prefix}{one}/x.py", f"{prefix}{other}/y.py"),
                                    (f"{prefix}{one}/deep/x.py", f"{prefix}{other}/y.py")):
                    self.assertEqual(compare(left, right), (UNKNOWN, "case-or-unicode"), (left, right))
                    self.assertEqual(compare(right, left), (UNKNOWN, "case-or-unicode"), (left, right))
                self.assertEqual(overlap(f"{prefix}{one}/x.py", f"{prefix}{one}/y.py"), DISJOINT)

    def test_the_folded_path_has_no_separator_and_no_empty_segment(self):
        fold_path = footprint_overlap._fold_path
        self.assertEqual(fold_path(["a\uff0fb"]), ["a", "b"])
        self.assertEqual(fold_path(["a\uff0f", "\uff0f", "B."]), ["a", "b"])
        self.assertEqual(fold_path(["a:s", "c"]), ["a", "c"])
        self.assertEqual(fold_path(["x", "a:s\uff0fb", "c"]), ["x", "a"])
        self.assertEqual(fold_path(["x", ":s\uff0fb", "c"]), ["x"])
        self.assertEqual(fold_path(["x", "y", "\u2025", "z"]), [])
        self.assertEqual(fold_path(["x", "..."]), ["x"])
        for point in range(0x110000):
            for piece in fold_path(["a" + chr(point) + "b"]):
                if not piece or "/" in piece:
                    self.fail(f"U+{point:04X} leaves {piece!r} in a folded path")

    def test_the_fold_joins_every_pair_that_either_of_the_two_folds_it_replaced_joined(self):
        # The fold is the union of two earlier ones, copied here: one split a normalized segment
        # and read "..", the other dropped white space and control and format characters.
        import random
        import unicodedata
        from agent_braid.path_overlap import paths_overlap
        ignored = dict.fromkeys([*range(0x200C, 0x2010), *range(0x202A, 0x202F), *range(0x206A, 0x2070), 0xFEFF])

        def nfkc(segment):
            return unicodedata.normalize("NFKC", unicodedata.normalize("NFKD", segment).upper().casefold())

        def split_fold(segments):
            pieces = [nfkc(segment).translate(ignored).split("/") for segment in segments]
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

        def space_fold(segments):
            folded = []
            for segment in segments:
                text = nfkc(segment).split(":", 1)[0]
                text = "".join(char for char in text if unicodedata.category(char) not in ("Cc", "Cf"))
                folded.append(text.strip().rstrip(". "))
            return folded

        def joined(left, right):
            return not left or not right or paths_overlap("/".join(left), "/".join(right))

        rng = random.Random(20261224)
        atoms = ["a", "b", "A", "a.py", ":", ".", "..", " ", "\t", "\n", "\u00a0", "\u200b", "\u200c", "\u00ad",
                 "\ufeff", "\u2069", "\uff0f", "\uff1a", "\uff0e", "\u2025", "\uff21", "\u0131", "\u3000", "\u1680",
                 "\u2028", '"', "'", "`", "s"]

        def path():
            return ["".join(rng.choice(atoms) for _ in range(rng.randrange(1, 5))) for _ in range(rng.randrange(1, 4))]

        fold_path, earlier, later = footprint_overlap._fold_path, 0, 0
        for _ in range(60000):
            left = path()
            right = [("".join(char.swapcase() if rng.random() < 0.3 else char for char in segment)
                      + (rng.choice(atoms) if rng.random() < 0.3 else "")) for segment in left][:rng.randrange(1, 4)] \
                if rng.random() < 0.7 else path()
            now = joined(fold_path(left), fold_path(right))
            later += now
            if joined(split_fold(left), split_fold(right)) or joined(space_fold(left), space_fold(right)):
                earlier += 1
                self.assertTrue(now, (left, right))
        # Both sides of the property are well populated, and the new fold is not the trivial one.
        self.assertGreater(earlier, 10000)
        self.assertLess(later, 55000)

    def test_the_existing_prefix_rule_is_unchanged_for_plain_paths(self):
        from agent_braid.path_overlap import paths_overlap
        paths = ("src", "src/a.py", "src/a", "srcs", "docs/a.md", "docs")
        for left in paths:
            for right in paths:
                self.assertEqual(overlap(left, right) == CONFLICT, paths_overlap(left, right))
                self.assertIn(overlap(left, right), (CONFLICT, DISJOINT))


if __name__ == "__main__":
    unittest.main()
