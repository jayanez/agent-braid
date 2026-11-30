# SPDX-License-Identifier: AGPL-3.0-only
"""SPEC-087 T003: the host registry names each host once and answers pure, fixed queries.

The expected tables are the plan's (``specs/087-host-registry/plan.md``), as recorded by the T002 scan in
``scripts/host_scan.py`` and its baseline. These tests check structure, not host behaviour: a capability
is not a qualification, an observation or an authorization.
"""
import ast
import dataclasses
import json
from pathlib import Path
import subprocess
import sys
import unittest

from agent_braid import host_registry as registry
from scripts import host_scan

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "agent_braid" / "host_registry.py"
BASELINE = ROOT / "specs" / "087-host-registry" / "evidence" / "t002-baseline.json"


class IdentifiersTest(unittest.TestCase):
    def test_canonical_identifiers_are_closed_and_ordered(self):
        # REQ-003 / SC-003: exactly codex, claude-code, opencode, in that order.
        self.assertEqual(registry.IDENTIFIERS, ("codex", "claude-code", "opencode"))
        self.assertEqual(tuple(host.id for host in registry.HOSTS), registry.IDENTIFIERS)

    def test_viewer_labels_are_not_hosts(self):
        # REQ-015: braid and other stay viewer vocabulary.
        for label in ("braid", "other"):
            self.assertIsNone(registry.normalize(label))
            with self.assertRaises(ValueError):
                registry.host(label)

    def test_records_are_immutable(self):
        host = registry.host("codex")
        with self.assertRaises(dataclasses.FrozenInstanceError):
            host.id = "other"
        with self.assertRaises(TypeError):
            host.spellings["viewer"] = "x"
        with self.assertRaises(TypeError):
            registry.CAPABILITIES["viewer-hosts"] = ()


class NormalizeTest(unittest.TestCase):
    def test_canonical_and_alias(self):
        # REQ-004: claude is the only alias and normalizes to claude-code.
        self.assertEqual({value: registry.normalize(value) for value in ("codex", "claude-code", "opencode", "claude")},
                         {"codex": "codex", "claude-code": "claude-code", "opencode": "opencode", "claude": "claude-code"})
        self.assertEqual({alias for host in registry.HOSTS for alias in host.aliases}, {"claude"})

    def test_unknown_values_normalize_to_none(self):
        for value in ("", "Claude", "CODEX", " codex", "claude_code", "pi", None, 1, ("codex",), b"codex"):
            self.assertIsNone(registry.normalize(value), value)


class CapabilityTest(unittest.TestCase):
    def test_capabilities_equal_the_plan_table(self):
        # REQ-006 / REQ-007 / SC-006 / SC-007: members and order equal the recorded table.
        self.assertEqual({name: registry.hosts_with(name) for name in registry.CAPABILITIES},
                         {name: members for name, (members, _) in host_scan.CAPABILITIES.items()})

    def test_capabilities_equal_the_t002_baseline(self):
        record = json.loads(BASELINE.read_text(encoding="utf-8"))
        self.assertEqual({name: list(registry.hosts_with(name)) for name in registry.CAPABILITIES},
                         {name: row["members"] for name, row in record["capabilities"].items()})

    def test_host_capability_flags_agree_with_the_queries(self):
        for host in registry.HOSTS:
            self.assertEqual(host.capabilities,
                             {name for name in registry.CAPABILITIES if host.id in registry.hosts_with(name)})

    def test_missing_capability_returns_no_such_host(self):
        self.assertNotIn("opencode", registry.hosts_with("harness-gated"))
        self.assertNotIn("codex", registry.hosts_with("lightning-run"))

    def test_harness_gate_query(self):
        # REQ-013 / SC-013: the gate query is claude-code and codex without opencode.
        self.assertEqual(registry.hosts_with("harness-gated"), ("claude-code", "codex"))
        self.assertEqual(registry.stored("harness-gated", "harness"), ("claude", "codex"))

    def test_unknown_capability_raises(self):
        for value in ("", "qualified", "Plugin-Assets", None):
            with self.assertRaises(ValueError):
                registry.hosts_with(value)


class SpellingTest(unittest.TestCase):
    def test_stored_spelling_equals_the_plan_table(self):
        # REQ-005: each capability's stored spelling, through its surface, equals the recorded table.
        surface_of = {name: surface for surface, names in host_scan.SURFACES.items() for name in names}
        self.assertEqual({name: registry.stored(name, surface_of[name]) for name in registry.CAPABILITIES},
                         {name: spelling for name, (_, spelling) in host_scan.CAPABILITIES.items()})

    def test_surface_spellings(self):
        self.assertEqual(set(registry.SURFACES), set(host_scan.SURFACES))
        claude = {surface: registry.spelling("claude-code", surface) for surface in registry.SURFACES}
        self.assertEqual(claude, {"plugin-assets": "claude", "harness": "claude", "viewer": "claude",
                                  "host-events": "claude", "lightning": "claude-code", "tooling": "claude-code"})
        for identifier in ("codex", "opencode"):
            self.assertEqual({registry.spelling(identifier, surface) for surface in registry.SURFACES}, {identifier})

    def test_hosts_json_is_the_plugin_assets_spelling(self):
        # REQ-008: the packaged file is checked, never edited.
        hosts = json.loads((ROOT / host_scan.HOSTS_JSON).read_text(encoding="utf-8"))["hosts"]
        self.assertEqual(hosts, list(registry.stored("plugin-assets", "plugin-assets")))

    def test_from_spelling_round_trips(self):
        for surface in registry.SURFACES:
            for identifier in registry.IDENTIFIERS:
                self.assertEqual(registry.from_spelling(surface, registry.spelling(identifier, surface)), identifier)
        self.assertIsNone(registry.from_spelling("lightning", "claude"))
        self.assertIsNone(registry.from_spelling("viewer", "claude-code"))
        self.assertIsNone(registry.from_spelling("viewer", None))

    def test_unknown_surface_or_host_raises(self):
        with self.assertRaises(ValueError):
            registry.spelling("claude", "viewer")  # an alias is not a canonical identifier
        for call in (lambda: registry.spelling("codex", "web"), lambda: registry.stored("viewer-hosts", "lab"),
                     lambda: registry.from_spelling("Viewer", "codex"), lambda: registry.host(None)):
            with self.assertRaises(ValueError):
                call()


class StoredInputTest(unittest.TestCase):
    def test_both_spellings_select_the_same_stored_value(self):
        # REQ-004 / SC-004: claude and claude-code select the same host; the surface keeps its spelling.
        for capability, surface, stored in (("plugin-assets", "plugin-assets", "claude"),
                                            ("viewer-hosts", "viewer", "claude"),
                                            ("lightning-run", "lightning", "claude-code"),
                                            ("tooling-measurement", "tooling", "claude-code")):
            for value in ("claude", "claude-code"):
                self.assertEqual(registry.stored_input(value, capability, surface), stored, (capability, value))

    def test_hosts_outside_the_capability_and_unknown_values_are_none(self):
        self.assertIsNone(registry.stored_input("codex", "lightning-run", "lightning"))
        self.assertIsNone(registry.stored_input("opencode", "viewer-hosts", "viewer"))
        for value in ("bogus", "", None, "Claude", 3):
            self.assertIsNone(registry.stored_input(value, "plugin-assets", "plugin-assets"), value)

    def test_unknown_capability_or_surface_raises(self):
        with self.assertRaises(ValueError):
            registry.stored_input("codex", "nope", "viewer")
        with self.assertRaises(ValueError):
            registry.stored_input("codex", "viewer-hosts", "nope")


class PurityTest(unittest.TestCase):
    FORBIDDEN_NAMES = {"open", "os", "environ", "getenv", "socket", "time", "datetime", "random", "subprocess",
                       "pathlib", "Path", "io", "urllib", "http", "importlib", "sys", "__import__", "eval", "exec"}

    def test_source_uses_only_pure_standard_library(self):
        # REQ-011: no file, network, environment, clock or credential access; standard library only.
        tree = ast.parse(SOURCE.read_text(encoding="utf-8"))
        imported = {alias.name.split(".")[0] for node in ast.walk(tree) if isinstance(node, ast.Import)
                    for alias in node.names}
        imported |= {node.module.split(".")[0] for node in ast.walk(tree) if isinstance(node, ast.ImportFrom)}
        self.assertLessEqual(imported, {"__future__", "dataclasses", "types", "typing"})
        names = {node.id for node in ast.walk(tree) if isinstance(node, ast.Name)}
        names |= {node.attr for node in ast.walk(tree) if isinstance(node, ast.Attribute)}
        self.assertFalse(names & self.FORBIDDEN_NAMES)

    def test_import_and_queries_open_no_file_or_socket(self):
        # Mutation-sensitive runtime check: audit events after the module file is loaded.
        probe = (
            "import sys\nevents = []\n"
            "sys.addaudithook(lambda event, args: events.append((event, repr(args)[:200])))\n"
            "from agent_braid import host_registry as r\n"
            "loaded = len(events)\n"
            "answers = [r.normalize(v) for v in ('claude', 'codex', 'x')]\n"
            "answers += [r.hosts_with(c) for c in r.CAPABILITIES] + [r.stored(c, s) for c in r.CAPABILITIES for s in r.SURFACES]\n"
            "answers += [r.from_spelling(s, v) for s in r.SURFACES for v in ('claude', 'claude-code', 'codex')]\n"
            "bad = [e for e in events if e[0].split('.')[0] in {'open', 'socket', 'subprocess', 'os', 'urllib', 'http'}\n"
            "       and 'host_registry' not in e[1] and '__pycache__' not in e[1] and e[0] != 'os.listdir']\n"
            "print(repr((answers, [e[0] for e in events[loaded:] if e[0] not in {'object.__getattr__', 'sys._getframe'}],\n"
            "            [e[0] for e in bad])))\n"
        )
        environment = {"PYTHONPATH": str(ROOT), "PYTHONDONTWRITEBYTECODE": "1"}
        runs = [subprocess.run([sys.executable, "-I", "-B", "-c", f"import sys; sys.path.insert(0, {str(ROOT)!r})\n" + probe],
                               capture_output=True, text=True, check=True, env=environment).stdout for _ in range(2)]
        parsed = [ast.literal_eval(run) for run in runs]
        for answers, after_import, bad in parsed:
            self.assertEqual(after_import, [], "events after import")
            self.assertEqual(bad, [], "file, socket or process events during import")
        self.assertEqual(parsed[0][0], parsed[1][0], "answers differ between processes")

    def test_no_qualification_or_authorization_field(self):
        # REQ-014: no field or query named for qualification, observation or authorization.
        names = {field.name for field in dataclasses.fields(registry.Host)}
        names |= {name for name in vars(registry) if not name.startswith("__")}
        for word in ("qualif", "observ", "authoriz", "grant", "approv", "verdict"):
            self.assertFalse([name for name in names if word in name.lower()], word)


if __name__ == "__main__":
    unittest.main()
