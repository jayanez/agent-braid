# SPDX-License-Identifier: AGPL-3.0-only
"""SPEC-087 T005 and T006: the plan's host sites read the host registry.

T006: the harness, viewer, plugin CLI and installer sites. T005: the Lightning, tooling measurement,
subscription and host-event sites. Replaced sites hold exactly the registry's answer (REQ-002, REQ-006);
feature-owned tables keep their rows and their key sets equal their capability query (REQ-009), whether
they are module constants or tables written inline in a function; the packaged ``hosts.json`` is
unchanged and equals the registry's plugin-assets spelling (REQ-008); the harness gate set is unchanged
(REQ-013); the viewer labels ``braid`` and ``other`` stay viewer vocabulary (REQ-015). Structural checks;
no host is run.
"""
import dataclasses
import hashlib
import json
from pathlib import Path
import typing
import unittest
from unittest import mock

from agent_braid import (harness_components, harness_hooks, harness_hosts, host_registry, lightning_config,
                         lightning_hosts, lightning_runner, lightning_schema, tooling_evaluation, tooling_host_events,
                         tooling_hosts, tooling_human_audit, tooling_incremental_usage, tooling_install,
                         tooling_interface_observer, tooling_subscription, tooling_subscription_estimate, view_cli,
                         view_loom)
from scripts import host_scan

ROOT = Path(__file__).resolve().parents[1]
HOSTS_JSON = ROOT / "integrations" / "agent-braid" / "hosts.json"
BASELINE = ROOT / "specs" / "087-host-registry" / "evidence" / "t002-baseline.json"

# Feature-owned tables (REQ-009): table -> (reader, capability, whether its key order is observable).
TABLES = {
    "tooling_install._PROFILES": (lambda: tooling_install._PROFILES, "plugin-assets", True),
    "harness_components.HOST_SUPPORT": (lambda: harness_components.HOST_SUPPORT, "harness-inventory", True),
    "harness_hooks._MODELED": (lambda: harness_hooks._MODELED, "harness-gated", False),
    # T005 (plan sites 11, 12, 19, 20): looked up by host, so only their key sets are observable.
    "tooling_subscription._AUTH": (lambda: tooling_subscription._AUTH, "tooling-measurement", False),
    "tooling_interface_observer._ORIGINS": (lambda: tooling_interface_observer._ORIGINS, "tooling-measurement", False),
    "lightning_runner.CREDENTIALS": (lambda: lightning_runner.CREDENTIALS, "lightning-run", False),
    "lightning_hosts.META_TOOLS": (lambda: lightning_hosts.META_TOOLS, "lightning-tool-classes", False),
    "lightning_hosts.PARSERS": (lambda: lightning_hosts.PARSERS, "lightning-tool-classes", False),
}
# Files whose host-keyed dictionary literals are feature-owned tables (plan sites 13 and 19), some written
# inline in a function: file -> (capability, number of such tables).
INLINE_TABLES = {
    "agent_braid/tooling_model_identity.py": ("tooling-measurement", 3),  # provider, authentication, domains
    "agent_braid/lightning_runner.py": ("lightning-run", 3),  # CREDENTIALS, fake-binary and binary names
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


def inline_table_problems(sources=None):
    """Each host-keyed dictionary literal of an INLINE_TABLES file whose keys differ from its capability.

    A dictionary is host-keyed when two or more of its keys are host spellings (the scan's definition); a
    key that is not a host spelling (``extra``) is a difference too. ``sources`` maps a path to its text.
    """
    problems = []
    for path, (capability, count) in INLINE_TABLES.items():
        source = (sources or {}).get(path) or (ROOT / path).read_text(encoding="utf-8")
        tables = [item for item in host_scan.scan_source(source, path)[0] if item.kind == "dict"]
        if len(tables) != count:
            problems.append(f"{path}: {len(tables)} tables")
        problems += [f"{path}:{item.line}" for item in tables
                     if item.extra or set(item.values) != set(host_registry.stored(capability))]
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


class T005SitesTest(unittest.TestCase):
    def test_replaced_sites_hold_the_registry_answer(self):
        # Procedure_006: each replaced site holds today's members, in today's order where order is observable.
        self.assertEqual(tooling_hosts._SUPPORTED_HOSTS, frozenset({"codex", "claude-code"}))
        self.assertEqual(tooling_evaluation.HOSTS, ("codex", "claude-code"))
        self.assertEqual(tooling_human_audit.HOSTS, ("codex", "claude-code"))
        self.assertEqual(tooling_subscription_estimate._HOSTS, frozenset({"codex", "claude-code"}))
        self.assertEqual(lightning_config.HOSTS, ("claude-code", "opencode"))
        self.assertEqual(lightning_schema.HOSTS, ("claude-code", "opencode"))
        self.assertEqual(view_loom.HOSTS, ("braid", "claude", "codex", "other"))
        # Membership-only Literal aliases: order is not observable (plan rows 14 and 15).
        self.assertEqual(set(typing.get_args(tooling_host_events.Host)), {"codex", "claude"})
        self.assertEqual(set(typing.get_args(tooling_incremental_usage.Host)), {"codex", "claude"})

    def test_replaced_sites_read_the_registry(self):
        # Procedure_002: each replaced site's source obtains its hosts from the registry, not a literal.
        for path, needle in (
                ("agent_braid/tooling_hosts.py",
                 '_SUPPORTED_HOSTS = frozenset(host_registry.stored("tooling-measurement"))'),
                ("agent_braid/tooling_hosts.py", 'host_registry.spelling(plan.host, "host-events")'),
                ("agent_braid/tooling_evaluation.py", 'HOSTS = host_registry.stored("tooling-measurement")'),
                ("agent_braid/tooling_human_audit.py", 'HOSTS = host_registry.stored("tooling-measurement")'),
                ("agent_braid/tooling_subscription_estimate.py",
                 '_HOSTS = frozenset(host_registry.stored("tooling-measurement"))'),
                ("agent_braid/tooling_host_events.py", 'Host = Literal[host_registry.stored("host-events")]'),
                ("agent_braid/tooling_host_events.py", 'if host not in host_registry.stored("host-events"):'),
                ("agent_braid/tooling_incremental_usage.py", 'Host = Literal[host_registry.stored("host-events")]'),
                ("agent_braid/tooling_incremental_usage.py", 'if host not in host_registry.stored("host-events"):'),
                ("agent_braid/lightning_config.py", "HOSTS = host_registry.stored('lightning-run')"),
                ("agent_braid/lightning_schema.py", "HOSTS = host_registry.stored('lightning-run')"),
                ("agent_braid/lightning_export.py", "value['host'] not in host_registry.stored('lightning-run')"),
                ("agent_braid/view_loom.py", 'HOSTS = ("braid", *host_registry.stored("viewer-hosts"), "other")')):
            with self.subTest(path=path, needle=needle):
                self.assertIn(needle, (ROOT / path).read_text(encoding="utf-8"))

    def test_host_events_conversion_is_the_registry_spelling(self):
        # Plan row 7: each tooling host becomes the host-events spelling the parser accepts, as before.
        self.assertEqual({host: host_registry.spelling(host, "host-events") for host in tooling_hosts._SUPPORTED_HOSTS},
                         {"codex": "codex", "claude-code": "claude"})

    def test_membership_sites_refuse_hosts_outside_their_capability(self):
        # Procedure_006: a query for a capability a host does not have returns no such host.
        for host in ("claude-code", "opencode", "bogus"):
            with self.subTest(host=host):
                with self.assertRaises(tooling_host_events.HostEventError):
                    tooling_host_events.parse_host_events(host, b"", version="1.0.0")
                with self.assertRaises(tooling_incremental_usage.IncrementalUsageError):
                    tooling_incremental_usage.IncrementalUsageObserver(host)
        self.assertNotIn("codex", lightning_config.HOSTS)
        self.assertNotIn("opencode", tooling_evaluation.HOSTS)


class FeatureTablesTest(unittest.TestCase):
    def test_key_sets_equal_their_capability(self):
        self.assertEqual(table_problems(), [])

    def test_inline_key_sets_equal_their_capability(self):
        self.assertEqual(inline_table_problems(), [])

    def test_an_inline_key_without_the_capability_is_reported(self):
        # Mutation control (procedure_009): an inline table that gains or loses a host is reported.
        identity, runner = "agent_braid/tooling_model_identity.py", "agent_braid/lightning_runner.py"
        source = (ROOT / identity).read_text(encoding="utf-8")
        grown = source.replace('{"codex": "openai", "claude-code": "anthropic"}',
                               '{"codex": "openai", "claude-code": "anthropic", "pi": "x"}')
        source = (ROOT / runner).read_text(encoding="utf-8")
        shrunk = source.replace("shutil.which({'claude-code': 'claude', 'opencode': 'opencode'}[host])",
                                "shutil.which({'claude-code': 'claude', 'codex': 'codex'}[host])")
        self.assertEqual(inline_table_problems({identity: grown}), [f"{identity}:93"])
        self.assertEqual(len(inline_table_problems({runner: shrunk})), 1)
        patched = {**host_registry.CAPABILITIES, "lightning-run": ("claude-code",)}
        with mock.patch.object(host_registry, "CAPABILITIES", patched):
            self.assertEqual(len(inline_table_problems()), 3)

    def test_a_key_without_the_capability_is_reported(self):
        # Mutation control (procedure_009): a table that gains or loses a host is reported.
        grown = {"tooling_install._PROFILES": (lambda: {**tooling_install._PROFILES, "pi": None}, "plugin-assets", True)}
        shrunk = {"harness_hooks._MODELED": (lambda: {"claude": []}, "harness-gated", False)}
        self.assertEqual(table_problems(grown), ["tooling_install._PROFILES"])
        self.assertEqual(table_problems(shrunk), ["harness_hooks._MODELED"])
        grown = {"lightning_hosts.PARSERS": (lambda: {**lightning_hosts.PARSERS, "pi": None},
                                             "lightning-tool-classes", False)}
        shrunk = {"tooling_subscription._AUTH": (lambda: {"codex": "chatgpt"}, "tooling-measurement", False)}
        self.assertEqual(table_problems(grown), ["lightning_hosts.PARSERS"])
        self.assertEqual(table_problems(shrunk), ["tooling_subscription._AUTH"])

    def test_a_capability_change_is_reported(self):
        patched = {**host_registry.CAPABILITIES, "harness-inventory": ("claude-code", "codex")}
        with mock.patch.object(host_registry, "CAPABILITIES", patched):
            self.assertEqual(table_problems(), ["harness_components.HOST_SUPPORT"])
        patched = {**host_registry.CAPABILITIES, "lightning-run": ("claude-code", "codex")}
        with mock.patch.object(host_registry, "CAPABILITIES", patched):
            self.assertEqual(table_problems(), ["lightning_runner.CREDENTIALS"])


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
