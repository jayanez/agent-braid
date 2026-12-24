# SPDX-License-Identifier: AGPL-3.0-only
"""`plugin doctor`: one verdict, and for every problem the command that comes next."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import unittest

from agent_braid.plugin_package import inventory
from agent_braid.plugin_registry import apply, load, plan_setup
from tests import test_plugin_registry as registry_tests

ROOT = Path(__file__).resolve().parents[1]


class PluginDoctorTests(unittest.TestCase):
    setUp = registry_tests.PluginRegistryTests.setUp
    install = registry_tests.PluginRegistryTests.install
    second_repo = registry_tests.PluginRegistryTests.second_repo

    def cli(self, *argv, cwd=ROOT, **env):
        return subprocess.run([sys.executable, '-m', 'agent_braid', 'plugin', *argv, '--home', str(self.home)],
                              capture_output=True, text=True, cwd=cwd, timeout=60,
                              env=dict(os.environ, PYTHONPATH=str(ROOT), **env))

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

    def test_fresh_install_asks_for_a_registration_and_the_command_previews_it(self):
        report = self.doctor()
        self.assertEqual((report['verdict'], self.codes(report)), ('action-required', ['setup-required']))
        preview = json.loads(self.shell(report['problems'][0]['next'], cwd=self.repo))
        self.assertEqual([row['sourceRoot'] for row in preview['registry']['workspaces']], [str(self.repo)])
        self.assertFalse(self.home.exists())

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

    def test_damaged_registry_without_a_backup_is_moved_aside(self):
        self.install()
        registry = self.home / 'registry.json'
        (self.home / 'registry.json.damaged').write_text('an earlier one')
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

    def test_damaged_registry_with_a_backup_is_restored_from_it(self):
        self.install()
        previous = load(self.home)
        self.install([self.second_repo()])
        (self.home / 'registry.json').write_text('{')
        report = self.doctor(code=1)
        self.assertIn('withdrawn', report['problems'][0]['summary'])
        self.shell(report['problems'][0]['next'])
        self.assertEqual(load(self.home), previous)
        self.assertEqual(self.doctor()['verdict'], 'ok')
        # A backup that cannot be read is not offered.
        (self.home / 'registry.json').write_text('{')
        (self.home / 'registry.json.bak').write_text('{')
        self.assertNotIn('.bak', self.doctor(code=1)['problems'][0]['next'])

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
