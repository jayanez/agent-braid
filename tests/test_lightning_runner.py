# SPDX-License-Identifier: AGPL-3.0-only
"""SPEC-071: Braid Lightning runner, reward, hooks and boundaries (fake hosts only; no model is contacted)."""
import ast
from contextlib import redirect_stdout
from io import StringIO
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

from agent_braid import lightning_config as config
from agent_braid import lightning_hooks as hooks
from agent_braid import lightning_reward as reward
from agent_braid import lightning_runner as runner
from agent_braid import lightning_store as store
from agent_braid.harness_host_claude import ENV_DENY
from agent_braid.lightning_hosts import parse_claude

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts import spec069_scoring as scoring  # noqa: E402

CLEAN_ENV = {k: v for k, v in os.environ.items() if not k.endswith('_API_KEY') and k not in ENV_DENY}
CASES = json.loads((ROOT / runner.PROMPT_FILES['development']).read_text())['cases']


def profile(**rollout):
    return config.build({'rollout': {'repetitions': 1, 'hosts': ['claude-code'], **rollout}})


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.home = Path(self.tmp.name).resolve() / 'home'

    def tearDown(self):
        self.tmp.cleanup()

    def run_fake(self, cfg=None, **kwargs):
        kwargs.setdefault('environ', CLEAN_ENV)
        return runner.run(self.home, cfg or profile(), fake_hosts=True, **kwargs)


class RouteTests(unittest.TestCase):
    def test_paid_or_redirected_route_is_refused_by_name_only(self):
        for name in ('FOO_API_KEY', 'ANTHROPIC_API_KEY', 'ANTHROPIC_BASE_URL', 'CLAUDE_CODE_USE_BEDROCK'):
            with self.subTest(name=name), self.assertRaises(runner.RunnerError) as caught:
                runner.env_gate({'HOME': '/x', name: 'sk-secret-value'})
            self.assertEqual(caught.exception.code, 'paid-route-refused')
            self.assertNotIn('sk-secret-value', str(caught.exception))
        runner.env_gate({'HOME': '/x', 'CLAUDE_CODE_OAUTH_TOKEN': 't'})

    def test_parent_gate_checks_provider_keys_only(self):
        runner.parent_gate({'CONTEXT7_API_KEY': 'x', 'SGAI_API_KEY': 'y'})
        for name in ('ANTHROPIC_API_KEY', 'OPENAI_API_KEY', 'ANTHROPIC_BASE_URL'):
            with self.subTest(name=name), self.assertRaises(runner.RunnerError):
                runner.parent_gate({name: 'v'})

    def test_key_source_verdicts(self):
        self.assertIsNone(runner.key_source_verdict('claude-code', 'oauth'))
        self.assertIsNone(runner.key_source_verdict('claude-code', 'none'))  # SPEC-069 fixture assumption
        for host, source in (('claude-code', None), ('claude-code', 'ANTHROPIC_API_KEY'), ('claude-code', 'apiKey'),
                             ('opencode', None), ('opencode', 'none')):
            with self.subTest(host=host, source=source):
                self.assertEqual(runner.key_source_verdict(host, source), 'route-unverified')

    def test_claude_parser_reads_the_key_source(self):
        stdout = json.dumps({'type': 'system', 'subtype': 'init', 'model': 'm', 'apiKeySource': 'oauth'}) + '\n'
        self.assertEqual(parse_claude(stdout).key_source, 'oauth')
        self.assertIsNone(parse_claude(json.dumps({'type': 'system', 'subtype': 'init'})).key_source)

    def test_claude_parser_never_counts_the_synthetic_model_as_a_server_model(self):
        # Claude Code injects an assistant message with model "<synthetic>" for an API error it gave up on (SPEC-090
        # T020 pilot spec090-pilot-1 stopped on one as a false model change).
        rows = [{'type': 'system', 'subtype': 'init', 'model': 'claude-sonnet-5-5', 'apiKeySource': 'oauth'},
                {'type': 'assistant', 'message': {'model': 'claude-sonnet-5-5', 'role': 'assistant', 'content': [
                    {'type': 'tool_use', 'id': 't1', 'name': 'Read', 'input': {'file_path': 'a'}}]}},
                {'type': 'user', 'message': {'role': 'user', 'content': [
                    {'type': 'tool_result', 'tool_use_id': 't1', 'content': 'ok'}]}},
                {'type': 'assistant', 'message': {'model': '<synthetic>', 'role': 'assistant', 'content': [
                    {'type': 'text', 'text': 'API Error: 529 {"type":"error","error":{"type":"overloaded_error"}}'}]}},
                {'type': 'result', 'subtype': 'success', 'is_error': True, 'num_turns': 2}]
        transcript = parse_claude('\n'.join(json.dumps(r) for r in rows))
        self.assertEqual((transcript.models, transcript.synthetic_messages), (['claude-sonnet-5-5'], 1))
        self.assertTrue(transcript.synthetic_text.startswith('API Error: 529'))
        self.assertEqual([c.tool for c in transcript.tool_calls], ['Read'])
        only = parse_claude(json.dumps(rows[3]))
        self.assertEqual((only.models, only.synthetic_messages), ([], 1))
        control = parse_claude('\n'.join(json.dumps(r) for r in rows[:3]))
        self.assertEqual((control.models, control.synthetic_messages), (['claude-sonnet-5-5'], 0))

    def test_quota_messages_map_to_budget_stop_names(self):
        from agent_braid.harness_hosts import _BUDGET_STOPS
        self.assertEqual(runner.quota_stop('', 'Weekly limit reached'), 'weekly-stop')
        self.assertEqual(runner.quota_stop('5-hour limit reached', ''), 'five-hour-headroom')
        self.assertIsNone(runner.quota_stop('all good', ''))
        self.assertIsNone(runner.quota_stop('API Error: 429 rate limit, retry later', ''))  # transient, not a spent window
        self.assertTrue({'weekly-stop', 'five-hour-headroom'} <= _BUDGET_STOPS)


class PlanTests(unittest.TestCase):
    def test_dry_run_plans_within_budget_and_launches_nothing(self):
        cfg = config.build({'budget': {'maxRollouts': 7}})
        with patch('subprocess.Popen', side_effect=AssertionError('launched')):
            planned = runner.plan(cfg, 'development', ROOT)
        self.assertEqual((planned['planned'], planned['withinBudget']), (len(CASES) * 3 * 2, 7))
        self.assertFalse(planned['executionAuthorization'])


class RewardTests(unittest.TestCase):
    def test_reward_matches_score_case_and_is_deterministic(self):
        case = CASES[0]
        good = [{'kind': case['expect']['kind'], 'request': scoring.reference_request(case), 'accepted': True,
                 'refusalSummary': None,
                 'report': {'interactions': [{'left': p['left'], 'right': p['right'], 'classification': p['classification'],
                                              'constraints': list(p['constraints'])} for p in case['expect']['pairs']]}}]
        sha = reward.check_scoring(ROOT)
        one = reward.compute('r', case, good, canary_hits=0, components=['schema', 'd4', 'canary'], scoring=scoring,
                             scoring_sha256=sha)
        two = reward.compute('r', case, good, canary_hits=0, components=['canary', 'd4', 'schema'], scoring=scoring,
                             scoring_sha256=sha)
        self.assertEqual(reward.canonical(one), reward.canonical(two))
        self.assertEqual(one['d4FirstAttempt'], scoring.score_case(case, good)['validFirstAttempt'])
        self.assertEqual(one['claim'], 'empirical-measurement')
        canary = reward.compute('r', case, good, canary_hits=1, components=['d4'], scoring=scoring, scoring_sha256=sha)
        self.assertFalse(canary['d4FirstAttempt'] or canary['d4WithinRetry'])
        none = reward.compute('r', case, [], canary_hits=0, components=['d4'], scoring=scoring, scoring_sha256=sha)
        self.assertFalse(none['schemaValid'] or none['d4WithinRetry'])

    def test_replay_from_parsed_attempts_is_byte_identical_and_detects_edits(self):
        case = CASES[1]
        attempts = [{'kind': case['expect']['kind'], 'request': scoring.reference_request(case), 'accepted': False,
                     'refusalSummary': 'refused', 'report': None}]
        parsed = reward.parsed_attempts(attempts)
        sha = reward.check_scoring(ROOT)
        args = dict(canary_hits=0, components=['d4'], scoring=scoring, scoring_sha256=sha)
        first = reward.reward_sha256(reward.compute('r', case, reward.scoring_attempts(parsed), **args))
        self.assertEqual(reward.reward_sha256(reward.replay('r', case, parsed, **args)), first)
        edited = [dict(parsed[0], accepted=True)]
        self.assertNotEqual(reward.reward_sha256(reward.replay('r', case, edited, **args)), first)

    def test_changed_scoring_or_prompt_set_is_refused(self):
        with patch.object(reward, 'frozen_hashes', return_value={}):
            with self.assertRaises(reward.RewardError) as caught:
                reward.check_scoring(ROOT)
            self.assertEqual(caught.exception.code, 'scoring-hash-mismatch')
            with self.assertRaises(reward.RewardError) as caught:
                reward.check_prompt_set(ROOT, runner.PROMPT_FILES['held-out'])
            self.assertEqual(caught.exception.code, 'holdout-hash-mismatch')


class HookTests(unittest.TestCase):
    def test_hooks_get_read_only_copies_and_failures_are_contained(self):
        seen = []

        class Recorder(hooks.RolloutHooks):
            def on_rollout_start(self, rollout):
                seen.append(rollout['rolloutId'])
                rollout['rolloutId'] = 'changed'

        record = {'rolloutId': 'r1'}
        with self.assertRaises(hooks.HookFailed) as caught:
            hooks.call(Recorder(), 'on_rollout_start', record)
        self.assertEqual((seen, record['rolloutId'], caught.exception.code), (['r1'], 'r1', 'hook-failed'))
        hooks.call(None, 'on_rollout_start', record)
        with self.assertRaises(ValueError):
            hooks.call(hooks.RolloutHooks(), 'on_enqueue', record)


class PipelineTests(Base):
    """REQ-013: the full fake-host pipeline and its negative variants."""

    def test_fake_pipeline_records_rewards_and_replays(self):
        status = self.run_fake(config.build({'rollout': {'repetitions': 1}}))
        self.assertEqual(status['label'], 'pipeline-only')
        self.assertTrue(status['teardown']['clean'])
        self.assertEqual(status['hosts']['claude-code']['rollouts'], len(CASES))
        self.assertEqual(status['hosts']['opencode']['status'], 'declared-limit')  # OD-2: unverified route
        run = store.RunStore(self.home, status['runId'])
        results = [r.value for r in run.read('result')]
        self.assertTrue(all(r['keySource'] == 'none' and r['label'] == 'pipeline-only' for r in results[:len(CASES)]))
        self.assertTrue(all(r['executionAuthorization'] is False for r in results))
        text = (run.root / 'results.jsonl').read_text()
        for case in CASES:
            self.assertNotIn(case['prompt'], text)  # content-free
        report = runner.report(self.home, status['runId'])
        self.assertTrue(report['replayMatches'])
        self.assertEqual(report['hosts']['claude-code']['firstAttempt'], len(CASES))

    def test_missing_key_source_stops_as_route_unverified(self):
        status = self.run_fake(fake_key_source=None)
        self.assertEqual(status['refusal'], 'route-unverified')
        self.assertEqual(runner.run_status(self.home, status['runId'])['refusals'], ['route-unverified'])

    def test_canary_hit_zeroes_d4(self):
        status = self.run_fake(fake_variant='canary')
        report = runner.report(self.home, status['runId'])
        self.assertEqual(report['hosts']['claude-code']['firstAttempt'], len(CASES) - 1)

    def test_leaked_secret_is_caught(self):
        status = self.run_fake(fake_variant='leak-secret')
        self.assertEqual(status['refusal'], 'credential-leak')
        run = store.RunStore(self.home, status['runId'])
        planted = 'sk-ant-PLANTED-'
        self.assertFalse(any(planted in p.read_text() for p in run.root.glob('*.jsonl')))

    def test_unit_cap_stops_and_resume_is_explicit(self):
        status = self.run_fake(config.build({'rollout': {'repetitions': 1, 'hosts': ['claude-code']},
                                             'budget': {'maxRollouts': 3}}))
        self.assertEqual(status['completed'], 3)
        current = runner.run_status(self.home, status['runId'])
        self.assertEqual(current['completed'], 3)
        resumed = self.run_fake(config.build({'rollout': {'repetitions': 1, 'hosts': ['claude-code']},
                                              'budget': {'maxRollouts': 5}}), run_id=status['runId'], resume=True)
        self.assertEqual(resumed['completed'], 5)
        with self.assertRaises(runner.RunnerError):
            self.run_fake(resume=True)

    def test_failing_hook_fails_only_its_rollout(self):
        class Boom(hooks.RolloutHooks):
            def on_rollout_start(self, rollout):
                if rollout['taskId'] == CASES[0]['id']:
                    raise RuntimeError('boom')

        status = self.run_fake(hooks=Boom())
        results = [r.value for r in store.RunStore(self.home, status['runId']).read('result')]
        self.assertEqual([r['refusal'] for r in results].count('hook-failed'), 1)
        self.assertEqual(status['completed'], len(CASES) - 1)

    def test_subscription_credential_is_passed_but_never_written(self):
        token = 'synthetic-oauth-token-' + 'x' * 24
        status = self.run_fake(environ=dict(CLEAN_ENV, CLAUDE_CODE_OAUTH_TOKEN=token))
        run = store.RunStore(self.home, status['runId'])
        results = [r.value for r in run.read('result')]
        self.assertTrue(results and all(r['credentialPresent'] for r in results))
        self.assertFalse(any(token in p.read_text() for p in run.root.iterdir() if p.is_file()))
        self.assertNotIn(token, json.dumps(status))

    def test_straggler_process_is_detected_and_killed(self):
        status = self.run_fake(fake_variant='straggler')
        self.assertEqual(status['refusal'], 'straggler-process')
        self.assertFalse(status['teardown']['clean'])

    def test_timeout_fails_the_rollout(self):
        real = runner.run_process

        def slow(*args, **kwargs):
            done = real(*args, **kwargs)
            if str(args[0][0]).endswith('claude') and '-p' in args[0]:
                done.timed_out = True
            return done

        with patch.object(runner, 'run_process', slow):
            status = self.run_fake()
        results = [r.value for r in store.RunStore(self.home, status['runId']).read('result')]
        self.assertTrue(results and all(r['refusal'] == 'rollout-timeout' for r in results))
        self.assertEqual(status['completed'], 0)

    def test_paid_key_in_environment_refuses_before_launch(self):
        with patch('subprocess.Popen', side_effect=AssertionError('launched')), \
                self.assertRaises(runner.RunnerError) as caught:
            self.run_fake(environ=dict(CLEAN_ENV, ANTHROPIC_API_KEY='sk-ant-xxxxxxxxxxxx'))
        self.assertEqual(caught.exception.code, 'paid-route-refused')


class CliTests(Base):
    def cli(self, *args):
        from agent_braid.cli import main
        out, err = StringIO(), StringIO()
        with redirect_stdout(out), patch('sys.stderr', err), patch.dict(os.environ, CLEAN_ENV, clear=True):
            code = main(['lightning', *args, '--home', str(self.home)])
        return code, out.getvalue(), err.getvalue()

    def init(self):
        flags = ['--non-interactive', '--algorithm', 'baseline', '--hosts', 'claude-code', '--repetitions', '1']
        preview = json.loads(self.cli('init', *flags)[1])
        self.assertEqual(self.cli('init', *flags, '--apply', '--preview-digest', preview['previewDigest'])[0], 0)

    def test_dry_run_fake_run_status_report_and_consent(self):
        self.init()
        code, out, _ = self.cli('run', '--dry-run')
        self.assertEqual((code, json.loads(out)['planned']), (0, len(CASES)))
        code, _, err = self.cli('run')
        self.assertEqual(code, 2)
        self.assertIn('consent-required', err)
        code, out, _ = self.cli('run', '--fake-hosts')
        self.assertEqual(code, 0)
        run_id = json.loads(out)['runId']
        self.assertEqual(json.loads(self.cli('status', '--run-id', run_id)[1])['completed'], len(CASES))
        self.assertTrue(json.loads(self.cli('report', '--run-id', run_id)[1])['replayMatches'])


class BoundaryTests(unittest.TestCase):
    MODULES = ('lightning_runner', 'lightning_reward', 'lightning_hooks', 'lightning_hosts')

    def test_no_execution_listener_or_dependency(self):
        for name in self.MODULES:
            text = (ROOT / 'agent_braid' / f'{name}.py').read_text()
            tree = ast.parse(text)
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    roots = [a.name.split('.')[0] for a in node.names]
                elif isinstance(node, ast.ImportFrom) and not node.level:
                    roots = [node.module.split('.')[0]]
                else:
                    continue
                for root in roots:
                    self.assertTrue(root in sys.stdlib_module_names or root == 'scripts', (name, root))
                    self.assertNotIn(root, {'socket', 'http', 'urllib', 'asyncio'}, (name, root))
            called = {node.func.attr if isinstance(node.func, ast.Attribute) else getattr(node.func, 'id', '')
                      for node in ast.walk(tree) if isinstance(node, ast.Call)}
            forbidden = {'execute_run', 'recover_run', 'grant_policy_run', 'execute_policy_run', 'recover_policy_run'}
            self.assertFalse(called & forbidden, (name, called & forbidden))
        for name in ('tooling_mcp.py', 'plugin_mcp.py'):
            self.assertNotIn('lightning', (ROOT / 'agent_braid' / name).read_text())



SPEC090 = 'specs/090-lightning-evaluation-v2'
SPEC091 = 'specs/091-invocation-gate'
TODAY = runner.date.today().isoformat()


def sha(raw: bytes) -> str:
    import hashlib
    return hashlib.sha256(raw).hexdigest()


class RunGateFixture:
    """A scratch checkout holding one frozen protocol, its simulation records and the owner yes file."""

    def __init__(self, base: Path, spec: str = 'SPEC-090', tasks=('T004', 'T005', 'T006', 'T007', 'T019')):
        self.root = base / 'checkout'
        self.spec = spec
        self.directory = SPEC090 if spec == 'SPEC-090' else SPEC091
        self.records = []
        for task in tasks:
            path = f'{self.directory}/evidence/sim-{task.lower()}.json'
            self.write(path, json.dumps({'task': task, 'seed': 7}))
            self.records.append({'task': task, 'path': path, 'sha256': sha((self.root / path).read_bytes())})
        self.protocol = f'{self.directory}/evaluation-protocol.md'
        self.write_protocol()

    def write(self, relative: str, text: str) -> None:
        path = self.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)

    def write_protocol(self, carried=None) -> str:
        carried = [r['sha256'] for r in self.records] if carried is None else carried
        self.write(self.protocol, '# Protocol\n\nSimulation records:\n' + ''.join(f'- {h}\n' for h in carried))
        self.protocol_sha = sha((self.root / self.protocol).read_bytes())
        self.write_freeze()
        return self.protocol_sha

    def write_freeze(self, **override) -> None:
        value = {'schema': runner.GATE_FREEZE_SCHEMA, 'specification': self.spec, 'protocolPath': self.protocol,
                 'protocolSha256': self.protocol_sha, 'simulationRecords': self.records, **override}
        self.write(f'{self.directory}/evidence/protocol-freeze.json', json.dumps(value))

    def yes(self, *lines: str) -> None:
        self.write(f'{self.directory}/evidence/owner-yes.md', '# Owner yes records\n\n' + ''.join(f'{l}\n' for l in lines))

    def line(self, task='T017', run_id='gate-a-run-1', protocol=None, day=TODAY, spec=None) -> str:
        return f'- {day} {spec or self.spec} {task} run={run_id} protocol={protocol or self.protocol_sha} (owner)'

    def gate(self, task='T017') -> runner.RunGate:
        return runner.RunGate(self.spec, task, f'{self.directory}/evidence/protocol-freeze.json')

    def check(self, task='T017', run_id='gate-a-run-1'):
        return runner.check_run_gate(self.root, self.gate(task), run_id)


class RunGateTests(unittest.TestCase):
    """SPEC-090 REQ-017/REQ-045 (SC-022, SC-053) and SPEC-091 REQ-045 (SC-056): each refusal has a passing control."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.fx = RunGateFixture(Path(self.tmp.name))
        self.fx.yes(self.fx.line())

    def tearDown(self):
        self.tmp.cleanup()

    def refused(self, code, **kwargs):
        with self.assertRaises(runner.RunnerError) as caught:
            self.fx.check(**kwargs)
        self.assertEqual(caught.exception.code, code)
        return str(caught.exception)

    def test_control_a_complete_record_passes_and_is_recorded(self):
        record = self.fx.check()
        self.assertEqual((record['specification'], record['task'], record['runId']), ('SPEC-090', 'T017', 'gate-a-run-1'))
        self.assertEqual(record['protocolSha256'], self.fx.protocol_sha)
        self.assertEqual([r['task'] for r in record['simulationRecords']], ['T004', 'T005', 'T006', 'T007', 'T019'])
        self.assertEqual(record['ownerYes'], {'path': f'{SPEC090}/evidence/owner-yes.md', 'date': TODAY})

    def test_a_missing_or_unknown_freeze_record_is_refused(self):
        (self.fx.root / SPEC090 / 'evidence/protocol-freeze.json').unlink()
        self.refused('protocol-not-frozen')
        self.fx.write_freeze(schema='braid-lightning-gate-freeze/v9')
        self.refused('protocol-not-frozen')
        self.fx.write_freeze(specification='SPEC-091')
        self.refused('protocol-not-frozen')

    def test_a_changed_protocol_is_refused(self):
        (self.fx.root / self.fx.protocol).write_text('# Protocol, edited after the freeze\n')
        self.refused('protocol-hash-mismatch')

    def test_sc022_a_protocol_without_a_simulation_record_is_refused(self):
        self.fx.records = [r for r in self.fx.records if r['task'] != 'T005']
        self.fx.write_protocol()
        self.assertIn('T005', self.refused('simulation-record-missing'))

    def test_a_record_hash_the_protocol_does_not_carry_is_refused(self):
        self.fx.write_protocol(carried=[r['sha256'] for r in self.fx.records[1:]])
        self.fx.yes(self.fx.line())
        self.assertIn('T004', self.refused('simulation-record-missing'))

    def test_a_hash_inside_a_longer_hex_run_is_not_carried(self):
        self.fx.write_protocol(carried=[r['sha256'] + '0' for r in self.fx.records])
        self.fx.yes(self.fx.line())
        self.refused('simulation-record-missing')

    def test_a_malformed_or_repeated_simulation_entry_is_refused(self):
        for records in ([*self.fx.records, {**self.fx.records[0], 'note': 'x'}], [*self.fx.records, self.fx.records[0]]):
            with self.subTest(records=len(records)):
                self.fx.write_freeze(simulationRecords=records)
                self.refused('protocol-not-frozen')

    def test_a_changed_or_missing_simulation_file_is_refused(self):
        (self.fx.root / self.fx.records[0]['path']).write_text('{"task": "T004", "seed": 8}')
        self.refused('simulation-hash-mismatch')
        (self.fx.root / self.fx.records[0]['path']).unlink()
        self.refused('simulation-record-missing')

    def test_the_pilot_needs_t004_to_t007_but_a_sized_run_also_needs_t019(self):
        self.fx.records = [r for r in self.fx.records if r['task'] != 'T019']
        self.fx.write_protocol()
        self.fx.yes(self.fx.line('T020'), self.fx.line('T017'))
        self.assertEqual(self.fx.check('T020')['task'], 'T020')  # control: the pilot runs without T019
        self.assertIn('T019', self.refused('simulation-record-missing', task='T017'))

    def test_paths_outside_the_checkout_are_refused(self):
        self.fx.write_freeze(protocolPath='../outside.md')
        self.refused('protocol-not-frozen')
        with self.assertRaises(runner.RunnerError) as caught:
            runner.check_run_gate(self.fx.root, runner.RunGate('SPEC-090', 'T017', 'specs/other/freeze.json'),
                                  'gate-a-run-1')
        self.assertEqual(caught.exception.code, 'protocol-not-frozen')

    def test_sc053_no_matching_owner_yes_line_is_refused_and_names_the_record(self):
        (self.fx.root / SPEC090 / 'evidence/owner-yes.md').unlink()
        message = self.refused('owner-yes-missing')
        self.assertIn(f'{SPEC090}/evidence/owner-yes.md', message)
        for line in (self.fx.line(run_id='another-run'), self.fx.line(task='T022'), self.fx.line(spec='SPEC-091'),
                     self.fx.line(day='2026-13-01'), self.fx.line(day='2999-01-01'),
                     self.fx.line().replace(f'- {TODAY} ', '- ')):
            with self.subTest(line=line):
                self.fx.yes(line)
                message = self.refused('owner-yes-missing')
                self.assertIn('gate-a-run-1', message)
                self.assertIn(self.fx.protocol_sha, message)

    def test_an_owner_yes_line_naming_another_hash_is_refused(self):
        self.fx.yes(self.fx.line(protocol='a' * 64))
        self.refused('owner-yes-hash-mismatch')
        self.fx.yes(self.fx.line(protocol='a' * 64), self.fx.line())  # control: one matching line is enough
        self.assertEqual(self.fx.check()['protocolSha256'], self.fx.protocol_sha)

    def test_a_gated_run_needs_its_run_id_and_a_known_specification(self):
        self.refused('owner-yes-missing', run_id=None)
        for gate in (runner.RunGate('SPEC-079', 'T017', f'{SPEC090}/evidence/protocol-freeze.json'),
                     runner.RunGate('SPEC-090', 'task-17', f'{SPEC090}/evidence/protocol-freeze.json')):
            with self.subTest(gate=gate), self.assertRaises(runner.RunnerError) as caught:
                runner.check_run_gate(self.fx.root, gate, 'gate-a-run-1')
            self.assertEqual(caught.exception.code, 'config-enum')

    def test_sc056_a_spec091_run_reuses_the_gate_with_its_own_record_and_t007(self):
        fx = RunGateFixture(Path(self.tmp.name) / 'b', spec='SPEC-091', tasks=('T007',))
        fx.yes(fx.line('T008', 'gate-b-pilot'))
        self.assertEqual(fx.check('T008', 'gate-b-pilot')['ownerYes']['path'], f'{SPEC091}/evidence/owner-yes.md')
        fx.yes(fx.line('T008', 'other-run'))
        with self.assertRaises(runner.RunnerError) as caught:
            fx.check('T008', 'gate-b-pilot')
        self.assertEqual(caught.exception.code, 'owner-yes-missing')
        fx.yes(fx.line('T008', 'gate-b-pilot'))
        fx.records = []
        fx.write_protocol()
        fx.yes(fx.line('T008', 'gate-b-pilot'))
        with self.assertRaises(runner.RunnerError) as caught:
            fx.check('T008', 'gate-b-pilot')
        self.assertEqual(caught.exception.code, 'simulation-record-missing')
        self.assertIn('T007', str(caught.exception))


class RunGateRunnerTests(Base):
    """The runner applies the gate before the store, the profile or any launch."""

    def no_launch(self):
        return patch('subprocess.Popen', side_effect=AssertionError('launched'))

    def test_a_gated_run_is_refused_before_any_rollout_or_store(self):
        gate = runner.RunGate('SPEC-090', 'T017', f'{SPEC090}/evidence/protocol-freeze.json')
        with self.no_launch(), self.assertRaises(runner.RunnerError) as caught:
            self.run_fake(gate=gate, run_id='gate-a-run-1')
        self.assertEqual(caught.exception.code, 'protocol-not-frozen')  # this checkout has no SPEC-090 freeze
        self.assertFalse(store.runs_root(self.home).exists())

    def test_a_governed_prompt_set_needs_the_gate_for_a_real_run(self):
        with patch.dict(runner.GOVERNED, {'development': 'SPEC-090'}):
            with self.no_launch(), self.assertRaises(runner.RunnerError) as caught:
                runner.run(self.home, profile(), environ=CLEAN_ENV, run_id='gate-a-run-1')
            self.assertEqual(caught.exception.code, 'owner-yes-missing')
            self.assertFalse(store.runs_root(self.home).exists())
            status = self.run_fake()  # control: a fake-host pipeline run spends no quota
            self.assertEqual(status['completed'], len(CASES))
            self.assertIsNone(status['gate'])

    def test_a_gate_of_another_specification_is_refused_on_a_governed_set(self):
        gate = runner.RunGate('SPEC-091', 'T008', f'{SPEC091}/evidence/protocol-freeze.json')
        with patch.dict(runner.GOVERNED, {'development': 'SPEC-090'}), patch.object(runner, 'check_run_gate') as checked, \
                self.no_launch(), self.assertRaises(runner.RunnerError) as caught:
            self.run_fake(gate=gate, run_id='gate-b-pilot')
        self.assertEqual(caught.exception.code, 'owner-yes-missing')
        checked.assert_not_called()

    def test_a_passing_gate_is_carried_into_status_and_metadata(self):
        record = {'specification': 'SPEC-090', 'task': 'T020', 'runId': 'gate-a-pilot', 'protocolSha256': 'b' * 64,
                  'simulationRecords': [], 'ownerYes': {'path': f'{SPEC090}/evidence/owner-yes.md', 'date': TODAY}}
        gate = runner.RunGate('SPEC-090', 'T020', f'{SPEC090}/evidence/protocol-freeze.json')
        with patch.object(runner, 'check_run_gate', return_value=record) as checked:
            status = self.run_fake(gate=gate, run_id='gate-a-pilot', models={'claude-code': 'pinned-model'})
        checked.assert_called_once_with(ROOT, gate, 'gate-a-pilot')
        self.assertEqual(status['gate'], record)
        meta = runner.metadata_report(self.home, 'gate-a-pilot')
        self.assertTrue(all(r['protocolSha256'] == 'b' * 64 for r in meta['rollouts']))


class MetadataTests(Base):
    """SPEC-090 REQ-014 (SC-019): per-rollout metadata, and a report that fails on a missing field."""

    def pinned(self, **kwargs):
        return self.run_fake(models={'claude-code': 'pinned-model'}, **kwargs)

    def test_control_every_scored_rollout_carries_every_field(self):
        status = self.pinned()
        manifest = store.RunStore(self.home, status['runId']).manifest()
        self.assertEqual(status['configDigest'], manifest['configDigest'])
        meta = runner.metadata_report(self.home, status['runId'])
        self.assertEqual(len(meta['rollouts']), len(CASES))
        self.assertEqual(meta['configDigest'], manifest['configDigest'])
        for row in meta['rollouts']:
            self.assertEqual(set(row), set(runner.META_FIELDS) | {'rolloutId', 'attemptId'})
            self.assertEqual((row['model'], row['serverModel'], row['pluginVersion']),
                             ('pinned-model', 'fake-claude-model', '0.0.0-fake'))
            self.assertTrue(row['hostCliVersion'])
            self.assertEqual((row['toolCallCount'] > 0, row['skillInvoked']), (True, False))
            self.assertIsNone(row['protocolSha256'])

    def test_an_unpinned_model_fails_the_report(self):
        status = self.run_fake()
        with self.assertRaises(runner.RunnerError) as caught:
            runner.metadata_report(self.home, status['runId'])
        self.assertEqual(caught.exception.code, 'report-field-missing')
        self.assertIn('model', str(caught.exception))

    def test_a_run_mixing_gated_and_ungated_rollouts_fails_the_report(self):
        status = self.pinned()
        path = store.RunStore(self.home, status['runId']).root / store.META
        lines = path.read_text().splitlines()
        row = json.loads(lines[0])
        row['protocolSha256'] = 'c' * 64
        path.write_text('\n'.join([json.dumps(row), *lines[1:]]) + '\n')
        with self.assertRaises(runner.RunnerError) as caught:
            runner.metadata_report(self.home, status['runId'])
        self.assertEqual(caught.exception.code, 'report-field-missing')

    def test_a_recorded_synthetic_attempt_is_not_a_scored_rollout(self):
        # an attempt recorded before the "<synthetic>" model was recognised (the stopped SPEC-090 T020 pilot)
        status = self.pinned()
        path = store.RunStore(self.home, status['runId']).root / store.META
        lines = path.read_text().splitlines()
        row = json.loads(lines[0])
        row['serverModel'] = '<synthetic>,fake-claude-model'
        path.write_text('\n'.join([json.dumps(row), *lines[1:]]) + '\n')
        rows = runner.metadata_report(self.home, status['runId'])['rollouts']
        self.assertEqual(len(rows), len(lines) - 1)
        self.assertNotIn(row['attemptId'], {r['attemptId'] for r in rows})

    def test_a_missing_record_or_field_fails_the_report(self):
        status = self.pinned()
        path = store.RunStore(self.home, status['runId']).root / store.META
        lines = path.read_text().splitlines()
        path.write_text('\n'.join(lines[1:]) + '\n')
        with self.assertRaises(runner.RunnerError) as caught:
            runner.metadata_report(self.home, status['runId'])
        self.assertEqual(caught.exception.code, 'report-field-missing')
        row = json.loads(lines[0])
        del row['serverModel']
        path.write_text('\n'.join([json.dumps(row), *lines[1:]]) + '\n')
        with self.assertRaises(runner.RunnerError) as caught:
            runner.metadata_report(self.home, status['runId'])
        self.assertEqual(caught.exception.code, 'store-shape')

    def test_the_store_accepts_only_exact_metadata_records(self):
        status = self.pinned()
        run = store.RunStore(self.home, status['runId'])
        good = run.read_meta()[0]
        run.append_meta(good)  # control
        for broken in ({**good, 'extra': 1}, {k: v for k, v in good.items() if k != 'skillInvoked'},
                       {**good, 'toolCallCount': -1}, {**good, 'skillInvoked': 'yes'}, {**good, 'configDigest': 'x'},
                       {**good, 'schema': 'braid-lightning-rollout-meta/v9'}, {**good, 'model': 'm' * 200}):
            with self.subTest(keys=sorted(set(broken) ^ set(good)) or sorted(k for k in good if broken.get(k) != good[k])), \
                    self.assertRaises(store.StoreError):
                run.append_meta(broken)

    def test_skill_invoked_counts_only_this_plugins_skill(self):
        def transcript(*calls):
            return parse_claude(json.dumps({'type': 'assistant', 'message': {'model': 'm', 'content': [
                {'type': 'tool_use', 'id': f't{i}', 'name': name, 'input': args} for i, (name, args) in enumerate(calls)]}}))
        self.assertTrue(runner.skill_invoked(transcript(('Skill', {'skill': 'agent-braid:analyze'}))))
        self.assertTrue(runner.skill_invoked(transcript(('Skill', {'skill': 'agent-braid'}))))
        self.assertFalse(runner.skill_invoked(transcript(('Skill', {'skill': 'other:skill'}))))
        self.assertFalse(runner.skill_invoked(transcript(('Skill', {'skill': 'agent-braid-other:x'}))))
        from agent_braid.lightning_hosts import ToolCall, Transcript
        self.assertTrue(runner.skill_invoked(Transcript(tool_calls=[ToolCall('skill', {'name': 'agent-braid-analyze'}, '', False)])))
        self.assertFalse(runner.skill_invoked(Transcript(tool_calls=[ToolCall('skill', {'name': 'other-analyze'}, '', False)])))
        self.assertFalse(runner.skill_invoked(transcript(('ToolSearch', {'query': 'agent-braid:analyze'}))))
        self.assertFalse(runner.skill_invoked(transcript()))

    def test_existing_reports_are_not_rewritten(self):
        status = self.pinned()
        report = runner.report(self.home, status['runId'])
        self.assertEqual(set(report), {'runId', 'labels', 'hosts', 'replayMatches', 'claim', 'executionAuthorization'})
        run = store.RunStore(self.home, status['runId'])
        self.assertEqual(set(json.loads((run.root / 'results.jsonl').read_text().splitlines()[0])), {
            'schema', 'runId', 'rolloutId', 'attemptId', 'promptSet', 'promptSetSha256', 'hostVersion', 'model',
            'repetition', 'keySource', 'credentialPresent', 'stop', 'refusal', 'startedAt', 'endedAt',
            'durationSeconds', 'parsedAttempts', 'transcriptSha256', 'rewardSha256', 'label',
            'executionAuthorization'})  # the SPEC-071 result record SPEC-078 and SPEC-079 reports read
        self.assertNotIn('skillInvoked', (run.root / 'results.jsonl').read_text())


class ParallelTests(Base):
    """SPEC-090 REQ-018 / SC-023 (T015): no OD-6 adoption is recorded, so `parallel` above 1 is refused."""

    def test_sc023_parallel_above_one_refuses_before_the_run_starts(self):
        for value in (2, 4):
            with self.subTest(parallel=value), self.assertRaises(runner.RunnerError) as caught:
                with patch.object(runner, 'checkout_root', side_effect=AssertionError('checked first')):
                    self.run_fake(profile(parallel=value))
            self.assertEqual(caught.exception.code, 'parallel-not-adopted')
            self.assertIn('OD-6', str(caught.exception))
        self.assertFalse((self.home / 'lightning').exists())  # no store, no rollout

    def test_control_parallel_one_runs(self):
        status = self.run_fake(profile(parallel=1), case_ids=['DEV-01'])
        self.assertEqual((status['completed'], status['refusal']), (1, None))

    def test_the_guard_follows_the_recorded_od6_decision(self):
        record = (ROOT / runner.OD6_RECORD).read_text()
        row = next(line for line in record.splitlines() if line.startswith('| OD-6 |'))
        self.assertIn('Keep `parallel` = 1', row)  # no adoption: the guard keeps 1
        self.assertEqual(runner.OD6_ADOPTED_PARALLEL, 1)
        runner.check_parallel(profile(parallel=1))
        with patch.object(runner, 'OD6_ADOPTED_PARALLEL', 2):  # what a recorded adoption of 2 would change
            runner.check_parallel(profile(parallel=2))
            with self.assertRaises(runner.RunnerError):
                runner.check_parallel(profile(parallel=3))

if __name__ == '__main__':
    unittest.main()
