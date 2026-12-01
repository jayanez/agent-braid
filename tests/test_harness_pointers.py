# SPDX-License-Identifier: AGPL-3.0-only
"""SPEC-085 pointer journal controls; offline doubles only, no host, model or real label."""
from hashlib import sha256
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest import mock

from agent_braid import harness_pointers as hp
from agent_braid.harness_evaluation import Registration
from agent_braid.system_one import canonical, digest

from agent_braid.harness_promotion import ProfileRegistry
from tests.test_harness_evaluation import Cohort, edited
from tests.test_harness_promotion import decide as pdecide

OWNER = {"kind": "human", "id": "founder"}
SCOPE = "task-001"


def h(name: str) -> str:
    return sha256(name.encode()).hexdigest()


def ev(path: str) -> dict:
    return {"path": path, "sha256": h(path)}


BASE = Cohort(4).register()


def registration(name: str):
    """A registration whose arm-C candidate is ``h(name)``, bytes recomputed."""
    arms = BASE.to_dict()["arms"]
    arms["C"] = {**arms["C"], "candidateSha256": h(name)}
    return edited(BASE, Registration, arms=arms)


def move(journal, name, *, label="experimental", at=10, **over):
    args = dict(registration=registration(name), actor=OWNER, reason="try it",
                evidence=[{"path": "specs/x/evidence.json", "sha256": h("ev")}], at=at)
    args.update(over)
    return journal.move(label, h(name), **args)


class Refusal(unittest.TestCase):
    def refused(self, reason, fn, /, *args, **kwargs):
        with self.assertRaises(hp.PointerError) as ctx:
            fn(*args, **kwargs)
        self.assertEqual(ctx.exception.reason, reason)


class MoveTests(Refusal):
    def test_owner_move_appends_one_chained_record(self):
        empty = hp.PointerJournal.empty(SCOPE)
        one = move(empty, "a")
        two = move(one, "b", at=11)
        self.assertEqual(two.labels, {"experimental": h("b"), "candidate": None, "adopted": None})
        r0, r1 = two.records
        self.assertIsNone(r0["previousSha256"])
        self.assertEqual(r1["previousSha256"], digest(r0))
        self.assertEqual((r1["seq"], r1["fromSha256"], r1["kind"]), (1, h("a"), "move"))
        self.assertEqual(r1["registrationSha256"], registration("b").sha256)
        self.assertIs(r1["executionAuthorization"], False)
        self.assertIs(two.executionAuthorization, False)
        self.assertEqual(two.tip, digest(r1))
        self.assertEqual(two.held("experimental"), {h("a"), h("b")})
        self.assertEqual(empty.records, ())  # immutable

    def test_label_hash_and_registration_refusals(self):  # SC-002
        j = hp.PointerJournal.empty(SCOPE)
        self.refused("unknown-label", j.move, "production", h("a"), registration=registration("a"),
                     actor=OWNER, reason="r", at=1)
        self.refused("invalid-hash", j.move, "experimental", "ABC", registration=registration("a"),
                     actor=OWNER, reason="r", at=1)
        self.refused("unregistered-candidate", move, j, "a", registration=registration("other"))
        self.refused("unregistered-candidate", move, j, "a", registration=object())
        forged = registration("a")
        object.__setattr__(forged, "canonical_bytes", forged.canonical_bytes + b" ")
        self.refused("unregistered-candidate", move, j, "a", registration=forged)
        self.assertEqual(j.records, ())

    def test_only_human_owner_moves(self):  # SC-003
        j = hp.PointerJournal.empty(SCOPE)
        self.refused("actor-not-owner", move, j, "a", actor={"kind": "agent", "id": "bot"})
        self.refused("automatic-promotion-disabled", move, j, "a",
                     actor={"kind": "automatic-policy", "id": "policy"})
        self.refused("actor-not-owner", move, j, "a", actor=None)
        self.refused("actor-not-owner", move, j, "a", actor={"kind": "human"})
        self.refused("actor-not-owner", move, j, "a", actor={"kind": "human", "id": "x y"})

    def test_reason_evidence_tick_and_change_bounds(self):
        j = move(hp.PointerJournal.empty(SCOPE), "a")
        for bad in ("", "x" * 513, "line\nbreak", "\ud800", 5):
            self.refused("invalid-reason", move, j, "b", reason=bad, at=11)
        move(j, "b", reason="x" * 512, at=11)
        for bad in ([ev(f"e/{i:02}") for i in range(17)], [ev("b"), ev("a")], [ev("a"), ev("a")],
                    [ev("/abs")], [ev("a/../b")], [ev("a//b")], [ev("a\\b")], [{"path": "a"}],
                    [{"path": "a", "sha256": "x"}], None, 5, {}, [{"path": "a\udfff", "sha256": h("a")}], "nope"):
            self.refused("invalid-evidence", move, j, "b", evidence=bad, at=11)
        move(j, "b", evidence=[ev(f"e/{i:02}") for i in range(16)], at=11)
        self.refused("invalid-record", move, j, "b", at=-1)
        self.refused("time-regression", move, j, "b", at=9)
        self.refused("no-change", move, j, "a", at=11)

    def test_gated_labels_wait_for_t005(self):
        j = hp.PointerJournal.empty(SCOPE)
        for label in ("candidate", "adopted"):
            self.refused("invalid-gate", move, j, "a", label=label)
            self.refused("invalid-hash", j.move, label, "ABC", registration=registration("a"),
                         actor=OWNER, reason="r", at=1)
            self.refused("actor-not-owner", move, j, "a", label=label, actor=None)
            self.refused("automatic-promotion-disabled", move, j, "a", label=label,
                         actor={"kind": "automatic-policy", "id": "policy"})

    def test_journal_full(self):
        j = hp.PointerJournal.empty(SCOPE)
        for i in range(hp.MAX_RECORDS):
            j = move(j, f"c{i % 2}", at=i)
        self.refused("journal-full", move, j, "z", at=hp.MAX_RECORDS)

    def test_size_cap_refuses_a_journal_load_would_refuse(self):
        big = [ev(f"{i:02}/" + "p" * 250) for i in range(16)]
        j = hp.PointerJournal.empty(SCOPE)
        with self.assertRaises(hp.PointerError) as ctx:
            for i in range(hp.MAX_RECORDS):
                j = move(j, f"c{i % 2}", at=i, reason="r" * 512, evidence=big)
        self.assertEqual(ctx.exception.reason, "journal-full")
        self.assertLessEqual(len(j.to_bytes()), hp.MAX_BYTES)
        self.assertEqual(hp.PointerJournal.from_bytes(j.to_bytes()).to_bytes(), j.to_bytes())


class ReplayTests(Refusal):
    def setUp(self):
        j = hp.PointerJournal.empty(SCOPE)
        for i, name in enumerate("abc"):
            j = move(j, name, at=10 + i)
        self.journal = j
        self.records = json.loads(j.to_bytes())["records"]

    def load(self, records, scope=SCOPE):
        return hp.PointerJournal(scope, records)

    def test_round_trip_is_canonical(self):
        raw = self.journal.to_bytes()
        self.assertEqual(hp.PointerJournal.from_bytes(raw).to_bytes(), raw)
        self.refused("non-canonical", hp.PointerJournal.from_bytes, raw + b"\n")
        self.refused("invalid-json", hp.PointerJournal.from_bytes, b"{")
        self.refused("invalid-journal", hp.PointerJournal.from_bytes,
                     canonical({"format": "other", "scope": SCOPE, "records": []}))
        self.refused("invalid-journal", hp.PointerJournal.from_bytes,
                     canonical({"format": hp.POINTER_FORMAT, "scope": "bad scope", "records": []}))

    def test_edit_delete_reorder_refuse_broken_chain(self):  # SC-004
        edit = [dict(r) for r in self.records]
        edit[0]["reason"] = "rewritten"
        self.refused("broken-chain", self.load, edit)
        self.refused("broken-chain", self.load, self.records[1:])
        self.refused("broken-chain", self.load, [self.records[0], self.records[2]])
        self.refused("broken-chain", self.load, [self.records[1], self.records[0], self.records[2]])
        relabel = [dict(r) for r in self.records]
        relabel[2] = {**relabel[2], "fromSha256": h("a")}
        self.refused("broken-chain", self.load, relabel)

    def test_record_shape_gate_and_time(self):
        bad = dict(self.records[0], extra=1)
        self.refused("invalid-record", self.load, [bad])
        for key, value in (("executionAuthorization", True), ("label", "prod"), ("toSha256", "x"),
                           ("actor", {"kind": "agent", "id": "bot"}), ("reason", ""), ("seq", True)):
            self.refused("invalid-record", self.load, [dict(self.records[0], **{key: value})])
        self.refused("invalid-gate", self.load, [dict(self.records[0], gate={})])
        self.refused("invalid-gate", self.load, [dict(self.records[0], label="adopted")])
        late = [dict(r) for r in self.records[:2]]
        late[0]["at"] = 50
        late[1]["previousSha256"] = digest(late[0])
        self.refused("time-regression", self.load, late)

    def test_rollback_record_needs_a_prior_target(self):
        r = self.records
        back = {**r[2], "seq": 3, "previousSha256": digest(r[2]), "kind": "rollback",
                "fromSha256": h("c"), "toSha256": h("a"), "at": 20}
        self.assertEqual(self.load(r + [back]).labels["experimental"], h("a"))
        self.refused("broken-chain", self.load, r + [dict(back, toSha256=h("never"))])
        self.refused("invalid-journal", self.load, [r[0]] * (hp.MAX_RECORDS + 1))
        adopted = dict(back, label="adopted", fromSha256=None)
        self.refused("broken-chain", self.load, r + [adopted])

    def test_replay_boundaries_and_code_order(self):
        r0 = self.records[0]
        for key, value in (("at", hp.MAX_TICK), ("at", True), ("evidence", None),
                           ("actor", {"kind": "automatic-policy", "id": "p"})):
            self.refused("invalid-record", self.load, [dict(r0, **{key: value})])
        self.refused("invalid-record", self.load, ["x"])
        self.refused("invalid-journal", self.load, {"0": r0})
        self.refused("broken-chain", self.load, [dict(r0, previousSha256=h("x"))])
        self.refused("broken-chain", self.load, [dict(r0, fromSha256=h("x"))])
        self.refused("invalid-record", self.load, [dict(r0, seq=5, extra=1)])  # shape first
        self.refused("invalid-gate", self.load, [dict(r0, seq=5, gate={})])  # gate before chain
        nested: list = []
        for _ in range(5000):
            nested = [nested]
        self.refused("invalid-journal", self.load, nested)
        self.refused("invalid-journal", hp.PointerJournal.from_bytes,
                     canonical({"format": hp.POINTER_FORMAT, "scope": SCOPE, "records": [], "x": 1}))
        self.assertIsNone(hp.PointerJournal.empty(SCOPE).tip)
        self.refused("unknown-label", self.journal.held, "prod")


class RollbackTests(Refusal):  # SC-007
    def setUp(self):
        self.decision = pdecide(evidence=[h("safety-review")])
        self.registry = ProfileRegistry.empty(SCOPE).record(self.decision, 10)
        j = move(hp.PointerJournal.empty(SCOPE), "a",
                 evidence=[{"path": "t013/decision.json", "sha256": self.decision.sha256}])
        j = move(j, "b", at=11, evidence=[ev("plain")])
        self.journal = move(j, "c", at=12)

    def back(self, name, *, registry=None, at=20, **over):
        args = dict(registration=registration(name), registry=registry or self.registry,
                    actor=OWNER, reason="undo", at=at)
        args.update(over)
        return self.journal.rollback("experimental", h(name), **args)

    def test_valid_prior_target_is_recorded_as_rollback(self):
        before, stored = self.journal.records, self.registry.to_bytes()
        j = self.back("a")
        self.assertEqual(j.labels["experimental"], h("a"))
        self.assertEqual((j.records[-1]["kind"], j.records[-1]["fromSha256"]), ("rollback", h("c")))
        self.assertEqual(j.records[:3], before)  # history kept
        self.assertEqual(hp.PointerJournal.from_bytes(j.to_bytes()).labels, j.labels)
        self.assertEqual(self.registry.to_bytes(), stored)

    def test_revoked_evidence_refused_directly_and_through_a_decision(self):
        direct = self.registry.revoke_evidence(h("plain"), at=15, reason="bad")
        self.refused("revoked-evidence", self.back, "b", registry=direct)
        self.back("a", registry=direct)
        through = self.registry.revoke_evidence(h("safety-review"), at=15, reason="bad")
        self.refused("revoked-evidence", self.back, "a", registry=through)
        self.back("b", registry=through)
        own = self.registry.revoke_evidence(h("mine"), at=15, reason="bad")
        self.refused("revoked-evidence", self.back, "b", registry=own, evidence=[ev("mine")])
        reg = self.registry.revoke_evidence(registration("b").sha256, at=15, reason="bad")
        self.refused("revoked-evidence", self.back, "b", registry=reg)

    def test_every_expanded_decision_field_counts(self):
        d = self.decision.to_dict()
        for field in ("registrationSha256", "evaluationSha256", "costReportSha256"):
            with self.subTest(field=field):
                reg = self.registry.revoke_evidence(d[field], at=15, reason="bad")
                stored = reg.to_bytes()
                self.refused("revoked-evidence", self.back, "a", registry=reg)
                self.assertEqual(reg.to_bytes(), stored)

    def test_any_earlier_record_to_the_target_counts(self):
        # a@E1 (registration R1), b, a@E2 (R2 via rollback), c; then roll back to a.
        j = self.journal.rollback("experimental", h("a"), registration=registration("a"),
                                  registry=self.registry, actor=OWNER, reason="r", at=13,
                                  evidence=[ev("from-rollback")])
        j = move(j, "c", at=14)
        for revoked in (h("from-rollback"), self.decision.sha256):
            with self.subTest(revoked=revoked):
                reg = self.registry.revoke_evidence(revoked, at=15, reason="bad")
                self.refused("revoked-evidence", j.rollback, "experimental", h("a"),
                             registration=registration("a"), registry=reg, actor=OWNER,
                             reason="r", at=20)
        r1 = BASE.sha256  # never used by a pointer record: an unrelated revocation passes
        self.journal.rollback("experimental", h("a"), registration=registration("a"),
                              registry=self.registry.revoke_evidence(r1, at=15, reason="x"),
                              actor=OWNER, reason="r", at=20)

    def test_rollback_refusals(self):
        self.refused("not-a-prior-target", self.back, "never")
        self.refused("no-change", self.back, "c")
        self.refused("scope-mismatch", self.back, "a", registry=ProfileRegistry.empty("other"))
        self.refused("scope-mismatch", self.back, "a", registry=object())
        self.refused("actor-not-owner", self.back, "a", actor={"kind": "agent", "id": "bot"})
        self.refused("time-regression", self.back, "a", at=1)
        self.refused("not-a-prior-target", self.journal.rollback, "candidate", h("a"),
                     registration=registration("a"), registry=self.registry, actor=OWNER,
                     reason="r", at=20)


class SaveTests(Refusal):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.path = Path(self.dir.name) / "pointers.json"
        self.one = move(hp.PointerJournal.empty(SCOPE), "a")

    def tearDown(self):
        self.dir.cleanup()

    def test_save_extends_and_refuses_lost_updates(self):
        hp.save(self.path, self.one)
        two = move(self.one, "b", at=11)
        hp.save(self.path, two)
        self.assertEqual(hp.load(self.path).to_bytes(), two.to_bytes())
        self.refused("concurrent-update", hp.save, self.path, self.one)  # truncation
        rival = move(self.one, "c", at=11)
        self.refused("concurrent-update", hp.save, self.path, rival)  # race from same base
        self.refused("concurrent-update", hp.save, self.path, hp.PointerJournal.empty("other"))
        self.assertEqual(hp.load(self.path).to_bytes(), two.to_bytes())
        self.assertEqual(sorted(os.listdir(self.dir.name)), ["pointers.json", "pointers.json.lock"])

    def test_load_refuses_unavailable_files(self):
        self.refused("journal-unavailable", hp.load, self.path)
        os.mkdir(self.path)
        self.refused("journal-unavailable", hp.load, self.path)
        link = Path(self.dir.name) / "link.json"
        target = Path(self.dir.name) / "real.json"
        hp.save(target, self.one)
        link.symlink_to(target)
        self.refused("journal-unavailable", hp.load, link)
        self.refused("invalid-journal", hp.save, target, object())
        fifo = Path(self.dir.name) / "fifo.json"
        os.mkfifo(fifo)
        self.refused("journal-unavailable", hp.load, fifo)

    def test_save_refuses_corrupt_store_linked_lock_and_lock_failure(self):
        self.path.write_bytes(b"{")
        self.refused("invalid-json", hp.save, self.path, self.one)
        self.assertEqual(self.path.read_bytes(), b"{")
        other = Path(self.dir.name) / "other.json"
        Path(str(other) + ".lock").symlink_to(Path(self.dir.name) / "elsewhere")
        self.refused("journal-unavailable", hp.save, other, self.one)
        with mock.patch.object(hp.fcntl, "flock", side_effect=OSError):
            self.refused("journal-unavailable", hp.save, Path(self.dir.name) / "x.json", self.one)
        hp.save(self.path.with_name("ok.json"), self.one)
        with mock.patch.object(hp.os, "replace", side_effect=OSError):
            self.refused("journal-unavailable", hp.save, self.path.with_name("ok.json"),
                         move(self.one, "b", at=11))
        self.assertEqual(hp.load(self.path.with_name("ok.json")).to_bytes(), self.one.to_bytes())
        self.assertFalse([n for n in os.listdir(self.dir.name) if ".tmp-" in n])


class BoundaryTests(unittest.TestCase):
    def test_module_does_not_touch_t013_or_promote(self):  # REQ-010, REQ-012
        source = Path(hp.__file__).read_text()
        for writer in (".record(", ".begin(", ".commit(", ".abort(", ".revoke_evidence(",
                       "harness_promotion import save", "promotion.save("):
            self.assertNotIn(writer, source)
        self.assertNotIn("AUTOMATIC_PROMOTION = True", source)
        callers = [p for p in Path(hp.__file__).parent.rglob("*.py")
                   if p.name != "harness_pointers.py" and "harness_pointers" in p.read_text()]
        self.assertEqual(callers, [])


if __name__ == "__main__":
    unittest.main()
