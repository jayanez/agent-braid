# SPDX-License-Identifier: AGPL-3.0-only
"""SPEC-090 T020: the laboratory session driver of the gate A noise pilot (REQ-013, REQ-017, REQ-037, REQ-045).

Fake hosts only: no model is contacted and no rollout is spent. Every refusal has a passing control."""
import inspect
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
PROMPT_FILE = runner.PROMPT_FILES['development']
PROMPTS = ['DEV-03', 'DEV-04']
BLOCKS = [(p, r) for p in PROMPTS for r in (1, 2)]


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
        self.blocks = BLOCKS
        self.slots = runner.schedule(self.drift, list(ARMS), BLOCKS, sorted(CASES), 'development')

    def tearDown(self):
        self.tmp.cleanup()

    def session(self, run_id='pilot-fake-1', gate=None, **kwargs):
        kwargs.setdefault('drift', self.drift)
        kwargs.setdefault('fake_hosts', True)
        kwargs.setdefault('environ', CLEAN_ENV)
        kwargs.setdefault('config', lab_config())
        kwargs.setdefault('arms', ARMS)
        kwargs.setdefault('prompt_file', PROMPT_FILE)
        return runner.run_lab_session(self.home, run_id, gate, blocks=self.blocks, prompt_set='development',
                                      model=FAKE_MODEL, **kwargs)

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
        self.assertIn('V2F-019', {c['id'] for c in feedback if c['facts']['kind'] == 'git'})
        self.blocks = [('V2F-001', 1), ('V2F-019', 1)]  # one aim, one git case
        status = self.session('pilot-facts-1', prompt_file=runner.PROMPT_FILES['v2-feedback'])
        self.assertEqual(status['session']['unfilled'], 0)
        results = [r.value for r in self.store('pilot-facts-1').read('result')]
        shas = {r['promptSetSha256'] for r in results}
        self.assertEqual(len(shas), 2)  # the feedback file for slots, the SPEC-069 development file for anchors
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
        self.refused('parallel-not-adopted', config=lab_config(parallel=2))

    def test_unknown_case_or_prompt_file_is_refused(self):
        self.blocks = BLOCKS + [('GHOST-01', 1)]
        self.refused('config-enum')
        self.blocks = BLOCKS
        self.refused('config-enum', prompt_file='specs/090-lightning-evaluation-v2/prompts/missing.json')
        self.refused('config-enum', drift=drift(host='opencode'))  # OpenCode reports no server model
        self.refused('lab-unknown', laboratory='no-such-lab')
        self.blocks = [('DEV-03', 1, 'extra')]
        self.refused('config-enum')
        self.blocks = BLOCKS
        self.refused('config-enum', prompt_file='specs/069-aim-request-authoring/prompts/FREEZE.json')

    def outcome(self, **fields):
        """Wrap _rollout so the fourth rollout returns ``fields`` in place of its real outcome."""
        real, calls = runner._rollout, []

        def wrapped(lab, host, case, **kwargs):
            calls.append(kwargs['rollout_id'])
            outcome = real(lab, host, case, **kwargs)
            return dict(outcome, valid=False, **fields) if len(calls) == 4 else outcome
        return patch.object(runner, '_rollout', side_effect=wrapped), calls

    def test_a_timeout_with_a_reported_model_is_a_failed_repetition(self):
        patcher, calls = self.outcome(refusal='rollout-timeout')
        with patcher:
            status = self.session()
        self.assertEqual((status['session']['stop'], status['session']['unfilled']), (None, 0))
        entries = [e for e in self.store().read_sessions() if e['event'] == 'slot']
        self.assertEqual(sum(not e['valid'] for e in entries), 1)

    def test_a_rollout_without_a_server_model_leaves_the_slot_unfilled_without_a_model_change(self):
        patcher, calls = self.outcome(refusal='rollout-timeout', serverModel=None)
        with patcher:
            first = self.session()
        self.assertEqual(first['session']['stop'], 'server-model-unreported')
        self.assertGreater(first['session']['unfilled'], 0)
        second = self.session()  # no re-baseline needed: no host or model changed
        self.assertEqual((second['session']['session'], second['session']['unfilled']), (2, 0))

    def test_a_synthetic_host_message_is_a_host_api_error_that_a_later_session_reruns(self):
        # Claude Code's own "<synthetic>" assistant message (an API error) once stopped the real pilot as a model change
        synthetic = json.dumps({'type': 'assistant', 'message': {'model': '<synthetic>', 'role': 'assistant',
                                'content': [{'type': 'text', 'text': 'API Error: 529 Overloaded'}]}})
        parse, calls = runner.PARSERS['claude-code'], []

        def parser(stdout):
            calls.append(1)
            return parse(stdout + '\n' + synthetic if len(calls) == 4 else stdout)
        with patch.dict(runner.PARSERS, {'claude-code': parser}):
            first = self.session()
        self.assertEqual((first['session']['stop'], first['refusal']), (runner.HOST_API_ERROR, None))
        self.assertEqual(first['session']['verdict'], 'held')
        results = [r.value for r in self.store().read('result')]
        self.assertEqual([r['refusal'] for r in results].count(runner.HOST_API_ERROR), 1)
        refused = next(r for r in results if r['refusal'] == runner.HOST_API_ERROR)
        self.assertEqual(refused['model'], FAKE_MODEL)
        self.assertEqual({m['serverModel'] for m in self.store().read_meta()}, {FAKE_MODEL})
        entries = self.store().read_sessions()
        self.assertEqual(len([e for e in entries if e['event'] == 'slot']), 3)  # the refused slot is not recorded
        self.assertEqual(entries[-1]['stop'], runner.HOST_API_ERROR)
        second = self.session()  # no re-baseline: no model changed
        self.assertEqual((second['session']['session'], second['session']['unfilled'], second['session']['verdict']),
                         (2, 0, None))
        last = {r.value['rolloutId']: r.value for r in self.store().read('result')}
        self.assertIsNone(last[refused['rolloutId']]['refusal'])  # the re-run filled the slot

    def test_a_usage_limit_the_host_reports_in_a_synthetic_message_is_a_quota_stop(self):
        synthetic = json.dumps({'type': 'assistant', 'message': {'model': '<synthetic>', 'role': 'assistant',
                                'content': [{'type': 'text', 'text': "You've hit your 5-hour limit"}]}})
        parse, calls = runner.PARSERS['claude-code'], []

        def parser(stdout):
            calls.append(1)
            return parse(stdout + '\n' + synthetic if len(calls) == 4 else stdout)
        with patch.dict(runner.PARSERS, {'claude-code': parser}):
            status = self.session()
        self.assertEqual((status['session']['stop'], status['refusal']), ('five-hour-headroom', None))
        self.assertEqual([r.value['stop'] for r in self.store().read('result')].count('five-hour-headroom'), 1)

    def test_a_timed_out_synthetic_rollout_is_a_host_api_error_not_a_repetition(self):
        synthetic = json.dumps({'type': 'assistant', 'message': {'model': '<synthetic>', 'content': []}})
        parse, calls, real = runner.PARSERS['claude-code'], [], runner.run_process

        def parser(stdout):
            calls.append(1)
            return parse(stdout + '\n' + synthetic if len(calls) == 4 else stdout)

        def timed_out(*args, **kwargs):
            done = real(*args, **kwargs)
            done.timed_out = len(calls) == 3  # the fourth rollout (parsed next) timed out
            return done
        with patch.dict(runner.PARSERS, {'claude-code': parser}), patch.object(runner, 'run_process', timed_out):
            status = self.session()
        self.assertEqual(status['session']['stop'], runner.HOST_API_ERROR)

    def test_a_quota_stop_behind_a_timeout_is_a_session_stop(self):
        patcher, calls = self.outcome(refusal='rollout-timeout', quotaHint='quota-five-hour')
        with patcher:
            status = self.session()
        self.assertEqual(status['session']['stop'], 'quota-five-hour')
        self.assertGreater(status['session']['unfilled'], 0)

    def test_a_pilot_task_takes_a_development_drift_block_only(self):
        gate = runner.RunGate('SPEC-090', 'T020', 'specs/090-lightning-evaluation-v2/evidence/protocol-freeze.json')
        record = {'specification': 'SPEC-090', 'task': 'T020', 'runId': 'pilot-fake-1', 'protocolSha256': 'd' * 64}
        with patch.object(runner, 'check_run_gate', return_value=record), \
                patch.object(runner, 'load_drift', return_value=drift(kind='held-out')), \
                patch.object(runner, '_open_host', side_effect=AssertionError('no host may start')):
            self.refused('drift-protocol-invalid', gate=gate, drift=None)

    def test_a_real_arm_must_carry_the_skill_its_digest_names(self):
        gate = runner.RunGate('SPEC-090', 'T020', 'specs/090-lightning-evaluation-v2/evidence/protocol-freeze.json')
        record = {'specification': 'SPEC-090', 'task': 'T020', 'runId': 'pilot-fake-1', 'protocolSha256': 'd' * 64}
        build = Path(self.tmp.name) / 'build'
        (build / 'skills/analyze').mkdir(parents=True)
        (build / 'skills/analyze/SKILL.md').write_text('packaged skill')
        digest = runner.hashlib.sha256(b'packaged skill').hexdigest()

        class Reached(Exception):
            pass

        with patch.object(runner, 'check_run_gate', return_value=record), \
                patch.object(runner, 'load_drift', return_value=self.drift), \
                patch.object(runner, 'parent_gate', side_effect=Reached):  # the first step after the arm checks
            self.refused('skill-hash-mismatch', gate=gate, drift=None, fake_hosts=False,
                         arms={'shipped': runner.LabArm(build, '0' * 64)})
            with self.assertRaises(Reached):  # control: the matching digest passes the check
                self.session(gate=gate, drift=None, fake_hosts=False, arms={'shipped': runner.LabArm(build, digest)})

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


# --- T020 pilot material, OD-21 variant and the SC-037 report ------------------------------------------------
from copy import deepcopy  # noqa: E402

from agent_braid import lightning_levers as levers  # noqa: E402
from agent_braid import lightning_selection as selection  # noqa: E402
from agent_braid import lightning_stats as stats  # noqa: E402
from scripts import spec090_pilot as pilot  # noqa: E402
from scripts import spec091_build_items as items  # noqa: E402
from scripts.build_native_plugin import inventory, package_skill  # noqa: E402

DATA = pilot.load_prompts()
CORPUS = items.load_corpus()
# The analyze skill `arms.json` was derived from (the 2026-11-29 amended bytes). The canonical file may change after
# the pilot freeze (SPEC-079 amendment of 2026-12-24); the frozen arms and these tests do not follow it.
SKILL_BYTES = (ROOT / 'tests/fixtures/spec079/analyze-skill-20261129.txt').read_bytes()


class PromptTests(unittest.TestCase):
    def refused(self, code, edit):
        data = deepcopy(DATA)
        edit(data)
        with self.assertRaises(pilot.PilotError) as caught:
            pilot.check_prompts(data, corpus=CORPUS)
        self.assertEqual(caught.exception.code, code)

    def test_control_the_committed_prompts_pass_every_rule(self):
        summary = pilot.check_prompts(DATA, corpus=CORPUS)
        self.assertEqual((summary['prompts'], summary['classes']), (20, pilot.CLASS_PLAN))
        self.assertEqual(pilot.PROMPTS_N * pilot.REPETITIONS * len(pilot.ARM_IDS), 180)  # OD-14

    def test_every_reference_request_scores_valid_and_a_wrong_expectation_does_not(self):
        pilot.check_references(DATA['cases'])  # control: zero rollouts, the real analyzer on the fixture
        case = deepcopy(DATA['cases'][4])  # overlap-write: its conflicting pair
        case['expect']['pairs'][0]['classification'] = 'independent-candidate'
        with self.assertRaises(pilot.PilotError) as caught:
            pilot.check_references([case])
        self.assertEqual(caught.exception.code, 'pilot-reference-invalid')

    def test_a_prompt_without_the_product_is_refused(self):
        def edit(data):
            data['cases'][0]['prompt'] = data['cases'][0]['prompt'].replace('Using Agent Braid, tell', 'Tell')
        self.refused('pilot-product', edit)

    def test_the_class_plan_and_size_are_enforced(self):
        self.refused('pilot-plan', lambda d: d['cases'].pop())
        self.refused('pilot-plan', lambda d: d['cases'][0].update({'class': 'overlap-write'}))
        self.refused('pilot-shape', lambda d: d.update({'classPlan': {**pilot.CLASS_PLAN, 'git-branch': 3}}))
        self.refused('pilot-shape', lambda d: d.update({'split': 'test'}))

    def test_a_class_label_must_match_its_facts(self):
        def no_overlap(data):
            case = data['cases'][4]  # overlap-write
            case['facts']['units'][1]['effects'][0]['path'] = 'src/db.py'
            case['expect'] = pilot.v2set.expectation(case['facts'])
            case['prompt'] = case['prompt'].replace('Edit B adds a license badge to `README.md`',
                                                    'Edit B adds a pool to `src/db.py`')
        self.refused('pilot-class', no_overlap)

        def stray_use(data):
            case = data['cases'][9]  # dependency-order with no content use
            case['facts']['units'][1]['uses'] = ['src/cli.py']  # its own write: no other unit writes it
            case['expect'] = pilot.v2set.expectation(case['facts'])
        self.refused('pilot-facts', stray_use)

    def test_an_id_already_used_by_an_earlier_set_is_refused(self):
        corpus = items.Corpus([*CORPUS.entries, items.Entry('v4', 'x.json', 'PILOT-01', 'unrelated words only')],
                              dict(CORPUS.cue_windows))
        with self.assertRaises(pilot.PilotError) as caught:
            pilot.check_prompts(DATA, corpus=corpus)
        self.assertEqual(caught.exception.code, 'leak-fingerprint')

    def test_the_expectation_must_follow_from_the_facts(self):
        self.refused('pilot-expectation', lambda d: d['cases'][7]['expect']['units'][1].update({'dependsOn': []}))

    def test_prompt_and_facts_must_name_the_same_paths(self):
        def extra(data):
            data['cases'][0]['prompt'] += ' Also see `README.md`.'
        self.refused('pilot-facts', extra)

        def outside(data):
            unit = data['cases'][0]['facts']['units'][0]
            unit['effects'][0]['path'] = 'src/missing.py'
            data['cases'][0]['expect'] = pilot.v2set.expectation(data['cases'][0]['facts'])
        self.refused('pilot-facts', outside)

        def ordered_git(data):
            data['cases'][19]['facts']['units'][1]['after'] = ['a']
        self.refused('pilot-facts', ordered_git)

    def test_duplicates_within_the_pilot_are_refused(self):
        def copy_prompt(data):
            data['cases'][2]['prompt'] = data['cases'][0]['prompt']
        self.refused('pilot-facts', copy_prompt)  # the copied prompt names other files

        def same_facts(data):
            data['cases'][2]['facts'] = deepcopy(data['cases'][0]['facts'])
            data['cases'][2]['expect'] = deepcopy(data['cases'][0]['expect'])
            data['cases'][2]['prompt'] = data['cases'][2]['prompt'].replace('src/db.py', 'src/cli.py').replace(
                'docs/guide.md', 'docs/faq.md')
        self.refused('pilot-duplicate', same_facts)

    def test_leakage_by_text_fingerprint_window_and_cue_is_refused(self):
        prompt = DATA['cases'][0]['prompt']
        for code, earlier in (('leak-normalized-text', prompt.upper()),
                              ('leak-fingerprint', ' '.join(reversed(prompt.split())))):
            entry = items.Entry('SPEC-069', 'earlier.json', 'DEV-99', earlier)
            corpus = items.Corpus([*CORPUS.entries, entry], dict(CORPUS.cue_windows))
            with self.subTest(code=code), self.assertRaises(pilot.PilotError) as caught:
                pilot.check_prompts(DATA, corpus=corpus)
            self.assertEqual(caught.exception.code, code)
            self.assertIn('DEV-99' if code == 'leak-normalized-text' else 'fingerprint', str(caught.exception))
        v4 = next(e for e in CORPUS.entries if e.family == 'v4')
        window = ' '.join(v4.prompt.split()[:10])
        self.refused('leak-window', lambda d: d['cases'][0].update({'prompt': d['cases'][0]['prompt'] + ' ' + window}))
        skill_words = ' '.join((ROOT / pilot.SKILL).read_text('utf-8').split()[40:50])  # the skill in the corpus
        self.refused('leak-window',
                     lambda d: d['cases'][0].update({'prompt': d['cases'][0]['prompt'] + ' ' + skill_words}))


def make_build(parent: Path, skill: bytes = SKILL_BYTES, **provenance) -> Path:
    """A synthetic shipped build output: the packaged analyze skill, provenance and a matching inventory."""
    plugin = parent / 'plugins/agent-braid'
    path = plugin / pilot.PACKAGED
    path.parent.mkdir(parents=True)
    path.write_text(package_skill(skill.decode()), encoding='utf-8')
    (plugin / 'plugin.json').write_text(json.dumps({'name': 'agent-braid', 'version': '0.0.0-test'}))  # as SPEC-091
    record = {'canonicalName': 'agent-braid-analyze', 'packagedName': 'analyze',
              'packagedSha256': pilot.sha256(path.read_bytes())}
    (plugin / 'provenance.json').write_text(json.dumps({'schema': 'agent-braid-plugin-provenance/v1',
                                                        'version': '0.0.0-test', 'sourceCommit': 'c' * 40, 'sourceDirty': False,
                                                        'skillNaming': {'skills': [record]}, **provenance}))
    (plugin / 'package-inventory.json').write_text(json.dumps({'schema': 'agent-braid-plugin-package/v1',
                                                               'version': '0.0.0-test', 'files': inventory(plugin)}))
    return plugin


COMMIT = 'c' * 40
MODEL = 'claude-sonnet-5-5'


class VariantTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.base = Path(self.tmp.name).resolve()
        self.digests = pilot.arms_record(SKILL_BYTES)['digests']

    def tearDown(self):
        self.tmp.cleanup()

    def build(self, shipped, name='variant', digests=None):
        return pilot.build_variant(shipped, self.base / name, digests or self.digests, plugin_commit=COMMIT,
                                   model=MODEL)

    def refused(self, code, call, *args, **kwargs):
        with self.assertRaises(pilot.PilotError) as caught:
            call(*args, **kwargs)
        self.assertEqual(caught.exception.code, code)

    def arms_root(self) -> Path:
        """A scratch root with what `check_arms` reads: the arms, the pilot freeze, the v4 freeze and the skill."""
        root = self.base / 'root'
        for path in (pilot.ARMS, pilot.PILOT_FREEZE, pilot.v4_mod.FREEZE):
            (root / path).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(ROOT / path, root / path)
        (root / pilot.SKILL).parent.mkdir(parents=True)
        (root / pilot.SKILL).write_bytes(SKILL_BYTES)
        return root

    def test_control_arms_json_matches_the_canonical_skill(self):
        record = pilot.check_arms()
        self.assertEqual([a['id'] for a in record['arms']], ['shipped', 'variant', 'shipped-aa'])
        self.assertEqual(record['digests']['canonicalSha256'], pilot.sha256(SKILL_BYTES))
        self.assertEqual(record, pilot.arms_record(SKILL_BYTES))
        root = self.arms_root()
        self.assertEqual(pilot.check_arms(root), record)
        with patch.object(pilot, 'arms_record', return_value={**record, 'digests': {}}):
            self.refused('arms-stale', pilot.check_arms, root)
        with patch.object(pilot.v4_mod, 'skill_digests', return_value=frozenset()):
            self.refused('skill-changed', pilot.check_arms, root)
            self.refused('skill-changed', pilot.check_arms)

    def test_a_later_skill_edit_keeps_the_frozen_arms_and_nothing_else_does(self):
        """SPEC-079 amendment of 2026-12-24: once the canonical skill moves on, `arms.json` stands only as the
        bytes the pilot freeze recorded, still derived from a digest the v4 freeze accepts. It is never rederived."""
        root = self.arms_root()
        record = pilot.check_arms(root)
        frozen = (root / pilot.ARMS).read_bytes()
        (root / pilot.SKILL).write_bytes(SKILL_BYTES + b'\nA later product edit.\n')
        with patch.object(pilot, 'arms_record', side_effect=AssertionError('not rederived from the edited skill')):
            self.assertEqual(pilot.check_arms(root), record)
        (root / pilot.SKILL).unlink()  # nor is the file needed
        self.assertEqual(pilot.check_arms(root), record)
        self.assertEqual((root / pilot.ARMS).read_bytes(), frozen)
        # arms.json rederived for the edited skill: not the frozen bytes, and not a v4-accepted digest
        (root / pilot.SKILL).write_bytes(SKILL_BYTES + b'\nA later product edit.\n')
        (root / pilot.ARMS).write_text(pilot.dump(pilot.arms_record((root / pilot.SKILL).read_bytes())), 'utf-8')
        self.refused('skill-changed', pilot.check_arms, root)
        # arms.json edited but still naming the accepted digest: not the frozen bytes
        (root / pilot.ARMS).write_text(pilot.dump({**record, 'releasable': {}}), 'utf-8')
        self.refused('arms-stale', pilot.check_arms, root)
        (root / pilot.ARMS).write_bytes(frozen + b'\n')
        self.refused('arms-stale', pilot.check_arms, root)
        (root / pilot.ARMS).write_bytes(frozen)
        self.assertEqual(pilot.check_arms(root), record)
        # the pilot freeze is what lets the arms stand: without it, or with another digest in it, they do not
        freeze_file = root / pilot.PILOT_FREEZE
        value = json.loads(freeze_file.read_text('utf-8'))
        for broken in ({**value, 'pilot': {**value['pilot'], 'arms': {'path': pilot.ARMS, 'sha256': '0' * 64}}},
                       {**value, 'pilot': {**value['pilot'], 'arms': {'path': 'x', 'sha256': pilot.sha256(frozen)}}},
                       {**value, 'pilot': None}, []):
            freeze_file.write_text(json.dumps(broken), 'utf-8')
            self.refused('arms-stale', pilot.check_arms, root)
        freeze_file.unlink()
        self.refused('arms-stale', pilot.check_arms, root)
        (root / pilot.SKILL).write_bytes(SKILL_BYTES)  # with the derivation skill back, today's check applies
        self.assertEqual(pilot.check_arms(root), record)

    def test_the_variant_removes_exactly_the_first_example(self):
        text = SKILL_BYTES.decode()
        variant = pilot.remove_first_example(text)
        self.assertEqual(text.count('```json kind='), variant.count('```json kind=') + 1)
        self.assertNotIn('```json kind=aim', variant)
        self.assertIn('```json kind=git', variant)
        first, last = pilot.arms_record(SKILL_BYTES)['variant']['removedLines']
        lines = text.split('\n')
        self.assertEqual((lines[first - 1][:13], lines[last - 2], lines[last - 1]), ('```json kind=', '```', ''))
        self.assertEqual(variant.split('\n'), lines[:first - 1] + lines[last:])
        self.refused('variant-undefined', pilot.remove_first_example, '---\nname: x\n---\nno example here\n')

    def test_build_variant_marks_a_laboratory_copy_that_verifies_and_leaves_the_shipped_build(self):
        shipped = make_build(self.base / 'shipped')
        before = inventory(shipped)
        canonical = (ROOT / pilot.SKILL).read_bytes()
        record = self.build(shipped)
        variant = self.base / 'variant'
        self.assertEqual(inventory(shipped), before)
        self.assertEqual(levers.release_problems(shipped), [])
        self.assertTrue(levers.release_problems(variant))  # a laboratory build is never releasable
        self.assertEqual(record['skillSha256'], self.digests['variantPackagedSha256'])
        self.assertEqual(record['baseBuildDigest'], record['shippedBuildDigest'])
        after = inventory(variant)
        self.assertEqual({p for p in set(before) | set(after) if before.get(p) != after.get(p)},
                         {pilot.PACKAGED, 'provenance.json'})
        lab = json.loads((variant / 'provenance.json').read_text())['laboratory']
        self.assertEqual((lab['schema'], lab['releasable']), (pilot.VARIANT_SCHEMA, False))
        verified = pilot.verify_variant(variant, self.digests, plugin_commit=COMMIT)
        self.assertEqual(verified, {k: v for k, v in record.items() if k != 'shippedBuildDigest'})
        with self.assertRaises(levers.LeverError):  # never mistaken for a SPEC-091 lever arm
            levers.verify_build(variant, levers.Arm(COMMIT, 'claude-code', MODEL, frozenset({'descriptionOverlay'})))
        self.assertEqual((ROOT / pilot.SKILL).read_bytes(), canonical)  # the canonical file is not edited

    def test_verify_variant_refuses_any_other_change(self):
        variant = self.base / 'variant'
        self.build(make_build(self.base / 'shipped'))
        self.refused('variant-invalid', pilot.verify_variant, variant, self.digests, plugin_commit='d' * 40)
        (variant / 'docs.md').write_text('extra')  # outside the skill and provenance
        package = json.loads((variant / 'package-inventory.json').read_text())
        (variant / 'package-inventory.json').write_text(json.dumps(dict(package, files=inventory(variant))))
        self.refused('variant-invalid', pilot.verify_variant, variant, self.digests, plugin_commit=COMMIT)
        self.refused('variant-invalid', pilot.verify_variant, make_build(self.base / 'plain'), self.digests,
                     plugin_commit=COMMIT)

    def test_verify_variant_refuses_a_changed_provenance_or_malformed_mark(self):
        variant = self.base / 'variant'
        self.build(make_build(self.base / 'shipped'))
        path = variant / 'provenance.json'
        original = json.loads(path.read_text())

        def write(value):
            path.write_text(json.dumps(value))
            package = json.loads((variant / 'package-inventory.json').read_text())
            (variant / 'package-inventory.json').write_text(json.dumps(dict(package, files=inventory(variant))))

        for changed in (dict(original, version='9.9.9'),
                        dict(original, laboratory=dict(original['laboratory'],
                                                       baseEntries=list(original['laboratory']['baseEntries'])))):
            write(changed)
            self.refused('variant-invalid', pilot.verify_variant, variant, self.digests, plugin_commit=COMMIT)
        write(original)
        pilot.verify_variant(variant, self.digests, plugin_commit=COMMIT)  # control

    def test_build_variant_refusals(self):
        shipped = make_build(self.base / 'shipped')
        self.refused('variant-base-invalid', self.build, make_build(self.base / 'marked', laboratory={}), 'o1')
        self.refused('variant-base-invalid', self.build, make_build(self.base / 'dirty', sourceDirty=True), 'o2')
        self.refused('variant-base-invalid', self.build, make_build(self.base / 'other', sourceCommit='d' * 40), 'o3')
        overrides = make_build(self.base / 'overrides')
        (overrides / levers.SURFACE_OVERRIDES_NAME).write_text('{}')
        self.refused('variant-base-invalid', self.build, overrides, 'o4')
        self.refused('variant-base-invalid', self.build, shipped, 'o5', {**self.digests, 'packagedSha256': '0' * 64})
        self.refused('variant-digest-mismatch', self.build, shipped, 'o6',
                     {**self.digests, 'variantPackagedSha256': '0' * 64})
        self.assertFalse((self.base / 'o6').exists())
        (self.base / 'exists').mkdir()
        self.refused('variant-base-invalid', self.build, shipped, 'exists')
        self.refused('variant-in-repository', pilot.build_variant, shipped, ROOT / 'build-variant-test', self.digests,
                     plugin_commit=COMMIT, model=MODEL)
        self.refused('variant-in-repository', pilot.build_variant, shipped, shipped / 'inside', self.digests,
                     plugin_commit=COMMIT, model=MODEL)
        self.assertFalse((ROOT / 'build-variant-test').exists())
        (shipped / pilot.PACKAGED).write_text('tampered')
        self.refused('variant-base-invalid', self.build, shipped, 'o7')


T, F = True, False
VALID = {'shipped': {'P1': [T, T, T], 'P2': [F, F, F], 'P3': [T, T, F], 'P4': [T, F, F]},
         'variant': {'P1': [T, T, T], 'P2': [T, T, F], 'P3': [F, F, F], 'P4': [T, T, F]},
         'shipped-aa': {'P1': [T, T, T], 'P2': [F, F, F], 'P3': [T, T, F], 'P4': [T, T, F]}}
INVOKED = {arm: {p: [T, T, T] for p in VALID[arm]} for arm in VALID}
INVOKED['shipped'] = {**INVOKED['shipped'], 'P2': [F, F, F]}


class EstimateTests(unittest.TestCase):
    def estimate(self, valid=VALID, invoked=INVOKED, durations=(10.0, 20.0), authoring=600.0):
        return pilot.estimate(deepcopy(valid), deepcopy(invoked), list(durations), authoring_seconds=authoring,
                              alpha=0.05, seed=20)

    def test_sc037_values_by_hand(self):
        out = self.estimate()
        self.assertAlmostEqual(out['rho']['value'], 7 / 16)  # MSB 5/9, MSW 1/6
        self.assertAlmostEqual(out['validRateDifferenceVariance']['value'], 35 / 108)  # [0, 2/3, -2/3, 1/3]
        self.assertAlmostEqual(out['validRateDifferenceVariance']['meanDifference'], 1 / 12)  # variant minus shipped
        self.assertAlmostEqual(out['majorityPassDifferenceVariance']['value'], 11 / 12)  # [0, 1, -1, 1]
        q = out['discordance']
        self.assertEqual((q['count'], q['of'], q['value'], q['advantage']), (3, 4, 0.75, 0.25))  # variant minus shipped
        self.assertAlmostEqual(q['upper'], stats.clopper_pearson_upper(3, 4, 0.05))
        self.assertEqual(q['interval'], [stats.clopper_pearson_lower(3, 4, 0.025), stats.clopper_pearson_upper(3, 4, 0.025)])
        self.assertEqual((out['aa']['perRollout']['b'], out['aa']['perRollout']['c']), (0, 1))
        self.assertEqual(out['aa']['majorityPassDiscordance']['count'], 1)
        self.assertEqual((out['invocationRate']['count'], out['invocationRate']['of']), (9, 12))
        self.assertEqual(out['invocationRate']['perArm'], {'shipped': 9, 'variant': 12, 'shipped-aa': 12})
        low, high = out['invocationRate']['clusteredInterval']
        self.assertTrue(low <= 0.75 <= high)
        self.assertEqual(out['costRatio']['value'], 10.0)  # (600 / 4) s per prompt over a 15 s mean rollout
        for name in ('rho', 'validRateDifferenceVariance', 'majorityPassDifferenceVariance'):
            low, high = out[name]['interval']
            self.assertLessEqual(low, high)
            self.assertTrue(low <= out[name]['value'] <= high or name == 'rho')
        self.assertEqual(self.estimate(), out)  # seeded: identical twice

    def test_the_sizing_input_feeds_selection_and_the_rebaseline_check(self):
        sizing = self.estimate()['sizingInput']
        self.assertEqual(sizing['schema'], pilot.SIZING_SCHEMA)
        params = set(inspect.signature(selection.configure).parameters)
        self.assertLessEqual({'discordance', 'discordance_upper', 'rho', 'cost_ratio'}, params)
        stats.elimination_repetitions(cost_ratio=sizing['cost_ratio'], rho=sizing['rho'])
        stats.confirmation_size(discordance=sizing['discordance'], discordance_upper=sizing['discordance_upper'],
                                family_alpha=0.05, max_challengers=3, margin=0.02, target=0.12, power=0.8)
        runner.check_sizing_current(sizing['estimates'], sizing['intervals'])

    def test_a_pilot_that_cannot_size_gives_a_refused_sizing_input(self):
        flat = {arm: {p: [T, T, T] for p in VALID[arm]} for arm in VALID}
        out = self.estimate(valid=flat)
        self.assertIsNone(out['rho']['value'])
        self.assertEqual(out['discordance']['count'], 0)
        self.assertEqual(out['sizingInput']['refused'], 'rho-undefined')
        self.assertNotIn('rho', set(out['sizingInput']) - {'estimates', 'intervals'})
        alternating = {arm: {p: [T, F, T] if i % 2 else [F, T, F] for i, p in enumerate(VALID[arm])} for arm in VALID}
        out = self.estimate(valid=alternating)  # within-prompt spread only: a negative ICC
        self.assertLess(out['rho']['value'], 0)
        self.assertEqual(out['sizingInput']['refused'], 'rho-undefined')
        self.assertIsNone(self.estimate()['sizingInput']['refused'])  # control
        consistent = {arm: {p: [T, T, T] if i % 2 else [F, F, F] for i, p in enumerate(VALID[arm])} for arm in VALID}
        out = self.estimate(valid=consistent)
        self.assertEqual((out['rho']['value'], out['sizingInput']['refused']), (1.0, 'rho-at-boundary'))

    def test_refusals(self):
        missing = deepcopy(VALID)
        missing['variant'].pop('P4')
        short = deepcopy(VALID)
        short['shipped']['P1'] = [T, T]
        for valid in (missing, short, {k: v for k, v in VALID.items() if k != 'shipped-aa'},
                      {k: v for k, v in VALID.items() if k != 'shipped'}):
            with self.assertRaises(pilot.PilotError) as caught:
                self.estimate(valid=valid)
            self.assertEqual(caught.exception.code, 'pilot-report-shape')
        counted = deepcopy(INVOKED)
        counted['variant']['P1'] = [1, 1, 1]
        for kwargs in ({'invoked': counted}, {'invoked': {k: v for k, v in INVOKED.items() if k != 'variant'}}):
            with self.assertRaises(pilot.PilotError) as caught:
                self.estimate(**kwargs)
            self.assertEqual(caught.exception.code, 'pilot-report-shape')
        with self.assertRaises(pilot.PilotError) as caught:
            pilot.estimate(deepcopy(VALID), deepcopy(INVOKED), [10.0], authoring_seconds=60.0, alpha=0.05, seed=1,
                           prompts=['P1', 'P2', 'P3'])
        self.assertEqual(caught.exception.code, 'pilot-report-shape')
        for kwargs in ({'durations': ()}, {'authoring': 0.0}):
            with self.assertRaises(pilot.PilotError) as caught:
                self.estimate(**kwargs)
            self.assertEqual(caught.exception.code, 'pilot-cost-missing')

# --- T020 freeze, rehearsal, gated run and report (REQ-017, REQ-039 / SC-047, REQ-045, SC-037) ------------------
import re  # noqa: E402
import shutil  # noqa: E402
from datetime import datetime  # noqa: E402

from scripts import spec090_pilot_run as pilot_run  # noqa: E402

PINS = {'host_cli_version': '2.1.150 (Claude Code)', 'model': 'claude-sonnet-5-5', 'authoring_seconds': 3600.0}
# The two parts of the draft protocol that the pilot freeze replaces, as they stood before the committed freeze.
DRAFT_STATUS = (
    "**Status: DRAFT, NOT FROZEN.** This section is not approved and authorizes no rollout. It becomes the pilot "
    "protocol\nonly through the pilot freeze (REQ-039): this file, `prompts.json` and the OD-21 arms frozen by sha256 "
    "on a `develop`\ncommit, then a dated owner yes line in `evidence/owner-yes.md` naming this file's frozen hash "
    "(REQ-045). Until then\nevery value below marked *at freeze* is open.")
DRAFT_VALUES = (
    "## Frozen values (*at freeze*)\n\nTo be written by the pilot freeze, not by hand: the plugin commit, the sha256 "
    "of `prompts.json` and `arms.json`, the\ndrift block and its sha256, the simulation records of T004 to T007 with "
    "their sha256, and the measured authoring time.\n")
FROZEN_STATUS = re.compile(r'\*\*Status: FROZEN for the pilot \((\d{4}-\d{2}-\d{2})\)\.\*\*')


def draft_protocol(text: str) -> str:
    """The draft a pilot freeze completes: the committed protocol with its frozen status and values put back."""
    if pilot_run.STATUS_DRAFT in text:
        return text
    frozen = FROZEN_STATUS.search(text)
    if frozen is None:
        raise AssertionError('protocol.md is neither the draft nor a pilot freeze')
    start = frozen.start()
    text = text[:start] + DRAFT_STATUS + text[text.index('\n\n', start):]
    return text[:text.index('## Frozen values\n')] + DRAFT_VALUES


def scratch_checkout(base: Path) -> Path:
    """The files a pilot freeze reads and writes, copied into a scratch checkout (the repository is never written).
    The protocol is the draft, so the scratch freeze runs whether or not the repository's pilot is frozen."""
    root = base / 'checkout'
    for relative in (pilot.PROMPTS, pilot.ARMS, pilot.PROTOCOL, *pilot_run.SIMULATION_RECORDS.values()):
        (root / relative).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / relative, root / relative)
    (root / pilot.PROTOCOL).write_text(draft_protocol((ROOT / pilot.PROTOCOL).read_text('utf-8')), encoding='utf-8')
    t007 = root / pilot.SPEC / 'evidence/sim-t007.json'
    t007.write_text('{"task": "T007"}')
    return root


class FreezeAndRunTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.base = Path(self.tmp.name).resolve()
        self.root = scratch_checkout(self.base)
        self.arms = pilot.check_arms()  # the scratch checkout holds no SPEC-079 freeze; the repository's is checked
        self.patch = patch.object(pilot, 'check_arms', return_value=self.arms)
        self.patch.start()

    def tearDown(self):
        self.patch.stop()
        self.tmp.cleanup()

    def freeze(self, **kwargs):
        values = {'plugin_commit': 'a' * 40, 'skill_at_commit': SKILL_BYTES, 'records': {
            'T007': f'{pilot.SPEC}/evidence/sim-t007.json'}, **PINS, **kwargs}
        return pilot_run.freeze(self.root, **values)

    def code(self, call, *args, **kwargs):
        with self.assertRaises((pilot.PilotError, runner.RunnerError)) as caught:
            call(*args, **kwargs)
        return caught.exception.code

    def yes(self, protocol, run_id='spec090-pilot-1'):
        path = self.root / pilot_run.OWNER_YES
        path.write_text(f'# Owner yes\n\n- {runner.date.today().isoformat()} SPEC-090 T020 run={run_id} '
                        f'protocol={protocol}\n')

    def test_freeze_refusals_come_before_any_write(self):
        before = (self.root / pilot.PROTOCOL).read_bytes()
        default_t007 = self.root / pilot_run.SIMULATION_RECORDS['T007']
        default_t007.unlink()
        self.assertEqual(self.code(self.freeze, records={}), 'simulation-record-missing')
        shutil.copyfile(ROOT / pilot_run.SIMULATION_RECORDS['T007'], default_t007)
        self.assertEqual(self.code(self.freeze, records={'T007': f'{pilot.SPEC}/evidence/missing.json'}),
                         'simulation-record-missing')
        (self.root / 'outside.json').write_text('{}')
        self.assertEqual(self.code(self.freeze, records={'T007': 'outside.json'}), 'simulation-record-missing')
        self.assertEqual(self.code(self.freeze, skill_at_commit=SKILL_BYTES + b'\nchanged\n'), 'arms-stale')
        self.assertEqual(self.code(self.freeze, plugin_commit='abc'), 'pilot-commit')
        self.assertEqual(self.code(self.freeze, authoring_seconds=0.0), 'pilot-pins-missing')
        self.assertEqual((self.root / pilot.PROTOCOL).read_bytes(), before)
        self.assertFalse((self.root / pilot_run.FREEZE).exists())

    def test_freeze_hashes_the_committed_t004_to_t007_records_by_default(self):
        record = self.freeze(records={})
        self.assertEqual({e['task']: e['path'] for e in record['simulationRecords']}, pilot_run.SIMULATION_RECORDS)
        for entry in record['simulationRecords']:
            self.assertEqual(entry['sha256'], pilot_run.sha256_file(ROOT / entry['path']))

    def test_the_committed_pilot_freeze_holds_and_reproduces_byte_for_byte(self):
        record = pilot_run.load_freeze(ROOT)
        self.assertEqual(pilot_run.check_pilot_freeze(ROOT, record), self.arms)
        self.assertEqual(pilot_run.sha256_file(ROOT / record['protocolPath']), record['protocolSha256'])
        for entry in record['simulationRecords']:
            self.assertEqual(pilot_run.sha256_file(ROOT / entry['path']), entry['sha256'])
        # The values the owner approved on 2026-11-30 (model pin, host CLI, measured authoring time).
        self.assertEqual((record['drift']['model'], record['drift']['hostCliVersion'],
                          record['pilot']['authoringSeconds']), ('claude-sonnet-5-5', '2.1.311 (Claude Code)', 586.0))
        text = (ROOT / pilot.PROTOCOL).read_text('utf-8')
        self.assertIn(runner.load_drift(ROOT, pilot_run.GATE).sha256, text)
        frozen = FROZEN_STATUS.search(text)
        self.assertIsNotNone(frozen, 'the committed protocol carries no frozen status')
        stamp = frozen.group(1)
        with patch.object(pilot_run, 'datetime') as clock:
            clock.now.return_value = datetime.fromisoformat(f'{stamp}T12:00:00+00:00')
            self.freeze(records={}, plugin_commit=record['pilot']['pluginCommit'],
                        host_cli_version=record['drift']['hostCliVersion'], model=record['drift']['model'],
                        authoring_seconds=record['pilot']['authoringSeconds'])
        for path in (pilot.PROTOCOL, pilot_run.FREEZE):
            self.assertEqual((self.root / path).read_bytes(), (ROOT / path).read_bytes(), path)

    def test_freeze_writes_a_record_the_gate_and_the_pilot_checks_accept(self):
        record = self.freeze()
        text = (self.root / pilot.PROTOCOL).read_text()
        self.assertNotIn(pilot_run.STATUS_DRAFT, text)
        self.assertIn('FROZEN for the pilot', text)
        self.assertNotIn('is open', text.split('## Purpose')[0])  # the whole draft status paragraph is replaced
        self.assertIn('3600.0 s', text)
        drift = runner.DriftProtocol.parse(record['drift'])
        for value in (record['pilot']['prompts']['sha256'], record['pilot']['arms']['sha256'], 'a' * 40, drift.sha256,
                      *(e['sha256'] for e in record['simulationRecords'])):
            self.assertIn(value, text)
        self.assertEqual([e['task'] for e in record['simulationRecords']], ['T004', 'T005', 'T006', 'T007'])
        self.assertEqual((drift.kind, drift.anchorPrompts, drift.alpha, drift.action), ('development', 10, 0.05, 'hold'))
        self.assertEqual(self.code(runner.check_run_gate, self.root, pilot_run.GATE, 'spec090-pilot-1'),
                         'owner-yes-missing')
        self.yes(record['protocolSha256'])
        gate = runner.check_run_gate(self.root, pilot_run.GATE, 'spec090-pilot-1')
        self.assertEqual(gate['protocolSha256'], record['protocolSha256'])
        self.assertEqual(runner.load_drift(self.root, pilot_run.GATE), drift)
        self.assertEqual(pilot_run.check_pilot_freeze(self.root, pilot_run.load_freeze(self.root)), self.arms)
        self.assertEqual(self.code(self.freeze), 'pilot-already-frozen')
        for change in ({'pluginCommit': 'a'}, {'authoringSeconds': 0}, {'authoringSeconds': '3600'}):
            broken = dict(record, pilot=dict(record['pilot'], **change))
            (self.root / pilot_run.FREEZE).write_text(json.dumps(broken))
            self.assertEqual(self.code(pilot_run.load_freeze, self.root), 'protocol-not-frozen', change)

    def test_sc047_a_changed_prompt_or_arm_file_refuses_the_run_before_any_build(self):
        record = self.freeze()
        self.yes(record['protocolSha256'])
        with patch.object(runner, 'build_pinned_plugin', side_effect=AssertionError('no build may start')), \
                patch.object(runner, 'run_lab_session', side_effect=AssertionError('no session may start')):
            self.assertEqual(self.code(pilot_run.run, self.base / 'home', 'spec090-pilot-1', root=self.root),
                             'pilot-not-on-develop')  # control: the freeze holds; the scratch checkout has no develop
            for path, code in ((pilot.PROMPTS, 'pilot-prompts-changed'), (pilot.ARMS, 'pilot-arms-changed')):
                original = (self.root / path).read_bytes()
                (self.root / path).write_bytes(original.replace(b'PILOT-01', b'PILOT-1X', 1)
                                               if path == pilot.PROMPTS else original + b' ')
                self.assertEqual(self.code(pilot_run.run, self.base / 'home', 'spec090-pilot-1', root=self.root),
                                 code)
                (self.root / path).write_bytes(original)
            self.assertEqual(self.code(pilot_run.run, self.base / 'home', 'other-run', root=self.root),
                             'owner-yes-missing')
            (self.root / pilot.PROMPTS).write_bytes(b'{}')  # the gate is checked before the pilot freeze
            self.assertEqual(self.code(pilot_run.run, self.base / 'home', 'other-run', root=self.root),
                             'owner-yes-missing')
            self.assertEqual(self.code(pilot_run.run, self.base / 'home', 'rehearsal-1', root=self.root),
                             'pilot-run-id')

    def test_the_run_needs_the_frozen_bytes_on_develop(self):
        shown = runner.subprocess.CompletedProcess([], 0, stdout=(self.root / pilot.PROMPTS).read_bytes())
        with patch.object(pilot_run, 'git', return_value=shown):
            pilot_run.check_on_develop(self.root, [pilot.PROMPTS])
            with self.assertRaises(pilot.PilotError) as caught:
                pilot_run.check_on_develop(self.root, [pilot.ARMS])
        self.assertEqual(caught.exception.code, 'pilot-not-on-develop')


class RehearsalTests(unittest.TestCase):
    RECORD = {'protocolSha256': None, 'drift': pilot_run.drift_value(host_cli_version='x', model='y',
                                                                       seed=pilot_run.DEFAULT_SEED),
              'pilot': {'prompts': {}, 'arms': {}, 'pluginCommit': 'a' * 40, 'authoringSeconds': 600.0}}

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.home = Path(self.tmp.name).resolve() / 'home'

    def tearDown(self):
        self.tmp.cleanup()

    def report(self, **kwargs):
        kwargs.setdefault('label', 'pipeline-only')
        return pilot_run.report(self.home, 'rehearsal-1', record=self.RECORD, prompts=2, **kwargs)

    def test_a_rehearsal_runs_the_pilot_design_on_fake_hosts_and_reports_it(self):
        status = pilot_run.rehearse(self.home, 'rehearsal-1', prompts=2, environ=CLEAN_ENV)
        self.assertEqual((status['session']['unfilled'], status['session']['stop'], status['refusal']),
                         (0, None, None))
        self.assertEqual(status['slots'], 2 * pilot.REPETITIONS * 3 + 2 * pilot_run.ANCHORS)
        self.assertEqual(sorted(status['arms']), sorted(pilot.ARM_IDS))
        out = self.report()
        self.assertEqual(out['schema'], pilot.REPORT_SCHEMA)
        self.assertEqual((out['complete'], out['driftVerdict']), (True, None))
        estimates = out['estimates']
        self.assertEqual(estimates['prompts'], 2)
        self.assertEqual(estimates['invocationRate']['perArm'], {arm: 6 for arm in pilot.ARM_IDS})
        self.assertEqual(estimates['costRatio']['rollouts'], 18)  # scored slots only, no anchors
        self.assertEqual(estimates['discordance']['count'], 0)  # the fake answers every arm alike
        self.assertEqual(estimates['sizingInput']['refused'], 'rho-undefined')  # no spread: no size, no default
        self.assertIs(out['executionAuthorization'], False)
        with self.assertRaises(pilot.PilotError) as caught:  # a rehearsal never reads as the real pilot
            self.report(label='host-run')
        self.assertEqual(caught.exception.code, 'pilot-store-mixed')

    def test_an_incomplete_run_reports_but_gives_no_sizing_input_and_a_resume_completes_it(self):
        real, calls = runner._rollout, []

        def stop_on_fifteenth(lab, host, case, **kwargs):  # after the 10 anchors and 4 scored slots
            calls.append(kwargs['rollout_id'])
            outcome = real(lab, host, case, **kwargs)
            return dict(outcome, stop='quota-five-hour') if len(calls) == 15 else outcome

        with patch.object(runner, '_rollout', side_effect=stop_on_fifteenth):
            first = pilot_run.rehearse(self.home, 'rehearsal-1', prompts=2, environ=CLEAN_ENV)
        self.assertEqual(first['session']['stop'], 'quota-five-hour')
        out = self.report()
        self.assertEqual((out['complete'], out['driftVerdict']), (False, 'held'))
        self.assertEqual(out['estimates']['sizingInput']['refused'], 'pilot-held')
        self.assertLess(out['estimates']['costRatio']['rollouts'], 18)  # unfilled slots give no duration
        pilot_run.rehearse(self.home, 'rehearsal-1', prompts=2, environ=CLEAN_ENV)  # the resume
        out = self.report()
        self.assertEqual((out['complete'], out['sessions']['sessions']), (True, 2))
        self.assertEqual(out['estimates']['costRatio']['rollouts'], 18)  # the retried slot counts once

    def test_rehearsal_and_run_ids_never_cross(self):
        with self.assertRaises(pilot.PilotError) as caught:
            pilot_run.rehearse(self.home, 'spec090-pilot-1', prompts=2, environ=CLEAN_ENV)
        self.assertEqual(caught.exception.code, 'pilot-run-id')


if __name__ == '__main__':
    unittest.main()
