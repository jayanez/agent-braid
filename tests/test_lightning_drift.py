# SPDX-License-Identifier: AGPL-3.0-only
"""SPEC-090 T012: drift controls (REQ-013, REQ-021, REQ-037, REQ-040). Fake executors only; no host, no rollout."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from agent_braid import lightning_runner as runner
from agent_braid import lightning_stats as stats
from agent_braid import lightning_store as store
from tests.test_lightning_runner import RunGateFixture, sha

VERSION = '2.1.150 (Claude Code)'
MODEL = 'claude-opus-5-5'
ENV = {'DISABLE_AUTOUPDATER': '1'}


def drift_value(**override):
    value = {'schema': runner.DRIFT_SCHEMA, 'kind': 'held-out', 'host': 'claude-code', 'hostCliVersion': VERSION,
             'autoUpdate': False, 'model': MODEL, 'anchorPrompts': 10, 'anchorRepetitions': 1, 'anchorRuns': 2,
             'alpha': 0.05, 'action': 'hold', 'seed': 20261129, 'allocation': 'uniform'}
    value.update(override)
    return value


def protocol(**override):
    return runner.DriftProtocol.parse(drift_value(**override))


def code_of(test, call, *args, **kwargs):
    with test.assertRaises(runner.RunnerError) as caught:
        call(*args, **kwargs)
    return caught.exception.code


GATE = {'task': 'T017', 'protocolSha256': 'a' * 64}
POOL = [f'DEV-{i:03d}' for i in range(1, 31)]
ARMS = ['incumbent', 'challenger']
SLOTS = [(f'HELD-{i:03d}', rep) for i in range(1, 7) for rep in (1, 2)]


class Executor:
    """A fake rollout executor: records calls, answers from a table, and can stop or report another model."""

    def __init__(self, valid=lambda slot: True, stop_after=None, stop='quota-five-hour', model=MODEL, model_from=None):
        self.calls, self.valid, self.stop_after, self.stop = [], valid, stop_after, stop
        self.model, self.model_from = model, model_from

    def __call__(self, slot):
        if self.stop_after is not None and len(self.calls) >= self.stop_after:
            raise runner.SessionStop(self.stop)
        self.calls.append(slot)
        reported = 'other-model' if self.model_from is not None and len(self.calls) > self.model_from else self.model
        return {'valid': self.valid(slot), 'serverModel': reported}


class ParseTests(unittest.TestCase):
    def test_control_a_full_block_parses_and_hashes_canonically(self):
        drift = protocol()
        self.assertEqual((drift.kind, drift.anchorPrompts, drift.alpha, drift.action), ('held-out', 10, 0.05, 'hold'))
        self.assertEqual(drift.sha256, runner.DriftProtocol.parse(dict(reversed(drift_value().items()))).sha256)
        self.assertNotEqual(drift.sha256, protocol(seed=1).sha256)

    def test_bad_values_are_refused(self):
        for override in ({'kind': 'twin'}, {'action': 'warn'}, {'alpha': 0.5}, {'alpha': 0}, {'alpha': True},
                         {'anchorPrompts': 0}, {'anchorPrompts': 2.0}, {'anchorRuns': 3}, {'anchorRepetitions': 2},
                         {'seed': '7'}, {'seed': True}, {'allocation': ''}, {'host': 'codex'}, {'autoUpdate': 'no'},
                         {'hostCliVersion': ''}, {'model': 7}, {'schema': 'x'}, {'extra': 1}):
            with self.subTest(override=sorted(override)):
                self.assertEqual(code_of(self, runner.DriftProtocol.parse, drift_value(**override)),
                                 'drift-protocol-invalid')
        value = drift_value()
        del value['seed']
        self.assertEqual(code_of(self, runner.DriftProtocol.parse, value), 'drift-protocol-invalid')

    def test_unpinned_values_parse_so_the_pin_check_refuses_them(self):
        drift = protocol(hostCliVersion=None, model=None, autoUpdate=True)
        self.assertEqual((drift.hostCliVersion, drift.model, drift.autoUpdate), (None, None, True))


class LoadTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.fixture = RunGateFixture(Path(self.tmp.name))

    def tearDown(self):
        self.tmp.cleanup()

    def freeze(self, value, carried=True):
        drift_sha = runner.DriftProtocol.parse(value).sha256 if carried else None
        hashes = [r['sha256'] for r in self.fixture.records] + ([drift_sha] if drift_sha else [])
        self.fixture.write_protocol(hashes)
        self.fixture.write_freeze(drift=value)

    def test_control_the_frozen_block_loads(self):
        self.freeze(drift_value())
        self.assertEqual(runner.load_drift(self.fixture.root, self.fixture.gate()).sha256, protocol().sha256)

    def test_a_block_whose_hash_the_protocol_does_not_carry_is_refused(self):
        self.freeze(drift_value(), carried=False)
        self.assertEqual(code_of(self, runner.load_drift, self.fixture.root, self.fixture.gate()), 'protocol-not-frozen')

    def test_an_edited_block_no_longer_matches_the_protocol(self):
        self.freeze(drift_value())
        self.fixture.write_freeze(drift=drift_value(action='invalidate'))
        self.assertEqual(code_of(self, runner.load_drift, self.fixture.root, self.fixture.gate()), 'protocol-not-frozen')

    def test_a_freeze_without_a_block_is_refused(self):
        self.assertEqual(code_of(self, runner.load_drift, self.fixture.root, self.fixture.gate()), 'protocol-not-frozen')


class PinTests(unittest.TestCase):
    """SC-057 and SC-042: the pin check refuses before any rollout."""

    def test_control_matching_pins_pass(self):
        runner.check_pins(protocol(), 'claude-code', VERSION, ENV, MODEL)

    def test_unpinned_or_auto_updating_configurations_are_refused(self):
        cases = ((protocol(hostCliVersion=None), ENV, MODEL, 'host-unpinned'),
                 (protocol(autoUpdate=True), ENV, MODEL, 'host-auto-update-on'),
                 (protocol(), {}, MODEL, 'host-auto-update-on'),
                 (protocol(), {'DISABLE_AUTOUPDATER': '0'}, MODEL, 'host-auto-update-on'),
                 (protocol(model=None), ENV, MODEL, 'model-unpinned'),
                 (protocol(), ENV, None, 'model-unpinned'))
        for drift, env, model, code in cases:
            with self.subTest(code=code):
                self.assertEqual(code_of(self, runner.check_pins, drift, 'claude-code', VERSION, env, model), code)

    def test_a_host_or_model_other_than_the_pinned_one_is_refused(self):
        self.assertEqual(code_of(self, runner.check_pins, protocol(), 'claude-code', '2.1.151 (Claude Code)', ENV,
                                 MODEL), 'host-pin-mismatch')
        self.assertEqual(code_of(self, runner.check_pins, protocol(), 'opencode', VERSION, ENV, MODEL),
                         'host-pin-mismatch')
        self.assertEqual(code_of(self, runner.check_pins, protocol(), 'claude-code', VERSION, ENV, 'claude-haiku-5-5'),
                         'model-pin-mismatch')

    def test_opencode_auto_update_is_off_only_through_its_config_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            env = {'XDG_CONFIG_HOME': tmp}
            drift = protocol(host='opencode')
            self.assertEqual(code_of(self, runner.check_pins, drift, 'opencode', VERSION, env, MODEL),
                             'host-auto-update-on')
            (Path(tmp) / 'opencode').mkdir()
            (Path(tmp) / 'opencode' / 'opencode.json').write_text(json.dumps({'autoupdate': True}))
            self.assertEqual(code_of(self, runner.check_pins, drift, 'opencode', VERSION, env, MODEL),
                             'host-auto-update-on')
            (Path(tmp) / 'opencode' / 'opencode.json').write_text(json.dumps({'autoupdate': False}))
            runner.check_pins(drift, 'opencode', VERSION, env, MODEL)

    def test_a_dated_snapshot_of_the_pinned_model_matches_and_nothing_else_does(self):
        self.assertTrue(runner.model_matches(MODEL, MODEL))
        self.assertTrue(runner.model_matches(MODEL, MODEL + '-20261101'))
        for reported in (None, '', MODEL + '-x', MODEL + '-2026110', 'x' + MODEL, 'claude-opus-5', MODEL + ',other'):
            with self.subTest(reported=reported):
                self.assertFalse(runner.model_matches(MODEL, reported))


class AllocationAndQuotaTests(unittest.TestCase):
    def test_frozen_data_takes_only_the_uniform_schedule(self):  # SC-026
        for kind in ('held-out', 'audit'):
            runner.check_allocation(protocol(kind=kind), 'uniform')
            for allocation in ('thompson', 'successive-halving', 'Uniform'):
                with self.subTest(kind=kind, allocation=allocation):
                    self.assertEqual(code_of(self, runner.check_allocation, protocol(kind=kind), allocation),
                                     'adaptive-allocation-refused')
        runner.check_allocation(protocol(kind='development'), 'thompson')

    def test_a_frozen_protocol_allocation_other_than_uniform_is_refused_too(self):
        self.assertEqual(code_of(self, runner.check_allocation, protocol(allocation='thompson'), 'uniform'),
                         'adaptive-allocation-refused')

    def test_held_out_quota_must_cover_every_slot(self):  # SC-059
        runner.quota_precheck(protocol(), 32, 32)
        self.assertEqual(code_of(self, runner.quota_precheck, protocol(), 32, 31), 'quota-insufficient')
        self.assertEqual(code_of(self, runner.quota_precheck, protocol(), 32, None), 'quota-insufficient')
        self.assertEqual(code_of(self, runner.quota_precheck, protocol(kind='audit'), 32, None), 'quota-insufficient')
        runner.quota_precheck(protocol(kind='development'), 32, None)


class ScheduleTests(unittest.TestCase):
    """SC-018: seeded interleaved blocks with A/A anchors of the OD-20 size."""

    def schedule(self, drift=None, pool=POOL, pool_set='development'):
        return runner.schedule(drift or protocol(), ARMS, SLOTS, pool, pool_set)

    def test_the_order_is_reproducible_from_the_seed(self):
        self.assertEqual(self.schedule(), self.schedule())
        self.assertNotEqual(self.schedule(), self.schedule(protocol(seed=1)))

    def test_anchors_of_the_od20_size_open_and_close_the_session(self):
        order = self.schedule()
        anchors = [s for s in order if s.anchor]
        self.assertEqual(len(anchors), 10 * 2)
        self.assertEqual(len(self.schedule(protocol(anchorPrompts=20))), 20 * 2 + len(SLOTS) * len(ARMS))
        self.assertEqual([s.anchor for s in order[:10]], [1] * 10)
        self.assertEqual([s.anchor for s in order[-10:]], [2] * 10)
        self.assertEqual({s.prompt for s in order[:10]}, {s.prompt for s in order[-10:]})
        self.assertTrue({s.prompt for s in anchors} <= set(POOL))
        self.assertEqual({(s.arm, s.repetition) for s in anchors}, {(ARMS[0], 1)})

    def test_every_block_runs_each_arm_once_and_every_slot_is_covered_once(self):
        order = [s for s in self.schedule() if not s.anchor]
        self.assertEqual(len(order), len(SLOTS) * len(ARMS))
        self.assertEqual({(s.prompt, s.repetition, s.arm) for s in order},
                         {(p, r, a) for p, r in SLOTS for a in ARMS})
        blocks = [order[i:i + len(ARMS)] for i in range(0, len(order), len(ARMS))]
        for block in blocks:
            self.assertEqual(sorted(s.arm for s in block), sorted(ARMS))
            self.assertEqual(len({(s.prompt, s.repetition) for s in block}), 1)
        self.assertNotEqual([(b[0].prompt, b[0].repetition) for b in blocks], SLOTS)  # block order is shuffled
        self.assertEqual(len({tuple(s.arm for s in b) for b in blocks}), 2)  # arm order varies by block

    def test_held_out_anchors_come_from_development_prompts_only(self):
        self.assertEqual(code_of(self, self.schedule, pool_set='held-out'), 'anchor-not-development')
        self.assertEqual(code_of(self, self.schedule, protocol(kind='audit'), pool_set='v2-feedback'),
                         'anchor-not-development')
        self.schedule(protocol(kind='development'), pool_set='v2-feedback')  # a development run's own prompts

    def test_a_pool_smaller_than_the_anchor_size_is_refused(self):
        self.assertEqual(code_of(self, self.schedule, pool=POOL[:9]), 'config-range')


class AATests(unittest.TestCase):
    """OD-19: the two-sided exact paired bound on the A/A difference in valid rate excludes zero at alpha."""

    def pairs(self, b, c, same=0):
        first, second = {}, {}
        for i in range(b + c + same):
            first[f'k{i}'] = i < b or i >= b + c
            second[f'k{i}'] = b <= i
        return first, second

    def test_the_bound_agrees_with_the_exact_mcnemar_test(self):
        for b in range(13):
            for c in range(13):
                with self.subTest(b=b, c=c):
                    found = runner.aa_drift(*self.pairs(b, c, same=3), 0.05)
                    self.assertEqual((found['b'], found['c'], found['pairs']), (b, c, b + c + 3))
                    self.assertEqual(found['excludesZero'], stats.mcnemar_exact(b, c) <= 0.05)
                    self.assertLessEqual(found['lower'], (b - c) / (b + c + 3))
                    self.assertGreaterEqual(found['upper'], (b - c) / (b + c + 3))

    def test_identical_anchors_show_no_drift_and_mismatched_keys_are_refused(self):
        same = {'a': True, 'b': False}
        self.assertFalse(runner.aa_drift(same, dict(same), 0.05)['excludesZero'])
        self.assertEqual(code_of(self, runner.aa_drift, same, {'a': True}, 0.05), 'anchor-mismatch')
        self.assertEqual(code_of(self, runner.aa_drift, {}, {}, 0.05), 'anchor-mismatch')

    def test_the_alpha_comes_from_the_protocol(self):
        first, second = self.pairs(6, 0)
        self.assertTrue(runner.aa_drift(first, second, 0.05)['excludesZero'])
        self.assertFalse(runner.aa_drift(first, second, 0.01)['excludesZero'])


class SessionBase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.home = Path(self.tmp.name).resolve() / 'home'

    def tearDown(self):
        self.tmp.cleanup()

    def store(self, run_id='gate-a-run-1'):
        found = store.RunStore(self.home, run_id)
        if not (found.root / 'run.json').exists():
            found.create(config_digest='c' * 64)
        return found

    def session(self, executor, *, drift=None, run_id='gate-a-run-1', task='T017', version=VERSION, model=MODEL,
                quota=10 ** 6, allocation='uniform', env=ENV):
        drift = drift or protocol()
        order = runner.schedule(drift, ARMS, SLOTS, POOL, 'development')
        return runner.run_session(self.home, self.store(run_id), drift, gate={'task': task, 'protocolSha256': GATE['protocolSha256']},
                                  slots=order, perform=executor, host='claude-code', version=version, env=env,
                                  model=model, quota_remaining=quota, allocation=allocation), order

    def entries(self, run_id='gate-a-run-1'):
        return self.store(run_id).read_sessions()


class SessionTests(SessionBase):
    def test_control_one_session_fills_every_slot_and_records_its_anchors(self):
        executor = Executor()
        result, order = self.session(executor)
        self.assertEqual(executor.calls, order)
        self.assertEqual((result['session'], result['stop'], result['action'], result['verdict']), (1, None, None, None))
        self.assertEqual(result['unfilled'], 0)
        self.assertFalse(result['withinSession']['excludesZero'])
        self.assertIsNone(result['betweenSessions'])
        events = [e['event'] for e in self.entries()]
        self.assertEqual(events, ['spent', 'open'] + ['slot'] * len(order) + ['close'])
        opened = next(e for e in self.entries() if e['event'] == 'open')
        self.assertEqual((opened['hostCliVersion'], opened['model']), (VERSION, MODEL))
        self.assertEqual(runner.drift_verdict(self.entries(), order), None)

    def test_a_pin_mismatch_refuses_before_any_rollout_and_leaves_the_split_unspent(self):  # SC-042
        executor = Executor()
        with self.assertRaises(runner.RunnerError) as caught:
            self.session(executor, version='2.1.151 (Claude Code)')
        self.assertEqual(caught.exception.code, 'host-pin-mismatch')
        self.assertEqual((executor.calls, self.entries()), ([], []))
        self.session(Executor(), run_id='gate-a-run-2')  # the split stays unspent for another run

    def test_short_quota_or_adaptive_allocation_refuses_before_any_rollout(self):  # SC-059, SC-026
        order = runner.schedule(protocol(), ARMS, SLOTS, POOL, 'development')
        for kwargs, code in (({'quota': len(order) - 1}, 'quota-insufficient'), ({'quota': None}, 'quota-insufficient'),
                             ({'allocation': 'thompson'}, 'adaptive-allocation-refused'),
                             ({'env': {}}, 'host-auto-update-on'), ({'model': None}, 'model-unpinned')):
            with self.subTest(code=code, kwargs=sorted(kwargs)):
                executor = Executor()
                with self.assertRaises(runner.RunnerError) as caught:
                    self.session(executor, **kwargs)
                self.assertEqual(caught.exception.code, code)
                self.assertEqual((executor.calls, self.entries()), ([], []))
        self.session(Executor(), quota=len(order))

    def test_within_session_drift_applies_the_od19_action_at_close(self):  # SC-048
        drifting = lambda slot: slot.anchor != 2  # every anchor passes at the start and fails at the end
        result, order = self.session(Executor(drifting))
        self.assertTrue(result['withinSession']['excludesZero'])
        self.assertEqual((result['action'], result['verdict']), ('hold', 'held'))
        self.assertEqual(self.entries()[-1]['action'], 'hold')
        self.assertEqual(runner.drift_verdict(self.entries(), order), 'held')

    def test_the_invalidate_action_invalidates_and_spends_the_split(self):
        drifting = lambda slot: slot.anchor != 2
        result, order = self.session(Executor(drifting), drift=protocol(action='invalidate'))
        self.assertEqual((result['action'], result['verdict']), ('invalidate', 'invalidated'))
        self.assertEqual(runner.drift_verdict(self.entries(), order), 'invalidated')
        self.assertIn({'reason': 'invalidated'}, [{'reason': e['reason']} for e in self.entries() if e['event'] == 'spent'])

    def test_an_unfilled_slot_holds_the_verdict(self):
        result, order = self.session(Executor(stop_after=15))
        self.assertEqual((result['stop'], result['action'], result['verdict']), ('quota-five-hour', None, 'held'))
        self.assertIsNone(result['withinSession'])
        self.assertEqual(runner.drift_verdict(self.entries(), order), 'held')

    def test_a_spent_split_is_not_scored_again(self):  # SC-060
        self.session(Executor())
        self.assertEqual(code_of(self, self.session, Executor(), run_id='gate-a-run-2'), 'split-spent')
        self.session(Executor(), run_id='gate-a-run-3', task='T022')  # another frozen run
        self.session(Executor(), run_id='gate-a-run-4', drift=protocol(kind='development'))

    def test_a_complete_run_takes_no_further_session(self):  # its anchors cannot change a closed verdict
        self.session(Executor())
        executor = Executor()
        self.assertEqual(code_of(self, self.session, executor), 'run-complete')
        self.assertEqual(executor.calls, [])

    def test_ids_carrying_the_key_separator_are_refused(self):
        self.assertEqual(code_of(self, runner.schedule, protocol(), ['a|b'], SLOTS, POOL, 'development'), 'config-enum')
        self.assertEqual(code_of(self, runner.schedule, protocol(), ARMS, [('x|y', 1)], POOL, 'development'),
                         'config-enum')
        self.assertEqual(code_of(self, runner.schedule, protocol(), ARMS, [('x', 0)], POOL, 'development'),
                         'config-enum')

    def test_the_order_does_not_depend_on_the_callers_slot_order(self):
        self.assertEqual(runner.schedule(protocol(), ARMS, SLOTS, POOL, 'development'),
                         runner.schedule(protocol(), ARMS, list(reversed(SLOTS)), POOL, 'development'))


class ResumeTests(SessionBase):
    def test_a_quota_stop_resumes_after_the_anchor_comparison_with_only_missing_slots(self):  # SC-044
        first = Executor(stop_after=15)
        stopped, order = self.session(first)
        executor = Executor()
        resumed, _ = self.session(executor)
        self.assertEqual(resumed['session'], 2)
        self.assertEqual([s.anchor for s in executor.calls[:10]], [1] * 10)  # anchors run before any slot
        self.assertIsNotNone(resumed['betweenSessions'])
        self.assertFalse(resumed['betweenSessions']['excludesZero'])
        done_first = [s for s in first.calls if not s.anchor]
        rerun = [s for s in executor.calls if not s.anchor]
        self.assertEqual(rerun, [s for s in order if not s.anchor and s not in done_first])  # missing, frozen order
        self.assertFalse(set(rerun) & set(done_first))
        self.assertEqual((resumed['unfilled'], resumed['verdict']), (0, None))
        self.assertEqual(runner.drift_verdict(self.entries(), order), None)

    def test_anchor_drift_between_sessions_holds_before_any_missing_slot_runs(self):
        self.session(Executor(stop_after=15))
        executor = Executor(lambda slot: not slot.anchor)  # the new session's anchors all fail
        resumed, order = self.session(executor)
        self.assertTrue(resumed['betweenSessions']['excludesZero'])
        self.assertEqual((resumed['action'], resumed['verdict']), ('hold', 'held'))
        self.assertEqual([s.anchor for s in executor.calls], [1] * 10)
        self.assertEqual(code_of(self, self.session, Executor()), 'rebaseline-required')

    def test_a_held_out_resume_after_a_host_change_is_invalidated_and_spent(self):  # SC-043
        _, order = self.session(Executor(stop_after=15))
        executor = Executor()
        self.assertEqual(code_of(self, self.session, executor, version='2.1.151 (Claude Code)'), 'resume-host-changed')
        self.assertEqual(executor.calls, [])
        reasons = [e['reason'] for e in self.entries() if e['event'] == 'spent']
        self.assertEqual(reasons, ['scored', 'invalidated'])
        self.assertEqual(runner.drift_verdict(self.entries(), order), 'invalidated')
        self.assertEqual(code_of(self, self.session, Executor()), 'split-invalidated')

    def test_a_resume_on_another_schedule_is_refused(self):  # REQ-037 e, f: no new prompt is drawn
        self.session(Executor(stop_after=15))
        other = runner.schedule(protocol(), ARMS, [('NEW-001', 1)], POOL, 'development')
        executor = Executor()
        with self.assertRaises(runner.RunnerError) as caught:
            runner.run_session(self.home, self.store(), protocol(), gate=GATE, slots=other, perform=executor,
                               host='claude-code', version=VERSION, env=ENV, model=MODEL, quota_remaining=10 ** 6)
        self.assertEqual(caught.exception.code, 'schedule-mismatch')
        self.assertEqual(executor.calls, [])
        self.assertEqual(code_of(self, runner.drift_verdict, self.entries(), other), 'schedule-mismatch')

    def test_an_unpinned_resume_is_refused_without_spending_the_split(self):  # SC-057 before REQ-037 g
        self.session(Executor(stop_after=15))
        before = self.entries()
        for kwargs, code in (({'model': None}, 'model-unpinned'), ({'version': None}, 'host-unpinned')):
            with self.subTest(code=code):
                self.assertEqual(code_of(self, self.session, Executor(), **kwargs), code)
        self.assertEqual(self.entries(), before)
        self.session(Executor())

    def test_a_rebaseline_cannot_clear_a_held_out_host_change(self):  # REQ-037 g whatever is called first
        self.session(Executor(stop_after=12, stop='host-changed'))
        order = runner.schedule(protocol(), ARMS, SLOTS, POOL, 'development')
        self.assertEqual(code_of(self, runner.rebaseline, self.store(), protocol(), gate=GATE, slots=order,
                                 perform=Executor(), twin=lambda: 'twin-run-1', host='claude-code', version=VERSION,
                                 env=ENV, model=MODEL), 'resume-host-changed')
        self.assertEqual([e['reason'] for e in self.entries() if e['event'] == 'spent'], ['scored', 'invalidated'])
        self.assertEqual(code_of(self, self.session, Executor()), 'split-invalidated')

    def test_a_rebaseline_does_not_pin_an_unpinned_protocol(self):  # SC-057
        drift = protocol(kind='development', hostCliVersion=None, model=None)
        order = runner.schedule(drift, ARMS, SLOTS, POOL, 'development')
        executor = Executor()
        self.assertEqual(code_of(self, runner.rebaseline, self.store(), drift, gate=GATE, slots=order, perform=executor,
                                 twin=lambda: 'twin-run-1', host='claude-code', version=VERSION, env=ENV, model=MODEL),
                         'host-unpinned')
        self.assertEqual((executor.calls, self.entries()), ([], []))

    def test_a_rebaseline_needs_a_hold_or_a_change(self):
        self.session(Executor(stop_after=15))
        order = runner.schedule(protocol(), ARMS, SLOTS, POOL, 'development')
        self.assertEqual(code_of(self, runner.rebaseline, self.store(), protocol(), gate=GATE, slots=order,
                                 perform=Executor(), twin=lambda: 'twin-run-1', host='claude-code', version=VERSION,
                                 env=ENV, model=MODEL), 'rebaseline-not-needed')

    def test_a_reported_model_change_stops_the_session_and_blocks_a_held_out_resume(self):
        executor = Executor(model_from=14)
        stopped, order = self.session(executor)
        self.assertEqual(stopped['stop'], 'model-changed')
        slots = [e for e in self.entries() if e['event'] == 'slot']
        self.assertEqual(len(slots), 15)  # the rollout that reported the other model is kept
        self.assertEqual(slots[-1]['serverModel'], 'other-model')
        self.assertEqual(code_of(self, self.session, Executor()), 'resume-host-changed')

    def test_a_development_host_change_needs_a_rebaseline_first(self):  # SC-017
        drift = protocol(kind='development')
        self.session(Executor(stop_after=15), drift=drift)
        new = '2.1.151 (Claude Code)'
        self.assertEqual(code_of(self, self.session, Executor(), drift=drift, version=new), 'rebaseline-required')
        twin = []
        record = runner.rebaseline(self.store(), drift, gate=GATE, slots=runner.schedule(drift, ARMS, SLOTS, POOL, 'development'),
                                   perform=Executor(), twin=lambda: twin.append(1) or 'twin-run-1', host='claude-code',
                                   version=new, env=ENV, model=MODEL)
        self.assertEqual((record['hostCliVersion'], record['twinRunId'], twin), (new, 'twin-run-1', [1]))
        self.assertFalse(record['aa']['excludesZero'])
        resumed, order = self.session(Executor(), drift=drift, version=new)
        self.assertEqual((resumed['unfilled'], resumed['verdict']), (0, None))
        self.assertEqual(code_of(self, self.session, Executor(), drift=drift), 'rebaseline-required')  # old host now

    def test_a_drifting_rebaseline_is_refused_and_records_nothing(self):
        drift = protocol(kind='development')
        self.session(Executor(stop_after=15), drift=drift)
        before = self.entries()
        order = runner.schedule(drift, ARMS, SLOTS, POOL, 'development')
        self.assertEqual(code_of(self, runner.rebaseline, self.store(), drift, gate=GATE, slots=order,
                                 perform=Executor(lambda slot: slot.anchor != 2), twin=lambda: 'twin-run-1',
                                 host='claude-code', version='2.1.151 (Claude Code)', env=ENV, model=MODEL), 'aa-drift')
        self.assertEqual(self.entries(), before)

    def test_a_hold_clears_after_a_rebaseline_on_the_pinned_host(self):
        self.session(Executor(stop_after=15))
        self.session(Executor(lambda slot: not slot.anchor))  # between-session drift: hold
        order = runner.schedule(protocol(), ARMS, SLOTS, POOL, 'development')
        self.assertEqual(code_of(self, runner.rebaseline, self.store(), protocol(), gate=GATE, slots=order, perform=Executor(),
                                 twin=lambda: 'twin-run-1', host='claude-code', version='2.1.151 (Claude Code)',
                                 env=ENV, model=MODEL), 'resume-host-changed')
        runner.rebaseline(self.store(), protocol(), gate=GATE, slots=order, perform=Executor(), twin=lambda: 'twin-run-1',
                          host='claude-code', version=VERSION, env=ENV, model=MODEL)
        resumed, _ = self.session(Executor())
        self.assertEqual((resumed['unfilled'], resumed['verdict']), (0, None))
        self.assertEqual(runner.drift_verdict(self.entries(), order), None)


class HostApiErrorTests(SessionBase):
    """Claude Code's `<synthetic>` assistant message is a host API error, not a model change (SPEC-090 T020 pilot).
    The ledger fixture has the exact shape of the stopped real pilot `spec090-pilot-1`: 2 arms x 90 blocks and 10 A/A
    anchors per run (200 slots); session 1 recorded the 10 run-1 anchors and 96 scored slots on the pinned model, then
    one scored slot whose server models were `<synthetic>,<pinned>`, and closed with `model-changed`."""

    ARMS = ['shipped', 'variant']
    BLOCKS = [(f'PILOT-{i:02d}', rep) for i in range(1, 31) for rep in (1, 2, 3)]

    def drift(self, **override):
        return protocol(kind='development', **override)

    def order(self, drift):
        return runner.schedule(drift, self.ARMS, self.BLOCKS, POOL, 'development')

    def resume(self, executor, drift, env=ENV):
        return runner.run_session(self.home, self.store(), drift, gate=GATE, slots=self.order(drift), perform=executor,
                                  host='claude-code', version=VERSION, env=env, model=MODEL, quota_remaining=10 ** 6)

    def stopped_pilot(self, drift, server=f'<synthetic>,{MODEL}'):
        """Write session 1 of the stopped pilot; return the key of its last (synthetic) slot."""
        found, order = self.store(), self.order(drift)
        self.assertEqual(len(order), 200)

        def put(event, **fields):
            found.append_session({'schema': store.SESSION_SCHEMA, 'runId': found.run_id, 'event': event, **fields})
        put('open', session=1, hostCliVersion=VERSION, model=MODEL, scheduleSha256=runner.schedule_sha256(order))
        for slot in order[:106]:
            put('slot', session=1, key=slot.key, valid=True, serverModel=MODEL)
        put('slot', session=1, key=order[106].key, valid=False, serverModel=server)
        put('close', session=1, stop='model-changed', withinSession=None, betweenSessions=None, action=None)
        self.assertEqual([s.anchor for s in order[:10]] + [order[106].anchor], [1] * 10 + [0])
        return order[106].key

    def test_a_host_api_error_stop_leaves_the_slot_unfilled_and_resumes_without_a_rebaseline(self):
        drift = self.drift()
        first = Executor(stop_after=15, stop=runner.HOST_API_ERROR)
        stopped = self.resume(first, drift)
        self.assertEqual((stopped['stop'], stopped['verdict']), (runner.HOST_API_ERROR, 'held'))
        self.assertEqual(len([e for e in self.entries() if e['event'] == 'slot']), 15)  # nothing recorded for it
        resumed = self.resume(Executor(), drift)
        self.assertEqual((resumed['session'], resumed['unfilled'], resumed['verdict']), (2, 0, None))
        self.assertNotIn('void', {e['event'] for e in self.entries()})

    def test_the_stopped_real_pilot_resumes_and_reruns_its_synthetic_slot(self):
        drift = self.drift()
        key = self.stopped_pilot(drift)
        order = self.order(drift)
        self.assertEqual(runner.drift_verdict(self.entries(), order), 'held')
        executor = Executor()
        resumed = self.resume(executor, drift)
        entries = self.entries()
        voids = [e for e in entries if e['event'] == 'void']
        self.assertEqual(voids, [{'schema': store.SESSION_SCHEMA, 'runId': 'gate-a-run-1', 'event': 'void',
                                  'session': 1, 'key': key, 'reason': 'host-api-error'}])
        self.assertLess(entries.index(voids[0]), [e['event'] for e in entries].index('open', 1))  # before session 2
        scored = [s for s in executor.calls if not s.anchor]
        self.assertEqual(scored[0].key, key)  # the voided slot is the first unfilled one in frozen order
        self.assertEqual(len(scored), 180 - 96)
        self.assertEqual([s.anchor for s in executor.calls[:10]], [1] * 10)
        self.assertFalse(resumed['betweenSessions']['excludesZero'])  # compared with session 1's run-1 anchors
        self.assertEqual((resumed['session'], resumed['stop'], resumed['unfilled'], resumed['verdict']),
                         (2, None, 0, None))
        self.assertEqual(runner.filled_slots(entries)[key]['serverModel'], MODEL)
        self.assertIsNone(runner.drift_verdict(entries, order))
        self.assertEqual(code_of(self, self.resume, Executor(), drift), 'run-complete')
        self.assertEqual(len([e for e in self.entries() if e['event'] == 'void']), 1)  # idempotent

    def test_the_void_is_recorded_once_even_when_the_resume_is_refused(self):
        drift = self.drift()
        key = self.stopped_pilot(drift)
        state = runner._history(self.entries(), drift)
        self.assertTrue(state['changed'])  # as recorded: a model change
        self.assertIn(key, state['filled'])
        executor = Executor()
        self.assertEqual(code_of(self, self.resume, executor, drift, env={}), 'host-auto-update-on')
        self.assertEqual(executor.calls, [])
        state = runner._history(self.entries(), drift)
        self.assertEqual((state['changed'], key in state['filled'], state['sessions']), (False, False, 1))
        self.assertEqual(len(runner.filled_slots(self.entries())), 96)
        self.assertEqual(runner.void_host_api_errors(self.store(), self.entries(), drift), self.entries())
        self.assertEqual(len([e for e in self.entries() if e['event'] == 'void']), 1)

    def test_a_rebaseline_is_not_needed_after_a_voided_host_api_error(self):
        drift = self.drift()
        self.stopped_pilot(drift)
        self.assertEqual(code_of(self, runner.rebaseline, self.store(), drift, gate=GATE, slots=self.order(drift),
                                 perform=Executor(), twin=lambda: 'twin-run-1', host='claude-code', version=VERSION,
                                 env=ENV, model=MODEL), 'rebaseline-not-needed')
        self.assertEqual(len([e for e in self.entries() if e['event'] == 'void']), 1)

    def test_a_genuine_model_change_still_stops_and_requires_a_rebaseline(self):
        drift = self.drift()
        stopped = self.resume(Executor(model_from=14), drift)
        self.assertEqual(stopped['stop'], 'model-changed')
        self.assertEqual(code_of(self, self.resume, Executor(), drift), 'rebaseline-required')
        self.assertNotIn('void', {e['event'] for e in self.entries()})

    def test_a_void_never_clears_a_later_genuine_model_change(self):
        drift = self.drift()
        key = self.stopped_pilot(drift)
        second = self.resume(Executor(model_from=20), drift)  # session 2 re-runs the voided slot, then the model moves
        self.assertEqual((second['session'], second['stop']), (2, 'model-changed'))
        self.assertEqual(runner.filled_slots(self.entries())[key]['session'], 2)
        executor = Executor()
        self.assertEqual(code_of(self, self.resume, executor, drift), 'rebaseline-required')
        self.assertEqual((executor.calls, [e['key'] for e in self.entries() if e['event'] == 'void']), ([], [key]))

    def test_a_host_change_beside_a_void_still_requires_a_rebaseline(self):
        drift = self.drift()
        self.stopped_pilot(drift)
        self.resume(Executor(stop_after=15, stop='host-changed'), drift)
        self.assertEqual(code_of(self, self.resume, Executor(), drift), 'rebaseline-required')

    def test_a_synthetic_entry_beside_another_model_is_still_a_model_change(self):
        drift = self.drift()
        self.stopped_pilot(drift, server='<synthetic>,other-model')
        executor = Executor()
        self.assertEqual(code_of(self, self.resume, executor, drift), 'rebaseline-required')
        self.assertEqual(executor.calls, [])
        self.assertNotIn('void', {e['event'] for e in self.entries()})

    def test_a_synthetic_only_slot_is_a_host_api_error(self):
        drift = self.drift()
        key = self.stopped_pilot(drift, server='<synthetic>')
        resumed = self.resume(Executor(), drift)
        self.assertEqual(resumed['unfilled'], 0)
        self.assertEqual([e['key'] for e in self.entries() if e['event'] == 'void'], [key])

    def test_a_frozen_split_is_never_voided(self):  # REQ-037 g stands for held-out and audit runs
        for kind in runner.FROZEN_KINDS:
            with self.subTest(kind=kind):
                self.tearDown()
                self.setUp()
                drift = protocol(kind=kind)
                self.stopped_pilot(drift)
                self.assertEqual(code_of(self, self.resume, Executor(), drift), 'resume-host-changed')
                self.assertNotIn('void', {e['event'] for e in self.entries()})
                self.assertEqual(runner.drift_verdict(self.entries(), self.order(drift)), 'invalidated')

    def test_a_voided_anchor_does_not_complete_a_baseline(self):
        drift = self.drift()
        found, order = self.store(), self.order(drift)
        put = lambda event, **fields: found.append_session(  # noqa: E731
            {'schema': store.SESSION_SCHEMA, 'runId': found.run_id, 'event': event, **fields})
        put('open', session=1, hostCliVersion=VERSION, model=MODEL, scheduleSha256=runner.schedule_sha256(order))
        for slot in order[:9]:
            put('slot', session=1, key=slot.key, valid=True, serverModel=MODEL)
        put('slot', session=1, key=order[9].key, valid=False, serverModel=f'<synthetic>,{MODEL}')
        put('close', session=1, stop='model-changed', withinSession=None, betweenSessions=None, action=None)
        self.assertIsNotNone(runner._history(self.entries(), drift)['baseline'])  # as recorded
        executor = Executor()
        resumed = self.resume(executor, drift)
        self.assertIsNone(resumed['betweenSessions'])  # no complete baseline left to compare with
        self.assertEqual((resumed['unfilled'], resumed['verdict']), (0, None))
        self.assertEqual(len([s for s in executor.calls if s.anchor == 1]), 10)


class SizingTests(unittest.TestCase):
    """SC-058: a pilot estimate outside its recorded interval after a re-baseline refuses the next freeze."""

    def test_estimates_inside_their_intervals_pass(self):
        runner.check_sizing_current({'rho': 0.5, 'discordance': 0.2}, {'rho': [0.41, 0.81], 'discordance': [0.1, 0.3]})

    def test_an_estimate_outside_or_without_its_interval_is_refused(self):
        intervals = {'rho': [0.41, 0.81]}
        for estimates in ({'rho': 0.9}, {'rho': 0.4}, {'rho': 0.5, 'discordance': 0.2}, {'rho': float('nan')}):
            with self.subTest(estimates=sorted(estimates.items())):
                self.assertEqual(code_of(self, runner.check_sizing_current, estimates, intervals),
                                 'sizing-rerun-required')
        runner.check_sizing_current({'rho': 0.41}, intervals)
        runner.check_sizing_current({'rho': 0.81}, intervals)


class StoreTests(SessionBase):
    def test_session_entries_are_validated_exactly(self):
        found = self.store()
        good = {'schema': store.SESSION_SCHEMA, 'runId': 'gate-a-run-1', 'event': 'open', 'session': 1,
                'hostCliVersion': VERSION, 'model': MODEL, 'scheduleSha256': 'd' * 64}
        found.append_session(good)
        for bad in ({**good, 'extra': 1}, {**good, 'session': 0}, {**good, 'session': True}, {**good, 'event': 'x'},
                    {**good, 'model': ''}, {**good, 'schema': 'x'}, {**good, 'scheduleSha256': 'x'}):
            with self.subTest(bad=sorted(bad.items(), key=str)):
                with self.assertRaises(store.StoreError):
                    found.append_session(bad)
        self.assertEqual(found.read_sessions(), [good])
        slot = {'schema': store.SESSION_SCHEMA, 'runId': 'gate-a-run-1', 'event': 'slot', 'session': 1,
                'key': 'incumbent|HELD-001|1|0', 'valid': True, 'serverModel': None}
        found.append_session(slot)
        for key in ('incumbent|HELD-001|1', 'a|b|c|0', 'a|b|0|0', 'a|b|1|3', 'a|b|x|1|0', '|b|1|0'):
            with self.subTest(key=key):
                with self.assertRaises(store.StoreError):
                    found.append_session({**slot, 'key': key})
        void = {'schema': store.SESSION_SCHEMA, 'runId': 'gate-a-run-1', 'event': 'void', 'session': 1,
                'key': 'incumbent|HELD-001|1|0', 'reason': 'host-api-error'}
        found.append_session(void)  # control
        for bad in ({**void, 'reason': 'model-changed'}, {**void, 'key': 'a|b|1'}, {**void, 'session': 0},
                    {k: v for k, v in void.items() if k != 'reason'}, {**void, 'serverModel': None}):
            with self.subTest(bad=sorted(bad.items(), key=str)):
                with self.assertRaises(store.StoreError):
                    found.append_session(bad)
        self.assertEqual(found.read_sessions(), [good, slot, void])


class RunGuardTests(unittest.TestCase):
    def test_a_real_gated_run_goes_through_the_session_driver(self):
        record = {'specification': 'SPEC-090', 'task': 'T017', 'protocolSha256': 'a' * 64}
        with tempfile.TemporaryDirectory() as tmp, patch.object(runner, 'check_run_gate', return_value=record):
            with self.assertRaises(runner.RunnerError) as caught:
                runner.run(Path(tmp), {}, run_id='gate-a-run-1', environ={},
                           gate=runner.RunGate('SPEC-090', 'T017', 'x.json'))
        self.assertEqual(caught.exception.code, 'drift-session-required')


if __name__ == '__main__':
    unittest.main()
