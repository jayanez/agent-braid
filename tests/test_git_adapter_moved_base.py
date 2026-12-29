# SPDX-License-Identifier: AGPL-3.0-only

import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from jsonschema import Draft202012Validator

from agent_braid import analysis_reasons as reasons
from agent_braid import footprint_overlap, git_adapter, git_textual_merge
from agent_braid.git_adapter import InvalidGitAnalysis, analyze_git_with_provenance
from agent_braid.system_one_shadow import REASON_TABLE


ROOT = Path(__file__).resolve().parents[1]
SCHEMAS = ROOT / "schemas" / "0.1.0-alpha"
REPORT_SCHEMA = json.loads((SCHEMAS / "analysis-report.schema.json").read_text())
PROVENANCE_SCHEMA = json.loads((SCHEMAS / "git-analysis-provenance.schema.json").read_text())


class MovedBaseTests(unittest.TestCase):
    """main@1 holds x.txt, y.txt and z.txt; branches fork from it or from a later main."""

    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name).resolve()
        self.repo = self.root / "repo"
        self.repo.mkdir()
        self.git("init", "-q", "-b", "main")
        self.git("config", "user.name", "Agent Braid Test")
        self.git("config", "user.email", "test@example.invalid")
        for name in ("x.txt", "y.txt", "z.txt"):
            (self.repo / name).write_text(f"base {name}\n")
        self.git("add", ".")
        self.git("commit", "-q", "-m", "base")
        self.first = self.head()

    def tearDown(self):
        self.temporary.cleanup()

    def git(self, *args, cwd=None):
        return subprocess.run(["git", "-C", str(cwd or self.repo), *args], text=True,
                              capture_output=True, check=True).stdout

    def head(self):
        return self.git("rev-parse", "HEAD").strip()

    def commit(self, branch, path, content, start=None):
        """Commit one file on ``branch`` (created from ``start`` when given) and return to main."""
        if start is None:
            self.git("checkout", "-q", branch)
        else:
            self.git("checkout", "-q", "-b", branch, start)
        target = self.repo / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content)
        self.git("add", path)
        self.git("commit", "-q", "-m", f"{branch} {path}")
        commit = self.head()
        self.git("checkout", "-q", "main")
        return commit

    def request(self, left="left", right="right", base="main"):
        def source(value):
            return value if isinstance(value, dict) else {"kind": "commit", "revision": value}
        return {
            "gitAnalysisRequestVersion": "0.1.0-alpha", "repository": str(self.repo),
            "baseRevision": base,
            "operations": [
                {"instanceId": "left", "attemptId": "left-1", "source": source(left),
                 "dependencies": [], "uncertainPaths": []},
                {"instanceId": "right", "attemptId": "right-1", "source": source(right),
                 "dependencies": [], "uncertainPaths": []},
            ],
        }

    def analyze(self, request=None, **options):
        report, provenance = analyze_git_with_provenance(request or self.request(), **options)
        Draft202012Validator(REPORT_SCHEMA).validate(report)
        Draft202012Validator(PROVENANCE_SCHEMA).validate(provenance)
        self.assertFalse(report["executionAuthorization"])
        self.assertFalse(provenance["executionAuthorization"])
        for interaction in report["interactions"]:
            for sentence in interaction["reasons"]:
                self.assertIn(sentence, REASON_TABLE)
        counts = report["summary"]["classifications"]
        self.assertEqual(sum(counts.values()), len(report["interactions"]))
        for interaction in report["interactions"]:
            self.assertGreaterEqual(counts[interaction["classification"]], 1)
        self.assertNotIn(str(self.repo), json.dumps([report, provenance]))
        return report, provenance

    def pair(self, report):
        self.assertEqual(len(report["interactions"]), 1)
        return report["interactions"][0]

    # -- the default stays strict -------------------------------------------------

    def test_a_moved_base_is_refused_by_default_with_its_reason(self):
        self.commit("left", "x.txt", "left\n", self.first)
        self.commit("right", "y.txt", "right\n", self.first)
        self.commit("main", "z.txt", "main moved\n")
        with self.assertRaisesRegex(InvalidGitAnalysis, "not an ancestor") as caught:
            analyze_git_with_provenance(self.request())
        self.assertEqual(caught.exception.pointer, "/operations/0/source/revision")
        self.assertIn("moved-base", str(caught.exception))

    def test_default_output_carries_no_new_field(self):
        self.commit("left", "x.txt", "left\n", self.first)
        self.commit("right", "y.txt", "right\n", self.first)
        report, provenance = self.analyze()
        self.assertEqual(self.pair(report)["classification"], "independent-candidate")
        self.assertNotIn("textualMerge", self.pair(report))
        self.assertNotIn("textualMerge", provenance)
        for operation in provenance["operations"]:
            self.assertEqual(set(operation), {"instanceId", "resolvedSource", "snapshot", "changes",
                                              "uncertainPaths"})
        self.assertFalse(any(".gitattributes" in limit or "analysis only" in limit
                             for limit in report["limits"]))

    # -- moved base as an option ----------------------------------------------------

    def test_branches_behind_a_moved_base_are_classified_when_the_option_is_set(self):
        left = self.commit("left", "x.txt", "left\n", self.first)
        self.commit("right", "y.txt", "right\n", self.first)
        tip = self.commit("main", "z.txt", "main moved\n")
        report, provenance = self.analyze(allow_moved_base=True)
        self.assertEqual(self.pair(report)["classification"], "independent-candidate")
        self.assertEqual(provenance["baseCommit"], tip)
        operation = provenance["operations"][0]
        self.assertEqual(operation["resolvedSource"], left)
        self.assertEqual(operation["mergeBase"], self.first)
        self.assertEqual(operation["changes"], [{"status": "M", "path": "x.txt"}])
        self.assertEqual(operation["baseTextualMerge"], {"status": "clean"})
        self.assertTrue(any("analysis only" in limit for limit in report["limits"]))

    def test_base_changes_to_a_source_path_are_never_independent(self):
        # The reviewer's case: A forks at main@1 and edits x; main@2 edits x; B forks at main@2 and edits y.
        self.commit("left", "x.txt", "left\n", self.first)
        second = self.commit("main", "x.txt", "main\n")
        self.commit("right", "y.txt", "right\n", second)
        report, provenance = self.analyze(allow_moved_base=True)
        pair = self.pair(report)
        self.assertEqual(pair["classification"], "unknown")
        # The reasons that changed the class come before the path sentence they overrule.
        self.assertEqual(pair["reasons"][:2], [reasons.BASE_DRIFT, reasons.BASE_TEXTUAL_CONFLICT])
        self.assertEqual(pair["evidence"]["assuranceClass"], 0)
        self.assertIn("serialize-unless-stronger-evidence", pair["constraints"])
        self.assertNotIn("requires-execution-contract-before-parallelism", pair["constraints"])
        left, right = provenance["operations"]
        self.assertEqual((left["mergeBase"], right["mergeBase"]), (self.first, second))
        self.assertEqual(left["baseTextualMerge"], {"status": "conflict"})
        self.assertNotIn("baseTextualMerge", right)
        self.assertEqual(report["summary"]["classifications"]["independent-candidate"], 0)

    def test_base_drift_without_a_textual_conflict_is_still_never_independent(self):
        (self.repo / "x.txt").write_text("".join(f"line {index}\n" for index in range(40)))
        self.git("commit", "-q", "-am", "long file")
        start = self.head()
        self.commit("left", "x.txt", "top\n" + "".join(f"line {index}\n" for index in range(1, 40)), start)
        self.commit("right", "y.txt", "right\n", start)
        self.commit("main", "x.txt", "".join(f"line {index}\n" for index in range(39)) + "bottom\n")
        report, provenance = self.analyze(allow_moved_base=True)
        pair = self.pair(report)
        self.assertEqual(provenance["operations"][0]["baseTextualMerge"], {"status": "clean"})
        self.assertEqual(pair["classification"], "unknown")
        self.assertIn(reasons.BASE_DRIFT, pair["reasons"])
        self.assertNotIn(reasons.BASE_TEXTUAL_CONFLICT, pair["reasons"])

    def test_base_drift_uses_the_path_overlap_rule(self):
        self.assertTrue(git_adapter._paths_overlap(["docs/guide.md"], ["docs"]))
        self.assertTrue(git_adapter._paths_overlap(["Foo.txt"], ["foo.txt"]))
        self.assertTrue(git_adapter._paths_overlap(["a.txt", "b.txt"], ["c.txt", "b.txt"]))
        self.assertFalse(git_adapter._paths_overlap(["a.txt", "src/[id].py"], ["b.txt", "src/id.py"]))
        self.assertFalse(git_adapter._paths_overlap([], ["a.txt"]))
        paths = ["a.txt", "A.txt", "docs", "docs/guide.md", "Docs/Guide.md", "docs/guide.md/x", "src/[id].py",
                 "src/id.py", "caf\u00e9/menu", "cafe\u0301/menu", "stra\u00dfe", "STRASSE", "a%20b", "a b",
                 "x/../y", "y", "b#c", "b", "dir/sub/file", "dir/sub", "dir/other",
                 # Segments that fold to nothing: dropped by the folded comparison of both modules.
                 "...", "dir/...", "dir/ ", "dir/.../file", "dir/file", "dir/\u200c/sub", ":stream", "dir/:s/other",
                 "\u200f/\u202a", "a.txt/...", "zz/. ./q", "zz/q/r", "zz",
                 # A separator, a stream mark or dots that only compatibility normalization shows.
                 "dir\uff0fsub", "dir\uff0f", "\uff0f", "dir\uff1as\uff0fsub/file", "..\u200c", "\uff0e\uff0e",
                 "\u2025", "..:s", "dir/\u2025/q"]
        for one in paths:
            for other in paths:
                self.assert_same_rule(one, other)
        for one, other in (("a\uff0fb", "a/b"), ("a\uff0f", "a"), ("\uff0f", "a"), ("..\u200c", "a"),
                           ("\uff0e\uff0e", "a"), ("\u2025", "a"), ("..:s", "a")):
            self.assertTrue(git_adapter._paths_overlap([one], [other]), (one, other))
            self.assertTrue(git_adapter._paths_overlap([other], [one]), (one, other))
        self.assertFalse(git_adapter._paths_overlap(["..."], []))
        self.assertFalse(git_adapter._paths_overlap([], ["..."]))

    def assert_same_rule(self, one, other):
        expected = footprint_overlap.overlap(f"git://r/{one}", f"git://r/{other}") != "disjoint"
        self.assertEqual(footprint_overlap.overlap(f"git://r/{other}", f"git://r/{one}") != "disjoint", expected,
                         (one, other))
        self.assertEqual(git_adapter._paths_overlap([one], [other]), expected, (one, other))
        self.assertEqual(git_adapter._paths_overlap([other], [one]), expected, (one, other))
        self.assertEqual(git_adapter._paths_overlap(["unrelated", one], [other, "elsewhere"]), expected,
                         (one, other))
        return expected

    def test_base_drift_and_the_shared_rule_agree_on_random_git_paths(self):
        import random
        rng = random.Random(20261224)
        # Full-width solidus, full stop and colon, the two-dot leader, dots, spaces, code points
        # HFS+ ignores and letters in both cases.
        alphabet = ["\uff0f", "\uff0e", "\uff1a", "\u2025", ".", ".", " ", ":", "\u200c", "\ufeff",
                    "a", "A", "b", "B", "\uff41", "\u00e9"]

        def path():
            segments = []
            for _ in range(rng.randrange(1, 4)):
                segments.append("".join(rng.choice(alphabet) for _ in range(rng.randrange(1, 5))))
            return "/".join(segments)

        counts = {True: 0, False: 0}
        for _ in range(25000):
            counts[self.assert_same_rule(path(), path())] += 1
        # Both answers are exercised: the comparison is not vacuous.
        self.assertGreater(counts[True], 2000)
        self.assertGreater(counts[False], 2000)

    def test_an_unavailable_base_merge_does_not_hide_base_drift(self):
        self.commit("left", "x.txt", "left\n", self.first)
        self.commit("right", "y.txt", "right\n", self.first)
        self.commit("main", "x.txt", "main\n")
        with patch("agent_braid.git_textual_merge._git_version", return_value=(2, 30)):
            report, provenance = self.analyze(allow_moved_base=True)
        pair = self.pair(report)
        self.assertEqual(pair["classification"], "unknown")
        self.assertIn(reasons.BASE_DRIFT, pair["reasons"])
        self.assertNotIn(reasons.BASE_TEXTUAL_CONFLICT, pair["reasons"])
        self.assertEqual(provenance["operations"][0]["baseTextualMerge"],
                         {"status": "unavailable", "reason": "git-too-old"})

    def test_an_unavailable_base_merge_is_never_independent_even_without_drift(self):
        self.commit("left", "x.txt", "left\n", self.first)
        self.commit("right", "y.txt", "right\n", self.first)
        self.commit("main", "z.txt", "main moved\n")
        with patch("agent_braid.git_textual_merge._git_version", return_value=(2, 30)):
            report, provenance = self.analyze(allow_moved_base=True)
        pair = self.pair(report)
        self.assertEqual(pair["classification"], "unknown")
        self.assertEqual(pair["reasons"][0], reasons.TEXTUAL_UNAVAILABLE)
        self.assertNotIn(reasons.BASE_DRIFT, pair["reasons"])
        self.assertNotIn("textualMerge", pair)
        self.assertEqual(provenance["operations"][0]["baseTextualMerge"],
                         {"status": "unavailable", "reason": "git-too-old"})
        self.assertEqual(report["summary"]["classifications"]["independent-candidate"], 0)

    def test_a_base_merge_beyond_the_merge_limit_is_never_independent(self):
        self.commit("left", "x.txt", "left\n", self.first)
        self.commit("right", "y.txt", "right\n", self.first)
        self.commit("main", "z.txt", "main moved\n")
        original = git_adapter.TextualMerge

        def limited(*args, **options):
            return original(*args, max_merges=1, **options)

        with patch.object(git_adapter, "TextualMerge", limited):
            report, provenance = self.analyze(allow_moved_base=True)
        self.assertEqual([operation["baseTextualMerge"] for operation in provenance["operations"]],
                         [{"status": "clean"}, {"status": "unavailable", "reason": "merge-limit"}])
        self.assertEqual(self.pair(report)["classification"], "unknown")
        self.assertIn(reasons.TEXTUAL_UNAVAILABLE, self.pair(report)["reasons"])

    def test_an_explicit_dependency_keeps_the_pair_ordered(self):
        self.commit("left", "x.txt", "left\n", self.first)
        self.commit("right", "y.txt", "right\n", self.first)
        self.commit("main", "x.txt", "main\n")
        request = self.request()
        request["operations"][1]["dependencies"] = ["left"]
        pair = self.pair(self.analyze(request, allow_moved_base=True)[0])
        self.assertEqual(pair["classification"], "ordered")
        self.assertIn(reasons.BASE_DRIFT, pair["reasons"])

    def test_a_source_already_merged_into_the_base_is_unknown(self):
        self.commit("left", "x.txt", "left\n", self.first)
        self.commit("right", "y.txt", "right\n", self.first)
        self.git("merge", "-q", "--no-ff", "-m", "merge left", "left")
        report, provenance = self.analyze(allow_moved_base=True)
        pair = self.pair(report)
        self.assertEqual(pair["classification"], "unknown")
        self.assertIn(reasons.SOURCE_MERGED, pair["reasons"])
        self.assertEqual(provenance["operations"][0]["changes"], [])

    def test_a_source_equal_to_the_base_is_unknown(self):
        self.commit("right", "y.txt", "right\n", self.first)
        pair = self.pair(self.analyze(self.request(left="main"), allow_moved_base=True)[0])
        self.assertEqual(pair["classification"], "unknown")
        self.assertIn(reasons.SOURCE_MERGED, pair["reasons"])

    def test_several_merge_bases_are_unknown(self):
        one = self.commit("one", "x.txt", "one\n", self.first)
        two = self.commit("two", "y.txt", "two\n", self.first)
        self.git("checkout", "-q", "-b", "left", one)
        self.git("merge", "-q", "--no-ff", "-m", "one+two", two)
        self.git("checkout", "-q", "-b", "cross", two)
        self.git("merge", "-q", "--no-ff", "-m", "two+one", one)
        self.git("checkout", "-q", "main")
        self.commit("left", "z.txt", "left\n")
        self.commit("right", "z.txt", "right\n", self.first)
        report, provenance = self.analyze(self.request(base="cross"), allow_moved_base=True)
        pair = self.pair(report)
        self.assertEqual(pair["classification"], "unknown")
        self.assertIn(reasons.MERGE_BASE_AMBIGUOUS, pair["reasons"])
        self.assertNotIn("mergeBase", provenance["operations"][0])
        self.assertEqual(report["operations"][0]["coverage"]["status"], "unknown")

    def test_no_merge_base_is_refused_with_its_reason(self):
        self.commit("right", "y.txt", "right\n", self.first)
        self.git("checkout", "-q", "--orphan", "left")
        self.git("commit", "-q", "-m", "unrelated root")
        self.git("checkout", "-q", "main")
        with self.assertRaisesRegex(InvalidGitAnalysis, "no history") as caught:
            analyze_git_with_provenance(self.request(), allow_moved_base=True)
        self.assertEqual(caught.exception.pointer, "/operations/0/source/revision")

    def history_case(self):
        self.commit("left", "x.txt", "left\n", self.first)
        self.commit("right", "y.txt", "right\n", self.first)
        self.commit("main", "z.txt", "main moved\n")

    def assert_history_incomplete(self, request=None):
        report, provenance = self.analyze(request, allow_moved_base=True)
        pair = self.pair(report)
        self.assertEqual(pair["classification"], "unknown")
        self.assertIn(reasons.HISTORY_INCOMPLETE, pair["reasons"])
        self.assertNotIn("mergeBase", provenance["operations"][0])

    def test_a_grafts_file_makes_the_history_incomplete(self):
        self.history_case()
        (self.repo / ".git" / "info").mkdir(exist_ok=True)
        (self.repo / ".git" / "info" / "grafts").write_text(self.head() + "\n")
        self.assert_history_incomplete()

    def test_a_replace_ref_makes_the_history_incomplete(self):
        self.history_case()
        self.git("replace", self.git("rev-parse", "left").strip(), self.first)
        self.assert_history_incomplete()

    def test_a_shallow_clone_makes_the_history_incomplete(self):
        self.history_case()
        self.commit("main", "z.txt", "main moved again\n")
        shallow = self.root / "shallow"
        subprocess.run(["git", "clone", "-q", "--depth", "1", "--no-single-branch",
                        self.repo.as_uri(), str(shallow)], check=True, capture_output=True)
        for name in ("left", "right"):
            self.git("branch", "-q", name, f"origin/{name}", cwd=shallow)
        request = self.request()
        request["repository"] = str(shallow)
        report, _ = analyze_git_with_provenance(request, allow_moved_base=True)
        pair = self.pair(report)
        self.assertEqual(pair["classification"], "unknown")
        self.assertIn(reasons.HISTORY_INCOMPLETE, pair["reasons"])

    def test_a_worktree_source_behind_a_moved_base_is_checked_for_drift(self):
        self.commit("right", "y.txt", "right\n", self.first)
        tree = self.root / "tree"
        self.git("worktree", "add", "-q", "-b", "left", str(tree), self.first)
        (tree / "x.txt").write_text("edited in the worktree\n")
        self.commit("main", "x.txt", "main\n")
        report, provenance = analyze_git_with_provenance(
            self.request(left={"kind": "worktree", "path": str(tree)}), allow_moved_base=True)
        pair = self.pair(report)
        self.assertEqual(pair["classification"], "unknown")
        self.assertIn(reasons.BASE_DRIFT, pair["reasons"])
        operation = provenance["operations"][0]
        self.assertEqual(operation["mergeBase"], self.first)
        self.assertEqual(operation["baseTextualMerge"],
                         {"status": "unavailable", "reason": "worktree-source"})

    def test_a_worktree_source_behind_a_base_that_renamed_its_directory_is_never_independent(self):
        # A commit with the same change conflicts with the base tip; a working tree cannot be merged.
        (self.repo / "dir").mkdir()
        (self.repo / "dir" / "old.txt").write_text("old\n")
        self.git("add", "dir")
        self.git("commit", "-q", "-m", "dir")
        start = self.head()
        self.commit("right", "y.txt", "right\n", start)
        self.commit("twin", "dir/new.txt", "new\n", start)
        tree = self.root / "tree"
        self.git("worktree", "add", "-q", "-b", "left", str(tree), start)
        (tree / "dir" / "new.txt").write_text("new\n")
        self.git("mv", "dir", "dir2")
        self.git("commit", "-q", "-m", "rename dir")
        report, provenance = self.analyze(self.request(left="twin"), allow_moved_base=True)
        self.assertEqual(provenance["operations"][0]["baseTextualMerge"], {"status": "conflict"})
        self.assertEqual(self.pair(report)["classification"], "unknown")
        report, provenance = analyze_git_with_provenance(
            self.request(left={"kind": "worktree", "path": str(tree)}), allow_moved_base=True)
        pair = self.pair(report)
        self.assertEqual(provenance["operations"][0]["changes"], [{"status": "A", "path": "dir/new.txt"}])
        self.assertEqual(provenance["operations"][0]["baseTextualMerge"],
                         {"status": "unavailable", "reason": "worktree-source"})
        self.assertNotIn(reasons.BASE_DRIFT, pair["reasons"])
        self.assertEqual(pair["classification"], "unknown")
        self.assertIn(reasons.TEXTUAL_UNAVAILABLE, pair["reasons"])
        for sentence in pair["reasons"]:
            self.assertIn(sentence, REASON_TABLE)

    def test_a_grafts_file_cannot_make_a_source_look_based_on_the_tip(self):
        left = self.commit("left", "x.txt", "left\n", self.first)
        self.commit("right", "y.txt", "right\n", self.first)
        tip = self.commit("main", "x.txt", "main\n")
        (self.repo / ".git" / "info").mkdir(exist_ok=True)
        (self.repo / ".git" / "info" / "grafts").write_text(f"{left} {tip}\n")
        self.assert_history_incomplete()

    def test_a_revision_that_starts_with_a_dash_never_reaches_git(self):
        self.commit("left", "x.txt", "left\n", self.first)
        self.commit("right", "y.txt", "right\n", self.first)
        seen = []
        original = git_adapter._git_result

        def recording(cwd, *args, **options):
            seen.append(args)
            return original(cwd, *args, **options)

        with patch.object(git_adapter, "_git_result", recording):
            for request in (self.request(right="--all"), self.request(base="-q")):
                with self.assertRaisesRegex(InvalidGitAnalysis, "revision not found"):
                    analyze_git_with_provenance(request)
        self.assertTrue(seen)
        self.assertFalse([args for args in seen if any(arg.startswith(("--all", "-q")) for arg in args)])

    # -- refusals state their reason --------------------------------------------------

    def test_an_unknown_revision_is_refused_with_a_pointer_and_no_echo(self):
        self.commit("left", "x.txt", "left\n", self.first)
        self.commit("right", "y.txt", "right\n", self.first)
        for request, pointer in (
            (self.request(left="no-such-branch-4711"), "/operations/0/source/revision"),
            (self.request(base="no-such-branch-4711"), "/baseRevision"),
            (self.request(right="--no-such-branch-4711"), "/operations/1/source/revision"),
        ):
            with self.subTest(pointer=pointer):
                with self.assertRaisesRegex(InvalidGitAnalysis, "revision not found") as caught:
                    analyze_git_with_provenance(request)
                self.assertEqual(caught.exception.pointer, pointer)
                self.assertNotIn("4711", str(caught.exception))
                self.assertNotIn("git observation failed", str(caught.exception).lower())

    def test_a_revision_with_a_null_character_is_refused_with_a_pointer(self):
        self.commit("left", "x.txt", "left\n", self.first)
        self.commit("right", "y.txt", "right\n", self.first)
        for request, pointer in ((self.request(left="left\0"), "/operations/0/source/revision"),
                                 (self.request(base="main\0"), "/baseRevision")):
            with self.subTest(pointer=pointer), self.assertRaisesRegex(InvalidGitAnalysis, "invalid Git revision") as caught:
                analyze_git_with_provenance(request)
            self.assertEqual(caught.exception.pointer, pointer)

    def test_a_foreign_worktree_is_refused_with_a_pointer(self):
        self.commit("right", "y.txt", "right\n", self.first)
        foreign = self.root / "foreign"
        foreign.mkdir()
        self.git("init", "-q", "-b", "main", cwd=foreign)
        self.git("-c", "user.name=T", "-c", "user.email=t@example.invalid", "commit", "-q",
                 "--allow-empty", "-m", "root", cwd=foreign)
        request = self.request(left={"kind": "worktree", "path": str(foreign)})
        with self.assertRaises(InvalidGitAnalysis) as caught:
            analyze_git_with_provenance(request, allow_moved_base=True)
        self.assertEqual(caught.exception.pointer, "/operations/0/source/path")
        self.assertNotIn(str(foreign), str(caught.exception))

    # -- textual merge between the sources ----------------------------------------------

    def test_textual_merge_reports_clean_without_changing_the_class(self):
        self.commit("left", "x.txt", "left\n", self.first)
        self.commit("right", "y.txt", "right\n", self.first)
        report, provenance = self.analyze(textual_merge=True)
        pair = self.pair(report)
        self.assertEqual(pair["classification"], "independent-candidate")
        self.assertEqual(pair["textualMerge"], {"status": "clean"})
        self.assertIn(reasons.TEXTUAL_CLEAN, pair["reasons"])
        self.assertEqual(provenance["textualMerge"],
                         [{"left": "left", "right": "right", "status": "clean"}])
        self.assertTrue(any(".gitattributes" in limit for limit in report["limits"]))
        self.assertNotIn("mergeBase", provenance["operations"][0])

    def test_a_textual_conflict_makes_an_unknown_pair_conflicting(self):
        # Deletions are outside the supported footprint, so the paths alone give unknown.
        self.git("checkout", "-q", "-b", "left", self.first)
        self.git("rm", "-q", "x.txt")
        self.git("commit", "-q", "-m", "delete x")
        self.git("checkout", "-q", "main")
        self.commit("right", "x.txt", "right\n", self.first)
        self.assertEqual(self.pair(self.analyze()[0])["classification"], "unknown")
        report, provenance = self.analyze(textual_merge=True)
        pair = self.pair(report)
        self.assertEqual(pair["classification"], "conflicting")
        self.assertEqual(pair["textualMerge"], {"status": "conflict"})
        self.assertIn(reasons.TEXTUAL_CONFLICT, pair["reasons"])
        self.assertIn("serialize-or-isolate", pair["constraints"])
        self.assertEqual(report["summary"]["classifications"]["conflicting"], 1)
        self.assertEqual(report["summary"]["classifications"]["unknown"], 0)
        self.assertEqual(provenance["textualMerge"][0]["status"], "conflict")

    def test_the_merge_base_that_the_adapter_names_is_the_one_of_git(self):
        shared = self.commit("shared", "s.txt", "shared\n", self.first)
        later = self.commit("main", "m.txt", "main moved\n")
        self.commit("one", "x.txt", "one\n", self.first)
        self.commit("two", "x.txt", "two\n", self.first)
        self.commit("late", "y.txt", "late\n", later)
        self.commit("on-shared-1", "a.txt", "1\n", shared)
        self.commit("on-shared-2", "b.txt", "2\n", shared)
        self.commit("main", "m.txt", "main moved again\n")
        original, named = git_textual_merge.TextualMerge.merge, []

        def merge(merger, left, right, base=None):
            real = subprocess.run(["git", "-C", str(self.repo), "merge-base", "--all", left, right], check=True,
                                  capture_output=True, text=True).stdout.split()
            named.append(base is not None)
            self.assertIn(base, (None, *real))
            self.assertEqual(len(real), 1)
            return original(merger, left, right, base)
        names = ("one", "two", "late", "on-shared-1", "on-shared-2")
        request = self.request()
        request["operations"] = [{**request["operations"][0], "instanceId": name, "attemptId": name,
                                  "source": {"kind": "commit", "revision": name}} for name in names]
        with patch.object(git_textual_merge.TextualMerge, "merge", merge):
            report, _ = self.analyze(request, textual_merge=True, allow_moved_base=True)
        self.assertEqual((len(named), sum(named)), (15, 10))  # with the base: five; pairs: five of ten
        merged = {(pair["left"], pair["right"]): pair["textualMerge"]["status"] for pair in report["interactions"]}
        self.assertEqual([pair for pair, status in merged.items() if status != "clean"], [("one", "two")])

    def test_a_large_file_that_the_base_changed_too_is_unknown_with_a_reason(self):
        self.commit("left", "x.txt", "left\n", self.first)
        self.commit("right", "y.txt", "right\n", self.first)
        self.commit("main", "x.txt", "main\n" * 400)
        with patch.object(git_textual_merge, "FILE_BYTES", 1000):
            report, provenance = self.analyze(textual_merge=True, allow_moved_base=True)
        self.assertEqual(self.pair(report)["classification"], "unknown")
        self.assertIn(reasons.TEXTUAL_UNAVAILABLE, self.pair(report)["reasons"])
        self.assertEqual(provenance["operations"][0]["baseTextualMerge"], {"status": "unavailable", "reason": "file-too-large"})

    def test_an_unavailable_textual_merge_never_reads_as_clean(self):
        self.commit("left", "x.txt", "left\n", self.first)
        self.commit("right", "y.txt", "right\n", self.first)
        with patch("agent_braid.git_textual_merge._git_version", return_value=(2, 30)):
            pair = self.pair(self.analyze(textual_merge=True)[0])
        self.assertEqual(pair["textualMerge"], {"status": "unavailable", "reason": "git-too-old"})
        self.assertIn(reasons.TEXTUAL_UNAVAILABLE, pair["reasons"])
        self.assertNotIn(reasons.TEXTUAL_CLEAN, pair["reasons"])
        tree = self.root / "tree"
        self.git("worktree", "add", "-q", "-b", "tree", str(tree), self.first)
        (tree / "z.txt").write_text("edited in the worktree\n")
        pair = self.pair(self.analyze(self.request(left={"kind": "worktree", "path": str(tree)}),
                                      textual_merge=True)[0])
        self.assertEqual(pair["textualMerge"], {"status": "unavailable", "reason": "worktree-source"})

    def test_the_analysis_id_binds_the_amended_report(self):
        self.commit("left", "x.txt", "left\n", self.first)
        self.commit("right", "y.txt", "right\n", self.first)
        plain, _ = self.analyze()
        merged, _ = self.analyze(textual_merge=True)
        self.assertNotEqual(plain["analysisId"], merged["analysisId"])
        self.assertEqual(merged["analysisId"],
                         git_adapter._digest({**merged, "analysisId": None}))

    def test_cli_options_reach_the_adapter(self):
        self.commit("left", "x.txt", "left\n", self.first)
        self.commit("right", "y.txt", "right\n", self.first)
        self.commit("main", "z.txt", "main moved\n")
        request = self.root / "request.json"
        request.write_text(json.dumps(self.request()))
        provenance = self.root / "provenance.json"
        command = [sys.executable, "-m", "agent_braid", "analyze-git", str(request),
                   "--provenance-output", str(provenance)]
        refused = subprocess.run(command, cwd=ROOT, capture_output=True, text=True)
        self.assertEqual(refused.returncode, 2)
        self.assertIn("not an ancestor", json.loads(refused.stdout)["reason"])
        accepted = subprocess.run([*command, "--allow-moved-base", "--textual-merge"], cwd=ROOT,
                                  capture_output=True, text=True)
        self.assertEqual(accepted.returncode, 0, accepted.stdout + accepted.stderr)
        report = json.loads(accepted.stdout)
        self.assertEqual(report["interactions"][0]["textualMerge"], {"status": "clean"})
        self.assertEqual(json.loads(provenance.read_text())["operations"][0]["mergeBase"], self.first)


if __name__ == "__main__":
    unittest.main()
