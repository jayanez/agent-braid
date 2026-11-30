# SPDX-License-Identifier: AGPL-3.0-only
"""SPEC-091 T003 in the Lightning runner: the gate B laboratory profile in `run_lab_session` (REQ-004, REQ-021,
REQ-022, REQ-045).

Fake hosts only: no model is contacted and no rollout is spent. Every refusal has a passing control.
"""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from agent_braid import lightning_config as config
from agent_braid import lightning_hosts as hosts
from agent_braid import lightning_runner as runner
from scripts import spec069_native_runs as driver
from tests.test_spec090_pilot import ARMS, BLOCKS, CLEAN_ENV, FAKE_MODEL, PROMPT_FILE, drift
from tests.test_spec091_lab import GATE_B, local_pins, write_skills

GATE = runner.RunGate('SPEC-091', 'T008', 'specs/091-invocation-gate/evidence/protocol-freeze.json')
RECORD = {'specification': 'SPEC-091', 'task': 'T008', 'runId': 'gate-b-fake-1', 'protocolSha256': 'd' * 64,
          'simulationRecords': [], 'ownerYes': {'path': 'x', 'date': '2026-11-29'}}


def gate_b_config(**rollout):
    return config.build({'target': {'lab': GATE_B}, 'rollout': {'repetitions': 1, 'hosts': ['claude-code'], **rollout}})


class GateBSessionTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        base = Path(self.tmp.name).resolve()
        self.home = base / 'home'
        self.pins = local_pins()
        patcher = patch.object(hosts, 'GATE_B_SKILLS', self.pins)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.skills = write_skills(base / 'skills', self.pins)
        self.lab = hosts.lab_profile(GATE_B)

    def tearDown(self):
        self.tmp.cleanup()

    def session(self, run_id='gate-b-fake-1', gate=None, **kwargs):
        kwargs.setdefault('drift', drift())
        kwargs.setdefault('fake_hosts', True)
        kwargs.setdefault('environ', CLEAN_ENV)
        kwargs.setdefault('config', gate_b_config())
        kwargs.setdefault('laboratory', GATE_B)
        kwargs.setdefault('co_skills_dir', self.skills)
        return runner.run_lab_session(self.home, run_id, gate, arms=ARMS, prompt_file=PROMPT_FILE, blocks=BLOCKS,
                                      prompt_set='development', model=FAKE_MODEL, **kwargs)

    def refused(self, code, **kwargs):
        with self.assertRaises(runner.RunnerError) as caught:
            self.session(**kwargs)
        self.assertEqual(caught.exception.code, code, str(caught.exception))
        return caught.exception

    def test_fake_session_runs_the_gate_b_profile(self):  # SC-004, SC-023 through run_session
        seen = []
        real = runner.OsSandbox

        def sandbox(protected, **kwargs):
            seen.append(list(protected))
            return real(protected, **kwargs)

        with patch.object(runner, 'OsSandbox', sandbox):
            status = self.session()
        # the sandbox of a gate B session also denies the checkout's specs/ (REQ-022)
        self.assertIn(runner.checkout_root() / 'specs', seen[0])
        self.assertEqual((status['refusal'], status['session']['stop'], status['session']['unfilled']),
                         (None, None, 0))
        self.assertTrue(status['teardown']['clean'])
        self.assertEqual(status['laboratory'], {'name': GATE_B, 'sha256': self.lab.sha256,
                                                'approval': hosts.GATE_B_APPROVAL})
        for name in ARMS:
            arm = status['arms'][name]
            self.assertEqual([s['name'] for s in arm['coInstalledSkills']], [p.name for p in self.pins])
        # the configuration digest binds the profile record (REQ-004): tools and pinned skills
        manifest = runner.store_mod.RunStore(self.home, 'gate-b-fake-1').manifest()
        self.assertEqual(manifest['configDigest'],
                         config.digest(gate_b_config(), lab_record=self.lab.canonical_bytes()))
        spec069 = config.build({'rollout': {'repetitions': 1, 'hosts': ['claude-code']}})
        self.assertNotEqual(manifest['configDigest'], config.digest(spec069))

    def test_a_synthetic_host_message_stops_a_gate_b_session_as_a_host_api_error(self):
        # the gate B laboratory shares the SPEC-090 session path: no model change, the slot is re-run on resume
        synthetic = '{"type": "assistant", "message": {"model": "<synthetic>", "content": []}}'
        parse, calls = runner.PARSERS['claude-code'], []

        def parser(stdout):
            calls.append(1)
            return parse(stdout + '\n' + synthetic if len(calls) == 3 else stdout)
        with patch.dict(runner.PARSERS, {'claude-code': parser}):
            first = self.session()
        self.assertEqual((first['refusal'], first['session']['stop']), (None, runner.HOST_API_ERROR))
        second = self.session()
        self.assertEqual((second['session']['session'], second['session']['unfilled']), (2, 0))

    def test_profile_and_configuration_must_agree(self):
        spec069 = config.build({'rollout': {'repetitions': 1, 'hosts': ['claude-code']}})
        self.refused('lab-record-mismatch', config=spec069)  # gate B session, SPEC-069 configuration
        self.refused('lab-record-mismatch', laboratory=None, co_skills_dir=None)  # the reverse
        self.assertFalse((self.home / 'lightning').exists())

    def test_pinned_skills_are_required(self):  # SC-004: only a local copy that matches its pin is installed
        with patch.object(runner, '_open_host', side_effect=AssertionError('no host may start')):
            self.refused('skill-pin-mismatch', co_skills_dir=None)
        self.assertFalse((self.home / 'lightning').exists())
        tampered = write_skills(Path(self.tmp.name) / 'tampered', self.pins, tamper=self.pins[0].name)
        with patch.object(runner, '_open_host', side_effect=AssertionError('no host may start')):
            self.assertIn(self.pins[0].name, str(self.refused('skill-pin-mismatch', co_skills_dir=tampered)))
        self.assertFalse((self.home / 'lightning').exists())  # refused before any store or host

    def test_resume_keeps_the_configuration_and_laboratory(self):  # REQ-004 across sessions of one run
        spec069 = config.build({'rollout': {'repetitions': 1, 'hosts': ['claude-code']}})
        runner.store_mod.RunStore(self.home, 'shared-1').create(config_digest=config.digest(spec069))
        self.refused('config-digest-mismatch', run_id='shared-1')
        self.session('gate-b-2')
        # control: the same configuration and laboratory pass the digest check (and find every slot filled)
        self.refused('run-complete', run_id='gate-b-2')
        with self.assertRaises(runner.RunnerError) as caught:
            self.session('gate-b-2', laboratory=None, co_skills_dir=None, config=spec069)
        self.assertEqual(caught.exception.code, 'config-digest-mismatch')

    def test_gate_b_tools_reach_the_host_and_the_classifier(self):  # SC-023: Read, Grep, Glob are the OD-5 tools
        real_scenario, real_argv, argvs = driver.build_fake_scenario, driver.prompt_argv, []

        def scenario(cases, variant, reference):
            value = real_scenario(cases, variant, reference)
            first = value[cases[0]['prompt']]
            first['steps'].insert(1, {'tool': 'Read', 'args': {'file_path': 'README.md'}, 'executed': True})
            return value

        def argv(host, prompt, ns):
            argvs.append(real_argv(host, prompt, ns))
            return argvs[-1]

        spec069 = config.build({'rollout': {'repetitions': 1, 'hosts': ['claude-code']}})
        with patch.object(driver, 'build_fake_scenario', scenario), patch.object(driver, 'prompt_argv', argv):
            gate_b = self.session('read-gate-b')
            argvs_b, argvs[:] = list(argvs), []
            plain = self.session('read-spec069', laboratory=None, co_skills_dir=None, config=spec069)
        self.assertEqual((gate_b['refusal'], gate_b['session']['unfilled']), (None, 0))  # a competitor, not denied
        self.assertEqual(plain['refusal'], 'isolation-failed')  # control: the same call stops a SPEC-069 session
        tools = argvs_b[0][argvs_b[0].index('--tools') + 1].split(',')
        self.assertTrue({'Read', 'Grep', 'Glob'} <= set(tools))
        self.assertNotIn('Bash', tools)
        self.assertNotIn('Read', argvs[0][argvs[0].index('--tools') + 1].split(','))

    def test_real_session_needs_spec091_gate_and_approval(self):  # REQ-045, OD-5
        spec090 = runner.RunGate('SPEC-090', 'T020', 'specs/090-lightning-evaluation-v2/evidence/protocol-freeze.json')
        with patch.object(runner, 'check_run_gate', return_value=RECORD), \
                patch.object(runner, 'load_drift', return_value=drift()), \
                patch.object(runner, '_open_host', side_effect=AssertionError('no host may start')):
            self.refused('lab-gate-mismatch', gate=spec090, fake_hosts=False)
            with patch.object(hosts, 'GATE_B_APPROVAL', None):
                self.refused('lab-unapproved', gate=GATE, fake_hosts=False)
            # control: an approved SPEC-091 gate passes the laboratory checks and reaches the arms' skill check
            self.refused('skill-hash-mismatch', gate=GATE, fake_hosts=False)
        self.assertFalse((self.home / 'lightning').exists())
        self.refused('owner-yes-missing', fake_hosts=False)  # no gate at all

    def test_spec069_session_is_unchanged(self):
        spec069 = config.build({'rollout': {'repetitions': 1, 'hosts': ['claude-code']}})
        status = self.session('spec069-fake-1', laboratory=None, co_skills_dir=None, config=spec069)
        self.assertEqual((status['refusal'], status['session']['unfilled']), (None, 0))
        self.assertIsNone(status['laboratory'])
        self.assertTrue(all(arm['coInstalledSkills'] is None for arm in status['arms'].values()))
        manifest = runner.store_mod.RunStore(self.home, 'spec069-fake-1').manifest()
        self.assertEqual(manifest['configDigest'], config.digest(spec069))


if __name__ == '__main__':
    unittest.main()
