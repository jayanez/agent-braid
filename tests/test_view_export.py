# SPDX-License-Identifier: AGPL-3.0-only
"""SPEC-061 T021 (REQ-008 / SC-008, procedure_008): explicit local replay export."""
from __future__ import annotations

import json
import os
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from agent_braid import view_export
from agent_braid.view_loom import DATA_SPECS_BY_VERSION, TEXT, parse_stream
from agent_braid.view_store import LoomStore
from agent_braid.view_serve import load_replay
from tests.test_view_cli import invoke

ROOT = Path(__file__).resolve().parents[1]
CORPUS = ROOT / "tests/fixtures/view/loom/valid-corpus.jsonl"
SEEDS = ("cc -isystem/Users/alice/PrivateSDK/include",
         "C:\\[Clients]\\Customer Acquisition Plan.md", '"/Users/alice/My Project/"Customer\\ Acquisition\\ Plan.md',
         '"/Users/alice/O\'Brien Project/plan.md"', "/Users/alice/My Project/Customer Acquisition Plan.md",
         "/Users/alice/private/plan.md", "~/notes/secret.txt", "C:\\Users\\bob\\x.json", "\\\\server\\share\\y",
         "see /var/tmp/z.log here")


def _is_text(spec):
    return spec == TEXT or spec in (("null", TEXT), ("optional", TEXT))


def seeded_corpus() -> bytes:
    """The valid corpus with absolute paths seeded into every free-text field of every event."""
    events = [json.loads(line) for line in CORPUS.read_text(encoding="utf-8").splitlines()]
    seeded = 0
    for event in events:
        specs = DATA_SPECS_BY_VERSION[event["schemaVersion"]][event["kind"]] or {}
        for name, spec in specs.items():
            seed = SEEDS[seeded % len(SEEDS)]
            if _is_text(spec) and name in event["data"]:
                event["data"][name] = f"{event['data'][name] or ''} {seed}".strip()
                seeded += 1
            elif spec[0] == "list" and spec[1] == TEXT and name in event["data"]:
                event["data"][name] = [*event["data"][name], seed][: spec[2]]
                seeded += 1
    assert seeded >= len(SEEDS), seeded  # every seed lands in at least one field
    return "".join(json.dumps(event) + "\n" for event in events).encode("utf-8")


class ExportCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name).resolve()
        self.base.chmod(0o700)
        self.out = self.base / "out"
        self.out.mkdir(mode=0o700)
        self.source = self.base / "replay.jsonl"
        self.source.write_bytes(seeded_corpus())

    def export(self, destination):
        return invoke("view", "export", "--from", str(self.source), "--to", str(destination))


class ExportTests(ExportCase):
    def test_two_exports_are_byte_identical_private_and_free_of_effort_and_paths(self):
        first, second = self.out / "a.jsonl", self.out / "b.jsonl"
        for target in (first, second):
            code, out, err = self.export(target)
            self.assertEqual((code, err), (0, ""))
            self.assertIn("omitted 2 effort events", out)
        self.assertEqual(first.read_bytes(), second.read_bytes())
        for target in (first, second):
            self.assertEqual(stat.S_IMODE(target.stat().st_mode), 0o600)
        text = first.read_text(encoding="utf-8")
        events = parse_stream(first.read_bytes())
        self.assertNotIn("effort.sample", {event["kind"] for event in events})
        for seed in ("/Users/alice", "~/notes", "C:\\", "\\\\server", "/var/tmp", "Acquisition", "Brien", "Clients", "PrivateSDK"):
            self.assertNotIn(seed, text)
            self.assertNotIn(json.dumps(seed)[1:-1], text)
        self.assertIn(view_export.PATH_MARKER, text)

    def test_permitted_source_references_and_hashes_are_kept(self):
        target = self.out / "a.jsonl"
        self.assertEqual(self.export(target)[0], 0)
        original = {event["seq"]: event["source"] for event in parse_stream(self.source.read_bytes())}
        exported = parse_stream(target.read_bytes())
        self.assertTrue(any(event["source"]["evidenceRef"] for event in exported))
        for event in exported:
            self.assertEqual(event["source"], original[event["seq"]])

    def test_the_export_round_trips_through_loom(self):
        target = self.out / "a.jsonl"
        self.assertEqual(self.export(target)[0], 0)
        store = LoomStore()
        self.assertEqual(load_replay(store, target.read_bytes()), len(parse_stream(target.read_bytes())))
        self.assertEqual(invoke("view", "validate", str(target))[0], 0)
        self.assertEqual(view_export.export_bytes(target.read_bytes())[0], target.read_bytes())

    def test_relative_paths_in_text_are_kept(self):
        self.assertEqual(view_export.redact("see runs/a.json and ./b"), "see runs/a.json and ./b")
        self.assertEqual(view_export.redact(["/etc/x", {"k": "a ~/y b"}, 3]), ["<path>", {"k": "a <path>"}, 3])

    def test_option_quoted_and_spaced_paths_leave_no_part_behind(self):
        cases = {
            "cc -I/Users/alice/private/include -o out": "cc -I<path>",
            "cc -isystem/Users/alice/PrivateSDK/include -o out": "cc -isystem<path>",
            "--include=/Users/alice/x and -L C:\\Users\\bob\\lib": "--include=<path>",
            'open "/Users/alice/My Project/plan file.md" now': "open <path>",
            "open '~/My Notes/a b.txt'": "open <path>",
            "see /Users/alice/My Project/plan.md and runs/a.json": "see <path>",
            "label /Users/alice/My Project/Customer Acquisition Plan.md": "label <path>",
            'open "/Users/alice/O\'Brien Project/plan.md" now': "open <path>",
            "C:\\[Clients]\\Customer Acquisition Plan.md": "<path>",
            'cp "/Users/alice/My Project/"Customer\\ Acquisition\\ Plan.md .': "cp <path>",
            "first /Users/alice/a b\nsecond line": "first <path>\nsecond line",
            "and/or a / b": "and/or a / b",
        }
        for text, expected in cases.items():
            with self.subTest(text=text):
                self.assertEqual(view_export.redact(text), expected)
                self.assertNotIn("alice", view_export.redact(text))

    def test_live_only_tool_durations_are_not_exported(self):
        events = [json.loads(line) for line in CORPUS.read_text(encoding="utf-8").splitlines()]
        update = next(event for event in events if event["kind"] == "strand.update")
        update["schemaVersion"] = "agent-braid-loom/v0.2"
        update["data"]["toolDurationMs"] = 1234
        self.source.write_bytes("".join(json.dumps(event) + "\n" for event in events).encode("utf-8"))
        self.assertEqual(self.export(self.out / "x.jsonl")[0], 0)
        exported = (self.out / "x.jsonl").read_bytes()
        self.assertNotIn(b"toolDurationMs", exported)
        self.assertTrue(any(event["schemaVersion"].endswith("v0.2") for event in parse_stream(exported)))


class RefusalTests(ExportCase):
    def assert_refused(self, destination, *, code=2, before=None):
        snapshot = before() if before else None
        result = self.export(destination)
        self.assertEqual(result[0], code, result)
        self.assertTrue(result[2].startswith("view export: "), result[2])
        if before:
            self.assertEqual(before(), snapshot)
        return result

    def test_an_existing_destination_is_left_untouched(self):
        existing = self.out / "existing.jsonl"
        existing.write_bytes(b"keep")
        self.assert_refused(existing, before=lambda: (existing.read_bytes(), existing.stat().st_mtime_ns))

    def test_a_symbolic_link_is_refused_and_not_followed(self):
        victim = self.out / "victim.txt"
        victim.write_bytes(b"keep")
        link = self.out / "link.jsonl"
        link.symlink_to(victim)
        self.assert_refused(link, before=lambda: (victim.read_bytes(), os.readlink(link)))
        dangling = self.out / "dangling.jsonl"
        dangling.symlink_to(self.out / "nowhere.jsonl")
        self.assert_refused(dangling)
        self.assertFalse((self.out / "nowhere.jsonl").exists())

    def test_a_destination_inside_a_git_repository_is_refused(self):
        repo = self.base / "repo"
        (repo / "nested").mkdir(parents=True, mode=0o700)
        repo.chmod(0o700)
        subprocess.run(["git", "init", "-q", str(repo)], check=True)
        for target in (repo / "x.jsonl", repo / "nested" / "x.jsonl"):
            self.assert_refused(target)
            self.assertFalse(target.exists())

    def test_a_destination_inside_a_bare_repository_is_refused(self):
        bare = self.base / "bare.git"
        subprocess.run(["git", "init", "-q", "--bare", str(bare)], check=True)
        bare.chmod(0o700)
        for target in (bare / "x.jsonl", bare / "refs" / "x.jsonl"):
            (target.parent).chmod(0o700)
            self.assert_refused(target)
            self.assertFalse(target.exists())

    def test_a_parent_reached_through_a_symbolic_link_is_refused(self):
        link = self.base / "linked"
        link.symlink_to(self.out, target_is_directory=True)
        self.assert_refused(link / "x.jsonl")
        self.assertFalse((self.out / "x.jsonl").exists())
        self.assert_refused(self.out / ".." / "out" / "y.jsonl")
        self.assertFalse((self.out / "y.jsonl").exists())

    def test_a_group_or_world_readable_parent_is_refused(self):
        for mode in (0o750, 0o705, 0o770):
            shared = self.base / f"shared-{mode:o}"
            shared.mkdir()
            shared.chmod(mode)
            self.assert_refused(shared / "x.jsonl")
            self.assertEqual(list(shared.iterdir()), [])

    @unittest.skipUnless(sys.platform == "darwin", "access lists of macOS")
    def test_a_parent_that_an_access_list_opens_to_others_is_refused(self):
        subprocess.run(["chmod", "+a", "everyone allow list,search,file_inherit", self.out], check=True)
        self.assert_refused(self.out / "x.jsonl")
        self.assertEqual(list(self.out.iterdir()), [])

    def test_a_missing_parent_or_a_directory_name_is_refused(self):
        self.assert_refused(self.out / "missing" / "x.jsonl")
        self.assertFalse((self.out / "missing").exists())
        self.assert_refused(self.out)

    def test_an_invalid_replay_fails_before_creating_a_destination(self):
        self.source.write_bytes(self.source.read_bytes() + b"{not json}\n")
        target = self.out / "a.jsonl"
        self.assert_refused(target, code=1)
        self.assertFalse(target.exists())

    def test_an_unreadable_source_is_refused(self):
        link = self.base / "link-source.jsonl"
        link.symlink_to(self.source)
        code, _, err = invoke("view", "export", "--from", str(link), "--to", str(self.out / "a.jsonl"))
        self.assertEqual(code, 2)
        self.assertFalse((self.out / "a.jsonl").exists())


if __name__ == "__main__":
    unittest.main()
