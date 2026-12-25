# SPDX-License-Identifier: AGPL-3.0-only
"""SPEC-068 T004: the native build emits the OpenCode package without touching host-read files (D12)."""
import gzip
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest import mock
import zipfile

from agent_braid.plugin_package import inventory, verify_package
from scripts import build_native_plugin
from scripts.build_native_plugin import (OPENCODE_SOURCE, ROOT, VERSION, assemble, check_package_names,
                                         opencode_package_json)

OPENCODE_FILES = {'package.json', 'opencode/index.js'}
HOST_READ_EXACT = ('plugin.json', '.claude-plugin/plugin.json', 'mcp.json', '.mcp.json', 'launch')
MARKETPLACES = ('.agents/plugins/marketplace.json', '.claude-plugin/marketplace.json')
_REAL_RUN = subprocess.run


def _fake_run(command, **options):
    """Stand in for the wheel build and pip installs; Git calls stay real. No network is used."""
    command = [str(x) for x in command]
    if command[0] == 'git':
        return _REAL_RUN(command, **options)
    if '--wheel' in command:
        outdir = Path(command[command.index('--outdir') + 1])
        outdir.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(outdir / 'agent_braid-0-py3-none-any.whl', 'w') as archive:
            archive.writestr('agent_braid/__init__.py', 'fixture wheel')


def _fake_extract(archive, destination, expected):
    runtime = Path(destination) / 'python'
    (runtime / 'lib/python3.12/site-packages').mkdir(parents=True)
    (runtime / 'bin').mkdir()
    (runtime / 'bin/python3.12').write_bytes(b'#!fixture\n')
    return runtime


def host_read_differences(left, right):
    """Names of files Codex or Claude Code read that differ between two built marketplaces."""
    left, right = Path(left), Path(right)
    plugin = 'plugins/agent-braid/'
    names = [plugin + x for x in HOST_READ_EXACT] + list(MARKETPLACES)
    names += [plugin + x for x in inventory(left / plugin) if x.startswith(('skills/', 'runtime/'))]
    names += [plugin + x for x in inventory(right / plugin) if x.startswith(('skills/', 'runtime/'))]
    return sorted(x for x in set(names)
                  if not (left / x).is_file() or not (right / x).is_file() or (left / x).read_bytes() != (right / x).read_bytes())


class OpenCodeBuildTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.scratch = tempfile.TemporaryDirectory()
        cls.base = Path(cls.scratch.name)
        cls.with_target = cls._build(cls.base / 'with')
        cls.without_target = cls._build(cls.base / 'without', include_opencode=False)

    @classmethod
    def tearDownClass(cls):
        cls.scratch.cleanup()

    @classmethod
    def _build(cls, output, **options):
        with mock.patch.object(build_native_plugin.subprocess, 'run', _fake_run), \
                mock.patch.object(build_native_plugin, '_download'), \
                mock.patch.object(build_native_plugin, 'extract_runtime', _fake_extract), \
                mock.patch.object(build_native_plugin, 'prepare_bytecode', return_value={'mode': 'fixture'}):
            return Path(assemble(output, cls.base / 'cache', platforms=['macos-arm64'], allow_dirty=True,
                                 **options)['marketplace'])

    @property
    def plugin(self):
        return self.with_target / 'plugins/agent-braid'

    def copy_marketplace(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        copy = Path(directory.name) / 'market'
        shutil.copytree(self.with_target, copy, symlinks=True)
        return copy

    def test_package_json_is_exactly_the_contract_and_declares_no_dependencies(self):
        value = json.loads((self.plugin / 'package.json').read_text())
        self.assertEqual(value, {'name': 'agent-braid', 'version': VERSION, 'type': 'module', 'private': True,
                                 'license': 'AGPL-3.0-only', 'exports': {'.': './opencode/index.js'}})
        self.assertFalse([key for key in value if 'ependenc' in key])

    def test_entry_is_the_one_tracked_source(self):
        self.assertEqual((self.plugin / 'opencode/index.js').read_bytes(), OPENCODE_SOURCE.read_bytes())

    def test_inventory_provenance_and_verification_cover_the_new_files(self):
        self.assertEqual(verify_package(self.plugin)['status'], 'verified')
        files = json.loads((self.plugin / 'package-inventory.json').read_text())['files']
        provenance = json.loads((self.plugin / 'provenance.json').read_text())
        self.assertEqual(provenance['hosts'], ['codex', 'claude', 'opencode'])

    def test_d12_host_read_files_are_byte_identical_without_the_target(self):
        self.assertEqual(host_read_differences(self.with_target, self.without_target), [])
        # Manifests, MCP configs, launcher, skills and runtime are really compared, not an empty set.
        self.assertTrue(any(x.startswith('skills/') for x in inventory(self.plugin)))
        self.assertTrue(any(x.startswith('runtime/') for x in inventory(self.plugin)))

    def test_d12_inventory_and_provenance_differ_only_by_added_entries(self):
        before, after = inventory(self.without_target / 'plugins/agent-braid'), inventory(self.plugin)
        self.assertEqual(set(after) - set(before), OPENCODE_FILES)
        self.assertEqual(set(before) - set(after), set())
        for name in set(before) - {'provenance.json'}:
            self.assertEqual(before[name], after[name], name)
        old = json.loads((self.without_target / 'plugins/agent-braid/provenance.json').read_text())
        new = json.loads((self.plugin / 'provenance.json').read_text())
        self.assertNotIn('hosts', old)
        # The gzip timestamp makes the source archive digest differ between any two builds.
        for value in (old, new):
            value['correspondingSource'].pop('sha256')
        self.assertEqual({key: value for key, value in new.items() if key != 'hosts'}, old)

    def test_seven_skills_by_default_and_the_harness_skill_only_on_request(self):
        # SPEC-080 SC-005 as amended on 2026-12-24: one skills tree serves Claude Code, Codex and OpenCode.
        seven = {'analyze', 'plan', 'evidence', 'execute', 'recover', 'setup', 'telemetry-audit'}
        source = (ROOT / 'integrations/agent-braid/plugin/harness/SKILL.md').read_bytes()
        opt_in = self._build(self.base / 'harness', include_harness=True)
        for market, names in ((self.with_target, seven), (self.without_target, seven), (opt_in, seven | {'harness'})):
            with self.subTest(market=market.name):
                plugin = market / 'plugins/agent-braid'
                self.assertEqual({x.name for x in (plugin / 'skills').iterdir()}, names)
                self.assertEqual(verify_package(plugin)['status'], 'verified')
                provenance = json.loads((plugin / 'provenance.json').read_text())
                self.assertEqual(provenance.get('experimentalSkills'), ['harness'] if 'harness' in names else None)
        self.assertEqual((opt_in / 'plugins/agent-braid/skills/harness/SKILL.md').read_bytes(), source)

    def test_build_without_the_target_emits_no_opencode_file(self):
        plugin = self.without_target / 'plugins/agent-braid'
        self.assertFalse(any((plugin / x).exists() for x in OPENCODE_FILES))
        self.assertEqual(verify_package(plugin)['status'], 'verified')

    def test_negative_wrong_package_name(self):
        market = self.copy_marketplace()
        path = market / 'plugins/agent-braid/package.json'
        path.write_text(json.dumps({**json.loads(path.read_text()), 'name': 'agent-braid-plugin'}))
        with self.assertRaisesRegex(ValueError, 'package.json name'):
            check_package_names(market, opencode=True)

    def test_negative_declared_dependency(self):
        market = self.copy_marketplace()
        path = market / 'plugins/agent-braid/package.json'
        for key in ('dependencies', 'devDependencies', 'optionalDependencies', 'peerDependencies'):
            with self.subTest(key):
                path.write_text(json.dumps({**opencode_package_json(), key: {'left-pad': '1.3.0'}}))
                with self.assertRaisesRegex(ValueError, 'declares dependencies'):
                    check_package_names(market, opencode=True)

    def test_negative_manifest_off_contract(self):
        market = self.copy_marketplace()
        path = market / 'plugins/agent-braid/package.json'
        for change in ({'exports': {'.': './index.js'}}, {'type': 'commonjs'}, {'private': False}, {'main': 'x.js'}):
            with self.subTest(change):
                path.write_text(json.dumps({**opencode_package_json(), **change}))
                with self.assertRaisesRegex(ValueError, 'differs from the contract'):
                    check_package_names(market, opencode=True)

    def test_negative_missing_package_or_entry(self):
        market = self.copy_marketplace()
        (market / 'plugins/agent-braid/opencode/index.js').unlink()
        with self.assertRaisesRegex(ValueError, 'index.js is missing'):
            check_package_names(market, opencode=True)
        (market / 'plugins/agent-braid/package.json').unlink()
        with self.assertRaisesRegex(ValueError, 'package.json is missing'):
            check_package_names(market, opencode=True)
        check_package_names(market)  # a target-less package needs neither file

    def test_negative_symlink_in_the_plugin_directory(self):
        market = self.copy_marketplace()
        (market / 'plugins/agent-braid/opencode/alias.js').symlink_to('index.js')
        with self.assertRaisesRegex(ValueError, 'symlink'):
            check_package_names(market, opencode=True)

    def test_negative_drift_in_a_host_read_file(self):
        market = self.copy_marketplace()
        for name in ('mcp.json', '.mcp.json', 'launch', 'skills/plan/SKILL.md'):
            with self.subTest(name):
                path = market / 'plugins/agent-braid' / name
                original = path.read_bytes()
                self.addCleanup(path.write_bytes, original)
                path.write_bytes(original + b'\n')
                self.assertEqual(host_read_differences(market, self.without_target), ['plugins/agent-braid/' + name])
                with self.assertRaisesRegex(ValueError, 'inventory changed'):
                    verify_package(market / 'plugins/agent-braid')
                path.write_bytes(original)
        self.assertEqual(host_read_differences(market, self.without_target), [])

    def test_negative_untracked_symlinked_or_missing_entry_source_never_ships(self):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            subprocess.run(['git', 'init', '-q', str(root)], check=True)
            source = root / 'index.js'
            source.write_text('export default {}\n')
            (root / 'real.js').write_text('export default {}\n')
            with mock.patch.object(build_native_plugin, 'OPENCODE_SOURCE', source):
                with self.subTest('untracked'), self.assertRaisesRegex(ValueError, 'tracked regular file'):
                    build_native_plugin.copy_tracked_opencode_entry(root / 'out/index.js')
                subprocess.run(['git', '-C', str(root), 'add', '--', 'index.js', 'real.js'], check=True)
                source.unlink()
                source.symlink_to('real.js')  # tracked-looking and resolvable: only the symlink check can refuse it
                with self.subTest('symlink'), self.assertRaisesRegex(ValueError, 'tracked regular file'):
                    build_native_plugin.copy_tracked_opencode_entry(root / 'out/index.js')
                source.unlink()
                with self.subTest('missing'), self.assertRaisesRegex(ValueError, 'tracked regular file'):
                    build_native_plugin.copy_tracked_opencode_entry(root / 'out/index.js')


class BuilderPathTests(unittest.TestCase):
    """alpha.8: the package must not carry the builder's local paths (console scripts, direct_url.json)."""

    def setUp(self):
        self.scratch = tempfile.TemporaryDirectory()
        self.addCleanup(self.scratch.cleanup)
        self.root = Path(self.scratch.name)
        self.fake_home = '/Users/fixture-builder'

    def _site(self):
        site = self.root / 'runtime/lib/python3.12/site-packages'
        (site / 'bin').mkdir(parents=True)
        (site / 'bin/mcp').write_text(f'#!{self.fake_home}/src/.venv/bin/python\nimport mcp\n')
        info = site / 'agent_braid-0.dist-info'
        info.mkdir()
        (info / 'direct_url.json').write_text(json.dumps({'url': f'file://{self.fake_home}/build/agent_braid-0.whl'}))
        (info / 'METADATA').write_text('Name: agent-braid\n')
        (info / 'RECORD').write_bytes(b'agent_braid/__init__.py,sha256=x,1\r\n../../bin/mcp,sha256=y,2\r\n'
                                      b'agent_braid-0.dist-info/direct_url.json,sha256=z,3\r\n'
                                      b'agent_braid-0.dist-info/METADATA,,\r\n')
        return site, info

    def test_drop_removes_scripts_and_direct_url_and_their_record_lines_only(self):
        site, info = self._site()
        removed = build_native_plugin.drop_target_install_artifacts(site)
        self.assertEqual(removed, ['bin/mcp', 'agent_braid-0.dist-info/direct_url.json'])
        self.assertFalse((site / 'bin').exists())
        self.assertFalse((info / 'direct_url.json').exists())
        self.assertEqual((info / 'RECORD').read_bytes(),
                         b'agent_braid/__init__.py,sha256=x,1\r\nagent_braid-0.dist-info/METADATA,,\r\n')
        build_native_plugin.check_no_builder_paths(site.parent.parent.parent, [self.fake_home])

    def test_guard_stops_a_package_that_contains_a_local_path(self):
        site, _ = self._site()
        with self.assertRaisesRegex(ValueError, 'bin/mcp'):
            build_native_plugin.check_no_builder_paths(self.root, [self.fake_home])

    def test_guard_ignores_unrelated_absolute_paths(self):
        (self.root / 'third_party.so').write_bytes(b'\0/Users/runner/work/cryptography/src\0#!/usr/bin/env python3\n')
        build_native_plugin.check_no_builder_paths(self.root, [self.fake_home, '/Users/fixture-builder/checkout'])

    def test_assemble_runs_the_guard_on_the_built_plugin(self):
        output = self.root / 'out'
        with mock.patch.object(build_native_plugin.subprocess, 'run', side_effect=_fake_run), \
                mock.patch.object(build_native_plugin, 'extract_runtime', side_effect=_fake_extract), \
                mock.patch.object(build_native_plugin, '_download'), \
                mock.patch.object(build_native_plugin, 'prepare_bytecode', return_value={'mode': 'fixture'}), \
                mock.patch.object(build_native_plugin, 'check_no_builder_paths') as guard:
            assemble(output, self.root / 'cache', platforms=['macos-arm64'], allow_dirty=True)
        needles = [str(n) for n in guard.call_args.args[1]]
        self.assertIn(str(build_native_plugin.ROOT), needles)
        self.assertIn(str(output.resolve().parent), needles)
        self.assertIn(str((self.root / 'cache').resolve()), needles)
        self.assertTrue(guard.call_args.args[0].name.startswith('.plugin-build-'), 'the guard sees the whole marketplace, sources included')


class ReproducibleBuildTests(unittest.TestCase):
    """Two builds of one commit at different paths: same bytes, and no build, cache or checkout path inside."""

    def setUp(self):
        self.scratch = tempfile.TemporaryDirectory()
        self.addCleanup(self.scratch.cleanup)
        self.root = Path(self.scratch.name)

    def _build(self, place):
        environments = []

        def run(command, **options):
            if '--wheel' in [str(x) for x in command]:
                environments.append(options.get('env') or {})
            return _fake_run(command, **options)

        output = self.root / place / 'nested' / 'market'
        with mock.patch.object(build_native_plugin.subprocess, 'run', side_effect=run), \
                mock.patch.object(build_native_plugin, 'extract_runtime', side_effect=_fake_extract), \
                mock.patch.object(build_native_plugin, '_download'), \
                mock.patch.object(build_native_plugin, 'prepare_bytecode', return_value={'mode': 'fixture'}):
            built = assemble(output, self.root / place / 'runtime-cache', platforms=['macos-arm64'], allow_dirty=True)
        return output, environments, built['treeSha256']

    @staticmethod
    def _files(tree):
        return {path.relative_to(tree).as_posix(): path.read_bytes()
                for path in sorted(tree.rglob('*')) if path.is_file()}

    def test_two_builds_at_different_paths_are_byte_identical_and_name_no_local_path(self):
        first, first_env, first_digest = self._build('first-builder')
        second, second_env, second_digest = self._build('second')
        epoch = subprocess.check_output(['git', 'log', '-1', '--format=%ct', 'HEAD'],
                                        cwd=build_native_plugin.ROOT, text=True).strip()
        self.assertEqual([env.get('SOURCE_DATE_EPOCH') for env in first_env + second_env], [epoch, epoch])
        lock = build_native_plugin.BUILD_TOOLS_LOCK
        self.assertEqual({env.get('PIP_CONSTRAINT') for env in first_env + second_env}, {lock.as_uri()})
        self.assertRegex(lock.read_text(), r'(?m)^setuptools==[0-9.]+ ')
        self.assertEqual(first_digest, second_digest)
        left, right = self._files(first), self._files(second)
        self.assertEqual(sorted(left), sorted(right))
        self.assertEqual([name for name in left if left[name] != right[name]], [])
        needles = [os.fsencode(str(x)) for x in (self.root, self.root.resolve(), build_native_plugin.ROOT)]
        for name, data in left.items():
            self.assertFalse(any(needle in data for needle in needles), name)
        # The archive is compressed, so check its members too.
        source = first / f'sources/agent-braid-{VERSION}-source.tar.gz'
        members = subprocess.check_output(['tar', '-tzvf', str(source)], text=True)
        self.assertFalse(any(os.fsdecode(n) in members for n in needles))

    def test_the_tree_digest_covers_every_byte_and_the_executable_bit(self):
        output, _, digest = self._build('digest')
        launch, market = output / 'plugins/agent-braid/launch', output / '.claude-plugin/marketplace.json'
        launch.chmod(0o644)
        self.assertNotEqual(build_native_plugin.tree_digest(output), digest)
        launch.chmod(0o755)
        self.assertEqual(build_native_plugin.tree_digest(output), digest)
        market.write_text(market.read_text() + ' ')
        self.assertNotEqual(build_native_plugin.tree_digest(output), digest)

    def test_source_archive_ignores_checkout_path_owner_and_file_times(self):
        archives = []
        for index, place in enumerate(('a', 'b/deeper')):
            checkout = self.root / place / 'checkout'
            (checkout / 'pkg').mkdir(parents=True)
            (checkout / 'pkg/tool.sh').write_text('#!/bin/sh\n')
            (checkout / 'pkg/tool.sh').chmod(0o775)
            (checkout / 'README').write_text('text\n')
            (checkout / 'README').chmod(0o664)
            for path in (checkout / 'pkg/tool.sh', checkout / 'README'):
                os.utime(path, (1_000_000 + index * 777, 1_000_000 + index * 777))
            target = self.root / place / 'source.tar.gz'
            build_native_plugin.write_source_archive(target, checkout, ['pkg/tool.sh', 'README', 'README'], 1_700_000_000)
            archives.append(target)
        self.assertEqual(archives[0].read_bytes(), archives[1].read_bytes())
        with gzip.open(archives[0]) as stream:
            stream.read()
        self.assertEqual(archives[0].read_bytes()[4:8], b'\0\0\0\0', 'gzip header time is zero')
        import tarfile
        with tarfile.open(archives[0]) as archive:
            members = archive.getmembers()
        self.assertEqual([m.name for m in members], ['README', 'pkg/tool.sh'])
        self.assertEqual({(m.uid, m.gid, m.uname, m.gname, m.mtime) for m in members}, {(0, 0, '', '', 1_700_000_000)})
        self.assertEqual([m.mode for m in members], [0o644, 0o755])
        self.assertEqual([m.pax_headers for m in members], [{}, {}])


if __name__ == '__main__':
    unittest.main()
