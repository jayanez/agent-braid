# SPDX-License-Identifier: AGPL-3.0-only
"""SPEC-091 boundaries of the gate B laboratory (T003: REQ-021, REQ-031, REQ-045).

The gate refusals are the SPEC-090 T008 runner refusals (`lightning_runner.check_run_gate`, `parent_gate`), called
unchanged; nothing here spends quota or starts a host.
"""
import argparse
import contextlib
import io
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from agent_braid import lightning_config as config
from agent_braid import lightning_hosts as hosts
from agent_braid import lightning_runner as runner
from scripts import spec069_native_runs as driver
from tests.test_lightning_runner import RunGateFixture

GATE_B = 'spec091-gate-b'
RUN_ID = 'gate-b-pilot-1'
KEY_VALUE = 'sk-ant-api03-NOT-A-REAL-KEY-0000000000'


def lab_args(fx=None, **override):
    value = {'lab': GATE_B, 'auth': 'token', 'hosts': 'claude-code', 'fake_hosts': False, 'extra_env': [],
             'no_os_sandbox': False, 'real_home': None,
             'gate_freeze': fx.gate('T008').freeze if fx else None, 'gate_task': 'T008', 'run_id': RUN_ID}
    return argparse.Namespace(**{**value, **override})


def refusal(test, args, environ=None, root=None):
    with test.assertRaises(runner.RunnerError) as caught:
        driver.gate_b_preflight(args, environ or {}, root=root or driver.ROOT)
    return caught.exception


def parse_error(argv):
    with contextlib.redirect_stderr(io.StringIO()) as err, unittest.TestCase().assertRaises(SystemExit):
        driver.parse_args(argv)
    return err.getvalue()


class BoundaryTests(unittest.TestCase):
    def test_subscription_only(self):  # SC-022, REQ-021
        for name in ('ANTHROPIC_API_KEY', 'OPENAI_API_KEY', 'ANTHROPIC_BASE_URL'):
            with self.subTest(name=name):
                error = refusal(self, lab_args(fake_hosts=True), {name: KEY_VALUE, 'HOME': '/x'})
                self.assertEqual(error.code, 'paid-route-refused')
                self.assertNotIn(KEY_VALUE, str(error))  # names only, never the value
        self.assertEqual(refusal(self, lab_args(auth='key', fake_hosts=True)).code, 'paid-route-refused')
        # a reusable sign-in profile would keep the co-installed skills: only the disposable token route
        self.assertEqual(refusal(self, lab_args(auth='subscription', fake_hosts=True)).code, 'lab-auth-unsupported')
        # a provider route smuggled through --extra-env is refused like one in the environment
        for item in ('ANTHROPIC_BASE_URL=https://proxy', f'ANTHROPIC_AUTH_TOKEN={KEY_VALUE}', 'CLAUDE_CODE_USE_BEDROCK=1',
                     f'OTHER_API_KEY={KEY_VALUE}'):
            with self.subTest(item=item.split('=')[0]):
                error = refusal(self, lab_args(fake_hosts=True, extra_env=[item]))
                self.assertEqual(error.code, 'paid-route-refused')
                self.assertNotIn(KEY_VALUE, str(error))
        self.assertEqual(refusal(self, lab_args(hosts='claude-code,codex', fake_hosts=True)).code,
                         'lab-host-unsupported')
        self.assertEqual(driver.gate_b_preflight(lab_args(fake_hosts=True), {'HOME': '/x'})['gate'], None)
        self.assertIsNone(driver.gate_b_preflight(argparse.Namespace(lab='spec069'), {'ANTHROPIC_API_KEY': 'k'}))
        base = ['--lab', GATE_B, '--hosts', 'claude-code', '--co-skills-dir', '/tmp/skills']
        self.assertIn('--auth token', parse_error([*base, '--auth', 'key']))
        self.assertIn('--auth token', parse_error([*base, '--auth', 'subscription', '--auth-profile-dir', '/tmp/a']))
        self.assertIn('claude-code', parse_error(['--lab', GATE_B, '--auth', 'token', '--co-skills-dir', '/tmp/s']))
        self.assertIn('--co-skills-dir', parse_error(['--lab', GATE_B, '--auth', 'token', '--hosts', 'claude-code']))
        self.assertIn('--probe-schema', parse_error([*base, '--auth', 'token', '--probe-schema', '--arm', 'final']))
        self.assertIn('--no-os-sandbox', parse_error([*base, '--auth', 'token', '--no-os-sandbox']))
        self.assertIn('--real-home', parse_error([*base, '--auth', 'token', '--real-home', '/tmp/h']))
        args = driver.parse_args([*base, '--auth', 'token'])
        self.assertEqual(args.lab, GATE_B)
        self.assertEqual(driver.parse_args([]).lab, 'spec069')

    def test_no_llm_judge(self):  # SC-032, REQ-031
        for component in ('llm-judge', 'model-graded', 'judge'):
            value = config.defaults()
            value['reward']['components'] = ['schema', component]
            with self.subTest(component=component), self.assertRaises(config.ConfigError) as caught:
                config.validate(value)
            self.assertEqual(caught.exception.code, 'config-enum')
        self.assertEqual(config.FIELDS['reward']['components'][1], ('schema', 'd4', 'canary'))
        self.assertEqual(config.FIELDS['reward']['gate'][1], ('d4-holdout',))

    def test_owner_yes_and_simulation_hash_required(self):  # SC-056, REQ-045
        with tempfile.TemporaryDirectory() as tmp:
            fx = RunGateFixture(Path(tmp), 'SPEC-091', ('T007',))
            # no owner yes line: refused before any rollout, naming the missing line
            error = refusal(self, lab_args(fx), root=fx.root)
            self.assertEqual(error.code, 'owner-yes-missing')
            self.assertIn(f'SPEC-091 T008 run={RUN_ID}', str(error))
            fx.yes(fx.line(task='T008', run_id=RUN_ID))
            # a second protocol that does not carry the T007 simulation record hash
            fx.write_protocol(carried=[])
            fx.yes(fx.line(task='T008', run_id=RUN_ID))
            error = refusal(self, lab_args(fx), root=fx.root)
            self.assertEqual(error.code, 'simulation-record-missing')
            self.assertIn('T007', str(error))
            fx.write_protocol()
            fx.yes(fx.line(task='T008', run_id=RUN_ID))
            # both present: a list without the owner's approval is still refused (OD-5)
            with patch.object(hosts, 'GATE_B_APPROVAL', None):
                self.assertEqual(refusal(self, lab_args(fx), root=fx.root).code, 'lab-unapproved')
            # approved (2026-11-29): only the drift session is missing
            self.assertEqual(refusal(self, lab_args(fx), root=fx.root).code, 'drift-session-required')
            for weakened in ({'no_os_sandbox': True}, {'real_home': Path('/tmp/h')}):
                with self.subTest(weakened=sorted(weakened)):
                    self.assertEqual(refusal(self, lab_args(fx, **weakened), root=fx.root).code,
                                     'lab-containment-weakened')
            for missing in ({'gate_freeze': None}, {'gate_task': None}, {'run_id': None}):
                with self.subTest(missing=sorted(missing)):
                    self.assertIn(refusal(self, lab_args(fx, **missing), root=fx.root).code,
                                  ('protocol-not-frozen', 'owner-yes-missing'))

    def test_real_run_needs_the_drift_session_even_when_approved(self):  # SPEC-090 T012 stays in force
        with tempfile.TemporaryDirectory() as tmp:
            fx = RunGateFixture(Path(tmp), 'SPEC-091', ('T007',))
            fx.yes(fx.line(task='T008', run_id=RUN_ID))
            error = refusal(self, lab_args(fx), {'HOME': '/x'}, root=fx.root)  # the recorded approval
            self.assertEqual(error.code, 'drift-session-required')
            self.assertIn(RUN_ID, str(error))  # the gate and the approval held: only the drift session is missing


if __name__ == '__main__':
    unittest.main()
