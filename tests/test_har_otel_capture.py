# SPDX-License-Identifier: AGPL-3.0-only
"""SPEC-086 T016: owner-run capture and metadata-only redaction (REQ-011 / SC-012).

Every laboratory root here is SYNTHETIC: records built with the repository's own writers and
builders, seeded with secret-like tokens, paths, user and host names. None of this is a real
native attempt, so nothing here measures H1 on real records.
"""
from __future__ import annotations

import contextlib
from hashlib import sha256
import io
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from unittest import mock

from agent_braid import harness_journal as journal
from agent_braid.harness_evaluation import REGISTRATION_FORMAT, REPORT_FORMAT
from agent_braid.harness_records import MAX_RECORD_BYTES
from agent_braid.harness_trials import PINNED_RULE_SHA256
from agent_braid.system_one import canonical
from scripts import har_otel_capture as capture
from scripts import har_otel_h1 as h1
from tests.test_harness_journal import NOW, fixture_bytes, reservation_for
from tests.test_harness_lab import manifest_for

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_harness_observation as OBS  # noqa: E402  (fixtures only)
import test_harness_task_schemas as S  # noqa: E402  (fixtures only)

CANARIES = ("sk-live-4f9c2a7e11d0b3c5", "/Users/alice/secret/repo", "alice-mbp.local", "alice@example.invalid",
            "CANARY-prompt-9c1f", "CANARY-tool-args-rm-rf", "private-repo-name", "Users/alice")
TOKEN, PATH, HOST, USER, PROMPT, ARGS, REPO, _ = CANARIES
ARMS = ("A", "B", "C")
OUTCOMES = ("correct", "incorrect", "ungraded", "not-completed")


def write(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)


def build_lab(root: Path, *, a: int = 12, b: int = 10) -> dict:
    """A synthetic laboratory root: b-last attempt stays open and is never put on a report row."""
    manifest = manifest_for(fixture_bytes(f"{root}/e", f"{root}/p"))
    ids, now = [], NOW
    for name, count in (("journal-a", a), ("journal-b", b)):
        directory = root / name
        directory.mkdir(parents=True, mode=0o700)
        for index in range(1, count + 1):
            attempt = f"{name[-1]}{index:02d}"
            rid = f"sk-live-4f9c2a7e11d0b3c5-{attempt}"
            journal.begin_attempt(directory, manifest, attempt_id=attempt,
                                  reservation=reservation_for(manifest, rid=rid, at=now), now=now)
            if not (name == "journal-b" and index == count):
                journal.reconcile_attempt(directory, manifest, attempt_id=attempt, now=now + 5)
            ids.append(attempt)
            now += 10
    for attempt in ids[:3]:
        events = [{"seq": 0, "kind": "start"}, {"seq": 1, "kind": "tool", "tool": ARGS, "path": PATH},
                  {"seq": 2, "kind": "message", "text": PROMPT}, {"seq": 3, "kind": "terminal", "state": "completed"}]
        value = OBS.observe(events, attempt_id=attempt).to_dict()
        write(root / "observations" / f"{attempt}.json", canonical(value))
    candidates = {arm: sha256(f"candidate-{arm}".encode()).hexdigest() for arm in ARMS}
    registration = {"format": REGISTRATION_FORMAT, "cohort": "synthetic", "profileSha256": "9" * 64,
                    "arms": {arm: {"role": REPO, "candidateSha256": candidates[arm]} for arm in ARMS},
                    "units": [{"unitId": REPO, "owner": USER}], "executionAuthorization": False}
    raw = canonical(registration)
    write(root / "registrations" / "registration.json", raw)
    rows = [{"attemptId": attempt, "arm": ARMS[i % 3], "outcome": OUTCOMES[i % 4], "unitId": REPO,
             "path": PATH, "host": HOST} for i, attempt in enumerate(ids[:-1])]
    rows.append({"attemptId": None, "arm": "A", "outcome": "not-attempted", "unitId": REPO})
    report = {"format": REPORT_FORMAT, "registrationSha256": sha256(raw).hexdigest(), "rows": rows,
              "costs": {"note": PROMPT, "operator": USER}, "cohort": "synthetic"}
    write(root / "reports" / "evaluation.json", json.dumps(report, sort_keys=True).encode())
    trials = [S.trial(),
              S.trial(attempts=[S.infra_attempt(1, "setup"), S.attempt(attempt=2, runId="run-0002", nonce="2" * 32,
                                                              outcome="fail")], outcome="fail"),
              S.trial(attempts=[S.infra_attempt(1, "setup"), S.infra_attempt(2, "setup"), S.infra_attempt(3, "setup")],
                      outcome="infra-error", infraSubclass="setup"),
              S.trial(attempts=[], outcome="not-attempted", taskRef={"privateCommitment": "e" * 64})]
    for index, trial in enumerate(trials):
        trial = {**trial, "classificationRuleSha256": PINNED_RULE_SHA256, "trialId": f"trial-alice-mbp-{index}",
                 "jobId": "job-" + TOKEN}
        for item in trial["attempts"]:
            item["workspaceId"] = "ws-alice-mbp.local"
        write(root / "trials" / f"trial-{index}.json", canonical(trial))
    write(root / "notes.txt", f"{PROMPT} {PATH} {USER}".encode())
    return {"attempts": ids, "bound": len(ids) - 1}


def tree(root: Path) -> dict:
    return {str(p.relative_to(root)): p.read_bytes() for p in sorted(root.rglob("*"))
            if p.is_file() and not p.is_symlink()}


def leaked(*blobs: bytes) -> list[str]:
    return [c for c in CANARIES if any(c.encode() in blob for blob in blobs)]


class Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._temp = tempfile.TemporaryDirectory()
        cls.base = Path(cls._temp.name).resolve()
        os.chmod(cls.base, 0o700)
        cls.lab = cls.base / "lab"
        cls.lab.mkdir(mode=0o700)
        cls.facts = build_lab(cls.lab)
        cls.out = cls.base / "out"
        stdout = io.StringIO()
        with contextlib.redirect_stdout(stdout):
            cls.code = capture.main(["--lab-root", str(cls.lab), "--out", str(cls.out)])
        cls.stdout = stdout.getvalue()
        cls.manifest = json.loads((cls.out / capture.MANIFEST_NAME).read_text())

    @classmethod
    def tearDownClass(cls):
        cls._temp.cleanup()

    def fresh_out(self) -> Path:
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        return Path(temp.name).resolve() / "out"


class RedactionTests(Base):
    def test_seeded_content_never_reaches_output_or_summary(self):
        """The seeded tokens, paths, user and host names are in the source and in no output byte."""
        self.assertEqual(self.code, 0)
        source = b"".join(tree(self.lab).values())
        self.assertEqual(len(leaked(source)), len(CANARIES))  # control: the seeds are really there
        output = tree(self.out)
        self.assertGreater(len(output), 50)
        self.assertEqual(leaked(self.stdout.encode(), *output.values()), [])
        self.assertNotIn(str(self.lab), self.stdout)

    def test_counts_bound_unbound_and_drops(self):
        m = self.manifest
        self.assertEqual(m["records"], {"journal-end": 21, "journal-start": 22, "observation": 3,
                                        "registration": 1, "report": 1, "trial": 4})
        self.assertEqual((m["boundAttempts"], m["unboundAttempts"], m["reportsWithoutRegistration"]), (21, 1, 0))
        self.assertEqual(m["refused"], {})
        self.assertEqual(m["skipped"]["not-a-record"], 1 + 2)  # notes.txt and the two journal .lock files
        self.assertEqual(m["dropsByField"]["journal-start.reservationId"], 22)
        self.assertEqual(m["dropsByField"]["report.rows[].unitId"], 22)
        self.assertEqual(m["dropsByField"]["trial.jobId"], 4)
        self.assertEqual(m["dropsByField"]["observation.events[].tool"], 3)
        self.assertEqual(m["dropsTotal"], sum(m["dropsByField"].values()))
        self.assertIs(m["executionAuthorization"], False)
        for name in m["dropsByField"]:
            self.assertRegex(name, r"^[a-z0-9-]+(\.[A-Za-z0-9_\[\]<>-]+)+$")

    def test_every_record_binds_its_source_and_its_own_hash(self):
        sources = {sha256(data).hexdigest() for data in tree(self.lab).values()}
        records = capture.read_records(self.out)  # strict: allowlisted shape and recordSha256
        self.assertEqual(len(records), 52)
        for record in records:
            self.assertIn(record["sourceSha256"], sources)
            self.assertEqual(record["recordSha256"], capture.record_hash(record))

    def test_tampered_output_record_is_refused_on_read(self):
        out = self.fresh_out()
        shutil.copytree(self.out, out)
        target = next(p for p in out.iterdir() if p.name.startswith("journal-start-"))
        record = json.loads(target.read_text())
        record["fields"]["at"] += 1
        target.write_bytes(capture._canon(record) + b"\n")
        with self.assertRaises(capture.CaptureError):
            capture.read_records(out)
        extra = json.loads((self.out / target.name).read_text())
        extra["fields"]["reservationId"] = TOKEN
        extra["recordSha256"] = capture.record_hash(extra)
        target.write_bytes(capture._canon(extra) + b"\n")
        with self.assertRaises(capture.CaptureError):
            capture.read_records(out)

    def test_input_root_is_not_changed(self):
        before = tree(self.lab)
        capture.capture(self.lab, self.fresh_out())
        self.assertEqual(tree(self.lab), before)

    def test_mutation_control_allowlist_removed_leaks(self):
        """Control: with the allowlist and the shape audit removed, the same seeds do reach the output."""
        class Everything:
            def __contains__(self, key):
                return True

        wide = {name: Everything() for name in capture._ALLOW}
        out = self.fresh_out()
        with mock.patch.object(capture, "_ALLOW", wide), mock.patch.object(capture, "validate_record",
                                                                            lambda record: None):
            manifest = capture.capture(self.lab, out)
        self.assertEqual(manifest["dropsByField"].get("journal-start.reservationId", 0), 0)
        found = leaked(*tree(out).values())
        self.assertIn(TOKEN, found)
        self.assertIn(REPO, found)
        self.assertIn(HOST, found)


class RefusalTests(Base):
    def small(self) -> Path:
        lab = self.fresh_out().parent / "lab"
        build_lab(lab, a=2, b=1)
        return lab

    def test_symlink_special_and_oversize_files_are_refused_and_never_read(self):
        lab = self.small()
        outside = lab.parent / "outside.json"
        outside.write_text(json.dumps({"note": TOKEN}))
        os.symlink(outside, lab / "linked.json")
        os.symlink(lab.parent, lab / "dirlink")
        os.mkfifo(lab / "pipe.json")
        (lab / "big.json").write_bytes(b" " * (MAX_RECORD_BYTES + 1))
        out = lab.parent / "out"
        stdout = io.StringIO()
        with contextlib.redirect_stdout(stdout):
            code = capture.main(["--lab-root", str(lab), "--out", str(out)])
        manifest = json.loads((out / capture.MANIFEST_NAME).read_text())
        self.assertEqual(code, 2)
        self.assertEqual(manifest["refused"], {"not-regular": 1, "oversize": 1, "symlink": 2})
        self.assertEqual(leaked(stdout.getvalue().encode(), *tree(out).values()), [])
        self.assertEqual(manifest["records"]["journal-start"], 3)  # the other records are still captured

    def test_output_inside_input_or_around_it_is_refused_and_writes_nothing(self):
        lab = self.small()
        before = tree(lab)
        for out in (lab / "redacted", lab, lab.parent):
            with self.subTest(out=out.name):
                with self.assertRaises(capture.CaptureError) as caught:
                    capture.capture(lab, out)
                self.assertEqual(caught.exception.reason, "output-overlaps-input")
        link = lab.parent / "link"
        os.symlink(lab, link)
        with self.assertRaises(capture.CaptureError):
            capture.capture(lab, link / "inside")  # symlinked route into the root resolves inside it
        self.assertEqual(tree(lab), before)
        stdout = io.StringIO()
        with contextlib.redirect_stdout(stdout):
            self.assertEqual(capture.main(["--lab-root", str(lab), "--out", str(lab / "redacted")]), 2)
        self.assertEqual(json.loads(stdout.getvalue())["refused"], "output-overlaps-input")

    def test_non_empty_or_symlinked_output_and_symlinked_root_are_refused(self):
        lab = self.small()
        full = lab.parent / "full"
        write(full / "keep.txt", b"x")
        with self.assertRaises(capture.CaptureError):
            capture.capture(lab, full)
        os.symlink(lab.parent, lab.parent / "outlink")
        with self.assertRaises(capture.CaptureError):
            capture.capture(lab, lab.parent / "outlink")
        os.symlink(lab, lab.parent / "lablink")
        with self.assertRaises(capture.CaptureError):
            capture.capture(lab.parent / "lablink", lab.parent / "fresh")
        self.assertEqual(tree(full), {"keep.txt": b"x"})

    def test_invalid_and_duplicate_records_are_skipped_not_captured(self):
        lab = self.small()
        start = next((lab / "journal-a").glob("a01.start.json"))
        record = json.loads(start.read_text())
        record["at"] = -1
        start.write_text(json.dumps(record))
        shutil.copy(lab / "reports" / "evaluation.json", lab / "reports" / "copy.json")
        manifest = capture.capture(lab, lab.parent / "out")
        self.assertEqual(manifest["skipped"]["invalid-record"], 1)
        self.assertEqual(manifest["skipped"]["duplicate"], 1)
        self.assertEqual(manifest["records"]["journal-start"], 2)

    def test_report_without_registration_binds_nothing(self):
        lab = self.small()
        (lab / "registrations" / "registration.json").unlink()
        manifest = capture.capture(lab, lab.parent / "out")
        self.assertEqual((manifest["boundAttempts"], manifest["unboundAttempts"],
                          manifest["reportsWithoutRegistration"]), (0, 3, 1))

    def test_too_many_entries_refuses_the_run(self):
        lab = self.small()
        with mock.patch.object(capture, "MAX_FILES", 3):
            with self.assertRaises(capture.CaptureError) as caught:
                capture.capture(lab, lab.parent / "out")
        self.assertEqual(caught.exception.reason, "too-many-entries")
        self.assertFalse((lab.parent / "out").exists())


class EndToEndSyntheticTests(Base):
    """capture -> har_otel_h1 --records on SYNTHETIC records: the registered criterion is evaluated,
    but the records are not real native attempts, so this is not the real-record H1 result."""

    def test_registered_criterion_is_evaluated_on_synthetic_captured_records(self):
        result = h1.measure_records(capture.read_records(self.out))
        self.assertEqual(result["boundAttempts"], 21)
        self.assertEqual(result["unboundAttempts"], 1 + 6)  # one open journal attempt, six trial attempts (no registration binds a trial)
        self.assertEqual(result["identityRetention"]["overBoundRecords"]["numerator"], 21)
        self.assertEqual(result["outcomeClassRetention"]["boundJournalAttempts"]["rate"], 1.0)
        self.assertEqual(result["outcomeClassRetention"]["infraErrorSeparation"]["rate"], 1.0)
        self.assertGreater(result["outcomeClassRetention"]["infraErrorSeparation"]["denominator"], 0)
        self.assertEqual(result["contentFields"]["droppedAttributesAtConversion"], 0)
        self.assertEqual(result["criterion"]["minimumBoundAttempts"], 20)
        self.assertEqual(result["verdict"], "H1 holds on the supplied records")
        self.assertIn("real only if", result["provenance"])
        self.assertIs(result["executionAuthorization"], False)

    def test_cli_reads_a_records_directory_and_prints_no_content(self):
        stdout = io.StringIO()
        with contextlib.redirect_stdout(stdout):
            code = h1.main(["--records", str(self.out)])
        self.assertEqual(code, 0)
        report = json.loads(stdout.getvalue())
        self.assertEqual(report["measurement"]["verdict"], "H1 holds on the supplied records")
        self.assertEqual(leaked(stdout.getvalue().encode()), [])
        self.assertNotIn(str(self.out), stdout.getvalue())

    def test_fewer_than_twenty_bound_attempts_is_inconclusive_not_a_pass(self):
        records = [r for r in capture.read_records(self.out)
                   if not (r["kind"] == "journal-start" and r["fields"]["attemptId"] in ("a01", "a02"))]
        result = h1.measure_records(records)
        self.assertEqual(result["boundAttempts"], 19)
        self.assertTrue(result["verdict"].startswith("inconclusive"))

    def test_a_miss_is_reported_not_adjusted(self):
        """Control: a converter that loses the candidate identity makes the same records miss."""
        real = h1.otel.convert

        def lossy(**kwargs):
            data, report = real(**kwargs)
            return data.replace(b"gen_ai.agent.version", b"gen_ai.agent.versiom"), report

        with mock.patch.object(h1.otel, "convert", lossy):
            result = h1.measure_records(capture.read_records(self.out))
        self.assertEqual(result["identityRetention"]["overBoundRecords"]["numerator"], 0)
        self.assertTrue(result["verdict"].startswith("H1 does not hold"))

    def test_unreadable_records_directory_prints_a_reason_only(self):
        stdout = io.StringIO()
        with contextlib.redirect_stdout(stdout):
            self.assertEqual(h1.main(["--records", str(self.base / "missing")]), 2)
        self.assertEqual(json.loads(stdout.getvalue())["refused"], "records-directory-unsafe")


if __name__ == "__main__":
    unittest.main()
