# SPDX-License-Identifier: AGPL-3.0-only
"""SPEC-085 pointer journal controls; offline doubles only, no host, model or real label."""
from hashlib import sha256
import json
import os
import sys
import types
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

    def test_gated_labels_need_their_gate(self):
        j = hp.PointerJournal.empty(SCOPE)
        for label in ("candidate", "adopted"):
            self.refused("not-at-candidate" if label == "adopted" else "verdict-missing",
                         move, j, "a", label=label)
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


def sealed(base=None, **over):
    reg = dict(base) if base else {"format": hp.REGRESSION_REGISTRATION, "class": "regression", "registrationId": "r1",
           "baselineSha256": BASE.to_dict()["arms"]["A"]["candidateSha256"],
           "candidateSha256": h("a"), "corpusManifestSha256": h("corpus-v1")}
    reg.update(over)
    reg.pop("sealSha256", None)
    return {**reg, "sealSha256": digest(reg)}


def verdict(reg=None, *, result="noninferior", eligible=True, hard=1, typed=None, ack=True,
            report_over=None, ack_over=None):
    reg = reg or sealed()
    summary = {"hardInitialCount": 2, "hardStandingAfterConfirmation": hard,
               "tasks": [{"taskRef": "c" * 64}]}
    report = {"format": hp.REGRESSION_REPORT, "class": "regression",
              "registrationSha256": reg["sealSha256"], "result": result,
              "promotionEligible": eligible, "regressionSummary": summary,
              "summarySha256": digest(summary), "executionAuthorization": False}
    report.update(report_over or {})
    acknowledgement = {"format": hp.REGRESSION_ACK, "registrationSha256": reg["sealSha256"],
                       "verdictSha256": digest(report), "summarySha256": report["summarySha256"],
                       "hardStandingAfterConfirmation": hard if typed is None else typed,
                       "acknowledgedAt": "2026-12-01T00:00:00Z", "owner": "founder",
                       "executionAuthorization": False}
    acknowledgement.update(ack_over or {})
    return {"registration": reg, "report": report, "acknowledgement": acknowledgement if ack else None}


class GateTests(Refusal):  # SC-005, SC-006
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.corpus = Path(self.dir.name) / "manifest.json"
        self.corpus.write_bytes(b"corpus-v1")
        self.reg = sealed(corpusManifestSha256=sha256(b"corpus-v1").hexdigest())
        self.decision = pdecide(evidence=[h("safety-review")])
        self.target = self.decision.to_dict()["profile"]["candidateSha256"]
        self.registry = ProfileRegistry.empty(SCOPE).record(self.decision, 10)
        self.reg = sealed(self.reg, candidateSha256=self.target)

    def tearDown(self):
        self.dir.cleanup()

    def regn(self):
        arms = BASE.to_dict()["arms"]
        arms["C"] = {**arms["C"], "candidateSha256": self.target}
        return edited(BASE, Registration, arms=arms)

    def cand(self, journal=None, **over):
        args = dict(registration=self.regn(), actor=OWNER, reason="promote", at=10,
                    verdict=verdict(self.reg), corpus_manifest=self.corpus)
        args.update(over)
        return (journal or hp.PointerJournal.empty(SCOPE)).move("candidate", self.target, **args)

    def adopt(self, journal=None, **over):
        args = dict(registration=self.regn(), actor=OWNER, reason="adopt", at=11,
                    verdict=verdict(self.reg), corpus_manifest=self.corpus,
                    registry=self.registry, decision_sha256=self.decision.sha256,
                    required_strata=["synthetic"])
        args.update(over)
        return (journal or self.cand()).move("adopted", self.target, **args)

    def test_fresh_noninferior_verdict_moves_candidate(self):
        j = self.cand()
        gate = j.records[-1]["gate"]
        v = verdict(self.reg)
        self.assertEqual(gate, {"verdictSha256": digest(v["report"]),
                                "summarySha256": v["report"]["summarySha256"],
                                "baselineSha256": self.reg["baselineSha256"],
                                "corpusSha256": self.reg["corpusManifestSha256"],
                                "hardRegressions": 1})
        self.assertEqual(hp.PointerJournal.from_bytes(j.to_bytes()).labels["candidate"], self.target)

    def test_candidate_gate_refusals(self):
        r = self.reg
        cases = [
            ("verdict-missing", dict(verdict=None)),
            ("verdict-not-noninferior", dict(verdict=verdict(r, result="inconclusive", eligible=False))),
            ("verdict-not-noninferior", dict(verdict=verdict(r, result="inferior", eligible=False))),
            ("verdict-not-noninferior", dict(verdict=verdict(r, eligible=False))),
            ("no-regression-verdict", dict(verdict=verdict(r, report_over={"class": "capability"}))),
            ("verdict-stale", dict(verdict=verdict(sealed(r, baselineSha256=h("old-adopted"))))),
            ("verdict-stale", dict(verdict=verdict(sealed(r, candidateSha256=h("other"))))),
            ("corpus-stale", dict(verdict=verdict(sealed(r, corpusManifestSha256=h("corpus-v0"))))),
            ("corpus-unavailable", dict(corpus_manifest=None)),
            ("corpus-unavailable", dict(corpus_manifest=Path(self.dir.name) / "missing")),
            ("acknowledgement-missing", dict(verdict=verdict(r, ack=False))),
            ("stale-acknowledgement", dict(verdict=verdict(r, ack_over={"summarySha256": h("old")}))),
            ("stale-acknowledgement", dict(verdict=verdict(r, ack_over={"verdictSha256": h("old")}))),
            ("count-mismatch", dict(verdict=verdict(r, typed=0))),
            ("count-mismatch", dict(verdict=verdict(r, typed="1"))),
            ("invalid-verdict", dict(verdict=verdict(r, report_over={"summarySha256": h("x")}))),
            ("invalid-verdict", dict(verdict=verdict(dict(r, candidateSha256=h("edited"))))),
            ("invalid-verdict", dict(verdict={"report": {}})),
        ]
        for reason, over in cases:
            with self.subTest(reason=reason, over=str(over)[:60]):
                self.refused(reason, self.cand, **over)
        # a summary substituted after acknowledgement
        v = verdict(r)
        v["report"]["regressionSummary"]["hardStandingAfterConfirmation"] = 0
        v["report"]["summarySha256"] = digest(v["report"]["regressionSummary"])
        self.refused("stale-acknowledgement", self.cand, verdict=v)

    def test_withdrawn_or_pending_decision_and_malformed_inputs(self):
        ident = __import__("tests.test_harness_promotion", fromlist=["IDENTITY"]).IDENTITY
        live = self.registry.begin(self.decision, current=ident, at=11).commit(current=ident, at=12)
        self.refused("decision-not-approved", self.adopt,
                     registry=live.rollback(at=13, reason="undo"))
        pending = pdecide(decision="pending", at=11)
        self.refused("decision-not-approved", self.adopt,
                     registry=self.registry.record(pending, 11), decision_sha256=pending.sha256)
        for strata in ("synthetic", {"synthetic"}, [{"a": 1}], None):
            self.refused("invalid-gate", self.adopt, required_strata=strata)
        self.refused("decision-missing", self.adopt, decision_sha256=[1])
        r = self.reg
        for over in ({"owner": None}, {"acknowledgedAt": []}, {"format": "x"},
                     {"executionAuthorization": True}, {"extra": 1}):
            self.refused("acknowledgement-missing", self.cand, verdict=verdict(r, ack_over=over))
        self.refused("stale-acknowledgement", self.cand,
                     verdict=verdict(r, ack_over={"registrationSha256": h("x")}))
        for typed in (True, -1, hp.MAX_TICK):
            self.refused("count-mismatch", self.cand, verdict=verdict(r, typed=typed))
        nan = verdict(r)
        nan["report"]["x"] = float("nan")
        for bad in ({"registration": [], "report": 1, "acknowledgement": "s"}, nan):
            self.refused("invalid-verdict", self.cand, verdict=bad)
        # Order: shape before staleness, table codes before gate codes.
        self.refused("invalid-verdict", self.cand, corpus_manifest=None,
                     verdict=verdict(sealed(r, baselineSha256=h("old")),
                                     report_over={"regressionSummary": "x"}))
        self.refused("time-regression", self.cand, move(hp.PointerJournal.empty(SCOPE), "z", at=50),
                     verdict=None)
        for path in (Path(self.dir.name), None):
            self.refused("corpus-unavailable", self.cand, corpus_manifest=path)
        fifo = Path(self.dir.name) / "fifo"
        os.mkfifo(fifo)
        self.refused("corpus-unavailable", self.cand, corpus_manifest=str(fifo))
        self.assertEqual(self.cand(corpus_manifest=str(self.corpus)).labels["candidate"], self.target)
        for revoked in (digest(r), digest(verdict(r)["report"])):
            self.refused("revoked-evidence", self.adopt,
                         registry=self.registry.revoke_evidence(revoked, at=15, reason="bad"))

    def test_report_must_name_the_registration_seal(self):
        # Owner decision 2026-12-01: only the seal hash binds a report to its registration.
        whole = digest(self.reg)
        self.assertNotEqual(whole, self.reg["sealSha256"])
        v = verdict(self.reg, report_over={"registrationSha256": whole})
        v["acknowledgement"]["verdictSha256"] = digest(v["report"])
        v["acknowledgement"]["registrationSha256"] = whole
        self.refused("registration-not-seal", self.cand, verdict=v)
        v["report"]["registrationSha256"] = h("other")
        v["acknowledgement"]["verdictSha256"] = digest(v["report"])
        self.refused("invalid-verdict", self.cand, verdict=v)

    def test_baseline_follows_adopted_and_rollback_skips_the_gate(self):
        j = self.adopt()
        self.assertEqual(j.labels["adopted"], self.target)
        nxt = lambda reg: j.move("candidate", h("next"), registration=registration("next"), actor=OWNER,
                   reason="next", at=15, verdict=verdict(reg), corpus_manifest=self.corpus)
        old_base = sealed(self.reg, candidateSha256=h("next"))  # still bound to arm A
        self.refused("verdict-stale", nxt, old_base)
        fresh = sealed(old_base, baselineSha256=self.target)
        self.assertEqual(nxt(fresh).labels["candidate"], h("next"))
        # Rollback needs no fresh verdict after the baseline change or a corpus refresh (OD-4).
        j2 = move(move(j, "x", at=12), "y", at=13)
        self.corpus.write_bytes(b"corpus-v2")
        self.refused("corpus-stale", nxt, fresh)
        back = j2.rollback("experimental", h("x"), registration=registration("x"),
                           registry=self.registry, actor=OWNER, reason="r", at=14)
        self.assertEqual(back.labels["experimental"], h("x"))

    def test_adopted_gate(self):
        self.assertEqual(self.adopt().records[-1]["gate"]["decisionSha256"], self.decision.sha256)
        rejected = pdecide(decision="rejected", at=11)
        other = pdecide(at=12, scope="task-002")
        reg = self.registry.record(rejected, 11).record(other, 12)
        cases = [
            ("not-at-candidate", dict(journal=hp.PointerJournal.empty(SCOPE))),
            ("scope-mismatch", dict(registry=ProfileRegistry.empty("other"))),
            ("decision-missing", dict(decision_sha256=h("nope"))),
            ("decision-not-approved", dict(registry=reg, decision_sha256=rejected.sha256)),
            ("decision-mismatch", dict(registry=reg, decision_sha256=other.sha256)),
            ("stratum-not-covered", dict(required_strata=["native"])),
            ("invalid-gate", dict(required_strata=[])),
            ("invalid-gate", dict(required_strata=["b", "a"])),
            ("revoked-evidence", dict(registry=self.registry.revoke_evidence(
                h("safety-review"), at=15, reason="bad"))),
            ("verdict-stale", dict(verdict=verdict(sealed(self.reg, baselineSha256=h("old"))))),
            ("revoked-evidence", dict(registry=self.registry.revoke_evidence(
                self.reg["sealSha256"], at=15, reason="bad"))),
            ("corpus-stale", dict(verdict=verdict(sealed(self.reg, corpusManifestSha256=h("v0"))))),
        ]
        for reason, over in cases:
            with self.subTest(reason=reason):
                self.refused(reason, self.adopt, **over)

    def test_replay_checks_gate_shape(self):
        records = json.loads(self.adopt().to_bytes())["records"]
        load = lambda rs: hp.PointerJournal(SCOPE, rs)
        self.assertEqual(load(records).labels["adopted"], self.target)
        bad = json.loads(json.dumps(records))
        bad[1]["gate"].pop("requiredStrata")
        self.refused("invalid-gate", load, bad)
        for i, key, value in ((0, "gate", None), (0, "extra", 1), (0, "hardRegressions", True),
                              (0, "hardRegressions", -1), (0, "verdictSha256", "x"),
                              (0, "requiredStrata", ["a"]), (1, "requiredStrata", ["b", "a"])):
            bad = json.loads(json.dumps(records))
            if key == "gate":
                bad[i]["gate"] = value
            else:
                bad[i]["gate"][key] = value
            self.refused("invalid-gate", load, bad)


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
        callers = sorted(p.name for p in Path(hp.__file__).parent.rglob("*.py")
                         if p.name != "harness_pointers.py" and "harness_pointers" in p.read_text())
        self.assertEqual(callers, ["harness_cli.py"])  # the read-only view (T008)
        view = (Path(hp.__file__).parent / "harness_cli.py").read_text()
        for writer in (".move(", ".rollback(", "save(", ".empty("):
            self.assertNotIn(writer, view)



# --- T007 negative controls (SC-003, SC-009, SC-010) ---------------------------------

REPO = Path(__file__).resolve().parents[1]


def _holds(check, mod) -> bool:
    """True when the guard holds; its own refusal with another code counts as broken.

    Any other exception propagates, so a mutant that fails to build or run for an
    unrelated reason fails the test instead of counting as detected.
    """
    try:
        return bool(check(mod))
    except mod.PointerError:
        return False


def actor_guard(mod) -> bool:
    """An agent actor is refused."""
    try:
        mod.PointerJournal.empty(SCOPE).move("experimental", h("a"), registration=registration("a"),
                                             actor={"kind": "agent", "id": "bot"}, reason="r", at=1)
    except mod.PointerError as exc:
        return exc.reason == "actor-not-owner"
    return False


def automatic_guard(mod) -> bool:
    """An automatic-policy actor is refused."""
    try:
        mod.PointerJournal.empty(SCOPE).move("experimental", h("a"), registration=registration("a"),
                                             actor={"kind": "automatic-policy", "id": "p"},
                                             reason="r", at=1)
    except mod.PointerError as exc:
        return exc.reason == "automatic-promotion-disabled"
    return False


def authority_guard(mod) -> bool:
    """Every record and view says executionAuthorization false."""
    j = mod.PointerJournal.empty(SCOPE).move("experimental", h("a"), registration=registration("a"),
                                             actor=OWNER, reason="r", at=1)
    return j.executionAuthorization is False and all(
        r["executionAuthorization"] is False for r in j.records)


def gate_guard(mod) -> bool:
    """A candidate move without a verdict is refused."""
    try:
        mod.PointerJournal.empty(SCOPE).move("candidate", h("a"), registration=registration("a"),
                                             actor=OWNER, reason="r", at=1)
    except mod.PointerError as exc:
        return exc.reason == "verdict-missing"
    return False


def extend_guard(mod) -> bool:
    """A save that drops the stored tip is refused."""
    with tempfile.TemporaryDirectory() as d:
        path = Path(d) / "p.json"
        one = mod.PointerJournal.empty(SCOPE).move("experimental", h("a"),
                                                   registration=registration("a"), actor=OWNER,
                                                   reason="r", at=1)
        two = one.move("experimental", h("b"), registration=registration("b"), actor=OWNER,
                       reason="r", at=2)
        mod.save(path, two)
        try:
            mod.save(path, one)
        except mod.PointerError as exc:
            return exc.reason == "concurrent-update"
        return False


# guard check, source fragment, mutated fragment
MUTATIONS = (
    (actor_guard, ('_require(actor["kind"] == "human" and _id(actor["id"]), "actor-not-owner")',),
     ('_require(_id(actor["id"]), "actor-not-owner")',)),
    (automatic_guard, ('_require(actor["kind"] != "automatic-policy", "automatic-promotion-disabled")',),
     ("pass",)),
    # Two sites, the writer and the replay validator, so the view check is what kills it.
    (authority_guard, ('"gate": binding, "at": at,\n                  "executionAuthorization": False}',
                       'and _tick(r["at"]) and r["executionAuthorization"] is False'),
     ('"gate": binding, "at": at,\n                  "executionAuthorization": True}',
      'and _tick(r["at"])')),
    (gate_guard, ('_require(verdict is not None, "verdict-missing")',), ("return {}",)),
    (extend_guard, ('_require(stored.scope == journal.scope\n'
                    '                     and journal.records[:len(stored.records)] == stored.records,\n'
                    '                     "concurrent-update")',), ("pass",)),
)


SCANNED = ("agent_braid", "scripts", "integrations", "research")
READERS = {"agent_braid/harness_cli.py"}
CHECKERS = {"scripts/har_pointer_check.py"}  # re-applies a move in memory; never saves
WRITERS = {"scripts/har_pointer_move.py"}  # the owner script: the only caller of save


def pointer_users(root: Path) -> list[str]:
    """Files under the scanned trees that reference the pointer module, except itself."""
    users = []
    for top in SCANNED:
        assert (root / top).is_dir(), top  # a missing tree must not read as "no caller"
        for p in sorted((root / top).rglob("*")):
            rel = p.relative_to(root).as_posix()
            if (p.is_file() and p.suffix in (".py", ".sh", ".toml", ".json", ".md")
                    and rel != "agent_braid/harness_pointers.py"
                    and "harness_pointers" in p.read_text(errors="replace")):
                users.append(rel)
    return users


WRITE_EVENTS: list[list] = []  # active recorders; an audit hook cannot be removed


def _audit(event: str, args: tuple) -> None:
    if not WRITE_EVENTS:
        return
    record = WRITE_EVENTS[-1]
    if event == "open" and isinstance(args[0], (str, bytes, os.PathLike)):
        mode, flags = args[1], args[2]
        writes = (isinstance(mode, str) and any(c in mode for c in "wax+")) or (
            isinstance(flags, int) and flags & (os.O_WRONLY | os.O_RDWR | os.O_CREAT))
        if writes:
            record.append(("open", os.fsdecode(args[0])))
    elif event == "os.rename":  # raised by os.rename and os.replace
        record.append(("replace-src", os.fsdecode(args[0])))
        record.append(("replace-dst", os.fsdecode(args[1])))
    elif event in ("os.remove", "os.mkdir", "os.rmdir", "os.truncate", "os.chmod", "os.symlink"):
        record.append((event, os.fsdecode(args[0])))


sys.addaudithook(_audit)


def FORBID(*_args, **_kwargs):
    raise AssertionError("a pointer operation called a SPEC-049 T013 registry writer")


def mutant(source: str):
    module = types.ModuleType("agent_braid._pointers_mutant")
    module.__package__ = "agent_braid"
    sys.modules[module.__name__] = module
    try:
        exec(compile(source, "harness_pointers_mutant.py", "exec"), module.__dict__)
    finally:
        sys.modules.pop(module.__name__, None)
    return module


class ControlTests(unittest.TestCase):
    def test_each_guard_holds_and_its_mutation_is_detected(self):
        source = Path(hp.__file__).read_text()
        identity = mutant(source)  # the exec harness itself works
        for check, originals, mutated in MUTATIONS:
            with self.subTest(guard=check.__name__):
                self.assertTrue(_holds(check, hp))
                self.assertTrue(_holds(check, identity))
                text = source
                for original, replacement in zip(originals, mutated):
                    self.assertEqual(text.count(original), 1, "mutation anchor moved")
                    text = text.replace(original, replacement)
                self.assertFalse(_holds(check, mutant(text)))

    def test_no_code_path_moves_a_label(self):  # SC-003, SC-010
        # T008 and T009 add the only users: the read-only view, the owner script (the one
        # writer) and the merge-boundary check (a reader). No evaluation or auto-promotion code.
        users = pointer_users(REPO)
        self.assertEqual(users, sorted(READERS | CHECKERS | WRITERS))
        for rel in READERS:
            text = (REPO / rel).read_text()
            for writer in (".move(", ".rollback(", "save("):
                self.assertNotIn(writer, text, rel)
        self.assertNotIn("save(", (REPO / "scripts/har_pointer_check.py").read_text())
        from agent_braid import harness_promotion
        self.assertIs(harness_promotion.AUTOMATIC_PROMOTION, False)
        assessment = REPO / "specs/049-harness-evaluation-learning/auto-promotion-assessment.md"
        self.assertIn("Disposition: **deferred**", assessment.read_text())

    def test_caller_scan_finds_a_planted_caller(self):  # control for the scan above
        with tempfile.TemporaryDirectory() as d:
            for top in SCANNED:
                (Path(d) / top).mkdir()
            (Path(d) / "agent_braid" / "harness_pointers.py").write_text("# the module itself")
            (Path(d) / "scripts" / "evaluate.py").write_text(
                "from agent_braid.harness_pointers import PointerJournal\n")
            self.assertEqual(pointer_users(Path(d)), ["scripts/evaluate.py"])
            (Path(d) / "research").rmdir()
            with self.assertRaises(AssertionError):
                pointer_users(Path(d))

    def test_move_rollback_and_save_write_only_the_journal_lock_and_temp(self):  # SC-009
        with tempfile.TemporaryDirectory() as d:
            root = Path(d).resolve()
            registry = ProfileRegistry.empty(SCOPE)
            registry_path = root / "registry.json"
            registry_path.write_bytes(registry.to_bytes())
            before = registry_path.read_bytes()
            path = root / "pointers.json"
            events: list = []
            WRITE_EVENTS.append(events)
            try:
                with mock.patch.multiple(ProfileRegistry, record=FORBID, begin=FORBID,
                                         commit=FORBID, abort=FORBID, rollback=FORBID,
                                         revoke_evidence=FORBID):
                    j = move(move(hp.PointerJournal.empty(SCOPE), "a"), "b", at=11)
                    j = j.rollback("experimental", h("a"), registration=registration("a"),
                                   registry=registry, actor=OWNER, reason="r", at=20)
                    hp.save(path, j)
            finally:
                WRITE_EVENTS.remove(events)
            targets = [(kind, Path(t).resolve()) for kind, t in events]
            self.assertTrue(targets)
            for kind, target in targets:
                self.assertEqual(target.parent, root, (kind, target))
                self.assertTrue(target.name in ("pointers.json.lock", "pointers.json")
                                or target.name.startswith(".pointers.json.tmp-"), (kind, target))
            self.assertEqual([t.name for k, t in targets if k == "replace-dst"], ["pointers.json"])
            self.assertEqual(sorted(p.name for p in root.iterdir()),
                             ["pointers.json", "pointers.json.lock", "registry.json"])
            self.assertEqual(registry_path.read_bytes(), before)
            self.assertTrue(all(r["executionAuthorization"] is False for r in j.records))


if __name__ == "__main__":
    unittest.main()
