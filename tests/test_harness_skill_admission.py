# SPDX-License-Identifier: AGPL-3.0-only
"""SPEC-092 T009 controls for G5 skill admission and G6 context checkpoints (offline)."""
from fractions import Fraction
from hashlib import sha256
import json
from pathlib import Path
import unittest
from unittest import mock

from agent_braid import harness_experience as exp
from agent_braid import harness_skill_admission as sa
from agent_braid.system_one import canonical

FIXTURE = Path(__file__).parent / "fixtures" / "spec092-skill-admission.json"
INPUTS_SHA256 = "510b6c502f06186242a0a6bdfbba1715e668e8db3efdf3244e2e3c7ed8077ca0"
SKILLS = [{"name": "alpha-review", "description": "Review database migration rollback"},
          {"name": "beta-design", "description": "Design endpoint pagination"}]


def corpus() -> dict:
    return json.loads(FIXTURE.read_text(encoding="utf-8"))


def run_case(data: dict, case: dict) -> dict:
    names = case["skillNames"]
    pool = data["skills"] if names is None else [s for s in data["skills"] if s["name"] in names]
    return sa.admit_skill(case["request"], pool)


class CorpusTests(unittest.TestCase):
    def test_inputs_are_pinned_by_sha256(self):
        data = corpus()
        inputs = {"skills": data["skills"], "cases": data["cases"]}
        self.assertEqual(sha256(canonical(inputs)).hexdigest(), INPUTS_SHA256)
        self.assertEqual(data["inputsSha256"], INPUTS_SHA256)

    def test_constants_match_the_pinned_values(self):
        c = corpus()["constants"]
        self.assertEqual((Fraction(c["floor"]), c["minTerms"], Fraction(c["margin"])),
                         (sa.FLOOR, sa.MIN_TERMS, sa.MARGIN))

    def test_recorded_results_and_counts_are_reproduced_byte_identically(self):
        data = corpus()
        got = [{"id": case["id"], **{k: v for k, v in run_case(data, case).items()
                                     if k in ("outcome", "skill", "reason", "score", "runnerUp")}}
               for case in data["cases"]]
        self.assertEqual(canonical(got), canonical(data["expected"]))
        counts = {"admitted": sum(r["outcome"] == "admitted" for r in got),
                  "abstained": sum(r["outcome"] == "abstained" for r in got)}
        self.assertEqual(counts, {k: data["counts"][k] for k in counts})
        self.assertEqual(counts, {"admitted": 12, "abstained": 12})
        reasons: dict[str, int] = {}
        for r in got:
            if "reason" in r:
                reasons[r["reason"]] = reasons.get(r["reason"], 0) + 1
        self.assertEqual(dict(sorted(reasons.items())), data["counts"]["byReason"])

    def test_every_reason_and_both_outcomes_occur_in_the_corpus(self):
        data = corpus()
        self.assertEqual(set(data["counts"]["byReason"]),
                         {"no-skills", "too-few-terms", "below-floor", "near-tie"})
        self.assertTrue(data["counts"]["admitted"] and data["counts"]["abstained"])

    def test_scores_are_exact_rationals(self):
        data = corpus()
        for row in data["expected"]:
            for key in ("score", "runnerUp"):
                num, den = row[key].split("/")
                self.assertEqual(Fraction(int(num), int(den)).denominator, int(den), row)

    def test_near_tie_abstains_with_its_reason(self):
        data = corpus()
        case = next(c for c in data["cases"] if c["id"] == "c16")
        result = run_case(data, case)
        self.assertEqual((result["outcome"], result["reason"]), ("abstained", "near-tie"))
        self.assertNotIn("skill", result)
        self.assertLess(Fraction(result["score"]) - Fraction(result["runnerUp"]), sa.MARGIN)

    def test_single_matching_skill_is_judged_against_a_runner_up_of_zero(self):
        data = corpus()
        case = next(c for c in data["cases"] if c["id"] == "c01")
        result = run_case(data, case)
        self.assertEqual((result["outcome"], result["runnerUp"]), ("admitted", "0/1"))
        lone = sa.admit_skill(case["request"], [data["skills"][0]])
        self.assertEqual((lone["outcome"], lone["runnerUp"]), ("admitted", "0/1"))
        self.assertGreaterEqual(Fraction(lone["score"]), sa.FLOOR)

    def test_every_result_denies_execution_authorization(self):
        data = corpus()
        for case in data["cases"]:
            self.assertIs(run_case(data, case)["executionAuthorization"], False)


class AdmissionTests(unittest.TestCase):
    def test_no_skills_and_bounds(self):
        self.assertEqual(sa.admit_skill("review database", [])["reason"], "no-skills")
        many = [{"name": f"s{i}", "description": "x"} for i in range(sa.MAX_SKILLS + 1)]
        for bad, reason in ((many, "too-many-skills"), ("abc", "invalid-skills"),
                            ([{"name": "a"}], "invalid-skills"),
                            ([{"name": "bad name", "description": ""}], "invalid-skills"),
                            (SKILLS + SKILLS, "duplicate-skill")):
            with self.assertRaises(sa.AdmissionError) as ctx:
                sa.admit_skill("review", bad)
            self.assertEqual(ctx.exception.reason, reason)
        with self.assertRaises(sa.AdmissionError):
            sa.admit_skill("x" * (sa.MAX_REQUEST_CHARS + 1), SKILLS)
        full = [{"name": f"s{i}", "description": "x"} for i in range(sa.MAX_SKILLS)]
        self.assertEqual(sa.admit_skill("review", full)["reason"], "too-few-terms")

    def test_tokens_are_lowercase_ascii_words_of_three_letters_without_stop_words(self):
        self.assertEqual(sa.tokens("The DB-Migration, a go!  Résumé café"),
                         ["migration", "sum", "caf"])

    def test_result_is_independent_of_skill_order(self):
        data = corpus()
        forward = sa.admit_skill("Review the migration rollback plan and the test suite upgrade",
                                 data["skills"])
        backward = sa.admit_skill("Review the migration rollback plan and the test suite upgrade",
                                  list(reversed(data["skills"])))
        self.assertEqual(forward, backward)

    def test_mutation_controls_each_check_matters(self):
        data = corpus()
        by_id = {c["id"]: c for c in data["cases"]}
        # Margin check removed: the near-tie is admitted.
        with mock.patch.object(sa, "MARGIN", Fraction(-1)):
            self.assertEqual(run_case(data, by_id["c16"])["outcome"], "admitted")
        # Floor check removed: the below-floor case is admitted.
        with mock.patch.object(sa, "FLOOR", Fraction(0)):
            self.assertEqual(run_case(data, by_id["c19"])["outcome"], "admitted")
        # Minimum-term check removed: a one-word request is admitted.
        with mock.patch.object(sa, "MIN_TERMS", 0), mock.patch.object(sa, "FLOOR", Fraction(0)):
            self.assertEqual(run_case(data, by_id["c15"])["outcome"], "admitted")
        # Constants moved: the pinned reproduction no longer holds.
        with mock.patch.object(sa, "MARGIN", Fraction(1)):
            got = [run_case(data, c)["outcome"] for c in data["cases"]]
            self.assertNotEqual(got, [r["outcome"] for r in data["expected"]])


class CheckpointTests(unittest.TestCase):
    def feed(self, usage, window=100):
        state, fired = sa.CheckpointState(), []
        for used in usage:
            state, record = sa.context_checkpoint(state, used, window)
            if record:
                fired.append((record["threshold"], used))
        return fired

    def test_each_threshold_fires_once_when_first_reached(self):
        self.assertEqual(self.feed([10, 89, 90, 91, 95, 96, 99, 100]), [("0.90", 90), ("0.96", 96)])

    def test_oscillation_around_a_threshold_fires_once(self):
        self.assertEqual(self.feed([89, 90, 89, 90, 91, 89, 90, 96, 95, 96]),
                         [("0.90", 90), ("0.96", 96)])

    def test_staying_below_never_fires(self):
        self.assertEqual(self.feed([0, 50, 89, 89, 10]), [])
        self.assertEqual(self.feed([8999], window=10000), [])

    def test_exact_integer_boundary(self):
        self.assertEqual(self.feed([9000], window=10000), [("0.90", 9000)])
        self.assertEqual(self.feed([9599], window=10000), [("0.90", 9599)])
        self.assertEqual(self.feed([9600], window=10000), [("0.96", 9600)])

    def test_a_jump_past_both_emits_one_record_for_the_higher_threshold(self):
        self.assertEqual(self.feed([10, 97, 98, 100]), [("0.96", 97)])

    def test_state_is_immutable_and_the_caller_holds_it(self):
        state = sa.CheckpointState()
        new, record = sa.context_checkpoint(state, 95, 100)
        self.assertEqual(state.fired, ())
        self.assertEqual(new.fired, ("0.90",))
        self.assertEqual(sa.context_checkpoint(new, 95, 100), (new, None))
        self.assertEqual(sa.context_checkpoint(state, 95, 100)[1], record)

    def test_invalid_input_refuses(self):
        for args in ((sa.CheckpointState(), -1, 100), (sa.CheckpointState(), 1, 0),
                     (sa.CheckpointState(), True, 100), (sa.CheckpointState(), 1.5, 100),
                     ((), 1, 100), (sa.CheckpointState(("0.50",)), 1, 100)):
            with self.assertRaises(sa.AdmissionError):
                sa.context_checkpoint(*args)

    def test_mutation_control_a_threshold_that_refires(self):
        # Without the fired-state check, oscillation would fire repeatedly; emulate by passing
        # a fresh state each call and show the count then differs from the stateful run.
        fresh = [sa.context_checkpoint(sa.CheckpointState(), u, 100)[1] for u in (90, 89, 90)]
        self.assertEqual(sum(r is not None for r in fresh), 2)
        self.assertEqual(len(self.feed([90, 89, 90])), 1)

    def record(self, used=96, window=100):
        return sa.context_checkpoint(sa.CheckpointState(), used, window)[1]

    def test_proposal_is_stored_quarantined_and_never_active(self):
        record = self.record()
        proposal = sa.checkpoint_proposal(record, "ckpt-1", 7)
        self.assertEqual(set(proposal), exp._PROPOSAL_KEYS)
        self.assertEqual(proposal["kind"], "inconclusive")
        self.assertTrue(proposal["cue"].isascii() and proposal["lesson"].isascii())
        self.assertEqual(proposal["evidence"], [{"sha256": sha256(canonical(record)).hexdigest(),
                                                  "observedAt": 7, "polarity": "supporting"}])
        store = exp.ExperienceStore().add(proposal, 7)
        entry = store.get("ckpt-1")
        self.assertEqual(entry.state, "quarantined")
        self.assertIsNone(entry.data["activation"])
        self.assertIs(entry.executionAuthorization, False)
        self.assertNotIn("active", {e.state for e in store.entries})

    def test_both_thresholds_store_as_quarantined(self):
        store = exp.ExperienceStore()
        for index, used in enumerate((90, 96)):
            record = sa.context_checkpoint(sa.CheckpointState(), used, 100)[1]
            store = store.add(sa.checkpoint_proposal(record, f"ckpt-{index}", 3), 3)
        self.assertEqual([e.state for e in store.entries], ["quarantined", "quarantined"])

    def test_stored_entry_is_not_served_to_a_query(self):
        store = exp.ExperienceStore().add(sa.checkpoint_proposal(self.record(), "ckpt-1", 7), 7)
        applicability = store.get("ckpt-1").data["applicability"]
        context = {"taskStartedAt": 100, **applicability}
        result = store.query(context)
        self.assertEqual(result.served, ())
        self.assertEqual([i for i, _ in result.excluded], ["ckpt-1"])

    def test_proposal_rejects_a_forged_record(self):
        good = self.record()
        for bad in ({**good, "threshold": "0.50"}, {**good, "executionAuthorization": True},
                    {**good, "extra": 1}, {**good, "window": 0}, {k: v for k, v in good.items()
                                                                  if k != "used"}):
            with self.assertRaises(sa.AdmissionError):
                sa.checkpoint_proposal(bad, "ckpt-1", 1)
        with self.assertRaises(sa.AdmissionError):
            sa.checkpoint_proposal(good, "bad id", 1)

    def test_activation_still_needs_a_human_decision(self):
        store = exp.ExperienceStore().add(sa.checkpoint_proposal(self.record(), "ckpt-1", 7), 7)
        with self.assertRaises(exp.ExperienceError):
            store.activate("ckpt-1", {"kind": "automatic"}, 8)

    def test_record_denies_execution_authorization(self):
        self.assertIs(self.record()["executionAuthorization"], False)


class ImportTests(unittest.TestCase):
    def test_module_imports_only_the_standard_library_and_the_package(self):
        import ast
        tree = ast.parse(Path(sa.__file__).read_text(encoding="utf-8"))
        roots = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                roots.update(a.name.split(".")[0] for a in node.names)
            elif isinstance(node, ast.ImportFrom):
                roots.add("." if node.level else (node.module or "").split(".")[0])
        self.assertLessEqual(roots, {"__future__", "collections", "dataclasses", "fractions",
                                     "hashlib", "re", "typing", "."})


if __name__ == "__main__":
    unittest.main()
