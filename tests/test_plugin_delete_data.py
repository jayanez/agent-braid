# SPDX-License-Identifier: AGPL-3.0-only
"""`plugin delete-data`: every Agent Braid directory of this user after one question, and nothing else."""
import fcntl
import json
import os
from pathlib import Path
import shutil
import unittest
from unittest import mock

from agent_braid import harness_otel_store, plugin_data, plugin_registry as registry, system_one_shadow, tooling_telemetry
from agent_braid import view_cli, view_serve
from agent_braid.plugin_mcp import write_report_copy
from tests.test_plugin_register import Base, tree


class DeleteDataTests(Base):
    def setUp(self):
        super().setUp()
        temporary = self.base / 'tmp'
        temporary.mkdir()
        os.environ['TMPDIR'] = str(temporary)  # what a stopped check left there counts too; Base restores the environment
        self.shared = self.user / '.local/share/agent-braid'
        self.viewer = self.user / '.local/share/agent-braid-view'

    def fill(self):
        """One of each file that the product writes, by its own writer where that is simple."""
        self.assertEqual(self.run_cli('register', '--repository', self.repo, '--yes')[0], 0)
        preview = registry.plan_setup(None, [], telemetry='local')
        registry.apply(None, preview, preview['previewDigest'])
        row = registry.load()['workspaces'][0]
        write_report_copy(Path(row['resultRoot']), Path(row['resultRoot']), b'{}')
        run = Path(row['resultRoot']) / 'run-1' / 'repository'
        run.mkdir(parents=True)
        (run / 'any name').write_text('x')
        tooling_telemetry.Store().record('mcp', 'analyze-work', 'ok', 1)
        self.viewer.mkdir(parents=True)
        self.viewer.chmod(0o700)
        view_serve._ingest_token_file(self.viewer)
        view_serve._owner_token_file(self.viewer, 4321)
        notices = self.home / 'notify'
        notices.mkdir()
        for name in ('notices.log', 'notices.log.1', 'notices.log.started', 'notices.log.size-rotated'):
            (notices / name).write_text('x')
        (self.home / 'system-one-promotion.json').write_text('{}')

    def laboratory(self):
        for directory, names in ((self.shared / 'system-one', ('store.lock', 'salt.key', 'episodes-2026-12-24.jsonl')),
                                 (self.shared / 'system-one-replay', ('episodes-2026-12-24.jsonl',)),
                                 (self.shared / 'otel-spans', ('store.lock', f"2026-12-24-{'a' * 64}.otlp.json")),
                                 (self.home / 'lightning', ('lightning.json',))):
            directory.mkdir(parents=True)
            for name in names:
                (directory / name).write_text('x')

    def delete(self, *argv, answer=''):
        return self.run_cli('delete-data', *argv, answer=answer)

    def test_the_directories_are_the_ones_the_stores_use(self):
        for path in (tooling_telemetry.default_directory(), system_one_shadow.default_directory(),
                     system_one_shadow.replay_directory(), harness_otel_store.default_directory()):
            self.assertEqual(path.parent, plugin_data._shared())
            self.assertTrue(any(names.fullmatch(path.name) for names, *_ in plugin_data._SHARED), path)
        self.assertEqual(plugin_data._viewers(), [view_cli.default_runtime_dir()])
        with mock.patch.dict(os.environ, XDG_RUNTIME_DIR='/run/user/1'):
            self.assertEqual(plugin_data._viewers()[0], view_cli.default_runtime_dir())

    def test_a_home_of_the_variable_has_its_own_counters_and_the_others_stay(self):
        self.fill()
        before = tree(self.shared / 'telemetry')
        other = self.user / 'other home'
        with mock.patch.dict(os.environ, AGENT_BRAID_HOME=str(other)):
            self.assertEqual(self.run_cli('register', '--repository', self.repo, '--yes')[0], 0)
            tooling_telemetry.Store().record('mcp', 'analyze-work', 'ok', 1)
            self.assertIn(str(other), {entry['path'] for entry in self.delete('--dry-run', '--home', self.home)[1]['kept']})
            code, output, err = self.delete('--yes')
            self.assertEqual((code, output['status']), (0, 'deleted'), err)
            self.assertEqual([area['paths'] for area in output['areas'] if area['name'] == 'telemetry'], [[str(other / 'telemetry')]])
            self.assertIn(str(self.shared / 'telemetry'), {entry['path'] for entry in output['kept']})
            self.assertFalse(other.exists())
            self.assertEqual(tree(self.shared / 'telemetry'), before)
            # The default home, named while the variable is set, still has the counters that its sessions wrote.
            self.assertEqual(self.delete('--yes', '--home', self.home)[1]['status'], 'deleted')
            self.assertFalse((self.shared / 'telemetry').exists())

    def test_deletes_everything_after_one_question_and_nothing_else(self):
        self.fill()
        outside = self.user / '.local/share/other'
        outside.mkdir()
        repository = tree(self.repo)
        code, output, err = self.delete(answer='y\n')
        self.assertEqual((code, output['status'], output['remaining']), (0, 'deleted', []), err)
        self.assertEqual(err.count('[y/N]'), 1)
        self.assertEqual({area['name'] for area in output['areas']}, {'registry', 'results', 'notices', 'telemetry', 'viewer'})
        for path in (self.home / 'registry.json', self.home / 'results', self.shared / 'telemetry', self.viewer):
            self.assertIn(str(path), err)
        holds = {area['name']: area['holds'] for area in output['areas']}
        self.assertIn('system-one-promotion.json', holds['registry'])
        for path in (self.home, self.shared, self.viewer):
            self.assertFalse(os.path.lexists(path), path)
        self.assertEqual((tree(self.repo), outside.is_dir()), (repository, True))
        main = 'claude plugin uninstall agent-braid@agent-braid'
        self.assertTrue(output['removePlugin']['claude-code'].startswith(
            f'claude plugin uninstall agent-braid-notify@agent-braid --scope user; {main}'))
        code, output, err = self.delete(answer='')
        self.assertEqual((code, output['status']), (0, 'nothing-to-delete'))
        self.assertTrue(output['removePlugin']['claude-code'].startswith(main))  # no trace of the companion
        (self.home / 'notify').mkdir(parents=True)
        (self.home / 'notify' / 'mode').write_text('off')  # kept, and a trace
        self.assertIn('agent-braid-notify', self.delete(answer='')[1]['removePlugin']['claude-code'])
        shutil.rmtree(self.home)
        self.assertNotIn('[y/N]', err)
        self.assertEqual(self.run_cli('register', '--repository', self.repo, '--yes')[0], 0)  # it can be used again

    def test_without_a_yes_nothing_goes(self):
        self.fill()
        before = tree(self.user)
        for argv, answer, expected in (((), '', (1, 'cancelled')), ((), 'n\n', (1, 'cancelled')),
                                       (('--dry-run',), 'y\n', (0, 'preview'))):
            code, output, _ = self.delete(*argv, answer=answer)
            self.assertEqual((code, output['status']), expected)
            self.assertEqual(tree(self.user), before)

    def test_links_and_foreign_files_refuse_the_whole_deletion(self):
        self.fill()
        target = self.user / 'mine'
        target.mkdir()
        (target / 'keep').write_text('x')
        results = next((self.home / 'results').iterdir())
        cases = [(self.home / 'my notes.txt', False), (self.home / 'results' / 'notes', False), (results / 'notes.txt', False),
                 (self.shared / 'telemetry' / 'extra', False), (self.shared / 'unknown', False), (self.viewer / 'other', False),
                 (self.home / 'registry.json.damaged', True), (results / 'link', True), (results / 'run-1' / 'link', True),
                 (self.shared / 'system-one-promotion.json', False), (self.home / 'notify' / 'link', True)]
        for path, link in cases:
            with self.subTest(path.relative_to(self.user)):
                path.symlink_to(target) if link else path.write_text('x')
                before = tree(self.user)
                if path.name == 'system-one-promotion.json':  # a home name in the shared directory is another home's
                    self.assertEqual(self.delete('--dry-run')[1]['status'], 'preview')
                else:
                    code, output, err = self.delete('--yes')
                    reason = 'is a symbolic link' if link else 'is not something that Agent Braid writes'
                    self.assertEqual((code, output['status'], output['blockers']),
                                     (2, 'blocked', [{'path': str(path), 'reason': reason}]))
                    self.assertIn('Nothing was deleted', err)
                    self.assertIn(f'{path}: {reason}', err)
                self.assertEqual(tree(self.user), before)
                path.unlink()
        self.assertEqual((target / 'keep').read_text(), 'x')

    def test_what_blocks_the_deletion_is_shown_with_the_whole_list(self):
        self.fill()
        self.laboratory()
        clean = self.delete('--dry-run')[1]
        self.assertEqual((clean['status'], clean['blockers']), ('preview', []))
        foreign = [self.home / f'note {index}.txt' for index in range(7)] + [self.shared / 'telemetry' / 'a\x1b[2Jb']
        for path in foreign:
            path.write_text('x')
        closed = self.home / 'results' / ('0' * 32)
        closed.mkdir()
        closed.chmod(0)
        self.addCleanup(closed.chmod, 0o700)
        before = tree(self.shared)
        for argv, expected in ((('--dry-run',), 0), ((), 2), (('--yes',), 2)):
            with self.subTest(argv):
                code, output, err = self.delete(*argv, answer='y\n')
                self.assertEqual((code, output['status']), (expected, 'blocked'))
                self.assertEqual({entry['path'] for entry in output['blockers']}, {str(path) for path in (*foreign, closed)})
                self.assertEqual((output['areas'], output['kept']), (clean['areas'], clean['kept']))
                for shown in (*foreign[:7], closed, *(path for area in clean['areas'] for path in area['paths']),
                              *(entry['path'] for entry in clean['kept'])):
                    self.assertIn(str(shown), err)
                self.assertNotIn('\x1b', err)
                self.assertNotIn('[y/N]', err)  # a question whose yes would be refused
                self.assertEqual(tree(self.shared), before)
                self.assertTrue((self.home / 'registry.json').is_file())
        planned = plugin_data.plan(self.home)
        with self.assertRaisesRegex(registry.RegistryError, 'paths that block the deletion'):
            plugin_data.delete(planned)

    def test_a_file_of_another_owner_blocks_the_deletion(self):
        self.fill()
        results = next((self.home / 'results').iterdir())
        (self.home / '.DS_Store').write_text('x')
        lstat = Path.lstat
        for path in (self.home / 'registry.json', results, results / 'run-1' / 'repository' / 'any name', self.viewer,
                     self.home / '.DS_Store'):
            def other(item, path=path):
                info = lstat(item)
                if item != path:
                    return info
                fields = list(info)
                fields[4] = info.st_uid + 1
                return os.stat_result(fields)

            with self.subTest(path.relative_to(self.user)):
                before = tree(self.user)
                with mock.patch.object(Path, 'lstat', other):
                    code, output, _ = self.delete('--yes')
                self.assertEqual((code, output['status'], output['blockers']),
                                 (2, 'blocked', [{'path': str(path), 'reason': 'belongs to another user'}]))
                self.assertEqual(tree(self.user), before)

    def test_a_finder_file_goes_or_stays_with_its_directory(self):
        self.fill()
        results = next((self.home / 'results').iterdir())
        places = [self.home, self.home / 'results', results, results / 'run-1', self.home / 'notify', self.shared,
                  self.shared / 'telemetry', self.viewer]
        for place in places:
            (place / '.DS_Store').write_text('x')
        (self.home / 'notify' / 'mode').write_text('off')
        code, output, err = self.delete('--dry-run')
        self.assertEqual((code, output['status'], output['blockers']), (0, 'preview', []))
        kept = {str(self.home / '.DS_Store'), str(self.home / 'notify' / '.DS_Store')}
        for place in places:
            self.assertIn(str(results if place.name == 'run-1' else place / '.DS_Store'), err)
        self.assertLess(kept, {entry['path'] for entry in output['kept']})
        code, output, err = self.delete('--yes')
        self.assertEqual((code, output['status'], output['remaining']), (0, 'deleted', []), err)
        self.assertEqual(sorted(tree(self.home)), ['.DS_Store', 'notify', 'notify/.DS_Store', 'notify/mode'])
        self.assertFalse(self.viewer.exists())
        if self.shared != self.home:  # they are one directory on Linux, and it keeps the companion's settings
            self.assertFalse(self.shared.exists())
        self.assertEqual(self.delete('--yes')[1]['status'], 'nothing-to-delete')
        for path, make in ((self.home / '.DS_Store', lambda path: path.symlink_to(self.repo)),
                           (self.home / 'notify' / '.DS_Store', Path.mkdir)):  # only a regular file is Finder's
            path.unlink()
            make(path)
            self.assertIn(str(path), {entry['path'] for entry in self.delete('--dry-run')[1]['blockers']})

    def test_a_home_behind_a_link_or_a_wrong_home_is_refused(self):
        self.fill()
        link = self.user / 'link'
        link.symlink_to(self.home)
        parent = self.user / 'parent'
        parent.symlink_to(self.home.parent)
        for home in (link, parent / self.home.name):
            code, output, err = self.delete('--yes', '--home', home)
            self.assertEqual((code, output['status']), (2, 'blocked'))
            self.assertIn(f'{home}: is reached through a symbolic link', err)
        code, output, err = self.delete('--yes', '--home', self.repo)
        self.assertEqual((code, output['status']), (2, 'blocked'))
        self.assertIn(str(self.repo / '.git'), err)
        self.assertTrue((self.home / 'registry.json').is_file())

    def test_laboratory_stores_stay_unless_named(self):
        self.fill()
        self.laboratory()
        code, output, err = self.delete('--yes')
        self.assertEqual((code, output['status']), (0, 'deleted'), err)
        self.assertEqual({Path(entry['path']).name for entry in output['kept']},
                         {'system-one', 'system-one-replay', 'otel-spans', 'lightning'})
        self.assertIn('--include system-one', err)
        self.assertTrue((self.shared / 'system-one' / 'episodes-2026-12-24.jsonl').is_file())
        self.assertFalse((self.home / 'registry.json').exists())
        self.assertEqual(self.delete('--yes')[1]['status'], 'nothing-to-delete')
        code, output, err = self.delete('--yes', '--include', 'system-one', '--include', 'otel-spans', '--include', 'lightning')
        self.assertEqual((code, output['status'], output['kept']), (0, 'deleted', []), err)
        self.assertFalse(self.shared.exists() or self.home.exists())

    def test_companion_settings_grants_and_other_homes_are_reported_and_stay(self):
        self.fill()
        for name in ('mode', 'inbox'):
            (self.home / 'notify' / name).write_text('off')
        grants = self.user / 'grants'
        grants.mkdir()
        preview = registry.plan_setup(None, [self.repo], runtime=True, grant_store=grants)
        registry.apply(None, preview, preview['previewDigest'])
        lease = self.user / '.local/state/agent-braid'
        lease.mkdir(parents=True)
        captures = self.user / '.agent-braid'
        captures.mkdir()
        other = self.user / 'other home'
        self.assertEqual(self.run_cli('register', '--repository', self.repo, '--yes', '--home', other)[0], 0)
        code, output, err = self.delete('--dry-run', '--home', other)
        self.assertIn(str(self.home), {entry['path'] for entry in output['kept']}, err)
        code, output, err = self.delete('--yes')
        self.assertEqual((code, output['status']), (0, 'deleted'), err)
        kept = {entry['path'] for entry in output['kept']}
        self.assertEqual(kept, {str(self.home / 'notify' / 'mode'), str(self.home / 'notify' / 'inbox'), str(grants), str(lease),
                                str(captures)})
        self.assertEqual(sorted(tree(self.home)), ['notify', 'notify/inbox', 'notify/mode'])
        self.assertTrue(grants.is_dir() and lease.is_dir() and captures.is_dir() and (other / 'registry.json').is_file())
        self.assertEqual(self.delete('--yes')[1]['status'], 'nothing-to-delete')

    def test_a_custom_home_inside_the_linux_layout_does_not_reach_the_default_one(self):
        with mock.patch('sys.platform', 'linux'):
            self.home = registry.home_path()
            self.assertEqual(self.home, self.shared)
            self.fill()
            custom = self.user / 'custom'
            self.assertEqual(self.run_cli('register', '--repository', self.repo, '--yes', '--home', custom)[0], 0)
            code, output, err = self.delete('--yes', '--home', custom)
            self.assertEqual((code, output['status']), (0, 'deleted'), err)
            self.assertIn(str(self.shared), {entry['path'] for entry in output['kept']})
            self.assertFalse(custom.exists())
            self.assertTrue((self.shared / 'registry.json').is_file())
            self.assertFalse((self.shared / 'telemetry').exists())
            self.assertEqual(self.delete('--yes')[1]['status'], 'deleted')
            self.assertFalse(self.shared.exists())

    def test_a_store_in_use_or_changed_after_the_listing_is_left_whole(self):
        self.fill()
        before = tree(self.user)
        with open(self.shared / 'telemetry' / 'store.lock', 'rb+') as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            code, _, err = self.delete('--yes')
        self.assertEqual(code, 2)
        self.assertIn('writing its data now', err)
        planned = plugin_data.plan(self.home)
        results = next((self.home / 'results').iterdir())
        write_report_copy(results, results, b'{}')
        with self.assertRaisesRegex(registry.RegistryError, 'changed after it was shown'):
            plugin_data.delete(planned)
        self.assertLess(set(before), set(tree(self.user)))
        self.assertTrue((self.home / 'registry.json').is_file())

    def test_a_partial_failure_is_reported_and_the_registry_is_already_gone(self):
        self.fill()
        unlink = Path.unlink
        order = []

        def refuse(path, missing_ok=False):
            order.append(path.name)
            if path.name == 'metrics.sqlite3':
                raise PermissionError(13, 'denied')
            unlink(path, missing_ok=missing_ok)

        with mock.patch.object(Path, 'unlink', refuse):
            code, output, _ = self.delete('--yes')
        self.assertEqual((code, output['status']), (1, 'incomplete'))
        self.assertIn(str(self.shared / 'telemetry' / 'metrics.sqlite3'), output['remaining'])
        self.assertEqual((order[0], set(order[-2:])), ('registry.json', {'registry.lock', 'store.lock'}))
        self.assertFalse((self.home / 'registry.json').exists())
        self.assertEqual(self.delete('--yes')[1]['status'], 'deleted')

    def test_a_damaged_registry_does_not_stop_the_deletion(self):
        self.fill()
        (self.home / 'registry.json').write_text(json.dumps({'schema': 'other'}))
        self.assertEqual(self.delete('--yes')[1]['status'], 'deleted')


if __name__ == '__main__':
    unittest.main()
