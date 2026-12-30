# SPDX-License-Identifier: AGPL-3.0-only
"""`private_place`: what another user of the computer can change on the way to a place, and what he cannot.

No second user takes part: the tests set modes and access lists, and replace the answer about the members of a group. The
directories are below `/tmp`, which every user can enter; the temporary directory of a user of macOS is closed to others.
"""
import ast
import contextlib
import grp
import io
import json
import os
from pathlib import Path
import pwd
import shutil
import subprocess
import sys
import tempfile
import threading
from types import SimpleNamespace
import unittest
from unittest import mock

from agent_braid import cli, git_integration_prototype, git_place, git_replay, git_runtime, ownership, plugin_cli, plugin_registry, private_place, runtime_policy, tooling_install
from agent_braid.tooling_mcp import ToolingConfig, ToolingError, ToolingService
from tests.test_git_runtime import GitRuntimeTests

MACOS = sys.platform == 'darwin'


class Directories(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix='agent-braid-place-', dir='/tmp')
        self.addCleanup(temporary.cleanup)
        self.base = Path(temporary.name).resolve()
        self.base.chmod(0o755)
        self.above = self.directory(self.base / 'above')
        self.place = self.directory(self.above / 'place')
        self.others(False)

    def directory(self, path, mode=0o755):
        path.mkdir()
        path.chmod(mode)  # whatever the mask is
        return path

    def others(self, answer):
        """Whether the groups have another member."""
        patch = mock.patch.object(private_place, '_shared', lambda gid: answer)
        patch.start()
        self.addCleanup(patch.stop)

    def refused(self, path, how, target=None):
        with self.assertRaises(private_place.Open) as caught:
            private_place.way(target or self.place)
        self.assertEqual((caught.exception.path, caught.exception.how), (path, how))

    def of_another_user(self, path):
        class Seen:
            """The answer of `lstat` for this path, with another owner."""
            def __init__(self, info):
                self.info = info

            def __getattr__(self, name):
                return os.getuid() + 1 if name == 'st_uid' else getattr(self.info, name)
        real = os.lstat
        return mock.patch.object(os, 'lstat', lambda entry, **options:
                                 Seen(real(entry)) if Path(entry) == path else real(entry, **options))

    def allow(self, path, entry):
        subprocess.run(['chmod', '+a', entry, str(path)], check=True)
        self.addCleanup(subprocess.run, ['chmod', '-N', str(path)], check=True)


class WayTests(Directories):
    def test_what_everybody_can_write_is_refused_and_the_first_one_is_named(self):
        self.assertTrue(private_place.way(self.place))
        self.place.chmod(0o777)
        self.refused(self.place, 'mode')
        self.above.chmod(0o777)
        self.refused(self.above, 'mode')

    def test_the_sticky_bit_and_a_closed_directory_above_are_enough(self):
        self.above.chmod(0o1777)
        self.assertTrue(private_place.way(self.place))
        self.refused(self.above, 'mode', self.above)  # what is asked for itself gets new entries there
        self.refused(self.above, 'mode', self.place / '..')
        self.place.chmod(0o777)
        self.above.chmod(0o700)
        self.assertFalse(private_place.way(self.place))
        self.above.chmod(0o711)  # to pass through is enough
        self.refused(self.place, 'mode')

    def test_a_group_counts_when_somebody_else_is_in_it(self):
        self.above.chmod(0o775)
        self.assertTrue(private_place.way(self.place))
        self.above.chmod(0o770)
        self.assertFalse(private_place.way(self.place))  # nobody else gets in
        self.others(True)
        self.refused(self.above, 'mode')

    def test_an_owner_who_is_another_user_is_refused_wherever_the_place_can_be_reached(self):
        with self.of_another_user(self.place):
            self.refused(self.place, 'owner')
            self.above.chmod(0o700)
            self.assertFalse(private_place.way(self.place))

    def test_root_that_a_sandbox_shows_as_nobody_is_trusted(self):
        real, me = os.lstat, os.getuid()

        def lstat(path, **options):
            info = real(path, **options)
            return info if info.st_uid == me else os.stat_result((*info[:4], 65534, *info[5:]))
        with mock.patch.object(os, 'lstat', lstat):
            self.assertTrue(private_place.way(self.place))

    def test_every_directory_that_holds_a_link_on_the_way_counts(self):
        shared = self.directory(self.base / 'shared')
        (shared / 'link').symlink_to('../above')
        (self.base / 'first').symlink_to(shared / 'link')
        target = self.base / 'first' / '.' / 'place'
        self.assertTrue(private_place.way(target))
        shared.chmod(0o777)
        self.refused(shared, 'mode', target)
        self.assertTrue(private_place.way(self.place))
        (self.base / 'loop').symlink_to('loop')
        with self.assertRaises(OSError):
            private_place.way(self.base / 'loop')

    def test_a_link_of_another_user_in_a_directory_with_the_sticky_bit_is_refused(self):
        link = self.base / 'link'
        link.symlink_to(self.place)
        self.base.chmod(0o1777)
        self.assertTrue(private_place.way(link))
        with self.of_another_user(link):
            self.refused(link, 'owner', link)

    def test_a_file_at_the_end_is_looked_at_too(self):
        file = self.place / '.git'
        file.write_text('gitdir: x\n')
        file.chmod(0o666)
        self.refused(file, 'mode', file)
        self.place.chmod(0o700)
        self.assertFalse(private_place.way(file))

    @unittest.skipUnless(MACOS, 'the access lists of macOS')
    def test_an_access_list_that_lets_others_write_or_enter_counts_and_one_that_denies_does_not(self):
        self.allow(self.above, 'everyone deny delete')
        self.allow(self.above, 'root allow add_file')
        self.allow(self.above, f'{pwd.getpwuid(os.getuid()).pw_name} allow add_file')
        self.assertTrue(private_place.way(self.place))
        self.above.chmod(0o700)
        self.place.chmod(0o777)
        self.assertFalse(private_place.way(self.place))
        self.others(True)
        self.allow(self.above, 'everyone allow search')
        self.refused(self.place, 'mode')
        for right in ('add_file', 'add_subdirectory', 'delete_child', 'delete', 'writesecurity', 'chown'):
            with self.subTest(right):
                self.allow(self.above, f'everyone allow {right}')
                self.refused(self.above, 'list')
                subprocess.run(['chmod', '-a', f'everyone allow {right}', str(self.above)], check=True)

    @unittest.skipIf(MACOS or not hasattr(os, 'setxattr'), 'the POSIX access lists of Linux')
    def test_a_posix_access_list_takes_the_excuse_of_a_private_group_away(self):
        self.above.chmod(0o775)
        entries = ((1, 7, -1), (2, 7, os.getuid() + 1), (4, 5, -1), (16, 7, -1), (32, 5, -1))
        import struct
        value = struct.pack('<I', 2) + b''.join(struct.pack('<HHi', *entry) for entry in entries)
        try:
            os.setxattr(self.above, 'system.posix_acl_access', value)
        except OSError as exc:
            self.skipTest(f'this file system keeps no access list: {exc.strerror}')
        self.refused(self.above, 'mode')
        self.above.chmod(0o755)  # the bits of the group are the mask of the list
        self.assertTrue(private_place.way(self.place))

    def test_a_volume_that_ignores_ownership_counts_when_another_person_has_an_account(self):
        with mock.patch.object(private_place, '_without_owners', lambda path: Path(path) == self.above):
            self.refused(self.above, 'volume')

    @unittest.skipUnless(MACOS, 'the volumes of macOS')
    def test_the_flags_of_a_volume_are_read(self):
        self.others(True)
        self.assertFalse(private_place._without_owners(Path('/')))
        # Read-only and on the device of `/`: with the bit of the first flag in place of the other one the answer turns.
        with mock.patch.object(private_place, '_IGNORES_OWNERSHIP', 0x1):  # MNT_RDONLY
            self.assertEqual(private_place._without_owners(Path('/')), bool(os.statvfs('/').f_flag & os.ST_RDONLY))
            self.assertFalse(private_place._without_owners(self.base))

    def test_a_directory_is_private_only_without_a_list_that_lets_others_in(self):
        self.assertEqual(private_place.private(self.place, self.place.stat()), 'mode')
        self.place.chmod(0o700)
        self.assertIsNone(private_place.private(self.place, self.place.stat()))
        plugin_registry._private(self.place, directory=True)
        if MACOS:
            self.others(True)
            self.allow(self.place, 'everyone deny delete')
            self.assertIsNone(private_place.private(self.place, self.place.stat()))
            self.allow(self.place, 'everyone allow list')
            with self.assertRaisesRegex(plugin_registry.RegistryError, 'private to its user') as caught:
                plugin_registry._owned(self.place, directory=True)
            self.assertEqual(caught.exception.repair['command'], f'chmod -N {self.place}')
            subprocess.run(['chmod', '-N', str(self.place)], check=True)
            plugin_registry._owned(self.place, directory=True)

    def test_state_on_a_volume_that_ignores_ownership_is_not_private(self):
        self.place.chmod(0o700)
        with mock.patch.object(private_place, '_without_owners', lambda path: True):
            with self.assertRaises(plugin_registry.RegistryError) as caught:
                plugin_registry._owned(self.place, directory=True)
        self.assertEqual(caught.exception.repair['command'].split()[:3], ['sudo', 'diskutil', 'enableOwnership'])


class GroupTests(unittest.TestCase):
    ME = SimpleNamespace(pw_name='me', pw_uid=os.getuid(), pw_gid=5000)

    def shared(self, *accounts, members=(), name='me', listed=True, lists=lambda name, gid: [gid]):
        rows = [SimpleNamespace(pw_name='root', pw_uid=0, pw_gid=0), *([self.ME] if listed else []), *accounts]
        for cached in (private_place._accounts, private_place._shared, private_place._groups_of):
            cached.cache_clear()
            self.addCleanup(cached.cache_clear)
        with (mock.patch.object(pwd, 'getpwall', lambda: rows), mock.patch.object(pwd, 'getpwuid', lambda uid: self.ME),
              mock.patch.object(grp, 'getgrgid', lambda gid: SimpleNamespace(gr_name=name, gr_mem=list(members))),
              mock.patch.object(os, 'getgrouplist', lists)):
            return private_place._shared(5000)

    def test_a_group_with_this_user_alone_is_not_shared(self):
        other = SimpleNamespace(pw_name='other', pw_uid=os.getuid() + 1, pw_gid=5001)
        self.assertFalse(self.shared(other))
        self.assertFalse(self.shared(other, members=('me', 'root')))
        self.assertTrue(self.shared(other, members=('me', 'other')))
        self.assertTrue(self.shared(members=('who',)))
        self.assertTrue(self.shared(SimpleNamespace(pw_name='other', pw_uid=os.getuid() + 1, pw_gid=5000)))

    def test_an_account_that_its_directory_service_does_not_list_needs_a_group_of_its_name(self):
        self.assertFalse(self.shared(listed=False))
        self.assertTrue(self.shared(listed=False, name='domain users'))

    @unittest.skipUnless(MACOS, 'the groups of macOS')
    def test_a_group_inside_the_group_and_the_setup_account_of_macos(self):
        other = SimpleNamespace(pw_name='other', pw_uid=os.getuid() + 1, pw_gid=5001)
        self.assertTrue(self.shared(other, lists=lambda name, gid: [gid, 5000]))
        setup = SimpleNamespace(pw_name='_mbsetupuser', pw_uid=248, pw_gid=248)
        self.assertFalse(self.shared(setup, members=('root', '_mbsetupuser')))


class CheckoutTests(Directories):
    """The same directories with a checkout in them, by `git_place.place`."""

    def setUp(self):
        super().setUp()
        self.repo = self.above / 'repo'
        self.git('init', '-q', '-b', 'main', self.repo)
        self.git('-C', self.repo, '-c', 'user.name=T', '-c', 'user.email=t@example.invalid', 'commit', '-q', '--allow-empty', '-m', 'a')
        for path in (self.repo, *self.repo.rglob('*')):
            if path.is_dir():
                path.chmod(0o755)

    def git(self, *argv):
        env = {key: value for key, value in os.environ.items() if not key.startswith('GIT_')}
        subprocess.run(['git', *map(str, argv)], check=True, env=dict(env, GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM='1'))

    def not_accepted(self, root, opened, command):
        with self.assertRaisesRegex(git_place.Elsewhere, 'another user of this computer can change') as caught:
            git_place.place(root, configured=True)
        self.assertNotIn(str(self.base), str(caught.exception))
        self.assertEqual(caught.exception.open.path, opened)
        self.assertIn(f'run `{command}`', plugin_registry.place_remedy(caught.exception))

    def test_a_checkout_and_each_part_of_its_git_directory(self):
        data = self.repo / '.git'
        self.assertEqual(git_place.place(self.repo), ('own', data))
        for path in (self.above, self.repo, data):
            with self.subTest(path.name):
                path.chmod(0o777)
                self.not_accepted(self.repo, path, f'chmod go-w {path}')
                path.chmod(0o1777)  # the sticky bit does not keep him from adding a `commondir`
                if path == self.above:
                    git_place.place(self.repo)
                else:
                    self.not_accepted(self.repo, path, f'chmod go-w {path}')
                path.chmod(0o755)
        for name in ('refs', 'refs/heads', 'refs/heads/main', 'objects', 'objects/info', 'logs/refs', 'config', 'HEAD'):
            with self.subTest(name):
                path = data / name
                mode = path.stat().st_mode
                path.chmod(mode | 0o022)
                self.not_accepted(self.repo, path, f'chmod -R go-w {data}')
                self.above.chmod(0o700)
                git_place.place(self.repo)
                self.above.chmod(0o755)
                path.chmod(mode)
        for name in ('refs/heads', 'objects/info', 'logs/refs', 'info'):
            with self.subTest(name, sticky=True):
                path = data / name
                path.mkdir(exist_ok=True)
                path.chmod(0o1777)
                self.not_accepted(self.repo, path, f'chmod -R go-w {data}')
                path.chmod(0o755)
        git_place.place(self.repo)

    def test_the_repository_of_a_worktree_and_the_link_that_leads_to_it(self):
        linked, data = self.above / 'linked', self.repo / '.git'
        self.git('-C', self.repo, 'worktree', 'add', '-q', '--detach', linked)
        for path in (linked, data / 'worktrees', data / 'worktrees' / 'linked'):
            path.chmod(0o755)
        self.assertEqual(git_place.place(linked), ('worktree', data))
        for path, command in ((linked, f'chmod go-w {linked}'), (linked / '.git', f"chmod go-w {linked / '.git'}"),
                              (self.repo, f'chmod go-w {self.repo}'),
                              (data / 'worktrees', f'chmod go-w {data / "worktrees"}'),
                              (data / 'refs', f'chmod -R go-w {data}')):
            with self.subTest(path.name):
                mode = path.stat().st_mode
                path.chmod(mode | 0o022)
                self.not_accepted(linked, path, command)
                path.chmod(mode)
        # The same entries when the repository itself is asked for: `git log worktrees/linked/HEAD` works there.
        for name, inside in (('worktrees', data), ('worktrees/linked', data),
                             ('worktrees/linked/HEAD', data / 'worktrees' / 'linked')):
            for bits in (0o022, 0o1022):
                with self.subTest(name, bits=oct(bits)):
                    path = data / name
                    mode = path.stat().st_mode
                    path.chmod(mode | bits)
                    self.not_accepted(self.repo, path, f'chmod -R go-w {inside}')
                    path.chmod(mode)
        # And the shared directory, which the way to the entry of the worktree only passes.
        data.chmod(0o1777)
        self.not_accepted(linked, data, f'chmod go-w {data}')
        data.chmod(0o755)
        shared = self.directory(self.base / 'shared')
        (shared / 'way').symlink_to(data)
        (linked / '.git').write_text(f'gitdir: {shared}/way/worktrees/linked\n')
        git_place.place(linked)
        shared.chmod(0o777)
        self.not_accepted(linked, shared, f'chmod go-w {shared}')

    def test_a_git_directory_that_is_elsewhere_and_names_the_checkout(self):
        root, data = self.above / 'apart', self.directory(self.base / 'store') / 'data'
        self.git('init', '-q', '-b', 'main', '--separate-git-dir', data, root)
        self.git('-C', root, 'config', 'core.worktree', root)
        for path in (root, data, *data.rglob('*')):
            if path.is_dir():
                path.chmod(0o755)
        self.assertEqual(git_place.place(root, configured=True), ('configured', data))
        for path, command in ((root, f'chmod go-w {root}'), (root / '.git', f"chmod go-w {root / '.git'}"),
                              (data.parent, f'chmod go-w {data.parent}'), (data, f'chmod go-w {data}'),
                              (data / 'refs', f'chmod -R go-w {data}')):
            with self.subTest(path.name):
                mode = path.stat().st_mode
                path.chmod(mode | 0o022)
                self.not_accepted(root, path, command)
                path.chmod(mode)
        git_place.place(root, configured=True)

    def test_a_configuration_that_is_a_link_is_followed(self):
        shared, config = self.directory(self.base / 'shared'), self.repo / '.git' / 'config'
        config.rename(shared / 'config')
        config.symlink_to(shared / 'config')
        git_place.place(self.repo)
        shared.chmod(0o777)
        self.not_accepted(self.repo, shared, f'chmod go-w {shared}')

    def test_a_place_of_somebody_else_is_to_be_left(self):
        with mock.patch.object(private_place, 'way', side_effect=private_place.Open(Path('/'), 'owner')):
            with self.assertRaises(git_place.Elsewhere) as caught:
                git_place.place(self.repo)
        self.assertIn('move the checkout to a directory below your home', plugin_registry.place_remedy(caught.exception))


class OpenedLaterTests(Directories):
    """A checkout that was closed to others when it was registered and is not any more: what each caller still does."""

    def setUp(self):
        super().setUp()
        source = GitRuntimeTests()
        with mock.patch.object(tempfile, 'tempdir', str(self.place)):
            source.setUp()
        self.addCleanup(source.doCleanups)
        source.root.chmod(0o755)
        self.repo, self.request = source.repo, source.request
        self.repo.chmod(0o755)
        self.results, self.grants = self.directory(self.base / 'results', 0o700), self.base / 'grants'
        self.service = ToolingService(ToolingConfig(self.repo, self.results, self.grants, True))

    def call(self, name, **arguments):
        return self.service.invoke(name, arguments, threading.Event())

    def plan(self, name):
        answer = self.call('prepare', request=self.request, runDirectory=str(self.results / name))
        self.assertEqual(answer['status'], 'ok', answer['summary'])
        return answer['result']

    def grant(self, plan, action='execute'):
        return runtime_policy.issue_operator_grant(plan, self.grants, acknowledge=plan['planDigest'], action=action)['grantId']

    def interrupted(self, plan):
        """A run that stopped after its first operation."""
        write = git_runtime._atomic_json

        def stop(root, name, value):
            write(root, name, value)
            if name == 'state.json' and (value['phase'], value['nextIndex']) == ('ready', 1):
                raise OSError('stopped')
        with mock.patch.object(git_runtime, '_atomic_json', stop):
            self.assertNotEqual(self.call('execute', plan=plan, grantId=self.grant(plan))['status'], 'ok')

    def test_nothing_new_starts_and_a_run_that_was_started_can_be_seen_and_finished(self):
        started, fresh = self.plan('started'), self.plan('fresh')
        self.interrupted(started)
        resume, execute = self.grant(started, 'resume'), self.grant(fresh)
        self.assertEqual(len(self.call('status', plan=started)['limits']), 2)
        git = {'gitAnalysisRequestVersion': '0.1.0-alpha', **{key: self.request[key] for key in ('repository', 'baseRevision')},
               'operations': [{key: value for key, value in operation.items() if key != 'declaredWrites'}
                              for operation in self.request['operations']]}
        calls = {'analyze-work': {'kind': 'git', 'request': git}, 'analyze': {'request': self.request},
                 'prepare': {'request': self.request, 'runDirectory': str(self.results / 'another')},
                 'execute': {'plan': fresh, 'grantId': execute}, 'status': {'plan': started}, 'verify': {'plan': started},
                 'recover': {'plan': started, 'grantId': resume, 'action': 'resume'}}
        self.assertEqual(set(calls), set(self.service.tools))  # a new tool needs a line here
        self.repo.chmod(0o777)
        answers = {name: self.call(name, **arguments) for name, arguments in calls.items()}
        for name, answer in answers.items():
            with self.subTest(name):
                if name in ('status', 'verify', 'recover'):
                    self.assertEqual(answer['status'], 'ok', answer['summary'])
                    self.assertIn('another user of this computer can change', answer['limits'][-1])
                else:
                    self.assertEqual(answer['status'], 'refused')
                    self.assertIn('another user of this computer can change', answer['summary'])
                self.assertNotIn(str(self.base), answer['summary'] + answer['limits'][-1])
        self.assertEqual(answers['status']['result']['runtime']['status'], 'verified-prefix')
        self.assertEqual(answers['recover']['result']['runtime']['status'], 'completed')
        self.assertFalse((self.results / 'fresh').exists())
        run = answers['status']['evidenceRefs'][0]['uri'].split('/')[3]
        shown = json.loads(self.service.read_resource(f'agent-braid://runs/{run}/status')[1])['status']
        self.assertIn('another user', shown['limits'][0])
        # The refusal used nothing up: with the place closed again the same grant works.
        self.repo.chmod(0o755)
        self.assertEqual(self.call('execute', **calls['execute'])['status'], 'ok')

    def test_a_tool_that_nobody_named_is_refused(self):
        self.repo.chmod(0o777)
        with self.assertRaisesRegex(ValueError, 'another user'):
            self.service._source_limits('a-later-tool')

    def test_a_request_that_reads_no_checkout_is_answered(self):
        self.repo.chmod(0o777)
        sample = Path(__file__).resolve().parents[1] / 'examples/analysis/file-edits.json'
        self.assertEqual(self.call('analyze-work', kind='aim', request=json.loads(sample.read_text()))['status'], 'ok')

    def command(self, repository, source=None):
        """`analyze-git` for two commits, or for a working tree in the place of the first one."""
        operations = [{key: value for key, value in operation.items() if key != 'declaredWrites'}
                      for operation in self.request['operations']]
        if source:
            operations[0]['source'] = {'kind': 'worktree', 'path': str(source)}
        request, provenance = self.base / 'request.json', self.base / 'provenance.json'
        provenance.unlink(missing_ok=True)
        request.write_text(json.dumps({'gitAnalysisRequestVersion': '0.1.0-alpha', 'repository': str(repository),
                                       'baseRevision': self.request['baseRevision'], 'operations': operations}))
        with contextlib.redirect_stdout(io.StringIO()) as output:
            code = cli.main(['analyze-git', str(request), '--provenance-output', str(provenance)])
        self.assertEqual(code == 0, provenance.exists())
        return code, json.loads(output.getvalue())

    def test_analyze_git_looks_at_every_path_that_the_request_names(self):
        inner = self.directory(self.repo / 'inner')
        for given in (self.repo, inner):
            code, answer = self.command(given)
            self.assertEqual(code, 0, answer)
        shared = self.directory(self.base / 'shared', 0o777)
        (shared / 'link').symlink_to(self.repo)  # what it leads to is closed; the link is not
        for repository, source, field, opened in ((shared / 'link', None, '/repository', shared),
                                                  (self.repo, shared / 'link', '/operations/0/source/path', shared)):
            with self.subTest(field):
                code, answer = self.command(repository, source)
                self.assertEqual(code, 2)
                self.assertIn(f'Git checkout at {field} is not accepted: another user of this computer can change', answer['reason'])
                self.assertIn(f'chmod go-w {opened}`', answer['reason'])
        self.repo.chmod(0o777)
        self.assertEqual(self.command(self.repo)[0], 2)
        self.assertEqual(self.command(inner)[0], 2)

    def answers(self, repository, source=None):
        """The status, the output and the errors of each other command that reads a repository by names, and of
        `prototype-git`, which answers with the commit of a branch. ``source`` is a working tree for the commands that take one."""
        operations = [{key: value for key, value in operation.items() if key != 'declaredWrites'}
                      for operation in self.request['operations']]
        base, repository = self.request['baseRevision'], str(repository)
        files = {
            'plan': {'gitAnalysisRequestVersion': '0.1.0-alpha', 'repository': repository, 'baseRevision': base,
                     'operations': operations},
            'prototype': {'gitIntegrationPrototypeRequestVersion': '0.1.0-alpha', 'repository': repository,
                          'baseRevision': '0' * 40, 'targetRef': 'refs/heads/main', 'operations': [
                              {**{key: value for key, value in operation.items() if key != 'uncertainPaths'}, 'reads': [],
                               'writes': ['x'], 'sharedResources': [], 'footprintComplete': True} for operation in operations]},
            'units': {'schemaVersion': ownership.SCHEMA_VERSION, 'base': {'commit': base}, 'units': [
                {'id': name, 'surface': 'workflow-tracks', 'reads': [], 'writes': [name], 'complete': True} for name in 'ab']},
        }
        for name, value in files.items():
            (self.base / name).write_text(json.dumps(value))
        written = self.base / 'written'
        tree = ('--source', f'a=worktree:{source}') if source else ('--source', f"a=commit:{operations[0]['source']['revision']}")
        commands = {
            'plan-git': (self.base / 'plan', '--evidence-output', written),
            'prototype-git': (self.base / 'prototype', '--report-output', written),
            'expand-ownership': (self.base / 'units', '--repository', repository),
            'check-ownership': (self.base / 'units', '--repository', repository, *tree, '--output', written),
            'check-ownership shared': (self.base / 'units', '--repository', repository, '--shared-tree', source or repository,
                                       '--output', written),
            'report-recovery': (self.base / 'units', '--repository', repository, *tree),
            'audit-isolation': () if repository == '.' else ('--repository', repository),  # its default
        }
        answers = {}
        for name, arguments in commands.items():
            written.unlink(missing_ok=True)
            with contextlib.redirect_stdout(io.StringIO()) as output, contextlib.redirect_stderr(io.StringIO()) as errors, \
                    mock.patch.object(git_integration_prototype, 'MAX_PROCESS_ADDRESS_SPACE_BYTES', None):  # macOS has no such limit
                code = cli.main([name.split()[0], *map(str, arguments)])
            answers[name] = code, output.getvalue(), errors.getvalue(), written.exists()
        return answers

    def test_every_command_that_reads_a_repository_by_names_looks_at_the_path_as_it_was_typed(self):
        for name, (code, output, errors, _) in self.answers(self.repo).items():
            with self.subTest(name, place='closed'):
                self.assertEqual(code, 0, output + errors)
                if name == 'audit-isolation':
                    self.assertEqual(self.seen(output), 'observed')
        shared = self.directory(self.base / 'shared', 0o777)
        (shared / 'link').symlink_to(self.repo)  # what it leads to is closed, so a path without links would be accepted
        reason = 'is not accepted: another user of this computer can change it'
        head = subprocess.run(['git', '-C', str(self.repo), 'rev-parse', 'refs/heads/main'], check=True, capture_output=True,
                              text=True).stdout.strip()
        for name, (code, output, errors, wrote) in self.answers(shared / 'link').items():
            with self.subTest(name, place='repository'):
                self.assertFalse(wrote)
                self.assertNotIn(head, output + errors)
                if name == 'audit-isolation':
                    self.assertEqual(code, 0)
                    self.assertEqual(self.seen(output), 'unknown')
                    continue
                self.assertEqual(code, 2)
                self.assertIn(reason, output + errors)
                if name in ('plan-git', 'prototype-git'):
                    self.assertIn('Git checkout at /repository ' + reason, output)
                    self.assertIn(f'chmod go-w {shared}`', output)
                else:  # these print no path
                    self.assertNotIn(str(self.base), output + errors)
        answers = self.answers(self.repo, shared / 'link')
        for name in ('check-ownership', 'check-ownership shared'):
            with self.subTest(name, place='working tree'):
                self.assertEqual((answers[name][0], answers[name][3]), (2, False))
                self.assertIn(reason, answers[name][2])
        self.assertEqual(answers['report-recovery'][0], 0)
        self.assertIn('"unobservable"', answers['report-recovery'][1])

    @staticmethod
    def seen(output):
        """Whether `audit-isolation` observed the repository."""
        return next(found['outcome'] for found in json.loads(output)['observations'] if found['source'] == 'git-worktree-list')

    @contextlib.contextmanager
    def entered(self, directory, named):
        """In ``directory``, with ``named`` as the way that the shell remembers; None for a process that has none."""
        before = os.getcwd()
        os.chdir(directory)
        try:
            with mock.patch.dict(os.environ):
                os.environ.pop('PWD', None)
                if named is not None:
                    os.environ['PWD'] = str(named)
                yield
        finally:
            os.chdir(before)

    def test_a_relative_path_starts_on_the_way_by_which_the_shell_came(self):
        self.directory(self.repo / 'inner')
        shared = self.directory(self.base / 'shared', 0o777)
        link = shared / 'link'
        link.symlink_to(self.repo)
        with self.entered(link, link):
            code, answer = self.command('.')
            self.assertEqual(code, 2, answer)
            self.assertIn(f'chmod go-w {shared}`', answer['reason'])
            self.assertEqual(self.command(self.repo, '.')[0], 2)
            for name, (code, output, errors, wrote) in self.answers('.').items():
                with self.subTest(name):
                    self.assertFalse(wrote)
                    if name == 'audit-isolation':
                        self.assertEqual((code, self.seen(output)), (0, 'unknown'))
                    else:
                        self.assertEqual(code, 2)
                        self.assertIn('another user of this computer can change it', output + errors)
            self.assertEqual(self.command(self.repo)[0], 0)  # an absolute path does not start there
        for given in ('.', '..', '../inner'):
            with self.subTest(given), self.entered(link / 'inner', link / 'inner'):
                with self.assertRaises(git_place.Elsewhere) as caught:
                    git_place.given(given)
                self.assertEqual(caught.exception.remedy, 'own-way')

    def test_a_way_that_does_not_lead_to_the_current_directory_is_not_taken(self):
        """A program that changes the directory of another one leaves `PWD` as it was."""
        shared = self.directory(self.base / 'shared', 0o777)
        for named in (None, '', '.', self.repo, shared, self.base / 'absent'):
            with self.subTest(named=named), self.entered(self.repo, named):
                self.assertEqual(git_place.given('.')[2], self.repo.resolve())

    def takers(self):
        """Everything that takes the typed path of a repository and keeps it: each gives the root that it found."""
        home = self.base / 'home'

        def candidates(**options):
            found = plugin_registry.discover(home, **options)
            return found['candidates'][0]['sourceRoot'] if found['candidates'] else None

        def setup(path):
            return plugin_registry.plan_setup(home, [path])['registry']['workspaces'][0]['sourceRoot']

        def worktree(path):
            return plugin_registry.plan_setup(home, [self.other], worktree_roots=[path])['registry']['workspaces'][0]['worktreeRoots'][0]

        def server(path):
            return ToolingConfig(path, self.results).source_root

        def server_worktree(path):
            roots = ToolingConfig(self.other, self.results, worktree_roots=(path,)).worktree_roots
            return next(root for root in roots if root != self.other)
        return {
            'register': lambda path: plugin_registry.plan_registration(home, path)['sourceRoot'],
            'serve': server, 'serve --worktree-root': server_worktree,
            'serve --result-root': lambda path: ToolingConfig(self.other, path).result_parent,
            'setup': setup, 'setup --worktree-root': worktree, 'tooling install': tooling_install._canonical,
            'discover --current': lambda path: candidates(current=path),
            'discover --search-root': lambda path: candidates(search_roots=[path]),
        }

    def found(self, path):
        """The root that each taker found at a typed path, or the text of its refusal."""
        answers = {}
        with mock.patch.object(plugin_registry, 'surprising_root', lambda root, home: None):  # these are below /tmp
            for name, take in self.takers().items():
                try:
                    answers[name] = str(take(path))
                except (plugin_registry.RegistryError, ToolingError, tooling_install.InstallationRefused) as exc:
                    answers[name] = f'refused: {exc}'
        return answers

    def test_a_typed_path_is_looked_at_before_its_links_are_gone(self):
        self.other = self.above / 'other'
        subprocess.run(['git', 'init', '-q', str(self.other)], check=True)
        self.other.chmod(0o755)
        inner = self.directory(self.repo / 'inner')
        shared, own = self.directory(self.base / 'shared', 0o777), self.base / 'own'
        for link in (shared / 'link', own):
            link.symlink_to(self.repo)
        everybody = dict.fromkeys(self.takers(), str(self.repo))
        # Only these take a path with links at all; the others ask for the canonical one.
        by_link = {'register', 'serve', 'serve --worktree-root', 'serve --result-root'}

        self.assertEqual(self.found(self.repo), everybody)
        for directory, named in ((self.repo, self.repo), (self.repo, None), (own, own)):
            with self.subTest(named=named), self.entered(directory, named):
                self.assertEqual(self.found(Path('.')), everybody)
        def found_by_link(path):
            answers = self.found(path)
            self.assertLessEqual(by_link, {name for name, root in answers.items() if root == str(self.repo)}, answers)
        for path in (own, Path(f'/tmp/{self.base.name}/own'), inner / '..'):
            with self.subTest(path):
                found_by_link(path)
        with self.entered(inner, own / 'inner'):
            found_by_link(Path('..'))
        with mock.patch.dict(os.environ, HOME=str(self.repo.parent)):
            found_by_link(Path('~', self.repo.name))

        def refused(answers, reason=True):
            for name, answer in answers.items():
                with self.subTest(name):
                    self.assertNotIn(str(self.repo), answer)
                    if name.startswith('discover'):
                        self.assertEqual(answer, 'None')
                    elif reason or name in by_link or name == 'tooling install':
                        self.assertIn('another user of this computer can change it', answer)
                    else:
                        self.assertIn('canonical', answer)
                    if name in by_link:
                        self.assertIn(f'chmod go-w {shared}`', answer)
        refused(self.found(shared / 'link'), reason=False)
        with self.entered(shared / 'link', shared / 'link'):
            refused(self.found(Path('.')))
        # Also through a link of the user that leads to the one of somebody else.
        (self.base / 'through').symlink_to(shared / 'link')
        refused(self.found(self.base / 'through'), reason=False)

    def test_register_without_a_path_looks_at_the_way_by_which_the_shell_came(self):
        shared, own = self.directory(self.base / 'shared', 0o777), self.base / 'own'
        for link in (shared / 'link', own):
            link.symlink_to(self.repo)

        def register(link):
            with self.entered(link, link), contextlib.redirect_stdout(io.StringIO()) as output, \
                    contextlib.redirect_stderr(io.StringIO()) as errors, \
                    mock.patch.object(plugin_cli, '_unsupported_platform', return_value=None), \
                    mock.patch.object(plugin_registry, 'surprising_root', lambda root, home: None):  # these are below /tmp
                code = cli.main(['plugin', 'register', '--home', str(self.base / 'home'), '--dry-run'])
            return code, output.getvalue(), errors.getvalue()
        code, output, errors = register(own)
        self.assertEqual(code, 0, errors)
        self.assertEqual(json.loads(output)['sourceRoot'], str(self.repo))
        code, output, errors = register(shared / 'link')
        self.assertEqual((code, output), (2, ''))
        self.assertIn('another user of this computer can change it', errors)
        self.assertIn(f'chmod go-w {shared}`', errors)
        self.assertNotIn(str(self.repo), errors)

    def test_the_path_of_a_call_that_leads_through_the_link_of_another_user_is_refused(self):
        """It leads to the registered root now, and Git follows it again later."""
        shared = self.directory(self.base / 'shared', 0o777)
        (shared / 'link').symlink_to(self.repo)
        (self.base / 'own').symlink_to(self.repo)
        operations = [{key: value for key, value in operation.items() if key != 'declaredWrites'}
                      for operation in self.request['operations']]

        def ask(repository, tree=None):
            first = dict(operations[0], source={'kind': 'worktree', 'path': str(tree)}) if tree else operations[0]
            return self.call('analyze-work', kind='git', request={
                'gitAnalysisRequestVersion': '0.1.0-alpha', 'repository': str(repository),
                'baseRevision': self.request['baseRevision'], 'operations': [first, *operations[1:]]})
        for repository, tree in ((self.repo, None), (self.base / 'own', None), (self.repo, self.base / 'own')):
            with self.subTest(repository=repository, tree=tree):
                answer = ask(repository, tree)
                self.assertEqual(answer['status'], 'ok', answer['summary'])
        for repository, tree in ((shared / 'link', None), (self.repo, shared / 'link')):
            with self.subTest(repository=repository, tree=tree):
                answer = ask(repository, tree)
                self.assertNotEqual(answer['status'], 'ok')
                self.assertIn('another user of this computer can change it', answer['summary'])
                self.assertIn('give the registered path itself', answer['summary'])

    def test_a_server_starts_where_the_registered_place_is_open_now(self):
        """Only its calls refuse: a run that was started there must stay visible, and the user must be able to finish it."""
        plan = self.plan('started')
        self.interrupted(plan)
        resume = self.grant(plan, 'resume')
        self.repo.chmod(0o777)
        self.service = ToolingService(ToolingConfig(self.repo, self.results, self.grants, True))
        self.assertEqual(self.call('analyze', request=self.request)['status'], 'refused')
        for name, arguments in (('status', {}), ('recover', {'grantId': resume, 'action': 'resume'}), ('verify', {})):
            with self.subTest(name):
                answer = self.call(name, plan=plan, **arguments)
                self.assertEqual(answer['status'], 'ok', answer['summary'])

    def test_only_these_callers_do_not_ask(self):
        """A command that is added later asks, because the check is the default of the one function that finds a checkout."""
        given, defaults = [], set()
        for path in sorted(Path(cli.__file__).parent.glob('*.py')):
            tree = ast.parse(path.read_text(encoding='utf-8'))
            for function in (node for node in ast.walk(tree) if isinstance(node, ast.FunctionDef)):
                arguments = function.args
                named = (arguments.posonlyargs + arguments.args)[::-1]
                defaults |= {ast.unparse(value) for argument, value in
                             (*zip(named, arguments.defaults[::-1]), *zip(arguments.kwonlyargs, arguments.kw_defaults))
                             if argument.arg == 'ask_place'}
                given += [(path.name, function.name, ast.unparse(node.value)) for node in ast.walk(function)
                          if isinstance(node, ast.keyword) and node.arg == 'ask_place']
        self.assertEqual(defaults, {'True'})
        self.assertEqual(sorted(given), [
            # These hand on what they were given.
            ('git_adapter.py', '_record', 'ask_place'), ('git_adapter.py', '_record', 'ask_place'),
            ('git_adapter.py', '_snapshot', 'ask_place'),
            ('git_adapter.py', 'analyze_git_with_provenance', 'ask_place'),
            ('git_adapter.py', 'analyze_git_with_provenance', 'ask_place'),
            ('git_replay.py', '_build_evidence', 'ask_place'),
            # These do not ask, and say why.
            ('git_replay.py', 'verify', 'False'), ('git_runtime.py', '_prepare', 'False'),
            ('ownership_cli.py', '_git_facts', 'False'), ('tooling_mcp.py', '_analyze_work', 'False')])

    def test_evidence_with_full_ids_is_still_verified_there(self):
        """The three tools of a run that was started make the same replay."""
        request = {'gitAnalysisRequestVersion': '0.1.0-alpha', **{key: self.request[key] for key in ('repository', 'baseRevision')},
                   'operations': [{key: value for key, value in operation.items() if key != 'declaredWrites'}
                                  for operation in self.request['operations']]}
        bundle, _ = git_replay.produce(request)
        self.repo.chmod(0o777)
        self.assertEqual(git_replay.verify(bundle, str(self.repo))['status'], 'verified')
        with self.assertRaisesRegex(git_replay.InvalidGitReplay, 'another user'):
            git_replay.produce(request)

    def test_analyze_git_refuses_where_there_is_no_checkout(self):
        for path, reason in ((self.base / 'absent', 'it does not exist'), ('~no-such-user/x', 'the way to it cannot be read'),
                             (self.results, 'no directory from there up has a .git entry')):
            code, answer = self.command(path)
            self.assertEqual(code, 2)
            self.assertIn(f'is not accepted: {reason}', answer['reason'])
        with mock.patch.object(private_place, 'way', side_effect=PermissionError):  # a way that cannot be read is no proof
            self.assertIn('is not accepted', self.command(self.repo)[1]['reason'])

    def test_analyze_git_refuses_a_directory_that_is_a_git_directory_itself(self):
        """Git takes it for a repository without any `.git` entry, so the files of a checkout above it prove nothing."""
        def git(*argv):
            return subprocess.run(['git', *map(str, argv)], check=True, capture_output=True, text=True).stdout.strip()

        def disguised(path, borrowed=False):
            shutil.copytree(self.repo / '.git', path)
            git('config', '--file', path / 'config', 'core.bare', 'false')
            git('config', '--file', path / 'config', 'core.worktree', path)
            if borrowed:
                shutil.rmtree(path / 'objects')
                (self.directory(self.directory(path / 'objects') / 'info') / 'alternates').write_text(f'{self.repo}/.git/objects\n')
            (self.directory(path / 'below') / 'file').touch()
            self.assertEqual(git('-C', path / 'below', 'rev-parse', '--show-toplevel'), str(path.resolve()))
            return path
        self.assertEqual(self.command(self.repo)[0], 0)
        alone, inside = 'no directory from there up has a .git entry', 'Git reads another working tree or other Git data there'
        cases = ((disguised(self.base / 'alone'), alone), (disguised(self.base / 'alone-borrowed', True), alone),
                 (disguised(self.repo / 'inside'), inside), (disguised(self.repo / 'inside-borrowed', True), inside))
        for path, reason in cases:
            for given in (path, path / 'below'):
                with self.subTest(given.relative_to(self.base)):
                    code, answer = self.command(given)
                    self.assertEqual(code, 2)
                    self.assertIn(f'Git checkout at /repository is not accepted: {reason}', answer['reason'])
                    code, answer = self.command(self.repo, given)
                    self.assertEqual(code, 2)
                    self.assertIn(f'Git checkout at /operations/0/source/path is not accepted: {reason}', answer['reason'])



if __name__ == '__main__':
    unittest.main()
