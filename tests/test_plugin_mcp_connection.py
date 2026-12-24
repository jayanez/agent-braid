# SPDX-License-Identifier: AGPL-3.0-only
"""One plugin connection: parallel calls, registry changes of other workspaces, damaged registries and replaced packages."""
import asyncio
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import threading
import time
from types import SimpleNamespace
import unittest
from unittest import mock

from agent_braid import plugin_mcp, telemetry_audit
from agent_braid.plugin_mcp import PluginRouter
from agent_braid.plugin_registry import RegistryError, RegistryStale, apply, load, plan_setup
from tests import test_plugin_registry as registry_tests

ROOT = Path(__file__).resolve().parents[1]
SAMPLE = json.loads((ROOT / 'examples/analysis/file-edits.json').read_text())


class ConnectionTestCase(unittest.TestCase):
    setUp = registry_tests.PluginRegistryTests.setUp
    install = registry_tests.PluginRegistryTests.install
    second_repo = registry_tests.PluginRegistryTests.second_repo

    def ids(self):
        return {Path(row['sourceRoot']): row['workspaceId'] for row in load(self.home)['workspaces']}

    def setup_registry(self, sources=(), **changes):
        preview = plan_setup(self.home, list(sources), **changes)
        apply(self.home, preview, preview['previewDigest'])

    def busy(self, router):
        """Hold the connection as a call that runs alone does."""
        return router.admission.turn(alone=True, cancelled=threading.Event())

    def analyze(self, router, identifier, cancelled=None):
        return router.invoke('analyze-work', {'workspaceId': identifier, 'kind': 'aim', 'request': SAMPLE},
                             cancelled or threading.Event())


def git_request(repo):
    """Two branches of `repo` that edit different files, as a kind=git request."""
    def git(*args):
        return subprocess.run(['git', '-C', str(repo), '-c', 'user.name=t', '-c', 'user.email=t@example.invalid', *args],
                              check=True, capture_output=True, text=True).stdout.strip()
    git('commit', '-q', '--allow-empty', '-m', 'base')
    base = git('rev-parse', 'HEAD')
    for name in ('left', 'right'):
        git('checkout', '-q', '-b', name, base)
        (repo / f'{name}.txt').write_text(name)
        git('add', f'{name}.txt')
        git('commit', '-q', '-m', name)
    return {'gitAnalysisRequestVersion': '0.1.0-alpha', 'repository': str(repo), 'baseRevision': base,
            'operations': [{'instanceId': name, 'attemptId': f'{name}-1', 'source': {'kind': 'commit', 'revision': name},
                            'dependencies': [], 'uncertainPaths': []} for name in ('left', 'right')]}


class ParallelCallTests(ConnectionTestCase):
    def test_simultaneous_calls_on_one_connection_all_answer(self):
        self.install()
        identifier = self.ids()[self.repo]
        for count in (4, 8):
            with self.subTest(count=count):
                router = PluginRouter(self.home)
                service, active, most = router.services[identifier], [], []
                real = service.invoke

                def slow(*args):
                    active.append(1)
                    most.append(len(active))
                    time.sleep(0.05)  # long enough for every other call to arrive meanwhile
                    try:
                        return real(*args)
                    finally:
                        active.pop()
                gate, results = threading.Barrier(count), []

                def call():
                    gate.wait()
                    results.append(self.analyze(router, identifier))
                with mock.patch.object(service, 'invoke', side_effect=slow):
                    threads = [threading.Thread(target=call) for _ in range(count)]
                    for thread in threads:
                        thread.start()
                    for thread in threads:
                        thread.join()
                self.assertEqual([r['status'] for r in results], ['ok'] * count, [r['summary'] for r in results])
                self.assertEqual(len({r['evidenceRefs'][0]['uri'] for r in results}), count)
                self.assertEqual(max(most), 2)  # analyses share the connection, two at a time

    def test_calls_beside_large_evidence_take_turns_instead_of_being_refused(self):
        self.install()
        identifier = self.ids()[self.repo]
        router = PluginRouter(self.home)
        with mock.patch.object(router, '_inventory', return_value=(1, 20 * 1024 * 1024)):  # room for a single reservation
            entered, release, results = threading.Event(), threading.Event(), []
            real = router.services[identifier].invoke

            def slow(*args):
                entered.set()
                release.wait(5)
                return real(*args)
            with mock.patch.object(router.services[identifier], 'invoke', side_effect=slow) as served:
                threads = [threading.Thread(target=lambda: results.append(self.analyze(router, identifier))) for _ in range(2)]
                for thread in threads:
                    thread.start()
                entered.wait(5)
                time.sleep(0.2)
                self.assertEqual(served.call_count, 1)
                release.set()
                for thread in threads:
                    thread.join()
        self.assertEqual([r['status'] for r in results], ['ok', 'ok'])

    def test_a_tool_that_is_not_an_analysis_runs_alone_and_keeps_its_place(self):
        admission, order = plugin_mcp._Admission(), []
        event = threading.Event()

        def call(label, alone):
            with admission.turn(alone=alone, cancelled=event):
                order.append(('in', label))
                time.sleep(0.05)
                order.append(('out', label))
        with admission.turn(alone=False, cancelled=event):
            threads = [threading.Thread(target=call, args=item) for item in (('prepare', True), ('analysis', False))]
            for thread in threads:  # the analysis arrives last: it may not overtake the exclusive call
                thread.start()
                time.sleep(0.1)
            self.assertEqual(order, [])
        for thread in threads:
            thread.join()
        self.assertEqual(order, [('in', 'prepare'), ('out', 'prepare'), ('in', 'analysis'), ('out', 'analysis')])
        self.assertEqual(plugin_mcp.SHARED_TOOLS, {'analyze-work'})

    def test_a_call_that_waits_too_long_is_told_to_send_the_same_call_again(self):
        self.install()
        router = PluginRouter(self.home)
        with self.busy(router), mock.patch.object(plugin_mcp, 'ADMISSION_WAIT_SECONDS', 0.2):
            started = time.monotonic()
            refused = self.analyze(router, self.ids()[self.repo])
        self.assertGreaterEqual(time.monotonic() - started, 0.2)
        self.assertEqual((refused['status'], refused['result']), ('refused', {'code': 'admission-busy'}))
        self.assertIn('send the same call again when it returns', refused['summary'])
        self.assertEqual(self.analyze(router, self.ids()[self.repo])['status'], 'ok')

    def test_the_wait_leaves_time_for_the_call_within_the_shortest_host_limit(self):
        self.assertLessEqual(plugin_mcp.ADMISSION_WAIT_SECONDS, 30)  # Codex ends a tool call after 60 s by default

    def test_a_cancelled_call_leaves_the_queue(self):
        self.install()
        router = PluginRouter(self.home)
        cancelled, results = threading.Event(), []
        with self.busy(router):
            waiting = threading.Thread(target=lambda: results.append(self.analyze(router, self.ids()[self.repo], cancelled)))
            waiting.start()
            time.sleep(0.05)
            self.assertTrue(waiting.is_alive())
            cancelled.set()
            waiting.join(5)
            self.assertFalse(waiting.is_alive())
        self.assertEqual(results[0]['status'], 'refused')
        self.assertEqual(router._inventory(), (0, 0))

    def test_a_registration_removed_while_the_call_waits_is_refused(self):
        self.install()
        router = PluginRouter(self.home)
        identifier, results = self.ids()[self.repo], []
        with self.busy(router):
            waiting = threading.Thread(target=lambda: results.append(self.analyze(router, identifier)))
            waiting.start()
            time.sleep(0.3)  # past the first check, waiting for its turn
            self.setup_registry(remove=[identifier])
        waiting.join(5)
        self.assertEqual(results[0]['result'], {'code': RegistryStale.code})


class OtherWorkspaceChangeTests(ConnectionTestCase):
    def test_registering_or_removing_another_workspace_keeps_the_connection_serving(self):
        self.install()
        mine, other = self.ids()[self.repo], self.second_repo()
        router = PluginRouter(self.home)
        self.setup_registry([other])
        uri = f'agent-braid-plugin://{mine}/capabilities'
        self.assertTrue(router.status()['reconnectRequired'])  # the new workspace is served only after a reconnect
        self.assertEqual(self.analyze(router, mine)['status'], 'ok')
        self.assertTrue(router.read_resource(uri))
        both = PluginRouter(self.home)
        self.setup_registry(remove=[self.ids()[other]])
        self.assertEqual(self.analyze(both, mine)['status'], 'ok')
        self.assertTrue(both.read_resource(uri))

    def test_a_workspace_registered_after_the_start_asks_for_a_reconnect(self):
        self.install()
        router, other = PluginRouter(self.home), self.second_repo()
        self.setup_registry([other])
        refused = self.analyze(router, self.ids()[other])
        self.assertEqual(refused['result'], {'code': RegistryStale.code})
        self.assertIn('reconnect', refused['summary'])

    def test_a_change_of_its_own_row_or_of_a_consent_refuses_calls_and_reads(self):
        worktree = self.base / 'worktree'
        worktree.mkdir()
        self.second_repo()
        changes = {'worktree-root': {'sources': [self.repo], 'worktree_roots': [worktree]},
                   'telemetry': {'telemetry': 'local'}, 'system-one': {'system_one': 'shadow'},
                   'lightning': {'lightning': 'lab'}}
        for name, change in changes.items():
            with self.subTest(name):
                self.home = self.base / f'state-{name}'
                self.install([self.repo, self.base / 'project two'])
                identifier = self.ids()[self.repo]
                router = PluginRouter(self.home)
                self.setup_registry(**change)
                self.assertEqual(self.analyze(router, identifier)['result'], {'code': RegistryStale.code})
                with self.assertRaises(RegistryStale):
                    router.read_resource(f'agent-braid-plugin://{identifier}/capabilities')

    def test_a_removed_workspace_is_refused_while_the_other_one_keeps_answering(self):
        other = self.second_repo()
        self.install([self.repo, other])
        ids = self.ids()
        router = PluginRouter(self.home)
        self.setup_registry(remove=[ids[other]])
        self.assertEqual(self.analyze(router, ids[other])['result'], {'code': RegistryStale.code})
        self.assertEqual(self.analyze(router, ids[self.repo])['status'], 'ok')

    def test_a_repository_that_comes_back_asks_for_a_reconnect(self):
        self.install()
        identifier = self.ids()[self.repo]
        away = self.base / 'away'
        self.repo.rename(away)
        router = PluginRouter(self.home)
        self.assertFalse(router.status()['reconnectRequired'])
        self.assertEqual(self.analyze(router, identifier)['result'], {'code': 'registry-root-missing'})
        away.rename(self.repo)
        self.assertTrue(router.status()['reconnectRequired'])
        self.assertEqual(self.analyze(router, identifier)['result'], {'code': RegistryStale.code})
        self.assertEqual(self.analyze(PluginRouter(self.home), identifier)['status'], 'ok')

    def test_a_registry_waiting_for_migration_points_to_setup_not_to_a_reconnect(self):
        registry_tests.PluginRegistryTests.legacy_registry(self)
        refused = self.analyze(PluginRouter(self.home), '0' * 32)
        self.assertEqual(refused['result'], {'code': 'workspace-unregistered'})
        self.assertIn('run setup', refused['summary'])

    def test_status_counts_the_evidence_this_connection_holds(self):
        self.install()
        router = PluginRouter(self.home)
        self.assertEqual(router.status()['evidenceInventory'],
                         {'count': 0, 'sizeBytes': 0, 'maxCount': 128, 'maxSizeBytes': 32 * 1024 * 1024})
        sizes = [self.analyze(router, self.ids()[self.repo])['evidenceRefs'][0]['sizeBytes'] for _ in range(2)]
        used = router.status()['evidenceInventory']
        self.assertEqual((used['count'], used['sizeBytes']), (2, sum(sizes)))


class UnusableRegistryTests(ConnectionTestCase):
    def damage(self, kind):
        path = self.home / 'registry.json'
        if kind == 'truncated':
            path.write_bytes(path.read_bytes()[:40])
        elif kind == 'unknown-schema':
            path.write_text('{"schema":"agent-braid-plugin-registry/v9"}')
        elif kind == 'not-private':
            path.chmod(0o644)
        elif kind == 'link':
            path.rename(self.home / 'elsewhere.json')
            path.symlink_to(self.home / 'elsewhere.json')
        elif kind == 'unreadable':
            path.chmod(0)

    KINDS = {'truncated': 'registry-shape', 'unknown-schema': 'registry-shape', 'not-private': 'registry-unsafe-path',
             'link': 'registry-unsafe-path', 'unreadable': 'other'}

    def each_kind(self):
        for kind, code in self.KINDS.items():
            if kind == 'unreadable' and os.geteuid() == 0:
                continue  # root ignores file permissions
            with self.subTest(kind):
                self.home = self.base / f"state o'{kind}"
                self.install()
                yield kind, code

    def assert_problem(self, status, code):
        self.assertEqual(status['status'], 'registry-unusable')
        problem = status['registryProblem']
        self.assertEqual(problem['code'], code)
        self.assertIn('registry.json', problem['repair'])
        self.assertIn('run plugin setup again (results are kept)', problem['repair'])
        self.assertEqual('chmod 600' in problem['repair'], code != 'registry-shape')
        self.assertFalse(status['reconnectRequired'])  # reconnecting does not help before the repair
        self.assertFalse(status['executionAuthorization'])

    def test_the_server_starts_with_bootstrap_status_only_and_names_the_repair(self):
        for kind, code in self.each_kind():
            identifier = self.ids()[self.repo]
            before = (self.home / 'registry.json').read_bytes()
            self.damage(kind)
            with self.assertRaises((RegistryError, OSError)):
                PluginRouter(self.home)  # doctor and other callers keep their error
            router = PluginRouter(self.home, tolerant=True)
            self.assertEqual(router.services, {})
            types = SimpleNamespace(Tool=SimpleNamespace, ToolAnnotations=SimpleNamespace)
            self.assertEqual([tool.name for tool in plugin_mcp.tool_listing(router, types)], ['plugin-status', 'workspaces'])
            for name in ('plugin-status', 'workspaces'):
                answer = router.invoke(name, {}, threading.Event())
                self.assertEqual(answer['status'], 'ok')
                self.assert_problem(answer['result'], code)
            refused = self.analyze(router, identifier)
            self.assertEqual(refused['result'], {'code': code})
            self.assertIn('plugin-status', refused['summary'])
            self.assertEqual(telemetry_audit.classify_call_failure(refused['summary']), 'router-refused')
            (self.home / 'registry.json').unlink()
            (self.home / 'registry.json').write_bytes(before)
            (self.home / 'registry.json').chmod(0o600)
            status = router.status()
            self.assertIsNone(status['registryProblem'])
            self.assertTrue(status['reconnectRequired'])
            self.assertEqual(self.analyze(router, identifier)['result'], {'code': RegistryStale.code})

    def test_a_registry_damaged_during_the_session_is_reported_and_serves_again_once_restored(self):
        self.install()
        identifier = self.ids()[self.repo]
        router = PluginRouter(self.home)
        before = (self.home / 'registry.json').read_bytes()
        self.damage('truncated')
        self.assert_problem(router.invoke('plugin-status', {}, threading.Event())['result'], 'registry-shape')
        self.assertEqual(self.analyze(router, identifier)['result'], {'code': 'registry-shape'})
        (self.home / 'registry.json').write_bytes(before)
        self.assertIsNone(router.status()['registryProblem'])
        self.assertEqual(self.analyze(router, identifier)['status'], 'ok')

    def test_the_start_line_keeps_its_class_in_the_host_log_audit(self):
        for kind, code in self.each_kind():
            self.damage(kind)
            reason = PluginRouter(self.home, tolerant=True).start_problem['reason']
            self.assertNotIn(str(self.base), reason)
            expected = 'registry-shape' if code == 'other' else code  # the audit only knows fixed phrases
            self.assertEqual(telemetry_audit.classify_startup(reason), expected)


UNITS = {'unitsRequestVersion': '0.1.0-alpha', 'units': [
    {'id': name, 'effects': [{'kind': 'write', 'resource': 'shared.txt'}]} for name in ('left', 'right')]}
DELETED_PACKAGE_PROBE = '''
import json, shutil, sys, threading
from pathlib import Path
from agent_braid import plugin_mcp
package, home, preload, calls = Path(sys.argv[1]), sys.argv[2], sys.argv[3] == 'preload', json.loads(sys.argv[4])
assert Path(plugin_mcp.__file__).is_relative_to(package)
if preload:
    plugin_mcp._preload()
router = plugin_mcp.PluginRouter(home, tolerant=True)
shutil.rmtree(package)
out = []
for name, args in calls:
    try:
        out.append(router.invoke(name, args, threading.Event())['status'])
    except ImportError:
        out.append('ImportError')
print(json.dumps(out))
'''


def copy_package(target):
    ignore = shutil.ignore_patterns('__pycache__')
    shutil.copytree(ROOT / 'agent_braid', target / 'agent_braid', ignore=ignore)
    shutil.copytree(ROOT / 'research/lab', target / 'research/lab', ignore=ignore)
    return target


class DeletedPackageTests(ConnectionTestCase):
    """An update can delete the directory of the version that still runs."""

    def calls(self):
        identifier = self.ids()[self.repo]
        requests = (('aim', SAMPLE), ('git', git_request(self.repo)), ('units', UNITS))
        return [('plugin-status', {})] + [('analyze-work', {'workspaceId': identifier, 'kind': kind, 'request': request})
                                          for kind, request in requests]

    def probe(self, mode, calls):
        package = copy_package(self.base / f'package-{mode}')
        done = subprocess.run([sys.executable, '-c', DELETED_PACKAGE_PROBE, str(package), str(self.home), mode, json.dumps(calls)],
                              cwd=self.base, env={'PATH': os.environ['PATH'], 'HOME': str(self.base), 'PYTHONPATH': str(package)},
                              capture_output=True, text=True, timeout=120)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertFalse(package.exists())
        return json.loads(done.stdout)

    def test_every_call_answers_after_the_package_is_deleted(self):
        self.install()
        calls = self.calls()
        self.assertEqual(self.probe('preload', calls), ['ok'] * 4)
        self.setup_registry(telemetry='local', system_one='shadow')
        self.assertEqual(self.probe('preload', calls), ['ok'] * 4)

    def test_negative_control_without_the_preload_the_same_calls_fail(self):
        self.install()
        self.assertEqual(self.probe('lazy', self.calls()), ['ImportError', 'ok', 'ok', 'error'])


@unittest.skipUnless(importlib.util.find_spec('mcp'), 'optional mcp==2.3.0 SDK is unavailable')
class ParallelStdioTests(unittest.IsolatedAsyncioTestCase):
    setUp = registry_tests.PluginRegistryTests.setUp
    install = registry_tests.PluginRegistryTests.install

    async def test_eight_parallel_git_calls_over_stdio_all_answer(self):
        from mcp import Client
        from mcp.client.stdio import StdioServerParameters
        self.install()
        identifier = load(self.home)['workspaces'][0]['workspaceId']
        arguments = {'workspaceId': identifier, 'kind': 'git', 'request': git_request(self.repo)}
        params = StdioServerParameters(command=sys.executable, cwd=str(ROOT),
                                       args=['-m', 'agent_braid', 'plugin', 'serve', '--home', str(self.home)])
        async with Client(params) as client:
            answers = await asyncio.gather(*(client.call_tool('analyze-work', arguments) for _ in range(8)))
        values = [answer.structured_content for answer in answers]
        self.assertEqual([v['status'] for v in values], ['ok'] * 8, [v['summary'] for v in values])

    async def test_a_served_connection_answers_after_its_package_is_deleted(self):
        from mcp import Client
        from mcp.client.stdio import StdioServerParameters
        self.install()
        identifier = load(self.home)['workspaces'][0]['workspaceId']
        package = copy_package(self.base / 'package')
        params = StdioServerParameters(command=sys.executable, cwd=str(self.base), env={'PYTHONPATH': str(package)},
                                       args=['-m', 'agent_braid', 'plugin', 'serve', '--home', str(self.home)])
        async with Client(params) as client:
            self.assertEqual(len((await client.list_tools()).tools), 5)
            shutil.rmtree(package)
            calls = [('plugin-status', {})] + [
                ('analyze-work', {'workspaceId': identifier, 'kind': kind, 'request': request})
                for kind, request in (('aim', SAMPLE), ('git', git_request(self.repo)), ('units', UNITS))]
            answers = [(await client.call_tool(name, arguments)).structured_content for name, arguments in calls]
        self.assertEqual([a['status'] for a in answers], ['ok'] * 4, [a['summary'] for a in answers])

    async def test_a_damaged_registry_still_connects_and_says_why(self):
        from mcp import Client
        from mcp.client.stdio import StdioServerParameters, stdio_client
        self.install()
        (self.home / 'registry.json').write_text('{')
        params = StdioServerParameters(command=sys.executable, cwd=str(ROOT),
                                       args=['-m', 'agent_braid', 'plugin', 'serve', '--home', str(self.home)])
        with open(self.base / 'stderr', 'w+') as log:
            async with Client(stdio_client(params, errlog=log)) as client:
                self.assertEqual({tool.name for tool in (await client.list_tools()).tools}, {'plugin-status', 'workspaces'})
                answer = (await client.call_tool('plugin-status', {})).structured_content
            log.seek(0)
            text = log.read()
        self.assertEqual(answer['result']['status'], 'registry-unusable')
        self.assertIn('plugin refused: The workspace registry is damaged', text)
        self.assertNotIn(str(self.base), text)


if __name__ == '__main__':
    unittest.main()
