# SPDX-License-Identifier: AGPL-3.0-only
"""SPEC-068 T004: the native build emits the OpenCode package without touching host-read files (D12)."""
import gzip
import hashlib
import io
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import tomllib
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

    def launched(self, path, system='Darwin arm64'):
        """Run `launch` of the package in a repository that carries programs, with a runtime that shows its PATH."""
        market = self.copy_marketplace()
        plugin, tools, repository = market / 'plugins/agent-braid', market.parent / 'the tools', market.parent / 'repository'
        python = plugin / 'runtime/macos-arm64/bin/python3.12'
        python.write_text('#!/bin/sh\nprintf "%s\\n" "$PATH"\n')
        name, machine = system.split()
        tools.mkdir()
        (tools / 'uname').write_text(f'#!/bin/sh\ncase "$1" in -s) echo {name} ;; -m) echo {machine} ;; esac\n')
        for directory in (repository, repository / 'bin'):
            directory.mkdir()
            for program in ('dirname', 'uname', 'git', 'sh', 'printf'):
                (directory / program).write_text(f'#!/bin/sh\necho {program} >> "{market.parent}/started"\n')
        for program in (python, *tools.iterdir(), *repository.glob('*'), *repository.glob('bin/*')):
            program.chmod(0o755)
        result = subprocess.run([str(plugin / 'launch'), 'plugin', 'doctor'], cwd=repository, capture_output=True, text=True,
                                env={'PATH': path.format(tools=tools)})
        return result, (market.parent / 'started').exists(), str(tools)

    def test_launch_starts_no_program_from_a_relative_entry_of_path(self):
        for path in ('.:{tools}:/usr/bin:/bin', ':{tools}:/usr/bin:/bin', './bin:{tools}:/usr/bin:/bin', 'bin:{tools}::/usr/bin:/bin:',
                     '~/bin:{tools}:.:/usr/bin:/bin:..', '{tools}:/usr/bin:/bin'):
            with self.subTest(path):
                result, started, tools = self.launched(path)
                self.assertEqual((result.returncode, result.stdout, started), (0, f'{tools}:/usr/bin:/bin\n', False), result.stderr)
        if (os.uname().sysname, os.uname().machine) == ('Darwin', 'arm64'):  # the system's own `uname` answers
            for path in ('', '.', 'bin:.:'):
                with self.subTest(path):
                    result, started, _ = self.launched(path)
                    self.assertEqual((result.stdout, started), ('/usr/bin:/bin\n', False), result.stderr)

    def test_launch_finds_its_own_directory_without_a_program(self):
        """Without `dirname` the directory was the current one, which can be a repository that carries a runtime."""
        result, started, tools = self.launched('{tools}')  # `uname` and nothing else
        self.assertEqual((result.returncode, result.stdout, started), (0, f'{tools}\n', False), result.stderr)
        launch = self.copy_marketplace() / 'plugins/agent-braid/launch'
        result = subprocess.run(['/bin/sh', 'launch'], cwd=launch.parent, capture_output=True, text=True)
        self.assertEqual((result.returncode, result.stderr), (2, 'Agent Braid: start launch by its path\n'))

    def test_launch_names_an_unsupported_platform_and_the_fallback(self):
        for system in ('Darwin x86_64', 'Linux aarch64', 'MINGW64_NT-10.0 x86_64'):
            with self.subTest(system):
                result, _, _ = self.launched('{tools}:/usr/bin:/bin', system)
                self.assertEqual((result.returncode, result.stdout), (2, ''))
                for text in (f'Unsupported platform: {system}', 'Apple silicon', 'glibc 2.28', 'docs/tooling/INSTALL.md'):
                    self.assertIn(text, result.stderr)
                self.assertEqual('Rosetta' in result.stderr, system == 'Darwin x86_64')

    def test_the_provenance_names_the_build_tools(self):
        provenance = json.loads((self.plugin / 'provenance.json').read_text())
        lock = (ROOT / 'requirements-build.txt').read_bytes()
        self.assertEqual(provenance['buildToolsLockSha256'], hashlib.sha256(lock).hexdigest())
        self.assertIn(f"\nsetuptools=={provenance['setuptoolsVersion']} ".encode(), lock)

    def test_a_missing_build_package_is_one_line(self):
        with tempfile.TemporaryDirectory() as name:  # -S: no installed package is found
            result = _REAL_RUN([sys.executable, '-S', '-B', str(ROOT / 'scripts/build_native_plugin.py'), '--output', f'{name}/o',
                                '--cache', f'{name}/c'], capture_output=True, text=True)
            self.assertEqual(os.listdir(name), [])
        self.assertEqual((result.returncode, result.stdout), (1, ''))
        self.assertRegex(result.stderr, r'\AThe Python package build is missing; run: .*requirements-build\.txt\n\Z')
        with mock.patch.object(build_native_plugin.importlib.util, 'find_spec', return_value=mock.Mock(origin=None)), \
                self.assertRaises(SystemExit):  # a directory named `build`
            build_native_plugin.require_build_package()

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


class PluginOnlySkillTests(unittest.TestCase):
    """The skills that only the plugin has are copied from tracked regular files, as the workflows are."""

    def test_an_ignored_file_and_a_link_in_a_skill_directory_never_ship(self):
        source = ROOT / 'integrations/agent-braid/plugin/setup'
        ignored, link = source / '.DS_Store', source / '.env'  # both names are in .gitignore, so the tree stays clean
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        secret = Path(scratch.name) / 'secret'
        secret.write_text('not for the package\n')
        for path in (ignored, link):
            self.assertFalse(os.path.lexists(path), f'{path.name} is in the way')
            self.addCleanup(path.unlink, missing_ok=True)
        ignored.write_text('ignored\n')
        link.symlink_to(secret)
        self.assertEqual(_REAL_RUN(['git', 'status', '--porcelain', '--', str(source)], cwd=ROOT,
                                   capture_output=True, check=True).stdout, b'')
        output = Path(scratch.name) / 'out'
        with mock.patch.object(build_native_plugin.subprocess, 'run', side_effect=_fake_run), \
                mock.patch.object(build_native_plugin, 'extract_runtime', side_effect=_fake_extract), \
                mock.patch.object(build_native_plugin, '_download'), \
                mock.patch.object(build_native_plugin, 'prepare_bytecode', return_value={'mode': 'fixture'}):
            assemble(output, Path(scratch.name) / 'cache', platforms=['macos-arm64'], allow_dirty=True)
        tracked = _REAL_RUN(['git', 'ls-files', '-z', '--', '.'], cwd=source, capture_output=True, check=True).stdout
        packaged = output / 'plugins/agent-braid/skills/setup'
        self.assertEqual(sorted(str(path.relative_to(packaged)) for path in packaged.rglob('*') if not path.is_dir()),
                         sorted(os.fsdecode(name) for name in tracked.split(b'\0') if name))


class RuntimeLicenseTests(unittest.TestCase):
    """The package names each library inside its Python runtimes with its licence text, or it is not built."""
    ELF, MACH_O = b'\x7fELF', b'\xcf\xfa\xed\xfe'

    def setUp(self):
        self.scratch = tempfile.TemporaryDirectory()
        self.addCleanup(self.scratch.cleanup)
        self.root = Path(self.scratch.name)
        self.source = build_native_plugin.RUNTIME_LICENSES
        self.listed = json.loads((self.source / 'libraries.json').read_text())
        self.crates = json.loads((self.source / 'crates.json').read_text())
        lock = json.loads((ROOT / 'integrations/agent-braid/plugin/runtime-lock.json').read_text())
        self.archives = {platform: entry['sha256'] for platform, entry in lock['platforms'].items()}

    def runtime(self, platform):
        """What the check reads of a runtime: its native files, and the packages with theirs."""
        runtime = Path(tempfile.mkdtemp(dir=self.root)) / 'python'
        magic = self.MACH_O if platform == 'macos-arm64' else self.ELF
        for name in ('bin/python3.12', 'lib/python3.12/config-3.12-x/python.o',
                     'lib/python3.12/lib-dynload/_crypt.cpython-312-x.so'):
            self.write(runtime / name, magic)
        self.write(runtime / 'lib/python3.12/os.py', b'pass')
        for name, wheel in self.listed['runtimes'][platform]['wheels'].items():
            self.package(runtime, name, wheel['version'], native=magic, sboms=self.sboms(name))
        self.package(runtime, 'plain', '1')
        return runtime

    @staticmethod
    def crate(crate, **changed):
        return {'name': crate['name'], 'version': crate['version'], 'purl': f"pkg:cargo/{crate['name']}@{crate['version']}",
                'hashes': [{'alg': 'SHA-256', 'content': crate['sha256']}], **changed}

    def sboms(self, name, *more):
        """The SBOMs of a wheel, with every crate of the list, its own crates and what `more` adds."""
        own = [{'name': x['name'], 'version': x['version'], 'purl': f"pkg:cargo/{x['name']}@{x['version']}?download_url=file://."}
               for x in self.crates['ownCrates'] if x['partOf'] == name]
        if own:  # as in a real SBOM, the library that the crate builds is a part of it with a name of its own
            own[0]['components'] = [{'name': own[0]['name'].replace('-', '_'), 'version': own[0]['version'],
                                     'purl': own[0]['purl'] + '#src/lib.rs'}]
        rust = {'metadata': {'component': own[0] if own else {}},
                'components': [*own[1:], *map(self.crate, self.crates['crates']), *more]}
        library = {'metadata': {}, 'components': [{'name': 'openssl', 'version': '4.0.3', 'purl':
                   'pkg:generic/openssl@4.0.3?download_url=https://example.invalid/openssl-4.0.3.tar.gz'}]}
        names = self.listed['runtimes']['linux-x86_64']['wheels'][name]['sboms']
        return {x: library if x == 'sbom.json' else rust for x in names}

    @staticmethod
    def write(path, data):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)

    def package(self, runtime, name, version, native=None, license='text', sboms=()):
        site = runtime / 'lib/python3.12/site-packages'
        info = f'{name}-{version}.dist-info'
        files = {f'{info}/METADATA': f'Name: {name}\nVersion: {version}\n'.encode()}
        if license is not None:
            files[f'{info}/licenses/LICENSE'] = license.encode()
        if native:
            files[f'{name}/_native.so'] = native
        for sbom in sboms:
            files[f'{info}/sboms/{sbom}'] = json.dumps(sboms[sbom]).encode()
        files[f'{info}/RECORD'] = ''.join(f'{x},,\n' for x in files).encode()
        for path, data in files.items():
            self.write(site / path, data)

    def check(self, runtime, platform, listed=None, archive=None, crates=None, texts=()):
        source = self.source
        if listed or crates or texts:
            source = Path(tempfile.mkdtemp(dir=self.root)) / 'licenses'
            shutil.copytree(self.source, source)
            (source / 'libraries.json').write_text(json.dumps(listed or self.listed))
            (source / 'crates.json').write_text(json.dumps(crates or self.crates))
            for name, data in dict(texts).items():
                (source / name).write_bytes(data) if data is not None else (source / name).unlink()
        return build_native_plugin.runtime_libraries(runtime, platform, archive or self.archives[platform], source)

    def test_each_platform_lists_its_libraries_with_their_texts(self):
        common = {'CPython', 'OpenSSL', 'SQLite', 'Expat', 'libffi', 'bzip2', 'liblzma (XZ Utils)', 'mpdecimal', 'libuuid',
                  'OpenSSL in the cryptography wheel'}
        for platform, more in (('macos-arm64', set()),
                               ('linux-x86_64', {'zlib', 'ncurses', 'libedit', 'libffi in the cffi wheel'})):
            libraries = self.check(self.runtime(platform), platform)
            self.assertEqual({x['name'] for x in libraries}, common | more)
            for library in libraries:
                self.assertEqual(set(library), {'name', 'version', 'license', 'text'})
                self.assertRegex(library['text'], r'^LICENSES/runtime/LICENSE\.[a-z0-9-]+\.txt$')
        texts = {x['text'] for x in self.listed['libraries']}
        self.assertEqual(set(self.listed['texts']), texts)
        crates = {text for x in self.crates['crates'] for text in x['texts']}
        self.assertEqual(set(self.crates['texts']), crates)
        self.assertEqual(self.files(self.source), texts | crates | {'libraries.json', 'crates.json'})

    @staticmethod
    def files(directory):
        return {x.relative_to(directory).as_posix() for x in directory.rglob('*') if x.is_file()}

    def test_the_list_of_the_crates_says_where_each_text_comes_from(self):
        crates = self.crates['crates']
        names = [(x['name'], x['version']) for x in crates]
        self.assertEqual(names, sorted(set(names)))
        self.assertEqual(len(set(self.crates['texts'].values())), len(self.crates['texts']))  # each text is here once
        for crate in crates:
            with self.subTest(crate['name']):
                self.assertRegex(crate['sha256'], r'^[0-9a-f]{64}$')
                self.assertTrue(crate['license'])
                self.assertTrue(crate['texts'])
        standard = {x['name']: x for x in crates if x.get('noLicenseFile')}
        self.assertEqual(set(standard), {'wit-bindgen-rt'})
        self.assertEqual(standard['wit-bindgen-rt']['texts'], ['crates/target-lexicon-0.13.3.LICENSE'])

    def test_a_text_that_is_not_the_one_of_the_list_stops_the_build(self):
        runtime = self.runtime('linux-x86_64')
        for name in ('LICENSE.zlib.txt', 'crates/libc-0.2.177.LICENSE-MIT', self.crates['crates'][0]['texts'][0]):
            text = (self.source / name).read_bytes()
            for data, message in ((text + b' ', 'is not the text of the list'), (b'', 'has no licence text'), (None, 'has no licence text')):
                with self.subTest(name=name, message=message), self.assertRaisesRegex(ValueError, f'{name} {message}'):
                    self.check(runtime, 'linux-x86_64', texts={name: data})

    def test_a_crate_that_the_list_does_not_know_stops_the_build(self):
        known = self.crates['crates'][0]
        own = {'name': 'local', 'version': '1', 'purl': 'pkg:cargo/local@1?download_url=file://.'}
        mine = next(x for x in self.crates['ownCrates'] if x['partOf'] == 'rpds-py')
        elsewhere = {'name': mine['name'], 'version': mine['version'],
                     'purl': f"pkg:cargo/{mine['name']}@{mine['version']}?download_url=https://example.invalid/x"}
        foreign = {'name': 'pydantic-core', 'version': '2.50.1', 'purl': 'pkg:cargo/pydantic-core@2.50.1?download_url=file://.'}
        for platform in self.archives:
            for label, part in (('new', self.crate({**known, 'name': 'new'})), ('version', self.crate({**known, 'version': '99'})),
                                ('archive', self.crate({**known, 'sha256': '0' * 64})), ('no digest', self.crate(known, hashes=[])),
                                ('git', self.crate(known, purl=self.crate(known)['purl'] + '?vcs_url=git%2Bhttps://example.invalid')),
                                ('own', own), ('own crate of another wheel', foreign), ('own crate from elsewhere', elsewhere),
                                ('no purl', {'name': 'bare', 'version': '1'}),
                                ('library', {'name': 'zstd', 'version': '1', 'purl': 'pkg:generic/zstd@1'}),
                                ('inside another', self.crate(known, components=[own]))):
                runtime = self.runtime(platform)
                self.package(runtime, 'rpds-py', self.listed['runtimes'][platform]['wheels']['rpds-py']['version'],
                             native=self.ELF, sboms=self.sboms('rpds-py', part))
                with self.subTest(platform=platform, label=label), \
                        self.assertRaisesRegex(ValueError, 'does not know .* rpds-py'):
                    self.check(runtime, platform)

    def test_each_crate_of_the_list_is_needed(self):
        runtime = self.runtime('macos-arm64')
        for kind in ('crates', 'ownCrates'):
            for index, crate in enumerate(self.crates[kind]):
                crates = json.loads(json.dumps(self.crates))
                del crates[kind][index]
                with self.subTest(crate['name']), self.assertRaisesRegex(ValueError, f"does not know {crate['name']} "):
                    self.check(runtime, 'macos-arm64', crates=crates)
        for texts in ([], ['crates/unknown']):
            crates = json.loads(json.dumps(self.crates))
            crates['crates'][3]['texts'] = texts
            with self.subTest(texts=texts), self.assertRaisesRegex(ValueError, crates['crates'][3]['name']):
                self.check(runtime, 'macos-arm64', crates=crates)

    def test_a_wheel_with_other_sboms_stops_the_build(self):
        for name in ('cffi', 'cryptography', 'plain'):
            runtime = self.runtime('linux-x86_64')
            sboms = {'other.json': {'components': []}} if name != 'cryptography' else \
                {'sbom.json': self.sboms('cryptography')['sbom.json']}
            wheel = self.listed['runtimes']['linux-x86_64']['wheels'].get(name)
            self.package(runtime, name, wheel['version'] if wheel else '1', native=self.ELF if wheel else None, sboms=sboms)
            with self.subTest(name), self.assertRaisesRegex(ValueError, f'SBOMs of {name}'):
                self.check(runtime, 'linux-x86_64')

    def test_a_library_without_an_entry_or_a_text_stops_the_build(self):
        for platform in self.archives:
            runtime = self.runtime(platform)
            for index, library in enumerate(self.listed['libraries']):
                present = library['name'] in {x['name'] for x in self.check(runtime, platform)}
                listed = json.loads(json.dumps(self.listed))
                del listed['libraries'][index]
                with self.subTest(platform=platform, without=library['name']):
                    if present:
                        with self.assertRaisesRegex(ValueError, 'no licence text|does not know openssl'):
                            self.check(runtime, platform, listed)
                    else:
                        self.check(runtime, platform, listed)
            for text in ('', 'missing.txt'):
                listed = json.loads(json.dumps(self.listed))
                listed['libraries'][1]['text'] = text
                with self.subTest(platform=platform, text=text), self.assertRaisesRegex(ValueError, 'no licence text'):
                    self.check(runtime, platform, listed)

    def test_the_list_is_for_one_runtime_archive(self):
        with self.assertRaisesRegex(ValueError, 'another runtime'):
            self.check(self.runtime('macos-arm64'), 'macos-arm64', archive=self.archives['linux-x86_64'])

    def test_a_native_file_that_the_list_does_not_know_stops_the_build(self):
        library = 'lib/python3.12/'
        for platform, name, message in (
                ('macos-arm64', 'bin/python', 'bin/python '), ('linux-x86_64', 'bin/python3', 'bin/python3 '),  # copies of bin/python3.12
                ('macos-arm64', 'lib/libpython3.12.dylib', 'libpython3.12'), ('linux-x86_64', 'lib/libpython3.so', 'libpython3'),
                ('macos-arm64', 'lib/libtcl9.0.dylib', 'libtcl9.0'), ('linux-x86_64', 'lib/libtcl9.0.so', 'libtcl9.0'),
                ('linux-x86_64', library + 'lib-dynload/_dbm.cpython-312-x86_64-linux-gnu.so', 'text: db'),  # Berkeley DB
                ('macos-arm64', library + 'lib-dynload/_tkinter.cpython-312-darwin.so', 'text: tclstub, tkstub'),
                ('macos-arm64', library + 'lib-dynload/_new.cpython-312-darwin.so', '_new'),
                ('linux-x86_64', library + 'site-packages/loose.so', 'loose.so'),
                ('linux-x86_64', library + 'site-packages/plain.libs/libz.so.1', 'libz.so.1')):
            for data in (self.ELF, self.MACH_O, b'!<arch>\n'):
                runtime = self.runtime(platform)
                self.write(runtime / name, data)
                with self.subTest(name=name, data=data), self.assertRaisesRegex(ValueError, message):
                    self.check(runtime, platform)

    def test_a_package_that_the_list_does_not_know_stops_the_build(self):
        runtime = self.runtime('linux-x86_64')
        self.package(runtime, 'other', '1', native=self.ELF)
        with self.assertRaisesRegex(ValueError, 'other 1'):
            self.check(runtime, 'linux-x86_64')
        listed = json.loads(json.dumps(self.listed))
        listed['runtimes']['linux-x86_64']['wheels']['cryptography']['version'] = '50.0.1'
        with self.assertRaisesRegex(ValueError, 'cryptography 50.0.2'):
            self.check(self.runtime('linux-x86_64'), 'linux-x86_64', listed)
        for license in (None, ''):
            runtime = self.runtime('linux-x86_64')
            self.package(runtime, 'unlicensed', '1', license=license)
            with self.assertRaisesRegex(ValueError, 'unlicensed'):
                self.check(runtime, 'linux-x86_64')

    def test_the_parts_that_nothing_uses_stay_out(self):
        gone = ('bin/python', 'bin/python3', 'lib/libpython3.12.dylib', 'lib/libpython3.12.so', 'lib/libpython3.12.so.1.0', 'lib/libpython3.so',
                'bin/idle3', 'bin/idle3.12', 'lib/libtcl9.0.so', 'lib/libtcl9tk9.0.dylib', 'lib/tcl9/x.tcl', 'lib/tcl9.0/init.tcl',
                'lib/tk9.0/tk.tcl', 'lib/itcl4.3.8/libitclstub.a', 'lib/thread3.0.6/ttrace.tcl', 'share/terminfo/x/xterm',
                'lib/python3.12/tkinter/__init__.py', 'lib/python3.12/idlelib/idle.py', 'lib/python3.12/turtle.py',
                'lib/python3.12/turtledemo/clock.py', 'lib/python3.12/ensurepip/_bundled/pip-25.0.1-py3-none-any.whl',
                'lib/python3.12/lib-dynload/_dbm.cpython-312-x86_64-linux-gnu.so',
                'lib/python3.12/lib-dynload/_tkinter.cpython-312-darwin.so')
        kept = ('bin/python3.12', 'bin/python3-config', 'lib/python3.12/threading.py', 'lib/python3.12/dbm/dumb.py',
                'lib/python3.12/lib-dynload/_crypt.cpython-312-darwin.so', 'share/man/man1/python3.12.1')
        archive = self.root / 'runtime.tar.gz'
        with tarfile.open(archive, 'w:gz') as stream:
            for name in gone + kept:
                member = tarfile.TarInfo('python/' + name)
                member.size = 1
                stream.addfile(member, io.BytesIO(b'x'))
        runtime = build_native_plugin.extract_runtime(archive, self.root / 'out', hashlib.sha256(archive.read_bytes()).hexdigest())
        self.assertEqual({x.relative_to(runtime).as_posix() for x in runtime.rglob('*') if x.is_file()}, set(kept))

    def test_a_package_that_imports_a_part_that_is_left_out_stops_the_build(self):
        site = self.root / 'site'
        self.write(site / 'fine/__init__.py', b'"""tkinter"""\nfrom . import turtle\nfrom .tkinter import x\nimport dbm, turtles\n')
        build_native_plugin.check_omitted_imports(site)
        for line in ('import tkinter', 'import os, tkinter.ttk as ttk', 'from tkinter import ttk', 'import _tkinter', 'import turtle',
                     'from idlelib.pyshell import main', 'import turtledemo', 'import _dbm', 'import ensurepip'):
            self.write(site / 'user/module.py', f'def late():\n    {line}\n'.encode())
            with self.subTest(line), self.assertRaisesRegex(ValueError, 'user/module.py'):
                build_native_plugin.check_omitted_imports(site)

    def test_a_build_with_such_a_package_stops(self):
        def extract(archive, destination, expected):
            runtime = _fake_extract(archive, destination, expected)
            self.write(runtime / 'lib/python3.12/site-packages/user/module.py', b'import tkinter\n')
            return runtime

        with mock.patch.object(build_native_plugin.subprocess, 'run', side_effect=_fake_run), \
                mock.patch.object(build_native_plugin, 'extract_runtime', side_effect=extract), \
                mock.patch.object(build_native_plugin, '_download'), \
                mock.patch.object(build_native_plugin, 'prepare_bytecode', return_value={'mode': 'fixture'}), \
                self.assertRaisesRegex(ValueError, 'user/module.py imports tkinter'):
            assemble(self.root / 'out', self.root / 'cache', allow_dirty=True)
        self.assertFalse((self.root / 'out').exists())

    def check_bill(self, bill, provenance):
        """The SBOM has each library, crate and Python package that the build knows, with its platforms, and no more."""
        self.assertEqual((bill['bomFormat'], bill['specVersion']), ('CycloneDX', '1.6'))
        source, = bill['metadata']['component']['externalReferences']
        self.assertEqual((source['url'], source['hashes'][0]['content']),
                         (provenance['correspondingSource']['url'], provenance['correspondingSource']['sha256']))
        found = {(x['name'], x.get('version')): x for x in bill['components']}
        self.assertEqual(len({x['bom-ref'] for x in bill['components']}), len(bill['components']))
        expected = {}
        for platform, runtime in provenance['runtimes'].items():
            for part in (*runtime['libraries'], *provenance['dependencies'][platform]):
                expected.setdefault((part['name'], part['version']), []).append(platform)
        everywhere = sorted(provenance['runtimes'])
        packages = {x['name'] for x in provenance['dependencies'][everywhere[0]]}
        expected |= {(x['name'], x['version']): everywhere for x in self.crates['crates']}
        expected |= {(x['name'], x['version']): everywhere for x in self.crates['ownCrates'] if x['partOf'] in packages}
        expected[('three', '0.186.0')] = everywhere
        self.assertEqual({name: sorted(x['value'] for x in part['properties']) for name, part in found.items()},
                         {name: sorted(platforms) for name, platforms in expected.items()})
        for crate in self.crates['crates']:
            self.assertEqual(found[crate['name'], crate['version']]['hashes'], [{'alg': 'SHA-256', 'content': crate['sha256']}])
        self.assertEqual(found['SQLite', '3.53.1']['licenses'], [{'license': {'name': 'public domain'}}])  # not an SPDX expression
        self.assertEqual({x['url'] for x in found['CPython', '3.12.15']['externalReferences']},
                         {x['url'] for x in provenance['runtimes'].values()})

    def test_the_bill_has_the_python_packages_and_a_library_without_a_stated_version(self):
        packages = [{'name': name, 'version': '1.0', 'license': license} for name, license in (
            ('agent-braid', 'AGPL-3.0-only'), ('pydantic_core', 'MIT'), ('cryptography', 'Apache-2.0 OR BSD-3-Clause'))]
        libraries = [{'name': x['name'], 'version': x['version'], 'license': x['license']} for x in self.listed['libraries']]
        bill = build_native_plugin.software_bill(
            {'linux-x86_64': {'url': 'u', 'sha256': 's', 'libraries': libraries}}, {'linux-x86_64': packages}, self.source,
            {'package': 'three', 'version': '0.186.0'}, '0' * 64, 1_700_000_000)
        found = {x['bom-ref']: x for x in bill['components']}
        self.assertIn('pkg:pypi/pydantic-core@1.0', found)
        self.assertNotIn('purl', found['agent-braid@1.0'])  # this package is not published there
        self.assertNotIn('version', found['libffi in the cffi wheel'])
        self.assertEqual(found['cryptography-rust@0.50.2']['description'], 'A crate of cryptography')
        self.assertEqual(found['cryptography-rust@0.50.2']['licenses'], [{'expression': 'Apache-2.0 OR BSD-3-Clause'}])
        self.assertEqual(bill['metadata']['timestamp'], '2023-11-14T22:13:20Z')

    def test_the_package_carries_the_list_the_texts_and_the_provenance(self):
        def build(name, source):
            with mock.patch.object(build_native_plugin.subprocess, 'run', side_effect=_fake_run), \
                    mock.patch.object(build_native_plugin, 'extract_runtime', side_effect=_fake_extract), \
                    mock.patch.object(build_native_plugin, '_download'), \
                    mock.patch.object(build_native_plugin, 'prepare_bytecode', return_value={'mode': 'fixture'}), \
                    mock.patch.object(build_native_plugin, 'RUNTIME_LICENSES', source):
                return Path(assemble(self.root / name, self.root / 'cache', allow_dirty=True)['plugin'])

        plugin = build('out', self.source)
        packaged = plugin / 'LICENSES/runtime'
        self.assertEqual(self.files(packaged), self.files(self.source))
        for name in self.files(self.source):
            self.assertEqual((packaged / name).read_bytes(), (self.source / name).read_bytes())
        provenance = json.loads((plugin / 'provenance.json').read_text())
        for platform in self.archives:
            libraries = provenance['runtimes'][platform]['libraries']
            self.assertIn({'name': 'OpenSSL', 'version': '3.5.9', 'license': 'Apache-2.0',
                           'text': 'LICENSES/runtime/LICENSE.openssl-3.txt'}, libraries)
            for library in libraries:
                self.assertTrue((plugin / library['text']).is_file())
        self.check_bill(json.loads((plugin / 'sbom.cdx.json').read_text()), provenance)
        source = self.root / 'licenses'
        shutil.copytree(self.source, source)
        (source / 'LICENSE.zlib.txt').rename(self.root / 'zlib')
        for command in (['init', '-q'], ['add', '-A']):
            subprocess.run(['git', '-c', 'core.autocrlf=false', *command], cwd=source, check=True)
        (self.root / 'zlib').rename(source / 'LICENSE.zlib.txt')  # there, but Git does not track it, so it does not ship
        with self.assertRaisesRegex(ValueError, 'no licence text'):
            build('refused', source)
        self.assertFalse((self.root / 'refused').exists())
        subprocess.run(['git', '-c', 'core.autocrlf=false', 'add', '-A'], cwd=source, check=True)
        (source / 'notes.txt').write_text('a file of the person who builds')
        self.assertEqual(self.files(build('tracked', source) / 'LICENSES/runtime'), self.files(self.source))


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
                source = Path(command[-1])
                self.wheel_sources = {x.relative_to(source).as_posix() for x in source.rglob('*') if x.is_file()}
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

    def test_the_licence_is_an_expression_that_the_pinned_setuptools_accepts(self):
        value = tomllib.loads((ROOT / 'pyproject.toml').read_text())
        self.assertEqual(value['project']['license'], 'AGPL-3.0-only')
        self.assertFalse([item for item in value['project']['classifiers'] if item.startswith('License')])  # refused beside it
        self.assertEqual(value['build-system']['requires'], ['setuptools>=77'])  # the first with an expression
        pinned = re.search(r'(?m)^setuptools==(\d+)', (ROOT / 'requirements-build.txt').read_text())[1]
        self.assertGreaterEqual(int(pinned), 77)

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
        source, other = (x.with_name('market-source') / build_native_plugin.SOURCE_ARCHIVE for x in (first, second))
        self.assertEqual(source.read_bytes(), other.read_bytes())
        members = subprocess.check_output(['tar', '-tzvf', str(source)], text=True)
        self.assertFalse(any(os.fsdecode(n) in members for n in needles))

    def test_the_source_is_beside_the_marketplace_and_the_package_says_where(self):
        output, _, _ = self._build('source')
        self.assertEqual(sorted(os.listdir(output)), ['.agents', '.claude-plugin', '.gitattributes', 'plugins'])
        archive = output.with_name('market-source') / f'agent-braid-{VERSION}-source.tar.gz'
        self.assertEqual(os.listdir(archive.parent), [archive.name])
        url = f'https://github.com/jayanez/agent-braid/releases/download/agent-braid--v{VERSION}/{archive.name}'
        provenance = json.loads((output / 'plugins/agent-braid/provenance.json').read_text())
        self.assertEqual(provenance['correspondingSource'], {'url': url, 'sha256': hashlib.sha256(archive.read_bytes()).hexdigest()})
        readme = (output / 'plugins/agent-braid/README.md').read_text()
        for text in (url, f"commit {provenance['sourceCommit']} of the public repository", '`provenance.json`, under `correspondingSource`'):
            self.assertIn(text, readme)
        self.assertNotRegex(readme, r'[{}]')

    def test_a_readme_without_a_direction_to_the_source_stops_the_build(self):
        text = (ROOT / 'docs/tooling/PLUGIN_PACKAGE_README.md').read_text()
        for token in ('{sourceArchiveUrl}', '{sourceCommit}'):
            with self.subTest(token), self.assertRaisesRegex(ValueError, 'where the source is'):
                build_native_plugin.package_readme(text.replace(token, ''), '0' * 40)

    def test_the_readme_of_the_distribution_branch_names_no_version_and_no_file_that_is_not_there(self):
        readme = (ROOT / 'integrations/plugin-dist/README.md').read_text()
        self.assertNotIn('sources/', readme)
        self.assertNotRegex(readme, r'0\.1\.0-|[{}]')  # it is copied as it is into every release
        output, _, _ = self._build('branch')
        paths = re.findall(r'`(plugins/[^`]+)`', readme)  # not links: in this repository they would be broken ones
        self.assertIn('plugins/agent-braid/README.md', paths)
        for path in paths:
            self.assertTrue((output / path).exists(), path)

    def test_a_source_directory_that_is_there_already_is_refused(self):
        (self.root / 'old/nested/market-source').mkdir(parents=True)
        with self.assertRaisesRegex(ValueError, 'must be new'):
            self._build('old')

    def test_the_wheel_is_built_from_the_tracked_files_only(self):
        # Not from the checkout: setuptools takes every file of a build/lib that an earlier build left there.
        self._build('wheel')
        tracked = subprocess.check_output(['git', 'ls-files', '-z'], cwd=ROOT).split(b'\0')
        self.assertEqual(self.wheel_sources, {name for name in map(os.fsdecode, tracked) if name and (ROOT / name).is_file()})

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
