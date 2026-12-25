# SPDX-License-Identifier: AGPL-3.0-only
"""The settings and the record of the notices companion, `plugin notices` and their deletion (SPEC-094 T005)."""
import hashlib
import json
import os
from pathlib import Path
import stat
import subprocess
import sys
import time
import unittest
from unittest import mock

from agent_braid import plugin_notices as notices, plugin_registry as registry
from tests import test_plugin_hook_check as hook_check
from tests.test_plugin_register import Base, tree

DAY = 24 * 3600


class Notices(Base):
    def setUp(self):
        super().setUp()
        self.temporary = self.base / 'tmp'
        self.temporary.mkdir()
        os.environ['TMPDIR'] = str(self.temporary)  # Base restores the environment
        self.home.mkdir(parents=True, mode=0o700)
        self.directory = self.home / 'notify'

    def command(self, *argv):
        code, output, err = self.run_cli('notices', *argv)
        self.assertEqual((code, err), (0, ''))
        self.assertEqual((output['state'], output['executionAuthorization']), ('advisory', False))
        return output

    def names(self):
        return sorted(path.name for path in self.directory.iterdir())

    def append(self, code=notices.CONFLICT, handler='H1', mode='warn', **options):
        notices.append(self.home, handler, mode, code, **options)

    def text(self, name=notices.LOG):
        return (self.directory / name).read_text()

    def age(self, name, days):
        os.utime(self.directory / name, (time.time() - days * DAY,) * 2)


class SettingsTests(Notices):
    def test_the_mode_its_source_and_the_switches(self):
        output = self.command('--status')
        self.assertEqual([output[key] for key in ('mode', 'modeSource', 'inbox', 'inboxText')], ['warn', 'default', 'on', 'off'])
        self.assertFalse(self.directory.exists())  # asking writes nothing
        for mode in ('off', 'audit', 'warn'):
            output = self.command('--mode', mode)
            self.assertEqual((output['mode'], output['modeSource']), (mode, 'user'))
            self.assertEqual(self.text('mode'), mode + '\n')
        output = self.command('--inbox', 'off', '--inbox-text', 'on')
        self.assertEqual([output[key] for key in ('mode', 'inbox', 'inboxText')], ['warn', 'off', 'on'])
        self.assertEqual(self.names(), ['inbox', 'inbox-text', 'mode'])
        self.assertEqual({stat.S_IMODE(path.stat().st_mode) for path in self.directory.iterdir()}, {0o600})
        self.assertEqual(stat.S_IMODE(self.directory.stat().st_mode), 0o700)
        self.append()
        output = self.command('--reset')
        self.assertEqual([output[key] for key in ('mode', 'modeSource', 'inbox', 'inboxText')], ['warn', 'default', 'on', 'off'])
        self.assertEqual(self.names(), [notices.LOG, notices.STARTED])
        self.assertEqual(self.command('--reset')['modeSource'], 'default')

    def test_the_command_creates_a_missing_home_and_refuses_a_mixed_reset(self):
        home = self.user / 'new' / 'home'
        self.assertEqual(self.command('--home', home, '--mode', 'off')['mode'], 'off')
        self.assertEqual(stat.S_IMODE(home.stat().st_mode), 0o700)
        code, output, err = self.run_cli('notices', '--home', home, '--reset', '--mode', 'warn')
        self.assertEqual((code, output), (2, None))
        self.assertIn('use it alone', err)
        self.assertEqual(self.command('--home', home)['mode'], 'off')

    def test_other_content_or_an_unreadable_file_is_off(self):
        self.directory.mkdir(mode=0o700)
        path = self.directory / 'mode'
        for content in ('', 'on', 'Warn', 'warn\n\n', ' warn', 'warn' * 100):
            path.write_text(content)
            output = self.command()
            self.assertEqual((output['mode'], output['modeSource'], 'problems' in output), ('off', 'user', False), content)
        path.chmod(0o000)
        self.assert_unreadable()
        self.assertEqual(self.command('--mode', 'audit')['mode'], 'audit')  # one order repairs it
        path.unlink()
        path.mkdir()
        self.assert_unreadable()
        path.rmdir()
        os.mkfifo(path)
        self.assert_unreadable()
        path.unlink()
        self.directory.rmdir()
        self.directory.write_text('a file')
        self.assert_unreadable()
        self.directory.unlink()
        target = self.user / 'target'  # private, and it says warn; it is still a link
        target.mkdir(mode=0o700)
        (target / 'mode').write_text('warn\n')
        self.directory.symlink_to(target)
        self.assertEqual(notices.setting(self.home, notices.MODE), ('off', 'user', False))
        self.assert_unreadable()

    def test_a_place_that_is_not_private_decides_nothing_and_gets_nothing(self):
        """Whoever can write there could choose the mode, or where the files go."""
        self.directory.mkdir(mode=0o700)
        (self.directory / 'mode').write_text('warn\n')
        for path in (self.home, self.directory):
            for mode in (0o755, 0o777, 0o710):
                with self.subTest(path=path.name, mode=oct(mode)):
                    path.chmod(mode)
                    self.assertEqual(notices.setting(self.home, notices.MODE), ('off', 'user', False))
                    self.assert_unreadable()
                    for write in (self.append, lambda: notices.store(self.home, 'mode', 'audit')):
                        with self.assertRaises((OSError, registry.RegistryError)):
                            write()
                    self.assertEqual(self.run_cli('notices', '--reset')[0], 2)
                    self.assertEqual((self.names(), self.text('mode')), (['mode'], 'warn\n'))
                    path.chmod(0o700)
        with mock.patch.object(os, 'getuid', return_value=os.getuid() + 1):
            self.assertEqual(notices.setting(self.home, notices.MODE), ('off', 'user', False))
        (self.directory / 'mode').unlink()
        self.directory.rmdir()
        for mode in (0o755, 0o777):
            self.home.chmod(mode)
            self.assertEqual(notices.setting(self.home, notices.MODE), ('off', 'user', False))
            with self.assertRaises(OSError):
                self.append()
            self.assertEqual(list(self.home.iterdir()), [])

    def assert_unreadable(self):
        output = self.command('--status')
        self.assertEqual((output['mode'], output['modeSource']), ('off', 'user'))
        self.assertIn(f"{self.directory / 'mode'} could not be read", output['problems'][0])


class RecordTests(Notices):
    def test_a_line_that_is_cut_is_a_failure(self):
        write = os.write
        with mock.patch.object(os, 'write', lambda descriptor, data: write(descriptor, data[:60])), self.assertRaises(OSError):
            self.append()

    def test_the_line_has_ten_closed_fields(self):
        self.append()
        self.append(notices.CONFLICT_AND_SHARED, 'H2', 'audit')
        self.append(notices.CONFLICT, 'H2', notified=True)
        self.append(notices.SHARED, 'H2')
        for code in notices.ERRORS:
            self.append(f'guard-error:{code}', 'H6')
        lines = self.text().splitlines()
        for line in lines:
            self.assertRegex(line, f'^(?:{notices.RECORD.pattern})$')
            self.assertLess(len(line), 512)
            fields = line.split(' ')
            self.assertEqual((len(fields), fields[1], fields[4]), (10, 'false', 'unobserved'))
            self.assertIsNone(notices.RECORD.fullmatch(' '.join(fields[:1] + fields[2:])))
            self.assertIsNone(notices.RECORD.fullmatch(line.replace(' false ', ' true ')))
        self.assertEqual([line.split(' ', 5)[5] for line in lines[:5]], [
            'H1 warn no-opinion would-warn textual-conflict',
            'H2 audit no-opinion would-warn textual-conflict-and-shared-files',
            'H2 warn additionalContext would-warn textual-conflict',
            'H2 warn no-opinion none shared-files-clean-merge',
            'H6 warn no-opinion none guard-error:malformed-input'])
        self.assertEqual(len({line.split(' ')[2] for line in lines}), len(lines))
        for bad in ({'code': 'git merge side'}, {'code': 'guard-error:other'}, {'handler': 'H7'}, {'mode': 'off'}):
            with self.assertRaises(ValueError):
                self.append(**bad)
        self.assertEqual(self.text().splitlines(), lines)

    def test_the_files_are_private_and_the_markers_empty(self):
        self.append()
        self.assertEqual(self.names(), [notices.LOG, notices.STARTED])
        self.assertEqual({stat.S_IMODE(path.stat().st_mode) for path in self.directory.iterdir()}, {0o600})
        self.assertEqual(self.text(notices.STARTED), '')
        for mode in (0o750, 0o705):
            self.directory.chmod(mode)
            with self.assertRaises(PermissionError):
                self.append()
        self.directory.chmod(0o700)
        self.assertEqual(len(self.text().splitlines()), 1)

    def test_a_link_in_place_of_a_file_or_the_directory_is_not_followed(self):
        target = self.user / 'mine'
        target.write_text('mine\n')
        self.directory.mkdir(mode=0o700)
        (self.directory / notices.LOG).symlink_to(target)
        with self.assertRaises(OSError):
            self.append()
        for name in (notices.LOG, notices.STARTED):
            (self.directory / name).unlink()
        (self.directory / notices.STARTED).symlink_to(target)
        self.append()
        self.assertEqual(target.read_text(), 'mine\n')
        other = self.user / 'other'
        self.directory.rename(other)
        self.directory.symlink_to(other)
        with self.assertRaises(PermissionError):
            self.append()

    def test_a_full_record_is_rotated_and_keeps_the_new_line(self):
        self.append()
        line = self.text()
        (self.directory / notices.LOG).write_text(line * (notices.MAX_LOG_BYTES // len(line) + 1))
        self.assertNotIn('lastRotationBySize', self.command())
        self.append('guard-error:timeout', 'H2')
        self.assertEqual(self.text().count('\n'), 1)
        self.assertIn('guard-error:timeout', self.text())
        self.assertEqual(self.names(), [notices.LOG, notices.OLD_LOG, notices.SIZE_ROTATED, notices.STARTED])
        self.assertEqual(self.text(notices.SIZE_ROTATED), '')
        shown = self.command()['lastRotationBySize']
        self.assertRegex(shown, r'^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$')
        self.append()
        self.assertEqual(self.text().count('\n'), 2)  # not again
        limit = notices.MAX_LOG_BYTES + len(line) + 20
        with mock.patch.object(notices, 'MAX_LOG_BYTES', 1000):
            for _ in range(60):
                self.append()
                self.assertLess((self.directory / notices.LOG).stat().st_size, 1000 + len(line) + 20)
        self.assertLess((self.directory / notices.OLD_LOG).stat().st_size, limit)

    def test_a_week_old_record_is_rotated_and_no_line_is_older_than_two_weeks(self):
        self.append('guard-error:timeout')
        self.age(notices.STARTED, 6.9)
        self.append()
        self.assertEqual(self.names(), [notices.LOG, notices.STARTED])
        self.age(notices.STARTED, 7.1)
        self.append()
        self.assertEqual((self.text().count('\n'), self.text(notices.OLD_LOG).count('\n')), (1, 2))
        self.assertNotIn('lastRotationBySize', self.command())
        self.assertLess(time.time() - (self.directory / notices.STARTED).stat().st_mtime, 60)
        self.age(notices.OLD_LOG, 6.9)
        self.append()
        self.assertIn(notices.OLD_LOG, self.names())
        self.age(notices.OLD_LOG, 7.1)
        self.append()
        self.assertNotIn(notices.OLD_LOG, self.names())
        # After a long silence the rotated file is itself too old.
        self.age(notices.STARTED, 30)
        self.age(notices.LOG, 30)
        self.append()
        self.assertEqual((self.names(), self.text().count('\n')), ([notices.LOG, notices.STARTED], 1))

    def test_a_record_that_the_wrapper_started_gets_its_marker(self):
        self.append()
        (self.directory / notices.STARTED).unlink()
        self.append()
        self.assertEqual((self.names(), self.text().count('\n')), ([notices.LOG, notices.STARTED], 2))
        (self.directory / notices.STARTED).unlink()
        self.age(notices.LOG, 8)
        self.append()
        self.assertEqual((self.names(), self.text().count('\n')), ([notices.LOG, notices.STARTED], 1))

    def test_parallel_appends_leave_whole_lines(self):
        program = ('import sys; from pathlib import Path; from agent_braid import plugin_notices as n; sys.stdin.read(1);'
                   ' n.append(Path(sys.argv[1]), "H1", "warn", n.CONFLICT)')
        root = Path(notices.__file__).resolve().parents[1]
        processes = [subprocess.Popen([sys.executable, '-c', program, str(self.home)], stdin=subprocess.PIPE, cwd=root)
                     for _ in range(8)]
        time.sleep(1)
        for process in processes:
            process.stdin.close()
        self.assertEqual([process.wait(20) for process in processes], [0] * 8)
        lines = self.text().splitlines()
        self.assertEqual(len(lines), 8)
        self.assertTrue(all(notices.RECORD.fullmatch(line) for line in lines))


class StatusTests(Notices):
    def test_the_counts_the_labels_and_the_fixed_line(self):
        fixed = ('Pairs that changed the same files and merged cleanly were seen in {} check(s). '
                 'A clean merge does not show that the work is independent.')
        self.assertEqual((self.command()['counts'], self.command()['sharedFiles']), ([], fixed.format(0)))
        for _ in range(3):
            self.append()
        (self.directory / notices.LOG).rename(self.directory / notices.OLD_LOG)
        self.append()
        self.append(notices.CONFLICT_AND_SHARED)
        self.append(notices.SHARED)
        self.append(notices.SHARED, 'H2', 'audit')
        self.append(handler='H2', notified=True)
        self.append('guard-error:timeout', 'H2')
        output = self.command()
        self.assertEqual(output['sharedFiles'], fixed.format(3))
        counts = {(row['handler'], row['mode'], row['decision'], row['wouldDecision'], row['code']): row
                  for row in output['counts']}
        self.assertEqual({key: row['count'] for key, row in counts.items()}, {
            ('H1', 'warn', 'no-opinion', 'would-warn', notices.CONFLICT): 4,
            ('H1', 'warn', 'no-opinion', 'would-warn', notices.CONFLICT_AND_SHARED): 1,
            ('H1', 'warn', 'no-opinion', 'none', notices.SHARED): 1,
            ('H2', 'audit', 'no-opinion', 'none', notices.SHARED): 1,
            ('H2', 'warn', 'additionalContext', 'would-warn', notices.CONFLICT): 1,
            ('H2', 'warn', 'no-opinion', 'none', 'guard-error:timeout'): 1})
        for key, row in counts.items():
            if key[0] == 'H1' and key[3] == 'would-warn':
                self.assertTrue(row['meaning'].startswith('end-of-turn checks at which a conflict existed'))
        self.assertEqual(output['failures'], 1)
        self.assertNotIn('unrecognizedLines', output)
        with open(self.directory / notices.LOG, 'a') as stream:
            stream.write('something else\n')
        self.assertEqual(self.command()['unrecognizedLines'], 1)

    def test_a_main_plugin_that_was_not_found_says_where_its_causes_are(self):
        self.append('guard-error:runtime-not-found')
        self.append('guard-error:timeout')
        self.assertEqual({row['code']: row['meaning'] for row in self.command()['counts']}, {
            'guard-error:runtime-not-found': "the main plugin was not found; see 'If it stays silent' in the companion README",
            'guard-error:timeout': 'failures; nothing was sent'})
        self.assertEqual(notices._meaning('H3', 'guard-error:timeout'), 'failures; the inbox may have missed an event')
        readme = Path(notices.__file__).parents[1] / 'integrations/agent-braid-notify/README.md'
        self.assertIn('\n### If it stays silent\n', readme.read_text())

    def test_a_record_that_cannot_be_read_does_not_hide_the_mode(self):
        self.append()
        self.command('--mode', 'audit')
        (self.directory / notices.LOG).chmod(0o000)
        output = self.command()
        self.assertEqual((output['mode'], output['counts']), ('audit', []))
        self.assertIn('The record could not be read', output['problems'][0])


class DeletionTests(Notices):
    def leftover(self, name, age, parent=None):
        path = (parent or self.temporary) / f'{notices.TEMPORARY_PREFIX}{name}'
        (path / 'scratch.git').mkdir(parents=True)
        path.chmod(0o700)
        (path / 'scratch.git' / 'object').write_text('content')
        (path / 'scratch.git' / 'object').chmod(0o400)
        os.utime(path, (time.time() - age,) * 2)
        return path

    def test_the_record_and_old_directories_go_and_the_settings_stay(self):
        self.command('--mode', 'off', '--inbox', 'off', '--inbox-text', 'off')
        self.append()
        for name in (notices.OLD_LOG, notices.SIZE_ROTATED):
            (self.directory / name).touch()
        old, young = self.leftover('old', 700), self.leftover('young', 100)
        code, output, err = self.run_cli('delete-data', '--dry-run')
        self.assertEqual(code, 0, err)
        self.assertEqual({area['name']: area['files'] for area in output['areas']}, {'notices': 4, 'notices-temporary': 1})
        self.assertIn(str(old), err)
        self.assertTrue(old.exists())
        code, output, err = self.run_cli('delete-data', '--yes')
        self.assertEqual((code, output['status']), (0, 'deleted'), err)
        self.assertEqual(self.names(), ['inbox', 'inbox-text', 'mode'])
        self.assertEqual((old.exists(), young.exists()), (False, True))
        self.assertIn(str(young), {entry['path'] for entry in output['kept']})
        self.assertEqual(self.command()['mode'], 'off')  # deleting data does not turn the companion on
        self.command('--reset')
        self.assertEqual(self.names(), [])

    def test_a_directory_that_can_be_in_a_registered_repository_stays(self):
        """The rule of the sweep: the list says why it stays, and the rest goes."""
        for damage in (False, True):
            with self.subTest(damage=damage):
                os.environ['TMPDIR'] = str(self.temporary)
                self.assertEqual(self.run_cli('register', '--repository', self.repo, '--yes')[0], 0)
                place = self.temporary if damage else self.repo
                os.environ['TMPDIR'] = str(place)
                old = self.leftover('old', 700, place)
                if damage:
                    (self.home / 'registry.json').write_text('{')
                before = tree(old)
                code, output, err = self.run_cli('delete-data', '--yes')
                self.assertEqual((code, output['status'], output['remaining']), (0, 'deleted', []), err)
                self.assertNotIn('notices-temporary', {area['name'] for area in output['areas']})
                [reason] = [entry['reason'] for entry in output['kept'] if entry['path'] == str(old)]
                self.assertIn('registry cannot be read' if damage else 'registered repository', reason)
                self.assertIn(reason, err)
                self.assertEqual(tree(old), before)
                self.assertFalse((self.home / 'registry.json').exists())

    def test_only_a_private_directory_of_the_user_counts_as_left_over(self):
        old = self.leftover('old', 700)
        wide = self.leftover('wide', 700)
        wide.chmod(0o750)
        self.user.chmod(0o700)  # what the link points at is private, the link still does not count
        (self.temporary / f'{notices.TEMPORARY_PREFIX}link').symlink_to(self.user)
        (self.temporary / f'{notices.TEMPORARY_PREFIX}file').touch(0o700)
        self.assertEqual(notices.leftovers(), [(old, True)])
        with mock.patch('os.getuid', return_value=os.getuid() + 1):
            self.assertEqual(notices.leftovers(), [])
            notices.sweep(())
        self.assertTrue(old.exists())
        notices.sweep(())
        self.assertEqual((old.exists(), wide.exists(), self.user.exists()), (False, True, True))


class HookPathTests(hook_check.Base):
    """The record as `hook-check` uses it, under the trace of its own tests."""

    def opened(self):
        return {(Path(row[1]).name, row[2]) for row in self.trace('open')
                if str(row[1]).startswith(str(self.home / 'notify') + '/')}

    def test_the_hook_path_appends_and_never_reads_the_record(self):
        notices.store(self.home, 'mode', 'audit')
        directory = self.home / 'notify'
        for prepare in (lambda: None, lambda: (directory / notices.LOG).write_text('x' * (notices.MAX_LOG_BYTES + 1)),
                        lambda: os.utime(directory / notices.STARTED, (time.time() - 8 * DAY,) * 2)):
            prepare()
            for handler in ('H1', 'H2'):
                self.assertEqual(self.hook(handler), '{}')
                for name, flags in self.opened():
                    if name.startswith(notices.LOG) and name in (notices.LOG, notices.OLD_LOG):
                        self.assertEqual((name, flags & os.O_ACCMODE, flags & os.O_APPEND),
                                         (notices.LOG, os.O_WRONLY, os.O_APPEND))
                    elif name != 'mode':  # a marker is only ever created
                        self.assertIn(name, (notices.STARTED, notices.SIZE_ROTATED))
                        self.assertTrue(flags & os.O_EXCL and flags & os.O_ACCMODE == os.O_WRONLY)
        self.assertIn(notices.SIZE_ROTATED, tree_names(directory))

    def test_two_runs_for_one_conflict_write_two_lines(self):
        for _ in range(2):
            self.assertEqual(self.hook('H1'), '{}')
        self.assertEqual(self.lines(), ['H1 warn no-opinion would-warn textual-conflict'] * 2)

    def test_nothing_of_the_session_or_the_repository_is_on_disk(self):
        session = 'zq-session'
        repo = self.repository('zq-path')
        (repo / 'zq-file').write_text('zq-content')
        git = hook_check.git
        git('-C', repo, 'add', 'zq-file')
        git('-C', repo, 'commit', '-q', '-m', 'zq-message')
        git('-C', repo, 'branch', '-m', 'side', 'zq-branch')
        self.register(repo)
        value = self.input('H1', repo, session_id=session)
        self.assertEqual(self.hook('H1', value=value), '{}')
        value = self.input('H2', repo, session_id=session, tool_input={'command': 'git merge zq-branch'})
        self.assertIn('additionalContext', self.hook('H2', value=value))
        self.assertEqual(self.hook('H2', 'broken', value), '{}')
        kept = ''.join(path.name + path.read_text() for path in (self.home / 'notify').iterdir())
        commits = subprocess.run(['git', '-C', repo, 'rev-list', '--all'], capture_output=True, text=True).stdout.split()
        salts = [b'', *(line.split(' ')[2].encode() for line in kept.splitlines() if line.count(' ') == 9)]
        digests = [getattr(hashlib, name)(data).hexdigest()[:8] for name in ('sha256', 'sha1', 'md5', 'blake2b')
                   for salt in salts for data in (salt + session.encode(), session.encode() + salt)]
        for secret in ('zq-', *(commit[:7] for commit in commits), *digests):
            self.assertNotIn(secret, kept)
        self.assertEqual(len(self.lines()), 3)


def tree_names(directory):
    return {path.name for path in directory.iterdir()}


if __name__ == '__main__':
    unittest.main()
