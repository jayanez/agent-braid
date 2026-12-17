# SPDX-License-Identifier: AGPL-3.0-only
"""SPEC-086 T018 operator-side import (``scripts/har_otel_h1_import.py``): the redacted records published by the lab
account are validated and copied into ``evidence/real-records-<yyyymmdd>/`` (owner decision G-B2, 2026-12-16).

Everything is synthetic: the records come from the fake 20-attempt run of ``tests.test_har_otel_h1_run`` and
``scripts/har_otel_capture.py``; the lab account, the operator and the repository root are temporary seams.
"""
from __future__ import annotations

import contextlib
from hashlib import sha256
import io
import json
import os
from pathlib import Path
import shutil
import stat
import tempfile
import unittest

from scripts import har_otel_capture as capture
from scripts import har_otel_h1_import as imp
from tests.test_har_otel_h1_run import Fake

REPO = Path(__file__).resolve().parents[1]
ATTEMPT = "h1-20261217a"
OPERATOR = ("someone", "/Users/someone")
EVIDENCE = Path("specs") / "086-harness-otel-telemetry" / "evidence"


class Case(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name).resolve()
        os.chmod(self.base, 0o700)
        self.root = self.base / "checkout"
        (self.root / EVIDENCE).mkdir(parents=True)
        (self.root / "scripts").mkdir()
        shutil.copy(REPO / "scripts" / "har_otel_capture.py", self.root / "scripts" / "har_otel_capture.py")
        self.published = self.base / "published"
        self.published.mkdir(mode=0o755)
        os.chmod(self.published, 0o755)

    def publish(self, attempts=20) -> Path:
        """What the launcher's export leaves for the operator: the capture output as a world-readable tree."""
        fake = Fake(self.base, attempts=attempts)
        fake.start()
        out = self.base / "capture-out"
        capture.capture(fake.lab, out)
        tree = self.published / f"records-{ATTEMPT}"
        shutil.copytree(out, tree)
        os.chmod(tree, 0o755)
        for path in tree.iterdir():
            os.chmod(path, 0o644)
        return tree

    def run_import(self, attempt=ATTEMPT, **over):
        seams = dict(published=self.published, root=self.root, lab_uid=os.getuid(), operator=OPERATOR)
        return imp.import_records(attempt, **(seams | over))

    def refused(self, code, attempt=ATTEMPT, **over):
        with self.assertRaises(imp.ImportRefused) as ctx:
            self.run_import(attempt, **over)
        self.assertEqual(ctx.exception.code, code)
        self.assertEqual(list((self.root / EVIDENCE).iterdir()), [])  # nothing was written, no staging left
        return ctx.exception


class ImportTests(Case):
    def test_the_records_land_in_the_dated_directory_identical_to_the_validated_source(self):
        tree = self.publish()
        result = self.run_import()
        destination = self.root / EVIDENCE / "real-records-20261217"
        self.assertEqual(result["destination"], str(EVIDENCE / "real-records-20261217"))
        self.assertEqual(capture.read_records(destination), capture.read_records(tree))
        self.assertEqual(sorted(p.name for p in destination.iterdir()), sorted(p.name for p in tree.iterdir()))
        for path in destination.iterdir():
            self.assertEqual(path.read_bytes(), (tree / path.name).read_bytes())
            self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o644)
        self.assertEqual(stat.S_IMODE(destination.stat().st_mode), 0o755)
        manifest_bytes = (destination / "manifest.json").read_bytes()
        self.assertEqual(result["manifestSha256"], sha256(manifest_bytes).hexdigest())
        self.assertEqual((result["boundAttempts"], result["unboundAttempts"], result["executionAuthorization"]),
                         (20, 0, False))
        self.assertEqual(result["records"], {"journal-end": 20, "journal-start": 20, "observation": 20,
                                             "registration": 1, "report": 1})
        self.assertEqual(sorted(p.name for p in (self.root / EVIDENCE).iterdir()), ["real-records-20261217"])

    def test_fewer_than_20_bound_attempts_is_reported_not_refused(self):
        self.publish(attempts=3)
        result = self.run_import()
        self.assertEqual(result["boundAttempts"], 3)

    def test_main_prints_a_result_without_the_account_or_the_home(self):
        self.publish()
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = imp.main(["--attempt", ATTEMPT, "--published", str(self.published)], root=self.root,
                            lab_uid=os.getuid(), operator=OPERATOR)
        self.assertEqual(code, 0)
        printed = json.loads(out.getvalue())
        self.assertEqual(printed["boundAttempts"], 20)
        self.assertNotIn(OPERATOR[0], out.getvalue())

    def test_main_refusal_prints_only_the_code(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = imp.main(["--attempt", "nope", "--published", str(self.published)], root=self.root,
                            lab_uid=os.getuid(), operator=OPERATOR)
        self.assertEqual(code, 2)
        self.assertEqual(json.loads(out.getvalue()), {"verdict": "refused", "reasons": ["attempt-invalid"],
                                                      "executionAuthorization": False})


class RefusalTests(Case):
    def test_attempt_label(self):
        self.publish()
        for bad in ("t008-20261217a", "h1-2026121a", "h1-20261217ab", "h1-20261217A", "../h1-20261217a", ""):
            with self.subTest(bad=bad):
                self.refused("attempt-invalid", bad)

    def test_missing_or_unsafe_source_directory(self):
        self.refused("source-unsafe")  # nothing published
        tree = self.publish()
        os.chmod(tree, 0o775)
        self.refused("source-unsafe")
        os.chmod(tree, 0o757)
        self.refused("source-unsafe")
        os.chmod(tree, 0o755)
        self.refused("source-unsafe", lab_uid=os.getuid() + 1)
        moved = self.published / "moved"
        tree.rename(moved)
        tree.symlink_to(moved)
        self.refused("source-unsafe")

    def test_a_symlink_a_writable_file_a_foreign_owner_or_a_subdirectory_in_the_source(self):
        tree = self.publish()
        victim = sorted(tree.iterdir())[0]
        data = victim.read_bytes()
        victim.unlink()
        victim.symlink_to(self.base / "elsewhere")
        self.refused("source-unsafe")
        victim.unlink()
        victim.write_bytes(data)
        os.chmod(victim, 0o664)
        self.refused("source-unsafe")
        os.chmod(victim, 0o644)
        (tree / "sub").mkdir()
        self.refused("source-unsafe")

    def test_a_tampered_record(self):
        tree = self.publish()
        victim = next(p for p in sorted(tree.iterdir()) if p.name.startswith("journal-end-"))
        victim.write_bytes(victim.read_bytes().replace(b"completed", b"complexed"))
        error = self.refused("record-invalid:invalid-record")
        self.assertIn("record-invalid", str(error))

    def manifest(self, tree: Path, **change):
        path = tree / "manifest.json"
        value = json.loads(path.read_bytes())
        value.update(change)
        path.write_bytes(capture._canon(value) + b"\n")

    def test_manifest_shape_and_counts(self):
        tree = self.publish()
        original = (tree / "manifest.json").read_bytes()
        for change in ({"refused": {"not-regular": 1}}, {"executionAuthorization": True}, {"format": "other"},
                       {"records": {"observation": 19}}):
            with self.subTest(change=change):
                self.manifest(tree, **change)
                self.refused("manifest-invalid")
                (tree / "manifest.json").write_bytes(original)
        (tree / "manifest.json").write_bytes(b"{not json")
        self.refused("manifest-invalid")
        (tree / "manifest.json").unlink()
        self.refused("manifest-invalid")

    def test_a_capture_script_that_drifted(self):
        tree = self.publish()
        self.manifest(tree, captureScriptSha256="0" * 64)
        self.refused("capture-script-drift")

    def test_the_operator_account_or_home_in_any_byte(self):
        tree = self.publish()
        for needle in (OPERATOR[0], OPERATOR[1]):
            with self.subTest(needle=needle):
                self.manifest(tree, note=f"seen {needle} here")
                self.refused("personal-data-found")
                value = json.loads((tree / "manifest.json").read_bytes())
                value.pop("note")
                (tree / "manifest.json").write_bytes(capture._canon(value) + b"\n")

    def test_an_existing_destination_is_never_overwritten(self):
        self.publish()
        (self.root / EVIDENCE / "real-records-20261217").mkdir()
        with self.assertRaises(imp.ImportRefused) as ctx:
            self.run_import()
        self.assertEqual(ctx.exception.code, "destination-exists")
        self.assertEqual(list((self.root / EVIDENCE / "real-records-20261217").iterdir()), [])


if __name__ == "__main__":
    unittest.main()
