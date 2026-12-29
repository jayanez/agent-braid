# SPDX-License-Identifier: AGPL-3.0-only
"""The analyzer compares resource paths: overlapping work is never an independent candidate."""

from __future__ import annotations

import json
from pathlib import Path
import random
import time
import tracemalloc
import unittest
from unittest import mock

from jsonschema import Draft202012Validator

from agent_braid import analysis, analysis_reasons, footprint_overlap, system_one_shadow
from agent_braid.analysis import analyze
from tests.test_footprint_overlap import CASES

ROOT = Path(__file__).resolve().parents[1]
INDEPENDENT = "independent-candidate"


def record(identifier, effects, *, coverage="complete", read_versions=None, dependencies=()):
    return {
        "aimVersion": "0.2.0-draft", "instanceId": identifier, "attemptId": identifier + "-1",
        "definition": {"id": "test-" + identifier, "digest": "sha256:" + "1" * 64},
        "inputDigest": "sha256:" + "a" * 64,
        "dependencies": list(dependencies), "readVersions": dict(read_versions or {}),
        "effects": {"declared": [{"kind": kind, "resource": resource} for kind, resource in effects],
                    "inferred": [], "observed": [],
                    "coverage": {"status": coverage, "domain": "test", "method": "fixture"}},
        "evidence": [{"property": "independence", "method": "declared", "domain": "test", "assumptions": [],
                      "observationContract": "fixture", "executionContract": "none", "assuranceClass": 0}],
    }


def pair(one, other, *, left=None, right=None):
    """The single interaction of two operations given as lists of (kind, resource)."""
    report = analyze([record("left", one, **(left or {})), record("right", other, **(right or {}))])
    interaction, = report["interactions"]
    return interaction


class OverlapTests(unittest.TestCase):
    def test_a_directory_and_a_file_inside_it_conflict_when_one_is_written(self):
        for left, right in (("src", "src/auth.py"), ("src/auth/", "src/auth/login/form.py"),
                            (".", "docs/guide.md"), ("repo://app", "repo://app/src/a.py"),
                            ("file:src", "file:src/a.py")):
            for kinds in (("write", "write"), ("read", "write"), ("write", "read")):
                with self.subTest(left=left, right=right, kinds=kinds):
                    interaction = pair([(kinds[0], left)], [(kinds[1], right)])
                    self.assertEqual(interaction["classification"], "conflicting")
                    self.assertEqual(interaction["sharedResources"], sorted([left, right]))
                    self.assertEqual(interaction["reasons"], [analysis_reasons.OVERLAPPING_WRITE])
                    self.assertEqual(interaction["constraints"], ["serialize-or-isolate"])
                    self.assertEqual(interaction["evidence"]["assuranceClass"], 0)

    def test_two_spellings_of_one_path_conflict_and_both_are_named(self):
        for left, right in (("./a.py", "a.py"), ("src//a.py", "src/./a.py"), ("docs/", "docs"),
                            ("repo://app/docs/a.md#intro", "repo://app/docs/a.md"),
                            ("file://localhost/srv/a.py", "file:///srv/a.py"),
                            ("repo://app/src/a.py", "repo://app/./src/a.py/"),
                            ("file:docs/", "file:docs"), ("file:a.py", "file:a.py/")):
            with self.subTest(left=left, right=right):
                interaction = pair([("write", left)], [("write", right)])
                self.assertEqual(interaction["classification"], "conflicting")
                self.assertEqual(interaction["sharedResources"], sorted([left, right]))

    def test_the_same_string_still_conflicts_whatever_it_contains(self):
        for resource in ("repo://app/a.py", "src/*.py", "a%20b", "tool://search"):
            interaction = pair([("write", resource)], [("write", resource)])
            self.assertEqual(interaction["classification"], "conflicting", resource)
            self.assertEqual(interaction["sharedResources"], [resource])

    def test_undecided_paths_are_unknown_with_the_sentence_of_their_cause(self):
        cases = (
            ("README.md", "readme.md", "case-or-unicode"), ("Docs", "docs/guide.md", "case-or-unicode"),
            ("caf\u00e9.md", "cafe\u0301.md", "case-or-unicode"),
            ("src/*.py", "src/a.py", "glob"), ("src/../a.py", "a.py", "parent-segment"),
            ("src/a%20b.py", "src/a b.py", "percent-encoding"), ("src\\a.py", "src/a.py", "backslash"),
            ("repo://app/src/a.py", "src/a.py", "scheme"), ("/src/a.py", "src/a.py", "absolute-path"),
            ("repo://app/src/a.py", "repo://other/src/a.py", "authority"),
            ("docs/a.md#intro", "docs/a.md", "fragment"),
            # One name with white space, an invisible character or a suffix that some writers add.
            ("src/a.py ", "src/a.py", "case-or-unicode"), (" src/a.py", "src/a.py", "case-or-unicode"),
            ("src/a.py\n", "src/a.py", "case-or-unicode"), ("\tsrc/a.py", "src/a.py", "case-or-unicode"),
            ("src ", "src/a.py", "case-or-unicode"), ("src/a.py\u00a0", "src/a.py", "case-or-unicode"),
            ("src/a\u200b.py", "src/a.py", "case-or-unicode"), ("src/\uff41.py", "src/a.py", "case-or-unicode"),
            ("src/a.py:12", "src/a.py", "case-or-unicode"), ("src/a.py::func", "src/a.py", "case-or-unicode"),
            # A quoted path, with the punctuation a list or a sentence puts after the closing mark.
            ('"src/a.py",', "src/a.py", "case-or-unicode"), ("`src/a.py`,", "src/a.py", "case-or-unicode"),
            # A resource of another scheme behind a mark, against the same resource without it.
            ('"s3://bucket/key"', "s3://bucket/key", "scheme"), (" s3://bucket/key", "s3://bucket/key", "scheme"),
            ("\u200bs3://bucket/key", "s3://bucket/key", "scheme"),
            # Two ``file:`` resources with no ``//`` that only one reading joins.
            ("file:./a.py", "file:a.py", "scheme"), ("file:a.py", "file:b.py", "scheme"),
        )
        for left, right, cause in cases:
            for kinds in (("write", "write"), ("read", "write"), ("write", "read")):
                with self.subTest(left=left, right=right, kinds=kinds):
                    interaction = pair([(kinds[0], left)], [(kinds[1], right)])
                    self.assertEqual(interaction["classification"], "unknown")
                    self.assertEqual(interaction["reasons"], [analysis_reasons.UNDECIDED_PATH[cause]])
                    self.assertEqual(interaction["constraints"], ["serialize-unless-stronger-evidence"])
                    self.assertEqual(interaction["sharedResources"], [])
                    self.assertEqual(interaction["evidence"]["assuranceClass"], 0)
                    self.assertNotIn("completenessBasis", interaction)

    def test_several_causes_give_their_sentences_in_a_fixed_order(self):
        interaction = pair([("write", "src/*.py"), ("write", "README.md")], [("write", "readme.md"), ("write", "/etc/x")])
        self.assertEqual(interaction["classification"], "unknown")
        self.assertEqual(interaction["reasons"], [analysis_reasons.UNDECIDED_PATH[cause]
                                                  for cause in ("case-or-unicode", "absolute-path", "glob")])

    def test_a_certain_overlap_wins_over_an_undecided_one(self):
        interaction = pair([("write", "src"), ("write", "README.md")], [("write", "src/a.py"), ("write", "readme.md")])
        self.assertEqual(interaction["classification"], "conflicting")
        self.assertEqual(interaction["sharedResources"], ["src", "src/a.py"])

    def test_reads_alone_never_make_a_pair_conflicting_or_unknown(self):
        for left, right in (("src", "src/a.py"), ("README.md", "readme.md"), ("src/*.py", "src/a.py"),
                            ("repo://app/a.py", "a.py")):
            with self.subTest(left=left, right=right):
                self.assertEqual(pair([("read", left)], [("read", right)])["classification"], INDEPENDENT)
        for left, right in (("src", "src/a.py"), ("README.md", "readme.md")):
            with self.subTest(left=left, right=right, writes="elsewhere"):
                interaction = pair([("read", left), ("write", "left.txt")], [("read", right), ("write", "right.txt")])
                self.assertEqual(interaction["classification"], INDEPENDENT)
        interaction = pair([("read", "src")], [("read", "src/a.py")])
        self.assertEqual(interaction["reasons"], [analysis_reasons.PATHS_NO_WRITE_CONFLICT])
        self.assertEqual(interaction["sharedResources"], ["src", "src/a.py"])

    def test_two_spellings_of_one_directory_are_unknown_through_the_index_of_the_analyzer(self):
        """Rule 8 as the analyzer reads it, from its index and with no pair-by-pair scan."""
        for left, right in (("Lib/a.txt", "lib/b.txt"), ("src/Lib/deep/a.txt", "src/lib/b.txt"),
                            ("repo://app/caf\u00e9/a", "repo://app/cafe\u0301/b")):
            for kinds in (("write", "write"), ("read", "write")):
                with self.subTest(left=left, right=right, kinds=kinds):
                    scope = left[:left.index("://") + 3] + "app/" if "://" in left else ""
                    interaction = pair([(kinds[0], left), ("write", scope + "other/x")],
                                       [(kinds[1], right), ("read", scope + "far/y")])
                    self.assertEqual(interaction["classification"], "unknown")
                    self.assertEqual(interaction["reasons"], [analysis_reasons.PATH_COLLISION])
            both_read = pair([("read", left)], [("read", right)])
            self.assertEqual(both_read["classification"], INDEPENDENT)
        self.assertEqual(pair([("write", "lib/a.txt")], [("write", "lib/b.txt")])["classification"], INDEPENDENT)

    def test_distinct_paths_stay_independent_candidates(self):
        for left, right in (("src/a.py", "src/b.py"), ("src", "src2/a.py"), ("src/a.py", "src/a.pyc"),
                            ("repo://app/src/a.py", "repo://app/tests/a.py")):
            with self.subTest(left=left, right=right):
                interaction = pair([("write", left)], [("write", right)])
                self.assertEqual(interaction["classification"], INDEPENDENT)
                self.assertEqual(interaction["reasons"], [analysis_reasons.PATHS_DISJOINT])
                self.assertEqual(interaction["evidence"]["assuranceClass"], 1)

    def test_earlier_rules_keep_their_class_and_sentence(self):
        ordered = pair([("write", "src")], [("write", "src/a.py")], right={"dependencies": ["left"]})
        self.assertEqual(ordered["classification"], "ordered")
        self.assertEqual(ordered["reasons"], ["An explicit dependency path orders the operations."])
        partial = pair([("write", "README.md")], [("write", "readme.md")], left={"coverage": "partial"})
        self.assertEqual(partial["reasons"], ["At least one effect footprint is partial or unknown."])
        external = pair([("delete", "README.md")], [("write", "readme.md")])
        self.assertEqual(external["reasons"],
                         ["External, transforming, destructive, or unknown effects require adapter semantics."])
        self.assertEqual((partial["classification"], external["classification"]), ("unknown", "unknown"))


class ReadVersionTests(unittest.TestCase):
    def test_a_read_version_key_counts_as_a_read_of_that_resource(self):
        for key in ("src/a.py", "src", "./src/a.py"):
            with self.subTest(key=key):
                interaction = pair([("write", "notes.md")], [("write", "src/a.py")], left={"read_versions": {key: 1}})
                self.assertEqual(interaction["classification"], "conflicting")
                self.assertEqual(interaction["sharedResources"], sorted({key, "src/a.py"}))
                self.assertIn("validate-read-versions-at-use", interaction["constraints"])

    def test_a_read_version_that_may_name_the_written_path_is_unknown(self):
        for key, cause in (("SRC/a.py", "case-or-unicode"), ("src/*.py", "glob"), ("src/a.py ", "case-or-unicode")):
            for side in ("left", "right"):
                with self.subTest(key=key, side=side):
                    versions = {"read_versions": {key: 1}}
                    interaction = pair([("write", "notes.md")], [("write", "src/a.py")], left=versions) \
                        if side == "left" else \
                        pair([("write", "src/a.py")], [("write", "notes.md")], right=versions)
                    self.assertEqual(interaction["classification"], "unknown")
                    self.assertEqual(interaction["reasons"][0], analysis_reasons.UNDECIDED_PATH[cause])
                    self.assertEqual(interaction["sharedResources"], [])

    def test_a_read_version_of_an_untouched_resource_changes_nothing(self):
        interaction = pair([("write", "notes.md")], [("write", "src/b.py")], left={"read_versions": {"src/a.py": 1}})
        self.assertEqual(interaction["classification"], INDEPENDENT)
        self.assertEqual(interaction["sharedResources"], [])

    def test_the_operation_resources_of_the_report_are_its_effects_only(self):
        report = analyze([record("left", [("write", "notes.md")], read_versions={"src/a.py": 1}),
                          record("right", [("write", "src/b.py")])])
        self.assertEqual(report["operations"][0]["resources"], ["notes.md"])


class NoEffectTests(unittest.TestCase):
    def test_an_operation_with_no_effect_is_not_an_independent_candidate(self):
        for other in ([("write", "src/a.py")], [("read", "src/a.py")], []):
            interaction = pair([], other)
            self.assertEqual(interaction["classification"], "unknown")
            self.assertEqual(interaction["reasons"], [analysis_reasons.NO_EFFECTS])
            self.assertEqual(interaction["constraints"], ["serialize-unless-stronger-evidence"])

    def test_a_read_version_alone_is_not_an_effect(self):
        interaction = pair([], [("write", "src/b.py")], left={"read_versions": {"src/a.py": 1}})
        self.assertEqual(interaction["classification"], "unknown")
        self.assertIn(analysis_reasons.NO_EFFECTS, interaction["reasons"])

    def envelope(self, kind):
        return {"analysisInputVersion": "0.1.0-alpha",
                "source": {"kind": kind, "description": "Stable read-only Git snapshots"},
                "operations": [record("left", []), record("right", [("write", "git://" + "a" * 64 + "/a.txt")])]}

    def test_no_source_kind_in_a_request_makes_an_empty_operation_an_observation(self):
        for kind in ("git-worktree-adapter", "aim", "observed", "git"):
            with self.subTest(kind=kind):
                report = analyze(self.envelope(kind))
                interaction, = report["interactions"]
                self.assertEqual(report["sourceKind"], kind)
                self.assertEqual(interaction["classification"], "unknown")
                self.assertEqual(interaction["reasons"], [analysis_reasons.NO_EFFECTS])

    def test_only_the_calling_code_can_say_that_the_records_are_observations(self):
        interaction, = analyze(self.envelope("git-worktree-adapter"), observed=True)["interactions"]
        self.assertEqual(interaction["classification"], INDEPENDENT)
        with self.assertRaises(TypeError):
            analyze(self.envelope("git-worktree-adapter"), True)


class ReportTests(unittest.TestCase):
    def test_the_report_names_the_path_rule_set_and_stays_valid(self):
        schema = json.loads((ROOT / "schemas/0.1.0-alpha/analysis-report.schema.json").read_text(encoding="utf-8"))
        report = analyze([record("left", [("write", "src")]), record("right", [("write", "src/a.py")]),
                          record("third", [("write", "README.md")]), record("fourth", [("write", "readme.md")])])
        Draft202012Validator(schema).validate(report)
        self.assertEqual(analysis.RULE_SET, analysis_reasons.RULE_SET_PATHS)
        self.assertEqual(report["analyzer"]["ruleSet"], analysis_reasons.RULE_SET_PATHS)
        self.assertEqual({item["evidence"]["ruleSet"] for item in report["interactions"]},
                         {analysis_reasons.RULE_SET_PATHS})
        self.assertFalse(report["executionAuthorization"])
        self.assertFalse(any("exact-string" in limit for limit in report["limits"]))

    def test_every_reason_the_analyzer_writes_has_a_shadow_code(self):
        seen = set()
        for left, right, _, _ in CASES:
            for kinds in (("write", "write"), ("read", "read"), ("emit", "write")):
                for coverage in ("complete", "partial"):
                    interaction = pair([(kinds[0], left)], [(kinds[1], right)], left={"coverage": coverage})
                    seen.update(interaction["reasons"])
        seen.update(pair([], [("write", "a")])["reasons"])
        seen.update(pair([("write", "a")], [("write", "b")], left={"read_versions": {"c": 1}})["reasons"])
        seen.update(pair([("write", "a")], [("write", "b")], right={"dependencies": ["left"]})["reasons"])
        self.assertTrue(seen <= set(system_one_shadow.REASON_TABLE), seen - set(system_one_shadow.REASON_TABLE))
        self.assertTrue(set(analysis_reasons.UNDECIDED_PATH.values()) <= seen)
        self.assertTrue({analysis_reasons.OVERLAPPING_WRITE, analysis_reasons.PATHS_DISJOINT,
                         analysis_reasons.PATHS_NO_WRITE_CONFLICT, analysis_reasons.NO_EFFECTS} <= seen)

    def test_the_answer_does_not_depend_on_the_order_of_the_operations(self):
        left, right = [("write", "src/*.py"), ("write", "README.md")], [("write", "readme.md"), ("read", "/etc/x")]
        first = analyze([record("a", left), record("b", right)])
        second = analyze([record("b", right), record("a", left)])
        self.assertEqual(first, second)
        swapped, = analyze([record("a", right), record("b", left)])["interactions"]
        self.assertEqual(swapped["classification"], first["interactions"][0]["classification"])
        self.assertEqual(swapped["reasons"], first["interactions"][0]["reasons"])


class PairwiseRuleTests(unittest.TestCase):
    """The indexed comparison gives what `footprint_overlap.compare` gives pair by pair."""

    POOL = ("a", "a/b", "a/b/c", "A/b", "a/B/c", "./a", "a/", "b", "b/c", "ab", ".", "", "/a", "/a/b", "/",
            "a/*.py", "a/../b", "a%2Fb", "a\\b", "a#x", "caf\u00e9", "cafe\u0301/x",
            "repo://app/a", "repo://app/a/b", "repo://app/A", "repo://app", "repo://other/a", "repo://app/a*",
            "git://x/a", "git://x/a/b", "git://x/A", "git://y/a", "git://x/a*", "git://x/a*/b",
            "git-unsupported://x/a?operation=one", "file:///a", "file:///a/b",
            "tool://search", "tool://search/web", "tool://fetch", "db://main", "service://mail",
            # Segments whose folded form is not one name: a separator, a stream mark or dots that
            # normalization writes, a segment that folds to nothing, and one that reads as "..".
            "a\uff0fb", "a\uff0f", "\uff0f", "a\uff0fb\uff0fc", "a:s\uff0fb/c", "a\uff1as/c", "x\uff0fa:s\uff0fb",
            "\u2025", "a/\u2025/b", "\uff0e\uff0e", "..:s", "..\u200c", "...", "a/...", "a/.../b", "a/ /b", ":s",
            "a/:s/b", "a/\u200c", " a", "a ", "a\t/b", "a\u00a0", "a\u200b/b", "\uff41/b", "a/b:12",
            # Quotation marks around a segment, and ``file:`` with no ``//``.
            '"a"', "`a/b`", "'a'/b", '"..', "file:a", "file:a/b", "FILE:b", "file:../a", "file:a*",
            # Two ``file:`` resources with no ``//`` that both readings join, and ones they do not.
            "file:a/", "file:a/b/c", "FILE:a", "FILE:a/b", "file:./a", "file:/a", "file:/a/b", "file:", "file:a*/b",
            # Punctuation after a closing mark, and a decorated resource of another scheme.
            '"a",', "`a/b`;", '"..",', 'repo://app/"a",', '"tool://search"', " tool://search/web", "\u200bdb://main",
            '"tool://search/*', '"repo://app/a"',
            "repo://app/a\uff0fb", "repo://app/\u2025", "repo://app/a/...", 'repo://app/"a"',
            "git://x/a\uff0fb", "git://x/..", "git://x/a/...", "git://x/a:s\uff0fb/c", "git://x/`a`",
            "file:///a\uff0fb", "file:///...")
    KINDS = ("read", "write")

    def brute(self, left, right):
        shared, written, causes = set(), False, set()
        for one, one_kinds in left.items():
            for other, other_kinds in right.items():
                decision, cause = footprint_overlap.compare(one, other)
                write = bool((one_kinds | other_kinds) & analysis.WRITE_LIKE)
                if decision == footprint_overlap.CONFLICT:
                    shared.update((one, other))
                    written = written or write
                elif decision == footprint_overlap.UNKNOWN and write:
                    causes.add(cause)
        return sorted(shared), written, [cause for cause in footprint_overlap.UNKNOWN_CAUSES if cause in causes]

    def test_a_write_behind_a_decorated_scheme_counts_whatever_its_position(self):
        items = [('"s3://b/k"', {"write"}), (" s3://b/x", {"read"})]
        right = {"s3://b/k": {"read"}}
        for left in (dict(items), dict(reversed(items))):
            with self.subTest(left=left):
                self.assertEqual(analysis.footprint_overlaps(left, right), ([], False, ["scheme"]))

    def test_random_footprints_agree_with_the_pairwise_rule(self):
        generator = random.Random(20261224)
        pool = [item for item in self.POOL if item]
        for round_number in range(3000):
            left = {generator.choice(pool): {generator.choice(self.KINDS)} for _ in range(generator.randint(0, 5))}
            right = {generator.choice(pool): {generator.choice(self.KINDS)} for _ in range(generator.randint(0, 5))}
            with self.subTest(round=round_number, left=left, right=right):
                self.assertEqual(analysis.footprint_overlaps(left, right), self.brute(left, right))

    def test_many_spellings_of_few_names_agree_with_the_pairwise_rule(self):
        generator = random.Random(8)
        for round_number in range(300):
            def side():
                return {"/".join(generator.choice(("ab", "Ab", "aB", "AB", ".", "ab.")) for _ in range(generator.randint(1, 3))):
                        {generator.choice(self.KINDS)} for _ in range(12)}
            left, right = side(), side()
            with self.subTest(round=round_number):
                self.assertEqual(analysis.footprint_overlaps(left, right), self.brute(left, right))

    def test_thousands_of_names_that_differ_only_in_letter_case_take_seconds(self):
        def names(first):
            return ["".join(letter.upper() if number >> bit & 1 else letter for bit, letter in enumerate("abcdefghijklmn"))
                    for number in range(first, first + 8000)]
        for ending in ("", "/f"):  # the names of files, and of directories with a file
            left, right = ({name + ending + (suffix if ending else ""): {"write"} for name in names(first)}
                           for first, suffix in ((0, "1"), (8000, "2")))
            started = time.perf_counter()
            self.assertEqual(analysis.footprint_overlaps(left, right), ([], False, ["case-or-unicode"]))
            self.assertLess(time.perf_counter() - started, 5)  # 64 million pairs took 20 s

    def test_the_check_of_the_caller_ends_a_comparison(self):
        records = [record(name, [("write", f"{name}/{number}") for number in range(50)]) for name in ("a", "b")]
        total = []
        analysis.analyze({"analysisInputVersion": "0.1.0-alpha", "source": {"kind": "test", "description": "test"},
                          "operations": records}, check=lambda: total.append(1))
        self.assertGreaterEqual(len(total), 200)  # each path once for its index and once when it is compared
        for stop in (1, 60, 120, 199):
            calls = []

            def check():
                calls.append(1)
                if len(calls) == stop:
                    raise TimeoutError
            with self.subTest(stop=stop), self.assertRaises(TimeoutError):
                analysis.analyze({"analysisInputVersion": "0.1.0-alpha", "source": {"kind": "test", "description": "test"},
                                  "operations": records}, check=check)
            self.assertEqual(len(calls), stop)

    def test_every_pair_of_the_pool_agrees_with_the_pairwise_rule(self):
        pool = [item for item in self.POOL if item]
        for one in pool:
            for other in pool:
                for kinds in (("read", "read"), ("write", "read"), ("read", "write")):
                    left, right = {one: {kinds[0]}}, {other: {kinds[1]}}
                    self.assertEqual(analysis.footprint_overlaps(left, right), self.brute(left, right), (one, other))

    def test_one_very_deep_resource_costs_time_and_memory_in_proportion_to_its_length(self):
        deep = "/".join(["d"] * 10000)
        left, right = {deep: {"write"}, "other/" + deep: {"read"}}, {deep + "/leaf": {"write"}, "d/d": {"read"}}
        tracemalloc.start()
        started = time.perf_counter()
        try:
            shared, written, causes = analysis.footprint_overlaps(left, right)
            elapsed = time.perf_counter() - started
            _, peak = tracemalloc.get_traced_memory()
        finally:
            tracemalloc.stop()
        self.assertEqual((shared, written, causes), (sorted([deep, deep + "/leaf", "d/d"]), True, []))
        # Linear in the 60,000 bytes of input. The index of every prefix took hundreds of megabytes here.
        self.assertLess(peak, 8 * 1024 * 1024)
        self.assertLess(elapsed, 10)
        interaction = pair([("write", deep)], [("write", deep + "/leaf")])
        self.assertEqual(interaction["classification"], "conflicting")

    def test_two_large_footprints_are_compared_without_a_pair_by_pair_scan(self):
        left = {f"src/pkg{index // 50}/module{index}.py": {"write"} for index in range(4000)}
        right = {f"lib/pkg{index // 50}/module{index}.py": {"write"} for index in range(4000)}
        right["src/pkg3"] = {"read"}
        with mock.patch.object(footprint_overlap, "compare", wraps=footprint_overlap.compare) as compare, \
                mock.patch.object(analysis, "_parse", wraps=footprint_overlap._parse) as parse:
            shared, written, causes = analysis.footprint_overlaps(left, right)
        self.assertEqual(len(shared), 51)
        self.assertTrue(written)
        self.assertEqual(causes, [])
        self.assertEqual(parse.call_count, len(left) + len(right))
        self.assertEqual(compare.call_count, 0)


if __name__ == "__main__":
    unittest.main()
