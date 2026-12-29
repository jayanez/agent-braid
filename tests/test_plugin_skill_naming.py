# SPDX-License-Identifier: AGPL-3.0-only
"""SPEC-054 T002/T004: packaged plugin names and skill substitutions."""
import hashlib
import json
from pathlib import Path
import re
import shutil
import tempfile
import unittest

from agent_braid.plugin_opencode import SKILL_IDS
from agent_braid.plugin_package import inventory, verify_package
from agent_braid.tooling_assets import load_skill_bundle
from scripts.build_native_plugin import (HARNESS_SKILL, PLUGIN_ONLY_SKILLS, PREFIXED_TOKEN, ROOT, SKILL_SUBSTITUTIONS,
                                         check_package_names, package_skill)

NAME = 'agent-braid'
# SPEC-080 SC-005 as amended on 2026-12-24: seven skills by default; literals, independent of the build's own list.
POLICY_NAMES = {'analyze', 'plan', 'evidence', 'execute', 'recover', 'setup', 'telemetry-audit'}


def write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value))


def make_staging(root, harness=False):
    """Minimal marketplace tree using the real packaging transform; no runtime downloads."""
    plugin = root / 'plugins' / NAME
    write(plugin / 'plugin.json', {'name': NAME})
    write(plugin / '.claude-plugin/plugin.json', {'name': NAME})
    write(plugin / 'mcp.json', {'mcpServers': {NAME: {}}})
    write(plugin / '.mcp.json', {'mcpServers': {NAME: {}}})
    write(root / '.agents/plugins/marketplace.json', {'name': NAME, 'plugins': [{'name': NAME}]})
    write(root / '.claude-plugin/marketplace.json', {'name': NAME, 'plugins': [{'name': NAME}]})
    for skill in load_skill_bundle(source_checkout=True).skills:
        target = plugin / 'skills' / SKILL_SUBSTITUTIONS[skill.name] / 'SKILL.md'
        target.parent.mkdir(parents=True)
        target.write_text(package_skill(skill.content))
    for plugin_only in PLUGIN_ONLY_SKILLS + ((HARNESS_SKILL,) if harness else ()):
        shutil.copytree(ROOT / 'integrations/agent-braid/plugin' / plugin_only, plugin / 'skills' / plugin_only)
    return plugin


class SkillNamingTests(unittest.TestCase):
    def setUp(self):
        self._directory = tempfile.TemporaryDirectory()
        self.addCleanup(self._directory.cleanup)
        self.root = Path(self._directory.name) / 'default'
        self.plugin = make_staging(self.root)
        self.with_harness = Path(self._directory.name) / 'with-harness'
        self.harness_plugin = make_staging(self.with_harness, harness=True)

    def test_packaged_names_directories_and_pattern(self):
        check_package_names(self.root)
        directories = {x.name for x in (self.plugin / 'skills').iterdir()}
        self.assertEqual(directories, POLICY_NAMES)
        for directory in directories:
            text = (self.plugin / 'skills' / directory / 'SKILL.md').read_text()
            name = re.search(r'^name: (\S+)$', text, re.M).group(1)
            self.assertEqual(name, directory)
            self.assertRegex(name, r'^[a-z0-9]+(-[a-z0-9]+)*$')
            self.assertLessEqual(len(name), 64)
            self.assertIsNone(PREFIXED_TOKEN.search(text))

    def test_bodies_equal_canonical_after_declared_substitutions_only(self):
        for skill in load_skill_bundle(source_checkout=True).skills:
            packaged = (self.plugin / 'skills' / SKILL_SUBSTITUTIONS[skill.name] / 'SKILL.md').read_text()
            expected = skill.content
            for old, new in SKILL_SUBSTITUTIONS.items():
                expected = expected.replace(old, new)
            self.assertEqual(packaged, expected)
            self.assertEqual(hashlib.sha256(skill.content.encode()).hexdigest(), skill.sha256)
        analyze = (self.plugin / 'skills/analyze/SKILL.md').read_text()
        self.assertIn('use `plan`', analyze)

    def test_inventory_verification_ignores_provenance_keys(self):
        write(self.plugin / 'provenance.json', {'skillNaming': {'substitutions': SKILL_SUBSTITUTIONS}})
        write(self.plugin / 'package-inventory.json', {
            'schema': 'agent-braid-plugin-package/v1', 'version': '0.0.0', 'files': inventory(self.plugin)})
        verify_package(self.plugin)

    def test_telemetry_audit_skill_is_plugin_only_cli_based_and_advisory(self):
        text = (self.plugin / 'skills/telemetry-audit/SKILL.md').read_text()
        self.assertIn('telemetry audit-logs', text)
        self.assertIn('plugin doctor', text)
        self.assertIn('never as an MCP tool', text)
        for refusal in ('transcripts', 'private destination', 'registry', 'upload'):
            self.assertIn(refusal, text)
        self.assertIn('causality', text)
        # The audit reads the logs of one host (telemetry_audit.default_cache_root), and the skill says so.
        self.assertIn('only the MCP logs that Claude Code writes', text)
        self.assertIn('never a log of Codex or OpenCode', text)
        self.assertIn('Always say that the log side is Claude Code only', text)
        self.assertNotIn('telemetry-audit', {skill.name for skill in load_skill_bundle(source_checkout=True).skills})
        self.assertIn('telemetry-audit', (self.plugin / 'skills/setup/SKILL.md').read_text())

    def test_unmapped_prefixed_reference_fails(self):
        path = self.plugin / 'skills/plan/SKILL.md'
        path.write_text(path.read_text() + '\nSee agent-braid-analyze.\n')
        with self.assertRaisesRegex(ValueError, 'prefixed skill token'):
            check_package_names(self.root)

    def test_unsubstituted_canonical_skill_fails(self):
        skill = next(x for x in load_skill_bundle(source_checkout=True).skills if x.name == 'agent-braid-plan')
        (self.plugin / 'skills/plan/SKILL.md').write_text(skill.content)
        with self.assertRaisesRegex(ValueError, 'frontmatter name differs'):
            check_package_names(self.root)

    def test_tampered_server_key_fails(self):
        for filename in ('mcp.json', '.mcp.json'):
            with self.subTest(filename):
                path = self.plugin / filename
                original = path.read_text()
                write(path, {'mcpServers': {'agent_braid': {}}})
                with self.assertRaisesRegex(ValueError, 'server key'):
                    check_package_names(self.root)
                path.write_text(original)
        check_package_names(self.root)

    def test_tampered_plugin_and_marketplace_names_fail(self):
        for relative in ('plugins/agent-braid/plugin.json', 'plugins/agent-braid/.claude-plugin/plugin.json',
                         '.agents/plugins/marketplace.json', '.claude-plugin/marketplace.json'):
            with self.subTest(relative):
                path = self.root / relative
                original = path.read_text()
                write(path, {'name': 'agent-braid-plugin', 'plugins': [{'name': 'agent-braid'}]})
                with self.assertRaises(ValueError):
                    check_package_names(self.root)
                path.write_text(original)

    def test_the_companion_is_the_only_second_name_and_only_when_it_is_asked_for(self):
        market = self.root / '.claude-plugin/marketplace.json'
        for second in ('agent-braid-notify', 'agent-braid-other'):
            write(market, {'name': NAME, 'plugins': [{'name': NAME}, {'name': second}]})
            with self.assertRaisesRegex(ValueError, 'entry name'):
                check_package_names(self.root)
        with self.assertRaisesRegex(ValueError, 'entry name'):
            check_package_names(self.root, notices=True)
        write(market, {'name': NAME, 'plugins': [{'name': NAME}]})
        with self.assertRaisesRegex(ValueError, 'entry name'):
            check_package_names(self.root, notices=True)
        check_package_names(self.root)

    def test_renamed_directory_fails(self):
        (self.plugin / 'skills/plan').rename(self.plugin / 'skills/planning')
        with self.assertRaisesRegex(ValueError, 'skill directories'):
            check_package_names(self.root)

    def test_every_packaged_skill_carries_metadata_license_only(self):
        # SPEC-080 T014/T005 (SC-005): every packaged skill, including the plugin-only and opt-in ones.
        for directory in POLICY_NAMES | {'harness'}:
            head = (self.harness_plugin / 'skills' / directory / 'SKILL.md').read_text().partition('\n---\n')[0]
            self.assertIn('\nmetadata:\n  license: CC-BY-SA-4.0', head, directory)
            self.assertNotRegex(head, r'(?m)^license:', directory)
            # Only the harness skill declares the optional compatibility field (SPEC-080 OD-2).
            expected = {'name', 'description', 'metadata'} | ({'compatibility'} if directory == 'harness' else set())
            self.assertEqual(set(re.findall(r'(?m)^([a-z-]+):', head)), expected, directory)

    def test_frontmatter_guards_fail_the_build_check_with_a_mutation_control_each(self):
        # SPEC-080 T014 (SC-005). The control passes; only the guarded property differs.
        metadata = '\nmetadata:\n  license: CC-BY-SA-4.0'
        cases = {
            'top-level license': (metadata + '\ncompatibility: CC-BY-SA-4.0',
                                  metadata + '\nlicense: CC-BY-SA-4.0', 'metadata.license, not top level'),
            'missing metadata.license': (metadata + '\n  owner: agent-braid', '\nmetadata:\n  owner: agent-braid',
                                         'metadata.license is missing'),
            'unknown top-level key': (metadata + '\ncompatibility: Requires a shell.', metadata + '\nallowed-tools: Bash',
                                      'unsupported skill frontmatter field allowed-tools'),
            'wrong metadata.license': (metadata + '\n  owner: agent-braid', '\nmetadata:\n  license: MIT',
                                       'license must be CC-BY-SA-4.0'),
        }
        for directory in ('setup', 'telemetry-audit', 'harness', 'plan'):
            path = self.harness_plugin / 'skills' / directory / 'SKILL.md'
            original = path.read_text()
            # The controls add a compatibility line, so drop harness's own one (optional) first.
            base = re.sub(r'(?m)^compatibility: .*\n', '', original, count=1)
            for label, (control, mutation, message) in cases.items():
                with self.subTest(directory=directory, guard=label):
                    self.assertIn(metadata + '\n', base)
                    path.write_text(base.replace(metadata, control, 1))
                    check_package_names(self.with_harness, harness=True)
                    path.write_text(base.replace(metadata, mutation, 1))
                    with self.assertRaisesRegex(ValueError, re.escape(message)):
                        check_package_names(self.with_harness, harness=True)
                    path.write_text(original)
        check_package_names(self.with_harness, harness=True)

    def test_harness_is_plugin_only_and_ships_alone(self):
        # SPEC-080 T005 (SC-005); byte identity against the real build is in test_native_plugin_build.
        self.assertEqual(sorted(x.name for x in (self.harness_plugin / 'skills/harness').iterdir()), ['SKILL.md'])
        self.assertNotIn('harness', {skill.name for skill in load_skill_bundle(source_checkout=True).skills})

    def test_the_skill_set_is_exact_with_and_without_the_opt_in_with_a_control_each(self):
        # SPEC-080 SC-005 as amended on 2026-12-24. Controls: both stagings pass before and after each mutation.
        check_package_names(self.root)
        check_package_names(self.with_harness, harness=True)
        for root, harness in ((self.root, True), (self.with_harness, False)):
            with self.subTest(harness=harness), self.assertRaisesRegex(ValueError, 'skill directories'):
                check_package_names(root, harness=harness)
        for root, harness in ((self.root, False), (self.with_harness, True)):
            with self.subTest(extra=True, harness=harness):
                skills = root / 'plugins' / NAME / 'skills'
                extra = skills / 'inspect'
                shutil.copytree(skills / 'setup', extra)
                (extra / 'SKILL.md').write_text((extra / 'SKILL.md').read_text().replace('name: setup', 'name: inspect', 1))
                with self.assertRaisesRegex(ValueError, 'skill directories'):
                    check_package_names(root, harness=harness)
                shutil.rmtree(extra)
                check_package_names(root, harness=harness)

    def test_the_opencode_doctor_reserves_the_opt_in_name_too(self):
        # SPEC-080 amendment of 2026-12-24: harness stays reserved although the default build does not carry it.
        self.assertEqual(sorted(SKILL_IDS), sorted(POLICY_NAMES | {'harness'}))

    def test_package_skill_rejects_unknown_canonical_name(self):
        with self.assertRaises(ValueError):
            package_skill('---\nname: agent-braid-other\n---\nbody\n')


if __name__ == '__main__':
    unittest.main()
