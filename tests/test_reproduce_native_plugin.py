# SPDX-License-Identifier: AGPL-3.0-only
import asyncio
import importlib.util
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest import mock

HAVE_MCP = importlib.util.find_spec('mcp') is not None

SCRIPT = Path(__file__).resolve().parents[1] / 'scripts' / 'reproduce_native_plugin.py'
spec = importlib.util.spec_from_file_location('reproduce_native_plugin', SCRIPT)
script = importlib.util.module_from_spec(spec)
spec.loader.exec_module(script)


class StubClient:
    def __init__(self, prompts, error=None):
        self.server_capabilities = SimpleNamespace(prompts=prompts)
        self.error = error

    async def list_prompts(self):
        if self.error:
            raise self.error
        return SimpleNamespace(prompts=[])


class CheckTests(unittest.TestCase):
    def test_the_loaded_skills_are_compared_with_the_ones_of_the_package(self):
        with tempfile.TemporaryDirectory() as name:
            for skill in ('analyze', 'setup', 'harness'):
                (Path(name) / 'skills' / skill).mkdir(parents=True)
            loaded = [{'name': f'agent-braid:{skill}', 'enabled': True} for skill in ('setup', 'harness', 'analyze')]
            script.check_skills(loaded, Path(name))
            for wrong in (loaded[1:], [*loaded, {'name': 'agent-braid:other', 'enabled': True}],
                          [dict(loaded[0], enabled=False), *loaded[1:]]):
                with self.subTest(wrong), self.assertRaisesRegex(AssertionError, 'agent-braid:analyze'):
                    script.check_skills(wrong, Path(name))

    def test_a_refused_analysis_shows_its_reason(self):
        script.check_analysis({'status': 'ok', 'workspaceId': 'a'}, 'a')
        with self.assertRaisesRegex(AssertionError, 'refused: the reason'):
            script.check_analysis({'status': 'refused', 'summary': 'the reason', 'workspaceId': 'a'}, 'a')
        with self.assertRaisesRegex(AssertionError, 'another workspace'):
            script.check_analysis({'status': 'ok', 'workspaceId': 'b'}, 'a')

    def test_the_fixture_has_a_default_that_exists(self):
        with mock.patch.object(script, 'run') as run:
            script.main(['--marketplace', 'm', '--state-root', 's', '--output', 'o', '--context', 'c'])
        self.assertTrue(run.call_args.args[0].fixture.is_file())

    def test_the_host_without_a_step_here_is_named_with_the_place_that_has_it(self):
        options = SCRIPT.read_text(encoding='utf-8').split('def main(', 1)[1]
        self.assertNotIn('opencode', options)
        for text in (script.__doc__, ' '.join(script.LIMITS)):
            self.assertIn('RELEASE_RUNBOOK.md', text)
            self.assertIn('--host opencode', text)
        runbook = (SCRIPT.parents[1] / 'docs/tooling/RELEASE_RUNBOOK.md').read_text(encoding='utf-8')
        self.assertIn('`--host opencode`', runbook.split('## 3. Qualify that build', 1)[1].split('\n## ', 1)[0])
        self.assertIn('route = "opencode"', SCRIPT.with_name('qualify_beta_candidate.py').read_text(encoding='utf-8'))


@unittest.skipUnless(HAVE_MCP, 'optional mcp==2.3.0 SDK is unavailable')
class PromptsAbsentTests(unittest.TestCase):
    def test_absent_capability_with_method_not_found_passes(self):
        from mcp.shared.exceptions import MCPError
        client = StubClient(None, MCPError(-32601, 'Method not found'))
        self.assertEqual(asyncio.run(script.assert_prompts_absent(client)), 'absent')

    def test_advertised_prompts_fail(self):
        with self.assertRaises(AssertionError):
            asyncio.run(script.assert_prompts_absent(StubClient(SimpleNamespace(listChanged=False))))

    def test_list_prompts_succeeding_without_capability_fails(self):
        with self.assertRaises(AssertionError):
            asyncio.run(script.assert_prompts_absent(StubClient(None)))

    def test_other_errors_fail(self):
        from mcp.shared.exceptions import MCPError
        with self.assertRaises(AssertionError):
            asyncio.run(script.assert_prompts_absent(StubClient(None, MCPError(-32603, 'boom'))))


if __name__ == '__main__':
    unittest.main()
