# SPDX-License-Identifier: AGPL-3.0-only
"""`plugin doctor`: one verdict, and for every problem the command that comes next."""
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import unittest

from agent_braid import plugin_cli
from agent_braid.plugin_package import inventory
from agent_braid.plugin_registry import RegistryError, apply, inspect_registry, load, plan_setup
from tests import test_plugin_registry as registry_tests
from tests.test_plugin_register import git

ROOT = Path(__file__).resolve().parents[1]


class PluginDoctorTests(unittest.TestCase):
    setUp = registry_tests.PluginRegistryTests.setUp
    install = registry_tests.PluginRegistryTests.install
    second_repo = registry_tests.PluginRegistryTests.second_repo

    def cli(self, *argv, cwd=ROOT, **env):
        # doctor reads the configuration of a host: here always that of a user who does not exist.
        self.user = self.base / 'user'
        self.user.mkdir(exist_ok=True)
        clean = {name: value for name, value in os.environ.items()
                 if name not in {'CLAUDE_CONFIG_DIR', 'CODEX_HOME', 'XDG_CONFIG_HOME', 'AGENT_BRAID_HOME'}}
        return subprocess.run([sys.executable, '-m', 'agent_braid', 'plugin', *argv, '--home', str(self.home)],
                              capture_output=True, text=True, cwd=cwd, timeout=60,
                              env=dict(clean, PYTHONPATH=str(ROOT), HOME=str(self.user), **env))

    def doctor(self, *argv, code=0, **env):
        result = self.cli('doctor', *argv, **env)
        self.assertEqual(result.returncode, code, result.stderr or result.stdout)
        return json.loads(result.stdout)

    def codes(self, report):
        return [item['code'] for item in report['problems']]

    def shell(self, command, cwd=None):
        """Run a printed next command as the user would, with `agent-braid` resolved to this checkout."""
        bin_directory = self.base / 'bin'
        bin_directory.mkdir(exist_ok=True)
        (bin_directory / 'agent-braid').write_text(f'#!/bin/sh\nexec "{sys.executable}" -m agent_braid "$@"\n')
        (bin_directory / 'agent-braid').chmod(0o755)
        env = dict(os.environ, PYTHONPATH=str(ROOT), PATH=f"{bin_directory}{os.pathsep}{os.environ['PATH']}")
        result = subprocess.run(['/bin/sh', '-c', command], capture_output=True, text=True, env=env, cwd=cwd or self.base, timeout=60)
        self.assertEqual(result.returncode, 0, result.stderr)
        return result.stdout

    def package(self):
        plugin = self.base / 'the plugin'
        plugin.mkdir()
        (plugin / 'plugin.json').write_text('{"version": "9.9.9"}')
        (plugin / 'package-inventory.json').write_text(json.dumps(
            {'schema': 'agent-braid-plugin-package/v1', 'version': '9.9.9', 'files': inventory(plugin)}))
        return plugin

    def test_healthy_install_is_ok_on_every_host(self):
        self.install()
        plugin = self.package()
        for name, stored, connection in (('claude', 'claude', 'claude mcp list'), ('claude-code', 'claude', 'claude mcp list'),
                                         ('codex', 'codex', 'codex mcp list')):
            with self.subTest(name):
                report = self.doctor('--host', name, '--plugin-root', str(plugin))
                self.assertEqual((report['verdict'], report['problems']), ('ok', []))
                self.assertEqual(report['host'], {'name': stored, 'connectionCommand': connection})
                self.assertEqual(report['package']['status'], 'verified')
                self.assertEqual(report['notChecked'], ['host-connection'])
        self.assertRegex(report['gitVersion'], r'^\d+\.')
        self.assertEqual(self.doctor()['notChecked'], ['host-connection', 'package'])
        self.assertEqual(self.cli('doctor', '--host', 'other').returncode, 2)

    def put(self, path, text):
        path = self.base / 'user' / path
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text if isinstance(text, str) else json.dumps(text))
        return path

    def test_a_standalone_installation_beside_the_plugin_is_named_with_its_remedy(self):
        self.install()
        plugin = self.package()
        ours = {'command': '/venv/bin/python', 'args': ['-E', '-P', '-m', 'agent_braid', 'tooling', 'serve'],
                'env': {'TOKEN': 'sentinel-token'}}
        other = {'command': 'npx', 'args': ['agent-braid-like']}
        claude = self.put('.claude.json', {'mcpServers': {'my braid': ours, 'other': other}, 'oauthAccount': 'sentinel-account',
                                           'projects': {'/work/a b': {'mcpServers': {'agent-braid': ours}}, '/work/c': {}}})
        for name in ('agent-braid-analyze', 'agent-braid-of-mine', 'plan'):
            self.put(f'.claude/skills/{name}/SKILL.md', 'x')
        report = self.doctor('--host', 'claude', '--plugin-root', str(plugin))
        self.assertEqual((report['verdict'], self.codes(report)),
                         ('action-required', ['duplicate-server', 'duplicate-server', 'duplicate-skills']))
        nexts = [item['next'] for item in report['problems']]
        self.assertEqual(nexts[:2], ["claude mcp remove 'my braid' --scope user",
                                     "cd '/work/a b' && claude mcp remove agent-braid --scope local"])
        self.assertIn('agent-braid-analyze', nexts[2])
        self.assertNotIn('agent-braid-of-mine', nexts[2])
        self.assertNotIn('sentinel', json.dumps(report))
        # The same standalone installation without the plugin is no duplicate.
        self.assertEqual(self.doctor('--host', 'claude')['problems'], [])
        self.put('.codex/config.toml', '[mcp_servers.agent-braid]\ncommand = "/venv/bin/agent-braid"\nargs = ["tooling", "serve"]\n')
        report = self.doctor('--host', 'codex', '--plugin-root', str(plugin))
        self.assertEqual([item['next'] for item in report['problems']], ['codex mcp remove agent-braid'])
        claude.write_text('{')
        report = self.doctor('--host', 'claude', '--plugin-root', str(plugin))
        self.assertIn('standalone-installation', report['notChecked'])

    def test_a_standalone_installation_with_a_receipt_is_removed_by_its_preview(self):
        from agent_braid.tooling_install import Selection, apply as install, plan
        self.install()
        plugin = self.package()
        user = self.base / 'user'
        user.mkdir()
        (self.base / 'old results').mkdir()
        transaction = plan(Selection(host='claude', scope='user', source_root=self.repo, result_root=self.base / 'old results',
                                     home=user), operation='install', source_checkout=True)
        install(transaction, preview_digest=transaction.preview()['previewDigest'])
        report = self.doctor('--host', 'claude', '--plugin-root', str(plugin))
        self.assertEqual(self.codes(report), ['duplicate-server', 'duplicate-skills'])
        for item in report['problems']:
            self.assertIn(' plugin legacy ', item['next'])
            self.assertIn('--receipt', item['next'])

    def test_two_opencode_sources_are_named_with_the_exact_command(self):
        self.install()
        plugin = self.package()
        first = 'github:jayanez/agent-braid#plugin-dist::path:plugins/agent-braid'
        second = "/a b/it's/plugins/agent-braid"
        config = self.put('.config/opencode/opencode.json', {'plugins': [first, 'other', 'github:x/agent-braid-theme']})
        self.assertEqual(self.doctor('--host', 'opencode', '--plugin-root', str(plugin))['problems'], [])
        config.write_text(json.dumps({'plugins': [first, [second, {}]]}))
        project = self.base / 'project one'
        (project / 'opencode.json').write_text(json.dumps({'plugin': [first]}))
        report = self.doctor('--host', 'opencode', '--project', str(project), '--plugin-root', str(plugin))
        self.assertEqual((report['verdict'], self.codes(report)), ('action-required', ['duplicate-plugin-source'] * 2))
        self.assertEqual(shlex.split(report['problems'][0]['next']), ['opencode', 'plugin', 'remove', second])
        self.assertIn(str(project / 'opencode.json'), report['problems'][1]['next'])
        config.write_text(json.dumps({'plugins': [first, first]}))  # the command would remove both
        report = self.doctor('--host', 'opencode', '--plugin-root', str(plugin))
        self.assertIn(str(config), report['problems'][0]['next'])

    def test_an_opencode_configuration_that_cannot_be_read_is_not_a_clean_result(self):
        self.install()
        arguments = ('--host', 'opencode', '--project', str(self.base), '--plugin-root', str(self.package()))
        self.assertEqual(self.doctor(*arguments)['notChecked'], ['host-connection'])
        self.put('.config/opencode/opencode.json', '{ bad')
        (self.base / 'opencode.json').write_text(json.dumps({'mcp': {'zz': {'command': ['/venv/bin/agent-braid']}}}))
        report = self.doctor(*arguments)
        self.assertEqual(report['notChecked'], ['host-connection', 'standalone-installation'])
        self.assertEqual(self.codes(report), ['duplicate-server'])  # what the other file has is still shown
        self.assertEqual(self.doctor('--support', *arguments)['notChecked'], ['host-connection', 'standalone-installation'])

    def test_a_remedy_in_words_quotes_what_it_takes_from_a_configuration(self):
        self.install()
        plugin = self.package()
        project = self.base / 'p r;x'
        project.mkdir()
        config, name, source = project / 'opencode.json', 'z$(z)', '/a b/plugins/agent-braid'
        config.write_text(json.dumps({'plugins': [source, source], 'mcp': {name: {'command': ['/venv/bin/agent-braid']}}}))
        report = self.doctor('--host', 'opencode', '--project', str(project), '--plugin-root', str(plugin))
        self.assertEqual(self.codes(report), ['duplicate-plugin-source', 'duplicate-server'])
        for item, value in zip(report['problems'], (source, name)):
            self.assertIn(shlex.quote(str(config)), item['next'])
            self.assertIn(shlex.quote(value), item['next'])

    def test_the_support_report_has_nothing_from_the_computer(self):
        """A sentinel in every input: none is in the report, and every value has a closed form."""
        mark = 'sentinel'
        self.home = self.base / f'{mark}-home'
        self.repo = self.base / f'{mark}-repository'
        self.repo.mkdir()
        git('init', '-q', '-b', f'{mark}-branch', self.repo)
        gone = self.base / f'{mark}-gone'
        gone.mkdir()
        git('init', '-q', gone)
        self.install([self.repo, gone])
        shutil.rmtree(gone)
        path = self.home / 'registry.json'
        value = json.loads(path.read_text())
        value['workspaces'].append({'workspaceId': f'{mark}-id', 'sourceRoot': f'/{mark}', 'more': mark})
        value['workspaces'][0]['worktreeRoots'] = [str(self.base / f'{mark}-worktree')]
        path.write_text(json.dumps(value))
        plugin = self.base / f'{mark}-plugin'
        plugin.mkdir()
        (plugin / 'plugin.json').write_text(json.dumps({'version': f'1.0.0-{mark}'}))
        tools = self.base / f'{mark}-tools'
        tools.mkdir()
        for name, answer in (('claude', f'2.1.358 (Claude Code) {mark}'), ('codex', f'codex-cli 0.9.1 {mark}'), ('opencode', mark)):
            (tools / name).write_text(f'#!/bin/sh\n[ "$*" = --version ] && echo "{answer}"\n')
            (tools / name).chmod(0o755)
        (tools / 'git').write_text(f'#!/bin/sh\n[ "$1" = --version ] && echo "git version 2.50.1 ({mark})" && exit\n'
                                   f'exec {shlex.quote(shutil.which("git"))} "$@"\n')
        (tools / 'git').chmod(0o755)
        server = {'command': f'/{mark}/agent-braid', 'args': [mark]}
        self.put('.claude.json', {'mcpServers': {mark: server}, 'projects': {f'/{mark}': {'mcpServers': {mark: server}}},
                                  'oauthAccount': {'emailAddress': f'{mark}@example.com'}})
        self.put('.codex/config.toml', f'[mcp_servers.{mark}]\ncommand = "/{mark}/agent-braid"\n')
        self.put('.config/opencode/opencode.json', {
            'plugins': [f'/{mark}/plugins/agent-braid', f'/{mark}/2/plugins/agent-braid'],
            'mcp': {mark: {'command': [f'/{mark}/agent-braid']}, 'agent-braid': {'command': [mark]}}})
        self.put('.config/opencode/skills/analyze/SKILL.md', mark)
        environment = {'PATH': f"{tools}{os.pathsep}{os.environ['PATH']}", 'SENTINEL': mark, 'USER': mark, 'LOGNAME': mark}
        versions = {'claude': ('claude-code', '2.1.358'), 'codex': ('codex', '0.9.1'), 'opencode': ('opencode', 'unrecognized')}
        for host, (name, version) in versions.items():
            with self.subTest(host):
                arguments = ('--host', host, '--plugin-root', str(plugin), *(('--project', str(self.repo)) if host == 'opencode' else ()))
                self.assertIn(mark, json.dumps(self.doctor(*arguments, code=1, **environment)))  # the full one does have them
                result = self.cli('doctor', '--support', *arguments, **environment)
                self.assertEqual(result.returncode, 1, result.stderr)
                self.assertNotIn(mark, (result.stdout + result.stderr).lower())
                self.assertNotIn(str(self.base), result.stdout)
                report = json.loads(result.stdout)
                self.assertEqual(report['host'], {'name': name, 'version': version})
                self.assertEqual((report['versions']['git'], report['versions']['plugin']), ('2.50.1', 'unrecognized'))
                self.assertEqual({key: report['counts'][key] for key in ('usableWorkspaces', 'unavailableWorkspaces', 'unsafeWorkspaces',
                                                                         'staleWorktreeRoots')},
                                 {'usableWorkspaces': 1, 'unavailableWorkspaces': 1, 'unsafeWorkspaces': 1, 'staleWorktreeRoots': 1})
                self.assertIn('package-invalid', report['problems'])
                self.assertNotIn('other', report['problems'])
                self.assert_closed(report)

    def assert_closed(self, value):
        if isinstance(value, dict):
            for key, item in value.items():
                self.assertRegex(key, r'^[A-Za-z-]+$')
                self.assert_closed(item)
        elif isinstance(value, list):
            for item in value:
                self.assert_closed(item)
        elif isinstance(value, str):
            self.assertRegex(value, r'^([A-Za-z0-9_-]+|\d+(\.\d+)+([a-z-]+\.?\d+)?|agent-braid-plugin-support/v0\.1)$')

    def test_every_problem_of_doctor_has_its_code_in_the_support_report(self):
        from agent_braid import plugin_support
        source = (ROOT / 'agent_braid/plugin_cli.py').read_text().split('def _doctor(')[1].split('\ndef ')[0]
        source += (ROOT / 'agent_braid/plugin_duplicates.py').read_text().split('def find(')[1]
        used = set(re.findall(r"(?:problem|found\.append)\(\(?'([a-z-]+)'", source))
        used |= set(re.findall(r"problem\('([a-z-]+)' if [^,]+ else '([a-z-]+)'", source)[0]) | {'no-usable-workspace', 'setup-required'}
        self.assertEqual(used, set(plugin_support.PROBLEMS))

    def test_the_support_report_works_with_a_registry_that_cannot_be_used_and_without_a_host(self):
        self.home.mkdir(mode=0o700)
        (self.home / 'registry.json').write_text('{')
        (self.home / 'registry.json').chmod(0o600)
        report = self.doctor('--support', code=1)
        self.assertEqual((report['status'], report['problems'], report['host'], report['consents']),
                         ('registry-unusable', {'registry-unusable': 1}, None, None))
        self.assert_closed(report)

    def test_fresh_install_asks_for_a_registration_and_the_command_previews_it(self):
        report = self.doctor()
        self.assertEqual((report['verdict'], self.codes(report)), ('action-required', ['setup-required']))
        preview = json.loads(self.shell(report['problems'][0]['next'], cwd=self.repo))
        self.assertEqual([row['sourceRoot'] for row in preview['registry']['workspaces']], [str(self.repo)])
        self.assertFalse(self.home.exists())
        self.assertIn('plugin register', report['problems'][0]['summary'])

    def test_the_two_statuses_that_stop_every_call_are_explained(self):
        help_text = self.doctor()['statusHelp']
        self.assertEqual(set(help_text), {'registry-unusable', 'reconnect-required'})
        self.assertIn('Reconnect', help_text['reconnect-required'])
        self.home.mkdir(mode=0o700)
        (self.home / 'registry.json').write_text('{')
        (self.home / 'registry.json').chmod(0o600)
        report = self.doctor(code=1)
        self.assertEqual((report['status'], report['statusHelp']), ('registry-unusable', help_text))
        skill = (ROOT / 'integrations/agent-braid/plugin/setup/SKILL.md').read_text()
        guide = (ROOT / 'docs/tooling/NATIVE_PLUGINS.md').read_text()
        for status in help_text:
            self.assertIn(f'`{status}`', skill)
        for text in (skill, guide, help_text['reconnect-required']):  # one meaning and one remedy in the three places
            self.assertIn(plugin_cli._RECONNECT_MEANING, text)
            self.assertIn(plugin_cli._RECONNECT_REMEDY, text)

    def test_a_git_that_is_too_old_or_names_no_version_fails(self):
        self.install()
        tools = self.base / 'other git'
        tools.mkdir()
        real = shutil.which('git')
        for version, codes in (('1.8.3.1', ['git-too-old']), ('2.9.5', ['git-too-old']), ('2.30.9', ['git-too-old']),
                               ('2.31.0', []), ('2.50.1 (Apple Git-155)', []), ('3.0.0', []),
                               ('next', ['git-version-unreadable']), ('v2.50.1', ['git-version-unreadable'])):
            with self.subTest(version):
                (tools / 'git').write_text(f'#!/bin/sh\n[ "$1" = --version ] && echo "git version {version}" && exit\n'
                                           f'exec {shlex.quote(real)} "$@"\n')
                (tools / 'git').chmod(0o755)
                report = self.doctor(code=int(bool(codes)), PATH=f"{tools}{os.pathsep}{os.environ['PATH']}")
                self.assertEqual((report['verdict'], self.codes(report)), ('failed' if codes else 'ok', codes))
                self.assertEqual(report['gitVersion'], version)
                if 'git-version-unreadable' in codes:
                    self.assertIn('starts with "git version" and the number', report['problems'][0]['next'])

    def test_missing_or_broken_git_fails_and_setup_names_it(self):
        self.install()
        empty = self.base / 'no tools'
        empty.mkdir()
        broken = self.base / 'broken tools'
        broken.mkdir()
        (broken / 'git').write_text('#!/bin/sh\nexit 1\n')
        (broken / 'git').chmod(0o755)
        for path in (empty, broken):
            with self.subTest(path.name):
                report = self.doctor(code=1, PATH=str(path))
                self.assertEqual((report['verdict'], self.codes(report)), ('failed', ['git-unavailable']))
                self.assertEqual((report['gitAvailable'], report['gitVersion']), (False, None))
                self.assertTrue(report['problems'][0]['next'])
                refused = self.cli('setup', '--source-root', str(self.repo), PATH=str(path))
                self.assertEqual(refused.returncode, 2)
                self.assertIn('Git was not found', refused.stderr)

    def test_open_registry_mode_reports_the_path_and_a_repair_that_works(self):
        self.install()
        registry = self.home / 'registry.json'
        for target, mode in ((registry, 0o644), (self.home, 0o755), (registry, 0o000)):
            with self.subTest(target=target.name, mode=oct(mode)):
                before = target.stat().st_mode & 0o777
                target.chmod(mode)
                report = self.doctor(code=1)
                self.assertEqual((report['verdict'], self.codes(report)), ('failed', ['registry-unusable']))
                self.assertIn(str(target), report['problems'][0]['summary'])
                self.assertIn(f'mode {before:o}', report['problems'][0]['summary'])
                self.assertEqual((report['registryHome'], report['gitAvailable']), (str(self.home), True))
                self.assertIn('version', report)
                refused = self.cli('setup', '--telemetry', 'local')
                self.assertEqual(refused.returncode, 2)
                self.assertIn(report['problems'][0]['next'], refused.stderr)
                self.shell(report['problems'][0]['next'])
                self.assertEqual(self.doctor()['verdict'], 'ok')

    def test_a_stop_that_leaves_only_the_earlier_copy_is_named(self):
        self.install()
        (self.home / 'registry.json').unlink()
        (self.home / 'registry.json.bak').rename(self.home / 'registry.json.earlier')
        problem, = self.doctor()['problems']
        self.assertEqual(problem['code'], 'setup-required')
        self.assertIn('registry.json.earlier is the copy of an earlier registry', problem['summary'])
        self.install()
        self.assertEqual(self.doctor()['problems'], [])

    def test_damaged_registry_without_a_backup_is_moved_aside(self):
        self.install()
        registry = self.home / 'registry.json'
        (self.home / 'registry.json.damaged').write_text('an earlier one')
        (self.home / 'registry.json.bak').unlink()
        registry.write_text(registry.read_text()[:40])
        damaged = registry.read_bytes()
        plugin = self.package()
        report = self.doctor('--plugin-root', str(plugin), code=1)
        self.assertEqual((report['pluginVersion'], report['package']['status']), ('9.9.9', 'verified'))
        self.assertEqual(registry.read_bytes(), damaged)  # doctor itself changes nothing
        self.shell(report['problems'][0]['next'])
        self.assertEqual(self.codes(self.doctor()), ['setup-required'])
        self.assertEqual((self.home / 'registry.json.damaged').read_text(), 'an earlier one')
        self.assertEqual((self.home / 'registry.json.damaged-next').read_bytes(), damaged)

    def test_a_registry_that_was_moved_aside_still_names_its_copy(self):
        self.install()
        registry = self.home / 'registry.json'
        registry.rename(self.home / 'registry.json.damaged')
        found = self.doctor()['problems']
        self.assertEqual([item['code'] for item in found], ['setup-required'])
        for text in ('registry.json.bak', 'an older version of the plugin', 'check the consents'):
            self.assertIn(text, found[0]['summary'])
        (self.home / 'registry.json.bak').unlink()
        self.assertNotIn('registry.json.bak', self.doctor()['problems'][0]['summary'])

    def test_a_registry_of_the_first_format_is_a_migration_and_not_an_error(self):
        self.install()
        registry = self.home / 'registry.json'
        registry.write_text(json.dumps({'schema': 'agent-braid-plugin-registry/v0.1',
                                        'workspaces': json.loads(registry.read_text())['workspaces']}))
        self.assertIn('migration-required', [item['code'] for item in self.doctor()['problems']])

    def test_damaged_registry_does_not_bring_back_withdrawn_consent(self):
        registry, backup = self.home / 'registry.json', self.home / 'registry.json.bak'
        self.install()
        for mode in ('local', 'off'):
            preview = plan_setup(self.home, [], telemetry=mode)
            apply(self.home, preview, preview['previewDigest'])
        copy = backup.read_bytes()
        self.assertEqual(json.loads(copy)['telemetry'], 'off')
        registry.write_text('{')
        found, = self.doctor(code=1)['problems']
        # The copy is named as a separate choice; the command does not use it.
        self.assertIn('registry.json.bak', found['summary'])
        self.assertNotIn('.bak', found['next'])
        self.shell(found['next'])
        self.assertEqual(load(self.home), {'schema': 'agent-braid-plugin-registry/v0.2', 'telemetry': 'off', 'workspaces': []})
        self.assertEqual(backup.read_bytes(), copy)
        # The user can still choose the copy, and then has the repositories back with the consent as it was.
        shutil.copy2(backup, registry)
        restored = load(self.home)
        self.assertEqual((restored['telemetry'], len(restored['workspaces'])), ('off', 1))
        self.assertEqual(self.doctor()['verdict'], 'ok')
        # A copy that cannot be read is not named.
        registry.write_text('{')
        backup.write_text('{')
        self.assertNotIn('.bak', self.doctor(code=1)['problems'][0]['summary'])

    def test_registry_a_newer_version_may_own_only_asks_for_the_update(self):
        self.install()
        registry = self.home / 'registry.json'
        value = json.loads(registry.read_text())
        for change in ({'schema': 'agent-braid-plugin-registry/v0.3'}, {'added': 1}, {'telemetry': 'later'}, {'systemOne': 'later'}):
            with self.subTest(change):
                registry.write_text(json.dumps({**value, **change}))
                written = registry.read_bytes()
                report = self.doctor('--host', 'claude', code=1)
                self.assertEqual(self.codes(report), ['registry-newer'])
                self.assertEqual(report['problems'][0]['next'], 'claude plugin marketplace update agent-braid && '
                                 'claude plugin update agent-braid@agent-braid --scope user')
                refused = self.cli('setup', '--telemetry', 'off')
                self.assertIn('next: update Agent Braid', refused.stderr)
                self.assertNotIn('mv ', refused.stderr + self.doctor(code=1)['problems'][0]['next'])
                self.assertEqual(registry.read_bytes(), written)
        for change in ({'schema': 'other'}, {'telemetry': None}):
            with self.subTest(change):
                registry.write_text(json.dumps({**value, **change}))
                self.assertEqual(self.codes(self.doctor(code=1)), ['registry-unusable'])

    def test_open_lock_or_results_are_reported_before_setup_refuses_them(self):
        self.install()
        identifier = load(self.home)['workspaces'][0]['workspaceId']
        results = self.home / 'results'
        for target, mode in ((self.home / 'registry.lock', 0o644), (self.home / 'registry.lock', 0o000),
                             (results, 0o755), (results / identifier, 0o755)):
            with self.subTest(target=target.name, mode=oct(mode)):
                target.chmod(mode)
                report = self.doctor()
                self.assertEqual((report['verdict'], self.codes(report)), ('action-required', ['state-not-private']))
                self.assertIn(str(target), report['problems'][0]['summary'])
                self.assertEqual(target.stat().st_mode & 0o777, mode)  # doctor itself changes nothing
                digest = plan_setup(self.home, [], telemetry='off')['previewDigest']
                change = ('setup', '--telemetry', 'off', '--apply', '--preview-digest', digest)
                self.assertEqual(self.cli(*change).returncode, 2)
                self.shell(report['problems'][0]['next'])
                self.assertEqual(self.doctor()['verdict'], 'ok')
                self.assertEqual(self.cli(*change).returncode, 0)

    def test_unsafe_workspace_has_a_command_that_previews_its_removal(self):
        self.install([self.repo, self.second_repo()])
        registry = self.home / 'registry.json'
        value = json.loads(registry.read_text())
        value['workspaces'][0]['worktreeRoots'] = [str(self.home)]
        registry.write_text(json.dumps(value))
        self.assertEqual(len(inspect_registry(self.home)['quarantined']), 1)
        report = self.doctor()
        self.assertEqual((report['verdict'], self.codes(report)), ('action-required', ['registry-prune']))
        preview = json.loads(self.shell(report['problems'][0]['next']))
        self.assertEqual(preview['registry']['workspaces'], value['workspaces'][1:])

    def test_next_commands_use_the_launcher_that_started_doctor(self):
        plugin = self.package()
        launch = str(plugin / 'launch')
        # The packaged launcher exports its root, so --plugin-root is not needed there.
        for argv, env in (((), {'AGENT_BRAID_PLUGIN_ROOT': str(plugin)}), (('--plugin-root', str(plugin)), {})):
            with self.subTest(argv):
                report = self.doctor(*argv, **env)
                self.assertEqual(report['bundledCli'], launch)
                self.assertTrue(report['problems'][0]['next'].startswith(f"'{launch}' plugin setup "))

    def test_home_behind_a_link_names_the_canonical_one(self):
        self.install()
        real, self.home = self.home, self.base / 'link'
        self.home.symlink_to(real)
        report = self.doctor(code=1)
        self.assertEqual(report['problems'][0]['next'], f'export AGENT_BRAID_HOME={real}')

    def test_deleted_worktree_and_deleted_repository_have_commands_that_preview_the_repair(self):
        worktree = self.base / 'worktree'
        worktree.mkdir()
        preview = plan_setup(self.home, [self.repo], worktree_roots=[worktree])
        apply(self.home, preview, preview['previewDigest'])
        worktree.rmdir()
        report = self.doctor()
        self.assertEqual((report['verdict'], self.codes(report)), ('action-required', ['registry-prune']))
        self.assertEqual(json.loads(self.shell(report['problems'][0]['next']))['registry']['workspaces'][0]['worktreeRoots'], [])
        self.install([self.second_repo()])
        shutil.rmtree(self.repo)
        report = self.doctor()
        self.assertEqual(self.codes(report), ['registry-prune', 'workspace-unavailable'])
        self.assertEqual(len(json.loads(self.shell(report['problems'][1]['next']))['registry']['workspaces']), 1)
        shutil.rmtree(self.base / 'project two')
        self.assertEqual(self.codes(self.doctor())[-1], 'no-usable-workspace')

    def test_a_registered_root_whose_git_file_names_another_repository_is_named_with_its_reason(self):
        """The row stays in the registry and is refused when it is used; doctor is where the user learns why."""
        self.install()
        other = self.second_repo()
        shutil.rmtree(self.repo / '.git')
        (self.repo / '.git').write_text(f'gitdir: {other}/.git\n')
        report = self.doctor()
        self.assertEqual((report['verdict'], self.codes(report)), ('action-required', ['git-data-elsewhere']))
        problem = report['problems'][0]
        self.assertIn(str(self.repo), problem['summary'])
        self.assertIn('does not name it back', problem['summary'])
        self.assertIn('`git config core.worktree', problem['summary'])
        self.assertIn('Never do that in a directory that you received', problem['summary'])
        self.assertNotIn(str(other), json.dumps(report))
        self.assertEqual(json.loads(self.shell(problem['next']))['registry']['workspaces'], [])

    def test_a_directory_that_another_user_can_change_is_named_with_the_command_that_ends_it(self):
        with tempfile.TemporaryDirectory(prefix='agent-braid-place-', dir='/tmp') as name:  # others can enter `/tmp`
            shared = Path(name).resolve() / 'shared directory'
            shared.mkdir()
            shared.parent.chmod(0o755)
            root = shared / 'repo'
            git('init', '-q', root)
            shared.chmod(0o777)
            with self.assertRaisesRegex(RegistryError, 'another user of this computer can change') as caught:
                plan_setup(self.home, [root])
            self.assertIn(f"`chmod go-w '{shared}'`", str(caught.exception))
            shared.chmod(0o755)
            self.install([root])
            self.assertEqual(self.doctor()['problems'], [])
            shared.chmod(0o777)
            problem, = self.doctor()['problems']
            self.assertEqual(problem['code'], 'git-data-elsewhere')
            self.assertIn(f"The mode of {shared} lets another user write there: run `chmod go-w '{shared}'`", problem['summary'])
            self.shell(f"chmod go-w '{shared}'")
            self.assertEqual(self.doctor()['problems'], [])

    @unittest.skipUnless(sys.platform == 'darwin', 'the access lists of macOS')
    def test_an_access_list_on_the_state_is_named_with_the_command_that_removes_it(self):
        self.install()
        self.shell(f"chmod +a 'everyone allow list,search' {shlex.quote(str(self.home / 'results'))}")
        problem, = self.doctor()['problems']
        self.assertEqual(problem['code'], 'state-not-private')
        self.shell(problem['next'])
        self.assertEqual(self.doctor()['problems'], [])

    def test_git_that_refuses_or_does_not_answer_is_not_called_another_place(self):
        worktree = self.base / 'worktree'
        git('-C', self.repo, 'commit', '-q', '--allow-empty', '-m', 'first')
        git('-C', self.repo, 'worktree', 'add', '-q', '--detach', worktree)
        preview = plan_setup(self.home, [self.repo], worktree_roots=[worktree])
        apply(self.home, preview, preview['previewDigest'])
        tools = self.base / 'slow tools'
        tools.mkdir()
        (tools / 'git').write_text(f'#!/bin/sh\ncase "$*" in *--git-common-dir*) exec sleep 20;; esac\nexec {shutil.which("git")} "$@"\n')
        (tools / 'git').chmod(0o755)
        report = self.doctor(PATH=f'{tools}{os.pathsep}{os.environ["PATH"]}')
        self.assertEqual(self.codes(report), ['git-timeout'])  # one wait, not one for each root
        entry = (worktree / '.git').read_text()
        (worktree / '.git').write_text(f'gitdir: {self.second_repo()}/.git\n')
        report = self.doctor(PATH=f'{tools}{os.pathsep}{os.environ["PATH"]}')
        self.assertEqual(self.codes(report), ['git-timeout', 'git-data-elsewhere'])  # the files are still read
        (tools / 'git').write_text('#!/bin/sh\nexit 1\n')
        self.assertEqual(self.codes(self.doctor(code=1, PATH=str(tools))), ['git-unavailable', 'git-data-elsewhere'])
        (worktree / '.git').write_text(entry)
        with (self.repo / '.git' / 'config').open('a') as stream:
            stream.write('[broken')
        report = self.doctor()
        self.assertEqual((report['verdict'], self.codes(report)), ('action-required', ['git-refuses'] * 2))
        self.assertNotIn('removal', report['problems'][0]['summary'])
        self.assertEqual(report['problems'][0]['next'], shlex.join(['git', '-C', str(self.repo), 'status']))

    def test_a_registered_worktree_that_names_another_repository_gets_the_remedy_too(self):
        worktree = self.base / 'worktree'
        worktree.mkdir()
        preview = plan_setup(self.home, [self.repo], worktree_roots=[worktree])
        apply(self.home, preview, preview['previewDigest'])
        (worktree / '.git').write_text(f"gitdir: {self.second_repo()}/.git\n")
        problem, = self.doctor()['problems']
        self.assertIn(f'The registered worktree {worktree} of {self.repo}', problem['summary'])
        self.assertIn('Never do that in a directory that you received', problem['summary'])

    def test_a_registered_root_that_borrows_refs_or_objects_is_named_with_its_reason(self):
        """A `.git` directory of the root itself can still read another repository; doctor does not call it clean."""
        self.install()
        other = self.second_repo()
        data = self.repo / '.git'
        (data / 'objects' / 'info').mkdir(exist_ok=True)

        def named(reason):
            report = self.doctor()
            self.assertEqual((report['verdict'], self.codes(report)), ('action-required', ['git-data-elsewhere']))
            self.assertIn(reason, report['problems'][0]['summary'])
            self.assertNotIn(str(other), json.dumps(report))

        (data / 'objects' / 'info' / 'alternates').write_text(f'{other}/.git/objects\n')
        named('borrows the objects of another place')
        self.assertIn('`git repack -a -d`', self.doctor()['problems'][0]['summary'])  # a row of alpha.9 finds its way back
        (data / 'objects' / 'info' / 'alternates').unlink()
        self.assertEqual(self.codes(self.doctor()), [])
        config = (data / 'config').read_text()
        for line, reason in ((f'[core] worktree = {other}', 'Git reads another working tree'),
                             (f'[extensions] refStorage = files://{other}/.git', 'reads the refs of another place')):
            (data / 'config').write_text(f'{config}{line}\n')
            named(reason)
        (data / 'config').write_text(config)
        shutil.rmtree(data / 'refs' / 'heads')
        (data / 'refs' / 'heads').symlink_to(other / '.git' / 'refs' / 'heads')
        named('links to the Git data of another place')
        self.assertNotIn('Only if', self.doctor()['problems'][0]['summary'])  # no remedy helps here, so none is printed

    def test_deleted_results_ask_to_register_again_not_to_remove(self):
        self.install()
        shutil.rmtree(self.home / 'results')
        report = self.doctor()
        self.assertEqual(self.codes(report), ['results-missing', 'no-usable-workspace'])
        command = report['problems'][0]['next']
        digest = json.loads(self.shell(command))['previewDigest']
        self.shell(f'{command} --apply --preview-digest {digest}')
        self.assertEqual(self.doctor()['verdict'], 'ok')

    def test_changed_package_fails_with_the_reinstall_command_of_the_host(self):
        self.install()
        plugin = self.package()
        (plugin / 'extra').write_text('x')
        report = self.doctor('--host', 'claude', '--plugin-root', str(plugin), code=1)
        self.assertEqual((report['verdict'], self.codes(report)), ('failed', ['package-invalid']))
        self.assertIn('claude plugin install agent-braid@agent-braid', report['problems'][0]['next'])
        self.assertEqual(report['package']['status'], 'failed')


if __name__ == '__main__':
    unittest.main()
