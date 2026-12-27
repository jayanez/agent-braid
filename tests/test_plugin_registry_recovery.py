# SPDX-License-Identifier: AGPL-3.0-only
"""The way back from a bad registry change: rollback to alpha.9, the backup copy, and refusals that name a repair."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import types
import unittest
from unittest import mock

from agent_braid import plugin_registry
from agent_braid.plugin_registry import RegistryError, apply, discover, load, plan_setup
from tests import test_plugin_registry as registry_tests

ROOT = Path(__file__).resolve().parents[1]
# agent_braid/plugin_registry.py as packaged for both platforms in the published tag. The source commit holds the same
# Git blob, so a clone that did not fetch the tag still has it.
ALPHA9_BLOB = 'f0cd7bd5b0d8551c7e2cdd3e80a33839288ed7f8'
ALPHA9_PATH = ('agent-braid--v0.1.0-alpha.9:plugins/agent-braid/runtime/{}/lib/python3.12/site-packages/'
               'agent_braid/plugin_registry.py')


def git(*argv):
    return subprocess.run(['git', '-C', str(ROOT), *argv], capture_output=True, check=False)


class RegistryRecoveryTests(unittest.TestCase):
    setUp = registry_tests.PluginRegistryTests.setUp
    install = registry_tests.PluginRegistryTests.install
    second_repo = registry_tests.PluginRegistryTests.second_repo

    def alpha9(self):
        """The alpha.9 registry module, run from its published bytes."""
        source = git('cat-file', 'blob', ALPHA9_BLOB)
        if source.returncode:
            if os.environ.get('CI'):
                self.fail('CI fetches the whole history, so the alpha.9 reader must be there')
            self.skipTest('the Git history that holds the alpha.9 reader is not available')
        for platform in ('macos-arm64', 'linux-x86_64'):
            tagged = git('rev-parse', '--verify', '--quiet', ALPHA9_PATH.format(platform))
            if tagged.returncode == 0:
                self.assertEqual(tagged.stdout.decode().strip(), ALPHA9_BLOB)
        module = types.ModuleType('alpha9_plugin_registry')
        exec(compile(source.stdout, 'alpha9_plugin_registry.py', 'exec'), module.__dict__)
        return module

    def test_alpha9_reads_and_changes_what_this_version_writes(self):
        alpha9 = self.alpha9()
        other = self.second_repo()
        worktree = self.base / 'worktree'
        worktree.mkdir()
        grants = self.base / 'grants'
        grants.mkdir()
        steps = (dict(sources=[self.repo, other]), dict(sources=[self.repo], worktree_roots=[worktree]),
                 dict(sources=[self.repo], runtime=True, grant_store=grants),
                 dict(sources=[], telemetry='local', system_one='shadow', lightning='lab'))
        for step in steps:
            preview = plan_setup(self.home, **step)
            apply(self.home, preview, preview['previewDigest'])
            self.assertEqual(alpha9.load(self.home), load(self.home))
        self.assertTrue((self.home / 'registry.json.bak').is_file())
        # After a rollback alpha.9 still previews and applies its own change, and this version reads the result.
        identifier = load(self.home)['workspaces'][0]['workspaceId']
        preview = alpha9.plan_setup(self.home, [], remove=[identifier])
        alpha9.apply(self.home, preview, preview['previewDigest'])
        self.assertEqual(len(load(self.home)['workspaces']), 1)
        # The check can fail: alpha.9 refuses a member it does not know.
        path = self.home / 'registry.json'
        path.write_text(json.dumps(dict(json.loads(path.read_text()), added=1)))
        with self.assertRaises(alpha9.RegistryError):
            alpha9.load(self.home)

    def test_the_copy_restores_every_workspace_and_the_current_consent_after_a_damage(self):
        path, backup = self.home / 'registry.json', self.home / 'registry.json.bak'
        steps = (dict(sources=[self.repo]), dict(sources=[self.second_repo()]), dict(sources=[], telemetry='local'),
                 dict(sources=[], telemetry='off'))
        for count, step in zip((1, 2, 2, 2), steps):
            with self.subTest(step):
                preview = plan_setup(self.home, **step)
                self.assertTrue(any('registry.json.bak' in effect for effect in preview['effects']))
                apply(self.home, preview, preview['previewDigest'])
                written = path.read_bytes()
                path.write_bytes(written[:40])  # an edit by hand that failed
                with self.assertRaises(RegistryError) as caught:
                    load(self.home)
                self.assertIn('registry.json.bak', caught.exception.repair['note'])
                self.assertEqual(backup.stat().st_mode & 0o777, 0o600)
                shutil.copyfile(backup, path)
                self.assertEqual(path.read_bytes(), written)
                restored = load(self.home)
                self.assertEqual((len(restored['workspaces']), restored['telemetry']), (count, step.get('telemetry', 'off')))
                self.assertEqual(list(self.home.glob('.registry-*')), [])

    def test_a_damaged_registry_never_becomes_the_copy(self):
        path, backup = self.home / 'registry.json', self.home / 'registry.json.bak'
        self.install()
        self.install([self.second_repo()])
        value = json.loads(path.read_text())
        value['workspaces'][0]['resultRoot'] = '/elsewhere'
        path.write_text(json.dumps(value))
        preview = plan_setup(self.home, [], prune_stale=True)
        apply(self.home, preview, preview['previewDigest'])
        self.assertEqual(backup.read_bytes(), path.read_bytes())
        self.assertEqual(plugin_registry.inspect_registry(self.home)['quarantined'], [])

    def test_a_stop_between_the_two_files_leaves_no_older_copy(self):
        self.install()
        preview = plan_setup(self.home, [], telemetry='local')
        apply(self.home, preview, preview['previewDigest'])
        replace = os.replace

        def stopped(source, target):
            if Path(target).name == 'registry.json.bak':
                raise KeyboardInterrupt
            replace(source, target)

        preview = plan_setup(self.home, [], telemetry='off')
        with mock.patch.object(plugin_registry.os, 'replace', stopped), self.assertRaises(KeyboardInterrupt):
            apply(self.home, preview, preview['previewDigest'])
        self.assertEqual(load(self.home)['telemetry'], 'off')
        self.assertFalse((self.home / 'registry.json.bak').exists())

    def test_registering_after_the_damaged_file_was_moved_aside_keeps_the_only_good_copy(self):
        path, earlier = self.home / 'registry.json', self.home / 'registry.json.earlier'
        for name in (earlier, self.home / 'registry.json.earlier-next'):
            with self.subTest(name.name):
                self.install()
                self.install([self.second_repo() if name == earlier else self.base / 'project two'])
                good = path.read_bytes()
                self.assertFalse(plugin_registry.copy_without_registry(self.home))
                path.write_bytes(good[:40])
                path.rename(self.home / f'moved-{name.name}')
                self.assertTrue(plugin_registry.copy_without_registry(self.home))
                self.install()
                self.assertEqual(name.read_bytes(), good)
                self.assertEqual(name.stat().st_mode & 0o777, 0o600)
                self.assertEqual((self.home / 'registry.json.bak').read_bytes(), path.read_bytes())

    def test_a_copy_that_this_version_cannot_use_is_kept_too(self):
        path, backup, earlier = (self.home / f'registry.json{end}' for end in ('', '.bak', '.earlier'))
        for case in ('mode', 'newer', 'damaged'):
            with self.subTest(case):
                self.install()
                if case == 'mode':
                    backup.chmod(0o644)
                else:
                    backup.write_bytes(b'damaged' if case == 'damaged' else path.read_bytes().replace(b'/v0.2', b'/v0.3'))
                content = backup.read_bytes()
                path.unlink()
                self.assertFalse(plugin_registry.copy_without_registry(self.home))
                self.install()
                self.assertEqual(earlier.read_bytes(), content)
                self.assertEqual(backup.read_bytes(), path.read_bytes())
                earlier.unlink()

    def test_an_unchanged_registry_gets_its_copy_too(self):
        self.install()
        path, backup = self.home / 'registry.json', self.home / 'registry.json.bak'
        backup.unlink()  # the state after an update from alpha.9
        before = path.read_bytes()
        self.install()
        self.assertEqual((path.read_bytes(), backup.read_bytes()), (before, before))

    def test_a_copy_that_fails_after_the_change_is_a_missing_copy_and_not_a_refusal(self):
        self.install()
        replace, other = os.replace, self.second_repo()

        def failed(source, target):
            if Path(target).name == 'registry.json.bak':
                raise OSError(5, 'Input/output error')
            replace(source, target)

        with mock.patch.object(plugin_registry.os, 'replace', failed):
            self.install([other])
        rows = load(self.home)['workspaces']
        self.assertEqual(len(rows), 2)
        self.assertTrue(all(Path(row['resultRoot']).is_dir() for row in rows))
        self.assertFalse((self.home / 'registry.json.bak').exists())
        self.assertEqual(list(self.home.glob('.registry-*')), [])

    def test_a_stop_after_the_change_keeps_the_result_directories_and_one_before_it_does_not(self):
        self.install()
        replace, other = os.replace, self.second_repo()
        for stop, count in (('registry.json', 1), ('registry.json.bak', 2)):
            def stopped(source, target, stop=stop):
                if Path(target).name == stop:
                    raise KeyboardInterrupt
                replace(source, target)

            with self.subTest(stop), mock.patch.object(plugin_registry.os, 'replace', stopped):
                with self.assertRaises(KeyboardInterrupt):
                    self.install([other])
                rows = load(self.home)['workspaces']
                self.assertEqual((len(rows), len(list((self.home / 'results').iterdir()))), (count, count))
                self.assertTrue(all(Path(row['resultRoot']).is_dir() for row in rows))

    def test_a_backup_that_cannot_be_written_leaves_the_registry_as_it_was(self):
        self.install()
        before = (self.home / 'registry.json').read_bytes()
        (self.home / 'registry.json.bak').unlink()
        (self.home / 'registry.json.bak').mkdir()
        preview = plan_setup(self.home, [], telemetry='local')
        with self.assertRaises(OSError):
            apply(self.home, preview, preview['previewDigest'])
        self.assertEqual((self.home / 'registry.json').read_bytes(), before)
        self.assertEqual(list(self.home.glob('.registry-*')), [])

    def test_v01_migration_keeps_no_v01_copy(self):
        self.install()
        path = self.home / 'registry.json'
        rows = json.loads(path.read_text())['workspaces']
        path.write_text(json.dumps({'schema': 'agent-braid-plugin-registry/v0.1', 'workspaces': rows}))
        preview = plan_setup(self.home, [], telemetry='off')
        apply(self.home, preview, preview['previewDigest'])
        self.assertEqual((self.home / 'registry.json.bak').read_bytes(), path.read_bytes())
        self.assertEqual(json.loads(path.read_text())['schema'], plugin_registry.SCHEMA)

    def test_a_deleted_repository_does_not_block_registering_another(self):
        self.install()
        shutil.rmtree(self.repo)
        self.install([self.second_repo()])
        self.assertEqual(len(load(self.home)['workspaces']), 2)
        # A repository that the change does name is still checked again at apply.
        third = self.base / 'project three'
        subprocess.run(['git', 'init', '-q', str(third)], check=True)
        preview = plan_setup(self.home, [third])
        shutil.rmtree(third / '.git')
        with self.assertRaisesRegex(RegistryError, 'changed after preview'):
            apply(self.home, preview, preview['previewDigest'])

    def test_inherited_git_variables_do_not_choose_the_repository(self):
        plain = self.base / 'not a repository'
        plain.mkdir()
        with mock.patch.dict(os.environ, {'GIT_DIR': str(self.repo / '.git'), 'GIT_WORK_TREE': str(plain)}):
            with self.assertRaisesRegex(RegistryError, 'top-level Git repository'):
                plan_setup(self.home, [plain])
            self.assertEqual(discover(self.home, current=plain)['candidates'], [])
            self.install()
        self.assertEqual(load(self.home)['workspaces'][0]['sourceRoot'], str(self.repo))

    def test_a_preview_made_by_hand_over_a_damaged_registry_is_refused(self):
        self.install()
        path = self.home / 'registry.json'
        for damaged in (b'[]', b'{}', b'{"schema": "agent-braid-plugin-registry/v0.2"}'):
            with self.subTest(damaged):
                preview = plan_setup(self.home, [], telemetry='off') if damaged == b'[]' else preview
                path.write_bytes(damaged)
                preview = {**preview, 'beforeSha256': plugin_registry._hash(damaged)}
                digest = plugin_registry._hash(plugin_registry._bytes({k: v for k, v in preview.items() if k != 'previewDigest'}))
                with self.assertRaises(RegistryError):
                    apply(self.home, {**preview, 'previewDigest': digest}, digest)
                self.assertEqual(path.read_bytes(), damaged)

    def test_a_directory_that_is_not_a_repository_costs_one_git_process(self):
        plain = self.base / 'plain'
        plain.mkdir()
        with mock.patch.object(plugin_registry, '_git', wraps=plugin_registry._git) as git_calls:
            self.assertIsNone(plugin_registry._repository(plain))
        self.assertEqual(git_calls.call_count, 1)

    def test_state_of_another_user_is_named_and_not_changed(self):
        self.install()
        rows = load(self.home)['workspaces']
        with mock.patch.object(plugin_registry.os, 'getuid', return_value=os.getuid() + 1):
            with self.assertRaises(RegistryError) as caught:
                load(self.home)
            repairs = [caught.exception.repair, *plugin_registry.state_repairs(self.home, rows)]
        self.assertEqual([item['path'] for item in repairs], [str(path) for path in (
            self.home, self.home / 'registry.lock', self.home / 'results', rows[0]['resultRoot'])])
        for item in repairs:
            self.assertIn('belong to the current user', item['note'])
            self.assertTrue(item['command'].startswith('ls -ld '))

    def test_refusal_text_stays_free_of_paths_and_the_repair_names_them(self):
        self.install()
        (self.home / 'registry.json').chmod(0o644)
        with self.assertRaises(RegistryError) as caught:
            load(self.home)
        self.assertNotIn(str(self.home), str(caught.exception))
        self.assertEqual(caught.exception.repair['path'], str(self.home / 'registry.json'))


if __name__ == '__main__':
    unittest.main()
