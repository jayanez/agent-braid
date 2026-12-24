# SPDX-License-Identifier: AGPL-3.0-only
"""One plugin connection: parallel calls, registry changes of other workspaces, damaged registries and replaced packages."""
import asyncio
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import threading
import time
import unittest
from unittest import mock

from agent_braid import plugin_mcp
from agent_braid.plugin_mcp import PluginRouter
from agent_braid.plugin_registry import load
from tests import test_plugin_registry as registry_tests

ROOT = Path(__file__).resolve().parents[1]
SAMPLE = json.loads((ROOT / 'examples/analysis/file-edits.json').read_text())


class ConnectionTestCase(unittest.TestCase):
    setUp = registry_tests.PluginRegistryTests.setUp
    install = registry_tests.PluginRegistryTests.install
    second_repo = registry_tests.PluginRegistryTests.second_repo

    def ids(self):
        return {Path(row['sourceRoot']): row['workspaceId'] for row in load(self.home)['workspaces']}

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
                self.assertEqual(max(most), 1)  # still one admitted call at a time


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


if __name__ == '__main__':
    unittest.main()
