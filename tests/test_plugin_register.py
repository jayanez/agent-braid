# SPDX-License-Identifier: AGPL-3.0-only
"""`plugin register`: one repository and its worktrees in one step, with one question and no new authority."""
import io
import json
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
from contextlib import redirect_stderr, redirect_stdout
from unittest import mock

from agent_braid import plugin_cli, plugin_registry as registry, telemetry_audit
from agent_braid.cli import main
from agent_braid.plugin_mcp import PluginRouter
from tests import test_plugin_registry_recovery as recovery

ROW_KEYS = {'workspaceId', 'sourceRoot', 'resultRoot', 'runtimeEnabled', 'grantStore', 'worktreeRoots'}


def git(*argv):
    env = {k: v for k, v in os.environ.items() if not k.startswith('GIT_')}
    subprocess.run(['git', '-c', 'user.name=t', '-c', 'user.email=t@example.invalid', '-c', 'protocol.file.allow=always',
                    *map(str, argv)], check=True, capture_output=True, env=env)


def tree(root):
    return {str(p.relative_to(root)): p.read_bytes() if p.is_file() else None for p in Path(root).rglob('*')}


class Base(unittest.TestCase):
    """A user whose home is a temporary directory: the home is then what decides, not the temporary directory."""

    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.base = Path(temporary.name).resolve()
        self.user = self.base / 'user'
        self.user.mkdir()
        self.temporary = self.base / 'tmp'  # `delete-data` lists, and deletes from, the one that TMPDIR names
        self.temporary.mkdir()
        environment = {k: v for k, v in os.environ.items() if not k.startswith(('AGENT_BRAID', 'XDG_'))}
        environment.update(HOME=str(self.user), TMPDIR=str(self.temporary))
        for patch in (mock.patch.dict(os.environ, environment, clear=True),
                      mock.patch.object(plugin_cli, '_unsupported_platform', return_value=None)):
            patch.start()
            self.addCleanup(patch.stop)
        self.home = registry.home_path()
        self.repo = self.repository(self.user / 'projects' / 'one repo')

    def repository(self, path):
        path.mkdir(parents=True)
        git('init', '-q', path)
        git('-C', path, 'commit', '-q', '--allow-empty', '-m', 'first')
        return path

    def worktree(self, name, repo=None):
        path = (repo or self.repo).parent / name
        git('-C', repo or self.repo, 'worktree', 'add', '-q', '--detach', path)
        return path

    def run_cli(self, *argv, answer=''):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err), mock.patch('sys.stdin', io.StringIO(answer)):
            code = main(['plugin', *map(str, argv)])
        return code, json.loads(out.getvalue()) if out.getvalue() else None, err.getvalue()


class PreparedRegistrationTests(Base):
    """The script of the guide for administrators: each user still answers, and no answer registers nothing."""

    @unittest.skipIf(plugin_cli._unsupported_platform(), 'the command refuses this platform')
    def test_the_documented_script_registers_only_what_the_user_accepts(self):
        root = Path(__file__).resolve().parents[1]
        text = (root / 'docs/tooling/NATIVE_PLUGINS.md').read_text()
        script = self.base / 'prepared.sh'
        script.write_text(text.split('<!-- prepared-registration -->\n```sh\n')[1].split('\n```')[0] + '\n')
        self.assertNotIn('register --yes', script.read_text())
        self.repository(self.user / 'projects' / 'web client')  # the other one of the list is not there
        launch = self.base / 'the launcher'
        launch.write_text(f'#!/bin/sh\nPYTHONPATH={shlex.quote(str(root))} exec {shlex.quote(sys.executable)} -m agent_braid "$@"\n')
        launch.chmod(0o755)

        def run(answer):
            return subprocess.run(['/bin/sh', str(script), str(launch)], input=answer, capture_output=True, text=True, timeout=60)

        for answer in ('', 'n\n'):
            result = run(answer)
            self.assertIn('[y/N]', result.stderr)
            self.assertIn('Not here, left out:', result.stderr)
            self.assertFalse(self.home.exists())
        self.assertEqual(json.loads(run('y\n').stdout)['status'], 'registered')
        value = registry.load()
        row, = value['workspaces']
        self.assertEqual((row['sourceRoot'], row['runtimeEnabled'], row['grantStore']),
                         (str(self.user / 'projects' / 'web client'), False, None))
        self.assertEqual((value['telemetry'], value.get('systemOne', 'off')), ('off', 'off'))
        self.assertEqual(json.loads(run('').stdout)['status'], 'already-registered')


class DataDirectoryTests(Base):
    """A relative data directory would be below the working directory: for the MCP server, the opened repository."""

    def test_a_relative_xdg_data_home_counts_as_unset(self):
        with mock.patch.object(registry.sys, 'platform', 'linux'):
            for value in ('', 'data', './data'):
                with self.subTest(value), mock.patch.dict(os.environ, {'XDG_DATA_HOME': value}):
                    self.assertEqual(registry.home_path(), self.user / '.local/share/agent-braid')
            with mock.patch.dict(os.environ, {'XDG_DATA_HOME': str(self.base / 'xdg')}):
                self.assertEqual(registry.home_path(), self.base / 'xdg/agent-braid')

    UNUSABLE = ({'AGENT_BRAID_HOME': '.'}, {'AGENT_BRAID_HOME': 'state'}, {'HOME': '.'},
                {'AGENT_BRAID_HOME': '~/state', 'HOME': 'user'}, {'AGENT_BRAID_HOME': '~no-such-user-of-this-system/x'})

    def test_a_relative_agent_braid_home_is_refused(self):
        for variables in self.UNUSABLE:
            with self.subTest(variables), mock.patch.dict(os.environ, variables):
                with self.assertRaises(registry.RegistryError) as raised:
                    registry.home_path()
                self.assertEqual(raised.exception.code, 'registry-unsafe-path')
                code, output, err = self.run_cli('doctor')
                self.assertEqual((code, output), (2, None))
                self.assertIn('absolute', err)
        with mock.patch.dict(os.environ, {'AGENT_BRAID_HOME': '~/state'}):
            self.assertEqual(registry.home_path(), self.user / 'state')

    def test_the_server_starts_and_names_a_data_directory_that_is_not_absolute(self):
        """Like for every other registry that cannot be used: a host shows a server that ends as failed, without the cause."""
        served = []

        async def serve(home=None, plugin_root=None):
            served.append(PluginRouter(home, plugin_root, tolerant=True))

        for variables in self.UNUSABLE:
            with self.subTest(variables), mock.patch.dict(os.environ, variables), \
                    mock.patch('agent_braid.plugin_mcp.serve', serve):
                self.assertEqual(self.run_cli('serve'), (0, None, ''))
                router = served.pop()
                status = router.status()
                self.assertEqual((status['status'], status['registryHome'], status['workspaces']),
                                 ('registry-unusable', None, []))
                self.assertEqual(status['registryProblem'], router.start_problem)
                self.assertEqual(router.start_problem['code'], 'registry-unsafe-path')
                self.assertIn('AGENT_BRAID_HOME', router.start_problem['repair'])
                self.assertEqual(telemetry_audit.classify_startup(router.start_problem['reason']), 'registry-unsafe-path')
                self.assertEqual(router.invoke('analyze-work', {'workspaceId': 'x'}, threading.Event())['status'], 'refused')
                with self.assertRaises(registry.RegistryError):
                    PluginRouter()

    def test_a_named_data_directory_is_deleted_whatever_the_environment_says(self):
        self.assertEqual(self.run_cli('register', '--repository', self.repo, '--yes')[0], 0)
        for variables in self.UNUSABLE:
            with self.subTest(variables), mock.patch.dict(os.environ, variables):
                code, output, err = self.run_cli('delete-data', '--home', self.home, '--dry-run')
                self.assertEqual(code, 0, err)
                self.assertEqual(output['registryHome'], str(self.home))

    def test_a_registry_in_the_working_directory_is_not_served(self):
        """A repository that brings its own registry, opened on Linux with a broken XDG_DATA_HOME."""
        self.assertEqual(self.run_cli('register', '--repository', self.repo, '--yes')[0], 0)
        planted = self.base / 'hostile' / 'agent-braid'
        planted.parent.mkdir()
        shutil.move(self.home, planted)  # not a copy: on Linux the user's own registry is where the fallback leads
        path = planted / 'registry.json'
        path.write_text(path.read_text().replace(str(self.home), str(planted)))
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(planted.parent)
        self.assertEqual(PluginRouter(planted).status()['status'], 'configured')  # what it would serve
        with mock.patch.object(registry.sys, 'platform', 'linux'), mock.patch.dict(os.environ, {'XDG_DATA_HOME': ''}):
            status = PluginRouter(tolerant=True).status()
        self.assertEqual((status['status'], status['workspaces']), ('setup-required', []))


class RegisterTests(Base):
    alpha9 = recovery.RegistryRecoveryTests.alpha9

    def register(self, *argv, answer='', repository=None):
        return self.run_cli('register', '--repository', repository or self.repo, *argv, answer=answer)

    def rows(self):
        return {row['sourceRoot']: row for row in registry.load()['workspaces']}

    def refused(self, *reasons, repository):
        code, output, err = self.register('--yes', repository=repository)
        self.assertEqual((code, output), (2, None), err)
        for reason in reasons:
            self.assertIn(reason, err)
        self.assertFalse(self.home.exists())
        return err

    def test_registers_the_repository_and_its_worktrees_after_one_question(self):
        worktrees = sorted(map(str, (self.worktree('wt a'), self.worktree('wt-b'), self.worktree('one repo/.agents/wt-c'))))
        code, output, err = self.register(answer='y\n')
        self.assertEqual((code, output['status']), (0, 'registered'), err)
        self.assertEqual(err.count('[y/N]'), 1)
        for path in (self.repo, self.home, *worktrees):
            self.assertIn(str(path), err)
        row = self.rows()[str(self.repo)]
        self.assertEqual((sorted(row['worktreeRoots']), row['runtimeEnabled'], row['grantStore']), (worktrees, False, None))
        self.assertEqual((sorted(output['added']), output['workspaceId']), (worktrees, row['workspaceId']))
        self.assertTrue(output['reconnectRequired'])
        status = PluginRouter(self.home).status()
        self.assertEqual((status['status'], status['unavailableWorkspaces'], status['executionAuthorization']),
                         ('configured', [], False))

    def test_the_answer_decides_and_nothing_is_written_before_it(self):
        self.worktree('wt')
        for answer in ('', 'n\n', '\n', 'maybe\n'):
            with self.subTest(answer=answer):
                code, output, _ = self.register(answer=answer)
                self.assertEqual((code, output['status']), (1, 'cancelled'))
                self.assertFalse(self.home.exists())
        code, output, err = self.register('--dry-run', answer='y\n')
        self.assertEqual((code, output['status']), (0, 'preview'))
        self.assertNotIn('[y/N]', err)
        self.assertFalse(self.home.exists())
        code, output, err = self.register('--yes')
        self.assertEqual((code, output['status']), (0, 'registered'))
        self.assertNotIn('[y/N]', err)
        self.assertIn(str(self.repo), err)  # what is registered is shown without the question too

    def test_repeating_it_writes_nothing_and_asks_nothing(self):
        self.worktree('wt')
        self.register('--yes')
        before = tree(self.home)
        code, output, err = self.register(answer='')
        self.assertEqual((code, output['status'], output['added'], output['reconnectRequired']),
                         (0, 'already-registered', [], False))
        self.assertNotIn('[y/N]', err)
        self.assertEqual(tree(self.home), before)

    def test_from_a_worktree_it_registers_the_main_checkout_and_adds_only_what_is_new(self):
        first = self.worktree('first')
        self.register('--yes', repository=first)
        self.assertEqual(list(self.rows()), [str(self.repo)])
        shutil.rmtree(first)  # a deleted worktree stays declared, as with setup
        second = self.worktree('second')
        code, output, _ = self.register('--yes', repository=second / '.')
        self.assertEqual((code, output['added']), (0, [str(second)]))
        self.assertEqual(json.loads((self.home / 'registry.json').read_text())['workspaces'][0]['worktreeRoots'],
                         [str(first), str(second)])

    def test_default_is_the_current_directory(self):
        inside = self.repo / 'src'
        inside.mkdir()
        previous = os.getcwd()
        self.addCleanup(os.chdir, previous)
        os.chdir(inside)
        self.assertEqual(self.run_cli('register', '--yes')[0], 0)
        self.assertEqual(list(self.rows()), [str(self.repo)])

    def test_authority_consents_and_other_rows_stay_as_they_are(self):
        other = self.repository(self.user / 'projects' / 'other')
        grants = self.base / 'grants'
        grants.mkdir()
        for step in (dict(sources=[other], runtime=True, grant_store=grants),
                     dict(sources=[], telemetry='local', system_one='shadow')):
            preview = registry.plan_setup(None, **step)
            registry.apply(None, preview, preview['previewDigest'])
        before = json.loads((self.home / 'registry.json').read_text())
        self.worktree('wt')
        self.assertEqual(self.register('--yes')[0], 0)
        after = json.loads((self.home / 'registry.json').read_text())
        added = [row for row in after['workspaces'] if row not in before['workspaces']]
        self.assertEqual([(row['sourceRoot'], row['runtimeEnabled'], row['grantStore']) for row in added],
                         [(str(self.repo), False, None)])
        self.assertEqual(dict(after, workspaces=None), dict(before, workspaces=None))
        self.assertEqual([row for row in after['workspaces'] if row in before['workspaces']], before['workspaces'])
        # A repository with execution enabled gains no worktree here.
        extra = self.worktree('extra', other)
        content = tree(self.home)
        code, output, _ = self.register('--yes', repository=other)
        self.assertEqual((code, output['status'], [entry['path'] for entry in output['skipped']]),
                         (0, 'already-registered', [str(extra)]))
        self.assertIn('execution', output['skipped'][0]['reason'])
        self.assertEqual(tree(self.home), content)

    def test_alpha9_reads_the_result_and_no_key_is_new(self):
        alpha9 = self.alpha9()
        self.worktree('wt')
        self.register('--yes')
        value = json.loads((self.home / 'registry.json').read_text())
        self.assertEqual((set(value), value['schema']), ({'schema', 'telemetry', 'workspaces'}, 'agent-braid-plugin-registry/v0.2'))
        self.assertEqual([set(row) for row in value['workspaces']], [ROW_KEYS])
        self.assertEqual(alpha9.load(self.home), registry.load())
        self.assertEqual(len(alpha9.load(self.home)['workspaces'][0]['worktreeRoots']), 1)

    def test_surprising_places_are_refused_with_a_reason(self):
        self.refused('Not inside a Git repository', repository=self.user / 'projects')
        self.refused('Not inside a Git repository', repository=self.user / 'missing')
        loop = self.user / 'loop'
        loop.symlink_to(loop)
        self.refused('Not inside a Git repository', repository=loop)
        closed = self.user / 'closed'
        closed.mkdir()
        self.addCleanup(closed.chmod, 0o700)
        closed.chmod(0)
        self.refused('Not inside a Git repository', repository=closed / 'below')
        inner = self.repository(self.repo / 'vendor' / 'inner')
        self.refused('inside another Git repository', str(self.repo), repository=inner)
        git('-C', self.repo, 'submodule', '--quiet', 'add', inner, 'sub')
        self.refused('inside another Git repository', repository=self.repo / 'sub')
        git('init', '-q', self.user)
        self.refused('home directory', 'setup --source-root', repository=self.user)
        self.assertEqual(self.register('--dry-run')[0], 0)  # a home under Git does not make its projects nested
        above = self.user.parent
        git('init', '-q', above)
        self.refused('home directory', repository=above)

    def test_root_temporary_directories_and_plugin_state_have_their_reasons(self):
        reason = registry.surprising_root
        self.assertIn('root of the file system', reason(Path('/'), self.home))
        self.assertIn('Agent Braid', reason(self.home / 'results', self.home))
        self.assertIsNone(reason(self.repo, self.home))
        self.assertIn('cannot be shown', reason(self.repo.parent / 'a\x1b[2Jb', self.home))
        with mock.patch.dict(os.environ, HOME='/home/someone', TMPDIR=str(self.base)):
            for path in ('/tmp/x', '/var/tmp/x', '/dev/shm/x', '/run/user/1000/x', self.repo):
                self.assertIn('temporary', reason(Path(path).resolve(), self.home), path)
            self.assertIsNone(reason(Path('/run/media/someone/disk/repo'), self.home))  # a removable disk on Linux
            with mock.patch.dict(os.environ, TMPDIR='/srv/scratch'):
                self.assertIn('temporary', reason(Path('/srv/scratch/x'), self.home))

    def test_a_git_that_does_not_answer_is_not_a_missing_repository(self):
        (self.repo.parent / 'apart').mkdir()
        worktree = self.worktree('apart/wt')
        run = subprocess.run
        slow, command = str(self.repo), 'rev-parse'

        def timeout(argv, **options):
            if command in argv and slow in argv:
                raise subprocess.TimeoutExpired(argv, options['timeout'])
            return run(argv, **options)

        with mock.patch('agent_braid.plugin_registry.subprocess.run', timeout):
            err = self.refused('Git did not answer', str(self.repo), repository=self.repo)
            self.assertNotIn('Not inside', err)
            command = 'worktree'
            self.refused('Git did not answer', repository=self.repo)
            slow, command = str(self.repo.parent), 'rev-parse'  # whether it lies inside another one is then unknown
            self.refused('Git did not answer', repository=self.repo)
            slow = str(self.repo)  # from a worktree: the worktree must not take the place of the main checkout
            self.refused('Git did not answer', repository=worktree)
            for slow in (str(worktree), str(worktree.parent)):
                code, output, _ = self.register('--yes')
                self.assertEqual((code, output['added'], [entry['path'] for entry in output['skipped']]),
                                 (0, [], [str(worktree)]))
                self.assertIn('Git did not answer', output['skipped'][0]['reason'])
            slow = str(self.repo)  # already registered: discovery reports it and goes on
            code, output, _ = self.run_cli('discover')
            self.assertEqual((code, output['candidates'], output['unavailable']),
                             (0, [], [{'directory': slow, 'status': 'unavailable'}]))

    def test_a_temporary_worktree_is_left_out_and_shown(self):
        good = self.worktree('good')
        with mock.patch.dict(os.environ, TMPDIR=str(self.user / 'scratch')):
            (self.user / 'scratch').mkdir()
            bad = self.worktree('../scratch/bad')
            bad = bad.resolve()
            gone = self.worktree('gone')
            shutil.rmtree(gone)
            code, output, err = self.register('--yes')
        self.assertEqual((code, output['added']), (0, [str(good)]), err)
        self.assertEqual({entry['path']: entry['reason'].split()[0] for entry in output['skipped']},
                         {str(bad): 'it', str(gone): 'it'})
        self.assertIn(str(bad), err)
        self.assertNotIn(str(bad), (self.home / 'registry.json').read_text())

    def test_the_worktree_limit_keeps_the_current_one(self):
        paths = [self.worktree(f'w{index}') for index in range(4)]
        with mock.patch.object(registry, 'MAX_WORKSPACES', 2):
            code, output, _ = self.register('--yes', repository=paths[-1])
        self.assertEqual((code, output['added']), (0, [str(paths[3]), str(paths[0])]))
        self.assertEqual([entry['path'] for entry in output['skipped']], [str(paths[1]), str(paths[2])])
        self.assertIn('at most 2', output['skipped'][0]['reason'])

    def test_worktrees_of_a_bare_repository_share_one_workspace(self):
        bare = self.user / 'projects' / 'bare.git'
        git('clone', '-q', '--bare', self.repo, bare)
        one, two = self.worktree('one', bare), self.worktree('two', bare)
        self.assertEqual(self.register('--yes', repository=one)[0], 0)
        before = tree(self.home)
        code, output, _ = self.register('--yes', repository=two)
        self.assertEqual((code, output['status'], output['sourceRoot']), (0, 'already-registered', str(one)))
        self.assertEqual(tree(self.home), before)

    def test_inherited_git_variables_do_not_choose_the_repository(self):
        other = self.repository(self.user / 'projects' / 'other')
        with mock.patch.dict(os.environ, GIT_DIR=str(other / '.git'), GIT_WORK_TREE=str(other)):
            self.assertEqual(self.register('--yes')[0], 0)
        self.assertEqual(list(self.rows()), [str(self.repo)])

    def test_registries_that_need_setup_first_are_left_alone(self):
        self.register('--yes')
        path = self.home / 'registry.json'
        value = json.loads(path.read_text())
        self.worktree('wt')
        for change, reason in ((dict(schema='agent-braid-plugin-registry/v0.1'), 'migrated'),
                               (dict(workspaces=[dict(value['workspaces'][0], added=1)]), 'unsafe workspace'),
                               (dict(schema='other'), 'Unknown registry schema')):
            with self.subTest(reason):
                changed = dict(value, **change)
                if 'v0.1' in changed['schema']:
                    del changed['telemetry']
                path.write_text(json.dumps(changed))
                before = tree(self.home)
                code, output, err = self.register('--yes')
                self.assertEqual((code, output), (2, None))
                self.assertIn(reason, err)
                self.assertEqual(tree(self.home), before)

    def test_a_registry_that_could_not_be_read_back_is_not_written(self):
        self.worktree('wt')
        with mock.patch.object(registry, 'MAX_BYTES', 300):
            code, _, err = self.register('--yes')
        self.assertEqual(code, 2)
        self.assertIn('limit', err)
        self.assertFalse(self.home.exists())


class PlatformTests(Base):
    def test_an_unsupported_platform_is_named_before_anything_is_written(self):
        cases = (('Darwin', 'x86_64', ('', ''), 'macOS x86_64'), ('Linux', 'aarch64', ('glibc', '2.39'), 'Linux aarch64'),
                 ('Linux', 'x86_64', ('', ''), 'without glibc'), ('Linux', 'x86_64', ('glibc', '2.17'), 'glibc 2.17'),
                 ('Windows', 'AMD64', ('', ''), 'Windows AMD64'))
        mock.patch.stopall()
        with mock.patch.dict(os.environ, HOME=str(self.user)):
            for system, machine, libc, text in cases:
                with self.subTest(text), mock.patch('platform.system', return_value=system), \
                        mock.patch('platform.machine', return_value=machine), mock.patch('platform.libc_ver', return_value=libc):
                    code, output, err = self.run_cli('register', '--repository', self.repo, '--home', self.home, '--yes')
                    self.assertEqual((code, output), (2, None))
                    for part in ('Unsupported platform', text, 'Nothing was registered', 'INSTALL.md'):
                        self.assertIn(part, err)
                    self.assertFalse(self.home.exists())
            for system, machine, libc in (('Darwin', 'arm64', ('', '')), ('Linux', 'x86_64', ('glibc', '2.28'))):
                with mock.patch('platform.system', return_value=system), mock.patch('platform.machine', return_value=machine), \
                        mock.patch('platform.libc_ver', return_value=libc):
                    self.assertIsNone(plugin_cli._unsupported_platform())


class GitPlaceTests(Base):
    """A `.git` file can name the repository of somebody else: only what Git links in both directions is registered."""
    register, rows, refused = RegisterTests.register, RegisterTests.rows, RegisterTests.refused

    def pointer(self, target, name='pointer'):
        path = self.user / 'projects' / name
        path.mkdir()
        (path / '.git').write_text(f'gitdir: {target}\n')
        return path

    def setup(self, *argv):
        return self.run_cli('setup', *argv)

    def test_a_pointer_to_another_repository_is_refused_by_both_commands(self):
        private = self.repository(self.user / 'projects' / 'private')
        pointer = self.pointer(private / '.git')
        err = self.refused('does not name it back', str(pointer), repository=pointer)
        self.assertNotIn(str(private), err)  # the other repository is not even named
        code, output, err = self.setup('--source-root', pointer)
        self.assertEqual((code, output), (2, None))
        self.assertIn('does not name it back', err)
        self.assertFalse(self.home.exists())
        code, output, err = self.setup('--source-root', self.repo, '--worktree-root', pointer)
        self.assertEqual((code, output), (2, None))
        self.assertIn('Worktree root 0 was not accepted', err)
        self.assertFalse(self.home.exists())

    def test_a_configuration_that_names_another_repository_registers_neither(self):
        private, named = (self.repository(self.user / 'projects' / name) for name in ('private', 'named'))
        (named / 'below').mkdir()
        git('-C', named, 'config', 'core.worktree', private)
        for directory in (named, named / 'below'):
            err = self.refused('Not inside a Git repository with a working tree', repository=directory)
            self.assertNotIn(str(private), err)
        self.assertEqual(self.setup('--source-root', named)[0], 2)
        self.assertEqual(registry.discover(self.home, current=named)['candidates'], [])
        git('-C', named, 'config', '--unset', 'core.worktree')
        git('-C', named, 'config', 'core.repositoryformatversion', '1')
        git('-C', named, 'config', 'extensions.refStorage', f'files://{private}/.git')
        err = self.refused('reads the refs of another place', repository=named)
        self.assertNotIn(str(private), err)
        evil = self.pointer('data', 'evil')
        (evil / 'data').mkdir()
        (evil / 'data' / 'HEAD').write_text('ref: refs/heads/main\n')
        (evil / 'data' / 'config').write_text(f'[core]\n\tworktree = {evil}\n')
        (evil / 'data' / 'commondir').write_text(f'{private}/.git\n')
        self.assertNotIn(str(private), self.refused('does not name it back', repository=evil))
        # The files of a worktree entry look right, and only Git's answer shows the other working tree.
        linked = self.worktree('linked')
        git('-C', self.repo, 'config', 'extensions.worktreeConfig', 'true')
        (self.repo / '.git' / 'worktrees' / 'linked' / 'config.worktree').write_text(f'[core]\n\tworktree = {private}\n')
        code, output, err = self.setup('--source-root', self.repo, '--worktree-root', linked)
        self.assertEqual((code, output), (2, None))
        self.assertIn('Git reads another working tree', err)
        self.assertFalse(self.home.exists())

    def test_setup_register_and_apply_ask_git_to_confirm_the_source(self):
        preview = registry.plan_setup(self.home, [self.repo])
        with mock.patch.object(registry.git_place, 'confirm', side_effect=registry.git_place.Elsewhere('no')) as asked:
            for step in (lambda: registry.plan_setup(self.home, [self.repo]),
                         lambda: registry.plan_registration(self.home, self.repo),
                         lambda: registry.apply(self.home, preview, preview['previewDigest'])):
                with self.assertRaisesRegex(registry.RegistryError, 'was not accepted: no'):
                    step()
        self.assertEqual([call.args[:2] for call in asked.call_args_list], [(self.repo, self.repo / '.git')] * 3)
        self.assertFalse(self.home.exists())
        with (self.repo / '.git' / 'config').open('a') as stream:
            stream.write('[broken')
        with self.assertRaisesRegex(registry.GitRefuses, 'Git does not read .*`git status` in it says why'):
            registry.confirmed_place(self.repo)

    def test_a_root_that_becomes_a_pointer_after_the_preview_is_not_applied(self):
        private, swapped = (self.repository(self.user / 'projects' / name) for name in ('private', 'swapped'))
        preview = registry.plan_setup(self.home, [swapped])
        shutil.rmtree(swapped / '.git')
        (swapped / '.git').write_text(f'gitdir: {private}/.git\n')
        with self.assertRaisesRegex(registry.RegistryError, 'does not name it back'):
            registry.apply(self.home, preview, preview['previewDigest'])
        self.assertFalse(self.home.exists())

    def test_a_linked_worktree_a_submodule_and_a_bare_repository_show_where_their_git_data_is(self):
        linked = self.worktree('linked')
        inner = self.repository(self.user / 'projects' / 'inner')
        git('-C', self.repo, 'submodule', '--quiet', 'add', inner, 'module')
        for root, where in ((linked, self.repo / '.git'), (self.repo / 'module', self.repo / '.git' / 'modules' / 'module')):
            with self.subTest(root=root):
                code, output, err = self.setup('--source-root', root)
                self.assertEqual(code, 0, err)
                [line] = [effect for effect in output['effects'] if 'Git data' in effect]
                self.assertIn(f'of {root} from {where},', line)
                applied = self.setup('--source-root', root, '--apply', '--preview-digest', output['previewDigest'])
                self.assertEqual(applied[0], 0, applied[2])
        self.assertFalse([effect for effect in self.setup('--source-root', self.repo)[1]['effects'] if 'Git data' in effect])
        bare = self.user / 'projects' / 'bare.git'
        git('clone', '-q', '--bare', self.repo, bare)
        one = self.worktree('one', bare)
        code, output, err = self.register('--yes', repository=one)
        self.assertEqual((code, output['sourceRoot']), (0, str(one)), err)
        self.assertIn(f'Its Git data is outside that directory: {bare}', err)  # --yes does not hide it
        self.assertNotIn('Its Git data', self.register('--dry-run')[2])

    def test_a_separate_git_directory_is_refused_until_its_owner_names_the_checkout(self):
        apart, data = self.user / 'projects' / 'apart', self.user / 'projects' / 'apart-data'
        git('init', '-q', '--separate-git-dir', data, apart)
        git('-C', apart, 'commit', '-q', '--allow-empty', '-m', 'first')
        err = self.refused('does not name it back', 'git config core.worktree', repository=apart)
        self.assertIn('Only if you made it yourself', err)
        self.assertEqual(self.setup('--source-root', apart)[0], 2)
        git('-C', apart, 'config', 'core.worktree', apart)
        code, output, err = self.register('--yes', repository=apart)
        self.assertEqual((code, output['status']), (0, 'registered'), err)
        self.assertIn(f'Its Git data is outside that directory: {data}', err)

    def test_each_refusal_names_the_remedy_of_its_own_case_or_none(self):
        """`git config core.worktree`, run in a moved worktree, writes into the configuration of the main checkout."""
        first, moved = self.worktree('first'), self.user / 'projects' / 'moved'
        first.rename(moved)
        for err in (self.refused('does not name it back', 'git worktree repair', repository=moved),
                    self.setup('--source-root', self.repo, '--worktree-root', moved)[2]):
            self.assertIn('Only if it is a worktree that you moved yourself', err)
            self.assertNotIn('core.worktree', err)
        git('-C', moved, 'worktree', 'repair')
        self.assertEqual(self.register('--dry-run', repository=moved)[0], 0)
        private = self.repository(self.user / 'projects' / 'private')
        borrower = self.user / 'projects' / 'borrower'
        git('clone', '-q', '--shared', private, borrower)
        err = self.refused('borrows the objects of another place', 'git repack -a -d', repository=borrower)
        self.assertNotIn('core.worktree', err)
        self.assertNotIn('worktree repair', err)
        self.assertEqual(self.setup('--source-root', borrower)[0], 2)
        # No command helps for links and for `commondir`, so none is printed.
        linked, common = (self.repository(self.user / 'projects' / name) for name in ('linked', 'common'))
        shutil.rmtree(linked / '.git' / 'refs' / 'heads')
        (linked / '.git' / 'refs' / 'heads').symlink_to(private / '.git' / 'refs' / 'heads')
        (common / '.git' / 'commondir').write_text(f'{private}/.git\n')
        whole = self.user / 'projects' / 'whole'
        whole.mkdir()
        (whole / '.git').symlink_to(private / '.git')
        for root, reason in ((linked, 'links to the Git data'), (common, 'commondir'), (whole, 'a link or a special file')):
            with self.subTest(root=root.name):
                code, output, err = self.setup('--source-root', self.repo, '--worktree-root', root)
                self.assertEqual((code, output), (2, None))
                self.assertIn(reason, err)
                for word in ('Only if', 'core.worktree', 'worktree repair', 'repack'):
                    self.assertNotIn(word, err)
        self.assertFalse(self.home.exists())

    def test_no_answer_writes_a_character_that_the_terminal_obeys(self):
        plain = self.user / 'projects' / 'a\x1b[2Jb\x9b2Jc\u202ed\nnext: rm'
        plain.mkdir()
        for argv in (('register', '--repository', plain), ('register', '--repository', self.repository(plain / 'repo'))):
            code, output, errors = self.run_cli(*argv)
            self.assertEqual((code, output), (2, None))
            self.assertIn('a\\u001b[2Jb\\u009b2Jc\\u202ed\\nnext: rm', errors)
            self.assertTrue(errors.removesuffix('\n').isprintable(), errors)
        out = io.StringIO()
        with redirect_stdout(out):
            main(['plugin', 'discover', '--home', str(self.home), '--search-root', str(plain)])
        self.assertTrue(out.getvalue().replace('\n', '').isprintable())
        self.assertEqual(json.loads(out.getvalue())['candidates'][0]['sourceRoot'], str(plain / 'repo'))

    def test_the_data_directory_is_shown_without_a_character_that_the_terminal_obeys(self):
        home = self.user / 'a\x1b[2Jb'
        for argv, answer in ((('register', '--repository', self.repo), 'y\n'), (('delete-data', '--dry-run'), '')):
            with self.subTest(argv[0]):
                code, output, errors = self.run_cli(*argv, '--home', home, answer=answer)
                self.assertEqual(code, 0, errors)
                self.assertIn('a\\u001b[2Jb/registry.json', errors)
                self.assertTrue(errors.replace('\n', '').isprintable(), errors)

    def test_a_registry_from_before_keeps_every_row(self):
        """No row is dropped or quarantined on update: a root is judged when it is used, and judged again each time."""
        private = self.repository(self.user / 'projects' / 'private')
        linked = self.worktree('linked')
        swapped = self.repository(self.user / 'projects' / 'swapped')
        for root in (self.repo, linked, swapped):
            preview = registry.plan_setup(self.home, [root])
            registry.apply(self.home, preview, preview['previewDigest'])
        shutil.rmtree(swapped / '.git')
        (swapped / '.git').write_text(f'gitdir: {private}/.git\n')
        found = registry.inspect_registry(self.home)
        self.assertEqual(found['quarantined'], [])
        self.assertEqual(set(self.rows()), {str(self.repo), str(linked), str(swapped)})
        status = PluginRouter(self.home).status()
        self.assertEqual((status['status'], len(status['workspaces']), status['unavailableWorkspaces']), ('configured', 3, []))
        # Another change of the registry is not blocked by the row that is refused when it is used.
        preview = registry.plan_setup(self.home, [], telemetry='local')
        self.assertEqual(registry.apply(self.home, preview, preview['previewDigest'])['status'], 'configured')


if __name__ == '__main__':
    unittest.main()
