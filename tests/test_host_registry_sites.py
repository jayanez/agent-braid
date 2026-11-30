# SPDX-License-Identifier: AGPL-3.0-only
"""SPEC-087 T006: the harness, viewer, plugin CLI and installer sites read the host registry.

Replaced sites hold exactly the registry's answer; feature-owned tables keep their rows and their key
sets equal their capability query (REQ-009); the packaged ``hosts.json`` is unchanged and equals the
registry's plugin-assets spelling (REQ-008); the harness gate set is unchanged (REQ-013); the viewer
labels ``braid`` and ``other`` stay viewer vocabulary (REQ-015). Structural checks; no host is run.
"""
import dataclasses
import hashlib
import json
from pathlib import Path
import unittest
from unittest import mock

from agent_braid import (harness_components, harness_hooks, harness_hosts, host_registry, tooling_install,
                         view_cli, view_loom)

ROOT = Path(__file__).resolve().parents[1]
HOSTS_JSON = ROOT / "integrations" / "agent-braid" / "hosts.json"
BASELINE = ROOT / "specs" / "087-host-registry" / "evidence" / "t002-baseline.json"

# Feature-owned tables (REQ-009): table -> (reader, capability, whether its key order is observable).
TABLES = {
    "tooling_install._PROFILES": (lambda: tooling_install._PROFILES, "plugin-assets", True),
    "harness_components.HOST_SUPPORT": (lambda: harness_components.HOST_SUPPORT, "harness-inventory", True),
    "harness_hooks._MODELED": (lambda: harness_hooks._MODELED, "harness-gated", False),
}


def table_problems(tables=TABLES):
    """Each feature-owned table whose keys differ from its capability's stored spellings."""
    problems = []
    for name, (read, capability, ordered) in tables.items():
        keys, expected = tuple(read()), host_registry.stored(capability)
        if not ordered:
            keys, expected = set(keys), set(expected)
        if keys != expected:
            problems.append(name)
    return problems


def hosts_json_problems(raw: bytes) -> list[str]:
    """Differences between the packaged hosts.json and the registry's plugin-assets spelling."""
    hosts = json.loads(raw)["hosts"]
    return [] if hosts == list(host_registry.stored("plugin-assets")) else [f"hosts.json {hosts}"]


class ReplacedSitesTest(unittest.TestCase):
    def test_replaced_and_pinned_sites_hold_the_registry_answer(self):
        # harness_hosts.GATED_HOSTS stays a literal (SPEC-080's T008 mutation control edits its text) and is
        # pinned here to the registry's harness-gated spelling.
        self.assertEqual(harness_hosts.GATED_HOSTS, ("claude", "codex"))
        self.assertEqual(harness_components.GATED_HOSTS, ("claude", "codex"))
        self.assertEqual(harness_components.HOSTS, ("claude", "codex", "opencode"))
        self.assertEqual(view_cli.HOSTS, ("claude", "codex"))
        self.assertEqual(harness_hosts.GATED_HOSTS, host_registry.stored("harness-gated"))

    def test_replaced_sites_read_the_registry(self):
        # Procedure_002: each replaced site's source obtains its hosts from the registry, not a literal.
        for path, needle in (("agent_braid/plugin_cli.py", "choices=host_registry.stored('plugin-assets')"),
                             ("agent_braid/tooling_cli.py", 'choices=host_registry.stored("plugin-assets")'),
                             ("agent_braid/tooling_install.py", 'list(host_registry.stored("plugin-assets"))'),
                             ("scripts/reproduce_native_plugin.py", "list(stored('plugin-assets'))"),
                             ("agent_braid/harness_components.py", 'HOSTS = host_registry.stored("harness-inventory")'),
                             ("agent_braid/harness_components.py", 'GATED_HOSTS = host_registry.stored("harness-gated")'),
                             ("agent_braid/view_cli.py", 'HOSTS = host_registry.stored("viewer-hosts")')):
            with self.subTest(path=path, needle=needle):
                self.assertIn(needle, (ROOT / path).read_text(encoding="utf-8"))

    def test_gate_set_excludes_opencode(self):
        # REQ-013: the gate query is claude-code and codex; opencode stays inventory only.
        self.assertNotIn("opencode", harness_hosts.GATED_HOSTS)
        self.assertIn("opencode", harness_components.HOSTS)

    def test_viewer_labels_are_viewer_vocabulary(self):
        # REQ-015: braid and other frame the viewer hosts and are not registry hosts.
        self.assertEqual(view_loom.HOSTS, ("braid", *host_registry.stored("viewer-hosts"), "other"))
        for label in ("braid", "other"):
            self.assertIsNone(host_registry.normalize(label))
            for surface in host_registry.SURFACES:
                self.assertIsNone(host_registry.from_spelling(surface, label))


class FeatureTablesTest(unittest.TestCase):
    def test_key_sets_equal_their_capability(self):
        self.assertEqual(table_problems(), [])

    def test_a_key_without_the_capability_is_reported(self):
        # Mutation control (procedure_009): a table that gains or loses a host is reported.
        grown = {"tooling_install._PROFILES": (lambda: {**tooling_install._PROFILES, "pi": None}, "plugin-assets", True)}
        shrunk = {"harness_hooks._MODELED": (lambda: {"claude": []}, "harness-gated", False)}
        self.assertEqual(table_problems(grown), ["tooling_install._PROFILES"])
        self.assertEqual(table_problems(shrunk), ["harness_hooks._MODELED"])

    def test_a_capability_change_is_reported(self):
        patched = {**host_registry.CAPABILITIES, "harness-inventory": ("claude-code", "codex")}
        with mock.patch.object(host_registry, "CAPABILITIES", patched):
            self.assertEqual(table_problems(), ["harness_components.HOST_SUPPORT"])


class HostsJsonTest(unittest.TestCase):
    def test_file_is_unchanged_and_equals_the_registry(self):
        # REQ-008 / SC-008: the file keeps its recorded bytes and agrees with the registry.
        raw = HOSTS_JSON.read_bytes()
        recorded = json.loads(BASELINE.read_text(encoding="utf-8"))["hostsJson"]["sha256"]
        self.assertEqual(hashlib.sha256(raw).hexdigest(), recorded)
        self.assertEqual(hosts_json_problems(raw), [])

    def test_registry_spelling_change_is_reported(self):
        # Mutation control: altering the registry's plugin-assets spelling fails the consistency check.
        raw = HOSTS_JSON.read_bytes()
        patched = {**host_registry.CAPABILITIES, "plugin-assets": ("claude-code", "codex", "opencode")}
        with mock.patch.object(host_registry, "CAPABILITIES", patched):
            self.assertEqual(len(hosts_json_problems(raw)), 1)
        claude = host_registry.host("claude-code")
        renamed = dataclasses.replace(claude, spellings={**claude.spellings, "plugin-assets": "claude-code"})
        with mock.patch.object(host_registry, "_BY_ID", {**host_registry._BY_ID, "claude-code": renamed}):
            self.assertEqual(len(hosts_json_problems(raw)), 1)


if __name__ == "__main__":
    unittest.main()
