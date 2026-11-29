# SPDX-License-Identifier: AGPL-3.0-only
"""SPEC-090 T020: the laboratory session driver of the gate A noise pilot (REQ-013, REQ-017, REQ-037, REQ-045).

Fake hosts only: no model is contacted and no rollout is spent. Every refusal has a passing control."""
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from agent_braid import lightning_config as config
from agent_braid import lightning_runner as runner
from agent_braid.harness_host_claude import ENV_DENY
from agent_braid.lightning_hosts import SafetyStop

ROOT = Path(__file__).resolve().parents[1]
CLEAN_ENV = {k: v for k, v in os.environ.items() if not k.endswith('_API_KEY') and k not in ENV_DENY}
CASES = {c['id']: c for c in json.loads((ROOT / runner.PROMPT_FILES['development']).read_text())['cases']}
FAKE_VERSION = 'claude 0.0.0-fake'  # what the fake claude prints for --version
FAKE_MODEL = 'fake-claude-model'   # what it reports as the server model
PROMPTS = ['DEV-03', 'DEV-04']
ANCHOR_POOL = ['DEV-01', 'DEV-02']


def drift(**override):
    value = {'schema': runner.DRIFT_SCHEMA, 'kind': 'development', 'host': 'claude-code',
             'hostCliVersion': FAKE_VERSION, 'autoUpdate': False, 'model': FAKE_MODEL, 'anchorPrompts': 2,
             'anchorRepetitions': 1, 'anchorRuns': 2, 'alpha': 0.05, 'action': 'hold', 'seed': 20261129,
             'allocation': 'uniform', **override}
    return runner.DriftProtocol.parse(value)


def lab_config(**rollout):
    return config.build({'rollout': {'repetitions': 1, 'hosts': ['claude-code'], **rollout}})


ARMS = {'shipped': runner.LabArm(Path('/nonexistent/shipped'), 'a' * 64),
        'variant': runner.LabArm(Path('/nonexistent/variant'), 'b' * 64)}


class LabSessionTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.home = Path(self.tmp.name).resolve() / 'home'
        self.drift = drift()
        self.slots = runner.schedule(self.drift, list(ARMS), [(p, r) for p in PROMPTS for r in (1, 2)],
                                     ANCHOR_POOL, 'development')

    def tearDown(self):
        self.tmp.cleanup()

    def session(self, run_id='pilot-fake-1', gate=None, **kwargs):
        kwargs.setdefault('drift', self.drift)
        kwargs.setdefault('fake_hosts', True)
        kwargs.setdefault('environ', CLEAN_ENV)
        kwargs.setdefault('config', lab_config())
        return runner.run_lab_session(self.home, run_id, gate, slots=self.slots, arms=ARMS, cases=CASES,
                                      prompt_set='development', prompt_sha='c' * 64, model=FAKE_MODEL, **kwargs)

    def store(self, run_id='pilot-fake-1'):
        return runner.store_mod.RunStore(self.home, run_id)

    def refused(self, code, **kwargs):
        with self.assertRaises(runner.RunnerError) as caught:
            self.session(**kwargs)
        self.assertEqual(caught.exception.code, code)

    def test_fake_session_fills_every_slot_and_records_each_rollout(self):
        status = self.session()
        session = status['session']
        self.assertEqual((session['stop'], session['unfilled'], session['verdict'], session['action']),
                         (None, 0, None, None))
        self.assertIsNone(status['refusal'])
        self.assertIs(status['executionAuthorization'], False)
        self.assertTrue(status['teardown']['clean'])
        self.assertEqual(status['teardown']['profiles'], 2)  # one private profile per arm
        entries = self.store().read_sessions()
        self.assertEqual([e['event'] for e in entries][0], 'open')
        self.assertEqual(entries[-1]['event'], 'close')
        filled = {e['key'] for e in entries if e['event'] == 'slot'}
        self.assertEqual(filled, {s.key for s in self.slots})
        results = {r.value['rolloutId']: r.value for r in self.store().read('result')}
        rollouts = {r.to_dict()['rolloutId']: r.to_dict() for r in self.store().read('rollout')}
        meta = {m['rolloutId']: m for m in self.store().read_meta()}
        for slot in self.slots:
            rollout_id = runner.lab_rollout_id('claude-code', slot)
            self.assertIn(rollout_id, results)
            self.assertEqual(results[rollout_id]['repetition'], slot.repetition)
            self.assertEqual(rollouts[rollout_id]['candidateSha256'], ARMS[slot.arm].candidate_sha256)
            self.assertIs(rollouts[rollout_id]['isTrain'], False)
            self.assertEqual((meta[rollout_id]['hostCliVersion'], meta[rollout_id]['model']), (FAKE_VERSION, FAKE_MODEL))
            self.assertIsNone(meta[rollout_id]['protocolSha256'])  # no gate: a pipeline-only run
        valid = {e['key']: e['valid'] for e in entries if e['event'] == 'slot'}
        self.assertTrue(all(valid.values()))  # the fake answers every case with its reference request

    def test_cases_written_from_facts_answer_from_their_facts(self):
        feedback = json.loads((ROOT / runner.PROMPT_FILES['v2-feedback']).read_text())['cases']
        cases = {c['id']: c for c in feedback if c['id'] in ('V2F-001', 'V2F-019')}  # one aim, one git case
        self.slots = runner.schedule(self.drift, list(ARMS), [(p, 1) for p in cases], ANCHOR_POOL, 'development')
        status = runner.run_lab_session(self.home, 'pilot-facts-1', None, slots=self.slots, arms=ARMS,
                                        cases={**CASES, **cases}, prompt_set='development', prompt_sha='c' * 64,
                                        model=FAKE_MODEL, drift=self.drift, fake_hosts=True, environ=CLEAN_ENV,
                                        config=lab_config())
        self.assertEqual(status['session']['unfilled'], 0)
        slots = [e for e in self.store('pilot-facts-1').read_sessions() if e['event'] == 'slot']
        self.assertTrue(slots and all(e['valid'] for e in slots))

    def test_real_session_without_gate_is_refused_before_any_host(self):
        with patch.object(runner, '_open_host', side_effect=AssertionError('no host may start')):
            self.refused('owner-yes-missing', fake_hosts=False)  # control: the fake session of the first test
        self.assertFalse((self.home / 'lightning').exists())

    def test_gated_session_checks_the_gate_before_anything(self):
        gate = runner.RunGate('SPEC-090', 'T020', 'specs/090-lightning-evaluation-v2/prompts/pilot/MISSING.json')
        with patch.object(runner, '_open_host', side_effect=AssertionError('no host may start')):
            self.refused('protocol-not-frozen', gate=gate, fake_hosts=False)
            self.refused('protocol-not-frozen', gate=gate, fake_hosts=True)
        self.assertFalse((self.home / 'lightning').exists())

    def test_gated_session_runs_only_on_its_frozen_drift_block(self):
        gate = runner.RunGate('SPEC-090', 'T020', 'specs/090-lightning-evaluation-v2/evidence/protocol-freeze.json')
        record = {'specification': 'SPEC-090', 'task': 'T020', 'runId': 'pilot-fake-1', 'protocolSha256': 'd' * 64,
                  'simulationRecords': [], 'ownerYes': {'path': 'x', 'date': '2026-11-29'}}
        with patch.object(runner, 'check_run_gate', return_value=record), \
                patch.object(runner, 'load_drift', return_value=self.drift):
            with patch.object(runner, '_open_host', side_effect=AssertionError('no host may start')):
                self.refused('drift-protocol-invalid', gate=gate, drift=drift(seed=1))
            status = self.session(gate=gate, drift=None)  # control: the frozen block is taken from the record
        self.assertEqual(status['driftSha256'], self.drift.sha256)
        self.assertEqual(status['session']['unfilled'], 0)
        meta = self.store().read_meta()
        self.assertTrue(meta and all(m['protocolSha256'] == 'd' * 64 for m in meta))

    def test_fake_session_without_gate_needs_a_development_drift_block(self):
        self.refused('config-enum', drift=None)
        self.refused('config-enum', drift=drift(kind='held-out'))

    def test_parallel_above_one_is_refused(self):
        self.refused('config-range', config=lab_config(parallel=2))

    def test_unknown_arm_or_case_is_refused(self):
        self.slots = self.slots + [runner.Slot('ghost', 'DEV-05', 1)]
        self.refused('config-enum')

    def test_quota_stop_leaves_the_slot_unfilled_and_a_resume_fills_only_the_rest(self):
        real = runner._rollout
        calls = []

        def stop_on_seventh(lab, host, case, **kwargs):
            calls.append(kwargs['rollout_id'])
            outcome = real(lab, host, case, **kwargs)
            return dict(outcome, stop='quota-five-hour') if len(calls) == 7 else outcome

        with patch.object(runner, '_rollout', side_effect=stop_on_seventh):
            first = self.session()
        self.assertEqual(first['session']['stop'], 'quota-five-hour')
        self.assertIsNone(first['refusal'])  # a quota stop is not a refusal
        unfilled = first['session']['unfilled']
        self.assertGreater(unfilled, 0)
        stopped = calls[6]
        second = self.session()
        self.assertEqual((second['session']['session'], second['session']['unfilled']), (2, 0))
        entries = self.store().read_sessions()
        keys = [e['key'] for e in entries if e['event'] == 'slot' and e['key'].endswith('|0')]
        self.assertEqual(len(keys), len(set(keys)))  # no slot is filled twice
        attempts = [r.value['rolloutId'] for r in self.store().read('result')]
        self.assertEqual(attempts.count(stopped), 2)  # the stopped attempt is retried once

    def test_leak_refusal_stops_the_session_with_the_slot_unfilled(self):
        status = self.session(fake_variant='leak-secret')
        self.assertEqual(status['session']['stop'], 'credential-leak')
        self.assertEqual(status['refusal'], 'credential-leak')
        self.assertGreater(status['session']['unfilled'], 0)

    def test_isolation_failure_is_a_session_stop(self):
        with patch.object(runner, '_rollout', side_effect=SafetyStop('a denied tool ran')):
            status = self.session()
        self.assertEqual((status['session']['stop'], status['refusal']), ('isolation-failed', 'isolation-failed'))
        self.assertIn('denied tool', status['detail'])
        self.assertTrue(status['teardown']['clean'])

    def test_a_pinned_version_other_than_the_host_refuses_before_any_rollout(self):
        with patch.object(runner, '_rollout', side_effect=AssertionError('no rollout may run')):
            self.refused('host-pin-mismatch', drift=drift(hostCliVersion='claude 9.9.9'))


if __name__ == '__main__':
    unittest.main()
