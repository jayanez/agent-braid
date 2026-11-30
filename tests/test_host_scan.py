# SPDX-License-Identifier: AGPL-3.0-only
"""SPEC-087 T002: the host scan finds literal host collections and classifies them against the plan.

Structural checks of ``scripts/host_scan.py``; they do not run a host. The tree test pins the plan's
count (34 site and 29 exception collections) and fails on any unclassified collection.
"""
import functools
import hashlib
import json
from pathlib import Path
import unittest

from scripts import host_scan

ROOT = Path(__file__).resolve().parents[1]


@functools.cache
def tree():
    return tuple(host_scan.scan(ROOT))


class ScanSourceTest(unittest.TestCase):
    def test_finds_each_collection_kind(self):
        source = (
            "from typing import Literal\n"
            "A = ('codex', 'claude')\n"
            "B = ['claude-code', 'opencode']\n"
            "C = {'codex', 'claude-code'}\n"
            "D = {'claude': 1, 'codex': 2}\n"
            "Host = Literal['codex', 'claude']\n"
            "def f(x):\n    return x in ('claude-code', 'opencode')\n"
        )
        found = host_scan.scan_source(source, "m.py")
        self.assertEqual([(item.kind, item.values) for item in found], [
            ("tuple", ("codex", "claude")), ("list", ("claude-code", "opencode")), ("set", ("codex", "claude-code")),
            ("dict", ("claude", "codex")), ("tuple", ("codex", "claude")), ("tuple", ("claude-code", "opencode")),
        ])
        self.assertEqual([item.context for item in found], ["A", "B", "C", "D", "Host", "f"])

    def test_ignores_single_hosts_values_and_other_strings(self):
        source = ("A = ('codex',)\nB = {'x': 'codex', 'y': 'claude'}\nC = ('codex', 'other', 'braid')\n"
                  "D = ('Codex', 'CLAUDE')\n")
        self.assertEqual(host_scan.scan_source(source, "m.py"), [])

    def test_call_keyword_names_the_context(self):
        source = "def add(p):\n    p.add_argument('--host', choices=('codex', 'claude', 'opencode'))\n"
        [item] = host_scan.scan_source(source, "m.py")
        self.assertEqual(item.context, "add:choices")


class ClassifyTest(unittest.TestCase):
    def test_tree_matches_the_plan(self):
        result = host_scan.classify(list(tree()))
        self.assertEqual(result["unclassified"], [])
        self.assertEqual(result["missing"], [])
        self.assertEqual(len(result["sites"]), 34)
        self.assertEqual(len(result["exceptions"]), 29)
        self.assertEqual({item.path for item in result["exceptions"]}, set(host_scan.EXCEPTIONS))

    def test_loose_list_is_unclassified(self):
        # Mutation control (REQ-010): a new loose list in a site file or a new file is reported.
        extra = host_scan.scan_source("X = ('codex', 'claude-code')\n", "agent_braid/new_module.py")
        extra += host_scan.scan_source("Y = ('claude', 'codex')\n", "agent_braid/view_cli.py")
        result = host_scan.classify(list(tree()) + extra)
        self.assertEqual([(item.path, item.values) for item in result["unclassified"]], [
            ("agent_braid/new_module.py", ("codex", "claude-code")), ("agent_braid/view_cli.py", ("claude", "codex"))])

    def test_changed_site_values_are_unclassified_and_the_site_missing(self):
        collections = [item for item in list(tree()) if item.path != "agent_braid/view_cli.py"]
        collections += host_scan.scan_source("HOSTS = ('claude', 'codex', 'opencode')\n", "agent_braid/view_cli.py")
        result = host_scan.classify(collections)
        self.assertEqual([item.path for item in result["unclassified"]], ["agent_braid/view_cli.py"])
        self.assertEqual([site.site for site in result["missing"]], [25])

    def test_owner_modules_are_not_scanned(self):
        paths = {item.path for item in list(tree())}
        self.assertFalse(paths & set(host_scan.OWNERS))


class DeriveTest(unittest.TestCase):
    def setUp(self):
        self.matched = host_scan.classify(list(tree()))["sites"]

    def test_capabilities_equal_the_plan_table(self):
        derived = host_scan.derive_capabilities(self.matched)
        self.assertEqual({name: (tuple(row["members"]), tuple(row["storedSpelling"])) for name, row in derived.items()},
                         host_scan.CAPABILITIES)

    def _mutate(self, path, values):
        return [(host_scan.Collection(item.path, item.line, item.kind, item.context, values)
                 if item.path == path else item, site) for item, site in self.matched]

    def test_order_change_at_an_ordered_site_fails(self):
        with self.assertRaisesRegex(host_scan.ScanError, "viewer-hosts.*order"):
            host_scan.derive_capabilities(self._mutate("agent_braid/view_cli.py", ("codex", "claude")))

    def test_order_change_at_a_membership_site_passes(self):
        derived = host_scan.derive_capabilities(self._mutate("agent_braid/tooling_hosts.py", ("claude-code", "codex")))
        self.assertEqual(derived["tooling-measurement"]["members"], ["codex", "claude-code"])

    def test_spelling_change_fails(self):
        with self.assertRaisesRegex(host_scan.ScanError, "viewer-hosts.*spelling"):
            host_scan.derive_capabilities(self._mutate("agent_braid/view_cli.py", ("claude-code", "codex")))

    def test_added_member_fails(self):
        with self.assertRaisesRegex(host_scan.ScanError, "harness-gated.*members"):
            host_scan.derive_capabilities(self._mutate("agent_braid/harness_hosts.py", ("claude", "codex", "opencode")))

    def test_surfaces_follow_the_plan_spelling(self):
        surfaces = host_scan.derive_surfaces(host_scan.derive_capabilities(self.matched))
        claude = {name: row["storedSpelling"]["claude-code"] for name, row in surfaces.items()}
        self.assertEqual(claude, {"plugin-assets": "claude", "tooling": "claude-code", "host-events": "claude",
                                  "lightning": "claude-code", "harness": "claude", "viewer": "claude"})


class BaselineRecordTest(unittest.TestCase):
    def test_recorded_baseline_matches_the_plan_and_hosts_json(self):
        record = json.loads((ROOT / "specs/087-host-registry/evidence/t002-baseline.json").read_text(encoding="utf-8"))
        self.assertEqual(record["schema"], host_scan.SCHEMA)
        self.assertEqual(record["scan"]["unclassified"], 0)
        self.assertEqual((record["scan"]["siteCollections"], record["scan"]["exceptionCollections"]), (34, 29))
        self.assertEqual({name: (tuple(row["members"]), tuple(row["storedSpelling"]))
                          for name, row in record["capabilities"].items()}, host_scan.CAPABILITIES)
        hosts_json = (ROOT / host_scan.HOSTS_JSON).read_bytes()
        self.assertEqual(record["hostsJson"]["sha256"], hashlib.sha256(hosts_json).hexdigest())

class CompareTest(unittest.TestCase):
    def setUp(self):
        self.record = json.loads((ROOT / "specs/087-host-registry/evidence/t002-baseline.json").read_text(encoding="utf-8"))

    def _changed(self, fixture, **fields):
        after = json.loads(json.dumps(self.record))
        row = next(row for row in after["fixtures"] if row["id"] == fixture)
        row.update(fields)
        return host_scan.compare(self.record, after)

    def test_identical_records(self):
        result = host_scan.compare(self.record, self.record)
        self.assertEqual((result["identical"], result["differences"], result["argparseExempt"]), (True, [], []))

    def test_output_bytes_change_is_reported(self):
        result = self._changed("tooling-configure-claude", stdoutSha256="0" * 64)
        self.assertEqual(result["differences"], ["fixture tooling-configure-claude: stdoutSha256"])

    def test_argparse_text_change_is_exempt_but_exit_change_is_not(self):
        result = self._changed("view-env-help", stderrSha256="0" * 64)
        self.assertTrue(result["identical"])
        self.assertEqual(result["argparseExempt"], ["fixture view-env-help: argparse text"])
        self.assertFalse(self._changed("view-env-bogus", exit=0)["identical"])
        self.assertFalse(self._changed("view-env-claude", stderrSha256="0" * 64)["identical"])

    def test_alias_accepted_only_with_the_canonical_output(self):
        # REQ-004: after normalization, --host claude-code must print exactly what --host claude printed.
        claude = next(row for row in self.record["fixtures"] if row["id"] == "view-env-claude")
        same = {field: claude[field] for field in ("exit", "stdoutSha256", "stderrSha256")}
        result = self._changed("view-env-claude-code", **same)
        self.assertEqual((result["identical"], result["aliasAccepted"]),
                         (True, ["fixture view-env-claude-code: same output as view-env-claude"]))
        self.assertFalse(self._changed("view-env-claude-code", **{**same, "stdoutSha256": "0" * 64})["identical"])

    def test_spelling_change_is_reported(self):
        after = json.loads(json.dumps(self.record))
        after["surfaces"]["viewer"]["storedSpelling"]["claude-code"] = "claude-code"
        self.assertEqual(host_scan.compare(self.record, after)["differences"], ["surfaces"])


if __name__ == "__main__":
    unittest.main()
