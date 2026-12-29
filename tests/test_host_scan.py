# SPDX-License-Identifier: AGPL-3.0-only
"""SPEC-087 T002: the host scan finds literal host collections and classifies them against the plan.

Structural checks of ``scripts/host_scan.py``; they do not run a host. The tree test pins the plan's
count (34 site and 29 exception collections) and fails on any unclassified collection. Each mutation
control changes one input and expects the scan, the derivation or the comparison to report it.
"""
import contextlib
import copy
import functools
import hashlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest import mock

from scripts import host_scan

ROOT = Path(__file__).resolve().parents[1]
EVIDENCE = ROOT / "specs" / "087-host-registry" / "evidence"


@functools.cache
def tree():
    return tuple(host_scan.scan(ROOT))


def baseline_tree():
    """The collections of the tree the T002 baseline recorded (site and exception files)."""
    value = _record("t002-baseline.json")
    rows = value["sites"] + [row for entry in value["exceptions"].values() for row in entry["collections"]]
    return tuple(host_scan.Collection(row["path"], row["line"], row["kind"], row["context"], tuple(row["values"]),
                                      tuple(row.get("extra", ()))) for row in rows)


@functools.cache
def _record(name):
    return json.loads((EVIDENCE / name).read_text(encoding="utf-8"))


def record():
    return copy.deepcopy(_record("t002-baseline.json"))


def found(source, path="m.py"):
    return host_scan.scan_source(source, path)[0]


def run_main(*argv):
    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
        return host_scan.main([str(arg) for arg in argv])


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
        items = found(source)
        self.assertEqual([(item.kind, item.values) for item in items], [
            ("tuple", ("codex", "claude")), ("list", ("claude-code", "opencode")), ("set", ("codex", "claude-code")),
            ("dict", ("claude", "codex")), ("tuple", ("codex", "claude")), ("tuple", ("claude-code", "opencode")),
        ])
        self.assertEqual([item.context for item in items], ["A", "B", "C", "D", "Host", "f"])

    def test_ignores_single_hosts_and_other_strings(self):
        source = "A = ('codex',)\nC = ('codex', 'other', 'braid')\nD = ('Codex', 'CLAUDE')\n"
        self.assertEqual(host_scan.scan_source(source, "m.py"), ([], []))

    def test_other_elements_are_kept(self):
        [item] = found("H = ('braid', 'claude', 'codex', EXTRA, *more, 'gemini')\n")
        self.assertEqual((item.values, item.extra), (("claude", "codex"), ("'braid'", "EXTRA", "*more", "'gemini'")))

    def test_dict_values_and_nested_pairs_are_outside_the_definition(self):
        source = "A = {'x': 'codex', 'y': 'claude-code'}\nB = [('codex', 1), ('claude', 2)]\n"
        collections, outside = host_scan.scan_source(source, "m.py")
        self.assertEqual(collections, [])
        self.assertEqual([(item.kind, item.values) for item in outside],
                         [("dict", ("codex", "claude-code")), ("list", ("codex", "claude"))])

    def test_call_keyword_names_the_context(self):
        [item] = found("def add(p):\n    p.add_argument('--host', choices=('codex', 'claude', 'opencode'))\n")
        self.assertEqual(item.context, "add:choices")


class ClassifyTest(unittest.TestCase):
    # Plan sites T005 and T006 replaced with registry queries. Site 5 (held by SPEC-080), 21 (SPEC-080 mutation
    # control reads its literal) and the feature-owned tables (4:dict, 11, 12, 13, 19, 20, 23, 24) remain
    # literal, pinned by tests/test_host_registry_sites.py.
    REPLACED = [(2, "tuple"), (3, "tuple"), (4, "list"), (6, "list"), (7, "set"), (8, "tuple"), (9, "tuple"),
                (10, "set"), (14, "tuple"), (14, "tuple"), (15, "tuple"), (15, "tuple"), (16, "tuple"),
                (17, "tuple"), (18, "tuple"), (22, "tuple"), (22, "tuple"), (25, "tuple"), (26, "tuple")]
    # Sites 14, 15 and 22 have two replaced collections each; site 4 keeps its _PROFILES dict.

    def test_tree_matches_the_plan(self):
        result = host_scan.classify(tree())
        self.assertEqual(result["unclassified"], [])
        self.assertEqual([(site.site, site.kind) for site in result["missing"]], self.REPLACED)
        self.assertEqual(len(result["sites"]), 34 - len(self.REPLACED))
        self.assertEqual(len(result["exceptions"]), 48)  # 29 + 5 in each of the two scripts/spec080_* drivers + 9 in scripts/beta_measurement.py
        self.assertIn(5, {site.site for _, site in result["sites"]})  # deferred: scripts/build_native_plugin.py
        self.assertEqual({item.path for item in result["exceptions"]}, set(host_scan.EXCEPTIONS))

    def test_loose_list_is_unclassified(self):
        # Mutation control (REQ-010): a new loose list in a new file or in a site file is reported.
        extra = found("X = ('codex', 'claude-code')\n", "agent_braid/new_module.py")
        extra += found("Y = ('claude', 'codex')\n", "agent_braid/view_cli.py")
        result = host_scan.classify([*baseline_tree(), *extra])
        self.assertEqual([(item.path, item.values) for item in result["unclassified"]], [
            ("agent_braid/new_module.py", ("codex", "claude-code")), ("agent_braid/view_cli.py", ("claude", "codex"))])

    def _replace(self, path, source):
        collections = [item for item in baseline_tree() if item.path != path] + found(source, path)
        return host_scan.classify(collections)

    def test_changed_site_values_are_unclassified_and_the_site_missing(self):
        result = self._replace("agent_braid/view_cli.py", "HOSTS = ('claude', 'codex', 'opencode')\n")
        self.assertEqual([item.path for item in result["unclassified"]], ["agent_braid/view_cli.py"])
        self.assertEqual([site.site for site in result["missing"]], [25])

    def test_new_host_name_at_a_site_is_reported(self):
        # Mutation control (procedure_007): a host the scan does not know still breaks the site match.
        for source in ("GATED_HOSTS = ('claude', 'codex', 'gemini')\n", "GATED_HOSTS = ('claude', 'codex', EXTRA)\n",
                       "GATED_HOSTS = ('claude', 'codex', *MORE)\n"):
            result = self._replace("agent_braid/harness_hosts.py", source)
            self.assertEqual([site.site for site in result["missing"]], [21], source)
            self.assertEqual(len(result["unclassified"]), 1, source)

    def test_viewer_labels_must_stay(self):
        result = self._replace("agent_braid/view_loom.py", "HOSTS = ('claude', 'codex', 'other')\n")
        self.assertEqual([site.site for site in result["missing"]], [26])

    def test_recorded_tree_matches_the_plan(self):
        result = host_scan.classify(baseline_tree())
        self.assertEqual((len(result["sites"]), len(result["exceptions"]), result["unclassified"], result["missing"]),
                         (34, 29, [], []))

    def test_owner_modules_are_not_scanned(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for path in (*host_scan.OWNERS, "agent_braid/loose.py"):
                (root / path).parent.mkdir(parents=True, exist_ok=True)
                (root / path).write_text("X = ('codex', 'claude-code')\n", encoding="utf-8")
            self.assertEqual([item.path for item in host_scan.scan(root)], ["agent_braid/loose.py"])


class DeriveTest(unittest.TestCase):
    def setUp(self):
        self.matched = host_scan.classify(baseline_tree())["sites"]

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

    def test_added_or_duplicated_member_fails(self):
        for values in (("claude", "codex", "opencode"), ("claude", "claude")):
            with self.assertRaisesRegex(host_scan.ScanError, "harness-gated.*members"):
                host_scan.derive_capabilities(self._mutate("agent_braid/harness_hosts.py", values))

    def test_capability_without_sites_fails(self):
        with self.assertRaisesRegex(host_scan.ScanError, "viewer-hosts: no site"):
            host_scan.derive_capabilities([row for row in self.matched if row[1].capability != "viewer-hosts"])

    def test_surfaces_follow_the_plan_spelling(self):
        surfaces = host_scan.derive_surfaces(host_scan.derive_capabilities(self.matched))
        claude = {name: row["storedSpelling"]["claude-code"] for name, row in surfaces.items()}
        self.assertEqual(claude, {"plugin-assets": "claude", "tooling": "claude-code", "host-events": "claude",
                                  "lightning": "claude-code", "harness": "claude", "viewer": "claude"})

    def test_surface_with_two_spellings_fails(self):
        derived = host_scan.derive_capabilities(self.matched)
        derived["harness-inventory"]["storedSpelling"] = ["claude-code", "codex", "opencode"]
        with self.assertRaisesRegex(host_scan.ScanError, "surface harness"):
            host_scan.derive_surfaces(derived)


class BaselineRecordTest(unittest.TestCase):
    def test_recorded_baseline_matches_the_plan_and_hosts_json(self):
        value = record()
        self.assertEqual(value["schema"], host_scan.SCHEMA)
        self.assertFalse(value["dirty"])
        self.assertEqual((value["scan"]["siteCollections"], value["scan"]["exceptionCollections"],
                          value["scan"]["unclassified"]), (34, 29, 0))
        self.assertEqual({name: (tuple(row["members"]), tuple(row["storedSpelling"]))
                          for name, row in value["capabilities"].items()}, host_scan.CAPABILITIES)
        hosts_json = (ROOT / host_scan.HOSTS_JSON).read_bytes()
        self.assertEqual(value["hostsJson"]["sha256"], hashlib.sha256(hosts_json).hexdigest())

    def test_recorded_fixtures_are_healthy_and_current(self):
        value = record()
        self.assertEqual([row["id"] for row in value["fixtures"]], [row["id"] for row in host_scan.FIXTURES])
        for row in value["fixtures"]:
            self.assertNotIn("Traceback", (row["stdout"] or "") + (row["stderr"] or ""), row["id"])
            refused = row["argparseText"] and not row["id"].endswith("-help") or row["id"] == "view-env-codex"
            self.assertEqual(row["exit"], 2 if refused else 0, row["id"])

    def test_plan_commit_record_is_identical(self):
        # T002 names develop at 2a524884; the committed record there must compare identical to this one.
        earlier = copy.deepcopy(_record("t002-baseline-2a524884.json"))
        self.assertTrue(earlier["commit"].startswith("2a524884"))
        self.assertEqual(host_scan.compare(earlier, record())["differences"], [])
        self.assertTrue(record()["comparison"]["identical"])


class CompareTest(unittest.TestCase):
    def _changed(self, fixture, **fields):
        after = record()
        row = next(row for row in after["fixtures"] if row["id"] == fixture)
        row.update(fields)
        return host_scan.compare(record(), after)

    def _output_of(self, fixture):
        row = next(row for row in record()["fixtures"] if row["id"] == fixture)
        return {field: row[field] for field in host_scan.OUTPUT_FIELDS}

    def test_identical_records(self):
        result = host_scan.compare(record(), record())
        self.assertEqual((result["identical"], result["differences"], result["argparseExempt"]), (True, [], []))

    def test_line_and_context_drift_is_not_a_difference(self):
        after = record()
        for row in after["sites"]:
            row["line"] += 7
            row["context"] = "moved"
        self.assertTrue(host_scan.compare(record(), after)["identical"])

    def test_output_bytes_change_is_reported(self):
        result = self._changed("tooling-configure-claude", stdoutSha256="0" * 64)
        self.assertEqual(result["differences"], ["fixture tooling-configure-claude: stdoutSha256"])

    def test_argparse_exemption_is_limited_to_the_argparse_stream(self):
        help_result = self._changed("view-env-help", stdoutSha256="0" * 64)
        self.assertEqual((help_result["identical"], help_result["argparseExempt"]),
                         (True, ["fixture view-env-help: argparse text"]))
        self.assertTrue(self._changed("view-env-bogus", stderrSha256="0" * 64)["identical"])
        # A refusal that starts printing to stdout, a changed exit, or a non-argparse fixture is reported.
        self.assertFalse(self._changed("view-env-opencode", stdoutSha256="0" * 64, stderrSha256="1" * 64)["identical"])
        self.assertFalse(self._changed("view-env-bogus", exit=0)["identical"])
        self.assertFalse(self._changed("view-env-help", stderrSha256="0" * 64)["identical"])
        self.assertFalse(self._changed("view-env-claude", stderrSha256="0" * 64)["identical"])

    def test_alias_accepted_only_with_the_canonical_output(self):
        # REQ-004: after normalization, --host claude-code must print exactly what --host claude printed.
        result = self._changed("view-env-claude-code", **self._output_of("view-env-claude"))
        self.assertEqual((result["identical"], result["aliasAccepted"]),
                         (True, ["fixture view-env-claude-code: same output as view-env-claude"]))
        self.assertFalse(self._changed("view-env-claude-code", **{**self._output_of("view-env-claude"),
                                                                   "stdoutSha256": "0" * 64})["identical"])
        self.assertTrue(self._changed("lightning-config-claude", **self._output_of("lightning-config-claude-code"))[
            "aliasAccepted"])

    def test_alias_with_host_independent_output_is_indistinct(self):
        result = self._changed("plugin-legacy-claude-code", **self._output_of("plugin-legacy-codex"))
        self.assertEqual(result["aliasAccepted"], [])
        self.assertEqual(len(result["aliasIndistinct"]), 1)

    def test_changed_definition_is_reported(self):
        result = self._changed("view-env-claude-code", command=["agent-braid", "view", "env", "--host", "claude"],
                               **self._output_of("view-env-claude"))
        self.assertEqual(result["differences"], ["fixture view-env-claude-code: definition changed"])

    def test_replaced_sites_are_not_differences_but_others_are(self):
        after = record()
        after["sites"] = [row for row in after["sites"] if row["site"] not in (2, 25)
                          and (row["site"], row["kind"]) != (4, "list")]
        after["replacedSites"] = ["2", "25", "4:list"]
        self.assertTrue(host_scan.compare(record(), after)["identical"])
        after["sites"] = [row for row in after["sites"] if row["site"] != 3]
        self.assertEqual(host_scan.compare(record(), after)["differences"], ["sites"])

    def test_sites_replaced_only_in_the_earlier_record_are_reported(self):
        before = record()
        before["sites"] = [row for row in before["sites"] if row["site"] != 25]
        before["replacedSites"] = ["25"]
        self.assertEqual(host_scan.compare(before, record())["differences"], ["sites"])

    def test_missing_fixture_and_record_sections_are_reported(self):
        after = record()
        after["fixtures"] = [row for row in after["fixtures"] if row["id"] != "view-env-bogus"]
        after["sites"][0]["values"] = ["codex", "claude"]
        after["hostsJson"]["sha256"] = "0" * 64
        after["surfaces"]["viewer"]["storedSpelling"]["claude-code"] = "claude-code"
        after["environment"]["python"] = "3.99.0"
        self.assertEqual(host_scan.compare(record(), after)["differences"], [
            "environment", "sites", "surfaces", "hostsJson", "fixture view-env-bogus: present in one record only"])


class BaselineAfterModeTest(unittest.TestCase):
    """The ``--replaced`` checks of ``baseline``, on the recorded tree with one or more sites removed."""

    def _baseline(self, drop, replaced):
        collections = [item for item in baseline_tree()
                       if not any((item.path, item.kind) == pair for pair in drop)]
        with mock.patch.object(host_scan, "_dirty", return_value=False), \
                mock.patch.object(host_scan, "scan", return_value=collections), \
                mock.patch.object(host_scan, "scan_outside", return_value=[]), \
                mock.patch.object(host_scan, "run_fixtures", return_value=[]), \
                mock.patch.object(host_scan, "_git", return_value="0" * 40):
            return host_scan.baseline(ROOT, Path("/nonexistent"), frozenset(replaced))

    VIEW = ("agent_braid/view_cli.py", "tuple")
    PROFILES_LIST = ("agent_braid/tooling_install.py", "list")

    def test_named_replacements_are_recorded(self):
        value = self._baseline([self.VIEW, self.PROFILES_LIST], ["25", "4:list"])
        self.assertEqual(value["replacedSites"], ["25", "4:list"])
        self.assertNotIn(25, {row["site"] for row in value["sites"]})

    def test_a_missing_site_not_named_fails(self):
        with self.assertRaisesRegex(host_scan.ScanError, "plan sites not found: site 25"):
            self._baseline([self.VIEW], [])

    def test_a_token_naming_a_literal_collection_fails(self):
        # "4" also names the _PROFILES dict, which is still literal; "26" names a site that is still literal.
        for token in ("4", "26", "4:dict", "4:set", "99"):
            with self.subTest(token=token), self.assertRaisesRegex(host_scan.ScanError, "still literal or unknown"):
                self._baseline([self.PROFILES_LIST], ["4:list", token] if token != "4" else [token])

    HOST_EVENTS = ("agent_braid/tooling_host_events.py", "tuple")
    INCREMENTAL = ("agent_braid/tooling_incremental_usage.py", "tuple")

    def test_a_capability_without_literal_sites_is_read_from_the_registry(self):
        # T005 replaced every host-events site (14 and 15); its row then comes from the tree's registry.
        value = self._baseline([self.HOST_EVENTS, self.INCREMENTAL], ["14", "15"])
        row = value["capabilities"]["host-events"]
        self.assertEqual((row["members"], row["storedSpelling"], row["orderObservedAt"], row["sites"]),
                         (["codex", "claude-code"], ["codex", "claude"], [host_scan.REGISTRY], []))
        differences = host_scan.compare(record(), value)["differences"]
        self.assertNotIn("capabilities", differences)
        self.assertNotIn("surfaces", differences)

    def test_fully_replaced_names_only_capabilities_without_a_literal_site(self):
        self.assertEqual(host_scan.fully_replaced(["14", "15"]), {"host-events"})
        self.assertEqual(host_scan.fully_replaced(["14"]), frozenset())
        self.assertEqual(host_scan.fully_replaced(["7", "8", "9", "10"]), frozenset())  # 11, 12, 13 stay literal

    def test_a_registry_disagreeing_with_the_plan_fails(self):
        # Mutation control: the capability read from the registry is still checked against the plan table.
        registry = host_scan.load_registry(ROOT)
        patched = {**registry.CAPABILITIES, "host-events": ("claude-code", "codex")}
        with mock.patch.object(host_scan, "load_registry", return_value=registry), \
                mock.patch.object(registry, "CAPABILITIES", patched), \
                self.assertRaisesRegex(host_scan.ScanError, "capability host-events: the registry answers"):
            self._baseline([self.HOST_EVENTS, self.INCREMENTAL], ["14", "15"])

    def test_a_capability_without_sites_and_not_named_replaced_fails(self):
        with mock.patch.object(host_scan, "fully_replaced", return_value=frozenset()), \
                self.assertRaisesRegex(host_scan.ScanError, "capability host-events: no site found"):
            self._baseline([self.HOST_EVENTS, self.INCREMENTAL], ["14", "15"])

    def test_a_malformed_token_fails(self):
        for token in ("x", "2:", " 2", "2:lsit", "0"):
            with self.subTest(token=token), self.assertRaisesRegex(host_scan.ScanError, "not N or N:kind"):
                self._baseline([self.VIEW], ["25", token])


class CommandLineTest(unittest.TestCase):
    def test_check_exits_1_on_an_unclassified_collection(self):
        with tempfile.TemporaryDirectory() as directory:
            (Path(directory) / "agent_braid").mkdir()
            (Path(directory) / "agent_braid" / "loose.py").write_text("X = ('codex', 'claude-code')\n", encoding="utf-8")
            self.assertEqual(run_main("check", "--root", directory), 1)
        self.assertEqual(run_main("check"), 0)

    def test_compare_exits_1_on_a_difference(self):
        with tempfile.TemporaryDirectory() as directory:
            before, after = Path(directory) / "before.json", Path(directory) / "after.json"
            before.write_text(json.dumps(record()), encoding="utf-8")
            changed = record()
            changed["hostsJson"]["sha256"] = "0" * 64
            after.write_text(json.dumps(changed), encoding="utf-8")
            self.assertEqual(run_main("compare", before, before), 0)
            self.assertEqual(run_main("compare", before, after), 1)

    def test_baseline_refuses_a_tree_that_differs_from_the_plan(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.assertEqual(run_main("baseline", "--root", root, "--output", root / "out.json"), 1)
            self.assertFalse((root / "out.json").exists())

    def test_fixture_root_must_be_ours_and_outside_the_repository(self):
        with tempfile.TemporaryDirectory() as directory:
            keep = Path(directory) / "keep.txt"
            keep.write_text("user data", encoding="utf-8")
            with self.assertRaisesRegex(host_scan.ScanError, "not created by host_scan"):
                host_scan.run_fixtures(Path(directory))
            self.assertTrue(keep.exists())
        for path in (ROOT, ROOT / "build" / "fixtures", ROOT.parent):
            with self.assertRaisesRegex(host_scan.ScanError, "overlaps the repository"):
                host_scan.run_fixtures(path)


if __name__ == "__main__":
    unittest.main()
