# SPDX-License-Identifier: AGPL-3.0-only
"""SPEC-087 T003: the host registry names each host once and answers pure, fixed queries.

The expected tables are the plan's (``specs/087-host-registry/plan.md``), as written independently in
``scripts/host_scan.py`` and recorded in the T002 baseline. These tests check structure, not host
behaviour: a capability is not a qualification, an observation or an authorization.
"""
import ast
import dataclasses
import json
from pathlib import Path
import subprocess
import sys
import textwrap
import unittest

from agent_braid import host_registry as registry
from scripts import host_scan

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "agent_braid" / "host_registry.py"
BASELINE = ROOT / "specs" / "087-host-registry" / "evidence" / "t002-baseline.json"
PUBLIC = {"IDENTIFIERS", "SURFACES", "CAPABILITIES", "CAPABILITY_SURFACES", "HOSTS", "Host", "normalize", "host",
          "hosts_with", "spelling", "stored", "from_spelling", "stored_input", "input_type"}


class IdentifiersTest(unittest.TestCase):
    def test_canonical_identifiers_are_closed_and_ordered(self):
        # REQ-003 / SC-003: exactly codex, claude-code, opencode, in that order.
        self.assertEqual(registry.IDENTIFIERS, ("codex", "claude-code", "opencode"))
        self.assertEqual(tuple(item.id for item in registry.HOSTS), registry.IDENTIFIERS)

    def test_aliases_are_unique_and_disjoint_from_identifiers(self):
        aliases = [alias for item in registry.HOSTS for alias in item.aliases]
        self.assertEqual(aliases, ["claude"])
        self.assertFalse(set(aliases) & set(registry.IDENTIFIERS))

    def test_viewer_labels_are_not_hosts(self):
        # REQ-015: braid and other stay viewer vocabulary.
        for label in ("braid", "other"):
            self.assertIsNone(registry.normalize(label))
            with self.assertRaises(ValueError):
                registry.host(label)

    def test_records_are_immutable(self):
        item = registry.host("codex")
        with self.assertRaises(dataclasses.FrozenInstanceError):
            item.id = "other"
        with self.assertRaises(TypeError):
            item.spellings["viewer"] = "x"
        with self.assertRaises(TypeError):
            registry.CAPABILITIES["viewer-hosts"] = ()

    def test_a_misspelt_surface_override_is_refused(self):
        with self.assertRaises(ValueError):
            registry._host("x", spellings={"hostevents": "y"})


class NormalizeTest(unittest.TestCase):
    def test_canonical_and_alias(self):
        # REQ-004: claude is the only alias and normalizes to claude-code.
        self.assertEqual({value: registry.normalize(value) for value in ("codex", "claude-code", "opencode", "claude")},
                         {"codex": "codex", "claude-code": "claude-code", "opencode": "opencode", "claude": "claude-code"})

    def test_unknown_values_normalize_to_none(self):
        for value in ("", "Claude", "CODEX", " codex", "claude_code", "pi", None, 1, ("codex",), ["codex"], b"codex"):
            with self.subTest(value=value):
                self.assertIsNone(registry.normalize(value))


class CapabilityTest(unittest.TestCase):
    def test_capabilities_equal_the_plan_table(self):
        # REQ-006 / REQ-007 / SC-006 / SC-007: members and order equal the independently written table.
        self.assertEqual({name: registry.hosts_with(name) for name in registry.CAPABILITIES},
                         {name: members for name, (members, _) in host_scan.CAPABILITIES.items()})

    def test_capabilities_equal_the_t002_baseline(self):
        record = json.loads(BASELINE.read_text(encoding="utf-8"))
        self.assertEqual({name: list(registry.hosts_with(name)) for name in registry.CAPABILITIES},
                         {name: row["members"] for name, row in record["capabilities"].items()})

    def test_capability_surfaces_equal_the_plan(self):
        self.assertEqual(dict(registry.CAPABILITY_SURFACES),
                         {name: surface for surface, names in host_scan.SURFACES.items() for name in names})

    def test_host_capability_flags_agree_with_the_queries(self):
        for item in registry.HOSTS:
            self.assertEqual(item.capabilities,
                             {name for name in registry.CAPABILITIES if item.id in registry.hosts_with(name)})

    def test_harness_gate_query(self):
        # REQ-013 / SC-013: the gate query is claude-code and codex without opencode.
        self.assertEqual(registry.hosts_with("harness-gated"), ("claude-code", "codex"))
        self.assertEqual(registry.stored("harness-gated"), ("claude", "codex"))

    def test_unknown_capability_raises(self):
        for value in ("", "qualified", "Plugin-Assets", None, ["viewer-hosts"]):
            with self.subTest(value=value), self.assertRaises(ValueError):
                registry.hosts_with(value)


class SpellingTest(unittest.TestCase):
    def test_stored_spelling_equals_the_plan_table(self):
        # REQ-005: each capability's stored spelling equals the recorded table.
        self.assertEqual({name: registry.stored(name) for name in registry.CAPABILITIES},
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
        self.assertEqual(hosts, list(registry.stored("plugin-assets")))

    def test_from_spelling_round_trips(self):
        for surface in registry.SURFACES:
            for identifier in registry.IDENTIFIERS:
                with self.subTest(surface=surface, identifier=identifier):
                    self.assertEqual(registry.from_spelling(surface, registry.spelling(identifier, surface)), identifier)
        self.assertIsNone(registry.from_spelling("lightning", "claude"))
        self.assertIsNone(registry.from_spelling("viewer", "claude-code"))
        self.assertIsNone(registry.from_spelling("viewer", None))

    def test_unknown_surface_or_host_raises(self):
        with self.assertRaises(ValueError):
            registry.spelling("claude", "viewer")  # an alias is not a canonical identifier
        with self.assertRaises(ValueError):
            registry.spelling("codex", "web")
        with self.assertRaises(ValueError):
            registry.from_spelling("Viewer", "codex")
        with self.assertRaises(ValueError):
            registry.host(None)


class StoredInputTest(unittest.TestCase):
    def test_both_spellings_select_the_same_stored_value(self):
        # REQ-004 / SC-004: claude and claude-code select the same host; the surface keeps its spelling.
        for capability, stored in (("plugin-assets", "claude"), ("viewer-hosts", "claude"),
                                   ("lightning-run", "claude-code"), ("tooling-measurement", "claude-code"),
                                   ("harness-gated", "claude")):
            for value in ("claude", "claude-code"):
                with self.subTest(capability=capability, value=value):
                    self.assertEqual(registry.stored_input(value, capability), stored)

    def test_hosts_outside_the_capability_and_unknown_values_are_none(self):
        self.assertIsNone(registry.stored_input("codex", "lightning-run"))
        self.assertIsNone(registry.stored_input("opencode", "viewer-hosts"))
        for value in ("bogus", "", None, "Claude", 3, ["codex"]):
            with self.subTest(value=value):
                self.assertIsNone(registry.stored_input(value, "plugin-assets"))

    def test_unknown_capability_raises_for_every_value(self):
        for value in ("codex", "bogus", None):
            with self.subTest(value=value), self.assertRaises(ValueError):
                registry.stored_input(value, "nope")


class PurityTest(unittest.TestCase):
    FORBIDDEN_NAMES = {"open", "os", "environ", "getenv", "socket", "time", "datetime", "random", "subprocess",
                       "pathlib", "Path", "io", "urllib", "http", "importlib", "sys", "__import__", "__builtins__",
                       "builtins", "getattr", "globals", "eval", "exec", "compile"}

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

    PROBE = textwrap.dedent("""
        import importlib.util, json, os, sys, time
        import __future__, dataclasses, types, typing
        sys.path.insert(0, ROOT)
        import agent_braid
        spec = importlib.util.find_spec("agent_braid.host_registry")
        allowed = {spec.origin, spec.cached}
        touched = []

        class Recording(dict):
            def __getitem__(self, key):
                touched.append("environ"); return super().__getitem__(key)
            def get(self, key, default=None):
                touched.append("environ"); return super().get(key, default)
            def __contains__(self, key):
                touched.append("environ"); return super().__contains__(key)

        os.environ = Recording(os.environ)
        for name in ("time", "monotonic", "perf_counter", "time_ns"):
            setattr(time, name, lambda *a, _n=name: touched.append("clock " + _n))
        events = []
        sys.addaudithook(lambda event, args: events.append([event, str(args[0]) if args else ""]))
        from agent_braid import host_registry as r
        answers = [r.normalize(v) for v in ("claude", "codex", "x")]
        answers += [r.hosts_with(c) for c in r.CAPABILITIES] + [r.stored(c) for c in r.CAPABILITIES]
        answers += [r.spelling(h, s) for h in r.IDENTIFIERS for s in r.SURFACES] + [r.host(h).id for h in r.IDENTIFIERS]
        answers += [r.from_spelling(s, v) for s in r.SURFACES for v in ("claude", "claude-code", "codex")]
        answers += [r.stored_input(v, c) for v in ("claude", "claude-code", "codex", "opencode", "x") for c in r.CAPABILITIES]
        bad = [e for e in events if e[0].split(".")[0] in {"open", "socket", "subprocess", "os", "urllib", "http", "shutil"}
               and not (e[0] == "open" and e[1] in allowed)]
        print(json.dumps({"answers": answers, "bad": bad, "touched": touched}))
    """)

    def test_import_and_queries_touch_no_file_socket_environment_or_clock(self):
        # Runtime check (SC-011): after the hook is armed, only the module's own source or cache may be opened.
        probe = f"ROOT = {str(ROOT)!r}\n" + self.PROBE
        runs = [json.loads(subprocess.run([sys.executable, "-I", "-B", "-c", probe], capture_output=True, text=True,
                                          check=True, env={}).stdout) for _ in range(2)]
        for run in runs:
            self.assertEqual(run["bad"], [])
            self.assertEqual(run["touched"], [])
        self.assertEqual(runs[0]["answers"], runs[1]["answers"])

    def test_public_names_and_vocabulary(self):
        # REQ-014: no query or field named or documented as qualification, observation or authorization.
        names = {name for name in vars(registry) if not name.startswith("_")} - {"annotations", "dataclass",
                                                                                 "MappingProxyType", "Mapping", "Callable"}
        self.assertEqual(names, PUBLIC)
        self.assertEqual({field.name for field in dataclasses.fields(registry.Host)},
                         {"id", "aliases", "spellings", "capabilities"})
        words = " ".join([*registry.CAPABILITIES, *registry.SURFACES]).lower()
        for word in ("qualif", "observ", "authoriz", "grant", "approv", "verdict", "allow", "run-", "permit"):
            self.assertNotIn(word, words.replace("lightning-run", ""), word)
        self.assertIn("it is not a qualification, an install observation or an authorization",
                      " ".join(registry.__doc__.split()))


if __name__ == "__main__":
    unittest.main()
