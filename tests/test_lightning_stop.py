# SPDX-License-Identifier: AGPL-3.0-only
"""SPEC-090 quota levers of 2026-12-02: per-rollout usage (measurement only) and the opt-in stop right after the first
`analyze-work` result. The stop never changes what a rollout wrote up to and including the scored first attempt."""
from __future__ import annotations

import json
import sys
import tempfile
import time
import unittest
from pathlib import Path

from agent_braid import lightning_hosts as hosts
from agent_braid import lightning_store as store_mod

TOOL = 'mcp__plugin_agent-braid_agent-braid__analyze-work'


def _rows(extra_after: int = 2) -> list[dict]:
    rows = [{'type': 'system', 'subtype': 'init', 'model': 'm', 'tools': [TOOL]},
            {'type': 'assistant', 'message': {'id': 'msg1', 'model': 'm', 'usage': {
                'input_tokens': 10, 'output_tokens': 5, 'cache_read_input_tokens': 100,
                'cache_creation_input_tokens': 7}, 'content': [
                {'type': 'tool_use', 'id': 'tu1', 'name': 'mcp__plugin_agent-braid_agent-braid__plugin-status',
                 'input': {}}]}},
            {'type': 'user', 'message': {'content': [{'type': 'tool_result', 'tool_use_id': 'tu1', 'content': '{}'}]}},
            {'type': 'assistant', 'message': {'id': 'msg2', 'model': 'm', 'usage': {
                'input_tokens': 20, 'output_tokens': 8, 'cache_read_input_tokens': 200,
                'cache_creation_input_tokens': 0}, 'content': [
                {'type': 'tool_use', 'id': 'tu2', 'name': TOOL, 'input': {'kind': 'units', 'request': {}}}]}},
            {'type': 'assistant', 'message': {'id': 'msg2', 'model': 'm', 'usage': {
                'input_tokens': 20, 'output_tokens': 8, 'cache_read_input_tokens': 200,
                'cache_creation_input_tokens': 0}, 'content': [{'type': 'text', 'text': 'same message again'}]}},
            {'type': 'user', 'message': {'content': [
                {'type': 'tool_result', 'tool_use_id': 'tu2', 'content': '{"status": "ok"}'}]}}]
    for index in range(extra_after):
        rows.append({'type': 'assistant', 'message': {'id': f'late{index}', 'model': 'm', 'content': [
            {'type': 'tool_use', 'id': f'late{index}', 'name': TOOL, 'input': {'kind': 'units', 'request': {}}}]}})
    rows.append({'type': 'result', 'num_turns': 4, 'total_cost_usd': 0.25, 'usage': {
        'input_tokens': 99, 'output_tokens': 33, 'cache_read_input_tokens': 1000, 'cache_creation_input_tokens': 9}})
    return rows


def _stream(rows: list[dict]) -> str:
    return ''.join(json.dumps(row) + '\n' for row in rows)


class WatchTests(unittest.TestCase):
    def test_fires_on_the_first_analyze_work_result_only(self):
        watch = hosts.FirstAttemptWatch()
        fired = [watch(json.dumps(row)) for row in _rows()]
        self.assertEqual(fired.index(True), 5)  # the tool_result row of tu2, not plugin-status's
        self.assertTrue(all(fired[5:]))

    def test_parallel_calls_fire_only_on_the_first_calls_result(self):
        watch = hosts.FirstAttemptWatch()
        call = {'type': 'assistant', 'message': {'id': 'm', 'model': 'm', 'content': [
            {'type': 'tool_use', 'id': 'A', 'name': TOOL, 'input': {}},
            {'type': 'tool_use', 'id': 'B', 'name': TOOL, 'input': {}}]}}
        self.assertFalse(watch(json.dumps(call)))
        self.assertFalse(watch(json.dumps({'type': 'user', 'message': {'content': [
            {'type': 'tool_result', 'tool_use_id': 'B', 'content': 'ok'}]}})))
        self.assertTrue(watch(json.dumps({'type': 'user', 'message': {'content': [
            {'type': 'tool_result', 'tool_use_id': 'A', 'content': 'ok'}]}})))

    def test_a_raising_watch_never_stops_the_rollout(self):
        def broken(line):
            raise TypeError('boom')
        done = RunProcessTests()._run('for i in range(3): print(i, flush=True)\n', broken)
        self.assertFalse(done.stopped)
        self.assertEqual(done.stdout, '0\n1\n2\n')

    def test_ignores_other_tools_noise_and_other_plugins(self):
        watch = hosts.FirstAttemptWatch()
        for line in ('not json', '{"type": "user"}', json.dumps({'type': 'assistant', 'message': {'content': [
                {'type': 'tool_use', 'id': 'x', 'name': 'mcp__other__analyze-work', 'input': {}}]}}),
                     json.dumps({'type': 'user', 'message': {'content': [
                         {'type': 'tool_result', 'tool_use_id': 'x', 'content': 'ok'}]}})):
            self.assertFalse(watch(line))

    def test_the_prefix_up_to_the_stop_scores_the_same_first_attempt(self):
        rows = _rows()
        full, prefix = _stream(rows), _stream(rows[:6])
        first = hosts.attempts_from(hosts.parse_claude(full), 'claude-code')[0]
        stopped = hosts.attempts_from(hosts.parse_claude(prefix), 'claude-code')
        self.assertEqual(len(stopped), 1)
        self.assertEqual(stopped[0], first)


class UsageTests(unittest.TestCase):
    def test_result_event_wins(self):
        usage = hosts.rollout_usage(hosts.parse_claude(_stream(_rows())))
        self.assertEqual(usage, {'inputTokens': 99, 'outputTokens': 33, 'cacheReadInputTokens': 1000,
                                 'cacheCreationInputTokens': 9, 'totalCostUsd': 0.25, 'numTurns': 4,
                                 'source': 'result'})
        store_mod._usage(usage)

    def test_stopped_rollout_sums_messages_once_per_id(self):
        usage = hosts.rollout_usage(hosts.parse_claude(_stream(_rows()[:6])))
        self.assertEqual(usage, {'inputTokens': 30, 'outputTokens': 13, 'cacheReadInputTokens': 300,
                                 'cacheCreationInputTokens': 7, 'totalCostUsd': None, 'numTurns': None,
                                 'source': 'assistant-messages'})
        store_mod._usage(usage)

    def test_no_usage_at_all(self):
        self.assertIsNone(hosts.rollout_usage(hosts.parse_claude('')))

    def test_store_refuses_malformed_usage_and_keeps_old_records_valid(self):
        base = {'schema': store_mod.META_SCHEMA, 'runId': 'r', 'rolloutId': 'o', 'attemptId': 'a',
                'configDigest': '0' * 64, 'toolCallCount': 1, 'skillInvoked': False,
                'protocolSha256': None, **{k: None for k in store_mod.META_TEXT}}
        store_mod._meta_entry(dict(base))  # a record written before the levers
        store_mod._meta_entry(dict(base, usage=None, stoppedAfterFirstAttempt=True))
        for bad in ({'usage': {'inputTokens': -1}}, {'stoppedAfterFirstAttempt': 1}, {'extra': 1},
                    {'usage': dict(hosts.rollout_usage(hosts.parse_claude(_stream(_rows()))), source='guess')}):
            with self.assertRaises((KeyError, TypeError)):
                store_mod._meta_entry(dict(base, **bad))


class RunProcessTests(unittest.TestCase):
    def _run(self, code: str, stop_after=None, timeout: int = 30):
        with tempfile.TemporaryDirectory() as work:
            profile = hosts.Profile(Path(work))
            try:
                return hosts.run_process([sys.executable, '-c', code], {'PATH': '/usr/bin:/bin'}, Path(work), profile,
                                         [], hosts.OsSandbox([], enabled=False), timeout, 'test',
                                         stop_after=stop_after)
            finally:
                profile.teardown()

    def test_kills_right_after_the_watched_line(self):
        rows = _rows()
        code = ('import sys, time\n'
                f'rows = {[json.dumps(r) for r in rows]!r}\n'
                'for i, r in enumerate(rows):\n'
                '    print(r, flush=True)\n'
                '    if i == 5: time.sleep(20)\n')
        started = time.monotonic()
        done = self._run(code, hosts.FirstAttemptWatch())
        self.assertLess(time.monotonic() - started, 15)
        self.assertTrue(done.stopped)
        self.assertFalse(done.timed_out)
        self.assertEqual(done.stdout, _stream(rows[:6]))

    def test_without_a_stop_the_whole_stream_is_kept(self):
        rows = _rows()
        code = f'rows = {[json.dumps(r) for r in rows]!r}\nfor r in rows: print(r, flush=True)\n'
        done = self._run(code, lambda line: False)
        self.assertFalse(done.stopped)
        self.assertEqual(done.stdout, _stream(rows))
        plain = self._run(code)
        self.assertFalse(plain.stopped)
        self.assertEqual(plain.stdout, done.stdout)

    def test_timeout_still_applies_when_watched(self):
        done = self._run('import time\nprint("x", flush=True)\ntime.sleep(30)\n', lambda line: False, timeout=2)
        self.assertTrue(done.timed_out)
        self.assertFalse(done.stopped)


if __name__ == '__main__':
    unittest.main()


class StopCheckTests(unittest.TestCase):
    def test_mcnemar_exact_two_sided(self):
        from scripts import spec090_stop_check as check
        self.assertEqual(check.mcnemar_two_sided(0, 0), 1.0)
        self.assertAlmostEqual(check.mcnemar_two_sided(0, 6), 2 / 64)
        self.assertAlmostEqual(check.mcnemar_two_sided(1, 4), 2 * 6 / 32)

    def test_rehearsal_stops_every_stop_arm_rollout_and_passes(self):
        import os
        from scripts import spec090_pilot_run as pilot_run
        from scripts import spec090_stop_check as check
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(os.path.realpath(tmp)) / 'home'
            home.mkdir(mode=0o700)
            environ = {k: v for k, v in os.environ.items() if k not in ('ANTHROPIC_API_KEY', 'ANTHROPIC_BASE_URL')}
            status = check.rehearse(home, 'rehearsal-t', prompts=2, environ=environ)
            self.assertIsNone(status['refusal'])
            self.assertTrue(status['arms']['stop']['stopAfterFirstAttempt'])
            self.assertFalse(status['arms']['full']['stopAfterFirstAttempt'])
            store = store_mod.RunStore(home, 'rehearsal-t')
            label = next(iter(store.read('result'))).value['label']
            record = {'protocolSha256': None, 'drift': check.drift_value(host_cli_version=pilot_run.FAKE_PINS[0],
                                                                        model=pilot_run.FAKE_PINS[1])}
            value = check.report(home, 'rehearsal-t', record=record, prompts=2, label=label)
            self.assertTrue(value['passed'], value['checks'])
            self.assertTrue(value['checks']['stopEffective'])
            self.assertEqual(value['stoppedRollouts'], 2)
            self.assertFalse(any(row['full']['stopped'] for row in value['rows']))
