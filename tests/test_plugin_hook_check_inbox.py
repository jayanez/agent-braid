# SPDX-License-Identifier: AGPL-3.0-only
"""The inbox handlers H3 to H6 of `plugin hook-check` (SPEC-094 T010; SC-015, SC-022), through the real command.

The inputs have the field names that the host probe logged (O4.5), with a `zq-` sentinel in every value that must not
travel. The viewer is this checkout's `agent-braid view serve`; the other listeners keep what they receive. No host runs.
"""
import json
import os
from pathlib import Path
import resource
import shutil
import signal
import subprocess
import sys
import time
import unittest
from unittest import mock

from agent_braid import plugin_hook_check, plugin_notices as notices
from agent_braid.view_cli import RUNTIME_DIR_NAME
from agent_braid.view_serve import INGEST_TOKEN_NAME, SOCKET_PREFIX
from tests import test_plugin_hook_check as hook_tests
from tests.test_plugin_register import git, tree
from tests.test_view_forward import SLACK, TOKEN, ForwardCase, Listener
from tests.view_http_helpers import http_request, read_headers

ACCEPT = b'HTTP/1.0 204 No Content\r\n\r\n'
HANDLERS = ('H3', 'H4', 'H5', 'H6')
WIDE = 15  # seconds; most tests are about what is sent, and TimeTests about when
# What only a run that sends may load.
VIEWER = {'agent_braid.view_forward', 'agent_braid.view_hooks', 'agent_braid.view_inbox', 'agent_braid.view_serve',
          'http.server', 'socketserver'}
# The driver of the other handlers, whose time limit for these ones a test can set too.
LAST = 'sys.addaudithook(audit)\n'
DRIVER = hook_tests.DRIVER.replace(
    LAST, f"hook.INBOX_DEADLINE = float(os.environ.pop('TEST_INBOX_DEADLINE', hook.INBOX_DEADLINE))\n{LAST}")


class InboxCase(hook_tests.Base, ForwardCase):
    def setUp(self):
        hook_tests.Base.setUp(self)
        self.xdg = self.base / 'xdg'
        self.xdg.mkdir(mode=0o700)
        self.runtime = self.xdg / RUNTIME_DIR_NAME
        for patch in (mock.patch.object(hook_tests, 'DRIVER', DRIVER),
                      mock.patch.dict(os.environ, {'HOME': str(self.user), 'XDG_RUNTIME_DIR': str(self.xdg),
                                                   'AGENT_BRAID_HOME': str(self.home), 'PYTHONDONTWRITEBYTECODE': '1'})):
            patch.start()
            self.addCleanup(patch.stop)
        self.transcript = self.base / 'zq-transcript'
        self.transcript.write_text('zq-said')

    def start(self, handler='H3', stand_in='none', where=None, **environment):
        return super().start(handler, stand_in, where, **{'XDG_RUNTIME_DIR': self.xdg, 'TEST_INBOX_DEADLINE': WIDE,
                                                          **environment})

    def input(self, handler='H3', cwd=None, **changes):
        text = {'questions': [{'question': 'zq-question', 'header': 'zq-header', 'options': [{'label': 'zq-option'}]}]}
        own = {'H3': {'hook_event_name': 'Stop', 'stop_hook_active': False, 'background_tasks': [],
                      'last_assistant_message': 'zq-message'},
               'H4': {'hook_event_name': 'PreToolUse', 'tool_name': 'AskUserQuestion', 'tool_input': text,
                      'tool_use_id': 'zq-call', 'agent_id': 'zq-agent', 'agent_type': 'zq-type'},
               'H5': {'hook_event_name': 'PermissionRequest', 'tool_name': 'Bash', 'tool_input': {'command': 'zq-command'},
                      'permission_suggestions': ['zq-rule'], 'tool_use_id': 'zq-call', 'agent_id': 'zq-agent'},
               'H6': {'hook_event_name': 'Notification', 'notification_type': 'permission_prompt', 'message': 'zq-notice',
                      'title': 'zq-title', 'tool_use_id': 'zq-call', 'agent_id': 'zq-agent'}}[handler]
        return {'session_id': 'zq-session', 'prompt_id': 'zq-prompt', 'prompt': 'zq-prompt', 'text': 'zq-text',
                'transcript_path': str(self.transcript), 'scratchpad_dir': '/zq-scratch', 'cwd': str(cwd or self.repo),
                **own, **changes}

    def hook(self, handler='H3', stand_in='none', value=None, where=None, **environment):
        return super().hook(handler, stand_in, value, where, **environment)

    def envelope(self, handler, branch='main'):
        own = {'H3': {'event': 'Stop'},
               'H4': {'event': 'PreToolUse', 'toolName': 'AskUserQuestion', 'toolUseId': 'zq-call', 'agentId': 'zq-agent'},
               'H5': {'event': 'PermissionRequest', 'toolName': 'Bash'},
               'H6': {'event': 'Notification', 'notificationType': 'permission_prompt'}}[handler]
        return {'v': 1, 'handler': handler, 'sessionId': 'zq-session', 'branch': branch, **own}

    def listener(self, answer=ACCEPT, **options):
        """A listener that the runtime directory names as the one running viewer."""
        listener = Listener(self, answer, **options)
        self.credentials(listener.port)
        return listener

    def taken(self, listener):
        """The bodies that the listener received since the last call."""
        requests, listener.requests = listener.requests, []
        return [json.loads(request.partition(b'\r\n\r\n')[2]) for request in requests]

    def failed(self, handler, code, mode='warn'):
        self.assertEqual(self.lines(), [f'{handler} {mode} no-opinion none guard-error:{code}'])


class EnvelopeTests(InboxCase):
    def test_each_handler_posts_its_closed_fields_and_nothing_else(self):
        listener = self.listener()
        before = tree(self.repo), tree(self.home), tree(self.xdg)
        for handler in HANDLERS:
            with self.subTest(handler):
                self.assertEqual(self.hook(handler), '{}')
                self.assertEqual(self.taken(listener), [self.envelope(handler)])
                self.assertEqual(self.lines(), [])
                self.assertEqual((tree(self.repo), tree(self.home), tree(self.xdg)), before)
                self.assertEqual(self.written() - {os.devnull}, set())
                self.assertEqual(list(self.temporary.iterdir()), [])  # no directory of its own either
                self.assertEqual(self.git_log.read_text(), f'{self.repo}|-C / version|\n' + ''.join(
                    f'{self.repo}|-C {self.repo} {command}|\n'
                    for command in ('rev-parse --show-toplevel --git-common-dir', 'symbolic-ref --quiet HEAD')))
                self.assertEqual([row[2] for row in self.trace('subprocess.Popen')], [str(self.repo)] * 3)

    def test_a_question_without_an_agent_and_every_registered_notification(self):
        listener = self.listener()
        for missing in ({}, {'agent_id': None}):
            value = self.input('H4')
            del value['agent_id']
            self.hook('H4', value={**value, **missing})
            self.assertEqual([set(body) for body in self.taken(listener)], [set(self.envelope('H4')) - {'agentId'}])
        kinds = json.loads((hook_tests.ROOT / 'integrations/agent-braid-notify/hooks/hooks.json').read_text())
        for kind in kinds['hooks']['Notification'][0]['matcher'].split('|'):
            self.hook('H6', value=self.input('H6', notification_type=kind))
            self.assertEqual([body['notificationType'] for body in self.taken(listener)], [kind])
        self.hook('H5', value=self.input('H5', tool_name='mcp__a-b__c_d'))
        self.assertEqual([body['toolName'] for body in self.taken(listener)], ['mcp__a-b__c_d'])
        self.assertEqual(self.lines(), [])

    def test_the_branch_is_the_one_of_the_registered_checkout(self):
        listener = self.listener()
        worktree = self.user / 'worktree'
        git('-C', self.repo, 'worktree', 'add', '-q', worktree, 'side')
        self.register(self.repo, [worktree])
        (worktree / 'deep').mkdir()
        other = self.repository('other')
        git('-C', other, 'switch', '-q', '-c', 'foreign')
        for cwd, branch in ((worktree / 'deep', 'side'), (self.repo, 'main')):
            self.hook(value=self.input(cwd=cwd), where=cwd, GIT_DIR=other / '.git', GIT_WORK_TREE=other)
            self.assertEqual(self.taken(listener), [self.envelope('H3', branch)])
            self.assertNotIn('deep', self.git_log.read_text())

    def test_a_branch_that_the_viewer_cannot_show_is_sent_as_unknown(self):
        listener = self.listener()
        git('-C', self.repo, 'tag', 'twin', 'side')
        head = self.repo / '.git' / 'HEAD'
        good = head.read_bytes()
        marker = self.base / 'ran'
        shell = f'a$(touch${{IFS}}{marker});`x`|&\'"<>'
        for name, sent in ((b'twin', 'twin'), ('añadir/ñandú-🧵'.encode(), 'añadir/ñandú-🧵'), (shell.encode(), shell),
                           (b'-c', '-c'), (b'refs/heads/x', 'refs/heads/x'), (b'a' * 200 + b'/' + b'b' * 55, 'a' * 200 + '/' + 'b' * 55),
                           (b'a' * 200 + b'/' + b'b' * 56, None), ('a\u202eb'.encode(), None), (b'a\xffb', None)):
            with self.subTest(name=name[:40]):
                head.write_bytes(b'ref: refs/heads/' + name + b'\n')  # none of these exists: a branch before its first commit
                self.assertEqual(self.hook(), '{}')
                self.assertEqual([body['branch'] for body in self.taken(listener)], [sent])
                self.assertEqual(self.lines(), [])
        self.assertFalse(marker.exists())
        for content in (b'ref: refs/bisect/x\n', subprocess.check_output(['git', '-C', self.repo, 'rev-parse', 'side'])):
            head.write_bytes(content)  # no branch; a detached HEAD
            self.hook()
            self.assertEqual(self.taken(listener), [self.envelope('H3', None)])
        head.write_bytes(good)
        empty = self.user / 'empty'
        git('init', '-q', '-b', 'first', empty)
        self.register(empty)
        self.hook(value=self.input(cwd=empty))
        self.assertEqual(self.taken(listener), [self.envelope('H3', 'first')])

    def test_the_repository_and_the_user_cannot_run_a_program(self):
        marker = self.hostile(self.repo)
        listener = self.listener()
        self.hook()
        self.assertEqual(self.taken(listener), [self.envelope('H3')])
        self.assertFalse(marker.exists())


class ViewerTests(InboxCase):
    """The states of the viewer, with the real one where there is one."""

    def rows(self, port, cookie):
        return json.loads(http_request(port, 'GET', '/pending', cookie)[2])['rows']

    def test_a_running_viewer_shows_the_four_rows(self):
        _, port, url = self.viewer()
        cookie = read_headers(port, url)
        for number, handler in enumerate(HANDLERS):
            self.assertEqual(self.hook(handler, value=self.input(handler, session_id=f'zq-session-{number}')), '{}')
        rows = self.rows(port, cookie)
        self.assertEqual([(row['type'], row['toolName'], row['branch']) for row in rows],
                         [('turn-ended', None, 'main'), ('question', 'AskUserQuestion', 'main'),
                          ('approval', 'Bash', 'main'), ('attention', None, 'main')])
        self.assertNotIn('zq-', json.dumps(rows))
        self.assertEqual(self.lines(), [])

    def test_the_text_in_the_four_combinations_of_the_switches(self):
        """SC-040: only with both on, only the question strings, and nowhere but in `GET /pending`."""
        asked = {'questions': [{'question': 'zq-question one', 'header': 'zq-header', 'options': [{'label': 'zq-option', 'description': 'zq-more'}]},
                               {'question': 'and two'}], 'answers': {'zq-question one': 'zq-answer'}}
        for options in ((), ('--inbox-text',)):
            process, port, url = self.viewer(*options, '--telemetry', 'local')  # its store is in AGENT_BRAID_HOME, below the base of the test
            cookie = read_headers(port, url)
            for source in ('off', 'on'):
                with self.subTest(viewer=options, source=source):
                    notices.store(self.home, notices.INBOX_TEXT, source)
                    self.assertEqual(self.hook('H4', value=self.input('H4', tool_use_id=source, tool_input=asked)), '{}')
                    self.assertEqual(self.lines(), [])
                    self.assertNotIn('zq-', json.dumps(self.trace('subprocess.Popen')) + self.git_log.read_text())
                    _, response, body = http_request(port, 'GET', '/pending', cookie)
                    self.assertEqual(response.getheader('Cache-Control'), 'no-store')
                    [*_, row] = json.loads(body)['rows']
                    shown = 'zq-question one and two' if options and source == 'on' else None
                    self.assertEqual((row['type'], row.get('text')), ('question', shown))
                    self.assertNotIn(b'zq-', body.replace(b'zq-question', b''))
                    self.assertNotIn(b'zq-', http_request(port, 'GET', '/snapshot', cookie)[2])
                    self.assertEqual(http_request(port, 'GET', '/', cookie)[0], 200)
            process.terminate()
            self.assertNotIn('zq-', process.stdout.read())
            process.wait(10)
        self.assertTrue(any(path.is_file() for path in (self.home / 'telemetry').rglob('*')))
        holding = [path for path in self.base.rglob('*') if path.is_file() and b'zq-question' in path.read_bytes()]
        self.assertEqual([path for path in holding if path != self.transcript], [])

    def test_a_very_long_question_is_cut_and_keeps_its_row(self):
        notices.store(self.home, notices.INBOX_TEXT, 'on')
        _, port, url = self.viewer('--inbox-text')
        self.assertEqual(self.hook('H4', value=self.input('H4', tool_input={'questions': [{'question': 'q' * 20_000}]})), '{}')
        self.assertEqual(self.lines(), [])
        self.assertEqual([row['text'] for row in self.rows(port, read_headers(port, url))], ['q' * 2000])

    def test_a_source_switch_that_cannot_be_read_and_a_call_without_a_question_send_no_text(self):
        listener = self.listener()
        notices.store(self.home, notices.INBOX_TEXT, 'on')
        for handler in ('H3', 'H5', 'H6'):  # only H4 has one, also when another input carries the same field
            self.hook(handler, value=self.input(handler, tool_input=self.input('H4')['tool_input']))
        self.assertEqual(self.taken(listener), [self.envelope(handler) for handler in ('H3', 'H5', 'H6')])
        for call in (None, 'zq-text', {}, {'questions': None}, {'questions': 'zq-text'}, {'questions': []},
                     {'questions': ['zq-text', {'question': 7}, {'question': ''}, {'header': 'zq-header'}]}):
            self.hook('H4', value=self.input('H4', tool_input=call))
            self.assertEqual(self.taken(listener), [self.envelope('H4')])
        (self.home / 'notify' / notices.INBOX_TEXT).write_text('maybe')
        self.hook('H4')
        self.assertEqual(self.taken(listener), [self.envelope('H4')])
        self.assertEqual(self.lines(), [])

    def test_the_text_leaves_only_for_a_viewer_that_shows_it(self):
        notices.store(self.home, notices.INBOX_TEXT, 'on')
        listener = self.listener()
        self.assertEqual(self.hook('H4'), '{}')
        self.assertEqual((self.lines(), self.taken(listener)), ([], [self.envelope('H4')]))

    def test_no_run_writes_a_core_file_with_the_input_of_the_host(self):
        """Finding Q9: the question, also with the switch for the text off, and what the other handlers read: a command, a last message."""
        script = ('import json, resource, sys\nfrom agent_braid import plugin_hook_check as hook\n'
                  'def look(read):\n'
                  '    def looking(*given):\n'
                  '        print(resource.getrlimit(resource.RLIMIT_CORE), file=sys.stderr)\n'
                  '        return read(*given)\n'
                  '    return looking\n'
                  'hook._envelope, hook._fields = look(hook._envelope), look(hook._fields)\nhook.main(sys.argv[1])\n')
        limit = resource.getrlimit(resource.RLIMIT_CORE)[1]
        self.assertNotEqual(limit, 0, 'the test cannot see a change')
        for handler in ('H1', 'H2', *HANDLERS):
            value = self.input(handler) if handler in HANDLERS else hook_tests.Base.input(self, handler)
            done = subprocess.run([sys.executable, '-c', script, handler], cwd=hook_tests.ROOT, input=json.dumps(value),
                                  capture_output=True, text=True, timeout=30,
                                  preexec_fn=lambda: resource.setrlimit(resource.RLIMIT_CORE, (limit, limit)))
            self.assertEqual((handler, done.stderr), (handler, '(0, 0)\n'))

    def test_no_viewer_or_more_than_one_is_not_a_failure(self):
        self.assertEqual(self.hook(), '{}')
        self.assertEqual((self.lines(), self.trace('socket.connect')), ([], []))
        listeners = [self.listener(), self.listener()]
        for handler in HANDLERS:
            self.assertEqual(self.hook(handler), '{}')
            self.assertEqual((self.lines(), self.trace('socket.connect')), ([], []))
        self.assertEqual([listener.requests for listener in listeners], [[], []])

    def test_a_foreign_listener_on_the_port_of_a_killed_viewer_receives_nothing(self):
        process, port, _ = self.viewer()
        process.kill()
        process.wait(10)
        self.assertEqual(self.owner_files(), [port])
        foreign = Listener(self, ACCEPT, port=port)
        for handler in HANDLERS:
            self.assertEqual(self.hook(handler), '{}')
            self.assertEqual((self.lines(), self.trace('socket.connect')), ([], []))
        self.assertEqual(foreign.requests, [])  # not even a connection

    def test_a_failure_of_the_sender_has_one_line_and_no_second_try(self):
        for answer in (b'HTTP/1.0 503 Busy\r\n\r\n', b'HTTP/1.0 200 OK\r\n\r\n', b''):
            listener = self.listener(answer)
            self.assertEqual(self.hook('H5'), '{}')
            self.failed('H5', 'internal')
            self.assertEqual(self.taken(listener), [self.envelope('H5')])
            shutil.rmtree(self.runtime)
        listener = self.listener()
        listener.stop()
        (self.runtime / f'{SOCKET_PREFIX}{listener.port}').unlink()  # a locked file names a viewer without a socket
        self.assertEqual(self.hook('H6'), '{}')
        self.failed('H6', 'internal')
        (self.runtime / INGEST_TOKEN_NAME).unlink()
        self.assertEqual(self.hook('H4'), '{}')
        self.failed('H4', 'internal')


class SilenceTests(InboxCase):
    """When nothing may be sent, no connection is opened."""

    def setUp(self):
        super().setUp()
        self.answering = self.listener()

    def nothing_started(self):
        self.assertEqual((self.answering.requests, self.git_log.read_text(), self.trace('subprocess.Popen')), ([], '', []))
        self.assertFalse([row for row in map(json.loads, self.trace_file.read_text().splitlines())
                          if row[0].startswith('socket.')])

    def test_outside_a_registered_workspace_nothing_starts_and_nothing_is_opened(self):
        unregistered = self.repo / '.claude' / 'worktrees' / 'x'
        git('-C', self.repo, 'worktree', 'add', '-q', '--detach', unregistered)
        nested, other, link = self.repository('w/nested'), self.repository('other'), self.user / 'link'
        link.symlink_to(self.repo)
        for cwd in (other, unregistered, nested, link, self.user, self.repo / 'gone', self.repo / 'file', f'{self.repo}/',
                    'w', '', '\0', '/'):
            for handler in HANDLERS if cwd in (other, unregistered) else ('H3',):
                with self.subTest(cwd=str(cwd), handler=handler):
                    where = cwd if isinstance(cwd, Path) and cwd.is_dir() else None
                    self.assertEqual(self.hook(handler, value={**self.input(handler), 'cwd': str(cwd)}, where=where), '{}')
                    self.nothing_started()
                    self.assertEqual(self.lines(), [])
                    self.assertFalse([row for row in self.trace('open') if str(row[1]).startswith(
                        (str(self.repo), str(other), str(link), str(self.xdg)))])

    def test_a_root_where_git_reads_another_repository_sends_nothing(self):
        outer = self.repository('outer')
        inside = outer / 'inside'
        git('init', '-q', '-b', 'main', inside)
        self.register(inside)
        shutil.rmtree(inside / '.git')
        (inside / '.git').mkdir()
        for handler in HANDLERS:
            with self.subTest(handler=handler):
                self.assertEqual(self.hook(handler, value={**self.input(handler), 'cwd': str(inside)}, where=inside), '{}')
                self.assertNotIn('symbolic-ref', self.git_log.read_text())
                self.assertEqual((self.taken(self.answering), self.lines()), ([], []))

    def test_a_git_directory_that_is_exchanged_during_the_question_sends_nothing(self):
        private, real = self.repository('private'), shutil.which('git')
        git('-C', private, 'switch', '-q', '-c', 'secret-branch')
        entry, away = self.repo / '.git', self.base / 'away'
        self.fake_git(f'case "$*" in *symbolic-ref*) ;; *) exec {real} "$@";; esac\n'
                      f'mv {entry} {away}; ln -s {private}/.git {entry}\n{real} "$@"; code=$?\n'
                      f'rm {entry}; mv {away} {entry}; exit $code')
        for handler in HANDLERS:
            with self.subTest(handler=handler):
                self.assertEqual(self.hook(handler), '{}')
                self.assertIn('symbolic-ref', self.git_log.read_text())
                self.assertEqual((self.taken(self.answering), self.lines()), ([], []))

    def test_a_registered_root_whose_git_file_names_another_repository_sends_nothing(self):
        private, pointer = self.repository('private'), self.repository('pointer')
        self.register(pointer)
        shutil.rmtree(pointer / '.git')
        (pointer / '.git').write_text(f'gitdir: {private}/.git\n')
        for handler in HANDLERS:
            with self.subTest(handler=handler):
                self.assertEqual(self.hook(handler, value={**self.input(handler), 'cwd': str(pointer)}, where=pointer), '{}')
                self.nothing_started()
                self.assertEqual(self.lines(), [])
                self.assertFalse([row for row in self.trace('open') if str(row[1]).startswith(str(private))])

    def test_the_mode_and_the_switch(self):
        for name, value in ((notices.MODE, 'off'), (notices.INBOX, 'off')):
            notices.store(self.home, name, value)
            for handler in HANDLERS:
                for raw in (None, b'not json'):
                    self.assertEqual(self.hook(handler, value=raw), '{}')
                    self.nothing_started()
            self.assertEqual([path.name for path in (self.home / 'notify').iterdir()], [name])
            notices.store(self.home, name, 'audit' if name == notices.MODE else 'on')
            self.hook()
            self.assertEqual(self.taken(self.answering), [self.envelope('H3')])
            self.hook(value=b'')
            self.failed('H3', 'malformed-input', 'audit' if name == notices.MODE else 'warn')

    def test_the_other_handlers_do_not_obey_the_switch(self):
        notices.store(self.home, notices.INBOX, 'off')
        self.assertEqual(self.hook('H1', value=b''), '{}')
        self.failed('H1', 'malformed-input')

    def test_malformed_and_oversize_input(self):
        def without(handler, *names):
            return {key: value for key, value in self.input(handler).items() if key not in names}

        large = json.dumps(self.input('H5', tool_input={'command': 'x' * (1024 * 1024)})).encode()
        for handler, value, code in (
                *((handler, raw, 'malformed-input') for handler in HANDLERS for raw in (b'', b'[]', b'\xff')),
                ('H3', b'[' * 200_000, 'malformed-input'), ('H3', b' ' * (1024 * 1024 + 1), 'over-bound'),
                ('H5', large, 'over-bound'),
                *((handler, self.input(event), 'malformed-input') for handler, event in zip(HANDLERS, (*HANDLERS[1:], 'H3'))),
                *((handler, without(handler, name), 'malformed-input') for handler in HANDLERS for name in ('cwd', 'session_id')),
                ('H3', self.input(cwd=None) | {'cwd': 7}, 'malformed-input'), ('H3', self.input(session_id=7), 'malformed-input'),
                ('H3', self.input(session_id=''), 'malformed-input'), ('H3', self.input(session_id='s' * 20_000), 'malformed-input'),
                ('H4', without('H4', 'tool_use_id'), 'malformed-input'), ('H4', self.input('H4', tool_name='Bash'), 'malformed-input'),
                ('H4', self.input('H4', agent_id={'a': 1}), 'malformed-input'), ('H5', without('H5', 'tool_name'), 'malformed-input'),
                ('H5', self.input('H5', tool_name='/zq path'), 'malformed-input'),
                ('H5', self.input('H5', tool_name=['Bash']), 'malformed-input'),
                ('H6', self.input('H6', notification_type='auth_success'), 'malformed-input'),
                ('H6', without('H6', 'notification_type'), 'malformed-input')):
            with self.subTest(handler=handler, value=repr(value)[:60]):
                self.assertEqual(self.hook(handler, value=value), '{}')
                self.failed(handler, code)
                self.assertEqual((self.answering.requests, self.trace('socket.connect')), ([], []))

    def test_what_a_killed_check_left_is_swept_here_too(self):
        old = self.temporary / f'{notices.TEMPORARY_PREFIX}old'
        for cwd in (self.user, self.repo):
            old.mkdir(mode=0o700)
            os.utime(old, (0, 0))
            self.hook(value=self.input(cwd=cwd))
            self.assertFalse(old.exists())

    def test_an_unreadable_registry_and_a_failing_git(self):
        self.assertEqual(self.hook(PATH=self.temporary), '{}')
        self.failed('H3', 'git-unavailable')
        for body in ('exit 128', 'echo git version 2.30.9'):
            self.fake_git(body)
            self.assertEqual(self.hook(), '{}')
            self.failed('H3', 'git-unavailable')
        (self.home / 'registry.json').write_bytes(b'{')
        self.git_log.write_text('')
        self.assertEqual(self.hook(), '{}')
        self.failed('H3', 'registry-unreadable')
        self.nothing_started()

    def test_the_viewer_modules_are_loaded_only_to_send(self):
        def loaded(handler, cwd):
            value = hook_tests.Base.input(self, handler, cwd) if handler in ('H1', 'H2') else self.input(handler, cwd)
            done = subprocess.run([sys.executable, '-X', 'importtime', '-m', 'agent_braid', 'plugin', 'hook-check', '--handler',
                                   handler], cwd=hook_tests.ROOT, input=json.dumps(value), capture_output=True, text=True)
            self.assertEqual(done.returncode, 0)
            return {line.rpartition('|')[2].strip() for line in done.stderr.splitlines()
                    if line.rpartition('|')[2].strip() in VIEWER}

        for handler, cwd in (('H1', self.repo), ('H2', self.repo), ('H3', self.user)):
            self.assertEqual(loaded(handler, cwd), set(), handler)
        self.assertEqual(loaded('H3', self.repo), VIEWER)


class SecretTests(InboxCase):
    def test_no_content_identifier_or_token_leaves_but_in_the_request(self):
        """SC-022, SC-014: the listing is taken while the request is open."""
        listing, environments = [], self.base / 'environments'

        def look():
            shown = subprocess.run(['ps', '-ww', '-o', 'args=', '-p', str(self.process.pid)], capture_output=True, text=True)
            environment = Path(f'/proc/{self.process.pid}/environ')
            listing.append(shown.stdout + (environment.read_bytes().decode(errors='replace') if environment.exists() else ''))

        self.fake_git(f'env >> {environments}\nexec {shutil.which("git")} "$@"')
        listener = Listener(self, on_request=look)
        self.credentials(listener.port)
        for handler in HANDLERS:
            with self.subTest(handler):
                self.process = self.start(handler, TEST_INBOX_DEADLINE=3)
                out, err = self.process.communicate(json.dumps(self.input(handler)).encode(), timeout=30)
                self.assertEqual((out, err, self.process.returncode), (b'{}\n', b'', 0))
                self.assertIn(handler, listing[-1])  # the listing is of the right process
                self.assertIn(b'Authorization: Bearer ' + TOKEN.encode(), listener.requests[-1])
                self.assertNotIn(b'zq-', listener.requests[-1].replace(b'zq-session', b'').replace(b'zq-call', b'')
                                 .replace(b'zq-agent', b''))
                record = ''.join(path.read_text() for path in (self.home / 'notify').iterdir())
                self.assertIn('guard-error:timeout', record)
                arguments = json.dumps(self.trace('subprocess.Popen')) + self.git_log.read_text()
                for shown in (listing[-1], record, arguments, environments.read_text()):
                    self.assertNotIn(TOKEN, shown)
                    self.assertNotIn('zq-', shown)
                for shown in (record, environments.read_text()):
                    self.assertNotIn(str(self.repo), shown.replace(f'PWD={self.repo}', ''))
                self.assertNotIn(str(self.transcript), {row[1] for row in self.trace('open')})
        holding = [path for path in self.base.rglob('*') if path.is_file() and TOKEN.encode() in path.read_bytes()]
        self.assertEqual(holding, [self.runtime / INGEST_TOKEN_NAME])


class TimeTests(InboxCase):
    """REQ-015, REQ-042: the handler ends by its own limit of 1.5 s, and no later than 2 s."""

    def setUp(self):
        super().setUp()
        self.assertEqual(plugin_hook_check.INBOX_DEADLINE, 1.5)

    def timed(self, handler='H3', **environment):
        begin = time.monotonic()
        self.assertEqual(self.hook(handler, TEST_INBOX_DEADLINE=1.5, **environment), '{}')
        return time.monotonic() - begin

    def test_a_viewer_that_never_answers(self):
        cost = self.timed()  # no viewer: what a start costs on this machine now
        self.lines()
        listener = self.listener(None)
        for handler in HANDLERS:
            with self.subTest(handler):
                elapsed = self.timed(handler)
                self.assertGreater(elapsed, 1.4)
                self.assertLess(elapsed, 2 + cost + SLACK)
                self.failed(handler, 'timeout')
        self.assertLessEqual(len(listener.requests), len(HANDLERS))

    def test_a_git_that_never_ends(self):
        listener = self.listener()
        program = self.base / 'sleeping'
        program.write_text('#!/bin/sh\ntrap "" TERM\nwhile :; do sleep 1; done\n')
        program.chmod(0o755)
        self.fake_git(f'exec {program}')
        self.assertLess(self.timed(), 2 + 2 * SLACK)
        self.failed('H3', 'timeout')
        self.assertEqual(listener.requests, [])
        self.assertEqual(subprocess.run(['pgrep', '-f', str(program)], capture_output=True).stdout, b'')

    def test_the_limit_is_its_own_and_not_the_one_of_the_other_handlers(self):
        self.listener(on_request=lambda: time.sleep(plugin_hook_check.DEADLINE + 0.5))
        self.assertEqual(self.hook(), '{}')
        self.assertEqual(self.lines(), [])

    def test_the_end_after_the_limit_leaves_room_within_two_seconds(self):
        run = plugin_hook_check._InboxRun('H3')
        with mock.patch.object(signal, 'setitimer') as timer:
            for number in (signal.SIGALRM, signal.SIGTERM):  # the second one must not give it more time
                run._stop(number, None)
        *_, (_, grace) = [call.args for call in timer.call_args_list]
        self.assertLessEqual(plugin_hook_check.INBOX_DEADLINE + grace, 1.75)
        self.assertEqual(timer.call_count, 2)

    def test_a_signal_while_git_runs(self):
        started = self.base / 'started'
        self.fake_git(f'touch {started}\nexec sleep {WIDE}')
        process = self.start()
        process.stdin.write(json.dumps(self.input()).encode())
        process.stdin.close()
        limit = time.monotonic() + WIDE
        while not started.exists() and time.monotonic() < limit:
            time.sleep(0.01)
        begin = time.monotonic()
        process.send_signal(signal.SIGTERM)
        self.ends(process, begin, 0.5)

    def test_a_signal_and_an_input_that_never_ends(self):
        arrived = []
        self.listener(None, on_request=lambda: arrived.append(time.monotonic()))
        process = self.start()
        process.stdin.write(json.dumps(self.input()).encode())
        process.stdin.close()
        limit = time.monotonic() + WIDE
        while not arrived and time.monotonic() < limit:
            time.sleep(0.01)
        process.send_signal(signal.SIGTERM)
        self.ends(process, arrived[0], 0.5)
        begin = time.monotonic()
        process = self.start(TEST_INBOX_DEADLINE=1.5)
        self.addCleanup(process.stdin.close)
        self.ends(process, begin, 2 + SLACK)

    def ends(self, process, since, seconds):
        for stream in (process.stdout, process.stderr):
            self.addCleanup(stream.close)
        self.addCleanup(process.kill)
        self.assertEqual(process.wait(20), 0)
        self.assertLess(time.monotonic() - since, seconds + SLACK)
        self.assertEqual((process.stdout.read(), process.stderr.read()), (b'{}\n', b''))
        self.failed('H3', 'timeout')


if __name__ == '__main__':
    unittest.main()
