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
from unittest import mock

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

    def test_an_extra_missing_or_mistyped_manifest_key(self):
        tree = self.publish()
        original = json.loads((tree / "manifest.json").read_bytes())
        path = tree / "manifest.json"
        cases = [{**original, "extra": 1}, {k: v for k, v in original.items() if k != "dropsTotal"},
                 {**original, "filesVisited": "9"}, {**original, "filesVisited": True},
                 {**original, "captureScriptSha256": "zz"}, {**original, "records": {"nope": 20}},
                 {**original, "skipped": {"x": "1"}}, {**original, "dropsByField": []},
                 {**original, "limits": "text"}, {**original, "limits": [1]}]
        for value in cases:
            with self.subTest(value=sorted(value)):
                path.write_bytes(capture._canon(value) + b"\n")
                self.refused("manifest-invalid")

    def _manifest_value(self, tree):
        return json.loads((tree / "manifest.json").read_bytes())

    def test_a_manifest_must_be_the_exact_canonical_bytes_the_capture_writes(self):
        tree = self.publish()
        path = tree / "manifest.json"
        raw = path.read_bytes()
        value = json.loads(raw)
        self.assertEqual(raw, capture._canon(value) + b"\n")  # the real capture output is the reference
        spaced = json.dumps(value, sort_keys=True).encode() + b"\n"
        duplicate = b'{"limits":["SMUGGLED-PROMPT-TEXT"],' + raw[1:]
        for label, data in (("spacing", spaced), ("no newline", raw[:-1]), ("duplicate key", duplicate)):
            with self.subTest(label=label):
                path.write_bytes(data)
                self.refused("manifest-invalid")

    def test_limits_must_equal_the_capture_text(self):
        tree = self.publish()
        value = self._manifest_value(tree)
        for limits in (value["limits"] + ["SMUGGLED free text in limits"], value["limits"][:-1],
                       [x + "." for x in value["limits"]], []):
            with self.subTest(limits=len(limits)):
                self.manifest(tree, limits=limits)
                self.refused("manifest-invalid")

    def test_skipped_and_drop_keys_are_names_not_text(self):
        tree = self.publish()
        for field in ("skipped", "dropsByField"):
            for key in ("SMUGGLED free text", "x" * 81, "1abc", "a/b", "<unsafe-key>"):
                with self.subTest(field=field, key=key):
                    self.manifest(tree, **{field: {key: 1}})
                    self.refused("manifest-invalid")
        self.manifest(tree, skipped={"not-a-record": 1}, dropsByField={"report.rows[].unitId": 1, "journal-end.<unsafe-key>": 1}, dropsTotal=2)
        self.run_import()

    def test_deeply_nested_json_is_a_refusal_code_not_a_traceback(self):
        deep = b"[" * 100000 + b"]" * 100000
        tree = self.publish()
        (tree / "manifest.json").write_bytes(deep)
        self.refused("manifest-invalid")
        victim = next(p for p in sorted(tree.iterdir()) if p.name.startswith("journal-end-"))
        victim.write_bytes(deep)
        self.refused("record-invalid:invalid-record")

    def test_the_destination_appearing_at_rename_time_is_refused(self):
        self.publish()
        destination = self.root / EVIDENCE / "real-records-20261217"
        real = imp.os.path.lexists
        calls = []

        def lexists(path):
            calls.append(path)
            if Path(path) == destination and len(calls) == 1:  # the check right before the rename
                destination.mkdir()
            return real(path)

        with mock.patch.object(imp.os.path, "lexists", lexists), self.assertRaises(imp.ImportRefused) as ctx:
            self.run_import()
        self.assertEqual(ctx.exception.code, "destination-exists")
        self.assertEqual([p.name for p in (self.root / EVIDENCE).iterdir()], ["real-records-20261217"])
        self.assertEqual(list(destination.iterdir()), [])

    def test_a_file_that_appears_after_the_listing(self):
        tree = self.publish()
        real = os.listdir
        calls = []

        def listing(arg):
            result = real(arg)
            calls.append(1)
            if len(calls) == 1:
                (tree / "late.json").write_bytes(b"{}")
                os.chmod(tree / "late.json", 0o644)
            return result
        with mock.patch.object(imp.os, "listdir", listing):
            self.refused("source-unsafe")

    def test_a_file_that_disappears_after_the_listing(self):
        tree = self.publish()
        victim = next(p for p in sorted(tree.iterdir()) if p.name.startswith("journal-end-"))
        real = imp._open_file

        def opening(dir_fd, name):
            if name == victim.name:
                victim.unlink()
            return real(dir_fd, name)
        with mock.patch.object(imp, "_open_file", opening):
            self.refused("source-unsafe")

    def swap_after_read(self, tree: Path, name: str):
        """Seam: once ``name`` has been opened (and so read), replace it with a symlink to other bytes."""
        decoy = self.base / "decoy"
        decoy.write_bytes(b"decoy bytes with nothing valid")
        real = imp._open_file

        def opening(dir_fd, entry):
            fd = real(dir_fd, entry)
            if entry == name:
                (tree / name).unlink()
                (tree / name).symlink_to(decoy)
            return fd
        return mock.patch.object(imp, "_open_file", opening), decoy

    def test_a_swap_after_the_read_cannot_change_what_is_copied(self):
        for which in ("manifest.json", "record"):
            with self.subTest(which=which):
                tree = self.publish() if not (self.published / f"records-{ATTEMPT}").exists() else \
                    self.published / f"records-{ATTEMPT}"
                name = which if which == "manifest.json" else next(
                    p.name for p in sorted(tree.iterdir()) if p.name.startswith("observation-"))
                validated = (tree / name).read_bytes()
                patch, decoy = self.swap_after_read(tree, name)
                with patch:
                    try:
                        result = self.run_import()
                    except imp.ImportRefused:
                        result = None
                if result is not None:
                    copied = (self.root / EVIDENCE / "real-records-20261217" / name).read_bytes()
                    self.assertEqual(copied, validated)
                    self.assertNotEqual(copied, decoy.read_bytes())
                    shutil.rmtree(self.root / EVIDENCE / "real-records-20261217")
                (tree / name).unlink()
                (tree / name).write_bytes(validated)
                os.chmod(tree / name, 0o644)

    def test_a_swap_between_the_listing_and_the_open_is_refused(self):
        tree = self.publish()
        name = "manifest.json"
        decoy = self.base / "decoy"
        decoy.write_bytes((tree / name).read_bytes())
        real = imp._open_file

        def opening(dir_fd, entry):
            if entry == name:
                (tree / name).unlink()
                (tree / name).symlink_to(decoy)
            return real(dir_fd, entry)
        with mock.patch.object(imp, "_open_file", opening):
            self.refused("source-unsafe")

    def test_the_full_name_and_the_host_name_are_screened_too(self):
        entry = mock.Mock(pw_name="opacct", pw_dir="/Users/opacct", pw_gecos="Ada Lovelace,Room 1,,")
        with mock.patch.object(imp.pwd, "getpwuid", return_value=entry), \
                mock.patch.object(imp.socket, "gethostname", return_value="hostbox.example.net"):
            self.assertEqual(imp._own_operator(), ("opacct", "/Users/opacct", "Ada Lovelace", "hostbox.example.net",
                                                   "hostbox"))
            for needle in ("Ada Lovelace", "hostbox.example.net", "hostbox"):
                with self.subTest(needle=needle):
                    tree = self.publish() if not (self.published / f"records-{ATTEMPT}").exists() else \
                        self.published / f"records-{ATTEMPT}"
                    original = json.loads((tree / "manifest.json").read_bytes())
                    # the manifest only admits name-shaped keys, so a full name is carried without its space
                    carrier = needle.replace(" ", "")
                    self.manifest(tree, skipped={carrier: 1})
                    self.refused("personal-data-found", operator=(carrier,) if carrier != needle else None)
                    self.manifest(tree, skipped=original["skipped"])
            short = mock.Mock(pw_name="opacct", pw_dir="/Users/opacct", pw_gecos="Al,,,")
        with mock.patch.object(imp.pwd, "getpwuid", return_value=short), \
                mock.patch.object(imp.socket, "gethostname", return_value="hb"):
            self.assertEqual(imp._own_operator()[2:], ("", "", ""))

    def test_a_capture_script_that_drifted(self):
        tree = self.publish()
        self.manifest(tree, captureScriptSha256="0" * 64)
        self.refused("capture-script-drift")

    def test_the_operator_account_or_home_in_any_byte(self):
        tree = self.publish()
        for needle in (OPERATOR[0], OPERATOR[1]):
            with self.subTest(needle=needle):
                original = json.loads((tree / "manifest.json").read_bytes())
                self.manifest(tree, skipped={**original["skipped"], needle.replace("/", ""): 1})
                self.refused("personal-data-found")
                self.manifest(tree, skipped=original["skipped"])

    def test_an_existing_destination_is_never_overwritten(self):
        self.publish()
        (self.root / EVIDENCE / "real-records-20261217").mkdir()
        with self.assertRaises(imp.ImportRefused) as ctx:
            self.run_import()
        self.assertEqual(ctx.exception.code, "destination-exists")
        self.assertEqual(list((self.root / EVIDENCE / "real-records-20261217").iterdir()), [])


if __name__ == "__main__":
    unittest.main()
