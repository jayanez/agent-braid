# SPDX-License-Identifier: AGPL-3.0-only
"""Build and install of the notices companion (SPEC-094 T009). Downloads and the host are stand-ins."""
import json
from pathlib import Path
import re
import shlex
import shutil
import stat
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
        cls.inbox, _ = cls.build('inbox', include_notices='inbox')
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
        manifest = '.claude-plugin/plugin.json'
        source = json.loads((NOTICES_SOURCE / manifest).read_text())
        self.assertNotIn('version', source)  # the builder writes it
        self.assertEqual(json.loads((companion / manifest).read_text()), {**source, 'version': VERSION})
        for name in LAYOUT - {manifest}:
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

    def test_a_build_with_the_inbox_events_only(self):
        """SPEC-094, rule 5 of the seeded measurement: H1 and H2 are not registered, and the companion says so."""
        full, inbox = files(self.market), files(self.inbox)
        changed = {name for name in set(full) | set(inbox) if full.get(name) != inbox.get(name)}
        prefix = 'plugins/agent-braid-notify/'
        self.assertEqual(changed, {'.claude-plugin/marketplace.json'} | {prefix + name for name in (
            '.claude-plugin/plugin.json', 'README.md', 'hooks/hooks.json', 'package-inventory.json')})
        expected = json.loads((NOTICES_SOURCE / 'hooks/hooks.json').read_text())
        del expected['hooks']['Stop'][0], expected['hooks']['PreToolUse'][0]  # H1 and H2
        hooks = inbox[prefix + 'hooks/hooks.json'][0].decode()
        self.assertEqual(json.loads(hooks), expected)
        self.assertEqual(re.findall(r'notify-hook\.sh (H\d)', hooks), ['H3', 'H4', 'H5', 'H5', 'H6'])
        entry = json.loads(inbox['.claude-plugin/marketplace.json'][0])['plugins'][1]
        manifest = json.loads(inbox[prefix + '.claude-plugin/plugin.json'][0])
        source = json.loads((NOTICES_SOURCE / '.claude-plugin/plugin.json').read_text())
        self.assertEqual({**manifest, 'description': source['description']}, {**source, 'version': VERSION})
        self.assertEqual(entry['description'], manifest['description'])
        self.assertIn('it sends no notice', manifest['description'])
        self.assertIn('**This build has the inbox events only.**', inbox[prefix + 'README.md'][0].decode())
        self.assertEqual(verify_package(self.inbox / 'plugins/agent-braid-notify')['status'], 'verified')

    def test_the_hooks_of_a_build_are_those_that_were_asked_for(self):
        for market, asked, other in ((self.market, True, 'inbox'), (self.inbox, 'inbox', True)):
            check_package_names(market, opencode=True, notices=asked)
            with self.assertRaisesRegex(ValueError, 'companion hooks'):
                check_package_names(market, opencode=True, notices=other)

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
        for argv, expected in (([], False), (['--include-notices'], True), (['--include-notices', 'inbox'], 'inbox')):
            with mock.patch.object(build_native_plugin, 'assemble', return_value={}) as built, mock.patch('builtins.print'), \
                    mock.patch('sys.argv', ['build', '--output', 'o', '--cache', 'c', *argv]):
                build_native_plugin.main()
            self.assertIs(type(built.call_args.kwargs['include_notices']), type(expected))
            self.assertEqual(built.call_args.kwargs['include_notices'], expected)


class InstallTests(InstallerCase):
    NOTICES = 'claude plugin install agent-braid-notify@agent-braid --scope user'
    MAIN = ('claude plugin install agent-braid --marketplace https://github.com/jayanez/agent-braid.git#plugin-dist '
            '--scope user')

    def setUp(self):
        super().setUp()
        self.base = self.base.resolve()
        self.cache = self.base / "o'neil cache/agent-braid"  # a cache can be below any home directory
        self.launch = self.cache / 'agent-braid/0.1/launch'
        self.companion = self.cache / 'agent-braid-notify/0.1'

    def claude(self, version='2.1.358 (Claude Code)', marketplaces='[]', plugins=None, notices='', main=''):
        """A host that copies the two plugins into its cache with the umask of its caller, and leaves what is there."""
        self.host('claude', version=version, marketplaces=marketplaces)
        (self.base / 'plugins.json').write_text(plugins if plugins is not None else json.dumps([
            {'id': 'agent-braid-notify@agent-braid', 'version': '9', 'scope': 'project', 'installPath': '/nonexistent'},
            {'id': 'agent-braid-notify@agent-braid', 'version': '0.1', 'scope': 'user', 'enabled': True,
             'installPath': str(self.companion)}]))
        script = self.base / 'claude'
        text = script.read_text()
        self.assertEqual(text.count("echo '[]'; exit ;;\nesac"), 1)
        launch, companion = shlex.quote(str(self.launch)), shlex.quote(str(self.companion))
        script.write_text(text.replace("echo '[]'; exit ;;\nesac", f"[ -e {companion} ] && cat '{self.base}/plugins.json' || echo '[]'; exit ;;\nesac") + f"""
case "$*" in
  'plugin install agent-braid '*)
    [ -e {launch} ] || {{
        mkdir -p "$(dirname {launch})"
        printf '#!/bin/sh\necho "{{}}"\necho run >>"$PLUGIN_TEST_LOG"\n' >{launch}
        chmod +x {launch}
    }}
    {main or ':'} ;;
  'plugin install agent-braid-notify@'*)
    {notices or ':'}
    [ -e {companion} ] || {{ mkdir -p "$(dirname {companion})"; cp -R '{NOTICES_SOURCE}' {companion}; }} ;;
esac
""")

    def run_installer(self, *args, umask=0o022, shell='/bin/sh'):
        return subprocess.run([shell, str(ROOT / 'install.sh'), *args], env=self.env, capture_output=True, text=True,
                              stdin=subprocess.DEVNULL, umask=umask)

    def modes(self):
        return [stat.S_IMODE(path.stat().st_mode) for path in (self.launch.parents[1], self.launch.parent, self.launch)]

    def heard(self):
        """Whether the installed wrapper, started as the host starts it, finds the main plugin."""
        data = self.base / 'data'
        data.mkdir(mode=0o700, exist_ok=True)
        subprocess.run([str(self.companion / 'scripts/notify-hook.sh'), 'H2'], input=b'{}', check=True, capture_output=True,
                       env={**self.env, 'AGENT_BRAID_HOME': str(data), 'CLAUDE_PLUGIN_ROOT': str(self.companion)})
        log = data / 'notify/notices.log'
        missed = log.exists()
        if missed:
            self.assertIn('guard-error:runtime-not-found', log.read_text())
            log.unlink()
        self.assertEqual(self.calls(), [] if missed else ['run'])
        return not missed

    def test_only_the_option_installs_the_companion(self):
        self.claude()
        result = self.run_installer('--host', 'claude')
        self.assertEqual((result.returncode, self.calls()), (0, [self.MAIN]))
        self.assertNotIn('notices', result.stdout + result.stderr)
        for options in (('--with-notices', '--host', 'claude'), ('--host', 'claude', '--with-notices')):
            result = self.run_installer(*options)
            self.assertEqual((result.returncode, result.stderr, self.calls()), (0, '', [self.MAIN, self.NOTICES]))
            self.assertIn('claude plugin uninstall agent-braid-notify@agent-braid --scope user', result.stdout)
            self.assertIn('experimental', result.stdout)

    def test_a_rerun_updates_both_and_only_with_the_option(self):
        self.claude(version='2.2.0 (Claude Code)', marketplaces='[{"name": "agent-braid"}]')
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
                self.claude(version=f'{version} (Claude Code)')
                result = self.run_installer('--host', 'claude', '--with-notices')
                if version == '2.1.99' or version == '2.0.400':  # too old for the main plugin
                    self.assertEqual((result.returncode, self.calls()), (2, []))
                elif code:
                    self.assert_main_only(result, [self.MAIN], '2.1.358', version)
                else:
                    self.assertEqual((result.returncode, self.calls()), (0, [self.MAIN, self.NOTICES]))

    def test_a_directory_marketplace_gets_the_main_plugin_and_the_reason(self):
        self.claude()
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
        self.claude(notices='exit 1')
        self.assert_main_only(self.run_installer('--host', 'claude', '--with-notices'), [self.MAIN, self.NOTICES],
                              'Claude Code did not')

    SHELLS = [shell for shell in ('/bin/sh', '/bin/dash') if Path(shell).exists()]

    def test_a_umask_that_lets_the_group_write_does_not_silence_the_companion(self):
        self.claude()
        for shell in self.SHELLS:
            for umask, modes in ((0o002, [0o755] * 3), (0o000, [0o755] * 3), (0o022, [0o755] * 3), (0o077, [0o700] * 3)):
                with self.subTest(shell=shell, umask=oct(umask)):
                    result = self.run_installer('--host', 'claude', '--with-notices', umask=umask, shell=shell)
                    self.assertEqual((result.returncode, result.stderr, self.calls()), (0, '', [self.MAIN, self.NOTICES]))
                    self.assertIn('Installed for Claude Code: the experimental notices companion', result.stdout)
                    self.assertEqual(self.modes(), modes)
                    self.assertTrue(self.heard())
                    shutil.rmtree(self.cache)

    def test_only_the_claude_code_commands_of_this_route_get_the_other_umask(self):
        for name in ('codex', 'opencode'):
            self.host(name)
            script = self.base / name
            script.write_text(script.read_text().replace('\n', f"\numask >'{self.base}/{name}.umask'\n", 1))
        for options, modes in ((['--with-notices'], [0o755] * 3), ([], [0o775] * 3)):
            self.claude()
            self.assertEqual(self.run_installer('--host', 'all', *options, umask=0o002).returncode, 0)
            self.assertEqual(self.modes(), modes)
            for name in ('codex', 'opencode'):
                self.assertEqual(int((self.base / f'{name}.umask').read_text(), 8), 0o002)
            shutil.rmtree(self.cache)

    def test_a_run_without_the_option_does_not_silence_a_companion_that_is_there(self):
        for shell in self.SHELLS:
            with self.subTest(shell):
                self.claude(marketplaces='[{"name": "agent-braid"}]')
                self.assertEqual(self.run_installer('--host', 'claude', '--with-notices', umask=0o002, shell=shell).returncode, 0)
                shutil.rmtree(self.cache / 'agent-braid')  # the host replaces the main plugin at an update
                self.calls()
                result = self.run_installer('--host', 'claude', umask=0o002, shell=shell)
                self.assertEqual((result.returncode, result.stderr, self.modes()), (0, '', [0o755] * 3))
                self.assertFalse([call for call in self.calls() if 'notify' in call])
                self.assertTrue(self.heard())
                self.launch.chmod(0o775)
                self.assert_silent(self.run_installer('--host', 'claude', umask=0o002, shell=shell),
                                   'the group or others can write to the main plugin', 'chmod -R go-w')
                self.assertEqual(self.run_installer('--host', 'claude', '--dry-run', shell=shell).returncode, 0)
                shutil.rmtree(self.cache)

    def assert_silent(self, result, *reasons):
        self.assertEqual(result.returncode, 3, result.stderr)
        self.assertNotIn('the experimental notices companion', result.stdout)
        for reason in ('The notices companion does not work', *reasons):
            self.assertIn(reason, result.stderr)
        self.assertIn('claude plugin uninstall agent-braid-notify@agent-braid --scope user', result.stderr)
        self.calls()

    def test_an_older_cache_that_the_group_can_write_is_reported_and_left_alone(self):
        for shell in self.SHELLS:
            with self.subTest(shell):
                self.claude()
                self.assertEqual(self.run_installer('--host', 'claude', umask=0o002, shell=shell).returncode, 0)
                self.claude(marketplaces='[{"name": "agent-braid"}]')
                before = self.modes()
                result = self.run_installer('--host', 'claude', '--with-notices', umask=0o002, shell=shell)
                self.assert_silent(result, 'the group or others can write to the main plugin')
                self.assertEqual((before, self.modes()), ([0o775] * 3, [0o775] * 3))
                self.assertFalse(self.heard())
                command = re.findall(r'^  (chmod .*)$', result.stderr, re.M)
                self.assertEqual([shlex.split(line) for line in command],
                                 [['chmod', '-R', 'go-w', str(self.cache / 'agent-braid')]])
                subprocess.run(['/bin/sh', '-c', command[0]], check=True)
                result = self.run_installer('--host', 'claude', '--with-notices', umask=0o002, shell=shell)
                self.assertEqual((result.returncode, result.stderr), (0, ''))
                self.calls()
                self.assertTrue(self.heard())
                shutil.rmtree(self.cache)

    def test_the_installer_and_the_wrapper_agree(self):
        """Each case changes the cache after a good installation; the wrapper says whether the companion can work."""
        def other(version, orphaned=False):
            shutil.copytree(self.launch.parent, self.cache / 'agent-braid' / version)
            if orphaned:
                (self.cache / 'agent-braid' / version / '.orphaned_at').write_text('')

        def linked():
            self.launch.rename(self.base / 'launch')
            self.launch.symlink_to(self.base / 'launch')

        opened = 'the group or others can write'
        cases = {
            'untouched': (lambda: None, None, False),
            'version directory': (lambda: self.launch.parent.chmod(0o775), opened, True),
            'plugin directory': (lambda: self.launch.parents[1].chmod(0o757), opened, True),
            'launch': (lambda: self.launch.chmod(0o775), opened, True),
            'file that the rule does not name': (lambda: self.companion.chmod(0o775), None, False),
            'replaced version': (lambda: other('0.0', orphaned=True), None, False),
            'replaced version, and the new one open': (
                lambda: (other('0.0', orphaned=True), self.launch.chmod(0o775)), opened, True),
            'two versions': (lambda: other('0.2'), '2 versions', False),
            'two versions, all open': (lambda: (other('0.2'), self.launch.parents[1].chmod(0o775)), '2 versions', False),
            'second version open': (lambda: (other('0.2'), (self.cache / 'agent-braid/0.2').chmod(0o775)), None, False),
            'no main plugin': (lambda: shutil.rmtree(self.cache / 'agent-braid'), 'no main plugin', False),
            'link': (linked, 'a link', False),
            'link in an open directory': (lambda: (linked(), self.launch.parent.chmod(0o775)), 'a link', False),
        }
        for name, (change, reason, command) in cases.items():
            for shell in self.SHELLS:
                with self.subTest(name, shell=shell):
                    self.claude()
                    self.assertEqual(self.run_installer('--host', 'claude', '--with-notices').returncode, 0)
                    change()
                    # Nothing but the check is left to do for this host, so it leaves the cache as it is.
                    self.claude(main='exit 0', notices='exit 0')
                    if name == 'no main plugin':
                        script = self.base / 'claude'
                        script.write_text(script.read_text().replace('plugin install agent-braid ', 'plugin none '))
                    self.calls()
                    result = self.run_installer('--host', 'claude', '--with-notices', shell=shell)
                    self.calls()
                    self.assertEqual(self.heard(), reason is None)
                    if reason is None:
                        self.assertEqual((result.returncode, result.stderr), (0, ''))
                    else:
                        self.assert_silent(result, reason)
                        self.assertEqual('chmod' in result.stderr, command)
                    shutil.rmtree(self.cache)

    def test_another_owner_is_reported(self):
        self.claude()
        self.script('id', 'echo 54321\n')
        self.assert_silent(self.run_installer('--host', 'claude', '--with-notices'), 'another user')

    def test_an_installation_that_cannot_be_looked_at_is_not_reported_as_installed(self):
        entry = {'id': 'agent-braid-notify@agent-braid', 'scope': 'user', 'installPath': str(self.companion)}
        for listed in ('', 'not json', '[]', *(json.dumps([{**entry, **change}]) for change in (
                {'scope': 'project'}, {'id': 'x@y'}, {'installPath': ''}, {'installPath': 'relative'},
                {'installPath': str(self.base / 'none/a/b')}))):
            with self.subTest(listed):
                self.claude(plugins=listed)
                result = self.run_installer('--host', 'claude', '--with-notices')
                self.assert_silent(result, 'claude plugin list --json')
                self.assertNotIn('chmod', result.stderr)

    def test_the_rule_is_the_text_of_the_wrapper(self):
        functions = [re.findall(r'^(facts|own|find_launch)\(\) \{\n(.*?)^\}$', path.read_text(), re.M | re.S)
                     for path in (ROOT / 'install.sh', NOTICES_SOURCE / 'scripts/notify-hook.sh')]
        self.assertEqual([name for name, _ in functions[1]], ['facts', 'own', 'find_launch'])
        self.assertEqual(*functions)

    def test_the_companion_needs_claude_code_and_is_refused_before_any_change(self):
        self.host('codex')
        for host in ('codex', 'all'):
            result = self.run_installer('--host', host, '--with-notices')
            self.assertEqual((result.returncode, self.calls()), (2, []))
            self.assertIn('Claude Code', result.stderr)

    def test_other_hosts_are_still_installed_when_the_companion_is_not(self):
        self.claude(version='2.1.357 (Claude Code)')
        self.host('codex')
        self.host('opencode')
        result = self.run_installer('--host', 'all', '--with-notices')
        self.assertEqual(result.returncode, 3)
        self.assertEqual([line.split()[0] for line in self.calls()], ['codex', 'codex', 'claude', 'opencode'])

    def test_a_dry_run_changes_nothing(self):
        self.claude()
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
