# SPDX-License-Identifier: AGPL-3.0-only
"""A record of the harness says what its bytes say, for every reader that takes the record itself.

``dataclasses.replace`` refuses a field that the constructor does not take, with ``TypeError`` since Python 3.13 and
``ValueError`` before.
"""
from dataclasses import replace
from hashlib import sha256
import unittest

from agent_braid import harness_components as components
from agent_braid import harness_orchestration as orchestration
from agent_braid import harness_records as records
from agent_braid import harness_skills as skills
from agent_braid import harness_tools as tools
from agent_braid.system_one import canonical, digest, freeze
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
    """A text that says that it is equal to every other one."""
    __hash__ = str.__hash__

    def __eq__(self, other):
        return True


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


if __name__ == "__main__":
    unittest.main()
