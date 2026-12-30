# SPDX-License-Identifier: AGPL-3.0-only
"""A record of the harness says what its bytes say, for every reader that takes the record itself.

``dataclasses.replace`` refuses a field that the constructor does not take, with ``TypeError`` since Python 3.13 and
``ValueError`` before.
"""
import ast
from collections import OrderedDict
from dataclasses import replace
from hashlib import sha256
from pathlib import Path
from types import MappingProxyType
import unittest

from agent_braid import harness_assurance as assurance
from agent_braid import harness_assurance_receipts as receipts
from agent_braid import harness_assurance_risk as risk
from agent_braid import harness_auto_promotion as auto
from agent_braid import harness_components as components
from agent_braid import harness_costs as costs
from agent_braid import harness_evaluation as evaluation
from agent_braid import harness_experience as experience
from agent_braid import harness_hooks as hooks
from agent_braid import harness_integrity as integrity
from agent_braid import harness_lifecycle as lifecycle
from agent_braid import harness_orchestration as orchestration
from agent_braid import harness_plain as plain
from agent_braid import harness_pointers as pointers
from agent_braid import harness_promotion as promotion
from agent_braid import harness_records as records
from agent_braid import harness_refinement as refinement
from agent_braid import harness_regression as regression
from agent_braid import harness_skill_admission as admission
from agent_braid import harness_skills as skills
from agent_braid import harness_tools as tools
from agent_braid import harness_verification as verification
from agent_braid import system_one_promotion as system_promotion
from agent_braid.system_one import canonical, digest, freeze
from tests import test_harness_assurance as tassurance
from tests import test_harness_assurance_receipts as treceipts
from tests import test_harness_auto_promotion as tauto
from tests import test_harness_evaluation as tevaluation
from tests import test_harness_experience as texperience
from tests import test_harness_pointers as tpointers
from tests import test_harness_promotion as tpromotion
from tests import test_harness_verification as tverification
from tests.test_harness_costs import attempt as cost_attempt
from tests.test_harness_orchestration import (
    PROFILE, ROLE_FILES, TOOL_READ, compile_plan, handlers, make_spec_plan, reference, role, tool_checker, tool_helper)
from tests.test_harness_records import decision_wire
from tests.test_harness_skills import CONSTRAINTS, compiled
from tests.test_harness_tools import Scenario, compile_spec, make_exec_spec, make_spec

NOT_TAKEN = (TypeError, ValueError)


def subclassed(record, **changes):
    """The record as an instance of a subclass whose own ``__post_init__`` checks nothing."""
    kind = type(record)
    made = type("Other", (kind,), {"__post_init__": lambda self, *_: None})(record.canonical_bytes)
    for name, value in {**vars(record), **changes}.items():
        object.__setattr__(made, name, value)
    return made


class ProfileTests(unittest.TestCase):
    def setUp(self):
        extra = {"path": "roles/extra.md", "sha256": "1" * 64, "sizeBytes": 1}
        self.spec = make_spec_plan()
        self.spec["roles"][0]["context"] = [extra]
        self.other = {**PROFILE.data, "inventory": sorted([*PROFILE.data["inventory"], extra], key=lambda row: row["path"])}

    def test_a_plan_is_not_compiled_from_a_profile_with_other_data(self):
        with self.assertRaises(NOT_TAKEN):
            compile_plan(self.spec, profile=replace(PROFILE, data=self.other))

    def test_a_profile_that_was_changed_later_is_read_from_its_bytes(self):
        changed = components.parse_profile(PROFILE.canonical_bytes)
        object.__setattr__(changed, "data", self.other)
        with self.assertRaises(components.ProfileError) as caught:
            compile_plan(self.spec, profile=changed)
        self.assertEqual(caught.exception.reason, "context-outside-profile")

    def test_bytes_that_no_compiler_accepts_make_no_plan(self):
        raw = canonical({**self.other, "inventorySha256": digest(self.other["inventory"]), "executionAuthorization": True})
        self.spec["profileSha256"] = sha256(raw).hexdigest()
        with self.assertRaises(components.ProfileError):
            compile_plan(self.spec, profile=components.ComponentProfile(raw))

    def test_a_subclass_of_the_profile_gives_no_plan(self):
        with self.assertRaises(components.ProfileError) as caught:
            compile_plan(make_spec_plan(), profile=subclassed(PROFILE))
        self.assertEqual(caught.exception.reason, "profile-mismatch")

    def test_the_view_takes_canonical_bytes_only(self):
        self.assertEqual(components.ComponentProfile(PROFILE.canonical_bytes), PROFILE)
        for raw in (b"{", PROFILE.canonical_bytes + b" "):
            with self.assertRaises(components.ProfileError):
                components.ComponentProfile(raw)


class PlanTests(unittest.TestCase):
    def setUp(self):
        self.plan = compile_plan(make_spec_plan())
        spec = make_spec_plan()
        spec["roles"][1]["output"] = [{"name": "other", "type": "integer", "max": 100}]
        self.other = freeze({**self.plan.data, "spec": spec})
        self.handoff = canonical({
            "format": orchestration.HANDOFF_FORMAT, "planSha256": self.plan.sha256, "roleId": "docs", "dependencies": {},
            "outputs": {"other": 1}, "outputSha256": digest({"other": 1}),
            "artifacts": {"out/docs.md": "1" * 64}, "executionAuthorization": False})

    def verify(self, plan):
        return orchestration.verify_handoff(plan, "docs", self.handoff, expected_sha256=sha256(self.handoff).hexdigest())

    def test_no_handoff_is_accepted_for_a_plan_with_other_data(self):
        with self.assertRaises(NOT_TAKEN):
            self.verify(replace(self.plan, data=self.other))

    def test_a_subclass_that_skips_the_check_of_the_mark_is_no_plan(self):
        with self.assertRaises(components.ProfileError) as caught:
            self.verify(subclassed(self.plan, data=self.other))
        self.assertEqual(caught.exception.reason, "unknown-role")
        with self.assertRaises(components.ProfileError) as caught:
            orchestration.run_plan(subclassed(self.plan), handlers(), checker=lambda *_: True, files={})
        self.assertEqual(caught.exception.reason, "plan-drift")

    def test_a_copy_with_other_bytes_was_not_compiled(self):
        plan = compile_plan(make_spec_plan())
        with self.assertRaises(components.ProfileError) as caught:
            replace(plan, canonical_bytes=canonical({**plan.data, "order": []}))
        self.assertEqual(caught.exception.reason, "plan-not-compiled")


class SaysEqual(str):
    """A text that says that it is equal to every other one, for ``==`` and for ``!=``."""
    __hash__ = str.__hash__

    def __eq__(self, other):
        return True

    def __ne__(self, other):
        return False


class SaysEqualBytes(bytes):
    __hash__ = bytes.__hash__

    def __eq__(self, other):
        return True

    def __ne__(self, other):
        return False


CONTAINERS = (dict, OrderedDict, MappingProxyType)


class SaysHashOf(SaysEqual):
    """A text that is also found in a set that holds ``other``."""

    def __new__(cls, text, other):
        made = super().__new__(cls, text)
        made.other = other
        return made

    def __hash__(self):
        return hash(self.other)


class AllowlistTests(unittest.TestCase):
    """A contract, an allowlist and an exec record take bytes; the contracts of an allowlist are compared with its bytes when it is read."""

    def setUp(self):
        self.contract = compile_spec(make_spec(writes=["out/report.txt"], reads=[TOOL_READ]))
        self.allowlist = tools.compile_allowlist([self.contract])
        self.e3 = Scenario()

    def spec(self, *own):
        spec = make_spec_plan()
        spec["roles"][1] = role("docs", "docs", own=["out/docs.md", *own], tools=["count-words"])
        return spec

    def refused(self, reason, call, *args, **kwargs):
        with self.assertRaises(components.ProfileError) as caught:
            call(*args, **kwargs)
        self.assertEqual(caught.exception.reason, reason)

    def run_tool(self, allowlist):
        return tools.run_tool(allowlist, "count-words", {"label": "x"}, helpers={"count-words": tool_helper},
                              checkers={"count-words": tool_checker}, files=ROLE_FILES)

    def compile_exec(self, contract):
        spec = make_exec_spec(self.e3.contract, toolId=contract.tool_id)
        return tools.compile_exec(canonical(spec), expected_input_sha256=digest(spec), contract=contract)

    def test_no_copy_of_the_three_has_other_data_than_its_bytes(self):
        for record in (self.contract, self.allowlist, self.e3.record):
            with self.subTest(type(record).__name__), self.assertRaises(NOT_TAKEN):
                replace(record, data=record.data)

    def test_the_three_views_take_canonical_bytes_only(self):
        for record, *rest in ((self.contract,), (self.allowlist, self.allowlist.contracts), (self.e3.record,)):
            kind = type(record)
            self.assertEqual(kind(record.canonical_bytes, *rest), record)
            for raw in (b"{", record.canonical_bytes + b" "):
                with self.subTest(kind.__name__, raw=raw[:1]), self.assertRaises(components.ProfileError):
                    kind(raw, *rest)

    def test_no_allowlist_names_a_contract_by_other_data_than_its_bytes(self):
        named = freeze({**self.contract.data, "toolId": "other-tool"})
        object.__setattr__(self.contract, "data", named)
        for contract in (self.contract, subclassed(self.contract)):
            with self.subTest(type(contract).__name__):
                self.assertEqual(tools.compile_allowlist([contract]).data["tools"][0]["toolId"], "count-words")

    def test_no_allowlist_names_bytes_that_no_compiler_accepts(self):
        raw = canonical({**self.contract.data, "executionAuthorization": True})
        self.refused("unsupported-profile", tools.compile_allowlist, [tools.ToolContract(raw)])

    def test_no_exec_record_takes_the_tool_from_other_data_of_its_contract(self):
        contract = self.e3.contract
        self.compile_exec(contract)
        self.refused("invalid-allowlist", self.compile_exec, subclassed(contract))
        object.__setattr__(contract, "data", freeze({**contract.data, "toolId": "other-tool"}))
        self.refused("contract-set-mismatch", self.compile_exec, contract)

    def test_a_subclass_of_the_allowlist_or_of_the_exec_record_does_not_run(self):
        self.assertEqual(self.run_tool(self.allowlist).contract_sha256, self.contract.sha256)
        other = type("Other", (tools.ToolAllowlist,), {})(self.allowlist.canonical_bytes, self.allowlist.contracts)
        self.refused("invalid-allowlist", self.run_tool, other)
        self.refused("invalid-exec", self.e3.run, exec_record=subclassed(self.e3.record))

    def test_no_plan_takes_a_tool_that_writes_outside_its_role(self):
        self.refused("tool-scope-escalation", compile_plan, self.spec(), allowlist=self.allowlist)
        object.__setattr__(self.contract, "data", freeze({**self.contract.data, "writes": []}))
        changed = replace(self.allowlist, contracts=freeze({"count-words": self.contract}))
        self.refused("tool-scope-escalation", compile_plan, self.spec(), allowlist=changed)

    def test_no_plan_takes_a_contract_that_the_bytes_of_the_allowlist_do_not_name(self):
        other = compile_spec(make_spec(writes=["out/docs.md"], reads=[TOOL_READ]))
        changed = replace(self.allowlist, contracts=freeze({"count-words": other}))
        self.refused("contract-set-mismatch", compile_plan, self.spec(), allowlist=changed)

    def test_no_run_takes_a_contract_that_the_bytes_of_the_allowlist_do_not_name(self):
        plan = compile_plan(self.spec("out/report.txt"), allowlist=self.allowlist)
        limits = {**make_spec()["limits"], "timeoutMs": 2000}
        other = compile_spec(make_spec(writes=["out/report.txt"], reads=[TOOL_READ], limits=limits))
        row = {**self.allowlist.data["tools"][0], "contractSha256": SaysEqual(self.contract.sha256)}
        changed = replace(self.allowlist, contracts=freeze({"count-words": other}))
        self.refused("contract-drift", self.run_tool, changed)
        object.__setattr__(changed, "data", freeze({**self.allowlist.data, "tools": [row]}))
        self.refused("contract-drift", self.run_tool, changed)
        ran = []

        def docs(context, inputs):
            ran.append(context.tool("count-words", {"label": "x"}).contract_sha256)
            context.write("out/report.txt", b"x:3")
            context.write("out/docs.md", b"docs")
            return {"n": 0}

        def run(allowlist):
            return orchestration.run_plan(
                plan, {**handlers(), "docs": docs}, reference, files=ROLE_FILES, allowlist=allowlist,
                helpers={"count-words": tool_helper}, checkers={"count-words": tool_checker})

        self.assertEqual(run(self.allowlist).status, "completed")
        self.refused("contract-set-mismatch", run, changed)
        self.assertEqual(ran, [self.contract.sha256])


class RecordTests(unittest.TestCase):
    def setUp(self):
        self.record = records.encode("decision", decision_wire())

    def test_a_record_with_another_kind_or_other_data_is_not_compared(self):
        for change in ({"data": {**self.record.data, "marginMicros": 1}}, {"kind": "attempt-status"}):
            with self.subTest(change=list(change)), self.assertRaises(NOT_TAKEN):
                replace(self.record, **change)

    def test_a_subclass_of_the_record_is_not_compared(self):
        other = subclassed(self.record)
        for pair in ((other, self.record), (self.record, other)):
            with self.assertRaises(records.RecordError) as caught:
                records.compare(*pair)
            self.assertEqual(caught.exception.reason, "invalid-record")

    def test_a_record_that_was_changed_later_is_compared_by_its_bytes(self):
        changed = records.decode(self.record.canonical_bytes)
        object.__setattr__(changed, "data", {**self.record.data, "marginMicros": 1})
        self.assertEqual(records.compare(self.record, changed).data["differences"], ())

    def test_the_view_takes_canonical_bytes_only(self):
        for raw in (b"{}", b"[]", b"{", self.record.canonical_bytes + b" "):
            with self.subTest(raw=raw[:4]), self.assertRaises(records.RecordError):
                records.Record(raw)


class SkillTests(unittest.TestCase):
    def setUp(self):
        self.catalog, *_ = compiled()
        self.wire = {"format": skills.WORKFLOW_FORMAT, "name": "flow", "catalogSha256": self.catalog.sha256, "steps": ["triage"],
                     "budget": {"maxEntries": 1, "maxTotalBytes": 4096}, "executionAuthorization": False}
        raw = canonical(self.wire)
        self.flow = skills.compile_workflow(raw, catalog=self.catalog, expected_sha256=sha256(raw).hexdigest())
        self.budget = {"maxEntries": 10 ** 6, "maxTotalBytes": 10 ** 9}

    def session(self, catalog, workflow=None):
        return skills.SkillSession(catalog, constraints=CONSTRAINTS, workflow=workflow)

    def test_no_session_starts_from_a_catalog_or_a_workflow_with_other_data(self):
        with self.assertRaises(NOT_TAKEN):
            self.session(self.catalog, replace(self.flow, data={**self.flow.data, "budget": self.budget}))
        with self.assertRaises(NOT_TAKEN):
            self.session(replace(self.catalog, data={**self.catalog.data, "skills": ()}))

    def test_a_subclass_of_the_catalog_compiles_no_workflow(self):
        with self.assertRaises(skills.SkillError) as caught:
            skills.compile_workflow(self.flow.canonical_bytes, catalog=subclassed(self.catalog), expected_sha256=self.flow.sha256)
        self.assertEqual(caught.exception.reason, "invalid-catalog")

    def test_the_views_take_canonical_bytes_only(self):
        for view, record, reason in ((skills.SkillCatalog, self.catalog, "invalid-catalog"),
                                     (skills.WorkflowProfile, self.flow, "invalid-workflow")):
            self.assertEqual(view(record.canonical_bytes), record)
            for raw in (b"{", record.canonical_bytes + b" "):
                with self.subTest(view=view.__name__, raw=raw[:1]), self.assertRaises(skills.SkillError) as caught:
                    view(raw)
                self.assertEqual(caught.exception.reason, reason)

    def test_a_workflow_is_compiled_again_from_its_bytes(self):
        object.__setattr__(self.flow, "data", {**self.flow.data, "budget": self.budget})
        self.assertEqual(self.session(self.catalog, self.flow)._entries, 1)

    def test_a_workflow_that_no_compiler_accepts_starts_no_session(self):
        with self.assertRaises(skills.SkillError) as caught:
            self.session(self.catalog, skills.WorkflowProfile(canonical({**self.wire, "budget": self.budget})))
        self.assertEqual(caught.exception.reason, "invalid-budget")


class InventoryTests(unittest.TestCase):
    """Each record whose constructor takes data beside the bytes is known; docs/development/plans/security-rest-20261229.md judges them."""

    # Its constructor makes the data from the bytes, or refuses.
    MADE = {"harness_evaluation.EvaluationRecord", "harness_refinement.RefinementDecision"}
    # Its constructor takes other data; each reader in the package makes or compares the data from the bytes again.
    READ_AGAIN = {"harness_costs.CostReport", "harness_hooks.HookSet", "harness_observation.ExportInventory",
                  "harness_observation.Observation", "harness_refinement.SelectionPolicy", "harness_search.SearchPlan",
                  "harness_search._Record"}

    def test_no_other_record_takes_data_beside_its_bytes(self):
        found = set()
        for path in Path(records.__file__).parent.glob("*.py"):
            for node in ast.walk(ast.parse(path.read_text())):
                if isinstance(node, ast.ClassDef) and any("dataclass" in ast.unparse(d) for d in node.decorator_list):
                    taken = {ast.unparse(row.target) for row in node.body
                             if isinstance(row, ast.AnnAssign) and "init=False" not in ast.unparse(row)}
                    if {"data", "canonical_bytes"} <= taken:
                        found.add(f"{path.stem}.{node.name}")
        self.assertEqual(found, self.MADE | self.READ_AGAIN)


class TextTests(unittest.TestCase):
    """What a module compares is what it hashes, also when the text of a caller says that it is equal to every other one."""

    def refused(self, reason, call, *args, **kwargs):
        with self.assertRaises(ValueError) as caught:
            call(*args, **kwargs)
        self.assertEqual(caught.exception.reason, reason)

    def test_the_copy_has_exact_texts_and_the_same_bytes(self):
        value = {SaysEqual("a"): [SaysEqual("b"), 1, None, True, {"c": SaysEqual("d")}]}
        for copy in (plain.thaw, plain.texts):
            self.assertEqual(canonical(copy(value)), canonical(value))
            (key, row), = copy(value).items()
            self.assertEqual([type(t) for t in (key, row[0], row[4]["c"])], [str, str, str])
        self.assertEqual(plain.texts({"a": (1,)}), {"a": (1,)})  # a tuple stays one, so an exact type is still asked
        self.assertEqual(plain.thaw({"a": (1,)}), {"a": [1]})

    def test_a_decision_a_report_and_a_registration_say_what_their_bytes_say(self):
        registration, report = tpromotion.evaluated()
        decided = tevaluation.refinement()
        for record, error, name in ((decided, refinement.RefinementError, "decision"),
                                    (report, evaluation.EvaluationError, "cohort"),
                                    (registration, evaluation.EvaluationError, "cohort")):
            kind = type(record)
            with self.subTest(kind.__name__):
                self.assertEqual(replace(record, data=record.to_dict()), record)
                for data, raw in (({**record.data, name: "other"}, record.canonical_bytes),
                                  (record.data, SaysEqualBytes(record.canonical_bytes)), (record.data, b"{"),
                                  (record.data, record.canonical_bytes + b" "), ([], b"[]"), (float("nan"), b"NaN")):
                    with self.assertRaises(error):
                        replace(record, data=data, canonical_bytes=raw)
                said = {**record.data, name: SaysEqual("other")}
                self.assertEqual(kind(said, canonical(said)).data[name], "other")
                self.assertIs(type(kind(said, canonical(said)).data[name]), str)

    def test_no_registration_takes_a_decision_that_only_says_that_it_selected(self):
        cohort = tevaluation.Cohort()
        for name in ("format", "decision"):
            said = {**cohort.refinement.to_dict(), name: SaysEqual("refused")}
            changed = refinement.RefinementDecision(freeze(said), canonical(said))
            with self.subTest(name), self.assertRaises(evaluation.EvaluationError):
                cohort.register(refinement=changed)
        self.refused("invalid-registration", cohort.register, cohort=SaysEqual("other"))

    def test_no_evaluation_takes_a_registration_that_only_says_its_protocol(self):
        cohort = tevaluation.Cohort()
        registration = cohort.register()
        said = {**registration.to_dict(), "format": SaysEqual("other")}
        changed = evaluation.Registration(freeze(said), canonical(said), units=registration.units)
        self.refused("invalid-registration", cohort.evaluate, [], registration=changed)

    def test_no_held_out_record_is_shown_to_a_selector(self):
        unit, open_unit = tverification.fixture_unit("holdout"), tverification.fixture_unit()
        record = tverification.commit(unit, tverification.EXPECTED)
        self.refused("holdout-sealed", verification.selection_view, [record], units=[unit, open_unit])
        said = freeze({**record.data, "unitSha256": SaysHashOf(record.data["unitSha256"], open_unit.sha256)})
        self.refused("holdout-sealed", verification.selection_view, [verification.VerificationRecord(said)],
                     units=[unit, open_unit])
        self.refused("invalid-record", verification.selection_view,
                     [type("Other", (verification.VerificationRecord,), {})(record.data)], units=[unit, open_unit])
        self.refused("invalid-verification", tverification.fixture_unit, SaysEqual("other"))

    def test_no_label_takes_a_verdict_or_a_rubric_that_only_says_it(self):
        unit = tverification.fixture_unit(human_required=True)
        commitment = tverification.commit(unit, tverification.EXPECTED)
        self.refused("invalid-label", tverification.human, unit, commitment, "ann-1", SaysEqual("other"))
        self.refused("rubric-drift", tverification.human, unit, commitment, "ann-1", "pass", rubric_sha256=SaysEqual("9" * 64))
        labels = [tverification.human(unit, commitment, "ann-1", "pass"), tverification.human(unit, commitment, "ann-2", "fail")]
        self.refused("invalid-adjudication", tverification.adjudicate, unit, commitment, labels, verdict=SaysEqual("other"))

    def test_no_cost_report_takes_an_outcome_that_only_says_it(self):
        for name in ("outcome", "terminal"):
            self.refused("invalid-attempt", costs.reconcile, registered_units=["u1"], arms=["A"],
                         attempts=[{**cost_attempt("a1", "u1", "A"), name: SaysEqual("other")}], entries=[], reservations=[])

    def test_no_decision_is_recorded_under_a_word_that_it_does_not_hold(self):
        for change in ({"decision": SaysEqual("other")}, {"actor": {"kind": SaysEqual("automatic-policy"), "id": "bot"}}):
            with self.subTest(list(change)), self.assertRaises(promotion.PromotionError):
                tpromotion.decide(**change)
        decided = tpromotion.decide(decision="pending")
        said = promotion.PromotionDecision(freeze({**decided.data, "decision": SaysEqual("other")}))
        with self.assertRaises(promotion.PromotionError):
            promotion.ProfileRegistry.empty(tpromotion.SCOPE).record(said, 11)

    def test_no_pointer_moves_for_an_actor_that_only_says_that_it_is_human(self):
        journal = pointers.PointerJournal.empty(tpointers.SCOPE)
        self.refused("actor-not-owner", tpointers.move, journal, "a", actor={"kind": SaysEqual("automatic-policy"), "id": "bot"})
        self.refused("unknown-label", tpointers.move, journal, "a", label=SaysEqual("other"))

    def test_no_policy_names_a_class_that_it_does_not_hold(self):
        for name in ("format", "changeClass", "scope"):
            self.refused("invalid-policy", auto.build_policy, {**tauto.POLICY_DATA, name: SaysEqual("other")})
        world = tauto.World()
        accepted = world.accept()
        for change in ({"verdict": SaysEqual("rejected")}, {"decisionSha256": SaysEqual("0" * 64)},
                       {"checker": {"kind": SaysEqual("proposer"), "id": "checker-1"}}):
            with self.subTest(list(change)):
                self.assertFalse(world.run(acceptance=accepted | change).eligible)
        self.assertTrue(world.run(acceptance=accepted).eligible)

    def test_no_lesson_is_activated_by_a_decision_that_only_says_that_it_is_human(self):
        store = texperience.validated()
        for change, reason in (({"actor": {"kind": SaysEqual("model"), "id": "bot"}}, "not-human-decision"),
                               ({"decision": SaysEqual("rejected")}, "decision-not-approved")):
            self.refused(reason, store.activate, "e1", {**texperience.decision(store), **change}, 130)
        self.refused("unknown-entry", store.get, SaysEqual("other"))

    def test_no_other_gate_takes_a_word_that_a_text_only_says(self):
        self.refused("unknown-class", components.derive_admission, SaysEqual("other"), "E0")
        self.refused("unknown-host", hooks.matrix_record, SaysHashOf("other", "claude-code"))
        self.assertEqual(integrity.integrity_guard({"tool": SaysEqual("other"), "command": "ls"})["decision"], "deny")
        record = {"format": admission.CHECKPOINT_FORMAT, "threshold": "0.90", "used": 6, "window": 10, "executionAuthorization": False}
        self.assertEqual(admission.checkpoint_proposal(record, "e1", 1)["id"], "e1")
        self.refused("invalid-record", admission.checkpoint_proposal, {**record, "format": SaysEqual("other")}, "e1", 1)
        with self.assertRaises(system_promotion.PromotionError) as caught:
            system_promotion.owner_go(None, "DP-1", backend_kind=SaysEqual("learned"), evidence_digest="", manifest_digest="", decided_on="")
        self.assertEqual(caught.exception.code, "promotion-gated")
        with self.assertRaises(system_promotion.PromotionError):
            system_promotion.resolve(SaysEqual("on"), (), None)
        go = {"decisionPoint": "DP-1", "decision": "go", "manifestDigest": "a" * 64}
        self.assertEqual(system_promotion.resolve("advise", (go,), "a" * 64)["activeMode"], "advise")
        with self.assertRaises(system_promotion.PromotionError):
            system_promotion.resolve("advise", (go,), SaysEqual("b" * 64))

    def test_no_scope_operator_or_measure_is_what_a_text_only_says(self):
        for kind in ("read", "write"):
            context = orchestration.RoleContext(
                {"context": [], "reads": ["in.md"], "ownership": ["out.md"], "tools": []}, {}, {"in.md": b"x"}, {}, ())
            args = (SaysHashOf("other.md", "in.md"),) if kind == "read" else (SaysHashOf("other.md", "out.md"), b"x")
            with self.subTest(kind), self.assertRaises(components.ProfileError):
                getattr(context, kind)(*args)
            self.assertIsNotNone(context.violation)
        self.refused("invalid-operator", lifecycle.purge, "/nowhere", now=1, operator={"kind": SaysEqual("model"), "id": "bot"}, at=1)
        self.refused("invalid-measure", costs._measure, "cash", {"status": SaysEqual("other"), "reason": "host-reported-none"})
        self.refused("unknown-label", pointers.PointerJournal.empty(tpointers.SCOPE).held, SaysHashOf("other", "candidate"))
        self.refused("unknown-host", hooks.event_status, SaysHashOf("other", "claude-code"), "Stop")
        record = integrity.integrity_guard({"tool": "Bash", "command": "ls"})
        self.assertEqual(integrity.to_hook_result({**record, "decision": SaysEqual("other")}),
                         {"decision": "deny", "note": "invalid-record"})

    def test_no_regression_report_is_evidence_by_what_its_texts_say(self):
        report = {"class": "regression", "result": "noninferior", "promotionEligible": True}
        regression.check_promotion_evidence(report)
        for change in ({"class": SaysEqual("capability")}, {"result": SaysEqual("inferior")}):
            for kind in CONTAINERS:
                with self.subTest(list(change), kind=kind), self.assertRaises(regression.RegressionError):
                    regression.check_promotion_evidence(kind(report | change))

    def test_no_acknowledgement_is_current_by_what_it_only_says(self):
        summary = {"hardStandingAfterConfirmation": 1}
        report = {"class": "regression", "result": "noninferior", "promotionEligible": True, "registrationSha256": "1" * 64,
                  "regressionSummary": summary, "summarySha256": regression.digest(summary)}
        ack = {"format": regression.ACKNOWLEDGEMENT, "executionAuthorization": False, "registrationSha256": "1" * 64,
               "verdictSha256": regression.verdict_sha256(report), "summarySha256": report["summarySha256"],
               "hardStandingAfterConfirmation": 1}
        count = type("SaysCount", (int,), {"__hash__": int.__hash__, "__eq__": lambda *_: True, "__ne__": lambda *_: False})(0)
        thing = type("SaysAnything", (), {"__hash__": object.__hash__, "__eq__": lambda *_: True})()
        for kind in CONTAINERS:
            regression.check_acknowledgement(kind(report), kind(ack))
            for change in ({"format": SaysEqual("other")}, {"registrationSha256": SaysEqual("2" * 64)}, {"verdictSha256": SaysEqual("2" * 64)},
                           {"summarySha256": SaysEqual("2" * 64)}, {"verdictSha256": thing}, {"hardStandingAfterConfirmation": count}):
                with self.subTest(list(change), kind=kind), self.assertRaises(regression.RegressionError):
                    regression.check_acknowledgement(report, kind(ack | change))
            with self.subTest("nested", kind=kind), self.assertRaises(regression.RegressionError):
                regression.check_acknowledgement({**report, "regressionSummary": kind({"hardStandingAfterConfirmation": count})}, ack)

    def test_no_ledger_or_registration_in_another_container_holds_a_word_that_it_only_says(self):
        entry = {"format": regression.LEDGER_ENTRY, "splitManifestSha256": "s", "sequence": 1, "previousEntrySha256": None,
                 "kind": "use", "registrationSha256": "1" * 64}
        registration = {**dict.fromkeys(regression.FIELDS), **regression.FIXED, "baselineSha256": "1", "candidateSha256": "2"}
        for kind in CONTAINERS:
            self.assertEqual(regression.ledger_uses([kind(entry)], "s"), (["1" * 64], False))
            for name in ("format", "kind"):
                with self.subTest(name, kind=kind), self.assertRaises(regression.RegressionError):
                    regression.ledger_uses([kind({**entry, name: SaysHashOf("other", entry[name])})], "s")
            for name in ("format", "split", "alpha"):
                with self.subTest(name, kind=kind), self.assertRaises(regression.RegressionError) as caught:
                    regression.validate_registration(kind({**registration, name: SaysEqual("other")}), [])
                self.assertEqual(caught.exception.pointer, f"/{name}")

    def test_no_profile_setting_or_receipt_holds_a_word_that_it_only_says(self):
        profile = tassurance.profile()
        self.refused("unsupported-schema", assurance.validate_profile, {**profile, "schema": SaysEqual("other")})
        self.refused("unsupported-schema", assurance.validate_settings, {"schema": SaysEqual("other"), "scope": "user"})
        classification = tassurance.classification()
        self.refused("invalid-diff-summary", risk.apply_risk, assurance.resolve(profile), {**classification, "riskClass": SaysEqual("other")})
        receipt = treceipts.receipt()
        treceipts.verify(receipt)
        self.refused("digest-mismatch", treceipts.verify, {**receipt, "digest": SaysEqual("0" * 64)})
        reviews = [{**row, "status": SaysEqual("incomplete")} for row in receipt["reviews"]]
        self.refused("review-missing", treceipts.verify, treceipts.resealed(receipt, reviews=reviews))
        self.refused("unknown-checkpoint", receipts.build_receipt, treceipts.artifact(), checkpoint=SaysEqual("other"),
                     base_commit="", head_commit="", author="a", reviews=[], commands=[], approvals=[], created_at="")
        self.refused("commit-mismatch", treceipts.verify, receipt, head=SaysEqual("9" * 40))

    def test_no_artifact_in_another_container_holds_a_word_that_it_only_says(self):
        art, view, classification = treceipts.artifact(), assurance.resolve(tassurance.profile()), tassurance.classification()
        for kind in CONTAINERS:
            self.assertEqual(treceipts.receipt(kind(art)), treceipts.receipt(art))
            self.refused("invalid-artifact", treceipts.receipt, kind({**art, "digest": SaysEqual("0" * 64)}), reviews=[])
            self.assertEqual(risk.apply_risk(kind(view), classification), risk.apply_risk(view, classification))
            rows = [kind({**row, "mode": SaysEqual("other")}) for row in view["checkpoints"]]
            with self.subTest(kind=kind):
                self.refused("invalid-diff-summary", risk.apply_risk, {**view, "checkpoints": rows}, classification)

    def test_no_receipt_passes_by_what_a_row_of_its_artifact_only_says(self):
        art = treceipts.artifact()
        inputs = treceipts.inputs_of(art)
        receipt = treceipts.receipt(art)
        self.assertNotEqual(receipt["mode"], "autonomous")
        lower = treceipts.resealed(receipt, mode="autonomous")
        for kind in CONTAINERS:
            rows = [kind({**row, "mode": SaysEqual(row["mode"])}) for row in art["checkpoints"]]
            with self.subTest(kind=kind):
                self.refused("mode-below-effective", receipts.verify_receipt, lower, {**art, "checkpoints": rows},
                             checkpoint="pre-pr-review", base_commit=treceipts.BASE, head_commit=treceipts.HEAD, **inputs)

    def test_no_standing_authorization_holds_conditions_that_it_only_says(self):
        said = type("SaysList", (list,), {"__eq__": lambda *_: True, "__ne__": lambda *_: False})()
        record = treceipts.authorization()
        body = {**{key: value for key, value in record.items() if key != "digest"}, "conditions": said}
        decided = receipts.evaluate_standing(
            {**body, "digest": digest(body)}, checkpoint="merge", repository=treceipts.REPO, branch=treceipts.BRANCH,
            now=treceipts.NOW, conditions_met={}, listed=[record["id"]])
        self.assertEqual(decided["fallbackReason"], "invalid-record")
        listed = receipts.evaluate_standing(
            record, checkpoint="merge", repository=treceipts.REPO, branch=treceipts.BRANCH, now=treceipts.NOW,
            conditions_met={name: True for name in record["conditions"]}, listed=[SaysEqual("other")])
        self.assertEqual(listed["fallbackReason"], "out-of-scope")


if __name__ == "__main__":
    unittest.main()
