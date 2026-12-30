# SPDX-License-Identifier: AGPL-3.0-only
"""Fault injection over the whole path of the notices companion (SPEC-094 T011; SC-005, SC-013).

Every run is the real wrapper, its lookup and, unless a test replaces the runtime, the real `plugin hook-check`, for the
six handlers together. The repository is one in which H1 and H2 have a conflict to report, so silence is the effect of
the fault and not of a repository without news; the first test shows that. `expect` holds what is the same for every
fault. The parts have their own modules: the wrapper in `test_notify_companion`, whose helpers this one uses, and the
runtime in `test_plugin_hook_check*`. No host is started.
"""
from concurrent.futures import ThreadPoolExecutor
import functools
import json
import os
import resource
import shutil
import signal
import subprocess
import sys
import time
import unittest
from unittest import mock

from agent_braid import plugin_notices as notices
from tests import test_notify_companion as companion
from tests.test_notify_companion import HANDLERS, SHELLS, WrapperCase, notice
from tests.test_plugin_register import git
from tests.test_view_forward import RESET, ForwardCase, Listener

CHECKS, INBOX = HANDLERS[:2], HANDLERS[2:]
CONFLICT = dict.fromkeys(CHECKS, notices.CONFLICT)
FIELDS = {'H1': {'hook_event_name': 'Stop', 'stop_hook_active': False, 'background_tasks': []},
          'H2': {'hook_event_name': 'PreToolUse', 'tool_name': 'Bash', 'tool_input': {'command': 'git merge one'}},
          **companion.InboxTests.FIELDS}
OPEN = object()  # an input whose writer never closes it
STUBBORN = "trap '' TERM; while :; do /bin/sleep 1; done"


class Case(WrapperCase, ForwardCase):
    turn = 0

    def setUp(self):
        companion.InboxTests.setUp(self)  # the runtime, the registered repository and the time limits of the product
        self.real = self.launch.read_text()
        self.tmp = self.base / 'tmp'
        self.tmp.mkdir()
        self.file = self.repo / 'file'
        self.commit(self.repo, 'base\n')
        for branch in ('one', 'two'):
            git('-C', self.repo, 'worktree', 'add', '-q', '-b', branch, self.user / branch, 'main')
            self.commit(self.user / branch, f'{branch}\n')
        self.commit(self.repo, 'main\n')

    def commit(self, root, text):
        (root / 'file').write_text(text)
        git('-C', root, 'add', 'file')
        git('-C', root, 'commit', '-q', '-m', 'work')

    def environment(self, **extra):
        return super().environment(**{'TMPDIR': str(self.tmp), 'XDG_RUNTIME_DIR': str(self.base / 'xdg'), **extra})

    def git(self, body):
        """Another `git`. The one of `setUp` is a link to the program of this machine and must not be written through."""
        (self.bin / 'git').unlink()
        self.program('git', body)

    def run_all(self, shells, handlers=HANDLERS, value=None, **extra):
        """The seconds until every wrapper has ended and closed its pipes, and what each one printed."""
        begin = time.monotonic()
        running = [(handler, self.start(handler, shell, **extra)) for shell in shells for handler in handlers]

        def finish(run):
            handler, process = run
            if value is OPEN:
                output = process.stdout.read(), process.stderr.read()
                process.wait(30)
                for stream in (process.stdin, process.stdout, process.stderr):
                    stream.close()
            else:
                whole = json.dumps({'session_id': 's', 'cwd': str(self.repo), **FIELDS[handler]}).encode()
                output = process.communicate(whole if value is None else value, timeout=60)
            self.assertEqual((process.returncode, output[1]), (0, b''), handler)
            return handler, output[0]

        with ThreadPoolExecutor(len(running)) as pool:
            printed = list(pool.map(finish, running))
        return time.monotonic() - begin, printed

    def expect(self, code, *, together=False, once=False, killed=False, handlers=HANDLERS, limit=5, **options):
        """No output, exit status 0, the bound, and one line with the code for each handler that has one.

        `code` is one for all handlers, None for no line, or one for each handler that writes a line. With `together` the
        shells run at the same time, for faults that wait. With `once` only one of them runs, each in its turn: the wrapper
        sees the same `{}` for every fault inside the runtime, so not each of them needs every shell. `killed` says that
        the runtime got KILL and could not tidy up.
        """
        codes = code if isinstance(code, dict) else dict.fromkeys(handlers if code else (), code)
        batches = [SHELLS] if together else [[shell] for shell in SHELLS]
        if once:
            self.turn += 1
            batches = [batches[self.turn % len(batches)]]
        for shells in batches:
            self.case = shells
            seconds, printed = self.run_all(shells, handlers, **options)
            self.assertEqual({output for _, output in printed}, {b''}, printed)
            self.assertEqual(sorted(self.codes()), sorted((handler, codes[handler]) for handler in handlers
                                                          if handler in codes for _ in shells))
            if seconds >= limit:  # as in `slow`: a machine that needs long for a runtime that answers at once gets more
                launch = self.launch.read_text()
                self.quick()
                self.assertLess(seconds, 4 + 4 * companion.FailureTests.together(self, handlers))
                self.program('sleep', 'exec /bin/sleep "$@"')
                self.launch.write_text(launch)
            if not killed:
                self.assertEqual((list(self.tmp.iterdir()), self.left()), ([], ''))

    def left(self):
        """Processes of a program of this test that are still there; one that has got its signal has a moment."""
        for _ in range(100):
            found = subprocess.run(['pgrep', '-fl', str(self.base)], capture_output=True, text=True).stdout
            if not found:
                break
            time.sleep(0.02)
        return found

    def limited(self, size):
        """Runs whose files cannot grow over `size` bytes: what a full disk is for a program, without a disk."""
        def limit():
            signal.signal(signal.SIGXFSZ, signal.SIG_IGN)  # a write then fails, as it does on a full disk
            resource.setrlimit(resource.RLIMIT_FSIZE, (size, size))
        return mock.patch.object(subprocess, 'Popen', functools.partial(subprocess.Popen, preexec_fn=limit))

    def viewer(self, answer=None):
        """A listener that the runtime directory names as the running viewer, in place of the one before."""
        shutil.rmtree(self.runtime, ignore_errors=True)
        listener = Listener(self, answer)
        self.credentials(listener.port)
        return listener


class PathTests(Case):
    def test_without_a_fault_there_is_something_to_say(self):
        """With a `GIT_DIR` of another repository H2 cannot say it of the command, and H1 still sees its own."""
        other = self.user / 'other'
        git('init', '-q', other)
        for shell, elsewhere in ((shell, elsewhere) for shell in SHELLS for elsewhere in ({}, {'GIT_DIR': str(other / '.git')})):
            with self.subTest(shell, **elsewhere):
                _, printed = self.run_all([shell], **elsewhere)
                said = dict(printed)
                notice = said.pop('H2')
                if elsewhere:
                    self.assertEqual(notice, b'')
                else:
                    self.assertIn(b'reports a textual conflict', notice)
                self.assertEqual(set(said.values()), {b''})
                self.assertEqual(sorted(self.codes()), [('H1', notices.CONFLICT)] if elsewhere else sorted(CONFLICT.items()))
                self.assertEqual(sorted(self.runs()[-len(HANDLERS):]),
                                 [f'0.1 plugin hook-check --handler {handler}' for handler in HANDLERS])
                self.assertEqual((list(self.tmp.iterdir()), self.left()), ([], ''))

    def test_two_hooks_at_the_same_time(self):
        """Also the first two ever, which both make the directory of the record."""
        for shell in SHELLS:
            with self.subTest(shell):
                shutil.rmtree(self.notify, ignore_errors=True)
                _, printed = self.run_all([shell], ('H2', 'H2', 'H1', 'H1'))
                self.assertEqual([bool(output) for _, output in printed], [True, True, False, False])
                self.assertEqual(sorted(self.codes()), sorted([*CONFLICT.items()] * 2))
        shutil.rmtree(self.notify)
        self.viewer()
        self.expect('timeout', once=True, handlers=INBOX * 2)
        shutil.rmtree(self.notify)
        (self.home / 'registry.json').write_text('{')
        self.expect('registry-unreadable', once=True, handlers=HANDLERS * 2)
        shutil.rmtree(self.notify)
        shutil.rmtree(self.market / 'agent-braid')
        self.expect('runtime-not-found', handlers=HANDLERS * 2)


class RuntimeTests(Case):
    """The main plugin is missing, old, broken or slow. What it is replaced with is only the fault."""

    def test_no_usable_runtime(self):
        self.body(self.real.replace('"$@"', 'plugin hook-check-of-a-later-version'))
        self.expect('child-failed')
        self.body('exec /nonexistent/python3.12 -I -B -m agent_braid "$@"')
        self.expect('child-failed')
        self.main_plugin('0.2', "echo '{}'")
        self.expect('runtime-not-found')
        shutil.rmtree(self.market / 'agent-braid')
        self.expect('runtime-not-found')

    def test_a_runtime_that_dies(self):
        for end in ('kill -KILL $$', 'exit 2'):
            for before in ('', f"echo '{notice()}'; ", "printf '{'; ", 'echo zq >&2; '):
                with self.subTest(end=end, before=before):
                    self.body(before + end)
                    self.expect('child-failed')

    def test_a_check_that_dies_after_its_answer(self):
        """The notice is in the record and is not sent, and the death has its own line."""
        self.launch.write_text(self.real.replace('exec ', '') + 'exit 1\n')
        for shell in SHELLS:
            _, printed = self.run_all([shell], CHECKS)
            self.assertEqual({output for _, output in printed}, {b''})
            self.assertEqual(sorted(self.codes()),
                             sorted([*CONFLICT.items(), *((handler, 'child-failed') for handler in CHECKS)]))

    def test_output_that_is_not_one_json_line(self):
        for body in ('exit 0', "echo '{}'; echo '{}'", f"echo '{notice('a' * 1100)}'", "printf '\\0'"):
            with self.subTest(body[:40]):
                self.body(body)
                self.expect('output-rejected')

    def test_a_zero_byte_does_not_hide_the_end(self):
        """To the macOS `sh` a line ends at a zero byte. The line of the wrapper that came after it was lost: a process that
        the runtime left held the wrapper for as long as it lived, and the code was the wrong one."""
        self.body("printf '\\0'; /bin/sleep 20 & exit 0")
        self.expect('output-rejected', together=True, killed=True)
        self.body("printf '\\0'; exec sleep 30")
        self.expect('timeout', together=True)

    def test_a_runtime_that_waits_for_ever(self):
        self.body('exec sleep 30')
        self.expect('timeout', together=True)
        self.body(STUBBORN)
        self.expect('timeout', together=True)

    def test_a_runtime_that_floods_its_output(self):
        for body in (f"trap '' TERM; yes '{notice()}'", "exec tr '\\0' x </dev/zero"):
            with self.subTest(body):
                self.body(body)
                self.expect('timeout', together=True, handlers=('H2', 'H5'), limit=12)


class InputTests(Case):
    def test_input_that_cannot_be_read(self):
        for value, code in ((b'', 'malformed-input'), (b'{', 'malformed-input'), (b'\xff\0', 'malformed-input'),
                            (b' ' * (1024 * 1024 + 1), 'over-bound')):
            with self.subTest(value[:3]):
                self.expect(code, value=value, once=value != b'{')

    def test_an_input_that_never_ends(self):
        self.expect('timeout', value=OPEN, together=True)

    def test_a_registry_that_is_damaged(self):
        path = self.home / 'registry.json'
        good = path.read_bytes()
        for content in (b'', b'{', b'\xff\0', b'[' * 100_000, b'{"schema":"other"}'):
            with self.subTest(content[:20]):
                path.write_bytes(content)
                self.expect('registry-unreadable', once=content != b'{')
        path.write_bytes(good)
        path.chmod(0o644)
        self.expect('registry-unreadable', once=True)
        path.unlink()
        path.mkdir()
        self.expect('registry-unreadable', once=True)
        path.rmdir()
        self.expect(None, once=True)  # nothing is registered


class GitTests(Case):
    def test_a_git_that_is_missing_or_fails(self):
        real = shutil.which('git')
        developer_tools = "echo 'xcrun: error: invalid active developer path' >&2; exit 1"
        for body in (developer_tools, 'exit 128', 'kill -KILL $$', 'exec /nonexistent/git "$@"'):
            with self.subTest(body):
                self.git(body)
                self.expect('git-unavailable', once=True)
        self.git('exec yes')
        self.expect('over-bound', once=True)
        (self.bin / 'git').chmod(0o644)
        self.expect('git-unavailable', once=True, PATH=str(self.bin))
        (self.bin / 'git').unlink()
        self.expect('git-unavailable', PATH=str(self.bin))
        (self.bin / 'git').symlink_to(real)
        (self.repo / '.git/HEAD').write_text('damaged')
        self.expect('git-unavailable', once=True)

    def test_none_is_an_answer_and_no_failure(self):
        """HEAD without a commit, and a detached one: `git` has status 1 for both, without a message."""
        (self.repo / '.git/HEAD').write_text('ref: refs/heads/none\n')
        self.expect(None, once=True)
        git('-C', self.repo, 'symbolic-ref', 'HEAD', 'refs/heads/main')
        git('-C', self.repo, 'switch', '-q', '--detach')
        self.expect(None, handlers=INBOX, once=True)

    def test_a_git_that_hangs(self):
        listener = self.viewer()  # it would stall too, and adds no second line
        self.git(STUBBORN)
        self.expect('timeout', together=True)
        self.assertEqual(listener.requests, [])

    def test_a_git_that_hangs_in_the_middle(self):
        real = shutil.which('git')
        self.git(f'case " $* " in *" merge-tree "*) {STUBBORN};; *) exec {real} "$@";; esac')
        self.expect('timeout', together=True, handlers=CHECKS)

    def test_a_process_that_git_leaves_behind(self):
        """It holds the pipes of `git`. The runtime cannot end by itself, and the wrapper ends it."""
        self.git(f'/bin/sleep 8 & exec {shutil.which("git")} "$@"')
        self.expect('timeout', together=True, killed=True)


class ViewerTests(Case):
    def test_a_viewer_that_stalls(self):
        listener = self.viewer()
        self.expect('timeout', together=True, handlers=INBOX)
        self.assertTrue(listener.requests)

    def test_a_viewer_that_fails(self):
        for answer in (b'HTTP/1.0 403 Forbidden\r\n\r\n', b'zq' * 5000, b'', RESET):
            with self.subTest(answer=str(answer)[:20]):
                self.viewer(answer)
                self.expect('internal', handlers=INBOX, once=True)
        self.viewer().stop()  # its owner file is still locked and nothing listens
        # macOS answers the same when the queue of the viewer is full, so there the runtime asks again until its limit.
        self.expect('timeout' if sys.platform == 'darwin' else 'internal', handlers=INBOX, once=True)


class DiskTests(Case):
    def faults(self):
        """One fault after another, each hiding the one before, and whether it is inside the runtime."""
        yield 'none', True
        self.git('exit 128')
        yield 'git', True
        (self.home / 'registry.json').write_text('{')
        yield 'registry', True
        self.body('exit 1')
        yield 'runtime', False
        self.body('echo x')
        yield 'output', False
        shutil.rmtree(self.market / 'agent-braid')
        yield 'no runtime', False

    def test_no_temporary_directory(self):
        """Only H1 and H2 need one. The check has not started `git` yet, so a missing one adds nothing."""
        closed = self.base / 'closed'
        closed.mkdir(mode=0o500)
        places = [self.base / 'none', self.file, self.repo]
        for place in places + [closed] * bool(os.getuid()):
            with self.subTest(place.name):
                self.expect(dict.fromkeys(CHECKS, 'internal'), once=True, TMPDIR=str(place))
        self.assertFalse(list(closed.iterdir()))
        (self.bin / 'git').unlink()
        self.expect({**dict.fromkeys(CHECKS, 'internal'), **dict.fromkeys(INBOX, 'git-unavailable')}, once=True,
                    PATH=str(self.bin), TMPDIR=str(self.base / 'none'))

    def test_a_record_that_cannot_be_written_hides_only_the_line(self):
        """The notice of H2 is among what is not said: one that has no line is not sent."""
        self.notify.mkdir()
        self.notify.chmod(0o500 if os.getuid() else 0o755)  # not writable, or for root not private
        for name, inside in self.faults():
            with self.subTest(name):
                self.expect(None, once=inside)
        self.assertEqual(list(self.notify.iterdir()), [])

    def test_a_full_disk(self):
        for name, inside in self.faults():
            with self.subTest(name), self.limited(0):
                self.expect(None, once=inside)
        self.assertEqual({path.name for path in self.notify.iterdir()} - {notices.STARTED, notices.LOG}, set())

    def test_a_disk_that_is_read_only(self):
        if not os.getuid():
            self.skipTest('root writes everywhere')
        self.addCleanup(self.home.chmod, 0o700)
        self.home.chmod(0o500)
        self.expect(None, TMPDIR=str(self.home))
        self.assertFalse(self.notify.exists())

    def test_a_disk_that_is_full_while_a_runtime_hangs(self):
        self.body('exec sleep 30')
        with self.limited(0):
            self.expect(None, together=True)

    def test_a_temporary_disk_that_is_full(self):
        """The merge is then not available, which the specification gives no line."""
        for root, side in ((self.repo, 'main'), (self.user / 'one', 'one'), (self.user / 'two', 'two')):
            self.commit(root, ''.join(f'{side} {os.urandom(8).hex()}\n' for _ in range(200)))
        with self.limited(1024):
            self.expect(None, handlers=CHECKS)
        _, printed = self.run_all(SHELLS[:1], CHECKS)
        self.assertTrue(dict(printed)['H2'])

    def test_a_mode_that_cannot_be_read_hides_every_other_fault(self):
        self.notify.mkdir(mode=0o700)
        (self.notify / 'mode').mkdir()
        for name, _ in self.faults():
            with self.subTest(name):
                self.expect(None)
                self.assertEqual(self.runs(), [])

    def test_missing_programs(self):
        """Without `sleep` both timers end the runtime at once; without `date` there is no line."""
        (self.bin / 'sleep').unlink()
        for self.case in ([shell] for shell in SHELLS):
            seconds, printed = self.run_all(self.case, PATH=str(self.bin))
            self.assertEqual({output for _, output in printed}, {b''}, printed)
            self.assertLess(seconds, 5)
            codes = self.codes()
            self.assertEqual(sorted(handler for handler, _ in codes), sorted(HANDLERS))
            # Nothing puts TERM one second before KILL then: after a KILL that came first, the watchdog may end without its line.
            self.assertLessEqual({code for _, code in codes}, {'timeout', 'child-failed'})
            self.assertEqual(self.left(), '')
        (self.bin / 'date').unlink()
        self.expect(None, PATH=str(self.bin))
        (self.bin / 'id').unlink()
        self.expect(None, PATH=str(self.bin))


class OrderTests(Case):
    def test_the_first_fault_on_the_path_has_the_line(self):
        """Each fault is added to the ones that are there already and comes before them on the path."""
        self.viewer(b'')
        self.git('exit 128')
        self.expect('git-unavailable')
        (self.home / 'registry.json').write_text('{')
        self.expect('registry-unreadable')
        self.expect('malformed-input', value=b'{')
        self.main_plugin('0.2', 'exit 1')
        self.expect('runtime-not-found', value=b'{')
        self.set('inbox', 'off')
        self.expect('runtime-not-found', handlers=CHECKS, value=b'{')
        self.expect(None, handlers=INBOX, value=b'{')
        self.set('mode', 'off')
        self.expect(None, value=b'{')


if __name__ == '__main__':
    unittest.main()
