# SPDX-License-Identifier: AGPL-3.0-only
"""The SPEC-041 T008 side-effect snapshot detects content, structure and mode changes."""
import contextlib
import importlib.util
import io
import json
import os
from pathlib import Path
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / "specs/041-ai-tooling-skills/evidence/snapshot_side_effects.py"
_spec = importlib.util.spec_from_file_location("snapshot_side_effects", SCRIPT)
snap = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(snap)


class SnapshotSideEffectsTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name).resolve()
        self.root = self.base / "root"
        (self.root / "sub").mkdir(parents=True)
        (self.root / "a.txt").write_text("one\n")
        (self.root / "sub" / "b.txt").write_text("two\n")
        self.count = 0

    def run_cli(self, *argv):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
            code = snap.main(list(argv))
        return code, out.getvalue()

    def take(self, *extra, root=None):
        self.count += 1
        path = self.base / ("snap%d.json" % self.count)
        code, _ = self.run_cli("snap", "--root", "r=" + str(root or self.root), "--list",
                               "--out", str(path), *extra)
        self.assertEqual(0, code)
        return str(path)

    def diff(self, before, after):
        code, text = self.run_cli("diff", before, after)
        return code, json.loads(text)

    def test_identical_snapshots_exit_zero(self):
        code, report = self.diff(self.take(), self.take())
        self.assertEqual(0, code)
        self.assertEqual({}, report["changedRoots"])

    def test_file_content_change_is_detected(self):
        before = self.take()
        (self.root / "a.txt").write_text("changed\n")
        code, report = self.diff(before, self.take())
        self.assertEqual(1, code)
        self.assertIn("r", report["changedRoots"])

    def test_new_empty_directory_is_detected(self):
        before = self.take()
        (self.root / "empty").mkdir()
        code, report = self.diff(before, self.take())
        self.assertEqual(1, code)
        self.assertEqual(["empty"], report["changedRoots"]["r"]["added"])

    def test_mode_change_is_detected(self):
        before = self.take()
        os.chmod(self.root / "a.txt", 0o600 if (self.root / "a.txt").stat().st_mode & 0o077 else 0o644)
        code, _ = self.diff(before, self.take())
        self.assertEqual(1, code)

    def test_missing_required_root_fails_even_when_both_absent(self):
        absent = self.base / "absent"
        code, report = self.diff(self.take(root=absent), self.take(root=absent))
        self.assertEqual(2, code)
        self.assertEqual(["r absent in A", "r absent in B"], report["missingRequiredRoots"])

    def test_optional_absent_root_is_unchanged(self):
        absent = self.base / "absent"
        code, _ = self.diff(self.take("--optional", "r", root=absent),
                            self.take("--optional", "r", root=absent))
        self.assertEqual(0, code)

    def test_file_root_is_hashed(self):
        target = self.root / "a.txt"
        before = self.take(root=target)
        target.write_text("other\n")
        after = self.take(root=target)
        with open(before, encoding="utf-8") as stream:
            self.assertEqual("file", json.load(stream)["roots"]["r"]["kind"])
        self.assertEqual(1, self.diff(before, after)[0])

    def test_symlink_root_is_refused_and_reported(self):
        link = self.base / "link"
        link.symlink_to(self.root)
        with open(self.take(root=link), encoding="utf-8") as stream:
            entry = json.load(stream)["roots"]["r"]
        self.assertEqual({"present": False, "symlinkRoot": True},
                         {k: entry[k] for k in ("present", "symlinkRoot")})

    @unittest.skipIf(os.name != "posix" or os.geteuid() == 0, "needs a non-root POSIX user")
    def test_unreadable_directory_is_counted(self):
        locked = self.root / "locked"
        locked.mkdir()
        os.chmod(locked, 0)
        self.addCleanup(os.chmod, locked, 0o700)
        before = self.take()
        with open(before, encoding="utf-8") as stream:
            self.assertEqual(1, json.load(stream)["roots"]["r"]["unreadable"])
        code, report = self.diff(before, self.take())
        self.assertEqual(2, code)
        self.assertIn("r has unreadable entries in A", report["missingRequiredRoots"])

    def test_exclude_skips_matching_paths(self):
        before = self.take("--exclude", "r:sub/*")
        (self.root / "sub" / "b.txt").write_text("changed\n")
        code, _ = self.diff(before, self.take("--exclude", "r:sub/*"))
        self.assertEqual(0, code)
        with open(before, encoding="utf-8") as stream:
            self.assertNotIn("sub/b.txt", json.load(stream)["roots"]["r"]["relativePaths"])

    def test_excluded_directory_is_not_listed(self):
        with open(self.take("--exclude", "r:sub"), encoding="utf-8") as stream:
            paths = json.load(stream)["roots"]["r"]["relativePaths"]
        self.assertNotIn("sub", paths)
        self.assertNotIn("sub/b.txt", paths)

    def test_symlink_inside_root_is_hashed_by_target_not_followed(self):
        link = self.root / "link"
        link.symlink_to("a.txt")
        before = self.take()
        with open(before, encoding="utf-8") as stream:
            entry = json.load(stream)["roots"]["r"]
        self.assertEqual((1, 2), (entry["symlinks"], entry["files"]))
        link.unlink()
        link.symlink_to("sub/b.txt")
        self.assertEqual(1, self.diff(before, self.take())[0])

    def test_out_refuses_to_overwrite(self):
        path = self.base / "fixed.json"
        args = ("snap", "--root", "r=" + str(self.root), "--out", str(path))
        self.assertEqual(0, self.run_cli(*args)[0])
        first = path.read_text(encoding="utf-8")
        self.assertEqual(2, self.run_cli(*args)[0])
        self.assertEqual(first, path.read_text(encoding="utf-8"))

    @unittest.skipIf(os.name != "posix", "needs POSIX FIFOs")
    def test_fifo_is_labelled_special_and_not_opened(self):
        os.mkfifo(self.root / "pipe")
        with open(self.take(), encoding="utf-8") as stream:
            entry = json.load(stream)["roots"]["r"]
        self.assertEqual(1, entry["special"])
        self.assertEqual(2, entry["files"])

    def test_bytes_count_only_hashed_files(self):
        with open(self.take(), encoding="utf-8") as stream:
            self.assertEqual(8, json.load(stream)["roots"]["r"]["bytes"])

    def test_schema_mismatch_fails(self):
        before = self.take()
        bad = self.base / "old.json"
        with open(before, encoding="utf-8") as stream:
            data = json.load(stream)
        data["schema"] = "agent-braid-side-effect-snapshot/v1"
        bad.write_text(json.dumps(data), encoding="utf-8")
        self.assertEqual(2, self.run_cli("diff", before, str(bad))[0])


if __name__ == "__main__":
    unittest.main()
