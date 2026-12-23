# SPDX-License-Identifier: AGPL-3.0-only
"""Deterministic tests for source coverage and safe tracking plans."""

from contextlib import redirect_stdout
from copy import deepcopy
import hashlib
import io
import json
import re
import tempfile
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from scripts.sync_github_tracking import (ROOT, apply_plan, build_plan, main,
                                          milestone_plan, pages,
                                          remote_inventory, source_inventory,
                                          validate_milestone_numbers,
                                          validate_unpublished_milestones)


S1_5 = "S1.5 — System One shadow activation"
DEFERRED = "Deferred"
M4_5 = "M4.5 — AI tooling integrations for Codex and Claude Code"
RESCUED_T008 = "SPEC-041/T008"
HAR_1 = "HAR.1 — Braid Harness laboratory"
HAR_3 = "HAR.3 — Braid Harness adaptation and integration"
HAR_4 = "HAR.4 — Harness evaluation platform"
HAR_3_SPEND = ("EUR 0 extra spend, except Codex spend of at most EUR 10 for SPEC-080 T021 and T023 "
               "(owner delegation of 2026-12-22)")
SPEC_084_DECISIONS = "specs/084-harbor-evaluation-substrate/evidence/delegated-decisions-20261222.md"
SPEC_086_DECISIONS = "specs/086-harness-otel-telemetry/evidence/delegated-decisions-20261223.md"
SPEC_086_REOPEN = (
    "Reopen when procedure_004 is met, by converter support for timed tool events and a synthetic timed fixture under a new "
    "owner authorization of code, or is amended by the owner in a dated record; and procedure_009 has a record; and "
    "procedure_008 has a record of the fixed v4 batch comparison with emission on and off, or a dated record names the test "
    "that covers it.")
# S08x-O4 item 5 (SPEC-082, SPEC-083) and the decision of 2026-12-23 (SPEC-085, SPEC-086): what the parked parents carry
PARKED_HAR_4 = (
    "SPEC-082 (#1546): private-holdout batch 1 (construction, QA, reviews, contamination rows, model "
    "cutoffs) is owner-only; new commitments go into a new manifest version; OQ-1 is open.",
    "SPEC-083 (#1563): the T009 pre-seal sheet is a proposal; the subset-reporting gap; the REQ-011 "
    "wording conflict; reopen when SPEC-084 T007 is unblocked, or when a laboratory bridge is admitted "
    "after 2027-01-14 with a new SPEC-065 qualification.",
    "SPEC-085 (#1589): all 12 tasks are closed, but one clause of procedure_003 is not met: a text that asks for a "
    "pointer move has to state when, where and the exact command. Reopen when each text that the search of 2026-12-23 "
    "lists does so, or when the owner decides on record which texts count as a request, and a new dated record passes.",
    "SPEC-086 (#1602): all 18 tasks are closed, but procedure_004 is not met (no timed `execute_tool` child span), "
    "procedure_009 has no record, and no record or test was found for the fixed v4 batch comparison of procedure_008. "
    + SPEC_086_REOPEN,
)
# S080-D8 item 4: the end state (S080-D7, case B), the sentence of its rule 4 and the reopen conditions of S080-D26
PARKED_SPEC_080 = (
    "SPEC-080 (#1519): cycle 2 ended before any session. T021 is blocked on the Codex cap (case B): the T023 reserve of "
    "USD 10.23 is above the ceiling of USD 9.00. T022 and T023 are not run; T012 has nothing recorded; T013 and T015 are "
    "not run; T018: held-out leakage check not possible: no set. This is not a result about the skill, and cycle 2 has no "
    "measurement. The default build packages an unreleased harness skill; no build of develop is published until the owner "
    "decides. Reopen only when (1) a recorded price reading lowers p_first and R, which needs the owner's dated record of "
    "30-minute cache writes (S080-D25), and then the conditions of S080-D23 and S080-D24 hold; or (2) the owner raises the "
    "Codex cap by a dated record, which also needs the owner's decision on a driver re-freeze. Every frozen hash stays "
    "unchanged unless the owner decides a re-freeze.")
OWNER_DECISION_R6 = ([f"SPEC-029/T00{n}" for n in range(1, 10)]
                     + ["SPEC-031/T008", "SPEC-033/T002", "SPEC-033/T003",
                        "SPEC-033/T004", "SPEC-033/T006", "SPEC-033/T008"])
# SPEC-077 not published (T008, owner 2026-11-22, SPEC-049 evidence/t007.json): open tasks moved to Deferred
OWNER_DECISION_W3_DEFERRED = [f"SPEC-077/T00{n}" for n in (1, 3, 4, 5, 6, 7, 9)]


class PaginationTests(unittest.TestCase):
    """GitHub lists newest first, so a record created mid-listing shifts the
    previous page's last item onto the next page (a scoped audit on 2026-11-12
    stopped with "duplicate GitHub marker SPEC-032/T003: #315 and #315")."""

    @staticmethod
    def issue(number):
        return {"id": 1000 + number, "number": number, "title": f"t{number}",
                "body": f"<!-- agent-braid-task-id: SPEC-900/T{number:03d} -->"}

    def shifted_listing(self, path):
        page = int(re.search(r"[?&]page=(\d+)", path).group(1))
        if page == 1:
            return [self.issue(n) for n in range(200, 100, -1)]
        return [self.issue(n) for n in range(101, 90, -1)]

    def test_record_repeated_across_a_shifted_page_boundary_is_listed_once(self):
        with patch("scripts.sync_github_tracking.gh_api", side_effect=self.shifted_listing):
            listed = pages("repos/owner/repo/issues?state=all")
        self.assertEqual([item["number"] for item in listed], list(range(200, 90, -1)))

    def test_shifted_issue_listing_is_not_a_duplicate_marker(self):
        def listing(path):
            return [] if "/sub_issues" in path or "/milestones" in path else self.shifted_listing(path)
        with patch("scripts.sync_github_tracking.gh_api", side_effect=listing):
            _, issues, _ = remote_inventory("owner/repo")
        self.assertEqual(len(issues), 110)
        self.assertEqual(issues["SPEC-900/T101"]["number"], 101)


class TaskMilestoneOverrideTests(unittest.TestCase):
    """The task-level milestone override: validation and desired-record effect."""

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        folder = self.root / "specs/001-example"
        folder.mkdir(parents=True)
        (folder / "spec.md").write_text("# Example\n")
        (folder / "assurance.json").write_text('{"requirements": []}')
        (folder / "tasks.md").write_text("- [ ] T001: First.\n- [ ] T002: Second.\n")
        self.config = {"repository": "owner/repo", "project_url": "example",
                       "milestones": {"A": "first", "B": "second"},
                       "specs": {"001-example": {"milestone": "A", "state": "open"}},
                       "closed_milestones": [], "task_state_overrides": {},
                       "project_review_pending": [], "task_cancellations": {},
                       "task_milestone_overrides": {"SPEC-001/T001": "B"}}
        self.path = self.root / "config.json"

    def inventory(self):
        self.path.write_text(json.dumps(self.config))
        return source_inventory(self.root, self.path)

    def test_override_moves_only_the_named_task(self):
        _, desired = self.inventory()
        milestones = {item["key"]: item["milestone"] for item in desired}
        self.assertEqual({"SPEC-001": "A", "SPEC-001/T001": "B", "SPEC-001/T002": "A"}, milestones)

    def test_member_is_optional(self):
        del self.config["task_milestone_overrides"]
        _, desired = self.inventory()
        self.assertEqual({"A"}, {item["milestone"] for item in desired})

    def test_invalid_overrides_are_refused(self):
        cases = {
            "unknown task": {"SPEC-001/T009": "B"},
            "unregistered milestone": {"SPEC-001/T001": "C"},
            "equals the spec milestone": {"SPEC-001/T001": "A"},
            "malformed key": {"SPEC-001": "B"},
            "malformed task id": {"SPEC-001/T1": "B"},
            "non-string milestone": {"SPEC-001/T001": 3},
        }
        for name, overrides in cases.items():
            with self.subTest(name):
                self.config["task_milestone_overrides"] = overrides
                with self.assertRaisesRegex(ValueError, "task milestone override"):
                    self.inventory()

    def test_scoped_plan_selects_overridden_in_and_excludes_overridden_out(self):
        config, desired = self.inventory()
        config["milestone_numbers"] = {"A": 1, "B": 2}
        milestones = {"A": {"number": 1, "state": "open", "title": "A"},
                      "B": {"number": 2, "state": "open", "title": "B"}}
        where = {"SPEC-001": 1, "SPEC-001/T001": 2, "SPEC-001/T002": 1}
        issues = {item["key"]: {"number": 10 + i, "id": 100 + i, "title": item["title"],
                                "body": item["body"], "state": "open",
                                "milestone": {"number": where[item["key"]],
                                              "title": "AB"[where[item["key"]] - 1]}}
                  for i, item in enumerate(desired)}
        extra = {"children": {"SPEC-001": {101, 102}}, "unmarked_titles": set()}
        _, scoped_b, _, ops_b = milestone_plan(config, desired, milestones, issues, extra, 2)
        self.assertEqual(["SPEC-001/T001"], [item["key"] for item in scoped_b])
        self.assertEqual([], ops_b)
        _, scoped_a, _, _ = milestone_plan(config, desired, milestones, issues, extra, 1)
        self.assertEqual({"SPEC-001", "SPEC-001/T002"}, {item["key"] for item in scoped_a})

    def test_scoped_plan_refuses_an_unpublished_out_of_scope_parent(self):
        config, desired = self.inventory()
        config["milestone_numbers"] = {"A": 1, "B": 2}
        milestones = {"A": {"number": 1, "state": "open", "title": "A"},
                      "B": {"number": 2, "state": "open", "title": "B"}}
        with self.assertRaisesRegex(ValueError, "parent SPEC-001 .* is not published"):
            milestone_plan(config, desired, milestones, {}, {"children": {}, "unmarked_titles": set()}, 2,
                           {"SPEC-001/T001"})


class TrackingTests(unittest.TestCase):
    def test_committed_task_milestone_overrides(self):
        config, desired = source_inventory()
        overrides = config["task_milestone_overrides"]
        by_key = {item["key"]: item for item in desired}
        moved = {key for key, name in overrides.items() if name == S1_5}
        self.assertEqual(set(OWNER_DECISION_R6), moved)
        for key in moved:
            self.assertEqual(S1_5, by_key[key]["milestone"])
            self.assertEqual("open", by_key[key]["state"])
        # SPEC-077 moved whole to Deferred (owner, 2026-11-24), so its tasks need no overrides
        self.assertEqual(DEFERRED, config["specs"]["077-harness-mcp-readonly"]["milestone"])
        self.assertFalse(any(key.startswith("SPEC-077/") for key in overrides))
        for key in OWNER_DECISION_W3_DEFERRED:
            self.assertEqual(DEFERRED, by_key[key]["milestone"])
            # closed as not planned by the 2026-11-26 Deferred triage (Q1)
            self.assertEqual(("closed", "not_planned"), (by_key[key]["state"], by_key[key]["state_reason"]))
        # SPEC-041 T008 was rescued into its refined spec (triage Q5; owner 2026-11-26) and ticked
        # 2026-12-09 (owner-decision-20261209-t008.md): closed, still in the M4.5 milestone
        self.assertEqual(M4_5, overrides[RESCUED_T008])
        self.assertEqual("closed", by_key[RESCUED_T008]["state"])
        self.assertIn(M4_5, config["closed_milestones"])  # closed again 2026-12-10 after #425
        pinned = set(overrides) - moved - {RESCUED_T008}
        # 98, plus the ticked tasks of the HAR.4 specs parked in Deferred: SPEC-082 12, SPEC-083 7, SPEC-084 4,
        # SPEC-085 12 and SPEC-086 18; and of the HAR.3 specs parked there: SPEC-050 11 and SPEC-080 16
        self.assertEqual(98 + 12 + 7 + 4 + 12 + 18 + 11 + 16, len(pinned))
        for key in pinned:
            self.assertEqual("closed", by_key[key]["state"])
            self.assertIn(overrides[key], config["closed_milestones"])
        self.assertTrue(all(name in config["milestones"] for name in overrides.values()))

    def test_committed_spec_inventory_is_complete(self):
        config, desired = source_inventory()
        folders = sorted(path for path in (ROOT / "specs").iterdir()
                         if path.name[:3].isdigit() and (path / "spec.md").is_file())
        self.assertTrue(folders)
        self.assertEqual({path.name for path in folders}, set(config["specs"]))
        source_specs = [f"SPEC-{path.name[:3]}" for path in folders]
        self.assertEqual(len(source_specs), len(set(source_specs)))
        source_tasks = {}
        for folder, spec_id in zip(folders, source_specs):
            task_lines = re.findall(r"^- \[([ x])\] (T\d{3})\b",
                                    (folder / "tasks.md").read_text(), re.MULTILINE)
            self.assertTrue(task_lines, folder.name)
            for checked, task_id in task_lines:
                key = f"{spec_id}/{task_id}"
                self.assertNotIn(key, source_tasks, f"duplicate source task: {key}")
                source_tasks[key] = {
                    "parent": spec_id,
                    "milestone": config.get("task_milestone_overrides", {}).get(
                        key, config["specs"][folder.name]["milestone"]),
                    "state": "closed" if checked == "x" or key in config["task_state_overrides"] or key in config.get("task_cancellations", {}) else "open",
                }
        keys = [item["key"] for item in desired]
        self.assertEqual(len(keys), len(set(keys)), "duplicate tracking identity")
        self.assertEqual(set(source_specs), {item["key"] for item in desired if item["kind"] == "spec"})
        self.assertEqual(set(source_tasks), {item["key"] for item in desired if item["kind"] == "task"})
        self.assertEqual(set(source_specs) | set(source_tasks), set(keys))
        for item in desired:
            with self.subTest(key=item["key"]):
                if item["kind"] == "task":
                    expected = source_tasks[item["key"]]
                else:
                    folder = next(path for path in folders if f"SPEC-{path.name[:3]}" == item["key"])
                    expected = {"parent": None, **config["specs"][folder.name]}
                for field in ("parent", "milestone", "state"):
                    self.assertEqual(expected[field], item[field])
        open_tasks = {item["key"] for item in desired
                      if item["state"] == "open" and item["kind"] == "task"}
        self.assertNotIn("SPEC-009/T009", open_tasks)
        self.assertIn("SPEC-009/T009", config["task_state_overrides"])
        # M3.5 tasks close only through owner-adopted cancellations, never as completed.
        for key in ("SPEC-019/T001", "SPEC-019/T003", "SPEC-019/T005", "SPEC-019/T007"):
            self.assertNotIn(key, open_tasks)
            self.assertIn(key, config["task_cancellations"])
        self.assertNotIn("SPEC-002/T006", open_tasks)
        self.assertIn("SPEC-002/T006", config["task_state_overrides"])
        self.assertNotIn("SPEC-019/T002", open_tasks)
        self.assertNotIn("SPEC-019/T004", open_tasks)
        self.assertEqual("closed", next(item["state"] for item in desired
                                        if item["key"] == "SPEC-021/T014"))
        self.assertEqual("closed", config["specs"]["021-m4-alpha-runtime"]["state"])
        self.assertEqual("M4 — Agent Braid runtime", config["specs"]["021-m4-alpha-runtime"]["milestone"])
        self.assertEqual("M4 — Agent Braid runtime", config["specs"]["020-m4-local-git-runtime"]["milestone"])
        # The separate item22 founder decision accepts bounded M4 completion;
        # remote closure still requires the reviewed guarded tracking apply.
        self.assertIn("M4 — Agent Braid runtime", config["closed_milestones"])
        self.assertEqual({key for key, task in source_tasks.items() if task["state"] == "open"}, open_tasks)
        self.assertEqual({"SPEC-002/T006", "SPEC-004/T005", "SPEC-009/T009"}, set(config["task_state_overrides"]))

    def test_har1_is_closed_in_the_source(self):
        config, desired = source_inventory()
        # Owner packet 2026-12-13, decision 12: #611 and #865 closed, then the milestone (2026-12-15).
        self.assertIn(HAR_1, config["closed_milestones"])
        har1 = [item for item in desired if item["milestone"] == HAR_1]
        self.assertEqual({"SPEC-048", "SPEC-065"}, {item["key"] for item in har1 if item["kind"] == "spec"})
        for item in har1:
            with self.subTest(key=item["key"]):
                self.assertEqual("closed", item["state"])
        # Leaving the pending list follows from the closed issue; it records no review.
        self.assertNotIn("SPEC-048", config["project_review_pending"])
        self.assertIn("SPEC-050", config["project_review_pending"])

    def test_spec084_is_parked_whole_in_deferred(self):
        # Delegated decisions S084-3 and S084-4 (2026-12-22): parked, not cancelled and not approved.
        config, desired = source_inventory()
        self.assertEqual({"milestone": DEFERRED, "state": "open"},
                         config["specs"]["084-harbor-evaluation-substrate"])
        tasks = [item for item in desired if item["parent"] == "SPEC-084"]
        for item in tasks:
            with self.subTest(key=item["key"]):
                self.assertEqual(DEFERRED if item["state"] == "open" else HAR_4, item["milestone"])
        self.assertEqual({"SPEC-084/T001", "SPEC-084/T002", "SPEC-084/T003", "SPEC-084/T007"},
                         {item["key"] for item in tasks if item["state"] == "closed"})
        self.assertFalse(any(key.startswith("SPEC-084/") for key in config["task_cancellations"]))
        self.assertEqual({"review_by": "2027-04-25", "source": SPEC_084_DECISIONS},
                         config["parked_reviews"]["SPEC-084/T004"])

    def test_spec084_reopen_condition_is_the_same_in_every_public_place(self):
        quote = (ROOT / SPEC_084_DECISIONS).read_text(encoding="utf-8")
        quote = quote[quote.index("> SPEC-084 (Harbor substrate): reopens only when"):].split("\n\n")[0]
        condition = " ".join(line.removeprefix("> ") for line in quote.splitlines())
        config = json.loads((ROOT / "docs/development/github-tracking.json").read_text(encoding="utf-8"))
        self.assertEqual(1, config["milestones"][DEFERRED].count(condition))
        self.assertEqual(1, (ROOT / "docs/STATUS.md").read_text(encoding="utf-8").count(condition))

    def test_har4_closes_with_its_actual_scope(self):
        # Decision S08x-O4 (2026-12-22): open tasks move to Deferred with their issues; none is closed by relabeling.
        # Decision of 2026-12-23: a parent that failed its evidence check moves to Deferred open, with its closed tasks pinned.
        config, desired = source_inventory()
        by_key = {item["key"]: item for item in desired}
        self.assertIn(HAR_4, config["closed_milestones"])
        description = config["milestones"][HAR_4]
        self.assertIn("Not delivered: Harbor containers with a macOS shadow", description)
        self.assertIn("delegated tracking closure, not approval", description)
        implemented, not_implemented = description.split("SPEC-082 and SPEC-083 are moved to Deferred")
        for folder, end in (("082-harness-task-qa-infra-controls", "open tasks"), ("083-capability-regression-evals", "open tasks"),
                            ("085-harness-promotion-pointers", "check failed"), ("086-harness-otel-telemetry", "check failed"),
                            ("092-harness-integrity-guards", "closed")):
            spec_id = f"SPEC-{folder[:3]}"
            self.assertEqual({"milestone": HAR_4, "state": "closed"} if end == "closed" else
                             {"milestone": DEFERRED, "state": "open"}, config["specs"][folder])
            boxes = re.findall(r"^- \[([ x])\] (T\d{3})\b", (ROOT / "specs" / folder / "tasks.md").read_text(encoding="utf-8"),
                               re.MULTILINE)
            unticked = [task for box, task in boxes if box == " "]
            self.assertEqual(end == "open tasks", bool(unticked), spec_id)
            for box, task in boxes:
                with self.subTest(key=f"{spec_id}/{task}"):
                    item = by_key[f"{spec_id}/{task}"]
                    self.assertEqual((HAR_4, "closed") if box == "x" else (DEFERRED, "open"),
                                     (item["milestone"], item["state"]))
            if end == "check failed":
                self.assertNotIn(spec_id, implemented)
                self.assertIn(f"{spec_id} ({len(boxes)} tasks closed)", not_implemented)
                continue
            moved = f"{len(unticked)} moved to Deferred and not done ({', '.join(unticked)})" if unticked else "0 moved"
            self.assertIn(f"{spec_id} {len(boxes) - len(unticked)} tasks closed, {moved}", implemented)
        # A closed milestone holds no open item, and SPEC-092 is the only parent that closes in it.
        in_har4 = [item for item in desired if item["milestone"] == HAR_4]
        self.assertEqual([], [item["key"] for item in in_har4 if item["state"] == "open"])
        self.assertEqual(["SPEC-092"], [item["key"] for item in in_har4 if item["kind"] == "spec"])

    def test_parked_har4_conditions_are_the_same_in_every_public_place(self):
        config = json.loads((ROOT / "docs/development/github-tracking.json").read_text(encoding="utf-8"))
        status = (ROOT / "docs/STATUS.md").read_text(encoding="utf-8")
        for text in PARKED_HAR_4:
            with self.subTest(text[:8]):
                self.assertEqual(1, config["milestones"][DEFERRED].count(text))
                self.assertEqual(1, status.count(text))
        record = " ".join((ROOT / SPEC_086_DECISIONS).read_text(encoding="utf-8").split())
        self.assertEqual(1, record.count(SPEC_086_REOPEN))

    def test_har3_closes_with_its_actual_scope(self):
        # Closure order, Step 5; S050-carry and S080-D8: whole-spec moves, the ticked tasks pinned to HAR.3, nothing ticked.
        config, desired = source_inventory()
        by_key = {item["key"]: item for item in desired}
        self.assertIn(HAR_3, config["closed_milestones"])
        # A closed milestone holds no open item, and SPEC-067 is the only parent that closes in it.
        in_har3 = [item for item in desired if item["milestone"] == HAR_3]
        self.assertEqual([], [item["key"] for item in in_har3 if item["state"] == "open"])
        self.assertEqual(["SPEC-067"], [item["key"] for item in in_har3 if item["kind"] == "spec"])
        description = config["milestones"][HAR_3]
        index = (ROOT / "docs/development/SPEC_MILESTONE_INDEX.md").read_text(encoding="utf-8")
        for text in ("delegated tracking closure, not approval", "nothing qualified, promoted or activated",
                     "the target was not met on any host and the skill is not released", "cycle 2 has no measurement"):
            self.assertIn(text, description)
        for folder in ("050-braid-harness-adaptation", "080-harness-skill-every-host"):
            spec_id = f"SPEC-{folder[:3]}"
            self.assertEqual({"milestone": DEFERRED, "state": "open"}, config["specs"][folder])
            boxes = re.findall(r"^- \[([ x])\] (T\d{3})\b", (ROOT / "specs" / folder / "tasks.md").read_text(encoding="utf-8"),
                               re.MULTILINE)
            ticked = {f"{spec_id}/{task}" for box, task in boxes if box == "x"}
            unticked = [task for box, task in boxes if box == " "]
            self.assertEqual({key: HAR_3 for key in ticked}, {key: name for key, name in config["task_milestone_overrides"].items()
                                                              if key.startswith(f"{spec_id}/")})
            for task in unticked:
                with self.subTest(key=f"{spec_id}/{task}"):
                    item = by_key[f"{spec_id}/{task}"]
                    self.assertEqual((DEFERRED, "open"), (item["milestone"], item["state"]))
            self.assertRegex(description, rf"{spec_id}[^:]*: {len(ticked)} tasks closed")
            self.assertIn(f"{len(unticked)} moved to Deferred and not done ({', '.join(unticked)})", description)
            with self.subTest(index=spec_id):
                rows = [line for line in index.splitlines() if f"(../../specs/{folder}/spec.md)" in line]
                self.assertEqual(1, len(rows))
                self.assertTrue(rows[0].endswith("| [Deferred](https://github.com/jayanez/agent-braid/milestone/24) |"), rows[0])
        self.assertIn("SPEC-050", config["project_review_pending"])

    def test_parked_har3_texts_are_the_same_in_every_public_place(self):
        config = json.loads((ROOT / "docs/development/github-tracking.json").read_text(encoding="utf-8"))
        status = (ROOT / "docs/STATUS.md").read_text(encoding="utf-8")
        quote = (ROOT / "specs/050-braid-harness-adaptation/evidence/delegated-decisions-20261222.md").read_text(encoding="utf-8")
        quote = quote[quote.index("> SPEC-050 T012 (portfolio validation)"):].split("\n\n")[0]
        for text in (" ".join(line.removeprefix("> ") for line in quote.splitlines()), PARKED_SPEC_080):
            with self.subTest(text[:8]):
                self.assertEqual(1, config["milestones"][DEFERRED].count(text))
                self.assertEqual(1, status.count(text))
        stop = json.loads((ROOT / "specs/080-harness-skill-every-host/evidence/t021-stop-20261223.json").read_text(encoding="utf-8"))
        self.assertIn(stop["statement"], PARKED_SPEC_080.replace("The default", "the default"))
        for text in (stop["state"], stop["taskStates"]["T018"]["state"], f"case {stop['case']}"):
            self.assertIn(text, PARKED_SPEC_080)

    def test_ticked_tasks_with_open_issues_resolve_to_closed(self):
        # Regression guard: the ticked boxes in tasks.md already gave this state before step 0.
        # The scoped applies of step 0 close the issues, #1529 and #1555 to #1557.
        _, desired = source_inventory()
        by_key = {item["key"]: item for item in desired}
        for key in ("SPEC-080/T010", "SPEC-082/T009", "SPEC-082/T010", "SPEC-082/T011"):
            with self.subTest(key=key):
                self.assertEqual("closed", by_key[key]["state"])

    def test_har4_parents_close_only_after_their_evidence_check(self):
        # Closure order, HAR4-close-scope condition 4: tracking closure; human_review pending; not approved.
        # SPEC-085 and SPEC-086 did not pass the check (SPEC-086 evidence/delegated-decisions-20261223.md).
        config, desired = source_inventory()
        states = {item["key"]: item["state"] for item in desired}
        for folder, state in (("085-harness-promotion-pointers", "open"), ("086-harness-otel-telemetry", "open"),
                              ("092-harness-integrity-guards", "closed")):
            with self.subTest(folder):
                self.assertEqual(state, config["specs"][folder]["state"])
                self.assertEqual({"closed"}, {item["state"] for item in desired
                                              if item["parent"] == f"SPEC-{folder[:3]}"})
                self.assertEqual(state, states[f"SPEC-{folder[:3]}"])

    def test_spec067_parent_closes_on_ticked_tasks_and_the_recorded_owner_approval(self):
        # Closure order, Step 5 condition 3: tracking closure in HAR.3; the approval is the owner record of 2026-11-22.
        config, desired = source_inventory()
        folder = ROOT / "specs/067-assurance-profiles"
        self.assertEqual({"milestone": HAR_3, "state": "closed"}, config["specs"][folder.name])
        tasks = [item for item in desired if item["parent"] == "SPEC-067"]
        self.assertEqual([f"SPEC-067/T{n:03d}" for n in range(1, 14)], sorted(item["key"] for item in tasks))
        self.assertEqual({(HAR_3, "closed")}, {(item["milestone"], item["state"]) for item in tasks})
        self.assertFalse(any(key.startswith("SPEC-067/") for name in ("task_state_overrides", "task_cancellations")
                             for key in config[name]))
        assurance = json.loads((folder / "assurance.json").read_text(encoding="utf-8"))
        review = json.loads((ROOT / assurance["review_record"]).read_text(encoding="utf-8"))
        self.assertEqual(("approved", "approved", "2026-11-22"), (assurance["human_review"],
                         review["humanReview"]["decision"], review["humanReview"]["date"]))

    def test_har3_spend_text_is_the_same_in_every_public_place(self):
        config = json.loads((ROOT / "docs/development/github-tracking.json").read_text(encoding="utf-8"))
        texts = {"milestone": config["milestones"][HAR_3]}
        for name in ("docs/tooling/HARNESSING.md", "ROADMAP.md"):
            texts[name] = (ROOT / name).read_text(encoding="utf-8")
        for name, text in texts.items():
            with self.subTest(name):
                self.assertEqual(1, " ".join(text.split()).count(HAR_3_SPEND))

    def test_plan_is_empty_for_matching_relationships(self):
        config = {"milestones": {"M0": "description"}, "closed_milestones": []}
        desired = [
            {"key": "SPEC-001", "kind": "spec", "title": "[SPEC-001] One", "milestone": "M0", "state": "open", "parent": None},
            {"key": "SPEC-001/T001", "kind": "task", "title": "[SPEC-001 T001] Task", "milestone": "M0", "state": "closed", "parent": "SPEC-001", "task_text": "Task"},
        ]
        issues = {
            "SPEC-001": {"number": 4, "id": 40, "title": desired[0]["title"], "state": "open", "milestone": {"title": "M0"}},
            "SPEC-001/T001": {"number": 5, "id": 50, "title": desired[1]["title"], "state": "closed", "milestone": {"title": "M0"}, "body": "## Task\n\nTask\n\n- Source: source"},
        }
        self.assertEqual([], build_plan(config, desired, {"M0": {"number": 1, "state": "open"}}, issues,
                                        {"children": {"SPEC-001": {50}}, "unmarked_titles": set()}))

    def test_plan_reports_missing_child_and_never_deletes_orphans(self):
        config = {"milestones": {"M0": "description"}, "closed_milestones": []}
        desired = [{"key": "SPEC-001", "kind": "spec", "title": "[SPEC-001] One", "milestone": "M0", "state": "open", "parent": None},
                   {"key": "SPEC-001/T001", "kind": "task", "title": "[SPEC-001 T001] Task", "milestone": "M0", "state": "closed", "parent": "SPEC-001", "task_text": "Task"}]
        issues = {"SPEC-001": {"number": 4, "id": 40, "title": desired[0]["title"], "state": "open", "milestone": {"title": "M0"}},
                  "SPEC-999": {"number": 99}}
        operations = build_plan(config, desired, {"M0": {"number": 1, "state": "open"}}, issues,
                                {"children": {"SPEC-001": set()}, "unmarked_titles": set()})
        self.assertEqual(["review_orphan", "create_issue", "link_subissue", "set_state"],
                         [operation["action"] for operation in operations])

    def test_milestone_closure_requires_explicit_mapping(self):
        config = {"milestones": {"M0": "description"}, "closed_milestones": ["M0"]}
        operations = build_plan(config, [], {"M0": {"number": 1, "state": "open"}}, {},
                                {"children": {}, "unmarked_titles": set()})
        self.assertEqual([{"action": "set_milestone_state", "name": "M0",
                           "from": "open", "to": "closed"}], operations)


class TaskTraceTests(unittest.TestCase):
    def setUp(self):
        self.config = {"milestones": {"M4": "bounded runtime"}, "closed_milestones": []}
        self.milestones = {"M4": {"number": 6, "state": "open"}}
        self.old_trace = "- Trace: REQ-001 / SC-001"
        self.new_trace = "- Trace: REQ-001 REQ-002 / SC-001 SC-002"
        body = "## Task\n\nSelect subset.\n\n- Source: source\n" + self.new_trace + "\n- State basis: checkbox.\n"
        self.item = {"key": "SPEC-032/T001", "kind": "task", "parent": None,
                     "title": "Task", "state": "open", "milestone": "M4",
                     "task_text": "Select subset.", "body": body}
        self.issues = {self.item["key"]: {"number": 99, "title": "Task", "state": "open",
                                       "milestone": {"title": "M4", "number": 6},
                                       "body": body.replace(self.new_trace, self.old_trace)}}
        self.extra = {"children": {}, "unmarked_titles": set()}

    def plan(self):
        return build_plan(self.config, [self.item], self.milestones, self.issues, self.extra)

    def test_trace_only_change_is_audited_applied_and_idempotent_with_notes_retained(self):
        notes = "\nReviewer note: retain this annotation.\n"
        self.issues[self.item["key"]]["body"] += notes
        operations = self.plan()
        self.assertEqual([{"action": "update_task_text", "key": self.item["key"],
                           "trace_from": self.old_trace, "trace_to": self.new_trace}], operations)
        updated = {**self.issues[self.item["key"]], "body": self.item["body"] + notes}
        with patch("scripts.sync_github_tracking.gh_api", return_value=updated) as api:
            apply_plan("owner/repo", self.config, [self.item], self.milestones, self.issues, operations)
        api.assert_called_once_with("repos/owner/repo/issues/99", method="PATCH",
                                    body={"body": self.item["body"] + notes})
        self.assertEqual([], self.plan())

    def test_missing_or_duplicate_trace_requires_review_before_any_write(self):
        original = self.issues[self.item["key"]]["body"]
        for body in (original.replace(self.old_trace + "\n", ""), original + self.old_trace + "\n"):
            with self.subTest(body=body):
                self.issues[self.item["key"]]["body"] = body
                operations = self.plan()
                self.assertEqual([{"action": "review_body", "key": self.item["key"]}], operations)
                with patch("scripts.sync_github_tracking.gh_api") as api:
                    with self.assertRaisesRegex(ValueError, "manual review"):
                        apply_plan("owner/repo", self.config, [self.item], self.milestones, self.issues, operations)
                    api.assert_not_called()

    def test_equivalent_legacy_unreferenced_trace_is_retained_without_operations(self):
        canonical = "- Trace: See the parent issue and assurance record."
        legacy = "- Trace: No direct REQ/SC reference in tasks.md; see the parent issue and assurance record."
        self.item["body"] = self.item["body"].replace(self.new_trace, canonical)
        self.issues[self.item["key"]]["body"] = self.item["body"].replace(canonical, legacy)
        self.assertEqual([], self.plan())

    def test_trace_drift_after_review_is_rejected_without_writing(self):
        operations = self.plan()
        self.issues[self.item["key"]]["body"] = self.issues[self.item["key"]]["body"].replace(
            self.old_trace, "- Trace: another candidate")
        with patch("scripts.sync_github_tracking.gh_api") as api:
            with self.assertRaisesRegex(ValueError, "trace changed"):
                apply_plan("owner/repo", self.config, [self.item], self.milestones, self.issues, operations)
            api.assert_not_called()


class MilestoneNamingTests(unittest.TestCase):
    def setUp(self):
        self.name = "M0 — Operational foundations"
        self.config = {"repository": "owner/repo", "project_url": "https://example.test/project",
                       "milestones": {self.name: "description"}, "closed_milestones": [self.name],
                       "milestone_numbers": {self.name: 1}}
        self.remote = {"M0": {"number": 1, "title": "M0", "state": "closed",
                              "description": "historic description", "due_on": None}}
        self.extra = {"children": {}, "unmarked_titles": set()}
        self.rename = {"action": "rename_milestone", "number": 1, "from": "M0", "to": self.name}

    def test_open_and_closed_milestones_are_renamed_without_creation_or_issue_moves(self):
        desired = [{"key": "SPEC-001", "kind": "spec", "parent": None,
                    "title": "One", "milestone": self.name, "state": "open"}]
        issues = {"SPEC-001": {"number": 4, "title": "One", "state": "open",
                              "milestone": {"number": 1, "title": "M0"}}}
        for state in ("open", "closed"):
            with self.subTest(state=state):
                self.remote["M0"]["state"] = state
                self.config["closed_milestones"] = [self.name] if state == "closed" else []
                self.assertEqual([self.rename], build_plan(self.config, desired, self.remote, issues, self.extra))

    def test_title_only_scope_excludes_states_and_issue_drift(self):
        self.remote["M0"]["state"] = "open"
        desired = [{"key": "SPEC-001"}]
        issues = {"SPEC-999": {"number": 99}}
        self.assertEqual([self.rename], build_plan(self.config, desired, self.remote, issues, {},
                                                  milestone_titles_only=True))

    def test_apply_patches_only_title_and_second_plan_is_empty(self):
        updated = {**self.remote["M0"], "title": self.name}
        with patch("scripts.sync_github_tracking.gh_api", return_value=updated) as api:
            apply_plan("owner/repo", self.config, [], self.remote, {}, [self.rename])
        api.assert_called_once_with("repos/owner/repo/milestones/1", method="PATCH", body={"title": self.name})
        self.assertEqual([], build_plan(self.config, [], {self.name: updated}, {}, {},
                                       milestone_titles_only=True))

    def test_missing_registered_number_cannot_be_recreated_or_replaced_by_same_title(self):
        for remote in ({}, {self.name: {"number": 2, "title": self.name, "state": "closed"}}):
            with self.subTest(remote=remote), self.assertRaisesRegex(ValueError, "missing"):
                build_plan(self.config, [], remote, {}, {}, milestone_titles_only=True)

    def test_occupied_target_title_is_rejected_before_writes(self):
        self.remote[self.name] = {"number": 2, "title": self.name, "state": "open"}
        with self.assertRaisesRegex(ValueError, "collision"):
            build_plan(self.config, [], self.remote, {}, {}, milestone_titles_only=True)
        with patch("scripts.sync_github_tracking.gh_api") as api:
            with self.assertRaisesRegex(ValueError, "collision"):
                apply_plan("owner/repo", self.config, [], self.remote, {}, [self.rename])
            api.assert_not_called()

    def test_invalid_and_duplicate_bindings_are_rejected(self):
        for numbers in ({self.name: True}, {self.name: 0}, {self.name: "1"}, {"unknown": 1},
                        {self.name: 1, "Other": 1}):
            config = deepcopy(self.config)
            config["milestones"]["Other"] = "description"
            config["milestone_numbers"] = numbers
            with self.subTest(numbers=numbers), self.assertRaises(ValueError):
                validate_milestone_numbers(config)

    def test_mixed_bindings_cannot_resolve_two_names_to_same_milestone(self):
        self.config["milestones"]["M0"] = "description"
        with self.assertRaisesRegex(ValueError, "multiple configured"):
            build_plan(self.config, [], self.remote, {}, self.extra)

    def test_title_only_scope_requires_complete_number_bindings(self):
        self.config["milestone_numbers"] = {}
        with self.assertRaisesRegex(ValueError, "number for every"):
            build_plan(self.config, [], self.remote, {}, {}, milestone_titles_only=True)

    def test_title_only_inventory_never_reads_issues_or_project(self):
        with patch("scripts.sync_github_tracking.pages", return_value=list(self.remote.values())) as pages:
            self.assertEqual((self.remote, {}, {}), remote_inventory("owner/repo", milestone_titles_only=True))
        pages.assert_called_once_with("repos/owner/repo/milestones?state=all")

    def audit_digest(self, title_only=True):
        args = ["audit"] + (["--milestone-titles-only"] if title_only else [])
        output = io.StringIO()
        with patch("scripts.sync_github_tracking.source_inventory", return_value=(self.config, [])), \
             patch("scripts.sync_github_tracking.remote_inventory", return_value=(self.remote, {}, self.extra)), \
             redirect_stdout(output):
            self.assertEqual(1, main(args))
        return json.loads(output.getvalue())["plan_sha256"]

    def test_full_and_title_only_digest_cannot_be_interchanged(self):
        self.assertNotEqual(self.audit_digest(), self.audit_digest(title_only=False))

    def test_apply_retains_repository_digest_and_clean_develop_guards(self):
        digest = self.audit_digest()
        cases = [
            ("wrong/repo", digest, "develop", ""),
            ("owner/repo", "wrong", "develop", ""),
            ("owner/repo", self.audit_digest(title_only=False), "develop", ""),
            ("owner/repo", digest, "feature", ""),
            ("owner/repo", digest, "develop", " M user-file"),
        ]
        for repo, supplied_digest, branch, dirty in cases:
            with self.subTest(repo=repo, digest=supplied_digest, branch=branch, dirty=dirty), \
                 patch("scripts.sync_github_tracking.source_inventory", return_value=(self.config, [])), \
                 patch("scripts.sync_github_tracking.remote_inventory", return_value=(self.remote, {}, self.extra)), \
                 patch("scripts.sync_github_tracking.subprocess.run", side_effect=[SimpleNamespace(stdout=branch), SimpleNamespace(stdout=dirty)]), \
                 patch("scripts.sync_github_tracking.apply_plan") as apply, \
                 redirect_stdout(io.StringIO()), patch("sys.stderr", new_callable=io.StringIO):
                with self.assertRaises(SystemExit):
                    main(["apply", "--milestone-titles-only", "--confirm-repository", repo,
                          "--plan-sha256", supplied_digest])
                apply.assert_not_called()

    def test_apply_uses_reviewed_title_only_operations(self):
        digest = self.audit_digest()
        with patch("scripts.sync_github_tracking.source_inventory", return_value=(self.config, [])), \
             patch("scripts.sync_github_tracking.remote_inventory", return_value=(self.remote, {}, self.extra)) as inventory, \
             patch("scripts.sync_github_tracking.subprocess.run", side_effect=[SimpleNamespace(stdout="develop"), SimpleNamespace(stdout="")]), \
             patch("scripts.sync_github_tracking.apply_plan") as apply, redirect_stdout(io.StringIO()):
            self.assertEqual(0, main(["apply", "--milestone-titles-only", "--confirm-repository", "owner/repo",
                                     "--plan-sha256", digest]))
        inventory.assert_called_once_with("owner/repo", milestone_titles_only=True)
        apply.assert_called_once_with("owner/repo", self.config, [], self.remote, {}, [self.rename])


class ScopedMilestoneTests(unittest.TestCase):
    def setUp(self):
        self.name = "M4 — Agent Braid runtime"
        self.other = "M3 — Braid semantics"
        self.config = {"repository": "owner/repo", "project_url": "https://example.test/project",
                       "milestones": {self.name: "runtime", self.other: "semantics"},
                       "closed_milestones": [], "milestone_numbers": {self.name: 6, self.other: 5}}
        self.milestones = {self.name: {"number": 6, "title": self.name, "state": "open"},
                           self.other: {"number": 5, "title": self.other, "state": "open"}}
        self.desired = []
        self.issues = {}
        self.extra = {"children": {}, "unmarked_titles": set()}
        for idx in range(14):
            key = f"SPEC-022/T{idx + 1:03}"
            task_text = f"Selected task {idx}"
            body = f"## Task\n\n{task_text}\n\n- Source: source\n- Trace: REQ-001 / SC-001\n"
            item = {"key": key, "kind": "task", "parent": None,
                    "title": f"[{key.replace('/', ' ')}] {task_text}", "state": "closed",
                    "milestone": self.name, "task_text": task_text, "body": body}
            issue = {"number": 100 + idx, "id": 1000 + idx, "title": item["title"],
                     "state": "open" if idx < 10 else "closed",
                     "milestone": {"number": 6, "title": self.name}, "body": body}
            if idx in {10, 11}:
                issue["title"] = f"stale title {idx}"
            if idx in {12, 13}:
                issue["body"] = body.replace(task_text, f"stale task {idx}")
            self.desired.append(item)
            self.issues[key] = issue
        # Deliberately noisy records outside M4 must not leak into its plan.
        for idx in range(56):
            key = f"SPEC-001/T{idx + 1:03}"
            self.desired.append({"key": key, "kind": "task", "parent": None,
                                 "title": f"desired {key}", "state": "closed",
                                 "milestone": self.other, "task_text": "other", "body": ""})
            self.issues[key] = {"number": 200 + idx, "id": 2000 + idx, "title": f"stale {key}",
                                "state": "open", "milestone": {"number": 5, "title": self.other},
                                "body": ""}

    def test_exactly_fourteen_selected_operations_exclude_fifty_six_unrelated(self):
        _, _, _, operations = milestone_plan(self.config, self.desired, self.milestones,
                                             self.issues, self.extra, 6)
        self.assertEqual(14, len(operations))
        self.assertEqual(10, sum(op["action"] == "set_state" for op in operations))
        self.assertEqual(2, sum(op["action"] == "update_title" for op in operations))
        self.assertEqual(2, sum(op["action"] == "update_task_text" for op in operations))
        self.assertTrue(all(op.get("key", "").startswith("SPEC-022/") for op in operations))

    def test_missing_moved_and_unknown_assigned_records_fail_closed(self):
        missing = deepcopy(self.issues)
        del missing["SPEC-022/T001"]
        with self.assertRaisesRegex(ValueError, "missing"):
            milestone_plan(self.config, self.desired, self.milestones, missing, self.extra, 6)
        moved = deepcopy(self.issues)
        moved["SPEC-022/T001"]["milestone"] = {"number": 5, "title": self.other}
        with self.assertRaisesRegex(ValueError, "moved"):
            milestone_plan(self.config, self.desired, self.milestones, moved, self.extra, 6)
        unknown = deepcopy(self.issues)
        unknown["SPEC-999/T001"] = {"number": 999, "milestone": {"number": 6}}
        with self.assertRaisesRegex(ValueError, "unknown or out-of-scope"):
            milestone_plan(self.config, self.desired, self.milestones, unknown, self.extra, 6)

    def test_only_selected_milestone_title_and_configured_state_are_included(self):
        config = deepcopy(self.config)
        config["closed_milestones"] = [self.name]
        milestones = deepcopy(self.milestones)
        milestones[self.name]["title"] = "M4"
        _, _, _, operations = milestone_plan(config, self.desired, milestones,
                                             self.issues, self.extra, 6)
        milestone_operations = [op for op in operations if op["action"].endswith("milestone")
                                or op["action"] in {"rename_milestone", "set_milestone_state"}]
        self.assertEqual(["rename_milestone", "set_milestone_state"],
                         [op["action"] for op in milestone_operations])
        self.assertTrue(all(op.get("number", 6) == 6 for op in milestone_operations))

    def test_digest_binds_selected_number_and_rejects_other_scope_replay(self):
        def digest(extra_args):
            output = io.StringIO()
            with patch("scripts.sync_github_tracking.source_inventory",
                       return_value=(self.config, self.desired)), \
                 patch("scripts.sync_github_tracking.remote_inventory",
                       return_value=(self.milestones, self.issues, self.extra)), \
                 redirect_stdout(output):
                self.assertIn(main(["audit", *extra_args]), (0, 1))
            return json.loads(output.getvalue())
        selected = digest(["--milestone-number", "6"])
        other = digest(["--milestone-number", "5"])
        full = digest([])
        title_only = digest(["--milestone-titles-only"])
        self.assertEqual("milestone:6", selected["scope"])
        self.assertEqual(6, selected["milestone_number"])
        self.assertNotEqual(selected["plan_sha256"], other["plan_sha256"])
        self.assertNotEqual(selected["plan_sha256"], full["plan_sha256"])
        self.assertNotEqual(selected["plan_sha256"], title_only["plan_sha256"])

    def test_scope_flags_are_mutually_exclusive_and_task_registration_is_dynamic(self):
        with patch("scripts.sync_github_tracking.source_inventory", return_value=(self.config, self.desired)), \
             patch("scripts.sync_github_tracking.remote_inventory", return_value=(self.milestones, self.issues, self.extra)), \
             redirect_stdout(io.StringIO()), patch("sys.stderr", new_callable=io.StringIO), \
             self.assertRaises(SystemExit):
            main(["audit", "--milestone-number", "6", "--milestone-titles-only"])
        key = "SPEC-022/T015"
        body = f"## Task\n\n{key}\n\n- Source: source\n- Trace: See the parent issue and assurance record.\n"
        self.desired.append({"key": key, "kind": "task", "parent": None, "title": key,
                             "state": "open", "milestone": self.name, "task_text": key, "body": body})
        self.issues[key] = {"number": 999, "milestone": {"number": 6, "title": self.name},
                            "title": key, "state": "open", "body": body}
        _, selected, _, operations = milestone_plan(self.config, self.desired, self.milestones,
                                                    self.issues, self.extra, 6)
        self.assertIn(key, {item["key"] for item in selected})
        self.assertEqual([], [op for op in operations if op.get("key") == key])

    def test_apply_rejects_plan_drift_and_passes_only_scoped_records(self):
        def audit_digest():
            output = io.StringIO()
            with patch("scripts.sync_github_tracking.source_inventory", return_value=(self.config, self.desired)), \
                 patch("scripts.sync_github_tracking.remote_inventory", return_value=(self.milestones, self.issues, self.extra)), \
                 redirect_stdout(output):
                main(["audit", "--milestone-number", "6"])
            return json.loads(output.getvalue())["plan_sha256"]

        digest = audit_digest()
        changed_issues = deepcopy(self.issues)
        changed_issues["SPEC-022/T001"]["title"] = "concurrent remote change"
        for issues in (changed_issues, self.issues):
            with patch("scripts.sync_github_tracking.source_inventory", return_value=(self.config, self.desired)), \
                 patch("scripts.sync_github_tracking.remote_inventory", return_value=(self.milestones, issues, self.extra)), \
                 patch("scripts.sync_github_tracking.subprocess.run", side_effect=[SimpleNamespace(stdout="develop"), SimpleNamespace(stdout="")]), \
                 patch("scripts.sync_github_tracking.apply_plan") as apply, \
                 redirect_stdout(io.StringIO()), patch("sys.stderr", new_callable=io.StringIO):
                if issues is changed_issues:
                    with self.assertRaises(SystemExit):
                        main(["apply", "--milestone-number", "6", "--confirm-repository", "owner/repo",
                              "--plan-sha256", digest])
                    apply.assert_not_called()
                else:
                    self.assertEqual(0, main(["apply", "--milestone-number", "6", "--confirm-repository",
                                              "owner/repo", "--plan-sha256", digest]))
                    _, selected, selected_issues, _ = milestone_plan(self.config, self.desired, self.milestones,
                                                                     self.issues, self.extra, 6)
                    self.assertEqual({item["key"] for item in selected}, set(selected_issues))
                    apply.assert_called_once()
                    args = apply.call_args.args
                    self.assertEqual({item["key"] for item in selected}, {item["key"] for item in args[2]})
                    self.assertEqual(set(selected_issues), set(args[4]))

    def new_spec_fixture(self):
        name = self.name
        spec_key = "SPEC-038"
        desired = [{"key": spec_key, "kind": "spec", "parent": None, "title": "[SPEC-038] Closure",
                    "state": "open", "milestone": name, "body": "spec body"}]
        for idx in range(1, 9):
            key = f"SPEC-038/T{idx:03}"
            task_text = f"Work package {idx}"
            desired.append({"key": key, "kind": "task", "parent": spec_key,
                            "title": f"[SPEC-038 T{idx:03}] {task_text}", "state": "open",
                            "milestone": name, "task_text": task_text,
                            "body": f"## Task\n\n{task_text}\n\n- Source: source\n- Trace: See the parent issue and assurance record.\n"})
        return desired

    def test_new_spec_bootstrap_requires_exact_allowlist_and_plans_only_creates(self):
        desired = self.new_spec_fixture()
        keys = {item["key"] for item in desired}
        with self.assertRaisesRegex(ValueError, "missing for selected"):
            milestone_plan(self.config, desired, self.milestones, {}, self.extra, 6)
        _, _, selected_issues, operations = milestone_plan(
            self.config, desired, self.milestones, {}, self.extra, 6, keys)
        self.assertEqual({}, selected_issues)
        self.assertEqual(9, sum(op["action"] == "create_issue" for op in operations))
        self.assertEqual(8, sum(op["action"] == "link_subissue" for op in operations))
        self.assertTrue(all(op["action"] not in {"update_title", "update_milestone", "set_state"}
                            for op in operations))

    def test_registered_spec038_source_records_can_be_bootstrapped_explicitly(self):
        config, all_desired = source_inventory()
        desired = [item for item in all_desired if item["key"] == "SPEC-038"
                   or item["key"].startswith("SPEC-038/")]
        self.assertTrue(desired)
        name = config["specs"]["038-m4-real-workload-closure"]["milestone"]
        milestone_number = config["milestone_numbers"][name]
        milestones = {name: {"number": milestone_number, "title": name, "state": "open"}}
        allowlist = {item["key"] for item in desired}
        with self.assertRaisesRegex(ValueError, "missing for selected"):
            milestone_plan(config, desired, milestones, {}, self.extra, milestone_number)
        _, _, _, operations = milestone_plan(config, desired, milestones, {}, self.extra,
                                             milestone_number, allowlist)
        self.assertEqual(len(desired), sum(op["action"] == "create_issue" for op in operations))
        self.assertEqual(len(desired) - 1, sum(op["action"] == "link_subissue" for op in operations))

    def test_new_record_allowlist_rejects_unknown_present_and_unselected_keys(self):
        desired = self.new_spec_fixture()
        with self.assertRaisesRegex(ValueError, "unknown source record"):
            milestone_plan(self.config, desired, self.milestones, {}, self.extra, 6, {"SPEC-999/T001"})
        existing = {"SPEC-038": {"number": 400, "milestone": {"number": 6}}}
        with self.assertRaisesRegex(ValueError, "already exists remotely"):
            milestone_plan(self.config, desired, self.milestones, existing, self.extra, 6, {"SPEC-038"})
        other = {"key": "SPEC-001/T001", "kind": "task", "parent": None, "title": "Other",
                 "state": "open", "milestone": self.other, "task_text": "Other", "body": ""}
        with self.assertRaisesRegex(ValueError, "outside milestone"):
            milestone_plan(self.config, [*desired, other], self.milestones, {}, self.extra, 6,
                           {"SPEC-001/T001"})
        with patch("scripts.sync_github_tracking.source_inventory", return_value=(self.config, desired)), \
             redirect_stdout(io.StringIO()), patch("sys.stderr", new_callable=io.StringIO):
            with self.assertRaises(SystemExit):
                main(["audit", "--milestone-number", "6", "--new-record-key", "SPEC-038",
                      "--new-record-key", "SPEC-038"])

    def test_allowlist_is_sorted_in_output_and_bound_to_apply_digest(self):
        desired = self.new_spec_fixture()
        keys = {item["key"] for item in desired}
        output = io.StringIO()
        with patch("scripts.sync_github_tracking.source_inventory", return_value=(self.config, desired)), \
             patch("scripts.sync_github_tracking.remote_inventory",
                   return_value=(self.milestones, {}, self.extra)), redirect_stdout(output):
            self.assertEqual(1, main(["audit", "--milestone-number", "6", *sum(
                (["--new-record-key", key] for key in reversed(sorted(keys))), [])]))
        audited = json.loads(output.getvalue())
        self.assertEqual(sorted(keys), audited["new_record_keys"])
        # A digest from an allowlist that omits one creation cannot authorize this plan.
        altered = {"repository": "owner/repo", "scope": "milestone:6", "milestone_number": 6,
                   "new_record_keys": sorted(keys)[:-1], "operations": audited["operations"]}
        stale_digest = hashlib.sha256(json.dumps(altered, sort_keys=True, ensure_ascii=False,
                                                  separators=(",", ":")).encode("utf-8")).hexdigest()
        with patch("scripts.sync_github_tracking.source_inventory", return_value=(self.config, desired)), \
             patch("scripts.sync_github_tracking.remote_inventory",
                   return_value=(self.milestones, {}, self.extra)), \
             redirect_stdout(io.StringIO()), patch("sys.stderr", new_callable=io.StringIO), \
             self.assertRaises(SystemExit):
            main(["apply", "--milestone-number", "6",
                  *sum((["--new-record-key", key] for key in sorted(keys)), []),
                  "--confirm-repository", "owner/repo", "--plan-sha256", stale_digest])


class UnpublishedMilestoneTests(unittest.TestCase):
    """The full audit reports, but does not fail on, deliberately unpublished milestones."""

    def setUp(self):
        self.published = "A — Published"
        self.hidden = "U — Unpublished"
        self.config = {"repository": "owner/repo", "project_url": "https://example.test/project",
                       "milestones": {self.published: "published", self.hidden: "unpublished"},
                       "closed_milestones": [], "milestone_numbers": {self.published: 1},
                       "unpublished_milestones": [self.hidden]}
        self.milestones = {self.published: {"number": 1, "title": self.published, "state": "open"}}
        body = "## Task\n\nTask\n\n- Source: source\n- Trace: See the parent issue and assurance record.\n"
        self.desired = [
            {"key": "SPEC-001", "kind": "spec", "parent": None, "title": "[SPEC-001] One",
             "milestone": self.published, "state": "open", "body": ""},
            {"key": "SPEC-002", "kind": "spec", "parent": None, "title": "[SPEC-002] Two",
             "milestone": self.hidden, "state": "open", "body": ""},
            {"key": "SPEC-002/T001", "kind": "task", "parent": "SPEC-002", "title": "[SPEC-002 T001] Task",
             "milestone": self.hidden, "state": "closed", "task_text": "Task", "body": body},
        ]
        self.issues = {"SPEC-001": {"number": 4, "id": 40, "title": "[SPEC-001] One", "state": "open",
                                    "milestone": {"number": 1, "title": self.published}, "body": ""}}
        self.extra = {"children": {"SPEC-001": set()}, "unmarked_titles": set()}

    def audit(self, args=("audit",)):
        output, errors = io.StringIO(), io.StringIO()
        with patch("scripts.sync_github_tracking.source_inventory", return_value=(self.config, self.desired)), \
             patch("scripts.sync_github_tracking.remote_inventory",
                   return_value=(self.milestones, self.issues, self.extra)), \
             redirect_stdout(output), patch("sys.stderr", errors):
            code = main(list(args))
        return code, json.loads(output.getvalue()), errors.getvalue()

    def test_listed_milestone_is_reported_but_does_not_fail_the_full_audit(self):
        code, report, errors = self.audit()
        self.assertEqual(0, code)
        self.assertEqual([], report["operations"])
        skipped = report["skipped_unpublished"][self.hidden]
        # create_milestone + two create_issue + link_subissue + set_state (closed task)
        self.assertEqual(5, skipped["pending"])
        self.assertEqual(5, len(skipped["operations"]))
        self.assertEqual({"create_milestone", "create_issue", "link_subissue", "set_state"},
                         {op["action"] for op in skipped["operations"]})
        self.assertIn(self.hidden, errors)
        self.assertIn("5 pending", errors)

    def test_drift_outside_the_list_still_fails(self):
        self.issues["SPEC-001"]["title"] = "stale"
        code, report, _ = self.audit()
        self.assertEqual(1, code)
        self.assertEqual([{"action": "update_title", "key": "SPEC-001",
                           "from": "stale", "to": "[SPEC-001] One"}], report["operations"])
        self.assertEqual(5, report["skipped_unpublished"][self.hidden]["pending"])

    def test_orphans_are_never_skipped(self):
        self.issues["SPEC-999"] = {"number": 99}
        code, report, _ = self.audit()
        self.assertEqual(1, code)
        self.assertEqual(["review_orphan"], [op["action"] for op in report["operations"]])

    def test_empty_or_absent_list_keeps_previous_behaviour(self):
        for value in (None, []):
            with self.subTest(value=value):
                if value is None:
                    self.config.pop("unpublished_milestones", None)
                else:
                    self.config["unpublished_milestones"] = value
                code, report, _ = self.audit()
                self.assertEqual(1, code)
                self.assertNotIn("skipped_unpublished", report)
                self.assertEqual(5, len(report["operations"]))

    def test_skipped_operations_are_bound_to_digest_and_never_applied(self):
        _, report, _ = self.audit()
        self.config["unpublished_milestones"] = []
        _, unlisted, _ = self.audit()
        self.assertNotEqual(report["plan_sha256"], unlisted["plan_sha256"])
        self.config["unpublished_milestones"] = [self.hidden]
        self.issues["SPEC-001"]["title"] = "stale"
        _, drifted, _ = self.audit()
        with patch("scripts.sync_github_tracking.source_inventory", return_value=(self.config, self.desired)), \
             patch("scripts.sync_github_tracking.remote_inventory",
                   return_value=(self.milestones, self.issues, self.extra)), \
             patch("scripts.sync_github_tracking.subprocess.run",
                   side_effect=[SimpleNamespace(stdout="develop"), SimpleNamespace(stdout="")]), \
             patch("scripts.sync_github_tracking.apply_plan") as apply, \
             redirect_stdout(io.StringIO()), patch("sys.stderr", new_callable=io.StringIO):
            self.assertEqual(0, main(["apply", "--confirm-repository", "owner/repo",
                                      "--plan-sha256", drifted["plan_sha256"]]))
        self.assertEqual(drifted["operations"], apply.call_args.args[5])
        self.assertTrue(all(op.get("key") != "SPEC-002" for op in apply.call_args.args[5]))

    def test_scoped_and_title_only_audits_are_unchanged(self):
        self.config["milestone_numbers"] = {self.published: 1}
        code, report, _ = self.audit(("audit", "--milestone-number", "1"))
        self.assertEqual(0, code)
        self.assertNotIn("skipped_unpublished", report)

    def test_listed_milestone_that_exists_remotely_is_refused(self):
        self.milestones[self.hidden] = {"number": 2, "title": self.hidden, "state": "open"}
        with self.assertRaisesRegex(ValueError, "exists on GitHub"):
            self.audit()

    def test_invalid_lists_are_configuration_errors(self):
        cases = {
            "unknown": ["Nope"],
            "duplicate": [self.hidden, self.hidden],
            "not a list": self.hidden,
            "non-string": [3],
            "published number": [self.published],
        }
        for name, value in cases.items():
            with self.subTest(name):
                config = deepcopy(self.config)
                config["unpublished_milestones"] = value
                with self.assertRaisesRegex(ValueError, "unpublished milestone"):
                    validate_unpublished_milestones(config)

    def test_source_inventory_validates_the_list(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            folder = root / "specs/001-example"
            folder.mkdir(parents=True)
            (folder / "spec.md").write_text("# Example\n")
            (folder / "assurance.json").write_text('{"requirements": []}')
            (folder / "tasks.md").write_text("- [ ] T001: First.\n")
            config = {"repository": "owner/repo", "project_url": "example",
                      "milestones": {"A": "first"}, "closed_milestones": [],
                      "specs": {"001-example": {"milestone": "A", "state": "open"}},
                      "task_state_overrides": {}, "project_review_pending": [],
                      "task_cancellations": {}, "unpublished_milestones": ["A", "A"]}
            path = root / "config.json"
            path.write_text(json.dumps(config))
            with self.assertRaisesRegex(ValueError, "unpublished milestone"):
                source_inventory(root, path)

    def test_committed_list_names_unpublished_milestones(self):
        config, desired = source_inventory()
        self.assertCountEqual(["M4.6 — Claude Code dynamic workflows", "Switchboard — single-host pilot"],
                              config["unpublished_milestones"])
        listed = {item["key"] for item in desired if item["milestone"] in config["unpublished_milestones"]}
        self.assertTrue({"SPEC-052", "SPEC-053", "SPEC-057", "SPEC-058", "SPEC-059", "SPEC-093"} <= listed)


if __name__ == "__main__":
    unittest.main()
