# SPDX-License-Identifier: AGPL-3.0-only
"""`plugin hook-check` for H1 and H2 (SPEC-094 T004): what it reads, starts, writes and prints.

Every run is a process of its own. `DRIVER` starts the real command with an audit hook that logs each file open,
process start and socket, and with a stand-in for the check; the real checks have their own modules, which use `Base`
with the stand-in `none`. `git` is a script that logs its directory, arguments and Git variables and then runs the real
one. Reads that `git` itself makes are not traced; that it changes nothing is tested by comparing the repository before
and after. Where `git` reads from is decided before it starts: the tests with a `.git` file that names another place
require that nothing starts unless the Git data is inside a root of the same workspace.
"""
import ast
import json
import os
from pathlib import Path
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
import unittest

from agent_braid import plugin_hook_check, plugin_notices as notices, plugin_registry as registry
from tests.test_plugin_register import git, tree

ROOT = Path(plugin_hook_check.__file__).resolve().parents[1]
NOTICE = 'Agent Braid notice (experimental, advisory). Branch tip commit: {tip}.'
DRIVER = r'''
import json, os, secrets, signal, stat, subprocess, sys, time
trace, stand_in, handler, *rest = sys.argv[1:]
sys.path.insert(0, os.environ.pop('TEST_ROOT'))
from agent_braid import plugin_hook_check as hook, plugin_notices as notices
from agent_braid.cli import main
sink = os.open(trace, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)

def audit(event, args):
    if event == 'open' and args[0] != trace:
        row = [event, os.fsdecode(args[0]) if isinstance(args[0], (str, bytes)) else args[0], args[2]]
    elif event in ('os.listdir', 'os.scandir'):
        row = ['list', os.fsdecode(args[0]) if isinstance(args[0], (str, bytes)) else args[0]]
    elif event == 'subprocess.Popen':
        row = [event, [os.fsdecode(a) for a in args[1]], args[2] or os.getcwd()]
    elif event.startswith('socket.'):
        row = [event]
    else:
        return
    os.write(sink, json.dumps(row).encode() + b'\n')

def merge(workspace):
    head = workspace.git('rev-parse', 'HEAD').decode().strip()
    tips = [tip for tip in workspace.git('for-each-ref', '--format=%(objectname)').decode().split() if tip != head]
    with workspace.textual_merge() as merger:
        result = merger.merge(head, tips[0])
        info = os.stat(merger.scratch.parent.parent)
        os.write(sink, json.dumps(['mode', str(merger.scratch), stat.S_IMODE(info.st_mode)]).encode() + b'\n')
    if result['status'] == 'conflict':
        return notices.CONFLICT, TEXT.format(tip=tips[0][:12])
    return (notices.SHARED, None) if result['status'] == 'clean' else None

def ready(workspace):
    os.write(sink, json.dumps(['ready', os.environ['TMPDIR']]).encode() + b'\n')

def slow_git(workspace):
    ready(workspace)
    workspace.git('cat-file', '--batch')

def hang(workspace):
    ready(workspace)
    time.sleep(30)

def late(workspace):
    os.kill(os.getpid(), signal.SIGTERM)  # the signal comes when the result is there
    return notices.CONFLICT, TEXT.format(tip='0' * 12)

def broken(workspace):
    raise RuntimeError(str(workspace.fields))

TEXT = os.environ.pop('TEST_TEXT')
checks = {'merge': merge, 'slow_git': slow_git, 'hang': hang, 'late': late, 'broken': broken, 'none': None,
          'long': lambda _: (notices.CONFLICT, 'a' * 601), 'quote': lambda _: (notices.CONFLICT, 'a "b"')}
if checks[stand_in]:
    hook.CHECKS.update(H1=checks[stand_in], H2=checks[stand_in])
hook.DEADLINE = float(os.environ.pop('TEST_DEADLINE', hook.DEADLINE))
if 'TEST_NAME' in os.environ:
    secrets.token_hex = lambda _size, name=os.environ.pop('TEST_NAME'): name
sys.addaudithook(audit)
sys.exit(main(['plugin', 'hook-check', '--handler', handler, *rest]))
'''


class Base(unittest.TestCase):
    """A registered workspace whose HEAD and branch `side` changed the same line."""

    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.base = Path(temporary.name).resolve()
        self.user, self.temporary, self.bin = (self.base / name for name in ('user', 'tmp', 'bin'))
        for path in (self.user, self.temporary, self.bin):
            path.mkdir()
        self.home = self.user / 'state'
        self.repo = self.repository('w')
        self.git_log = self.base / 'git.log'
        self.fake_git(f'exec {shutil.which("git")} "$@"')
        self.register(self.repo)
        self.runs = 0

    def repository(self, name):
        path = self.user / name
        path.mkdir(parents=True)
        git('init', '-q', '-b', 'main', path)
        for branch, text in (('main', 'base\n'), ('side', 'side\n'), ('main', 'main\n')):
            if text == 'side\n':
                git('-C', path, 'switch', '-q', '-c', 'side')
            elif text == 'main\n':
                git('-C', path, 'switch', '-q', 'main')
            (path / 'file').write_text(text)
            git('-C', path, 'add', 'file')
            git('-C', path, 'commit', '-q', '-m', text.strip())
        return path

    def fake_git(self, body):
        script = self.bin / 'git'
        script.write_text('#!/bin/sh\n'
                          f'printf "%s|%s|%s\\n" "$(pwd -P)" "$*" "${{GIT_DIR-}}" >> {self.git_log}\n{body}\n')
        script.chmod(0o755)

    def register(self, root, worktrees=()):
        preview = registry.plan_setup(self.home, [root], worktree_roots=worktrees)
        registry.apply(self.home, preview, preview['previewDigest'])

    def hostile(self, repo):
        """Configure hooks, drivers and filters in `repo` and for the user; the file returned exists once one ran."""
        marker = self.base / 'ran'
        program = self.base / 'program'
        program.write_text(f'#!/bin/sh\necho "$0" >> {marker}\nexit 1\n')
        program.chmod(0o755)
        hooks = self.base / 'hooks'
        hooks.mkdir()
        for name in ('post-index-change', 'reference-transaction', 'pre-merge-commit', 'post-merge'):
            (hooks / name).symlink_to(program)
        settings = (('core.fsmonitor', program), ('core.hooksPath', hooks), ('merge.mine.driver', program),
                    ('diff.external', program), ('diff.mine.textconv', program), ('filter.mine.smudge', program),
                    ('core.pager', program), ('core.attributesFile', self.base / 'attributes'))
        (self.base / 'attributes').write_text('* merge=mine diff=mine filter=mine\n')
        (repo / '.git' / 'info').mkdir(exist_ok=True)
        (repo / '.git' / 'info' / 'attributes').write_text('* merge=mine diff=mine filter=mine\n')
        for name, value in settings:
            git('-C', repo, 'config', name, value)
            git('config', '--file', self.user / '.gitconfig', name, value)
        return marker

    def input(self, handler='H2', cwd=None, **fields):
        value = {'hook_event_name': 'PreToolUse', 'tool_name': 'Bash', 'tool_input': {'command': 'git merge side'}}
        if handler == 'H1':
            value = {'hook_event_name': 'Stop', 'stop_hook_active': False, 'background_tasks': []}
        return {**value, 'session_id': 's', 'cwd': str(cwd or self.repo), **fields}

    def unread(self):
        """Fields that no check may read, each with `unread-` in its value. The transcript is a real file."""
        transcript = self.base / 'unread-transcript.jsonl'
        transcript.write_text('unread-content')
        return {'transcript_path': str(transcript), 'session_id': 'unread-session', 'last_assistant_message': 'unread-message',
                'tool_response': 'unread-response', 'prompt': 'unread-prompt', 'user_prompt': 'unread-prompt'}

    def start(self, handler='H2', stand_in='merge', where=None, **environment):
        self.runs += 1
        self.trace_file = self.base / f'trace-{self.runs}'
        self.git_log.write_text('')
        env = {'PATH': f'{self.bin}:{os.environ["PATH"]}', 'HOME': str(self.user), 'TMPDIR': str(self.temporary),
               'AGENT_BRAID_HOME': str(self.home), 'TEST_ROOT': str(ROOT), 'TEST_TEXT': NOTICE,
               **{key: str(value) for key, value in environment.items()}}
        return subprocess.Popen([sys.executable, '-I', '-B', '-c', DRIVER, str(self.trace_file), stand_in, handler],
                                stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env,
                                cwd=where or self.base)

    def hook(self, handler='H2', stand_in='merge', value=None, where=None, **environment):
        raw = value if isinstance(value, bytes) else json.dumps(value or self.input(handler)).encode()
        process = self.start(handler, stand_in, where, **environment)
        out, err = process.communicate(raw, timeout=20)
        self.assertEqual((process.returncode, err), (0, b''))
        self.assertTrue(out.endswith(b'\n') and out.count(b'\n') == 1, out)
        return out.decode()[:-1]

    def trace(self, event):
        return [row for row in map(json.loads, self.trace_file.read_text().splitlines()) if row[0] == event]

    def written(self):
        flags = os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND
        # A number is a descriptor that is open already, such as the pipe to `git`; a file has its own row.
        return {row[1] for row in self.trace('open') if row[2] & flags and isinstance(row[1], str)}

    def wait_ready(self):
        limit = time.monotonic() + 15
        while time.monotonic() < limit:
            if self.trace_file.exists() and self.trace('ready'):
                return Path(self.trace('ready')[0][1])
            time.sleep(0.01)
        self.fail('the check did not start')

    def lines(self):
        """The new record lines, as handler, mode, decision, would-decision and code."""
        log = self.home / 'notify' / notices.LOG
        found = []
        for line in log.read_text().splitlines() if log.exists() else ():
            self.assertRegex(line, f'^(?:{notices.RECORD.pattern})$')
            found.append(' '.join(line.split(' ')[5:]))
        shutil.rmtree(self.home / 'notify', ignore_errors=True)
        return found


class OutputTests(Base):
    def test_a_result_that_comes_with_the_stop_signal_is_a_timeout(self):
        self.assertEqual(self.hook(stand_in='late'), '{}')
        self.assertEqual(self.lines(), ['H2 warn no-opinion none guard-error:timeout'])

    def test_only_h2_in_warn_prints_the_notice(self):
        tip = subprocess.run(['git', '-C', self.repo, 'rev-parse', 'side'], capture_output=True, text=True).stdout[:12]
        notice = ('{"hookSpecificOutput":{"hookEventName":"PreToolUse","additionalContext":"'
                  + NOTICE.format(tip=tip) + '"}}')
        for handler, mode, output, line in (
                ('H2', None, notice, 'H2 warn additionalContext would-warn textual-conflict'),
                ('H2', 'warn', notice, 'H2 warn additionalContext would-warn textual-conflict'),
                ('H2', 'audit', '{}', 'H2 audit no-opinion would-warn textual-conflict'),
                ('H1', 'warn', '{}', 'H1 warn no-opinion would-warn textual-conflict'),
                ('H1', 'audit', '{}', 'H1 audit no-opinion would-warn textual-conflict')):
            with self.subTest(handler=handler, mode=mode):
                if mode:
                    notices.store(self.home, 'mode', mode)
                self.assertEqual(self.hook(handler), output)
                self.assertEqual(self.lines(), [line])

    def test_off_and_a_bad_mode_file_do_nothing(self):
        for content in ('off\n', 'WARN\n', 'warn audit\n', '', 'unreadable', 'directory', 'link'):
            with self.subTest(content):
                directory = self.home / 'notify'
                directory.mkdir(mode=0o700)
                path = directory / 'mode'
                if content == 'directory':
                    path.mkdir()
                elif content == 'link':
                    (self.user / 'warn').write_text('warn\n')
                    path.symlink_to(self.user / 'warn')
                else:
                    path.write_text(content)
                    path.chmod(0o000 if content == 'unreadable' else 0o600)
                for handler in ('H1', 'H2'):
                    self.assertEqual(self.hook(handler), '{}')
                    self.assertEqual(self.hook(handler, value=b'not json'), '{}')
                    self.assertEqual(self.git_log.read_text(), '')
                self.assertEqual([entry.name for entry in directory.iterdir()], ['mode'])
                shutil.rmtree(directory)

    def test_a_clean_merge_is_recorded_and_not_sent(self):
        git('-C', self.repo, 'merge', '-q', '-s', 'ours', 'side')
        for handler in ('H1', 'H2'):
            self.assertEqual(self.hook(handler), '{}')
            self.assertEqual(self.lines(), [f'{handler} warn no-opinion none shared-files-clean-merge'])

    def test_every_failure_is_silent_and_has_one_line(self):
        deep = b'[' * 200_000
        for handler, stand_in, value, code in (
                ('H1', 'merge', b'', 'malformed-input'), ('H2', 'merge', b'\xff', 'malformed-input'),
                ('H2', 'merge', b'[]', 'malformed-input'), ('H2', 'merge', deep, 'malformed-input'),
                ('H1', 'merge', self.input('H2'), 'malformed-input'), ('H2', 'merge', self.input('H1'), 'malformed-input'),
                ('H2', 'merge', self.input(cwd=None, tool_input={'command': 1}), 'malformed-input'),
                ('H2', 'merge', self.input(tool_name='Edit'), 'malformed-input'),
                ('H2', 'merge', {**self.input(), 'cwd': None}, 'malformed-input'),
                ('H2', 'merge', b' ' * (1024 * 1024 + 1), 'over-bound'),
                ('H2', 'broken', None, 'internal'), ('H2', 'long', None, 'internal'), ('H2', 'quote', None, 'internal')):
            with self.subTest(handler=handler, stand_in=stand_in, value=repr(value)[:40]):
                self.assertEqual(self.hook(handler, stand_in, value), '{}')
                self.assertEqual(self.lines(), [f'{handler} warn no-opinion none guard-error:{code}'])

    def test_an_unreadable_registry_and_a_missing_git(self):
        path = self.home / 'registry.json'
        good = path.read_bytes()
        for content in (b'{', b'{"schema":"other"}', b'{"schema":"agent-braid-plugin-registry/v0.1","workspaces":[]}'):
            path.write_bytes(content)
            self.assertEqual(self.hook(), '{}')
            self.assertEqual(self.lines(), ['H2 warn no-opinion none guard-error:registry-unreadable'])
        path.write_bytes(good)
        path.chmod(0o000)
        self.assertEqual(self.hook(), '{}')
        self.assertEqual(self.lines(), ['H2 warn no-opinion none guard-error:registry-unreadable'])
        path.chmod(0o600)
        self.assertEqual(self.hook(PATH=self.temporary), '{}')
        self.assertEqual(self.lines(), ['H2 warn no-opinion none guard-error:git-unavailable'])
        self.fake_git('exit 3')
        self.assertEqual(self.hook(), '{}')
        self.assertEqual(self.lines(), ['H2 warn no-opinion none guard-error:git-unavailable'])

    def test_a_git_before_2_31_is_as_good_as_none(self):
        """It would not read GIT_CONFIG_COUNT, so the monitor and the hooks of the repository could start."""
        marker = self.hostile(self.repo)
        marker.unlink(missing_ok=True)
        self.fake_git(f'case "$*" in *version) echo git version 2.30.9; exit;; esac\nunset GIT_CONFIG_COUNT\n'
                      f'exec {shutil.which("git")} "$@"')
        for handler in ('H1', 'H2'):
            self.assertEqual(self.hook(handler, 'none'), '{}')
            self.assertEqual(self.lines(), [f'{handler} warn no-opinion none guard-error:git-unavailable'])
            asked, = [line.split('|')[1] for line in self.git_log.read_text().splitlines()]
            self.assertRegex(asked, rf'^-C {re.escape(str(self.temporary))}/\S+ version$')
        self.assertFalse(marker.exists())

    def test_a_notice_that_cannot_be_recorded_is_not_sent(self):
        directory = self.home / 'notify'
        for mode in (0o500, 0o755):  # not writable; not private
            directory.mkdir()
            directory.chmod(mode)
            self.assertEqual(self.hook(), '{}')
            self.assertEqual(list(directory.iterdir()), [])
            directory.rmdir()
        (directory / notices.LOG).mkdir(parents=True)
        directory.chmod(0o700)
        self.assertEqual(self.hook(), '{}')

    def test_a_data_directory_that_is_not_private_gets_no_record(self):
        for mode in (0o755, 0o777):
            self.home.chmod(mode)
            before = sorted(self.home.rglob('*'))
            for handler in ('H1', 'H2'):
                self.assertEqual(self.hook(handler), '{}')
            self.assertEqual(sorted(self.home.rglob('*')), before)
            self.assertNotIn(self.home / 'notify', before)
        self.home.chmod(0o700)
        self.assertNotEqual(self.hook(), '{}')

    def test_a_handler_that_is_unknown_or_missing_is_silent(self):
        for arguments in (['--handler', 'H7'], ['--handler', ''], ['--handler', '\x1b[2J'], ['--handler'], []):
            with self.subTest(arguments):
                result = subprocess.run([sys.executable, '-m', 'agent_braid', 'plugin', 'hook-check', *arguments], cwd=ROOT,
                                        input=json.dumps(self.input()).encode(), capture_output=True,
                                        env={**os.environ, 'HOME': str(self.user), 'AGENT_BRAID_HOME': str(self.home),
                                             'TMPDIR': str(self.temporary)})
                self.assertEqual((result.returncode, result.stdout, result.stderr), (0, b'{}\n', b''))
                self.assertEqual(self.lines(), [])  # a line names its handler

    def test_the_source_has_no_other_output_member(self):
        names = {node.value for node in ast.walk(ast.parse(Path(plugin_hook_check.__file__).read_text()))
                 if isinstance(node, ast.Constant) and isinstance(node.value, str)}
        self.assertFalse(names & {'ask', 'deny', 'allow', 'defer', 'decision', 'continue', 'stopReason', 'suppressOutput',
                                  'reason', 'updatedInput', 'systemMessage', 'permissionDecision'})


class WorkspaceTests(Base):
    def test_only_a_registered_root_that_holds_the_cwd_is_read(self):
        (self.repo / 'a' / 'b').mkdir(parents=True)
        registered, unregistered = self.user / 'registered', self.repo / '.claude' / 'worktrees' / 'x'
        for path in (registered, unregistered):
            git('-C', self.repo, 'worktree', 'add', '-q', '--detach', path)
        nested, other = self.repository('w/nested'), self.repository('other')
        git('-C', self.repo, 'submodule', '--quiet', 'add', other, 'module')
        (nested / 'deep').mkdir()
        link = self.user / 'link'
        link.symlink_to(self.repo)
        self.register(self.repo, [registered])
        for cwd, root in ((self.repo, self.repo), (self.repo / 'a' / 'b', self.repo), (registered, registered)):
            for handler in ('H1', 'H2'):
                with self.subTest(cwd=cwd, handler=handler):
                    output = self.hook(handler, value=self.input(handler, cwd), where=cwd)
                    self.assertEqual('additionalContext' in output, handler == 'H2')
                    self.assertEqual(len(self.lines()), 1)
                    started = self.trace('subprocess.Popen')
                    self.assertTrue(started)
                    self.assertEqual({row[2] for row in started}, {str(root)})
                    self.assertEqual({line.split('|')[0] for line in self.git_log.read_text().splitlines()}, {str(root)})
                    if cwd != root:
                        self.assertNotIn(str(cwd), json.dumps(started))
        gone = self.repo / 'gone'
        outside = (other, link, link / 'a', self.user, gone, unregistered, nested, nested / 'deep', self.repo / 'module',
                   self.repo / 'file', f'{self.repo}/', f'{self.repo}/a/..', 'w', '', '\0', '\ud800', '/')
        for cwd in outside:
            with self.subTest(cwd=str(cwd)):
                where = cwd if isinstance(cwd, Path) and cwd.is_dir() else None
                self.assertEqual(self.hook(value={**self.input(), 'cwd': str(cwd)}, where=where), '{}')
                self.assertEqual((self.trace('subprocess.Popen'), self.git_log.read_text(), self.lines()), ([], '', []))
                self.assertFalse([row for row in self.trace('open') if str(row[1]).startswith(
                    (str(self.repo), str(other), str(link)))])

    def point(self, root, target):
        """Make the registered `root` a directory whose `.git` file names `target`, as after a swap or an old registration."""
        shutil.rmtree(root / '.git')
        (root / '.git').write_text(f'gitdir: {target}\n')

    def silent(self, cwd, *closed):
        for handler in ('H1', 'H2'):
            with self.subTest(cwd=str(cwd), handler=handler):
                self.assertEqual(self.hook(handler, value=self.input(handler, cwd), where=cwd), '{}')
                self.assertEqual((self.trace('subprocess.Popen'), self.git_log.read_text(), self.lines()), ([], '', []))
                self.assertFalse([row for row in self.trace('open') + self.trace('list')
                                  if str(row[1]).startswith(tuple(f'{path}' for path in closed))])

    def test_a_registered_root_whose_git_file_names_another_repository_is_not_read(self):
        """Git would follow the file and read the refs and objects of a repository that nobody registered."""
        private = self.repository('private')
        git('-C', private, 'worktree', 'add', '-q', '--detach', self.user / 'private-linked')
        for name, target in (('repository', private / '.git'), ('entry', private / '.git' / 'worktrees' / 'private-linked')):
            pointer = self.repository(f'pointer-{name}')
            self.register(pointer)
            self.point(pointer, target)
            self.assertIn(str(pointer), registry.registered_roots(self.home)[0])  # the row is still there
            self.silent(pointer, private)
        borrowed = self.repository('borrowed')
        self.register(borrowed)
        (borrowed / '.git' / 'commondir').write_text(f'{private}/.git\n')
        self.silent(borrowed, private)
        whole = self.repository('whole')
        self.register(whole)
        shutil.rmtree(whole / '.git')
        (whole / '.git').symlink_to(private / '.git')
        self.silent(whole, private)
        # A `.git` directory of the root itself that borrows: objects by `alternates`, refs by a link below `refs`.
        objects, refs, linked = self.repository('objects'), self.repository('refs'), self.user / 'objects-linked'
        git('-C', objects, 'worktree', 'add', '-q', '--detach', linked)
        self.register(objects, [linked])
        self.register(refs)
        (objects / '.git' / 'objects' / 'info').mkdir(exist_ok=True)
        (objects / '.git' / 'objects' / 'info' / 'alternates').write_text(f'{private}/.git/objects\n')
        shutil.rmtree(refs / '.git' / 'refs' / 'heads')
        (refs / '.git' / 'refs' / 'heads').symlink_to(private / '.git' / 'refs' / 'heads')
        for root in (objects, linked, refs):
            self.silent(root, private)
        # The configuration of the repository can name the refs of another one; its linked worktree reads them too.
        named, beside = self.repository('named'), self.user / 'named-linked'
        git('-C', named, 'worktree', 'add', '-q', '--detach', beside)
        self.register(named, [beside])
        with (named / '.git' / 'config').open('a') as stream:
            stream.write(f'[extensions]\n\trefStorage = files://{private}/.git\n')
        for root in (named, beside):
            self.silent(root, private)

    def test_a_root_where_git_reads_another_repository_is_silent(self):
        """The `.git` directory is there and names nothing, and Git does not take it for one: it looks further by itself."""
        outer = self.repository('outer')
        inside, bare = outer / 'inside', self.repository('bare-like')
        git('init', '-q', '-b', 'main', inside)
        git('-C', inside, 'commit', '-q', '--allow-empty', '-m', 'first')
        for root in (inside, bare):
            self.register(root)
            shutil.rmtree(root / '.git')
            (root / '.git').mkdir()
        (bare / 'HEAD').write_text('ref: refs/heads/main\n')  # the root itself as a bare repository that shares `outer`
        (bare / 'commondir').write_text(f'{outer}/.git\n')
        asked = '-C {0} rev-parse --show-toplevel --git-common-dir|'
        for root, record in ((inside, []), (bare, ['guard-error:git-unavailable'])):
            for handler in ('H1', 'H2'):
                with self.subTest(root=root.name, handler=handler):
                    self.assertEqual(self.hook(handler, 'none', value=self.input(handler, root), where=root), '{}')
                    version, *rest = [line.split('|', 1)[1] for line in self.git_log.read_text().splitlines()]
                    self.assertRegex(version, rf'^-C {re.escape(str(self.temporary))}/\S+ version\|$')
                    self.assertEqual(rest, [asked.format(root)])
                    self.assertEqual([line.split()[-1] for line in self.lines()], record)

    def test_a_root_whose_path_has_a_colon_is_read(self):
        root = self.repository('with:colon')
        self.register(root)
        self.assertIn('additionalContext', self.hook('H2', 'none', value=self.input('H2', root), where=root))

    def test_a_linked_worktree_is_read_only_with_its_main_checkout_in_the_same_workspace(self):
        together, alone = self.user / 'together', self.user / 'alone'
        lone = self.repository('lone')
        git('-C', self.repo, 'worktree', 'add', '-q', '--detach', together)
        git('-C', lone, 'worktree', 'add', '-q', '--detach', alone)
        module = self.repository('module-source')
        git('-C', self.repo, 'submodule', '--quiet', 'add', module, 'module')
        self.register(self.repo, [together])
        self.register(alone)  # the main checkout `lone` is in no workspace
        self.register(self.repo / 'module')
        for handler in ('H1', 'H2'):
            output = self.hook(handler, value=self.input(handler, together), where=together)
            self.assertEqual('additionalContext' in output, handler == 'H2')
            self.assertEqual(len(self.lines()), 1)
        self.silent(alone, lone)
        self.silent(self.repo / 'module', self.repo / '.git' / 'modules')
        # Registered in another workspace is not enough: the worktree of `lone` stays silent beside `w`.
        self.register(self.repo, [together, alone])
        self.silent(alone, lone)
        self.register(lone, [alone])
        self.assertIn('additionalContext', self.hook(value=self.input('H2', alone), where=alone))
        self.lines()

    def test_a_run_changes_nothing_but_the_record(self):
        notices.store(self.home, 'mode', 'warn')
        before = tree(self.repo), {k: v for k, v in tree(self.home).items() if not k.startswith('notify')}
        for handler in ('H1', 'H2'):
            self.hook(handler)
            after = tree(self.repo), {k: v for k, v in tree(self.home).items() if not k.startswith('notify')}
            self.assertEqual(after, before)
            [(_, scratch, mode)] = self.trace('mode')
            self.assertEqual(mode, 0o700)
            directory = Path(scratch).relative_to(self.temporary).parts[0]
            self.assertRegex(directory, f'^{re.escape(notices.TEMPORARY_PREFIX)}[0-9a-f]{{16}}$')
            self.assertEqual(list(self.temporary.iterdir()), [])
            allowed = (str(self.temporary / directory) + '/', str(self.home / 'notify' / notices.LOG))
            self.assertTrue(self.written())
            self.assertFalse([path for path in self.written() - {os.devnull} if not str(path).startswith(allowed)])
        self.assertEqual(set(tree(self.home / 'notify')), {'mode', notices.LOG, notices.STARTED})

    def test_the_mode_file_is_not_a_field_of_the_input(self):
        notices.store(self.home, 'mode', 'audit')
        path = self.home / 'notify' / 'mode'
        value = self.input(mode='warn', notices=str(path), tool_input={'command': f'git merge {path}', 'mode': 'warn'})
        self.assertEqual(self.hook(value=value), '{}')
        self.assertEqual(path.read_text(), 'audit\n')

    def test_the_repository_and_the_user_cannot_run_a_program(self):
        marker = self.hostile(self.repo)
        self.assertIn('additionalContext', self.hook())
        self.assertFalse(marker.exists())

    def test_an_inherited_git_dir_is_not_used(self):
        other = self.repository('other')
        git('-C', other, 'switch', '-q', 'side')
        for name in ('GIT_DIR', 'GIT_COMMON_DIR', 'GIT_OBJECT_DIRECTORY', 'GIT_INDEX_FILE', 'GIT_WORK_TREE',
                     'GIT_REFERENCE_BACKEND'):
            with self.subTest(name):
                # The command of the model would obey it, so H2 has nothing to say about the registered root.
                self.assertEqual((self.hook(**{name: other / '.git'}), self.git_log.read_text(), self.lines()), ('{}', '', []))
                self.hook('H1', **{name: other / '.git'})
                self.assertEqual(self.lines(), ['H1 warn no-opinion would-warn textual-conflict'])
                log = self.git_log.read_text()
                self.assertTrue(log)
                self.assertNotIn(str(other), log)

    def test_only_the_closed_fields_are_read_and_nothing_is_kept(self):
        for handler, stand_in in (('H1', 'merge'), ('H2', 'merge'), ('H2', 'broken')):
            value = self.input(handler, **self.unread())
            if handler == 'H2':
                value['tool_input']['command'] = 'git merge unread-command'
            output = self.hook(handler, stand_in, value)
            kept = ''.join(path.read_text() for path in (self.home / 'notify').iterdir())
            self.assertNotIn('unread-', output + kept + self.git_log.read_text() + self.trace_file.read_text())
            self.assertEqual(self.trace('open')[0][0], 'open')
            self.assertEqual([row for row in self.trace_file.read_text().splitlines() if '"socket.' in row], [])
            self.assertEqual({Path(row[1][0]).name for row in self.trace('subprocess.Popen')} - {'git'}, set())
            self.lines()

    def test_the_end_of_turn_check_does_not_run_in_a_continuation_or_a_subagent(self):
        for fields in ({'stop_hook_active': True}, {'stop_hook_active': 'yes'}, {'agent_id': 'a'}, {'agent_id': None}):
            self.assertEqual(self.hook('H1', value=self.input('H1', **fields)), '{}')
            self.assertEqual((self.git_log.read_text(), self.lines()), ('', []))


class TimeTests(Base):
    def sleepers(self):
        found = subprocess.run(['pgrep', '-f', str(self.base / 'sleeping')], capture_output=True, text=True).stdout
        return [int(pid) for pid in found.split()]

    def kill_sleepers(self):
        for pid in self.sleepers():
            os.kill(pid, signal.SIGKILL)

    def finish(self, process):
        """The output and the seconds until the end. A run that does not end by itself is killed and fails."""
        began = time.monotonic()
        limit = threading.Timer(10, process.kill)
        limit.start()
        output = process.stdout.read()
        process.wait()
        limit.cancel()
        elapsed = time.monotonic() - began
        self.assertEqual((output, process.stderr.read(), process.returncode), (b'{}\n', b'', 0))
        self.assertEqual(self.lines(), ['H2 warn no-opinion none guard-error:timeout'])
        self.assertEqual(self.sleepers(), [])
        return elapsed

    def started(self, stand_in):
        process = self.start(stand_in=stand_in)
        for stream in (process.stdin, process.stdout, process.stderr):
            self.addCleanup(stream.close)
        self.addCleanup(process.kill)
        process.stdin.write(json.dumps(self.input()).encode())
        process.stdin.close()
        directory = self.wait_ready()
        self.assertTrue(directory.is_dir())
        return process, directory

    def sleeping_git(self):
        """`git cat-file` ignores TERM and sleeps in a program whose path is in this test's directory."""
        program = self.base / 'sleeping'
        program.write_text('#!/bin/sh\ntrap "" TERM\nwhile :; do sleep 1; done\n')
        program.chmod(0o755)
        self.addCleanup(self.kill_sleepers)
        self.fake_git(f'case "$*" in *cat-file*) exec {program};; *) exec {shutil.which("git")} "$@";; esac')

    def test_the_deadline_stops_git_and_removes_the_directory(self):
        self.sleeping_git()
        for stand_in, limit in (('slow_git', 2.0), ('hang', 2.5)):
            with self.subTest(stand_in):
                process, directory = self.started(stand_in)
                elapsed = self.finish(process)
                self.assertGreater(elapsed, 1)
                self.assertLess(elapsed, limit + 1)
                self.assertFalse(directory.exists())

    def test_a_signal_ends_the_run_in_the_same_way(self):
        """Also when it is repeated: the second one must not end the run before `git` has stopped."""
        self.sleeping_git()
        for number in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP):
            for stand_in, times in (('slow_git', 1), ('slow_git', 5), ('hang', 1)):
                with self.subTest(number=number, stand_in=stand_in, times=times):
                    process, directory = self.started(stand_in)
                    limit = time.monotonic() + 1
                    while stand_in == 'slow_git' and not self.sleepers() and time.monotonic() < limit:
                        time.sleep(0.01)
                    for _ in range(times):
                        if process.poll() is None:
                            process.send_signal(number)
                        time.sleep(0.001)
                    self.assertLess(self.finish(process), 1.5)
                    self.assertFalse(directory.exists())

    def test_an_input_that_never_ends_is_a_timeout(self):
        process = self.start()
        for stream in (process.stdin, process.stdout, process.stderr):
            self.addCleanup(stream.close)
        process.stdin.write(b'{')
        process.stdin.flush()
        self.finish(process)


class TemporaryTests(Base):
    def leftover(self, name, *, mode=0o700, age=700, parent=None):
        path = (parent or self.temporary) / f'{notices.TEMPORARY_PREFIX}{name}'
        path.mkdir()
        (path / 'content').write_text('x')
        path.chmod(mode)
        os.utime(path, (time.time() - age,) * 2)
        return path

    def test_an_existing_name_and_a_place_inside_a_workspace_are_refused(self):
        taken = self.temporary / f'{notices.TEMPORARY_PREFIX}taken'
        for make in (lambda: taken.mkdir(mode=0o700), lambda: taken.symlink_to(self.user)):
            make()
            self.assertEqual(self.hook(TEST_NAME='taken'), '{}')
            self.assertEqual(self.lines(), ['H2 warn no-opinion none guard-error:internal'])
            self.assertEqual(self.git_log.read_text(), '')
            self.assertTrue(os.path.lexists(taken))
            taken.unlink() if taken.is_symlink() else taken.rmdir()
        inside = self.repo / 'tmp'
        inside.mkdir()
        self.assertEqual(self.hook(TMPDIR=inside), '{}')
        self.assertEqual(self.lines(), ['H2 warn no-opinion none guard-error:internal'])
        self.assertEqual(list(inside.iterdir()), [])

    def test_a_run_sweeps_only_old_private_directories_of_the_user(self):
        old = self.leftover('old')
        young, open_mode = self.leftover('young', age=500), self.leftover('mode', mode=0o755)
        target = self.user / 'target'
        target.mkdir(mode=0o700)
        os.utime(target, (time.time() - 700,) * 2)
        link = self.temporary / f'{notices.TEMPORARY_PREFIX}link'
        link.symlink_to(target)
        unrelated = self.temporary / 'agent-braid-other'
        unrelated.mkdir(mode=0o700)
        os.utime(unrelated, (0, 0))
        notices.store(self.home, 'mode', 'off')
        self.hook()
        self.assertTrue(old.exists())
        notices.store(self.home, 'mode', 'audit')
        self.hook(value=self.input(cwd=self.user))  # also when nothing is checked
        self.assertFalse(old.exists())
        for path in (young, open_mode, target, link, unrelated):
            self.assertTrue(os.path.lexists(path), path)

    def test_the_sweep_leaves_every_registered_workspace_alone(self):
        """Also one that is missing or unsafe now, and one whose name the environment spells in another way."""
        inside = self.repo / 'tmp'
        worktree = self.user / 'worktree'
        git('-C', self.repo, 'worktree', 'add', '-q', '--detach', worktree)
        unsafe = self.repository('unsafe')
        self.register(self.repo, [worktree])
        self.register(unsafe)
        path = self.home / 'registry.json'
        value = json.loads(path.read_text())
        next(row for row in value['workspaces'] if row['sourceRoot'] == str(unsafe))['resultRoot'] = str(self.base)
        path.write_text(json.dumps(value))
        self.assertEqual(len(registry.inspect_registry(self.home)['quarantined']), 1)
        inside.mkdir()
        places = [self.repo, inside, worktree, unsafe]
        if (self.user / 'W').exists():  # a disk that ignores the case of a name
            places.append(self.user / 'W' / 'tmp')
        for place in places:
            old = self.leftover('old', parent=place)
            for cwd in (self.repo, self.user):
                for handler in ('H1', 'H2'):
                    with self.subTest(place=place, cwd=cwd, handler=handler):
                        before = tree(place)
                        self.assertEqual(self.hook(handler, value=self.input(handler, cwd), TMPDIR=place), '{}')
                        self.assertEqual(tree(place), before)
                        self.assertEqual(self.lines(), [f'{handler} warn no-opinion none guard-error:internal']
                                         if cwd == self.repo else [])
            shutil.rmtree(old)

    def test_the_sweep_leaves_a_directory_that_holds_a_registered_workspace(self):
        around = self.temporary / f'{notices.TEMPORARY_PREFIX}mine'
        self.register(self.repository(around / 'deep' / 'repo'))
        gone = self.temporary / f'{notices.TEMPORARY_PREFIX}gone'
        self.register(self.repository(gone / 'repo'))
        shutil.rmtree(gone / 'repo')  # it can come back, for example with its disk
        for path in (around, gone):
            path.chmod(0o700)
            os.utime(path, (0, 0))
        old = self.leftover('old')
        self.assertIn('additionalContext', self.hook())
        self.assertEqual([path.exists() for path in (around / 'deep' / 'repo' / 'file', gone, old)], [True, True, False])

    def test_nothing_is_swept_when_the_registry_cannot_be_read(self):
        old = self.leftover('old')
        path = self.home / 'registry.json'
        good = path.read_bytes()
        nowhere = json.loads(good)
        del nowhere['workspaces'][0]['sourceRoot']
        for content in (b'{', json.dumps(nowhere).encode()):  # not a registry; a workspace that does not say where it is
            path.write_bytes(content)
            for cwd in (self.repo, self.user):
                self.assertEqual(self.hook(value=self.input(cwd=cwd)), '{}')
                self.assertEqual(self.lines(), ['H2 warn no-opinion none guard-error:registry-unreadable'])
                self.assertTrue(old.exists())
        path.write_bytes(good)
        self.hook()
        self.assertFalse(old.exists())


if __name__ == '__main__':
    unittest.main()
