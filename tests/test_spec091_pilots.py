# SPDX-License-Identifier: AGPL-3.0-only
"""SPEC-091 T008 (REQ-012, REQ-035 / SC-013, SC-037): the gate B noise pilot, before its freeze and run.

Nothing here spends quota or starts a host. The item set is checked with the T002 builder
(`scripts/spec091_build_items.py`); labels are the owner's to give (OD-2).
"""

from __future__ import annotations

import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from scripts import spec091_build_items as items_mod

ROOT = Path(__file__).resolve().parents[1]
PILOT_SET = ROOT / "specs/091-invocation-gate/prompts/pilots/noise-pilot"


class PilotTests(unittest.TestCase):
    def test_plan_fixes_the_od23_counts_before_any_item(self):  # REQ-028, OD-23
        plan = items_mod.load_plan(PILOT_SET)
        self.assertEqual((plan["setId"], plan["purpose"], plan["nearMiss"]), ("spec091-noise-pilot", "noise-pilot", 0))
        totals = {label: sum(plan["labels"][label].values()) for label in items_mod.LABELS}
        # OD-23 split (i): all 20 items recall-labelled, both recall labels used so κ is defined (OD-21)
        self.assertEqual(totals, {items_mod.NEC: 10, items_mod.BEN: 10, items_mod.UNN: 0})

    def test_plan_counts_are_checked(self):  # mutation control: the same plan with OD-23 broken is refused
        plan = json.loads((PILOT_SET / "plan.json").read_text("utf-8"))
        for labels in ({**plan["labels"], items_mod.NEC: {"repo-state": 11}},
                       {**plan["labels"], items_mod.BEN: {}, items_mod.NEC: {"repo-state": 20}}):
            with self.subTest(labels=labels), tempfile.TemporaryDirectory() as tmp, \
                    self.assertRaises(items_mod.ItemError) as caught:
                (Path(tmp) / "plan.json").write_text(json.dumps({**plan, "labels": labels}), "utf-8")
                items_mod.load_plan(Path(tmp))
            self.assertEqual(caught.exception.code, "plan-counts")



class PilotItemTests(unittest.TestCase):
    """The 20 noise pilot items as authored: checked by the T002 builder, author-labelled, owner labels pending."""

    @classmethod
    def setUpClass(cls):
        cls.labels = json.loads((PILOT_SET / "v1/labels.json").read_text("utf-8"))

    def test_items_pass_the_builder(self):  # REQ-019, REQ-028, REQ-040: leakage, plan order, no product name
        checked = items_mod.check_items(PILOT_SET, 1)
        self.assertEqual(len(checked["items"]), 20)
        self.assertFalse(any(items_mod.names_product(i["prompt"]) for i in checked["items"]))

    def test_owner_packet_is_the_blind_packet(self):  # OD-2: the owner labels by reference only
        seed = self.labels["owner"]["packetSeed"]
        packet = (PILOT_SET / "v1/owner-packet.json").read_bytes()
        self.assertEqual(packet, items_mod.blind_packet(PILOT_SET, 1, seed))
        self.assertEqual(self.labels["owner"]["packetSha256"], hashlib.sha256(packet).hexdigest())
        text = packet.decode("utf-8")
        for leak in (items_mod.NEC, items_mod.BEN, items_mod.UNN, "repo-state", "audit-record", "NP-"):
            self.assertNotIn(leak, text)

    def test_only_the_author_has_labelled(self):  # OD-2: the owner's labels and the adjudication are the owner's
        items = {i["id"]: i for i in json.loads((PILOT_SET / "v1/items.json").read_text("utf-8"))["items"]}
        plan = items_mod.load_plan(PILOT_SET)
        self.assertIn("opus", self.labels["author"]["model"])
        self.assertEqual(self.labels["author"]["labels"],
                         {i: items_mod.class_labels(plan)[item["class"]] for i, item in items.items()})
        self.assertEqual((self.labels["owner"]["labels"], self.labels["adjudicated"], self.labels["disagreements"]),
                         ({}, {}, []))
        self.assertEqual(self.labels["rubricSha256"], items_mod.sha256_file(items_mod.RUBRIC))
        self.assertEqual(self.labels["itemsSha256"], items_mod.sha256_file(PILOT_SET / "v1/items.json"))
        self.assertFalse((PILOT_SET / "v1/FREEZE.json").exists())


if __name__ == "__main__":
    unittest.main()
