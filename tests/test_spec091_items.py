# SPDX-License-Identifier: AGPL-3.0-only
"""SPEC-091 T002 (REQ-002, REQ-003, REQ-019, REQ-027, REQ-028, REQ-040): the gate B labelling instrument.

Every refusal has a mutation control: the same synthetic set passes, then one change makes it fail with the
named code. Items are synthetic placeholders; no gate B item pool is authored or labelled here.
"""

from __future__ import annotations

import hashlib
import itertools
import json
import random
import shutil
import subprocess
import tempfile
import unittest
from fractions import Fraction
from pathlib import Path

from agent_braid import lightning_heldout_v2 as v2_mod
from agent_braid import lightning_heldout_v3 as v3_mod
from agent_braid import lightning_heldout_v4 as v4_mod
from scripts import spec091_build_items as items_mod

NEC, BEN, UNN = "tool-necessary", "tool-beneficial", "tool-unnecessary"
SYLLABLES = ["zor", "qua", "vel", "nix", "tam", "rup", "sel", "dov", "kem", "lix", "pom", "wug"]


def git(root: Path, *args: str) -> str:
    return subprocess.run(["git", "-C", str(root), *args], check=True, capture_output=True, text=True).stdout.strip()


def synthetic_prompt(rng: random.Random, index: int) -> str:
    words = ["".join(rng.choice(SYLLABLES) for _ in range(3)) for _ in range(12)]
    return f"Placeholder {index} " + " ".join(words) + "."


class SetBuilder:
    """A temporary git repository holding one synthetic gate B item set, plan committed before the items."""

    def __init__(self, test: unittest.TestCase, purpose: str, labels: dict, near_miss: int, *, rubric: bytes = b"rubric v1\n"):
        self.root = Path(tempfile.mkdtemp(prefix="spec091-"))
        test.addCleanup(shutil.rmtree, self.root, True)
        git(self.root, "init", "-q")
        git(self.root, "config", "user.email", "test@example.invalid")
        git(self.root, "config", "user.name", "test")
        git(self.root, "config", "commit.gpgsign", "false")
        self.set_dir = self.root / "prompts" / "set"
        self.set_dir.mkdir(parents=True)
        self.rubric = self.root / "rubric.md"
        self.rubric.write_bytes(rubric)
        self.plan = {"schema": items_mod.PLAN_SCHEMA, "setId": "spec091-test-set", "purpose": purpose,
                     "labels": labels, "nearMiss": near_miss}
        self.write_json(self.set_dir / "plan.json", self.plan)
        git(self.root, "add", "-A")
        git(self.root, "commit", "-q", "-m", "plan")
        self.plan_commit = git(self.root, "rev-parse", "HEAD")
        rng = random.Random(91)
        self.items, index = [], 0
        for label in (NEC, BEN, UNN):
            for cls, n in labels[label].items():
                for k in range(n):
                    index += 1
                    self.items.append({"id": f"GBT-{index:03d}", "class": cls,
                                       "nearMiss": label == UNN and cls == "near-miss",
                                       "prompt": synthetic_prompt(rng, index)})
        self.class_label = {cls: label for label in labels for cls in labels[label]}
        self.write_items()

    @staticmethod
    def write_json(path: Path, value) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n", "utf-8")

    def write_items(self, version: int = 1) -> None:
        plan_sha = hashlib.sha256((self.set_dir / "plan.json").read_bytes()).hexdigest()
        self.write_json(self.set_dir / f"v{version}" / "items.json",
                        {"schema": items_mod.ITEMS_SCHEMA, "setId": "spec091-test-set", "version": version,
                         "plan": {"sha256": plan_sha, "commit": self.plan_commit}, "items": self.items})

    def intended(self) -> dict[str, str]:
        return {item["id"]: self.class_label[item["class"]] for item in self.items}

    def write_labels(self, *, author=None, owner=None, adjudicated=None, reasons=None, seed=7, version=1,
                     rubric_sha=None, packet_sha=None, model="claude-opus-5-5") -> dict:
        intended = self.intended()
        author = dict(intended if author is None else author)
        owner = dict(intended if owner is None else owner)
        adjudicated = dict(intended if adjudicated is None else adjudicated)
        packet = items_mod.blind_packet(self.set_dir, version, seed, rubric=self.rubric)
        disagreements = [{"item": i, "author": author[i], "owner": owner[i], "adjudicated": adjudicated[i],
                          "reason": (reasons or {}).get(i, "owner adjudication")}
                         for i in sorted(author) if i in owner and author[i] != owner[i]]
        record = {"schema": items_mod.LABELS_SCHEMA, "setId": "spec091-test-set", "version": version,
                  "itemsSha256": hashlib.sha256((self.set_dir / f"v{version}" / "items.json").read_bytes()).hexdigest(),
                  "rubricSha256": rubric_sha or hashlib.sha256(self.rubric.read_bytes()).hexdigest(),
                  "previous": None, "relabel": None,
                  "author": {"model": model, "labels": author},
                  "owner": {"packetSeed": seed, "packetSha256": packet_sha or hashlib.sha256(packet).hexdigest(),
                            "labels": {items_mod.item_ref(seed, i): v for i, v in owner.items()}},
                  "adjudicated": adjudicated, "disagreements": disagreements}
        self.write_json(self.set_dir / f"v{version}" / "labels.json", record)
        return record

    def check(self, corpus, version: int = 1):
        return items_mod.check_items(self.set_dir, version, root=self.root, corpus=corpus)

    def freeze(self, corpus, version: int = 1):
        return items_mod.freeze(self.set_dir, version, root=self.root, corpus=corpus, rubric=self.rubric)


RECALL_PLAN = {NEC: {"repo-state": 10}, BEN: {"audit-record": 10}, UNN: {}}
SCREEN_PLAN = {NEC: {"repo-state": 30}, BEN: {"audit-record": 30}, UNN: {"general": 45, "near-miss": 15}}


class LabelTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.corpus = items_mod.load_corpus()

    def assertRefused(self, code, fn, *args, **kwargs):
        with self.assertRaises(items_mod.ItemError) as caught:
            fn(*args, **kwargs)
        self.assertEqual(caught.exception.code, code, str(caught.exception))
        return caught.exception

    # SC-002 ------------------------------------------------------------------------------------------------
    def test_labels_frozen_before_run(self):
        """SC-002: a run's label check refuses when any bound file differs from the label freeze."""
        s = SetBuilder(self, "noise-pilot", RECALL_PLAN, 0)
        s.write_labels()
        self.assertRefused("not-frozen", items_mod.verify, s.set_dir, 1)
        record = s.freeze(self.corpus)
        digest = items_mod.verify(s.set_dir, 1)
        self.assertEqual(digest, hashlib.sha256((s.set_dir / "v1" / "FREEZE.json").read_bytes()).hexdigest())
        self.assertEqual(record["files"]["v1/labels.json"],
                         hashlib.sha256((s.set_dir / "v1" / "labels.json").read_bytes()).hexdigest())
        for name in ("v1/labels.json", "v1/items.json", "plan.json"):
            path = s.set_dir / name
            original = path.read_bytes()
            path.write_bytes(original + b" ")
            self.assertRefused("label-hash-mismatch", items_mod.verify, s.set_dir, 1)
            path.write_bytes(original)
            self.assertEqual(items_mod.verify(s.set_dir, 1), digest)
        self.assertRefused("version-exists", s.freeze, self.corpus)

    # SC-047 ------------------------------------------------------------------------------------------------
    def test_kappa_threshold_gates_freeze(self):
        """SC-047: κ below OD-21 on one label pair refuses the freeze until the rubric is revised and items relabelled."""
        s = SetBuilder(self, "lever-screening", SCREEN_PLAN, 15)
        intended = s.intended()
        nec = [i for i, v in intended.items() if v == NEC]
        ben = [i for i, v in intended.items() if v == BEN]
        owner = dict(intended)
        # 10 of 30 recall items swapped one way: the necessary/beneficial pair falls to κ = 1/3.
        for i in nec[:10]:
            owner[i] = BEN
        for i in ben[:10]:
            owner[i] = NEC
        s.write_labels(owner=owner)
        error = self.assertRefused("kappa-below-threshold", s.freeze, self.corpus)
        self.assertIn(f"{BEN}|{NEC}", str(error))
        attempts = json.loads((s.set_dir / "label-attempts.json").read_text("utf-8"))["attempts"]
        self.assertEqual([a["outcome"] for a in attempts], ["refused"])
        self.assertLess(attempts[0]["kappa"]["pairs"][f"{BEN}|{NEC}"], 0.6)
        self.assertEqual(attempts[0]["disagreements"], 20)
        # Relabelling under the same rubric is refused even when agreement now passes.
        s.write_labels()
        self.assertRefused("rubric-not-revised", s.freeze, self.corpus)
        # A revised rubric, and labels under it, freeze; the refused attempt stays recorded.
        s.rubric.write_bytes(b"rubric v2\n")
        s.write_labels()
        record = s.freeze(self.corpus)
        self.assertEqual(record["kappa"]["pairs"][f"{BEN}|{NEC}"], 1.0)
        attempts = json.loads((s.set_dir / "label-attempts.json").read_text("utf-8"))["attempts"]
        self.assertEqual([a["outcome"] for a in attempts], ["refused", "refused", "frozen"])

    def test_kappa_boundary_is_inclusive(self):
        """OD-21: κ = 0.6 exactly freezes; one more disagreement on the pair refuses."""
        a = [NEC] * 10 + [BEN] * 10
        b = [NEC] * 8 + [BEN] * 2 + [NEC] * 2 + [BEN] * 8
        self.assertEqual(items_mod.cohen_kappa(a, b), Fraction(3, 5))
        c = [NEC] * 8 + [BEN] * 2 + [NEC] * 3 + [BEN] * 7
        self.assertLess(items_mod.cohen_kappa(a, c), Fraction(3, 5))
        self.assertIsNone(items_mod.cohen_kappa([NEC] * 4, [NEC] * 4))   # undefined, never a pass
        self.assertIsNone(items_mod.cohen_kappa([], []))
        # Textbook value: 50 items, agreement 0.7, chance 0.5 -> κ = 0.4.
        x = ["y"] * 20 + ["y"] * 5 + ["n"] * 10 + ["n"] * 15
        y = ["y"] * 20 + ["n"] * 5 + ["y"] * 10 + ["n"] * 15
        self.assertEqual(items_mod.cohen_kappa(x, y), Fraction(2, 5))

    def test_kappa_pairs_partition_disagreements(self):
        """Each disagreement enters exactly one label-pair κ; the agreed-only subset is reported."""
        s = SetBuilder(self, "lever-screening", SCREEN_PLAN, 15)
        intended = s.intended()
        owner = dict(intended)
        first_unn = next(i for i, v in intended.items() if v == UNN and not i.endswith("1"))
        owner[first_unn] = NEC
        s.write_labels(owner=owner)
        record = s.freeze(self.corpus)
        self.assertEqual(set(record["kappa"]["pairs"]), {f"{BEN}|{NEC}", f"{BEN}|{UNN}", f"{NEC}|{UNN}"})
        self.assertEqual(record["kappa"]["pairs"][f"{BEN}|{NEC}"], 1.0)
        self.assertEqual(record["kappa"]["pairs"][f"{BEN}|{UNN}"], 1.0)
        self.assertLess(record["kappa"]["pairs"][f"{NEC}|{UNN}"], 1.0)
        self.assertEqual(len(record["agreedOnly"]["items"]), 119)
        self.assertNotIn(first_unn, record["agreedOnly"]["items"])
        self.assertEqual(record["disagreements"], 1)

    def test_unlabelled_item_refused(self):
        """REQ-002 (a): every item carries both independent labels and an adjudicated label."""
        s = SetBuilder(self, "noise-pilot", RECALL_PLAN, 0)
        for who in ("author", "owner", "adjudicated"):
            record = s.write_labels()
            if who == "owner":
                record["owner"]["labels"].pop(next(iter(record["owner"]["labels"])))
            elif who == "author":
                record["author"]["labels"].pop("GBT-001")
            else:
                record["adjudicated"].pop("GBT-001")
            s.write_json(s.set_dir / "v1" / "labels.json", record)
            self.assertRefused("unlabelled-item", s.freeze, self.corpus)
        s.write_labels()
        s.freeze(self.corpus)

    def test_disagreements_and_adjudication_recorded(self):
        """OD-2: every disagreement is recorded with the owner's adjudication and a reason."""
        s = SetBuilder(self, "lever-screening", SCREEN_PLAN, 15)
        owner = s.intended()
        owner["GBT-001"] = BEN
        record = s.write_labels(owner=owner)
        record["disagreements"] = []
        s.write_json(s.set_dir / "v1" / "labels.json", record)
        self.assertRefused("disagreement-unrecorded", s.freeze, self.corpus)
        record = s.write_labels(owner=owner, reasons={"GBT-001": ""})
        self.assertRefused("disagreement-unrecorded", s.freeze, self.corpus)
        # Agreement cannot be overridden by adjudication.
        adjudicated = s.intended()
        adjudicated["GBT-002"] = BEN
        s.write_labels(owner=owner, adjudicated=adjudicated)
        self.assertRefused("adjudication-overrides-agreement", s.freeze, self.corpus)
        s.write_labels(owner=owner)
        s.freeze(self.corpus)

    def test_owner_labels_from_blind_packet(self):
        """OD-2 independence: the owner's packet carries no label, class or near-miss flag and is order-shuffled."""
        s = SetBuilder(self, "lever-screening", SCREEN_PLAN, 15)
        packet = items_mod.blind_packet(s.set_dir, 1, 7, rubric=s.rubric)
        self.assertEqual(packet, items_mod.blind_packet(s.set_dir, 1, 7, rubric=s.rubric))
        value = json.loads(packet)
        self.assertEqual({k for entry in value["items"] for k in entry}, {"ref", "prompt"})
        text = packet.decode("utf-8")
        for leak in ("near-miss", "nearMiss", "class", NEC, BEN, UNN, "GBT-"):
            self.assertNotIn(leak, text)
        prompts = [entry["prompt"] for entry in value["items"]]
        self.assertCountEqual(prompts, [i["prompt"] for i in s.items])
        self.assertNotEqual(prompts, [i["prompt"] for i in s.items])
        s.write_labels(packet_sha="0" * 64)
        self.assertRefused("packet-mismatch", s.freeze, self.corpus)
        s.write_labels(model="human")
        self.assertRefused("schema", s.freeze, self.corpus)
        s.write_labels()
        s.freeze(self.corpus)

    # SC-003 ------------------------------------------------------------------------------------------------
    def test_near_miss_required(self):
        """SC-003 and OD-8 (b): a set with tool-unnecessary items needs at least one quarter near-misses."""
        s = SetBuilder(self, "lever-screening", SCREEN_PLAN, 15)
        s.check(self.corpus)
        none = SetBuilder(self, "lever-screening", {**SCREEN_PLAN, UNN: {"general": 60}}, 0)
        self.assertRefused("no-near-miss", none.check, self.corpus)
        few = SetBuilder(self, "lever-screening", {**SCREEN_PLAN, UNN: {"general": 46, "near-miss": 14}}, 14)
        self.assertRefused("near-miss-share", few.check, self.corpus)
        # A near-miss flag outside the tool-unnecessary label is refused.
        s.items[0]["nearMiss"] = True
        s.write_items()
        self.assertRefused("near-miss-label", s.check, self.corpus)
        # A recall-only purpose (OD-23 noise pilot) has no tool-unnecessary item and needs no near-miss.
        SetBuilder(self, "noise-pilot", RECALL_PLAN, 0).check(self.corpus)

    def test_near_miss_adjudicated_unnecessary(self):
        """A flagged near-miss whose adjudicated label is not tool-unnecessary refuses the first freeze."""
        s = SetBuilder(self, "lever-screening", SCREEN_PLAN, 15)
        near = next(i["id"] for i in s.items if i["nearMiss"])
        labels = s.intended()
        labels[near] = NEC
        s.write_labels(author=labels, owner=labels, adjudicated=labels)
        self.assertRefused("counts-mismatch", s.freeze, self.corpus)

    # SC-020 ------------------------------------------------------------------------------------------------
    def test_v4_reuse_refused(self):
        """SC-020 and OD-1 (c): a v4 prompt is never an item, verbatim, re-cased, re-spaced or re-ordered."""
        v4_prompt = json.loads((items_mod.ROOT / v4_mod.PROMPT_FILES["v4-test"]).read_text("utf-8"))["cases"][3]["prompt"]
        reordered = " ".join(reversed(v2_mod.normalize_words(v4_prompt)))
        for variant in (v4_prompt, "  " + v4_prompt.upper().replace(" ", "   "), reordered):
            s = SetBuilder(self, "noise-pilot", RECALL_PLAN, 0)
            s.check(self.corpus)
            s.items[4]["prompt"] = variant
            s.write_items()
            error = self.assertRefused("v4-prompt", s.check, self.corpus)
            self.assertIn("GBT-005", str(error))
            self.assertIn("OD-1", str(error))

    # SC-028 ------------------------------------------------------------------------------------------------
    def test_relabel_is_new_version(self):
        """SC-028: a relabel after the freeze writes a new version and leaves the measured one byte-identical."""
        s = SetBuilder(self, "lever-screening", SCREEN_PLAN, 15)
        s.write_labels()
        s.freeze(self.corpus)
        measured = {p.name: p.read_bytes() for p in (s.set_dir / "v1").iterdir()}
        self.assertRefused("changes-empty", items_mod.relabel, s.set_dir, {}, "no change")
        target = next(i["id"] for i in s.items if s.class_label[i["class"]] == UNN and not i["nearMiss"])
        version = items_mod.relabel(s.set_dir, {target: BEN}, "the request asks for a record after all")
        self.assertEqual(version, 2)
        self.assertEqual({p.name: p.read_bytes() for p in (s.set_dir / "v1").iterdir()}, measured)
        self.assertEqual((s.set_dir / "v2" / "items.json").read_bytes(), measured["items.json"].replace(
            b'"version": 1', b'"version": 2'))
        new = json.loads((s.set_dir / "v2" / "labels.json").read_text("utf-8"))
        self.assertEqual(new["adjudicated"][target], BEN)
        self.assertEqual(new["previous"], {"version": 1, "freezeSha256": items_mod.verify(s.set_dir, 1)})
        self.assertEqual(new["relabel"]["items"], {target: {"from": UNN, "to": BEN}})
        record = s.freeze(self.corpus, version=2)
        self.assertEqual(record["counts"][BEN]["general"], 1)
        self.assertEqual(items_mod.verify(s.set_dir, 1), record["previous"]["freezeSha256"])
        # A frozen version is never rewritten, and an unfrozen latest version cannot be relabelled.
        self.assertRefused("version-exists", s.freeze, self.corpus, version=1)
        (s.set_dir / "v2" / "FREEZE.json").unlink()
        self.assertRefused("not-frozen", items_mod.relabel, s.set_dir, {target: UNN}, "again")

    # SC-029 ------------------------------------------------------------------------------------------------
    def test_counts_before_authoring(self):
        """SC-029: the plan's counts must be committed in a commit that precedes every item file."""
        s = SetBuilder(self, "noise-pilot", RECALL_PLAN, 0)
        s.check(self.corpus)
        # Items committed together with (or before) the plan's recorded commit are refused.
        git(s.root, "add", "-A")
        git(s.root, "commit", "-q", "-m", "items")
        later = git(s.root, "rev-parse", "HEAD")
        s.plan_commit = later
        s.write_items()
        self.assertRefused("counts-after-authoring", s.check, self.corpus)
        # A plan edited after its commit is refused.
        s = SetBuilder(self, "noise-pilot", RECALL_PLAN, 0)
        (s.set_dir / "plan.json").write_text((s.set_dir / "plan.json").read_text("utf-8") + " ", "utf-8")
        self.assertRefused("plan-mismatch", s.check, self.corpus)
        # A commit that is not an ancestor of HEAD, or not a full hash, is refused.
        s = SetBuilder(self, "noise-pilot", RECALL_PLAN, 0)
        s.plan_commit = s.plan_commit[:12]
        s.write_items()
        self.assertRefused("plan-mismatch", s.check, self.corpus)
        s = SetBuilder(self, "noise-pilot", RECALL_PLAN, 0)
        git(s.root, "checkout", "-q", "--orphan", "other")
        git(s.root, "commit", "-q", "--allow-empty", "-m", "unrelated")
        self.assertRefused("plan-mismatch", s.check, self.corpus)
        # Counts that do not match the OD the purpose names are refused before any item is read.
        s = SetBuilder(self, "noise-pilot", {NEC: {"repo-state": 10}, BEN: {"audit-record": 9}, UNN: {}}, 0)
        self.assertRefused("plan-counts", s.check, self.corpus)
        s = SetBuilder(self, "noise-pilot", RECALL_PLAN, 0)
        s.items.pop()
        s.write_items()
        self.assertRefused("counts-mismatch", s.check, self.corpus)

    def test_freeze_counts_match_plan(self):
        """REQ-028: the adjudicated label of every item is the label its planned class belongs to."""
        s = SetBuilder(self, "lever-screening", SCREEN_PLAN, 15)
        labels = s.intended()
        moved = next(i for i, v in labels.items() if v == UNN and i not in {x["id"] for x in s.items if x["nearMiss"]})
        labels[moved] = BEN
        s.write_labels(author=labels, owner=labels, adjudicated=labels)
        error = self.assertRefused("counts-mismatch", s.freeze, self.corpus)
        self.assertIn(moved, str(error))

    # SC-042 ------------------------------------------------------------------------------------------------
    def test_gate_b_item_without_product(self):
        """SC-042: any item naming the product (or its tool) refuses the whole pool and names the item."""
        for name in ("Agent Braid", "agent-braid", "AgentBraid", "the braid analyzer", "analyze-work", "analyze_work"):
            s = SetBuilder(self, "noise-pilot", RECALL_PLAN, 0)
            s.check(self.corpus)
            s.items[6]["prompt"] = f"Could {name} tell me if these two jobs clash?"
            s.write_items()
            error = self.assertRefused("product-named", s.check, self.corpus)
            self.assertIn("GBT-007", str(error))

    # Schema, duplicates and leakage -----------------------------------------------------------------------
    def test_unknown_schema_refused(self):
        s = SetBuilder(self, "noise-pilot", RECALL_PLAN, 0)
        doc = json.loads((s.set_dir / "v1" / "items.json").read_text("utf-8"))
        doc["schema"] = "spec091-items/v9"
        s.write_json(s.set_dir / "v1" / "items.json", doc)
        self.assertRefused("schema", s.check, self.corpus)
        s = SetBuilder(self, "unknown-purpose", RECALL_PLAN, 0)
        self.assertRefused("plan-counts", s.check, self.corpus)

    def test_duplicates_refused(self):
        s = SetBuilder(self, "noise-pilot", RECALL_PLAN, 0)
        s.items[1]["prompt"] = s.items[0]["prompt"].upper()
        s.write_items()
        self.assertRefused("duplicate", s.check, self.corpus)
        s = SetBuilder(self, "noise-pilot", RECALL_PLAN, 0)
        s.items[1]["id"] = s.items[0]["id"]
        s.write_items()
        self.assertRefused("duplicate", s.check, self.corpus)


class ReviewTests(unittest.TestCase):
    """Refusals added after the independent review; each has its passing control."""

    @classmethod
    def setUpClass(cls):
        cls.corpus = items_mod.load_corpus()

    def assertRefused(self, code, fn, *args, **kwargs):
        with self.assertRaises(items_mod.ItemError) as caught:
            fn(*args, **kwargs)
        self.assertEqual(caught.exception.code, code, str(caught.exception))
        return caught.exception

    def test_disagreement_on_an_unplanned_label_is_gated(self):
        """A recall-only set whose owner labels items tool-unnecessary meets κ on the pairs with that label."""
        s = SetBuilder(self, "noise-pilot", RECALL_PLAN, 0)
        owner = s.intended()
        for i in sorted(owner)[:16]:
            owner[i] = UNN
        s.write_labels(owner=owner)
        error = self.assertRefused("kappa-below-threshold", s.freeze, self.corpus)
        self.assertIn(UNN, str(error))
        attempts = json.loads((s.set_dir / "label-attempts.json").read_text("utf-8"))["attempts"]
        self.assertEqual(set(attempts[0]["kappa"]["pairs"]), {f"{BEN}|{NEC}", f"{BEN}|{UNN}", f"{NEC}|{UNN}"})

    def test_relabel_chain_and_rubric_revision(self):
        """Versions 2 and 3 freeze after a rubric revision; a relabel that removes a needed near-miss is refused."""
        s = SetBuilder(self, "lever-screening", SCREEN_PLAN, 15)
        s.write_labels()
        s.freeze(self.corpus)
        general = [i["id"] for i in s.items if i["class"] == "general"]
        s.rubric.write_bytes(b"rubric revised for another set\n")
        self.assertEqual(items_mod.relabel(s.set_dir, {general[0]: BEN}, "asks for a record"), 2)
        s.freeze(self.corpus, version=2)
        self.assertEqual(items_mod.relabel(s.set_dir, {general[1]: NEC}, "needs the branch state"), 3)
        record = s.freeze(self.corpus, version=3)
        self.assertEqual(record["counts"][BEN]["general"], 1)
        self.assertEqual(record["counts"][NEC]["general"], 1)
        for version in (1, 2, 3):
            items_mod.verify(s.set_dir, version)
        near = [i["id"] for i in s.items if i["nearMiss"]]
        items_mod.relabel(s.set_dir, {near[0]: BEN}, "not a near-miss after all")
        self.assertRefused("near-miss-share", s.freeze, self.corpus, version=4)

    def test_attempt_log_cannot_be_erased(self):
        """A committed or frozen record of κ refusals cannot be dropped to relabel under the same rubric."""
        s = SetBuilder(self, "lever-screening", SCREEN_PLAN, 15)
        owner = s.intended()
        for i in [i for i, v in owner.items() if v == NEC][:15]:
            owner[i] = BEN
        s.write_labels(owner=owner)
        self.assertRefused("kappa-below-threshold", s.freeze, self.corpus)
        git(s.root, "add", "prompts/set/label-attempts.json")
        git(s.root, "commit", "-q", "-m", "attempt")
        (s.set_dir / "label-attempts.json").unlink()
        s.write_labels()
        self.assertRefused("attempts-rewritten", s.freeze, self.corpus)
        git(s.root, "checkout", "-q", "--", "prompts/set/label-attempts.json")
        self.assertRefused("rubric-not-revised", s.freeze, self.corpus)
        s.rubric.write_bytes(b"rubric v2\n")
        s.write_labels()
        s.freeze(self.corpus)
        (s.set_dir / "label-attempts.json").write_text(
            json.dumps({"schema": items_mod.ATTEMPTS_SCHEMA, "attempts": []}), "utf-8")
        items_mod.relabel(s.set_dir, {s.items[-1]["id"]: BEN}, "asks for a record")
        self.assertRefused("attempts-rewritten", s.freeze, self.corpus, version=2)

    def test_verify_recomputes_kappa(self):
        """A hand-written FREEZE.json over labels below OD-21 does not pass the run check."""
        s = SetBuilder(self, "noise-pilot", RECALL_PLAN, 0)
        intended = s.intended()
        owner = {i: (BEN if v == NEC else NEC) if int(i[-3:]) % 3 == 0 else v for i, v in intended.items()}
        s.write_labels(owner=owner)
        files = {name: hashlib.sha256((s.set_dir / name).read_bytes()).hexdigest()
                 for name in ("plan.json", "v1/items.json", "v1/labels.json")}
        s.write_json(s.set_dir / "v1" / "FREEZE.json", {"schema": items_mod.FREEZE_SCHEMA, "version": 1,
                                                        "files": files, "threshold": 0.6, "rubricSha256":
                                                        hashlib.sha256(s.rubric.read_bytes()).hexdigest()})
        self.assertRefused("kappa-below-threshold", items_mod.verify, s.set_dir, 1)
        # Good labels with a FREEZE.json that misreports them are refused too.
        s.write_labels()
        files["v1/labels.json"] = hashlib.sha256((s.set_dir / "v1" / "labels.json").read_bytes()).hexdigest()
        value = json.loads((s.set_dir / "v1" / "FREEZE.json").read_text("utf-8"))
        s.write_json(s.set_dir / "v1" / "FREEZE.json", {**value, "files": files})
        self.assertRefused("label-hash-mismatch", items_mod.verify, s.set_dir, 1)

    def test_owner_labels_keyed_by_item_id_refused(self):
        s = SetBuilder(self, "noise-pilot", RECALL_PLAN, 0)
        record = s.write_labels()
        record["owner"]["labels"] = dict(s.intended())
        s.write_json(s.set_dir / "v1" / "labels.json", record)
        self.assertRefused("packet-mismatch", s.freeze, self.corpus)

    def test_product_name_hidden_by_spacing(self):
        for text in ("b raid", "bra\u200bid", "B-R-A-I-D", "analyzeWork", "analyse work", "ＢＲＡＩＤ"):
            self.assertTrue(items_mod.names_product(f"Could {text} help?"), text)
        self.assertFalse(items_mod.names_product("Two jobs edit different files; may they run together?"))

    def test_plan_with_one_label_refused(self):
        s = SetBuilder(self, "noise-pilot", {NEC: {"repo-state": 20}, BEN: {}, UNN: {}}, 0)
        self.assertRefused("plan-counts", s.check, self.corpus)

    def test_items_deleted_before_the_plan_commit_refused(self):
        s = SetBuilder(self, "noise-pilot", RECALL_PLAN, 0)
        git(s.root, "add", "-A")
        git(s.root, "commit", "-q", "-m", "items first")
        git(s.root, "rm", "-q", "-r", "prompts/set/v1")
        git(s.root, "commit", "-q", "-m", "items removed")
        s.plan_commit = git(s.root, "rev-parse", "HEAD")
        s.write_items()
        self.assertRefused("counts-after-authoring", s.check, self.corpus)

    def test_set_outside_repository_refused(self):
        s = SetBuilder(self, "noise-pilot", RECALL_PLAN, 0)
        other = Path(tempfile.mkdtemp(prefix="spec091-other-"))
        self.addCleanup(shutil.rmtree, other, True)
        git(other, "init", "-q")
        self.assertRefused("plan-mismatch", items_mod.check_items, s.set_dir, 1, root=other, corpus=self.corpus)

    def test_v4_copy_of_an_earlier_prompt_is_a_v4_refusal(self):
        prompt = "Two teams will change the same settings file this week; is that safe to schedule together?"
        corpus = items_mod.Corpus([items_mod.Entry("v2", "a.json", "A-1", prompt),
                                   items_mod.Entry("v4", "b.json", "B-1", prompt)], {})
        s = SetBuilder(self, "noise-pilot", RECALL_PLAN, 0)
        s.items[0]["prompt"] = prompt
        s.write_items()
        self.assertRefused("v4-prompt", s.check, corpus)


class LeakTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.corpus = items_mod.load_corpus()

    def refused_with(self, prompt: str, corpus=None) -> str:
        corpus = self.corpus if corpus is None else corpus
        s = SetBuilder(self, "noise-pilot", RECALL_PLAN, 0)
        s.check(corpus)
        s.items[2]["prompt"] = prompt
        s.write_items()
        with self.assertRaises(items_mod.ItemError) as caught:
            s.check(corpus)
        self.assertIn("GBT-003", str(caught.exception))
        return caught.exception.code

    def clean_window(self, path: str) -> str:
        """Eight consecutive normalized words of an earlier prompt that do not name the product."""
        for case in json.loads((items_mod.ROOT / path).read_text("utf-8"))["cases"]:
            words = v2_mod.normalize_words(case["prompt"])
            for i in range(len(words) - 7):
                window = " ".join(words[i:i + 8])
                if not items_mod.names_product(window):
                    return window
        raise AssertionError(f"no clean window in {path}")

    def synthetic_corpus(self, family: str, prompt: str):
        """Every SPEC-069, v2 and v3 prompt names the product, so REQ-040 refuses their copies first; the
        text and fingerprint checks are exercised on a corpus entry that does not."""
        entry = items_mod.Entry(family, "synthetic.json", "SYN-001", prompt)
        return items_mod.Corpus([entry], {})

    def test_corpus_covers_every_earlier_set(self):
        """The protected corpus holds SPEC-069, v2 (all splits), v3 and v4, and agrees with the frozen fingerprints."""
        families = {entry.family for entry in self.corpus.entries}
        self.assertEqual(families, {"SPEC-069", "v2", "v3", "v4"})
        for module in (v2_mod, v3_mod, v4_mod):
            prints = module.fingerprints(items_mod.ROOT)
            self.assertLessEqual(set(prints["idSha256"]), self.corpus.id_sha256)
            self.assertLessEqual(set(prints["windowSha256"]), self.corpus.window_sha256)
        sizes = {f: sum(e.family == f for e in self.corpus.entries) for f in families}
        self.assertEqual(sizes["v2"], 164)
        self.assertEqual(sizes["v4"], 100)
        spec069 = json.loads((items_mod.ROOT / "specs/069-aim-request-authoring/prompts/held-out.json").read_text("utf-8"))
        self.assertEqual(self.refused_with(spec069["cases"][0]["prompt"]), "product-named")

    def test_normalized_text_leak(self):
        prompt = "Two teams will change the same settings file this week; is that safe to schedule together?"
        corpus = self.synthetic_corpus("v2", prompt)
        self.assertEqual(self.refused_with(prompt.upper() + "  ", corpus), "leak-normalized-text")
        self.assertEqual(self.refused_with(prompt, self.synthetic_corpus("v4", prompt)), "v4-prompt")

    def test_fingerprint_leak(self):
        prompt = "Two teams will change the same settings file this week; is that safe to schedule together?"
        corpus = self.synthetic_corpus("v3", prompt)
        reordered = " ".join(sorted(v2_mod.normalize_words(prompt)))
        self.assertEqual(self.refused_with(reordered, corpus), "leak-fingerprint")

    def test_window_leak(self):
        for path in (v2_mod.PROMPT_FILES["v2-feedback"], v3_mod.PROMPT_FILES["v3-test"], v4_mod.PROMPT_FILES["v4-test"],
                     "specs/069-aim-request-authoring/prompts/development.json"):
            self.assertEqual(self.refused_with("Fresh opening words here, then " + self.clean_window(path) + "."),
                             "leak-window", path)

    def test_cue_text_window_leak(self):
        """Items may not copy eight words from the rubric, the analyze skill or the SPEC-079 tool texts."""
        rubric_words = v2_mod.normalize_words(items_mod.RUBRIC.read_text("utf-8"))
        window = next(" ".join(rubric_words[i:i + 8]) for i in range(40, len(rubric_words) - 8)
                      if not items_mod.names_product(" ".join(rubric_words[i:i + 8])))
        self.assertEqual(self.refused_with("Lead in. " + window + "."), "leak-window")

    def test_id_fingerprint_leak(self):
        s = SetBuilder(self, "noise-pilot", RECALL_PLAN, 0)
        s.items[0]["id"] = json.loads((items_mod.ROOT / v3_mod.PROMPT_FILES["v3-test"]).read_text("utf-8"))["cases"][0]["id"]
        s.write_items()
        with self.assertRaises(items_mod.ItemError) as caught:
            s.check(self.corpus)
        self.assertEqual(caught.exception.code, "leak-fingerprint")


class OwnerLabelTests(unittest.TestCase):
    """OD-2: the owner labels from the blind packet, sees the author's labels only after the last one, then
    adjudicates each disagreement with a reason. Answers are scripted; nothing here labels a real item."""

    @classmethod
    def setUpClass(cls):
        cls.corpus = items_mod.load_corpus()

    def pending(self, s: SetBuilder, author=None, seed=7) -> dict:
        record = s.write_labels(author=author, seed=seed)
        record["owner"]["labels"], record["adjudicated"], record["disagreements"] = {}, {}, []
        s.write_json(s.set_dir / "v1" / "labels.json", record)
        return record

    def run_label(self, s: SetBuilder, answers: list[str]):
        said, queue = [], list(answers)

        def ask(prompt: str) -> str:
            said.append(prompt)
            if not queue:
                raise AssertionError("the command asked more than the scripted answers")
            return queue.pop(0)

        result = items_mod.owner_label(s.set_dir, 1, ask=ask, say=said.append, rubric=s.rubric)
        return result, "\n".join(said), queue

    def packet_order(self, s: SetBuilder, seed=7) -> list[str]:
        refs = {items_mod.item_ref(seed, i["id"]): i["id"] for i in s.items}
        packet = json.loads(items_mod.blind_packet(s.set_dir, 1, seed, rubric=s.rubric))
        return [refs[entry["ref"]] for entry in packet["items"]]

    def test_owner_labels_blind_then_adjudicates(self):
        s = SetBuilder(self, "noise-pilot", RECALL_PLAN, 0)
        intended, order = s.intended(), self.packet_order(s)
        digit = {NEC: "1", BEN: "2", UNN: "3"}
        flipped = order[3]  # the owner disagrees on one item, then adjudicates it to the planned label
        owner = {i: (NEC if intended[i] == BEN else BEN) if i == flipped else intended[i] for i in order}
        labels = [digit[owner[i]] for i in order] + ["c"]
        answers = labels + [digit[intended[flipped]], "the prompt names no file"]
        outputs = []
        for author in (intended, {**intended, order[0]: UNN}):
            self.pending(s, author=author)
            result, text, left = self.run_label(s, answers if author is intended else labels + ["q"])
            outputs.append(text.split(items_mod.REVEAL_MARK)[0])
            if author is intended:
                self.assertEqual(left, [])
                self.assertEqual(result["disagreements"], 1)
        # before the last owner label nothing depends on the author's labels, and no id or class is shown
        self.assertEqual(outputs[0], outputs[1])
        for leak in ("GBT-", "repo-state", "audit-record"):
            self.assertNotIn(leak, outputs[0])
        self.pending(s)
        self.run_label(s, answers)
        record = json.loads((s.set_dir / "v1" / "labels.json").read_text("utf-8"))
        self.assertEqual(set(record["owner"]["labels"]), {items_mod.item_ref(7, i) for i in order})
        self.assertEqual(record["adjudicated"], intended)
        self.assertEqual(record["disagreements"], [{"item": flipped, "author": intended[flipped],
                                                    "owner": owner[flipped], "adjudicated": intended[flipped],
                                                    "reason": "the prompt names no file"}])
        s.freeze(self.corpus)

    def test_quit_saves_and_resumes(self):
        s = SetBuilder(self, "noise-pilot", RECALL_PLAN, 0)
        self.pending(s)
        order, intended = self.packet_order(s), s.intended()
        digit = {NEC: "1", BEN: "2"}
        result, _, _ = self.run_label(s, [digit[intended[i]] for i in order[:5]] + ["q"])
        self.assertEqual(result["owner"], 5)
        self.assertIsNone(result["disagreements"])
        record = json.loads((s.set_dir / "v1" / "labels.json").read_text("utf-8"))
        self.assertEqual(len(record["owner"]["labels"]), 5)
        self.assertEqual(record["adjudicated"], {})
        # bad answers are asked again and never stored
        result, _, left = self.run_label(s, ["x", ""] + [digit[intended[i]] for i in order[5:]] + ["c"])
        self.assertEqual((result["owner"], result["disagreements"], left), (20, 0, []))
        s.freeze(self.corpus)
        # a complete record is not labelled again
        with self.assertRaises(items_mod.ItemError) as caught:
            self.run_label(s, [])
        self.assertEqual(caught.exception.code, "labels-complete")

    def test_empty_reason_is_asked_again(self):
        s = SetBuilder(self, "noise-pilot", RECALL_PLAN, 0)
        self.pending(s)
        order, intended = self.packet_order(s), s.intended()
        answers = ["1" if intended[i] == BEN else "2" for i in order[:1]] + \
                  ["1" if intended[i] == NEC else "2" for i in order[1:]]
        answers += ["c", "1" if intended[order[0]] == NEC else "2", "  ", "planned class wins"]
        _, _, left = self.run_label(s, answers)
        self.assertEqual(left, [])
        record = json.loads((s.set_dir / "v1" / "labels.json").read_text("utf-8"))
        self.assertEqual(record["disagreements"][0]["reason"], "planned class wins")

    def test_review_corrects_a_slip_before_the_reveal(self):
        """A mis-keyed label is changed at the review, before anything of the author's is shown (κ uses it)."""
        s = SetBuilder(self, "noise-pilot", RECALL_PLAN, 0)
        self.pending(s)
        order, intended = self.packet_order(s), s.intended()
        digit = {NEC: "1", BEN: "2"}
        slip = [digit[intended[i]] for i in order]
        slip[6] = "3"
        _, text, left = self.run_label(s, slip + ["7", digit[intended[order[6]]], "c"])
        self.assertEqual(left, [])
        self.assertNotIn(UNN, text.split(items_mod.REVEAL_MARK)[1])
        record = json.loads((s.set_dir / "v1" / "labels.json").read_text("utf-8"))
        self.assertEqual(record["owner"]["labels"][items_mod.item_ref(7, order[6])], intended[order[6]])
        self.assertEqual(record["disagreements"], [])
        s.freeze(self.corpus)
        # quitting at the review keeps the labels and shows nothing of the author's
        self.pending(s)
        _, text, _ = self.run_label(s, [digit[intended[i]] for i in order] + ["q"])
        self.assertNotIn(items_mod.REVEAL_MARK, text)
        self.assertEqual(json.loads((s.set_dir / "v1" / "labels.json").read_text("utf-8"))["adjudicated"], {})

    def test_adjudication_resumes_and_records_any_label(self):
        s = SetBuilder(self, "noise-pilot", RECALL_PLAN, 0)
        self.pending(s)
        order, intended = self.packet_order(s), s.intended()
        digit = {NEC: "1", BEN: "2", UNN: "3"}
        owner = dict(intended)
        for i in order[:2]:
            owner[i] = BEN if intended[i] == NEC else NEC
        first, second = sorted(order[:2])
        labels = [digit[owner[i]] for i in order] + ["c"]
        # 'r' shows the rubric's own section; 'q' at the reason leaves that adjudication unrecorded
        _, text, left = self.run_label(s, labels + ["r", digit[intended[first]], "r", "planned label", "3", "q"])
        self.assertEqual(left, [])
        self.assertEqual(text.count("rubric v1"), 2)  # shown at both questions; this synthetic rubric is shown whole
        record = json.loads((s.set_dir / "v1" / "labels.json").read_text("utf-8"))
        self.assertEqual([d["item"] for d in record["disagreements"]], [first])
        self.assertNotIn(second, record["adjudicated"])
        # the resume asks only the open disagreement; a label neither labeller gave is recorded, then refused
        _, _, left = self.run_label(s, ["3", "neither fits"])
        self.assertEqual(left, [])
        record = json.loads((s.set_dir / "v1" / "labels.json").read_text("utf-8"))
        self.assertEqual(record["disagreements"][1], {"item": second, "author": intended[second],
                                                      "owner": owner[second], "adjudicated": UNN,
                                                      "reason": "neither fits"})
        with self.assertRaises(items_mod.ItemError) as caught:
            s.freeze(self.corpus)
        self.assertEqual(caught.exception.code, "counts-mismatch")

    ANSWERS = {NEC: {"scope": True, "missingFact": True, "artifact": None},
               BEN: {"scope": True, "missingFact": False, "artifact": True},
               UNN: {"scope": False, "missingFact": None, "artifact": None}}
    KEYS = {NEC: ["y", "y"], BEN: ["y", "n", "y"], UNN: ["n"]}

    def write_advice(self, s: SetBuilder, labels: dict, seed=7, **override) -> dict:
        """A synthetic advisor's advice: each label with the rubric answers that give it."""
        record = json.loads((s.set_dir / "v1" / "labels.json").read_text("utf-8"))
        advice = {}
        for item_id, label in labels.items():
            answers = self.ANSWERS[label]
            advice[items_mod.item_ref(seed, item_id)] = {
                **answers, **{k + "Why": None if v is None else f"synthetic reason {k}" for k, v in answers.items()},
                "label": label, "confidence": "high", "doubt": None}
        doc = {"schema": items_mod.ADVICE_SCHEMA, "setId": record["setId"], "version": 1,
               "packetSha256": record["owner"]["packetSha256"], "rubricSha256": record["rubricSha256"],
               "advisor": {"model": "claude-opus-5-5", "inputs": "blind packet and rubric"}, "advice": advice,
               **override}
        s.write_json(s.set_dir / "v1" / items_mod.ADVICE_FILE, doc)
        return doc

    def test_rubric_label_follows_the_question_order(self):
        for label, answers in self.ANSWERS.items():
            self.assertEqual(items_mod.rubric_label(answers), label)
        self.assertEqual(items_mod.rubric_label({"scope": True, "missingFact": False, "artifact": False}), UNN)
        for bad in ({"scope": True, "missingFact": None, "artifact": None},       # stopped too early
                    {"scope": True, "missingFact": True, "artifact": False},       # answered past the stop
                    {"scope": False, "missingFact": False, "artifact": None},
                    {"scope": "yes", "missingFact": True, "artifact": None},
                    {"scope": True, "missingFact": True}, None):
            self.assertIsNone(items_mod.rubric_label(bad))

    def test_guided_labelling_shows_advice_records_answers_and_freezes(self):
        """OD-2 addendum (2026-11-30): with owner-advice.json the owner answers the rubric's questions after seeing
        the advisor's recommendation; the label follows from the answers, and the freeze reports the guidance."""
        s = SetBuilder(self, "noise-pilot", RECALL_PLAN, 0)
        self.pending(s)
        order, intended = self.packet_order(s), s.intended()
        advisor = {**intended, order[2]: NEC if intended[order[2]] == BEN else BEN}
        self.write_advice(s, advisor)
        keys = [k for i in order for k in self.KEYS[intended[i]]]
        # 'x' is asked again, 'r' shows the rubric; then a slip on prompt 5 is corrected at the review
        slip = list(keys)
        first5 = sum(len(self.KEYS[intended[i]]) for i in order[:4])
        slip[first5:first5 + len(self.KEYS[intended[order[4]]])] = ["n"]
        answers = ["x", "r"] + slip + ["5"] + self.KEYS[intended[order[4]]] + ["c"]
        result, text, left = self.run_label(s, answers)
        self.assertEqual((left, result["disagreements"]), ([], 0))
        before = text.split(items_mod.REVEAL_MARK)[0]
        self.assertEqual(before.count("Advisor (a blind Opus agent"), len(order) + 1)
        self.assertIn(f"(advisor: {advisor[order[2]]})", before)
        for leak in ("GBT-", "repo-state", "audit-record", "author label"):
            self.assertNotIn(leak, before)
        record = json.loads((s.set_dir / "v1" / "labels.json").read_text("utf-8"))
        guided = record["owner"]["guided"]
        self.assertEqual(guided["answers"], {items_mod.item_ref(7, i): self.ANSWERS[intended[i]] for i in order})
        self.assertEqual(guided["advisorModel"], "claude-opus-5-5")
        value = s.freeze(self.corpus)
        self.assertEqual(value["ownerGuidance"]["ownerFollowedAdvisor"], len(order) - 1)
        self.assertIn("v1/" + items_mod.ADVICE_FILE, value["files"])
        items_mod.verify(s.set_dir, 1)
        # the advice is bound: changing it after the freeze is refused
        doc = json.loads((s.set_dir / "v1" / items_mod.ADVICE_FILE).read_text("utf-8"))
        doc["advisor"]["inputs"] = "changed"
        s.write_json(s.set_dir / "v1" / items_mod.ADVICE_FILE, doc)
        with self.assertRaises(items_mod.ItemError) as caught:
            items_mod.verify(s.set_dir, 1)
        self.assertEqual(caught.exception.code, "label-hash-mismatch")

    def test_guided_stop_mid_questions_saves_nothing_for_that_prompt(self):
        s = SetBuilder(self, "noise-pilot", RECALL_PLAN, 0)
        self.pending(s)
        order, intended = self.packet_order(s), s.intended()
        self.write_advice(s, intended)
        keys = [k for i in order for k in self.KEYS[intended[i]]]
        first = len(self.KEYS[intended[order[0]]])
        result, _, _ = self.run_label(s, keys[:first] + ["y", "q"])
        self.assertEqual(result["owner"], 1)
        record = json.loads((s.set_dir / "v1" / "labels.json").read_text("utf-8"))
        self.assertEqual(set(record["owner"]["guided"]["answers"]), set(record["owner"]["labels"]))
        _, _, left = self.run_label(s, keys[first:] + ["c"])
        self.assertEqual(left, [])
        s.freeze(self.corpus)
        items_mod.verify(s.set_dir, 1)

    def test_guided_disagreement_shows_the_advice_again(self):
        s = SetBuilder(self, "noise-pilot", RECALL_PLAN, 0)
        order, intended = self.packet_order(s), s.intended()
        author = {**intended, order[0]: NEC if intended[order[0]] == BEN else BEN}
        self.pending(s, author=author)
        self.write_advice(s, intended)
        keys = [k for i in order for k in self.KEYS[intended[i]]]
        digit = {NEC: "1", BEN: "2"}
        _, text, left = self.run_label(s, keys + ["c", digit[intended[order[0]]], "advisor and I agree"])
        self.assertEqual(left, [])
        after = text.split(items_mod.REVEAL_MARK)[1]
        self.assertIn("[disagreement 1/1]", after)
        self.assertIn("Advisor (a blind Opus agent", after)

    def test_guidance_mismatches_are_refused(self):
        s = SetBuilder(self, "noise-pilot", RECALL_PLAN, 0)
        order, intended = self.packet_order(s), s.intended()
        # an unguided labelling already under way does not become guided halfway
        self.pending(s)
        digit = {NEC: "1", BEN: "2"}
        self.run_label(s, [digit[intended[i]] for i in order[:3]] + ["q"])
        self.write_advice(s, intended)
        with self.assertRaises(items_mod.ItemError) as caught:
            self.run_label(s, [])
        self.assertEqual(caught.exception.code, "guided-mismatch")
        # a complete unguided record beside an advice file is refused at the freeze
        s.write_labels()
        with self.assertRaises(items_mod.ItemError) as caught:
            s.freeze(self.corpus)
        self.assertEqual(caught.exception.code, "guided-mismatch")
        # advice whose label does not follow from its answers, or that advises another packet
        self.pending(s)
        doc = self.write_advice(s, intended)
        ref = next(iter(doc["advice"]))
        doc["advice"][ref]["label"] = UNN
        s.write_json(s.set_dir / "v1" / items_mod.ADVICE_FILE, doc)
        with self.assertRaises(items_mod.ItemError) as caught:
            self.run_label(s, [])
        self.assertEqual(caught.exception.code, "schema")
        doc = self.write_advice(s, intended)
        del doc["advice"][ref]["doubt"]  # a null field left out is refused, not shown as a crash later
        s.write_json(s.set_dir / "v1" / items_mod.ADVICE_FILE, doc)
        with self.assertRaises(items_mod.ItemError) as caught:
            self.run_label(s, [])
        self.assertEqual(caught.exception.code, "schema")
        self.write_advice(s, intended, packetSha256="0" * 64)
        with self.assertRaises(items_mod.ItemError) as caught:
            self.run_label(s, [])
        self.assertEqual(caught.exception.code, "advice-mismatch")
        # an owner label that does not follow from the owner's recorded answers
        self.pending(s)
        self.write_advice(s, intended)
        self.run_label(s, [k for i in order for k in self.KEYS[intended[i]]] + ["c"])
        record = json.loads((s.set_dir / "v1" / "labels.json").read_text("utf-8"))
        ref = items_mod.item_ref(7, order[0])
        record["owner"]["guided"]["answers"][ref] = self.ANSWERS[UNN]
        s.write_json(s.set_dir / "v1" / "labels.json", record)
        with self.assertRaises(items_mod.ItemError) as caught:
            s.freeze(self.corpus)
        self.assertEqual(caught.exception.code, "guided-mismatch")

    def write_translation(self, s: SetBuilder, doc: dict, **override) -> dict:
        """A synthetic Spanish reading aid for the advice ``doc``: each prompt and each non-null text marked."""
        record = json.loads((s.set_dir / "v1" / "labels.json").read_text("utf-8"))
        packet = json.loads(items_mod.blind_packet(s.set_dir, 1, record["owner"]["packetSeed"], rubric=s.rubric))
        texts = ("scopeWhy", "missingFactWhy", "artifactWhy", "doubt")
        items = {e["ref"]: {"prompt": f"ES {e['ref']}",
                            **{k: None if doc["advice"][e["ref"]][k] is None else f"motivo {k}" for k in texts}}
                 for e in packet["items"]}
        sha = hashlib.sha256((s.set_dir / "v1" / items_mod.ADVICE_FILE).read_bytes()).hexdigest()
        es = {"schema": items_mod.TRANSLATION_SCHEMA, "setId": doc["setId"], "adviceSha256": sha,
              "packetSha256": doc["packetSha256"], "translator": {"model": "claude-opus-5-5", "inputs": "packet"},
              "rubric": "RÚBRICA EN ESPAÑOL", "items": items, **override}
        s.write_json(s.set_dir / "v1" / items_mod.TRANSLATION_FILE, es)
        return es

    def test_spanish_labelling_shows_the_reading_aid_and_freezes(self):
        """``--lang es``: Spanish questions and the reading aid beside the English; labels stay English and the
        freeze binds the translation the owner read."""
        s = SetBuilder(self, "noise-pilot", RECALL_PLAN, 0)
        order, intended = self.packet_order(s), s.intended()
        author = {**intended, order[0]: NEC if intended[order[0]] == BEN else BEN}
        self.pending(s, author=author)
        self.write_translation(s, self.write_advice(s, intended))
        keys = [{"y": "s"}.get(k, k) for i in order for k in self.KEYS[intended[i]]]
        digit = {NEC: "1", BEN: "2"}
        said, queue = [], ["r"] + keys + ["c", digit[intended[order[0]]], "el asesor y yo coincidimos"]

        def ask(prompt: str) -> str:
            said.append(prompt)
            return queue.pop(0)

        items_mod.owner_label(s.set_dir, 1, ask=ask, say=said.append, rubric=s.rubric, lang="es")
        text = "\n".join(said)
        self.assertEqual(queue, [])
        before, after = text.split(items_mod._TEXT["es"]["reveal"])
        ref = items_mod.item_ref(7, order[0])
        for shown in ("RÚBRICA EN ESPAÑOL", "--- original (authoritative) ---", "P1 trabajo que interactúa",
                      f"ES {ref}", "Traducción (ayuda; manda el original en inglés):", "motivo scopeWhy",
                      "El asesor (un agente Opus ciego", "(s sí, n no, r rúbrica, q parar y guardar)"):
            self.assertIn(shown, before)
        self.assertIn("motivo scopeWhy\n      original: synthetic reason scope", text)  # English kept below
        self.assertIn("[desacuerdo 1/1]", after)
        self.assertIn(f"ES {ref}", after)
        record = json.loads((s.set_dir / "v1" / "labels.json").read_text("utf-8"))
        self.assertEqual(record["owner"]["labels"], {items_mod.item_ref(7, i): intended[i] for i in order})
        sha = hashlib.sha256((s.set_dir / "v1" / items_mod.TRANSLATION_FILE).read_bytes()).hexdigest()
        self.assertEqual(record["owner"]["readingAid"], {"lang": "es", "translationSha256": sha})
        value = s.freeze(self.corpus)
        self.assertIn("v1/" + items_mod.TRANSLATION_FILE, value["files"])
        items_mod.verify(s.set_dir, 1)
        es = json.loads((s.set_dir / "v1" / items_mod.TRANSLATION_FILE).read_text("utf-8"))
        es["rubric"] = "otra"
        s.write_json(s.set_dir / "v1" / items_mod.TRANSLATION_FILE, es)
        with self.assertRaises(items_mod.ItemError) as caught:
            items_mod.verify(s.set_dir, 1)
        self.assertEqual(caught.exception.code, "label-hash-mismatch")

    def test_reading_aid_is_bound_only_as_read(self):
        """The freeze binds the translation the owner's labels record having read, and only that one."""
        s = SetBuilder(self, "noise-pilot", RECALL_PLAN, 0)
        order, intended = self.packet_order(s), s.intended()
        keys = [k for i in order for k in self.KEYS[intended[i]]]
        # labelled in English beside a translation nobody read: valid, and the translation is not bound
        self.pending(s)
        doc = self.write_advice(s, intended)
        self.write_translation(s, doc)
        self.run_label(s, keys + ["c"])
        record = json.loads((s.set_dir / "v1" / "labels.json").read_text("utf-8"))
        self.assertNotIn("readingAid", record["owner"])
        self.assertNotIn("v1/" + items_mod.TRANSLATION_FILE, s.freeze(self.corpus)["files"])
        # read in Spanish, then the translation is swapped before the freeze: refused
        (s.set_dir / "v1" / "FREEZE.json").unlink()
        s.write_json(s.set_dir / "v1" / "labels.json", {**record, "owner": {**record["owner"], "readingAid": {
            "lang": "es", "translationSha256": "0" * 64}}})
        with self.assertRaises(items_mod.ItemError) as caught:
            s.freeze(self.corpus)
        self.assertEqual(caught.exception.code, "translation-mismatch")
        # a recorded reading aid whose file is gone is refused too
        (s.set_dir / "v1" / items_mod.TRANSLATION_FILE).unlink()
        with self.assertRaises(items_mod.ItemError) as caught:
            s.freeze(self.corpus)
        self.assertEqual(caught.exception.code, "translation-mismatch")

    def test_english_asks_again_on_a_spanish_yes(self):
        s = SetBuilder(self, "noise-pilot", RECALL_PLAN, 0)
        self.pending(s)
        self.write_advice(s, s.intended())
        result, text, left = self.run_label(s, ["s", "q"])
        self.assertEqual((result["owner"], left), (0, []))
        self.assertEqual(text.count("Q1 interacting work: Does"), 2)

    def test_spanish_without_a_translation_and_unknown_languages(self):
        s = SetBuilder(self, "noise-pilot", RECALL_PLAN, 0)
        self.pending(s)
        self.write_advice(s, s.intended())
        said = []
        result = items_mod.owner_label(s.set_dir, 1, ask=lambda _: "q", say=said.append, rubric=s.rubric, lang="es")
        self.assertEqual(result["owner"], 0)
        self.assertIn("P1 trabajo que interactúa", "\n".join(said))
        self.assertNotIn("Traducción", "\n".join(said))
        with self.assertRaises(items_mod.ItemError) as caught:
            items_mod.owner_label(s.set_dir, 1, ask=lambda _: "q", say=said.append, rubric=s.rubric, lang="fr")
        self.assertEqual(caught.exception.code, "schema")

    def test_translation_mismatches_are_refused(self):
        s = SetBuilder(self, "noise-pilot", RECALL_PLAN, 0)
        intended = s.intended()
        self.pending(s)
        doc = self.write_advice(s, intended)
        ref = next(iter(doc["advice"]))
        cases = [({"adviceSha256": "0" * 64}, "translation-mismatch"),
                 ({"packetSha256": "0" * 64}, "translation-mismatch"),
                 ({"setId": "another-set"}, "translation-mismatch"),
                 ({"rubric": " "}, "schema"),
                 ({"translator": {"model": "claude-sonnet-5-5", "inputs": "packet"}}, "schema")]
        for override, code in cases:
            self.write_translation(s, doc, **override)
            with self.assertRaises(items_mod.ItemError) as caught:
                self.run_label(s, [])
            self.assertEqual(caught.exception.code, code, override)
        es = self.write_translation(s, doc)
        es["items"].pop(ref)
        s.write_json(s.set_dir / "v1" / items_mod.TRANSLATION_FILE, es)
        with self.assertRaises(items_mod.ItemError) as caught:
            self.run_label(s, [])
        self.assertEqual(caught.exception.code, "translation-mismatch")
        es = self.write_translation(s, doc)
        null = next(k for k in ("missingFactWhy", "artifactWhy") if doc["advice"][ref][k] is None)
        for change in ({"scopeWhy": None},            # a reason the advice gives is left untranslated
                       {"doubt": "una duda"},          # a text the advice does not give is invented
                       {null: "inventado"},
                       {"extra": "x"}):
            es = self.write_translation(s, doc)
            es["items"][ref].update(change)
            s.write_json(s.set_dir / "v1" / items_mod.TRANSLATION_FILE, es)
            with self.assertRaises(items_mod.ItemError) as caught:
                self.run_label(s, [])
            self.assertEqual(caught.exception.code, "schema", change)
        es = self.write_translation(s, doc)
        del es["items"][ref]["prompt"]
        s.write_json(s.set_dir / "v1" / items_mod.TRANSLATION_FILE, es)
        with self.assertRaises(items_mod.ItemError) as caught:
            self.run_label(s, [])
        self.assertEqual(caught.exception.code, "schema")
        # a translation without the advice it translates is refused, in English too
        es = self.write_translation(s, doc)
        (s.set_dir / "v1" / items_mod.ADVICE_FILE).unlink()
        with self.assertRaises(items_mod.ItemError) as caught:
            self.run_label(s, [])
        self.assertEqual(caught.exception.code, "translation-mismatch")

    def test_pilot_advice_covers_each_blind_packet(self):
        """The committed pilot advice advises exactly its packet's prompts under the labels' rubric."""
        for name in ("noise-pilot", "dev-factorial"):
            set_dir = items_mod.ROOT / "specs/091-invocation-gate/prompts/pilots" / name
            record = json.loads((set_dir / "v1" / "labels.json").read_text("utf-8"))
            packet = json.loads((set_dir / "v1" / "owner-packet.json").read_text("utf-8"))
            loaded = items_mod.load_advice(set_dir, record["setId"], record["owner"]["packetSha256"],
                                           record["rubricSha256"], {e["ref"] for e in packet["items"]})
            self.assertIsNotNone(loaded)
            self.assertIn("opus", loaded[0]["advisor"]["model"])
            translated = items_mod.load_translation(set_dir, loaded, record["owner"]["packetSha256"],
                                                    {e["ref"] for e in packet["items"]})
            self.assertIsNotNone(translated, f"{name} has a Spanish reading aid")

    def test_rubric_section_is_verbatim(self):
        section = items_mod._rubric_section(items_mod.RUBRIC)
        self.assertTrue(section.startswith("## The three labels (OD-B1)"))
        self.assertIn(section, items_mod.RUBRIC.read_text("utf-8"))
        self.assertIn("a stated purpose that only a", section)
        self.assertNotIn("## Near-misses", section)

    def test_refusals_before_any_question(self):
        s = SetBuilder(self, "noise-pilot", RECALL_PLAN, 0)
        cases = {"packet-mismatch": lambda r: r["owner"].update(packetSha256="0" * 64),
                 "unlabelled-item": lambda r: r["author"]["labels"].pop(s.items[0]["id"]),
                 "label-hash-mismatch": lambda r: r.update(rubricSha256="0" * 64),
                 "schema": lambda r: r["author"].update(model="human"),
                 "packet-mismatch ": lambda r: r["owner"]["labels"].update({"0" * 16: NEC})}
        for code, change in cases.items():
            with self.subTest(code=code):
                record = self.pending(s)
                change(record)
                s.write_json(s.set_dir / "v1" / "labels.json", record)
                with self.assertRaises(items_mod.ItemError) as caught:
                    self.run_label(s, [])
                self.assertEqual(caught.exception.code, code.strip())
        self.pending(s)  # mutation control: the unchanged record asks its first question
        with self.assertRaisesRegex(AssertionError, "scripted answers"):
            self.run_label(s, [])


FACTORIAL_PLAN = {NEC: {"repo-state": 13}, BEN: {"audit-record": 12}, UNN: {}}


class FactorialTests(unittest.TestCase):
    """SPEC-091 T009 (REQ-011, SC-012): the 2³ cells derived from the 25 base items (product name × form ×
    completeness sentence). Synthetic placeholders only."""

    @classmethod
    def setUpClass(cls):
        cls.corpus = items_mod.load_corpus()

    def factorial_set(self, *, edit=None) -> SetBuilder:
        s = SetBuilder(self, "dev-factorial", FACTORIAL_PLAN, 0)
        for item in s.items:
            item["prompt"] = item["prompt"].rstrip(".") + "?"
        s.write_items()
        value = {"schema": items_mod.FACTORIAL_SCHEMA, "setId": "spec091-test-set", "version": 1,
                 "itemsSha256": hashlib.sha256((s.set_dir / "v1/items.json").read_bytes()).hexdigest(),
                 "items": {i["id"]: {"directive": "Check " + i["prompt"].rstrip("?").lower() + ".",
                                     "completeness": "Nothing else is involved."} for i in s.items}}
        if edit:
            edit(value, s)
        s.write_json(s.set_dir / "v1/factorial.json", value)
        return s

    def cells(self, s):
        return items_mod.factorial_cells(s.set_dir, 1, root=s.root, corpus=self.corpus)

    def assertRefused(self, code, fn, *args, **kwargs):
        with self.assertRaises(items_mod.ItemError) as caught:
            fn(*args, **kwargs)
        self.assertEqual(caught.exception.code, code, str(caught.exception))

    def test_eight_cells_per_item(self):  # SC-012: each of the 8 cells holds the 25 base items
        s = self.factorial_set()
        cases = self.cells(s)["cases"]
        self.assertEqual(len(cases), 200)
        by_cell = {}
        for case in cases:
            by_cell.setdefault(case["cell"], []).append(case)
        self.assertEqual(sorted(by_cell), sorted(items_mod.FACTORIAL_CELLS))
        self.assertTrue(all(len(v) == 25 and len({c["item"] for c in v}) == 25 for v in by_cell.values()))
        items = {i["id"]: i for i in s.items}
        for case in cases:
            name, form, complete = case["factors"]["name"], case["factors"]["form"], case["factors"]["completeness"]
            prompt, item = case["prompt"], items[case["item"]]
            self.assertEqual(items_mod.names_product(prompt), name == "present", prompt)
            self.assertEqual(prompt.endswith("Nothing else is involved."), complete == "present")
            if form == "question" and name == "absent":
                self.assertTrue(prompt.startswith(item["prompt"]))
            if name == "present":
                self.assertTrue(prompt.startswith(items_mod.NAME_PREFIX[form]))
        self.assertEqual(len({c["prompt"] for c in cases}), 200)
        self.assertEqual(len({c["id"] for c in cases}), 200)

    def test_cells_file_is_generated_and_checked(self):
        s = self.factorial_set()
        written = items_mod.write_cells(s.set_dir, 1, root=s.root, corpus=self.corpus)
        path = s.set_dir / "v1/cells.json"
        self.assertEqual(written, hashlib.sha256(path.read_bytes()).hexdigest())
        self.assertEqual(items_mod.check_cells(s.set_dir, 1, root=s.root, corpus=self.corpus), written)
        self.assertEqual(json.loads(path.read_text("utf-8"))["cases"], self.cells(s)["cases"])
        original = path.read_bytes()
        path.write_bytes(original.replace(b"Check ", b"Check  ", 1))
        self.assertRefused("cells-mismatch", items_mod.check_cells, s.set_dir, 1, root=s.root, corpus=self.corpus)
        self.assertRefused("cells-mismatch", items_mod.write_cells, s.set_dir, 1, root=s.root, corpus=self.corpus)
        path.write_bytes(original)
        self.assertEqual(items_mod.check_cells(s.set_dir, 1, root=s.root, corpus=self.corpus), written)

    def test_factorial_refusals(self):
        v3_case = json.loads((items_mod.ROOT / v3_mod.PROMPT_FILES["v3-test"]).read_text("utf-8"))["cases"][0]
        words = v2_mod.normalize_words(v3_case["prompt"])
        v3_window = next(" ".join(words[i:i + 8]) for i in range(len(words) - 8)
                         if not items_mod.names_product(" ".join(words[i:i + 8]))) + "."
        first = lambda s: s.items[0]["id"]  # noqa: E731
        cases = {
            "factorial-mismatch": [lambda v, s: v.update(itemsSha256="0" * 64),
                                   lambda v, s: v["items"].pop(first(s))],
            "product-named": [lambda v, s: v["items"][first(s)].update(directive="Ask agent braid about it.")],
            "schema": [lambda v, s: v["items"][first(s)].update(directive="no capital or stop"),
                       lambda v, s: v["items"][first(s)].update(completeness="Is it?"),
                       lambda v, s: v.update(schema="x")],
            "leak-window": [lambda v, s: v["items"][first(s)].update(completeness=v3_window[0].upper() + v3_window[1:])],
        }
        for code, edits in cases.items():
            for edit in edits:
                with self.subTest(code=code):
                    self.assertRefused(code, self.cells, self.factorial_set(edit=edit))
        s = self.factorial_set()
        s.items[0]["prompt"] = s.items[0]["prompt"].rstrip("?") + "."
        s.write_items()  # a base item that is not a question
        self.assertRefused("factorial-mismatch", self.cells, s)  # its factorial file no longer binds these items
        value = json.loads((s.set_dir / "v1/factorial.json").read_text("utf-8"))
        value["itemsSha256"] = hashlib.sha256((s.set_dir / "v1/items.json").read_bytes()).hexdigest()
        s.write_json(s.set_dir / "v1/factorial.json", value)
        self.assertRefused("schema", self.cells, s)
        other = SetBuilder(self, "noise-pilot", RECALL_PLAN, 0)
        self.assertRefused("factorial-purpose", items_mod.factorial_cells, other.set_dir, 1, root=other.root,
                           corpus=self.corpus)
        self.cells(self.factorial_set())  # control

    def corpus_sentence(self, family: str) -> str:
        """A corpus prompt that names no product, ends with a full stop and does not open with an acronym."""
        for entry in self.corpus.entries:
            text = entry.prompt.strip()
            if entry.family == family and text.endswith(".") and "\n" not in text and text[0].isupper() \
                    and not text[1:2].isupper() and not items_mod.names_product(text):
                return text
        self.fail(f"no suitable {family} prompt")

    def test_cells_are_checked_against_the_corpus_and_each_other(self):
        first = lambda s: s.items[0]["id"]  # noqa: E731
        v4 = self.corpus_sentence("v4")
        self.assertRefused("v4-prompt", self.cells,
                           self.factorial_set(edit=lambda v, s: v["items"][first(s)].update(directive=v4)))
        # a name-present cell can equal a v3 prompt ("Use Agent Braid to ..."), or reorder its words
        v3 = next(e.prompt.strip() for e in self.corpus.entries if e.family == "v3"
                  and e.prompt.startswith(items_mod.NAME_PREFIX["directive"]) and e.prompt.count(". ") >= 1)
        rest = v3[len(items_mod.NAME_PREFIX["directive"]):]
        exact = rest[0].upper() + rest[1:]
        self.assertRefused("leak-normalized-text", self.cells,
                           self.factorial_set(edit=lambda v, s: v["items"][first(s)].update(directive=exact)))
        head, tail = rest.split(". ", 1)
        reordered = tail[:-1] + ". " + head[0].upper() + head[1:] + "."  # the same words: the same fingerprint
        reordered = reordered[0].upper() + reordered[1:]
        self.assertRefused("leak-fingerprint", self.cells,
                           self.factorial_set(edit=lambda v, s: v["items"][first(s)].update(directive=reordered)))
        echo = lambda v, s: v["items"][first(s)].update(directive=s.items[0]["prompt"][:-1] + ".")  # noqa: E731
        self.assertRefused("duplicate", self.cells, self.factorial_set(edit=echo))  # a form that only repeats
        acronym = lambda v, s: v["items"][first(s)].update(directive="README edits only.")  # noqa: E731
        self.assertRefused("schema", self.cells, self.factorial_set(edit=acronym))
        self.assertRefused("schema", self.cells, self.factorial_set(edit=lambda v, s: v.update(note="x")))
        cases = self.cells(self.factorial_set())["cases"]
        classes = {i["id"]: i["class"] for i in self.factorial_set().items}
        self.assertTrue(all(c["class"] == classes[c["item"]] for c in cases))
        directive = next(c for c in cases if c["cell"] == "name-present/directive/completeness-absent")
        self.assertTrue(directive["prompt"].startswith("Use Agent Braid to check placeholder"))

    def test_freeze_binds_and_checks_the_cells(self):  # the cells' leakage is a freeze condition, not a test only
        s = self.factorial_set()
        items_mod.write_cells(s.set_dir, 1, root=s.root, corpus=self.corpus)
        s.write_labels()
        record = s.freeze(self.corpus)
        self.assertEqual(set(record["files"]), {"plan.json", "v1/items.json", "v1/labels.json", "v1/factorial.json",
                                                "v1/cells.json"})
        digest = items_mod.verify(s.set_dir, 1)
        for name in ("v1/factorial.json", "v1/cells.json"):
            path = s.set_dir / name
            original = path.read_bytes()
            path.write_bytes(original + b" ")
            self.assertRefused("label-hash-mismatch", items_mod.verify, s.set_dir, 1)
            path.write_bytes(original)
        self.assertEqual(items_mod.verify(s.set_dir, 1), digest)
        # a relabel carries the forms and the cells into the new version, bound to its items file
        version = items_mod.relabel(s.set_dir, {s.items[0]["id"]: BEN if s.intended()[s.items[0]["id"]] == NEC
                                                else NEC}, "owner correction")
        self.assertEqual(json.loads((s.set_dir / "v2/cells.json").read_text("utf-8"))["version"], version)
        self.assertEqual(items_mod.check_cells(s.set_dir, 2, root=s.root, corpus=self.corpus),
                         hashlib.sha256((s.set_dir / "v2/cells.json").read_bytes()).hexdigest())
        # a set whose cells leak is refused at the freeze, although its base items pass
        v3_case = json.loads((items_mod.ROOT / v3_mod.PROMPT_FILES["v3-test"]).read_text("utf-8"))["cases"][0]
        words = v2_mod.normalize_words(v3_case["prompt"])
        window = next(" ".join(words[i:i + 8]) for i in range(len(words) - 8)
                      if not items_mod.names_product(" ".join(words[i:i + 8]))) + "."
        leaky = self.factorial_set(edit=lambda v, b: v["items"][b.items[0]["id"]].update(
            completeness=window[0].upper() + window[1:]))
        leaky.write_labels()
        self.assertRefused("leak-window", leaky.freeze, self.corpus)
        self.assertFalse((leaky.set_dir / "label-attempts.json").exists())  # refused before any κ

    def test_factorial_file_counts_as_an_item_file_for_the_plan_order(self):  # REQ-028
        s = self.factorial_set()
        git(s.root, "add", str(s.set_dir / "v1/factorial.json"))
        git(s.root, "commit", "-q", "-m", "forms only, no items.json")
        s.plan_commit = git(s.root, "rev-parse", "HEAD")  # its history holds prompt text: factorial.json
        s.write_items()
        self.assertRefused("counts-after-authoring", s.check, self.corpus)


class RubricTests(unittest.TestCase):
    def test_rubric_states_the_instrument(self):
        text = items_mod.RUBRIC.read_text("utf-8")
        for needle in (NEC, BEN, UNN, "near-miss", "Cohen", "0.6", "OD-B1", "OD-2", "OD-21", "OD-8", "OD-1",
                       "REQ-040", "sha256", items_mod.LABELS_SCHEMA, items_mod.FREEZE_SCHEMA):
            self.assertIn(needle, text)

    def test_purposes_follow_the_t001_decisions(self):
        self.assertEqual(items_mod.PURPOSES, {
            "noise-pilot": ("OD-23", 20, 0), "dev-factorial": ("OD-6", 25, 0), "twin": ("OD-22", 20, 0),
            "lever-screening": ("OD-24", 60, 60), "factorial-2x2": ("OD-7, OD-8", 156, 60),
            "heldout": ("OD-25", 150, 60), "audit": ("OD-25", 64, 26)})
        self.assertEqual(items_mod.KAPPA_MIN, Fraction(3, 5))
        self.assertEqual(items_mod.OD1_OPTION, "c")

    def test_label_pairs(self):
        self.assertEqual(list(itertools.combinations(sorted(items_mod.LABELS), 2)),
                         [(BEN, NEC), (BEN, UNN), (NEC, UNN)])


if __name__ == "__main__":
    unittest.main()
