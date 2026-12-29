# SPDX-License-Identifier: AGPL-3.0-only
"""The labels of the release commit of the beta are where scripts/try_release_commit.py looks for them.

The trial itself is run by hand, as docs/tooling/RELEASE_RUNBOOK.md says: it runs other tests.
"""
import contextlib
import io
from pathlib import Path
import re
import subprocess
import tempfile
import unittest
from unittest import mock

from agent_braid import __version__
from scripts import try_release_commit as module
from scripts.build_native_plugin import VERSION

ROOT = Path(__file__).resolve().parents[1]
MATRIX = ROOT / "docs/development/plans/alpha-exit-matrix-20261222.md"


class ReleaseCommitTests(unittest.TestCase):
    def test_the_list_is_the_one_of_the_matrix(self):
        rows = re.search(r"\| Location \| Label today \|\n(.*?)\n\n", MATRIX.read_text(encoding="utf-8"), re.S).group(1)
        named = set(re.findall(r"`([\w./-]+\.(?:md|toml|py)):", rows))
        tests = {name for name in module.FILES if name.startswith("tests/")}
        self.assertEqual(module.FILES - tests, named)
        self.assertLessEqual({name for name, _, _ in module.LABELS}, module.FILES)

    def test_only_a_listed_file_may_be_edited_and_only_the_notes_and_the_record_may_be_new(self):
        allowed = ["M\tREADME.md", "A\tdocs/tooling/RELEASE_NOTES_BETA1.md", "A\tdocs/releases/records/BETA1.json"]
        others = ["A\tSECURITY.md", "A\tdocs/tooling/RELEASE_NOTES_BETA1.md/x", "D\tSECURITY.md", "D\tdocs/releases/records/M1.json",
                  "M\tdocs/pilot/GUIDE.md", "M\tdocs/releases/records/M1.json", "M\tdocs/tooling/RELEASE_NOTES_ALPHA10.md", "T\tREADME.md"]
        self.assertEqual(module.outside(allowed + others), others)

    @unittest.skipIf("beta" in VERSION, "the labels are changed")
    def test_every_label_is_there_once(self):
        texts = module.edited(ROOT, "9.9.9-beta.9", "9.9.9b9")
        self.assertIn("VERSION = '9.9.9-beta.9'\n", texts["scripts/build_native_plugin.py"])
        self.assertIn('version = "9.9.9b9"\n', texts["pyproject.toml"])
        for name, text in texts.items():
            self.assertNotRegex(text, rf"research-alpha engineering|{re.escape(__version__)}\b", name)
        with mock.patch.object(module, "LABELS", (("README.md", "not there", None),)), self.assertRaisesRegex(module.Refused, "0 times"):
            module.edited(ROOT, "9.9.9-beta.9", "9.9.9b9")

    @unittest.skipIf("beta" in VERSION, "a text may name the published version, and the trial has its own check")
    def test_no_other_file_names_the_version_of_the_package(self):
        """Say "the version of the source tree" instead, or add the file to the list only when the matrix has it."""
        if not (ROOT / ".git").exists():
            self.skipTest("not a checkout")
        self.assertEqual(module.naming(ROOT, __version__), [])

    def test_a_forbidden_change_and_a_bound_file_are_found(self):
        with tempfile.TemporaryDirectory() as directory, mock.patch.object(module, "ROOT", Path(directory)):
            root = Path(directory)
            subprocess.run(["git", "init", "-q", directory], check=True)

            def commit(**files):
                for name, text in files.items():
                    (root / f"{name}.md").write_text(text)
                module.git(root, "add", "-A")
                module.git(root, "-c", "commit.gpgSign=false", "commit", "-q", "-m", "x")
                return module.git(root, "rev-parse", "HEAD").strip()
            first = commit(README="a\n", GUIDE="a\n")
            second = commit(README="b\n")
            third = commit(GUIDE="b\n", record="87428fc522803d31065e7bce3cf03fe475096631e5e07bbd7a0fde60c4cf25c7\n")
            for pair, code in (((first, second), 0), ((first, third), 1)):
                with contextlib.redirect_stdout(io.StringIO()) as out:
                    self.assertEqual(module.main(["--compare", *pair]), code)
            self.assertIn("PROBLEM not allowed: M\tGUIDE.md\n", out.getvalue())
            commit(notes="0.1.0-alpha.1\n0.1.0-alpha.10\nResearch alpha\nx0.1.0-alpha.1.\n")
            self.assertEqual(module.naming(root, "0.1.0-alpha.1"), ["notes.md:1:0.1.0-alpha.1", "notes.md:4:x0.1.0-alpha.1."])
            self.assertEqual(module.naming(root, "0.1.0-alpha.10", "research[ -]alpha"), ["notes.md:2:0.1.0-alpha.10", "notes.md:3:Research alpha"])
            self.assertEqual(module.bound(root, second, ["README.md"]), [])
            self.assertEqual(module.bound(root, first, ["README.md"]), ["record.md has the SHA-256 of README.md"])

    def test_an_old_record_and_a_listed_file_cannot_go_away(self):
        notes, old, new = "docs/tooling/RELEASE_NOTES_ALPHA10.md", "docs/releases/records/M1.json", "docs/releases/records/BETA1.json"
        with tempfile.TemporaryDirectory() as directory, mock.patch.object(module, "ROOT", Path(directory)):
            root = Path(directory)
            subprocess.run(["git", "init", "-q", directory], check=True)
            for name in (notes, old, "SECURITY.md"):
                (root / name).parent.mkdir(parents=True, exist_ok=True)
                (root / name).write_text(f"{name}\n")
            module.git(root, "add", "-A")
            module.git(root, "-c", "commit.gpgSign=false", "commit", "-q", "-m", "candidate")
            (root / notes).write_text("other\n")
            (root / old).rename(root / new)
            (root / "SECURITY.md").unlink()
            module.git(root, "add", "-A")
            module.git(root, "-c", "commit.gpgSign=false", "commit", "-q", "-m", "release")
            with contextlib.redirect_stdout(io.StringIO()) as out:
                self.assertEqual(module.main(["--compare", "HEAD~1", "HEAD"]), 1)
        for change in (f"M\t{notes}", f"D\t{old}", "D\tSECURITY.md"):
            self.assertIn(f"PROBLEM not allowed: {change}\n", out.getvalue())
        self.assertIn("4 files changed, 3 not allowed\n", out.getvalue())


if __name__ == "__main__":
    unittest.main()
