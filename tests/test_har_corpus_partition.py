# SPDX-License-Identifier: AGPL-3.0-only
"""SPEC-082 T006 (REQ-004 / SC-004): seeded, stratified lineage and partition assignment.

Lineages are the connected components of the REQ-004 relation edges, every candidate
gets a stratum with its evidence, whole lineages are assigned per stratum with a
recorded seed, a target that cannot be met refuses, and the dry-run manifest candidate
passes the T004 validator. Nothing here freezes an assignment.
"""
from __future__ import annotations

import contextlib
import io
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import har_corpus_partition as part  # noqa: E402
from agent_braid import harness_task_corpus as corpus  # noqa: E402

PROPORTIONS = {"discovery": 40, "holdout": 40, "private-holdout": 20}
SEED = 20261201


def entry(pr: int, specs=(), modules=("tests/test_a.py",)) -> dict:
    return {"status": "candidate", "pr": pr, "subject": f"fix: change {pr} (#{pr})",
            "specFeatures": sorted(specs), "testModules": sorted(m for m in modules if "/test_" in m),
            "preFixCommit": f"{pr:040x}", "fixCommit": f"{pr + 1:040x}", "mergeDate": "2026-10-01"}


def tasks_for(entries, extra_paths=None) -> list[dict]:
    extra_paths = extra_paths or {}
    return [part.task_input(e, sorted(set(e["testModules"]) | set(extra_paths.get(e["pr"], ()))))
            for e in entries]


def spread(n: int) -> list[dict]:
    """n unrelated candidates: distinct spec features and test modules."""
    return [entry(100 + i, specs=(f"{100 + i:03d}",), modules=(f"tests/test_m{i}.py",)) for i in range(n)]


class EdgeTests(unittest.TestCase):
    def test_shared_spec_feature_is_an_edge(self):
        tasks = tasks_for([entry(1, ("061",), ("tests/test_a.py",)), entry(2, ("061",), ("tests/test_b.py",))])
        edges = part.build_edges(tasks)
        self.assertEqual([(e["from"], e["to"], e["relation"]) for e in edges], [("pr-1", "pr-2", "shared-spec")])
        self.assertIn("061", edges[0]["evidence"])

    def test_shared_test_module_and_fixture_file_are_edges(self):
        tasks = tasks_for([entry(1, (), ("tests/test_a.py",)), entry(2, (), ("tests/test_a.py",)),
                           entry(3, (), ("tests/test_c.py",)), entry(4, (), ("tests/test_d.py",))],
                          extra_paths={3: ["tests/fixtures/x.json"], 4: ["tests/fixtures/x.json"]})
        edges = part.build_edges(tasks)
        self.assertEqual({(e["from"], e["to"], e["relation"]) for e in edges},
                         {("pr-1", "pr-2", "shared-fixture"), ("pr-3", "pr-4", "shared-fixture")})

    def test_unrelated_candidates_have_no_edge(self):
        self.assertEqual(part.build_edges(tasks_for(spread(3))), [])

    def test_lineages_are_transitive_components(self):
        # 1-2 share a spec, 2-3 share a module, 4 stands alone: two lineages.
        tasks = tasks_for([entry(1, ("010",), ("tests/test_a.py",)), entry(2, ("010",), ("tests/test_b.py",)),
                           entry(3, ("020",), ("tests/test_b.py",)), entry(4, ("030",), ("tests/test_d.py",))])
        lineages = part.build_lineages(tasks, part.build_edges(tasks))
        self.assertEqual([sorted(l["taskIds"]) for l in lineages], [["pr-1", "pr-2", "pr-3"], ["pr-4"]])

    def test_relation_paths_outside_tests_are_refused(self):
        with self.assertRaises(part.PartitionError) as caught:
            part.task_input(entry(1), ["agent_braid/x.py"])
        self.assertEqual(caught.exception.code, "relation-path-outside-tests")


class StratumTests(unittest.TestCase):
    def test_repository_history_fix_is_repair_with_evidence(self):
        stratum, evidence = part.stratum_of(entry(5))
        self.assertEqual(stratum, "repair")
        self.assertIn("fix", evidence)

    def test_non_fix_or_non_candidate_is_refused(self):
        for bad in ({**entry(5), "subject": "feat: x (#5)"}, {**entry(5), "status": "excluded"}):
            with self.assertRaises(part.PartitionError) as caught:
                part.stratum_of(bad)
            self.assertEqual(caught.exception.code, "stratum-undecidable")

    def test_mixed_stratum_lineage_is_refused(self):
        lineage = {"lineageId": "lineage-01", "taskIds": ["a", "b"], "spec049Lineages": []}
        with self.assertRaises(part.PartitionError) as caught:
            part.lineage_stratum(lineage, {"a": "repair", "b": "continuity"})
        self.assertEqual(caught.exception.code, "lineage-mixes-strata")


class AssignmentTests(unittest.TestCase):
    def lineages(self, sizes, stratum="repair", labels=None):
        labels = labels or {}
        out, n = [], 0
        for i, size in enumerate(sizes):
            ids = [f"t{n + k:03d}" for k in range(size)]
            n += size
            out.append({"lineageId": f"lineage-{i:02d}", "taskIds": ids, "stratum": stratum,
                        "spec049Lineages": labels.get(i, [])})
        return out

    def test_same_seed_same_assignment_and_whole_lineages(self):
        lin = self.lineages([1] * 10)
        first = part.assign(lin, PROPORTIONS, SEED, tolerance=10)
        self.assertEqual(first, part.assign(lin, PROPORTIONS, SEED, tolerance=10))
        counts = part.task_counts(lin, first)
        self.assertEqual(counts, {"discovery": 4, "holdout": 4, "private-holdout": 2, "unassigned": 0})

    def test_seed_changes_which_lineages_but_not_the_counts(self):
        lin = self.lineages([1] * 10)
        a, b = (part.assign(lin, PROPORTIONS, s, tolerance=10) for s in (1, 2))
        self.assertNotEqual(a, b)
        self.assertEqual(part.task_counts(lin, a), part.task_counts(lin, b))

    def test_strata_are_assigned_separately(self):
        lin = self.lineages([1] * 5) + [
            {**l, "lineageId": f"c-{l['lineageId']}", "taskIds": [f"c{t}" for t in l["taskIds"]],
             "stratum": "continuity"} for l in self.lineages([1] * 5)]
        result = part.assign(lin, PROPORTIONS, SEED, tolerance=20)
        for stratum in ("repair", "continuity"):
            chosen = [result[l["lineageId"]] for l in lin if l["stratum"] == stratum]
            self.assertEqual(sorted(chosen).count("discovery"), 2, stratum)
            self.assertEqual(sorted(chosen).count("holdout"), 2, stratum)

    def test_one_dominant_lineage_refuses_with_counts(self):
        lin = self.lineages([20, 4, 4, 2, 1, 1, 1, 1, 1, 1, 1])
        with self.assertRaises(part.PartitionError) as caught:
            part.assign(lin, PROPORTIONS, SEED, tolerance=10)
        self.assertEqual(caught.exception.code, "target-unmet")
        self.assertIn("discovery", caught.exception.detail)

    def test_wider_tolerance_accepts_the_same_input(self):
        lin = self.lineages([20, 4, 4, 2, 1, 1, 1, 1, 1, 1, 1])
        counts = part.task_counts(lin, part.assign(lin, PROPORTIONS, SEED, tolerance=20))
        self.assertEqual(sum(counts.values()), 37)
        self.assertGreater(counts["private-holdout"], 0)

    def test_partition_left_empty_refuses(self):
        with self.assertRaises(part.PartitionError) as caught:
            part.assign(self.lineages([1, 1]), PROPORTIONS, SEED, tolerance=100)
        self.assertEqual(caught.exception.code, "target-unmet")

    def test_unresolved_l3_stays_unassigned_and_l4_unqualified_is_not_held_out(self):
        lin = self.lineages([1] * 10, labels={0: ["L3"], 1: ["L4"]})
        for seed in range(30):
            result = part.assign(lin, PROPORTIONS, seed, tolerance=15, l3_status="unresolved", l4_qualifies=False)
            self.assertEqual(result["lineage-00"], "unassigned")
            self.assertNotEqual(result["lineage-01"], "holdout")

    def test_bad_inputs_refuse(self):
        lin = self.lineages([1] * 10)
        cases = [({"discovery": 50, "holdout": 40, "private-holdout": 20}, SEED, "proportions-not-100"),
                 (PROPORTIONS, -1, "invalid-seed"), (PROPORTIONS, 2 ** 64, "invalid-seed"),
                 (PROPORTIONS, True, "invalid-seed")]
        for proportions, seed, code in cases:
            with self.assertRaises(part.PartitionError) as caught:
                part.assign(lin, proportions, seed, tolerance=10)
            self.assertEqual(caught.exception.code, code)


class GuardTests(unittest.TestCase):
    def test_non_finite_or_out_of_range_tolerance_refuses(self):
        lin = AssignmentTests.lineages(None, [1] * 10)
        for tolerance in (float("nan"), float("inf"), -1, 101):
            with self.assertRaises(part.PartitionError) as caught:
                part.assign(lin, PROPORTIONS, SEED, tolerance=tolerance)
            self.assertEqual(caught.exception.code, "invalid-tolerance")

    def test_unqualified_l4_never_held_out_and_qualified_may_be(self):
        lin = AssignmentTests.lineages(None, [1, 1], labels={0: ["L4"], 1: ["L4"]})
        only_holdout = {"discovery": 50, "holdout": 50, "private-holdout": 0}
        with self.assertRaises(part.PartitionError):
            part.assign(lin, only_holdout, SEED, tolerance=10, l4_qualifies=False)
        result = part.assign(lin, only_holdout, SEED, tolerance=10, l4_qualifies=True)
        self.assertEqual(sorted(result.values()), ["discovery", "holdout"])

    def test_related_private_pair_leaks_into_no_public_field(self):
        entries = [entry(1, ("061",), ("tests/test_a.py",)), entry(2, ("061",), ("tests/test_b.py",))] + spread(8)
        # Largest lineage first goes to the largest target, here private-holdout.
        proposal = part.build_proposal(entries, {e["pr"]: e["testModules"] for e in entries}, seed=SEED,
                                       proportions={"discovery": 20, "holdout": 20, "private-holdout": 60},
                                       tolerance=10, selection_rule_sha256="a" * 64,
                                       assigned_at="2026-12-01T00:00:00Z")
        self.assertIn("pr-1", proposal["privateTaskIds"])
        self.assertEqual(proposal["summary"]["edgesByRelation"]["shared-spec"], 1)
        text = json.dumps(proposal["manifestCandidate"])
        self.assertNotIn('"pr-1"', text)
        self.assertNotIn('"pr-2"', text)


class BridgeTests(unittest.TestCase):
    """REQ-004 amendment of 2026-12-01: the one candidate whose shared spec features alone
    connect otherwise separate lineages is its own lineage."""

    def hub(self, hub_modules=("tests/test_hub.py",)):
        # pr-1 shares spec 010 with the whole 2-3 family and 020 with the whole 4-5 family.
        return tasks_for([entry(1, ("010", "020"), hub_modules),
                          entry(2, ("010",), ("tests/test_b.py",)), entry(3, ("010",), ("tests/test_c.py",)),
                          entry(4, ("020",), ("tests/test_d.py",)), entry(5, ("020",), ("tests/test_e.py",))])

    def test_spec_bridge_is_its_own_lineage(self):
        tasks = self.hub()
        edges = part.build_edges(tasks)
        self.assertEqual(len(part.build_lineages(tasks, edges)), 1)  # the rule before the amendment
        self.assertEqual(part.bridge_candidates(tasks, edges), ["pr-1"])
        kept, dropped = part.split_bridge_edges(edges, ["pr-1"])
        self.assertEqual(len(dropped), 4)
        lineages = part.build_lineages(tasks, kept)
        self.assertEqual([l["taskIds"] for l in lineages], [["pr-1"], ["pr-2", "pr-3"], ["pr-4", "pr-5"]])

    def test_bridge_with_a_fixture_edge_into_one_family_still_qualifies_and_all_its_edges_drop(self):
        tasks = self.hub(hub_modules=("tests/test_b.py",))
        edges = part.build_edges(tasks)
        self.assertEqual(part.bridge_candidates(tasks, edges), ["pr-1"])
        kept, dropped = part.split_bridge_edges(edges, ["pr-1"])
        self.assertEqual({e["relation"] for e in dropped}, {"shared-spec", "shared-fixture"})
        self.assertEqual(len(part.build_lineages(tasks, kept)), 3)

    def test_negative_control_fixture_alone_joining_families_is_not_a_bridge(self):
        # pr-1 joins 2 (spec) and 4 (fixture only): spec neighbours lie in one lineage.
        tasks = tasks_for([entry(1, ("010",), ("tests/test_d.py",)), entry(2, ("010",), ("tests/test_b.py",)),
                           entry(4, ("020",), ("tests/test_d.py",)), entry(5, ("020",), ("tests/test_e.py",))])
        self.assertEqual(part.bridge_candidates(tasks, part.build_edges(tasks)), [])

    def test_negative_control_shared_pr_edge_disqualifies(self):
        tasks = self.hub()
        edges = part.build_edges(tasks) + [{"from": "pr-1", "to": "pr-2", "relation": "shared-pr", "evidence": "1"}]
        self.assertEqual(part.bridge_candidates(tasks, edges), [])

    def test_negative_control_spec_edges_into_one_family_are_not_a_bridge(self):
        tasks = tasks_for([entry(1, ("010", "020"), ("tests/test_a.py",)), entry(2, ("010", "030"), ("tests/test_b.py",)),
                           entry(3, ("020", "030"), ("tests/test_c.py",))])
        self.assertEqual(part.bridge_candidates(tasks, part.build_edges(tasks)), [])

    def test_negative_control_leaf_and_unrelated_candidates_are_not_bridges(self):
        tasks = tasks_for([entry(1, ("010",), ("tests/test_a.py",)), entry(2, ("010",), ("tests/test_b.py",))]
                          + spread(2))
        self.assertEqual(part.bridge_candidates(tasks, part.build_edges(tasks)), [])

    def test_more_than_one_bridge_refuses_instead_of_widening(self):
        # A spec chain 1-2-3: pr-2 is a bridge, and so is every interior link of a longer chain.
        tasks = tasks_for([entry(1, ("010",), ("tests/test_a.py",)), entry(2, ("010", "020"), ("tests/test_b.py",)),
                           entry(3, ("020", "030"), ("tests/test_c.py",)), entry(4, ("030",), ("tests/test_d.py",))])
        with self.assertRaises(part.PartitionError) as caught:
            part.bridge_candidates(tasks, part.build_edges(tasks))
        self.assertEqual(caught.exception.code, "bridge-not-unique")

    def test_proposal_records_bridge_and_dropped_edges_and_validates(self):
        entries = [entry(1, ("010", "020"), ("tests/test_hub.py",)),
                   entry(2, ("010",), ("tests/test_b.py",)), entry(4, ("020",), ("tests/test_d.py",))] + spread(7)
        proposal = part.build_proposal(entries, {e["pr"]: e["testModules"] for e in entries}, seed=SEED,
                                       proportions=PROPORTIONS, tolerance=10, selection_rule_sha256="a" * 64,
                                       assigned_at="2026-12-01T00:00:00Z")
        summary = proposal["summary"]
        self.assertEqual(summary["bridgeCandidates"], 1)
        self.assertEqual(summary["bridgeEdgesNotMerged"], {"shared-spec": 2, "shared-fixture": 0})
        self.assertEqual(summary["lineageSizes"], [1] * 10)
        corpus.validate_manifest(proposal["manifestCandidate"])
        self.assertTrue(all("pr-1" not in (e["from"], e["to"]) for e in proposal["manifestCandidate"]["edges"]))
        self.assertEqual(proposal["bridge"]["taskIds"], ["pr-1"])
        recorded = proposal["bridge"]["edgesNotMerged"]
        self.assertEqual([e["evidence"] for e in recorded], ["010", "020"])
        self.assertEqual(summary["evidenceSha256"]["bridgeEdges"], part._digest(recorded))
        self.assertEqual(summary["bridgeSpecFeatureCounts"], [2])

    def test_no_bridge_changes_nothing(self):
        entries = spread(10)
        proposal = part.build_proposal(entries, {e["pr"]: e["testModules"] for e in entries}, seed=SEED,
                                       proportions=PROPORTIONS, tolerance=10, selection_rule_sha256="a" * 64,
                                       assigned_at="2026-12-01T00:00:00Z")
        self.assertEqual(proposal["summary"]["bridgeCandidates"], 0)
        self.assertEqual(proposal["bridge"], {"taskIds": [], "edgesNotMerged": []})

    def test_negative_control_unresolved_edge_disqualifies(self):
        tasks = self.hub()
        edges = part.build_edges(tasks) + [{"from": "pr-1", "to": "pr-2", "relation": "unresolved", "evidence": "?"}]
        self.assertEqual(part.bridge_candidates(tasks, edges), [])

    def test_two_bridges_stop_the_proposal(self):
        entries = [entry(1, ("010",), ("tests/test_a.py",)), entry(2, ("010", "020"), ("tests/test_b.py",)),
                   entry(3, ("020", "030"), ("tests/test_c.py",)), entry(4, ("030",), ("tests/test_d.py",))] + spread(6)
        with self.assertRaises(part.PartitionError) as caught:
            part.build_proposal(entries, {e["pr"]: e["testModules"] for e in entries}, seed=SEED,
                                proportions=PROPORTIONS, tolerance=10, selection_rule_sha256="a" * 64,
                                assigned_at="2026-12-01T00:00:00Z")
        self.assertEqual(caught.exception.code, "bridge-not-unique")


class ManifestTests(unittest.TestCase):
    def build(self, n=10, tolerance=10):
        entries = spread(n)
        return part.build_proposal(entries, {e["pr"]: e["testModules"] for e in entries}, seed=SEED,
                                   proportions=PROPORTIONS, tolerance=tolerance,
                                   selection_rule_sha256="a" * 64, assigned_at="2026-12-01T00:00:00Z")

    def test_manifest_candidate_is_draft_and_validator_accepted(self):
        proposal = self.build()
        manifest = proposal["manifestCandidate"]
        corpus.validate_manifest(manifest)
        self.assertEqual(manifest["status"], "draft")
        self.assertFalse(manifest["executionAuthorization"])
        self.assertEqual(manifest["assignment"]["seed"], SEED)

    def test_private_tasks_never_appear_in_public_fields(self):
        proposal = self.build()
        manifest = proposal["manifestCandidate"]
        public_ids = {t["taskId"] for t in manifest["tasks"]}
        private = proposal["privateTaskIds"]
        self.assertEqual(len(private), 2)
        self.assertFalse(public_ids & set(private))
        text = json.dumps(manifest)
        for task_id in private:
            self.assertNotIn(f'"{task_id}"', text)
        self.assertEqual(sum(manifest["privateHoldout"]["countsByStratum"].values()), 2)

    def test_summary_has_counts_and_no_subjects(self):
        proposal = self.build()
        summary = json.dumps(proposal["summary"])
        self.assertNotIn("fix:", summary)
        self.assertEqual(proposal["summary"]["tasksByPartition"]["private-holdout"], 2)
        self.assertEqual(proposal["summary"]["lineageSizes"], [1] * 10)
        self.assertEqual(len(proposal["summary"]["evidenceSha256"]["strata"]), 64)


class CliTests(unittest.TestCase):
    def test_cli_requires_dry_run_and_seed(self):
        for argv in (["--seed", "1"], ["--dry-run"]):
            with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                part.main(argv)

    def test_cli_refuses_output_inside_the_repository(self):
        with self.assertRaises(part.PartitionError) as caught:
            part.check_output(ROOT / "specs/082-harness-task-qa-infra-controls/corpus/manifest.json")
        self.assertEqual(caught.exception.code, "output-inside-repository")


if __name__ == "__main__":
    unittest.main()
