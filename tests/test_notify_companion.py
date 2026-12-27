# SPDX-License-Identifier: AGPL-3.0-only
"""The tree and the wrapper of the notices companion (SPEC-094 T006).

Every wrapper run is `sh` or `dash` on a synthetic plugin cache, with a stand-in for the main plugin's `launch` that
fails in one chosen way. No host is started. The programs that the wrapper starts are logged by stand-ins on its PATH.
"""
from contextlib import suppress
import functools
import json
import os
from pathlib import Path
import re
import shutil
import signal
import stat
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

from agent_braid import plugin_notices as notices, plugin_registry as registry
from agent_braid.view_cli import RUNTIME_DIR_NAME
from tests.test_plugin_register import git
from tests.test_view_forward import ForwardCase, Listener

ROOT = Path(__file__).resolve().parents[1]
COMPANION = ROOT / 'integrations/agent-braid-notify'
SHELLS = sorted({os.path.realpath(path): path for path in ('/bin/dash', '/bin/sh') if os.path.exists(path)}.values())
HANDLERS = ('H1', 'H2', 'H3', 'H4', 'H5', 'H6')
TOOLS = json.loads((ROOT / 'tests/fixtures/notify/builtin-tools.json').read_text())['tools']
PLAN_EXIT = 'ExitPlanMode'  # the one place that may name it is a test
INPUT = b'{"hook_event_name":"PreToolUse","cwd":"/zq-sentinel","tool_name":"Bash","tool_input":{"command":"git merge zq-sentinel"}}'
TEXT = 'Agent Braid notice (experimental, advisory). Branch tip commit: 0a1b2c3d4e5f; see a/b, c-d: 1.'

# The registration table of the specification: event, matcher, handler, and what else the handler sets.
BACKGROUND = {'async': True}
TABLE = [
    ('Stop', None, 'H1', BACKGROUND),
    ('Stop', None, 'H3', BACKGROUND),
    ('PreToolUse', 'Bash', 'H2', {'if': 'Bash(git *)', 'timeout': 6, 'onFailure': 'continue'}),
    ('PreToolUse', 'AskUserQuestion', 'H4', BACKGROUND),
    ('PermissionRequest', 'Bash|Edit|Write|NotebookEdit|WebFetch|WebSearch|Agent|Skill', 'H5', BACKGROUND),
    ('PermissionRequest', '^mcp__', 'H5', BACKGROUND),
    ('Notification', 'permission_prompt|idle_prompt|elicitation_dialog|elicitation_url_dialog|elicitation_complete|'
                     'elicitation_response|agent_needs_input|agent_completed', 'H6', BACKGROUND),
]


def notice(body=TEXT, event='PreToolUse'):
    return f'{{"hookSpecificOutput":{{"hookEventName":"{event}","additionalContext":"{body}"}}}}'


def matches(matcher, name):
    """The documented rule of the host: a list of exact names, or an unanchored regular expression."""
    if re.fullmatch(r'[A-Za-z0-9_\- ,|]*', matcher):
        return name in re.split(r'\s*[,|]\s*', matcher.strip())
    return re.search(matcher, name) is not None


def registrations():
    hooks = json.loads((COMPANION / 'hooks/hooks.json').read_text())
    return hooks, [(event, group.get('matcher'), handler)
                   for event, groups in hooks['hooks'].items() for group in groups for handler in group['hooks']]


class TreeTests(unittest.TestCase):
    def test_the_layout_is_closed_and_only_the_wrapper_is_executable(self):
        files = {str(path.relative_to(COMPANION)): stat.S_IMODE(path.lstat().st_mode) & 0o111
                 for path in COMPANION.rglob('*') if not path.is_dir()}
        self.assertEqual({name: bool(mode) for name, mode in files.items()}, {
            '.claude-plugin/plugin.json': False, 'hooks/hooks.json': False, 'scripts/notify-hook.sh': True, 'README.md': False})

    def test_the_manifest_is_experimental_and_names_no_other_plugin(self):
        manifest = json.loads((COMPANION / '.claude-plugin/plugin.json').read_text())
        self.assertEqual(manifest['name'], 'agent-braid-notify')
        self.assertIn('experimental', manifest['description'].lower())
        self.assertEqual(manifest['engines'], {'claude-code': '>=2.1.358'})
        self.assertLessEqual(set(manifest), {'name', 'version', 'engines', 'description', 'author', 'license', 'homepage',
                                             'repository'})

    def test_the_registrations_are_the_table_and_nothing_else(self):
        hooks, rows = registrations()
        self.assertEqual(set(hooks), {'hooks'})
        for groups in hooks['hooks'].values():
            for group in groups:
                self.assertLessEqual(set(group), {'matcher', 'hooks'})
        expected = [(event, matcher, {'type': 'command', **more,
                                      'command': f'"${{CLAUDE_PLUGIN_ROOT}}"/scripts/notify-hook.sh {handler}'})
                    for event, matcher, handler, more in TABLE]
        order = lambda row: json.dumps(row, sort_keys=True)
        self.assertEqual(sorted(rows, key=order), sorted(expected, key=order))

    def test_no_file_names_the_plan_exit_tool_and_no_matcher_reaches_another_tool(self):
        for path in COMPANION.rglob('*'):
            if path.is_file():
                self.assertNotIn(PLAN_EXIT.encode(), path.read_bytes(), path)
        named = {name for _, matcher, _, _ in TABLE for name in (matcher or '').split('|')}
        self.assertIn(PLAN_EXIT, TOOLS)
        for event, matcher, handler in registrations()[1]:
            if event not in ('PreToolUse', 'PermissionRequest'):
                continue
            with self.subTest(matcher=matcher):
                self.assertTrue(matcher and matcher.strip())
                reached = {name for name in TOOLS if matches(matcher, name)}
                self.assertLessEqual(reached, named)
                self.assertNotIn(PLAN_EXIT, reached)
                if matcher != '^mcp__':
                    self.assertEqual(reached, set(matcher.split('|')))

    def test_the_classifier_follows_the_documented_rule(self):
        self.assertFalse(matches('Bash|Edit', 'MultiEdit'))
        self.assertTrue(matches('Bash|Edit|mcp__.*', 'MultiEdit'))
        self.assertTrue(matches('^mcp__', 'mcp__a__b'))
        self.assertFalse(matches('^mcp__', 'Bash'))

    def test_no_source_names_a_decision(self):
        text = b''.join(path.read_bytes() for path in COMPANION.rglob('*') if path.is_file() and path.suffix != '.md')
        for member in ('"decision"', 'permissionDecision', 'stopReason', 'suppressOutput', 'updatedInput', 'systemMessage',
                       '"block"', '"deny"', '"ask"', '"allow"', '"continue":'):
            self.assertNotIn(member.encode(), text)


class WrapperCase(unittest.TestCase):
    def setUp(self):
        self.base = Path(tempfile.mkdtemp()).resolve()
        self.addCleanup(self.forget)
        self.user = self.base / 'user'
        self.home = self.user / 'state'
        self.home.mkdir(parents=True, mode=0o700)
        self.started, self.programs = self.base / 'started', self.base / 'programs'
        # A space in the path, because the cache of a host can be below any home directory.
        self.market = self.base / 'plugin cache/agent-braid'
        self.companion = self.market / 'agent-braid-notify/0.1'
        shutil.copytree(COMPANION, self.companion)
        self.bin = self.base / 'bin'
        self.bin.mkdir()
        for name in ('ls', 'id', 'date', 'mkdir'):
            self.program(name, f'exec {shutil.which(name)} "$@"')
        self.quick()

    def forget(self):
        """Remove the directory, again if a stand-in that is being stopped writes its line in the log of programs meanwhile."""
        until = time.monotonic() + 10
        while self.base.exists():
            shutil.rmtree(self.base, ignore_errors=time.monotonic() < until)
            time.sleep(0.05)

    def program(self, name, body):
        self.executable(self.bin / name, f'#!/bin/sh\necho {name} >>"$TEST_PROGRAMS"\n{body}\n')

    @staticmethod
    def executable(path, text):
        """In a new file: Linux refuses to write in one that a process of the case before still runs ("Text file busy")."""
        new = path.with_name(f'{path.name}.new')
        new.write_text(text)
        new.chmod(0o755)
        new.replace(path)

    def main_plugin(self, version, body, market=None):
        """A `launch` that notes its version, its arguments and its input, and then does `body`."""
        path = (market or self.market) / 'agent-braid' / version / 'launch'
        path.parent.mkdir(parents=True, exist_ok=True)
        self.executable(path, f'#!/bin/sh\nprintf "%s\\n" "{version} $*" >>"$TEST_STARTED"\n{body}\n')
        return path

    def body(self, body):
        self.launch = self.main_plugin('0.1', body)

    def quick(self):
        """A child that answers at once, and a watchdog that lets a busy machine have its time."""
        self.program('sleep', 'exec /bin/sleep 15')
        self.body("echo '{}'")

    def environment(self, **extra):
        return {'PATH': f'{self.bin}:/usr/bin:/bin', 'HOME': str(self.user), 'AGENT_BRAID_HOME': str(self.home),
                'CLAUDE_PLUGIN_ROOT': str(self.companion), 'TEST_STARTED': str(self.started),
                'TEST_PROGRAMS': str(self.programs), **extra}

    def start(self, handler, shell, **extra):
        env = {key: value for key, value in self.environment(**extra).items() if value is not None}
        return subprocess.Popen([shell, str(self.companion / 'scripts/notify-hook.sh'), handler], env=env, cwd=self.base,
                                stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)

    def wrapper(self, handler, shell, **extra):
        """Standard output. The exit status is 0 and standard error is empty in every run of this module."""
        process = self.start(handler, shell, **extra)
        output, error = process.communicate(INPUT, timeout=20)
        self.assertEqual((process.returncode, error), (0, b''))
        return output

    def group(self, shell, **extra):
        """A run of H2 in a process group of its own, so that what it leaves can be seen and ended."""
        with mock.patch.object(subprocess, 'Popen', functools.partial(subprocess.Popen, start_new_session=True)):
            process = self.start('H2', shell, **extra)

        def end():
            with suppress(ProcessLookupError, PermissionError):
                os.killpg(process.pid, signal.SIGKILL)
            process.communicate()

        self.addCleanup(end)
        process.stdin.close()
        process.stdin = None
        return process

    def until(self, seconds, found, message):
        end = time.monotonic() + seconds
        while not found():
            self.assertLess(time.monotonic(), end, message)
            time.sleep(0.05)

    @staticmethod
    def gone(number, kill=os.kill):
        try:
            kill(number, 0)
        except ProcessLookupError:
            return True
        except PermissionError:  # macOS says this of a group in which every process has ended and waits for its parent
            pass
        return False

    def alone(self, shell, **extra):
        """A run of H2 of which no process is left. A timer of the wrapper can start its `sleep` when the wrapper has ended, and
        the stand-in then writes in the log of programs of the next run."""
        process = self.group(shell, **extra)
        self.assertEqual((*process.communicate(timeout=20), process.returncode), (b'', b'', 0))
        self.until(30, lambda: self.gone(process.pid, os.killpg), 'a process is left')

    @property
    def notify(self):
        return self.home / 'notify'

    def codes(self):
        """Handler and code of every line of the record, each of which must match its grammar; then forget them."""
        log = self.notify / notices.LOG
        if not os.path.exists(log):
            return []
        lines = log.read_text().splitlines()
        log.unlink()
        rows = [notices.RECORD.fullmatch(line) for line in lines]
        self.assertTrue(all(rows), lines)
        return [(row['handler'], row['code'].removeprefix('guard-error:')) for row in rows]

    def runs(self):
        """What the main plugin was started with since the last call."""
        lines = self.started.read_text().splitlines() if self.started.exists() else []
        self.started.unlink(missing_ok=True)
        return lines

    def set(self, name, content):
        self.notify.mkdir(mode=0o700, exist_ok=True)
        (self.notify / name).write_text(content)

    def each(self, handlers=HANDLERS):
        for shell in SHELLS:
            for handler in handlers:
                self.case = shell, handler
                yield shell, handler

    def _formatMessage(self, msg, standard):
        return f'{super()._formatMessage(msg, standard)} {getattr(self, "case", "")}'


class OutputTests(WrapperCase):
    def test_every_handler_starts_one_command_with_the_hook_input_on_standard_input(self):
        self.body(f"cat >'{self.base}/input'; env >'{self.base}/environment'; echo '{{}}'")
        for shell, handler in self.each():
            self.assertEqual(self.wrapper(handler, shell), b'')
            self.assertEqual(self.runs(), [f'0.1 plugin hook-check --handler {handler}'])
            self.assertEqual((self.base / 'input').read_bytes(), INPUT)
            self.assertNotIn('zq-sentinel', (self.base / 'environment').read_text())
            self.assertEqual(self.codes(), [])
        self.assertFalse(self.notify.exists())

    def test_the_command_of_the_registration_runs_as_the_host_runs_it(self):
        self.body(f"echo '{notice()}'")
        command = next(row for _, matcher, row in registrations()[1] if matcher == 'Bash')['command']
        result = subprocess.run(['/bin/sh', '-c', command], input=INPUT, capture_output=True, env=self.environment())
        self.assertEqual((result.returncode, result.stdout, result.stderr), (0, notice().encode() + b'\n', b''))

    def test_only_h2_prints_the_notice(self):
        self.body(f"echo '{notice()}'")
        for shell, handler in self.each():
            self.assertEqual(self.wrapper(handler, shell), notice().encode() + b'\n' if handler == 'H2' else b'')
            self.assertEqual(self.codes(), [])

    def test_audit_prints_nothing_whatever_the_child_prints(self):
        self.body(f"echo '{notice()}'")
        self.set('mode', 'audit\n')
        for shell, handler in self.each(('H2',)):
            self.assertEqual(self.wrapper(handler, shell), b'')
            self.assertEqual(len(self.runs()), 1)

    def output(self, raw):
        path = self.base / 'output'
        path.write_bytes(raw)
        self.body(f"cat '{path}'")

    def test_every_byte_of_the_alphabet_and_no_other(self):
        good = 'ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789 .,;:()/-'
        for shell, _ in self.each(('H2',)):
            for locale in ('C', 'en_US.UTF-8'):
                for body in (good, 'a', 'a' * 600):
                    self.output(notice(body).encode() + b'\n')
                    self.assertEqual(self.wrapper('H2', shell, LC_ALL=locale), notice(body).encode() + b'\n')
                self.assertEqual(self.codes(), [])
                # Several bad characters share a run: one process start each would take minutes.
                for bad in ('"', '\\', '\t', '\r', '\x1b', '\x7f', '{', '}', '<', '!', '`', '$', '*', '_', '[', ']', '^', '\u00e9',
                            '\u202e'):
                    self.output(notice(f'a{bad}b').encode() + b'\n')
                    self.assertEqual(self.wrapper('H2', shell, LC_ALL=locale), b'', repr(bad))
                    self.assertEqual(self.codes(), [('H2', 'output-rejected')], repr(bad))

    def test_anything_but_the_exact_shape_is_rejected(self):
        extra = [notice()[:-1] + f',"{member}":{value}}}' for member, value in (
            ('stopReason', '"x"'), ('suppressOutput', 'true'), ('reason', '"x"'), ('continue', 'false'), ('systemMessage', '"x"'))]
        outputs = [*extra, notice()[:-2] + ',"permissionDecision":"deny"}}', notice(event='Stop'),
                   notice().replace('":"', '": "', 1), notice(''), notice('a' * 601), notice('a' * 1100),
                   '{"decision":"block"}', 'not JSON', ' {}', '{} ', '{ }', '', f'{notice()}\n{notice()}', '{}\n{}', '\n{}', '{}\n',
                   '\n' + notice(), 'x' * 200 * 1024]
        for shell, _ in self.each(('H2',)):
            for output in outputs:
                self.output(output.encode() + b'\n')
                self.assertEqual(self.wrapper('H2', shell), b'', output[:200])
                self.assertEqual(self.codes(), [('H2', 'output-rejected')], output[:200])
            self.output(b'{}\n{}')  # the end of the second line is missing, and it is still a second line
            self.assertEqual(self.wrapper('H2', shell), b'')
            self.assertEqual(self.codes(), [('H2', 'output-rejected')])

    def test_output_of_the_other_handlers_is_judged_the_same_and_never_printed(self):
        self.output(b'not JSON\n')
        for shell, handler in self.each():
            self.assertEqual(self.wrapper(handler, shell), b'')
            self.assertEqual(self.codes(), [(handler, 'output-rejected')])

    def test_a_reader_that_is_gone_changes_nothing(self):
        self.body(f"/bin/sleep 0.3; echo '{notice()}'")
        for shell, _ in self.each(('H2',)):
            process = self.start('H2', shell)
            process.stdout.close()
            process.stdin.close()
            self.assertEqual(process.wait(20), 0)
            process.stderr.close()

    def test_an_unknown_handler_does_nothing(self):
        for shell in SHELLS:
            for handler in ('', 'H7', 'H1 H2', 'h1', '--mode', '*'):
                self.assertEqual(self.wrapper(handler, shell), b'')
        self.assertEqual((self.runs(), self.codes()), ([], []))


class FailureTests(WrapperCase):
    def test_a_child_that_fails_is_recorded_once(self):
        path = self.base / 'output'
        path.write_text(notice() + '\n')
        for body in ('exit 1', "echo 'unknown command' >&2; exit 2", 'kill -SEGV $$', f"cat '{path}'; exit 2",
                     "echo '{}'; exit 3", 'exec /nonexistent'):
            self.body(body)
            for shell, handler in self.each():
                self.assertEqual(self.wrapper(handler, shell), b'')
                self.assertEqual(self.codes(), [(handler, 'child-failed')])

    def test_a_launch_that_cannot_be_executed(self):
        self.launch.chmod(0o644)
        for shell, handler in self.each():
            self.assertEqual(self.wrapper(handler, shell), b'')
            self.assertEqual(self.codes(), [(handler, 'child-failed')])

    def together(self, handlers):
        """Seconds that a run of every shell and handler at the same time takes. It prints nothing."""
        begin = time.monotonic()
        running = [self.start(handler, shell) for shell in SHELLS for handler in handlers]
        for process in running:
            for step in (lambda: process.stdin.write(INPUT), process.stdin.close):
                with suppress(BrokenPipeError):  # a child that does not read can have ended
                    step()
        for process in running:
            # Reading to the end shows that no process that is left holds the pipes of the host.
            self.assertEqual((process.stdout.read(), process.stderr.read(), process.wait(20)), (b'', b'', 0))
            process.stdout.close()
            process.stderr.close()
        return time.monotonic() - begin

    def slow(self, body, code, handlers=HANDLERS, limit=5):
        """The contract is 5 s for a child that sleeps. A machine that needs long for a child that answers at once gets more."""
        self.quick()
        cost = self.together(handlers)
        self.program('sleep', 'exec /bin/sleep "$@"')
        self.body(body)
        self.assertLess(self.together(handlers), max(limit, 4 + 4 * cost))
        expected = [(handler, code) for handler in handlers for _ in SHELLS] if code else []
        self.assertEqual(sorted(self.codes()), sorted(expected))

    def test_a_child_that_sleeps_is_stopped(self):
        self.slow('exec sleep 30', 'timeout')

    def test_a_child_that_ignores_term_is_killed(self):
        self.slow("trap '' TERM; sleep 30 & sleep 30; sleep 30", 'timeout')

    def test_a_process_that_the_child_leaves_behind_does_not_hold_the_wrapper(self):
        self.slow('sleep 30', 'timeout')

    def test_a_child_that_fails_after_term_is_a_timeout(self):
        self.slow("trap 'exit 1' TERM; sleep 30 & wait", 'timeout')

    def test_a_child_that_settles_after_term_adds_no_second_line(self):
        self.slow("trap 'echo \"{}\"; exit 0' TERM; sleep 30 & wait", None)

    def test_a_notice_that_comes_after_term_is_not_sent(self):
        (self.base / 'notice').write_text(notice() + '\n')
        self.slow(f"trap 'cat {self.base / 'notice'}; exit 0' TERM; sleep 30 & wait", None, handlers=('H2',))

    def test_a_child_that_prints_a_line_like_ours_is_still_stopped(self):
        """Such a line is output of the child like any other, whatever number stands in it."""
        for line in ('notify-hook-end 0', 'notify-hook-timeout', 'notify-hook-1 end 0', 'notify-hook-1 timeout'):
            with self.subTest(line):
                self.slow(f"echo '{notice()}'; echo '{line}'; exec sleep 30", 'timeout')
                self.quick()
                self.body(f"echo '{notice()}'; echo '{line}'; exit 2")
                for shell, _ in self.each(('H2',)):
                    self.assertEqual(self.wrapper('H2', shell), b'')
                    self.assertEqual(self.codes(), [('H2', 'child-failed')])

    def test_the_watchdog_outlives_the_reader(self):
        """A child that looks up the number of the wrapper can end the reading. It is stopped all the same."""
        self.slow('mark=notify-hook-$(ps -o ppid= -p $PPID | tr -d " "); echo "$mark end 1"; '
                  'echo "$mark" >>"$TEST_STARTED.marks"; exec sleep 30', 'child-failed')
        self.assertRegex(Path(f'{self.started}.marks').read_text(), r'\Anotify-hook-\d+\n')

    def test_a_child_that_never_stops_writing_is_a_timeout(self):
        """Our lines arrive whole, also in the middle of a line of the child. The shell still reads what is in the pipe, byte
        by byte, so a busy machine needs long here, and few run at once. The next test shows when the child is stopped."""
        for body in ('exec yes', f"exec yes '{notice()}'", 'yes & sleep 30'):
            with self.subTest(body):
                self.slow(body, 'timeout', ('H1', 'H2'), limit=25)  # a child that is not stopped sleeps 30 s

    def test_a_child_is_killed_although_nobody_reads_the_pipe(self):
        """The line of the watchdog then waits in a full pipe, and the child must not wait with it. The reader is stopped, so this
        does not depend on how busy the machine is."""
        ready, reader = self.base / 'ready', self.base / 'reader'
        self.program('sleep', 'exec /bin/sleep "$@"')
        self.body(f'''main=$(ps -o ppid= -p $PPID | tr -d ' ')
until [ -n "$reader" ]; do
    reader=$(ps -A -o pid=,ppid= | awk -v main="$main" -v run="$PPID" '$2 == main && $1 != run {{ print $1 }}')
done
kill -STOP "$reader"; echo "$reader" >'{reader}'; echo $$ >'{ready}.new'; mv '{ready}.new' '{ready}'
exec yes''')
        for shell, _ in self.each(('H2',)):
            ready.unlink(missing_ok=True)
            process = self.group(shell)
            self.until(30, ready.exists, 'the child did not start')
            child = int(ready.read_text())
            self.until(30, lambda: self.gone(child), 'the child still runs')
            self.assertIsNone(process.poll())  # the wrapper itself waits for the reader
            os.kill(int(reader.read_text()), signal.SIGCONT)
            self.assertEqual((*process.communicate(timeout=60), process.returncode), (b'', b'', 0))
            self.assertEqual(self.codes(), [('H2', 'timeout')])
            self.until(10, lambda: self.gone(process.pid, os.killpg), 'a process is left')

    def test_a_child_that_ends_after_term_leaves_no_process_of_ours(self):
        self.program('sleep', '[ "$1" = 3 ] || set -- 60; exec /bin/sleep "$@"')  # the time of KILL is far away
        self.body('exec /bin/sleep 60')
        for shell, _ in self.each(('H2',)):
            process = self.group(shell)
            self.assertEqual((*process.communicate(timeout=40), process.returncode), (b'', b'', 0))
            self.assertEqual(self.codes(), [('H2', 'timeout')])
            self.until(20, lambda: self.gone(process.pid, os.killpg), 'a process is left')

    def test_a_child_that_another_process_kills_is_no_timeout(self):
        self.body('kill -KILL $$')
        for shell, _ in self.each(('H2',)):
            self.assertEqual(self.wrapper('H2', shell), b'')
            self.assertEqual(self.codes(), [('H2', 'child-failed')])

    def test_the_watchdog_ends_with_the_child(self):
        self.program('sleep', 'echo $$ >>"$TEST_PROGRAMS"; exec /bin/sleep 15')
        for shell, _ in self.each(('H2',)):
            self.programs.unlink(missing_ok=True)
            # It ends when both timers are asleep, however long a busy machine needs for that.
            self.body("""until [ "$(grep -c '^[0-9]' "$TEST_PROGRAMS")" -ge 2 ]; do /bin/sleep 0.1; done; echo '{}'""")
            self.assertEqual(self.wrapper('H2', shell), b'')
            numbers = [int(line) for line in self.programs.read_text().splitlines() if line.isdigit()]
            self.assertEqual(len(numbers), 2)  # one for each signal, and no more
            self.until(10, lambda: all(map(self.gone, numbers)), 'a watchdog is still asleep')

    def test_the_wrapper_does_not_wait_for_a_watchdog_that_misses_its_signal(self):
        """A shell can miss TERM for as long as its `sleep` lasts. Here the caller ignores TERM, and no shell can undo that."""
        with mock.patch.object(subprocess, 'Popen', functools.partial(
                subprocess.Popen, preexec_fn=lambda: signal.signal(signal.SIGTERM, signal.SIG_IGN))):
            for shell, _ in self.each(('H2',)):
                begin = time.monotonic()
                self.assertEqual(self.wrapper('H2', shell), b'')
                self.assertLess(time.monotonic() - begin, 10)

    def test_closed_descriptors_are_no_refusal(self):
        """A shell that cannot do a redirection ends with status 2, which would block the tool call."""
        command = [str(self.companion / 'scripts/notify-hook.sh'), 'H2']
        for shell in SHELLS:
            for closed in ('<&-', '>&-', '2>&-', '<&- >&- 2>&-'):
                with self.subTest(shell=shell, closed=closed):
                    result = subprocess.run(['/bin/sh', '-c', f'exec "$@" {closed}', 'sh', shell, *command],
                                            env=self.environment(), input=INPUT, capture_output=True)
                    self.assertEqual((result.returncode, result.stdout, result.stderr), (0, b'', b''))

    def test_no_programs_and_no_environment_are_no_refusal(self):
        for shell, handler in self.each():
            self.assertEqual(self.wrapper(handler, shell, PATH='/nonexistent'), b'')
            for name in ('HOME', 'CLAUDE_PLUGIN_ROOT', 'AGENT_BRAID_HOME', 'PATH'):
                self.assertEqual(self.wrapper(handler, shell, **{name: None}), b'')
                self.assertEqual(self.wrapper(handler, shell, **{name: ''}), b'')


class RecordTests(WrapperCase):
    def setUp(self):
        super().setUp()
        self.body('exit 1')

    def test_the_line_is_private_and_the_directory_is_made(self):
        for shell, _ in self.each(('H2',)):
            shutil.rmtree(self.notify, ignore_errors=True)
            self.wrapper('H2', shell)
            self.assertEqual(stat.S_IMODE(self.notify.stat().st_mode), 0o700)
            self.assertEqual(stat.S_IMODE((self.notify / notices.LOG).stat().st_mode), 0o600)
            line = (self.notify / notices.LOG).read_text()
            self.assertEqual(line.count('\n'), 1)
            self.assertIn(' unobserved H2 warn no-opinion none guard-error:child-failed\n', line)
            self.assertNotIn('zq-sentinel', line)
            self.assertEqual(notices.status(self.home)['failures'], 1)

    def test_the_mode_of_the_line_is_the_mode(self):
        self.set('mode', 'audit')
        for shell, _ in self.each(('H1',)):
            self.wrapper('H1', shell)
            self.assertIn(' H1 audit no-opinion ', (self.notify / notices.LOG).read_text())
            self.codes()

    def test_a_home_that_is_missing_is_not_made(self):
        self.home.rmdir()
        for shell, handler in self.each(('H1', 'H2')):
            self.assertEqual(self.wrapper(handler, shell), b'')
        self.assertFalse(self.home.exists())

    def test_a_full_record_gets_no_line_and_is_not_rotated(self):
        for shell, _ in self.each(('H2',)):
            for size, grows in ((notices.MAX_LOG_BYTES, True), (notices.MAX_LOG_BYTES + 1, False)):
                self.set(notices.LOG, 'x' * size)
                self.wrapper('H2', shell)
                self.assertEqual((self.notify / notices.LOG).stat().st_size > size, grows)
            self.assertEqual([path.name for path in self.notify.iterdir()], [notices.LOG])

    def test_a_record_that_cannot_be_written_changes_nothing(self):
        other = self.base / 'other'
        other.write_text('')
        log = self.notify / notices.LOG
        self.notify.mkdir(mode=0o700)
        cases = {'link': lambda: log.symlink_to(other), 'dangling link': lambda: log.symlink_to(self.base / 'none'),
                 'directory': log.mkdir, 'pipe': lambda: os.mkfifo(log), 'shared directory': lambda: self.notify.chmod(0o750)}
        if os.getuid():
            cases['read only'] = lambda: (log.write_text(''), log.chmod(0o400))
        for name, prepare in cases.items():
            prepare()
            for shell, handler in self.each(('H1', 'H2')):
                with self.subTest(name):
                    self.assertEqual(self.wrapper(handler, shell), b'')
                    self.assertEqual(other.read_text(), '')
                    self.assertFalse((self.base / 'none').exists())
                    self.assertFalse(log.is_file() and log.stat().st_size)
            self.notify.chmod(0o700)
            if log.is_dir() and not log.is_symlink():
                log.rmdir()
            else:
                log.unlink(missing_ok=True)

    def test_parallel_lines_stay_whole(self):
        running = [self.start(handler, shell) for shell in SHELLS for handler in HANDLERS for _ in range(3)]
        for process in running:
            process.communicate(INPUT, timeout=30)
        self.assertEqual(len(self.codes()), len(running))


class SettingTests(WrapperCase):
    def silent(self, handlers=HANDLERS, **extra):
        for shell, handler in self.each(handlers):
            self.programs.unlink(missing_ok=True)
            self.assertEqual(self.wrapper(handler, shell, **extra), b'')
            self.assertEqual((self.runs(), self.codes(), self.programs.exists()), ([], [], False))

    def test_a_mode_that_is_not_audit_or_warn_starts_no_process(self):
        self.body('exit 1')
        for content in ('off\n', 'off', '', '\n', 'Warn', 'warn \n', ' warn', 'warn\n\n', 'warn\noff\n', 'audit\nx', 'x' * 5000):
            with self.subTest(content=content[:20]):
                self.set('mode', content)
                self.assertEqual(notices.setting(self.home, 'mode')[0], 'off')
                self.silent()

    def test_a_mode_that_cannot_be_read_starts_no_process(self):
        self.body('exit 1')
        mode, word = self.notify / 'mode', self.base / 'word'
        word.write_text('warn\n')
        self.notify.mkdir(mode=0o700)
        cases = [mode.mkdir, lambda: mode.symlink_to(word), lambda: mode.symlink_to(self.base / 'none'), lambda: os.mkfifo(mode)]
        if os.getuid():
            cases.append(lambda: (mode.write_text('warn\n'), mode.chmod(0)))
        for prepare in cases:
            prepare()
            self.assertEqual(notices.setting(self.home, 'mode'), ('off', 'user', False))
            self.silent()
            if mode.is_dir() and not mode.is_symlink():
                mode.rmdir()
            else:
                mode.unlink()
        self.notify.rmdir()
        cases = [lambda: self.notify.write_text(''), lambda: self.notify.symlink_to(self.base)]
        if os.getuid():
            cases.append(lambda: (self.notify.mkdir(), self.notify.chmod(0)))
        for prepare in cases:
            prepare()
            self.assertEqual(notices.setting(self.home, 'mode'), ('off', 'user', False))
            self.silent()
            if self.notify.is_dir() and not self.notify.is_symlink():
                self.notify.rmdir()  # it fails if a line was written
            else:
                self.notify.unlink()

    def test_a_place_that_is_not_private_starts_nothing_and_gets_no_line(self):
        """Its mode file, or the place of the record, could be the choice of another user. The registry refuses it too."""
        self.body('exit 1')
        for prepared in (False, True):
            if prepared:
                self.set('mode', 'warn')
            for path in (self.home, self.notify)[:1 + prepared]:
                for mode in (0o755, 0o777, 0o710):
                    path.chmod(mode)
                    before = sorted(self.home.rglob('*'))
                    for shell, handler in self.each(('H1', 'H2')):
                        with self.subTest(path=path.name, mode=oct(mode)):
                            self.assertEqual(self.wrapper(handler, shell), b'')
                            self.assertEqual((self.runs(), sorted(self.home.rglob('*'))), ([], before))
                path.chmod(0o700)
        self.program('id', 'echo 54321')
        for shell, handler in self.each(('H1', 'H2')):
            self.assertEqual((self.wrapper(handler, shell), self.runs(), self.codes()), (b'', [], []))

    def test_the_wrapper_and_the_registry_accept_the_same_modes(self):
        """Where they differ, one of them is silent, or writes, in a place that the other has judged otherwise."""
        modes = [special | mode for mode in (0o700, 0o710, 0o701, 0o770, 0o707, 0o740, 0o704, 0o720, 0o702)
                 for special in (0, 0o1000, 0o2000, 0o3000, 0o4000, 0o7000)]
        self.set('mode', 'warn')
        self.addCleanup(self.home.chmod, 0o700)
        accepted = set()
        for path in (self.home, self.notify):
            for mode in modes:
                path.chmod(mode)
                if stat.S_IMODE(path.stat().st_mode) != mode:
                    continue  # the system does not let this user set it here
                try:
                    registry._private(path, directory=True)
                    accepted.add(mode)
                except registry.RegistryError:
                    pass
                expected = int(mode in accepted)
                self.assertEqual(notices.setting(self.home, 'mode'), ('warn', 'user', True) if expected else ('off', 'user', False))
                for shell, _ in self.each(('H1',)):
                    with self.subTest(path=path.name, mode=oct(mode)):
                        self.wrapper('H1', shell)
                        self.assertEqual(len(self.runs()), expected)
            path.chmod(0o700)
        self.assertLessEqual({0o700, 0o1700}, accepted)

    def test_a_data_directory_that_is_a_link_starts_nothing(self):
        self.body('exit 1')
        link = self.base / 'link'
        for target in (self.home, self.base / 'none'):
            link.unlink(missing_ok=True)
            link.symlink_to(target)
            for shell, handler in self.each(('H1', 'H2')):
                self.assertEqual(self.wrapper(handler, shell, AGENT_BRAID_HOME=str(link)), b'')
                self.assertEqual((self.runs(), list(self.home.iterdir())), ([], []))

    def test_the_words_that_run(self):
        for content in ('warn', 'warn\n', 'audit', 'audit\n'):
            self.set('mode', content)
            for shell, handler in self.each(('H1', 'H3')):
                self.wrapper(handler, shell)
                self.assertEqual(len(self.runs()), 1)

    def test_the_inbox_switch_stops_h3_to_h6_only(self):
        self.body('exit 1')
        for content in ('off\n', 'warn\n', ''):
            self.set('inbox', content)
            self.silent(HANDLERS[2:])
        for content in ('off\n', 'on\n'):
            self.set('inbox', content)
            for shell, handler in self.each(HANDLERS[:2] if content == 'off\n' else HANDLERS):
                self.wrapper(handler, shell)
                self.assertEqual(self.codes(), [(handler, 'child-failed')])

    def test_the_data_directory_is_the_one_of_the_registry(self):
        """A mode file that says `off` in the directory that Python names must silence the wrapper."""
        program = 'from agent_braid.plugin_registry import home_path; print(home_path())'
        for number, extra in enumerate((
                {'AGENT_BRAID_HOME': None}, {'AGENT_BRAID_HOME': ''}, {'AGENT_BRAID_HOME': '~/tilde'},
                {'AGENT_BRAID_HOME': None, 'XDG_DATA_HOME': str(self.base / 'xdg')})):
            user = self.base / f'user {number}'
            env = {key: value for key, value in self.environment(HOME=str(user), **extra).items() if value is not None}
            home = Path(subprocess.check_output([sys.executable, '-c', program], text=True, cwd=self.base,
                                                env={**env, 'PYTHONPATH': str(ROOT)}).rstrip('\n'))
            with self.subTest(extra=extra):
                self.assertTrue(home.is_relative_to(self.base))
                self.alone(SHELLS[0], HOME=str(user), **extra)
                self.assertEqual(len(self.runs()), 1)
                (home / 'notify').mkdir(parents=True)
                (home / 'notify/mode').write_text('off')
                self.silent(('H2',), HOME=str(user), **extra)

    def linux(self):
        """The wrapper with the branch of the other system, so that both are run on each."""
        path = self.companion / 'scripts/notify-hook.sh'
        text = path.read_text()
        self.assertEqual(text.count('[ -d /System/Library/CoreServices ]'), 1)
        path.write_text(text.replace('[ -d /System/Library/CoreServices ]', 'false'))

    def test_a_data_directory_that_is_not_absolute_turns_the_companion_off(self):
        """It would be below the working directory of the hook, which is the repository of the session."""
        self.body('exit 1')
        (self.base / 'agent-braid').mkdir()
        (self.base / '~someone/x').mkdir(parents=True)
        self.linux()
        before = sorted(self.base.rglob('*'))
        for extra in ({'AGENT_BRAID_HOME': '.'}, {'AGENT_BRAID_HOME': 'user/state'}, {'AGENT_BRAID_HOME': '~someone/x'},
                      {'AGENT_BRAID_HOME': '~', 'HOME': '.'}, {'AGENT_BRAID_HOME': None, 'HOME': '.'}):
            with self.subTest(extra=extra):
                self.silent(('H1', 'H2'), **extra)
                self.assertEqual(sorted(self.base.rglob('*')), before)

    def test_the_data_directory_of_linux(self):
        self.linux()
        default = self.user / '.local/share/agent-braid'  # also for a value that the XDG rules call invalid
        for extra, home in (({}, default), ({'XDG_DATA_HOME': ''}, default), ({'XDG_DATA_HOME': 'user'}, default),
                            ({'XDG_DATA_HOME': str(self.base / 'xdg')}, self.base / 'xdg/agent-braid')):
            with self.subTest(extra=extra):
                self.alone(SHELLS[0], AGENT_BRAID_HOME=None, **extra)
                self.assertEqual(len(self.runs()), 1)
                (home / 'notify').mkdir(parents=True)
                (home / 'notify/mode').write_text('off')
                self.silent(('H2',), AGENT_BRAID_HOME=None, **extra)
                shutil.rmtree(home)


class LookupTests(WrapperCase):
    def expect(self, version, code='runtime-not-found', **extra):
        for shell, handler in self.each(('H1', 'H2')):
            self.assertEqual(self.wrapper(handler, shell, **extra), b'')
            self.assertEqual([line.split()[0] for line in self.runs()], [version] if version else [])
            self.assertEqual(self.codes(), [] if version else [(handler, code)])

    def remove(self):
        shutil.rmtree(self.market / 'agent-braid')

    def test_one_valid_main_plugin(self):
        self.expect('0.1')

    def test_no_main_plugin(self):
        self.remove()
        self.expect(None)

    def test_two_versions_are_none(self):
        self.main_plugin('0.2', "echo '{}'")
        self.expect(None)
        (self.market / 'agent-braid/0.1/.orphaned_at').write_text('')
        self.expect('0.2')

    def test_a_version_without_launch_is_no_candidate(self):
        (self.market / 'agent-braid/0.2').mkdir()
        self.expect('0.1')

    def test_links(self):
        elsewhere = self.main_plugin('0.1', "echo '{}'", market=self.base / 'elsewhere')
        self.launch.unlink()
        self.launch.symlink_to(elsewhere)
        self.expect(None)
        self.remove()
        (self.market / 'agent-braid').mkdir()
        (self.market / 'agent-braid/0.1').symlink_to(elsewhere.parent)
        self.expect(None)
        self.remove()
        (self.market / 'agent-braid').symlink_to(elsewhere.parents[1])
        self.expect(None)

    def test_launch_is_not_a_regular_file(self):
        self.launch.unlink()
        self.launch.mkdir()
        self.expect(None)

    def test_another_owner(self):
        self.program('ls', 'case "$2" in *"plugin cache"*) /bin/ls "$@" | awk \'{ $3 = 54321; print }\' ;; *) exec /bin/ls "$@" ;; esac')
        self.expect(None)

    def test_a_missing_owner(self):
        """Without `id` nothing can be shown to be of this user, the place of the record neither."""
        self.program('id', 'exit 1')
        for shell, handler in self.each(('H1', 'H2')):
            self.assertEqual((self.wrapper(handler, shell), self.runs(), self.codes()), (b'', [], []))

    def test_writable_by_others(self):
        for path in (self.launch, self.launch.parent, self.launch.parents[1]):
            for mode in (0o775, 0o757):
                with self.subTest(path=path.name, mode=oct(mode)):
                    path.chmod(mode)
                    self.expect(None)
                    path.chmod(0o755)
        self.expect('0.1')

    def test_another_marketplace_is_never_searched(self):
        self.remove()
        self.main_plugin('0.1', "echo '{}'", market=self.market.parent / 'another')
        self.main_plugin('0.1', "echo '{}'", market=self.market.parent)
        self.expect(None)

    def test_a_companion_that_the_host_loads_in_place(self):
        source = self.base / 'market/plugins/agent-braid-notify'
        shutil.copytree(COMPANION, source)
        self.main_plugin('0.1', "echo '{}'", market=self.base / 'market/plugins')
        self.expect(None, CLAUDE_PLUGIN_ROOT=str(source))

    def test_a_plugin_root_that_is_reached_through_a_link(self):
        """The marketplace is the one of the real directory, not the one of the name."""
        self.main_plugin('0.3', "echo '{}'", market=self.base / 'elsewhere')
        (self.base / 'elsewhere/agent-braid-notify').mkdir()
        (self.base / 'elsewhere/agent-braid-notify/0.1').symlink_to(self.companion)
        self.expect('0.1', CLAUDE_PLUGIN_ROOT=str(self.base / 'elsewhere/agent-braid-notify/0.1'))

    def test_a_plugin_root_that_is_not_absolute(self):
        """It would be resolved from the working directory of the hook, which is the repository of the session."""
        root = str(self.companion.relative_to(self.base))
        self.assertTrue((self.base / root / '../../agent-braid/0.1/launch').is_file())
        self.expect(None, CLAUDE_PLUGIN_ROOT=root)

    def test_no_program_of_the_repository_of_the_session_starts(self):
        """The hook starts there; an empty or relative entry of PATH names it."""
        planted = self.base / 'planted'
        for name in ('ls', 'id', 'date', 'mkdir', 'sleep'):
            self.executable(self.base / name, f'#!/bin/sh\n: >"{planted}"\nexit 1\n')
        for path in (f'.:{self.bin}:/usr/bin:/bin', f':{self.bin}:/usr/bin:/bin'):
            with self.subTest(path):
                self.expect('0.1', PATH=path)
                self.assertFalse(planted.exists())

    def test_the_environment_names_no_runtime(self):
        other = self.main_plugin('0.9', "echo '{}'", market=self.base / 'elsewhere')
        self.expect('0.1', AGENT_BRAID_PLUGIN_ROOT=str(other.parent))
        self.remove()
        self.expect(None, AGENT_BRAID_PLUGIN_ROOT=str(other.parent))


class RealRuntimeTests(WrapperCase):
    """The real `hook-check` behind the wrapper."""

    def setUp(self):
        super().setUp()
        self.body(f'export PYTHONPATH="{ROOT}"; exec "{sys.executable}" -B -m agent_braid "$@"')

    def test_nothing_to_say(self):
        for shell, handler in self.each():
            self.assertEqual(self.wrapper(handler, shell), b'')
            # The input of this module is a PreToolUse one, and it names no registered repository.
            self.assertEqual(self.codes(), [] if handler in ('H2', 'H4') else [(handler, 'malformed-input')])

    def test_a_damaged_registry_has_one_line(self):
        (self.home / 'registry.json').write_text('{')
        (self.home / 'registry.json').chmod(0o600)
        for shell, _ in self.each(('H2',)):
            self.assertEqual(self.wrapper('H2', shell), b'')
            self.assertEqual(self.codes(), [('H2', 'registry-unreadable')])


class InboxTests(WrapperCase, ForwardCase):
    """SC-015: H3 to H6 with the real `hook-check`, in a registered workspace, and the three states of the viewer."""

    FIELDS = {'H3': {'hook_event_name': 'Stop'},
              'H4': {'hook_event_name': 'PreToolUse', 'tool_name': 'AskUserQuestion', 'tool_use_id': 'c',
                     'tool_input': {'questions': [{'question': 'zq-sentinel'}]}},
              'H5': {'hook_event_name': 'PermissionRequest', 'tool_name': 'Bash', 'tool_input': {'command': 'zq-sentinel'}},
              'H6': {'hook_event_name': 'Notification', 'notification_type': 'idle_prompt', 'message': 'zq-sentinel'}}

    def setUp(self):
        WrapperCase.setUp(self)
        (self.base / 'xdg').mkdir(mode=0o700)
        self.runtime = self.base / 'xdg' / RUNTIME_DIR_NAME
        (self.bin / 'git').symlink_to(shutil.which('git'))
        self.repo = self.user / 'repo'
        git('init', '-q', '-b', 'main', self.repo)
        preview = registry.plan_setup(self.home, [self.repo])
        registry.apply(self.home, preview, preview['previewDigest'])
        # The time limit is the one of the product: 1.5 s of `hook-check`, inside the 3 s of the watchdog.
        self.program('sleep', 'exec /bin/sleep "$@"')
        self.body(f'export PYTHONPATH="{ROOT}"; exec "{sys.executable}" -B -m agent_braid "$@"')

    def run_all(self, shell):
        """The seconds from the start of the four handlers, which run together, until the last one has ended."""
        begin = time.monotonic()
        running = [(self.start(handler, shell, XDG_RUNTIME_DIR=str(self.base / 'xdg')), fields)
                   for handler, fields in self.FIELDS.items()]
        for process, fields in running:
            value = json.dumps({'session_id': 's', 'cwd': str(self.repo), **fields}).encode()
            for step in (lambda: process.stdin.write(value), process.stdin.close):
                with suppress(BrokenPipeError):  # a wrapper that has nothing to do does not read
                    step()
        for process, _ in running:
            self.assertEqual((process.stdout.read(), process.stderr.read(), process.wait(20)), (b'', b'', 0))
            process.stdout.close()
            process.stderr.close()
        return time.monotonic() - begin

    def test_no_viewer_a_viewer_and_a_stalled_one(self):
        for shell in SHELLS:
            with self.subTest(shell=shell):
                cost = self.run_all(shell)
                self.assertEqual(self.codes(), [])
                listener = Listener(self, b'HTTP/1.0 204 No Content\r\n\r\n')
                self.credentials(listener.port)
                self.run_all(shell)
                self.assertEqual(self.codes(), [])
                bodies = [json.loads(request.partition(b'\r\n\r\n')[2]) for request in listener.requests]
                self.assertEqual(sorted(body['handler'] for body in bodies), sorted(self.FIELDS))
                self.assertEqual({body['branch'] for body in bodies}, {'main'})
                self.assertNotIn(b'zq-sentinel', b''.join(listener.requests))
                shutil.rmtree(self.runtime)
                self.credentials(Listener(self).port)
                self.assertLess(self.run_all(shell), max(5, 4 + 4 * cost))  # as in `slow`
                self.assertEqual(sorted(self.codes()), [(handler, 'timeout') for handler in self.FIELDS])
                shutil.rmtree(self.runtime)

    def test_the_switch_is_the_one_that_the_command_writes(self):
        listener = Listener(self, b'HTTP/1.0 204 No Content\r\n\r\n')
        self.credentials(listener.port)
        notices.store(self.home, notices.INBOX, 'off')
        self.run_all(SHELLS[0])
        self.assertEqual((self.runs(), self.codes(), listener.requests), ([], [], []))


if __name__ == '__main__':
    unittest.main()
