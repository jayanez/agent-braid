# SPDX-License-Identifier: AGPL-3.0-only
"""Build and install of the notices companion (SPEC-094 T009). Downloads and the host are stand-ins."""
import json
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import unittest
from unittest import mock

from agent_braid.plugin_package import inventory, verify_package
from scripts import build_native_plugin
from scripts.build_native_plugin import NOTICES_NAME, NOTICES_SOURCE, ROOT, VERSION, assemble, check_package_names
from tests.test_native_plugin_build import _fake_extract, _fake_run
from tests.test_plugin_installer import InstallerCase

LAYOUT = {'.claude-plugin/plugin.json', 'hooks/hooks.json', 'scripts/notify-hook.sh', 'README.md'}


def files(root):
    return {path.relative_to(root).as_posix(): (path.read_bytes(), path.stat().st_mode & 0o111)
            for path in Path(root).rglob('*') if path.is_file()}


class BuildTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        scratch = tempfile.TemporaryDirectory()
        cls.addClassCleanup(scratch.cleanup)
        cls.base = Path(scratch.name)
        cls.without, cls.plain = cls.build('without')
        cls.market, cls.built = cls.build('first/with', include_notices=True)
        cls.again, cls.rebuilt = cls.build('second/deeper/with', include_notices=True)

    @classmethod
    def build(cls, name, **options):
        with mock.patch.object(build_native_plugin.subprocess, 'run', _fake_run), \
                mock.patch.object(build_native_plugin, '_download'), \
                mock.patch.object(build_native_plugin, 'extract_runtime', _fake_extract), \
                mock.patch.object(build_native_plugin, 'prepare_bytecode', return_value={'mode': 'fixture'}):
            built = assemble(cls.base / name, cls.base / 'cache', platforms=['macos-arm64'], allow_dirty=True, **options)
        return Path(built['marketplace']), built

    def copy(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        return Path(shutil.copytree(self.market, Path(directory.name) / 'market', symlinks=True))

    def test_the_main_plugin_does_not_depend_on_the_companion(self):
        main = files(self.market / 'plugins/agent-braid')
        self.assertEqual(main, files(self.without / 'plugins/agent-braid'))
        self.assertFalse([name for name in main if 'hooks' in Path(name).parts[:-1] or Path(name).name == 'hooks.json'])
        for name in ('plugin.json', '.claude-plugin/plugin.json'):
            manifest = json.loads(main[name][0])
            self.assertFalse({'hooks', 'dependencies'} & set(manifest))
            self.assertNotIn(NOTICES_NAME, main[name][0].decode())

    def test_a_build_carries_the_companion_only_on_request(self):
        self.assertEqual([path.name for path in (self.without / 'plugins').iterdir()], ['agent-braid'])
        self.assertNotIn('companion', self.plain)
        market = json.loads((self.without / '.claude-plugin/marketplace.json').read_text())
        self.assertEqual([entry['name'] for entry in market['plugins']], ['agent-braid'])

    def test_the_second_entry_is_for_claude_code_only_and_experimental(self):
        market = json.loads((self.market / '.claude-plugin/marketplace.json').read_text())
        first, second = market['plugins']
        self.assertEqual([first], json.loads((self.without / '.claude-plugin/marketplace.json').read_text())['plugins'])
        self.assertEqual((second['name'], second['source'], second['version']),
                         ('agent-braid-notify', './plugins/agent-braid-notify', VERSION))
        self.assertIn('experimental', second['description'].lower())
        catalog = '.agents/plugins/marketplace.json'
        self.assertEqual((self.market / catalog).read_bytes(), (self.without / catalog).read_bytes())

    def test_the_companion_has_its_own_inventory_of_exactly_its_layout(self):
        companion = self.market / 'plugins/agent-braid-notify'
        self.assertEqual(self.built['companion'], str(companion))
        self.assertEqual(set(files(companion)), LAYOUT | {'package-inventory.json'})
        value = json.loads((companion / 'package-inventory.json').read_text())
        self.assertEqual((value['version'], set(value['files'])), (VERSION, LAYOUT))
        self.assertEqual({name for name, entry in value['files'].items() if entry['executable']}, {'scripts/notify-hook.sh'})
        self.assertEqual(verify_package(companion)['status'], 'verified')
        for name in LAYOUT:
            self.assertEqual((companion / name).read_bytes(), (NOTICES_SOURCE / name).read_bytes(), name)
        copy = self.copy() / 'plugins/agent-braid-notify'
        value['files'].pop('README.md')
        (copy / 'package-inventory.json').write_text(json.dumps(value))
        with self.assertRaisesRegex(ValueError, "extra 'README.md'"):
            verify_package(copy)

    def test_two_builds_are_identical(self):
        self.assertEqual(self.built['treeSha256'], self.rebuilt['treeSha256'])
        self.assertEqual(files(self.market), files(self.again))
        self.assertNotEqual(self.built['treeSha256'], self.plain['treeSha256'])

    def test_a_companion_that_differs_from_its_contract_stops_the_build(self):
        manifest = 'plugins/agent-braid-notify/.claude-plugin/plugin.json'
        market = '.claude-plugin/marketplace.json'

        def edit(name, change):
            def apply(root):
                value = json.loads((root / name).read_text())
                change(value)
                (root / name).write_text(json.dumps(value))
            return apply

        cases = {
            'manifest name': edit(manifest, lambda v: v.update(name='agent-braid')),
            'manifest version': edit(manifest, lambda v: v.update(version='0.0.1')),
            'manifest label': edit(manifest, lambda v: v.update(description='Notices.')),
            'manifest dependency': edit(manifest, lambda v: v.update(dependencies=['agent-braid'])),
            'entry name': edit(market, lambda v: v['plugins'][1].update(name='notify')),
            'entry order': edit(market, lambda v: v['plugins'].reverse()),
            'entry missing': edit(market, lambda v: v['plugins'].pop()),
            'codex entry': edit('.agents/plugins/marketplace.json', lambda v: v['plugins'].append({'name': NOTICES_NAME})),
            'extra file': lambda root: (root / 'plugins/agent-braid-notify/skills').write_text(''),
            'missing file': lambda root: (root / 'plugins/agent-braid-notify/hooks/hooks.json').unlink(),
            'mode': lambda root: (root / 'plugins/agent-braid-notify/scripts/notify-hook.sh').chmod(0o644),
        }
        check_package_names(self.copy(), opencode=True, notices=True)
        for name, change in cases.items():
            with self.subTest(name):
                root = self.copy()
                change(root)
                with self.assertRaisesRegex(ValueError, 'Naming policy violation'):
                    check_package_names(root, opencode=True, notices=True)
        with self.assertRaisesRegex(ValueError, 'entry name'):
            check_package_names(self.market, opencode=True)
        root = self.copy()
        edit(market, lambda v: v['plugins'].pop())(root)
        with self.assertRaisesRegex(ValueError, 'companion'):
            check_package_names(root, opencode=True)

    def test_the_option_of_the_command_line(self):
        for argv, expected in (([], False), (['--include-notices'], True)):
            with mock.patch.object(build_native_plugin, 'assemble', return_value={}) as built, mock.patch('builtins.print'), \
                    mock.patch('sys.argv', ['build', '--output', 'o', '--cache', 'c', *argv]):
                build_native_plugin.main()
            self.assertEqual(built.call_args.kwargs['include_notices'], expected)


class InstallTests(InstallerCase):
    NOTICES = 'claude plugin install agent-braid-notify@agent-braid --scope user'
    MAIN = ('claude plugin install agent-braid --marketplace https://github.com/jayanez/agent-braid.git#plugin-dist '
            '--scope user')

    def calls(self):
        lines = self.log.read_text().splitlines() if self.log.exists() else []
        self.log.unlink(missing_ok=True)
        return lines

    def test_only_the_option_installs_the_companion(self):
        self.host('claude', version='2.1.358 (Claude Code)')
        result = self.run_installer('--host', 'claude')
        self.assertEqual((result.returncode, self.calls()), (0, [self.MAIN]))
        self.assertNotIn('notices', result.stdout + result.stderr)
        for options in (('--with-notices', '--host', 'claude'), ('--host', 'claude', '--with-notices')):
            result = self.run_installer(*options)
            self.assertEqual((result.returncode, result.stderr, self.calls()), (0, '', [self.MAIN, self.NOTICES]))
            self.assertIn('claude plugin uninstall agent-braid-notify@agent-braid --scope user', result.stdout)
            self.assertIn('experimental', result.stdout)

    def test_a_rerun_updates_both_and_only_with_the_option(self):
        self.host('claude', version='2.2.0 (Claude Code)', marketplaces='[{"name": "agent-braid"}]')
        update = 'claude plugin update agent-braid@agent-braid --scope user'
        main = [self.MAIN, 'claude plugin marketplace update agent-braid', update]
        self.assertEqual((self.run_installer('--host', 'claude').returncode, self.calls()), (0, main))
        self.assertEqual((self.run_installer('--host', 'claude', '--with-notices').returncode, self.calls()),
                         (0, [*main, self.NOTICES, update.replace('agent-braid@', 'agent-braid-notify@')]))

    def assert_main_only(self, result, main, *reasons):
        self.assertEqual((result.returncode, self.calls()), (3, main), result.stderr)
        for reason in ('The notices companion was not installed', *reasons):
            self.assertIn(reason, result.stderr)
        self.assertNotIn('uninstall', result.stdout)

    def test_an_older_host_gets_the_main_plugin_and_the_reason(self):
        for version, code in (('2.1.357', 3), ('2.1.99', 3), ('2.0.400', 3), ('2.1.358', 0), ('2.1.1000', 0), ('3.0.0', 0)):
            with self.subTest(version):
                self.host('claude', version=f'{version} (Claude Code)')
                result = self.run_installer('--host', 'claude', '--with-notices')
                if version == '2.1.99' or version == '2.0.400':  # too old for the main plugin
                    self.assertEqual((result.returncode, self.calls()), (2, []))
                elif code:
                    self.assert_main_only(result, [self.MAIN], '2.1.358', version)
                else:
                    self.assertEqual((result.returncode, self.calls()), (0, [self.MAIN, self.NOTICES]))

    def test_a_directory_marketplace_gets_the_main_plugin_and_the_reason(self):
        self.host('claude', version='2.1.358 (Claude Code)')
        (self.base / 'catalog').mkdir()
        for source in ('/catalog', './catalog', '../catalog', '~/catalog', '.', 'catalog'):
            with self.subTest(source):
                result = subprocess.run(['/bin/sh', str(ROOT / 'install.sh'), '--host', 'claude', '--with-notices',
                                         '--marketplace', source], env=self.env, cwd=self.base, capture_output=True,
                                        text=True, stdin=subprocess.DEVNULL)
                self.assert_main_only(result, [f'claude plugin install agent-braid --marketplace {source} --scope user'],
                                      'directory')
        for source in ('https://example.invalid/m.git', 'git@example.invalid:o/m.git', 'owner/repository'):
            with self.subTest(source):
                self.assertEqual(self.run_installer('--host', 'claude', '--with-notices', '--marketplace', source).returncode, 0)
                self.assertEqual(self.calls()[1:], [self.NOTICES])

    def test_a_marketplace_without_the_companion_leaves_the_main_plugin(self):
        self.host('claude', version='2.1.358 (Claude Code)')
        script = self.base / 'claude'
        script.write_text(script.read_text() + 'case "$*" in *agent-braid-notify*) exit 1 ;; esac\n')
        self.assert_main_only(self.run_installer('--host', 'claude', '--with-notices'), [self.MAIN, self.NOTICES],
                              'Claude Code did not')

    def test_the_companion_needs_claude_code_and_is_refused_before_any_change(self):
        self.host('codex')
        for host in ('codex', 'all'):
            result = self.run_installer('--host', host, '--with-notices')
            self.assertEqual((result.returncode, self.calls()), (2, []))
            self.assertIn('Claude Code', result.stderr)

    def test_other_hosts_are_still_installed_when_the_companion_is_not(self):
        self.host('claude', version='2.1.357 (Claude Code)')
        self.host('codex')
        self.host('opencode')
        result = self.run_installer('--host', 'all', '--with-notices')
        self.assertEqual(result.returncode, 3)
        self.assertEqual([line.split()[0] for line in self.calls()], ['codex', 'codex', 'claude', 'opencode'])

    def test_a_dry_run_changes_nothing(self):
        self.host('claude', version='2.1.358 (Claude Code)')
        result = self.run_installer('--host', 'claude', '--with-notices', '--dry-run')
        self.assertEqual((result.returncode, self.calls()), (0, []))
        self.assertIn('Would run: <claude> <plugin> <install> <agent-braid-notify@agent-braid> <--scope> <user>', result.stdout)
        self.assertNotIn('is installed', result.stdout)

    def test_the_minimum_is_the_one_of_the_manifest(self):
        manifest = json.loads((NOTICES_SOURCE / '.claude-plugin/plugin.json').read_text())
        minimum = re.search(r'^plugin_notices_minimum=(\S+)$', (ROOT / 'install.sh').read_text(), re.M).group(1)
        self.assertEqual(manifest['engines'], {'claude-code': f'>={minimum}'})
        self.assertIn('--with-notices', self.run_installer('--help').stdout)


if __name__ == '__main__':
    unittest.main()
