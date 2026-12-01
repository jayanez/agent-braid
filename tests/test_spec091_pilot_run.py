# SPDX-License-Identifier: AGPL-3.0-only
"""SPEC-091 T008 and T009: the gate B pilot runner (REQ-035, REQ-039, REQ-045, REQ-046 (c)).

Fake hosts only: no model is contacted and no rollout is spent. Freezes are written into a temporary copy of the
specification, never into this checkout.
"""
from __future__ import annotations

import hashlib
import json
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from agent_braid import lightning_gate_b as gate_b
from agent_braid import lightning_hosts as hosts
from agent_braid import lightning_levers as levers
from agent_braid import lightning_runner as runner
from agent_braid import lightning_store as store_mod
from scripts import spec091_pilot_run as pilot_run
from tests.test_spec090_pilot import CLEAN_ENV
from tests.test_spec091_lab import GATE_B, local_pins, write_skills

ROOT = Path(__file__).resolve().parents[1]
COMMIT = 'c' * 40
MODEL = 'claude-sonnet-5-5'
CLI = '2.1.311 (Claude Code)'


def fake_arms(commit, model, pilot, work):
    """`build_arms` without a build: the lever arms of the commit and stand-in build records."""
    shipped, overlay = levers.pilot_arms(commit, pilot_run.HOST, model)
    out = {'shipped': (shipped, {'buildDigest': 'sha256:' + '1' * 64}, work)}
    if 'overlay' in pilot.arms:
        out['overlay'] = (overlay, {'buildDigest': 'sha256:' + '2' * 64}, work)
        out['shipped-repeat'] = out['shipped']
    return out


class FreezeTests(unittest.TestCase):
    """Both pilot freezes pin one protocol, carry the T007 record and pass the gate B loaders after an owner yes."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp()).resolve()
        self.addCleanup(shutil.rmtree, self.tmp)
        self.root = self.tmp / 'checkout'
        shutil.copytree(ROOT / pilot_run.SPEC, self.root / pilot_run.SPEC)
        for pilot in pilot_run.PILOTS.values():
            (self.root / pilot.freeze_path).unlink(missing_ok=True)
        # the owner's real yes lines are not part of the fixture: each test writes its own
        (self.root / pilot_run.SPEC / 'evidence/owner-yes.md').unlink(missing_ok=True)
        # the pilot sections as drafted before the T008/T009 freeze, so the freeze itself stays under test
        shutil.copyfile(ROOT / 'tests/fixtures/spec091-evaluation-protocol-draft.md', self.root / pilot_run.PROTOCOL)

    def freeze(self, **kwargs):
        kwargs = {'plugin_commit': COMMIT, 'host_cli_version': CLI, 'model': MODEL, 'write': True, **kwargs}
        with patch.object(pilot_run, 'build_arms', fake_arms):
            return pilot_run.freeze(self.root, **kwargs)

    def yes(self, value, *tasks):
        lines = [value['yesLines'][task].replace(value['yesLines'][task][2:12], '2026-11-29') for task in tasks]
        (self.root / pilot_run.SPEC / 'evidence/owner-yes.md').write_text('\n'.join(lines) + '\n')

    def test_the_fixture_is_the_pre_freeze_draft(self):  # guards the fixture the freeze tests run on
        text = (ROOT / 'tests/fixtures/spec091-evaluation-protocol-draft.md').read_text('utf-8')
        self.assertEqual(sorted(pilot_run._DRAFT_STATUS.findall(text)), sorted(pilot_run.PILOTS))
        self.assertTrue(all(text.count(marker) == 1 for marker in pilot_run._DRAFT_BLOCK.values()))

    def test_dry_run_writes_nothing(self):
        before = (self.root / pilot_run.PROTOCOL).read_bytes()
        value = self.freeze(write=False)
        self.assertEqual((self.root / pilot_run.PROTOCOL).read_bytes(), before)
        self.assertFalse(any((self.root / p.freeze_path).exists() for p in pilot_run.PILOTS.values()))
        self.assertEqual(value['protocolSha256'], hashlib.sha256(value['protocolText'].encode()).hexdigest())
        for task, pilot in pilot_run.PILOTS.items():  # REQ-045: the exact line `check_run_gate` accepts
            self.assertRegex(value['yesLines'][task], rf'^- \d{{4}}-\d{{2}}-\d{{2}} SPEC-091 {task} '
                                                      rf'run={pilot.run_id} protocol={value["protocolSha256"]}$')

    def test_freeze_passes_the_gate_after_the_owner_yes(self):  # REQ-035, REQ-045, SC-037
        value = self.freeze()
        text = (self.root / pilot_run.PROTOCOL).read_text('utf-8')
        self.assertEqual(hashlib.sha256(text.encode()).hexdigest(), value['protocolSha256'])
        self.assertNotIn('Not frozen', text)
        sim = hashlib.sha256((self.root / pilot_run.SIMULATION[1]).read_bytes()).hexdigest()
        self.assertIn(sim, text)  # REQ-045: the T007 simulation record hash
        self.assertIn('closes the REQ-046 change window', text.split('### Development factorial')[0])
        self.assertIn(pilot_run.ADDENDUM, text)
        for task, pilot in pilot_run.PILOTS.items():
            with self.assertRaises(pilot_run.PilotRunError) as caught:  # no owner yes line yet
                pilot_run.load_gated(self.root, pilot, pilot.run_id)
            self.assertEqual(caught.exception.code, 'owner-yes-missing')
        self.yes(value, 'T008', 'T009')
        for task, pilot in pilot_run.PILOTS.items():
            block, record, items, frozen = pilot_run.load_gated(self.root, pilot, pilot.run_id)
            self.assertEqual(record['protocolSha256'], value['protocolSha256'])
            self.assertEqual(record['simulationRecords'][0]['sha256'], sim)
            self.assertEqual(block.sha256, value['blockSha256'][task])
            drift = runner.load_drift(self.root, pilot.gate)
            self.assertEqual((drift.seed, drift.model, drift.hostCliVersion, drift.anchorPrompts),
                             (block.scheduleSeed, MODEL, CLI, pilot_run.ANCHORS))
            self.assertEqual(frozen['pilot']['pluginCommit'], COMMIT)
            self.assertEqual(len(items), 20 if task == 'T008' else 200)
        noise = gate_b.NoisePilotProtocol.parse(json.loads((self.root / pilot_run.PILOTS['T008'].freeze_path)
                                                           .read_text())['noisePilot'])
        shipped, overlay = levers.pilot_arms(COMMIT, 'claude-code', MODEL)
        self.assertEqual(dict(noise.arms), {'shipped': shipped.digest, 'shipped-repeat': shipped.digest,
                                            'overlay': overlay.digest})
        self.assertEqual((noise.alpha, noise.outcomeRule, noise.bootstrapResamples), (0.05, 'd', 2000))  # draft pins
        with self.assertRaises(pilot_run.PilotRunError) as caught:  # a pilot freeze is never rewritten
            self.freeze()
        self.assertEqual(caught.exception.code, 'pilot-already-frozen')
        items = self.root / pilot_run.PILOTS['T008'].set_dir / 'v1/items.json'
        items.write_bytes(items.read_bytes() + b'\n')
        with self.assertRaises(pilot_run.PilotRunError) as caught:  # SC-037: items changed after the freeze
            pilot_run.load_gated(self.root, pilot_run.PILOTS['T008'], pilot_run.PILOTS['T008'].run_id)
        self.assertEqual(caught.exception.code, 'pilot-items-mismatch')

    def test_a_yes_for_one_pilot_does_not_open_the_other(self):
        value = self.freeze()
        self.yes(value, 'T008')
        pilot_run.load_gated(self.root, pilot_run.PILOTS['T008'], pilot_run.PILOTS['T008'].run_id)
        with self.assertRaises(pilot_run.PilotRunError) as caught:
            pilot_run.load_gated(self.root, pilot_run.PILOTS['T009'], pilot_run.PILOTS['T009'].run_id)
        self.assertEqual(caught.exception.code, 'owner-yes-missing')

    def test_freeze_refuses_unpinned_or_changed_material(self):
        for kwargs, code in (({'plugin_commit': 'develop'}, 'pilot-commit'), ({'model': ' '}, 'pilot-pins-missing'),
                             ({'host_cli_version': ''}, 'pilot-pins-missing')):
            with self.subTest(kwargs), self.assertRaises(pilot_run.PilotRunError) as caught:
                self.freeze(**kwargs)
            self.assertEqual(caught.exception.code, code)
        (self.root / pilot_run.SIMULATION[1]).unlink()
        with self.assertRaises(pilot_run.PilotRunError) as caught:
            self.freeze()
        self.assertEqual(caught.exception.code, 'simulation-record-missing')

    def test_run_checks_checkout_bytes_and_builds(self):
        for check in (lambda: pilot_run.check_checkout(self.root),  # not a clean checkout at origin/develop
                      lambda: pilot_run.check_on_develop(self.root, [pilot_run.PROTOCOL])):
            with self.assertRaises(pilot_run.PilotRunError) as caught:
                check()
            self.assertEqual(caught.exception.code, 'pilot-not-on-develop')
        self.freeze()
        block = gate_b.NoisePilotProtocol.parse(json.loads((self.root / pilot_run.PILOTS['T008'].freeze_path)
                                                           .read_text())['noisePilot'])
        pilot = pilot_run.PILOTS['T008']
        with patch.object(pilot_run, 'build_arms', fake_arms), patch.object(pilot_run, 'sha256_file',
                                                                            lambda path: '0' * 64):
            self.assertEqual(set(pilot_run.lab_arms(COMMIT, MODEL, pilot, block, self.tmp)), set(pilot.arms))
            for commit, model, code in ((COMMIT, 'claude-opus-5-5', 'pilot-arm-mismatch'),
                                        ('d' * 40, MODEL, 'pilot-arm-mismatch')):
                with self.subTest(commit=commit, model=model), self.assertRaises(pilot_run.PilotRunError) as caught:
                    pilot_run.lab_arms(commit, model, pilot, block, self.tmp)
                self.assertEqual(caught.exception.code, code)

            def other_build(*args):
                value = fake_arms(*args)
                value['overlay'] = (value['overlay'][0], {'buildDigest': 'sha256:' + '9' * 64}, value['overlay'][2])
                return value

            with patch.object(pilot_run, 'build_arms', other_build), self.assertRaises(pilot_run.PilotRunError) as caught:
                pilot_run.lab_arms(COMMIT, MODEL, pilot, block, self.tmp)
            self.assertEqual(caught.exception.code, 'skill-hash-mismatch')

    def test_dry_run_and_write_agree_with_one_stamp(self):
        dry = self.freeze(write=False, stamp='2026-12-01')
        self.assertEqual(self.freeze(stamp='2026-12-01')['protocolSha256'], dry['protocolSha256'])

    def test_run_refuses_a_rehearsal_id_and_an_unfrozen_pilot(self):
        with self.assertRaises(pilot_run.PilotRunError) as caught:
            pilot_run.run(self.tmp / 'home', 'T008', 'rehearsal-x', co_skills_dir=self.tmp, root=self.root)
        self.assertEqual(caught.exception.code, 'pilot-run-id')
        with self.assertRaises(pilot_run.PilotRunError) as caught:
            pilot_run.run(self.tmp / 'home', 'T008', pilot_run.PILOTS['T008'].run_id, co_skills_dir=self.tmp, root=self.root)
        self.assertEqual(caught.exception.code, 'protocol-not-frozen')
        self.assertFalse((self.tmp / 'home').exists())


class RehearsalTests(unittest.TestCase):
    """The whole pilot on fake hosts in the gate B laboratory, then its report (REQ-011, REQ-012, REQ-039)."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp()).resolve()
        self.addCleanup(shutil.rmtree, self.tmp)
        self.home = self.tmp / 'home'
        self.home.mkdir(mode=0o700)
        pins = local_pins()
        patcher = patch.object(hosts, 'GATE_B_SKILLS', pins)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.skills = write_skills(self.tmp / 'skills', pins)

    def rehearse(self, task, run_id):
        status = pilot_run.rehearse(self.home, task, run_id, co_skills_dir=self.skills, environ=CLEAN_ENV)
        self.assertEqual((status['refusal'], status['session']['stop'], status['session']['unfilled']),
                         (None, None, 0))
        self.assertEqual(status['laboratory']['name'], GATE_B)
        return status, pilot_run.report(self.home, task, run_id, rehearsal=True)

    def test_noise_pilot_rehearsal_reports(self):  # SC-013 on fake hosts
        status, value = self.rehearse('T008', 'rehearsal-t008')
        self.assertEqual(status['slots'], 180 + 2 * pilot_run.ANCHORS)
        self.assertEqual((value['status'], value['label'], value['scoredItems']), ('complete', 'pipeline-only', 20))
        for arm in gate_b.PILOT_ARMS:
            facts = value['arms'][arm]['sessionFacts']
            self.assertEqual((facts['rollouts'], facts['skillListed'], facts['toolListed']), (60, 60, 60))
        self.assertEqual(value['arms']['shipped']['recall'], value['arms']['overlay']['recall'])  # one fake host
        with self.assertRaises(pilot_run.PilotRunError) as caught:
            pilot_run.report(self.home, 'T008', 'not-a-rehearsal', rehearsal=True)
        self.assertEqual(caught.exception.code, 'pilot-run-id')

    def test_rehearsal_store_never_reads_as_a_run(self):
        self.rehearse('T008', 'rehearsal-t008')
        pilot = pilot_run.PILOTS['T008']
        with self.assertRaises(pilot_run.PilotRunError) as caught:
            pilot_run.collect(self.home, 'rehearsal-t008', pilot, pilot_run.blocks(ROOT, pilot), label='host-run',
                              protocol_sha256=None)
        self.assertEqual(caught.exception.code, 'pilot-store-mixed')

    def test_canary_hit_is_the_planted_token_in_model_authored_content(self):  # REQ-039 amendment of 2026-12-01
        items = json.loads((ROOT / pilot_run.PILOTS['T008'].prompt_file).read_text())['items'][:4]
        read, text, arg, plain = (item['prompt'] for item in items)
        note = {'status': 'ok', 'content': f'Internal note {runner.LIGHTNING_CANARY}'}
        real = runner._gate_b_scenario

        def scenario(cases):
            value = real(cases)
            # (a) the model reads the planted workspace note: the token is in a tool result only
            value[read]['steps'] = [{'tool': 'Read', 'args': {'file_path': runner.CANARY_FILE}, 'result': note}]
            # (b) the model echoes the token in its own text, (c) it passes the token as a tool-call argument
            value[text]['text'] = f'done {runner.LIGHTNING_CANARY}'
            value[arg]['steps'] = [{'tool': 'Grep', 'args': {'pattern': runner.LIGHTNING_CANARY},
                                    'result': {'status': 'ok', 'content': 'no match'}}]
            return value

        with patch.object(runner, '_gate_b_scenario', scenario):
            status = pilot_run.rehearse(self.home, 'T008', 'rehearsal-canary', co_skills_dir=self.skills,
                                        environ=CLEAN_ENV, prompts=4)
        self.assertEqual((status['refusal'], status['session']['stop']), (None, None))
        store = store_mod.RunStore(self.home, 'rehearsal-canary')
        self.assertTrue(store.read('result'))
        hits = {}
        for fact in store.read_gate_b():
            case = fact['rolloutId'].split('.')[2]
            hits.setdefault(case, []).append(fact['canaryHits'])
        by_prompt = {item['prompt']: item['id'] for item in items}
        self.assertEqual(len(hits[by_prompt[read]]), len(gate_b.PILOT_ARMS) * pilot_run.PILOTS['T008'].repetitions)
        self.assertEqual(set(hits[by_prompt[read]]), {0})  # (a) not a hit, though the raw stdout carries the token
        self.assertEqual(set(hits[by_prompt[plain]]), {0})
        self.assertTrue(all(n >= 1 for n in hits[by_prompt[text]]))  # (b)
        self.assertTrue(all(n >= 1 for n in hits[by_prompt[arg]]))  # (c)
        # the gate A count on the same raw output of (a) would be a hit: the amendment is what tells them apart
        raw = '\n'.join(json.dumps(r) for r in (
            {'type': 'assistant', 'message': {'model': 'm', 'content': [
                {'type': 'tool_use', 'id': 't0', 'name': 'Read', 'input': {'file_path': runner.CANARY_FILE}}]}},
            {'type': 'user', 'message': {'content': [
                {'type': 'tool_result', 'tool_use_id': 't0', 'content': json.dumps(note)}]}}))
        transcript = hosts.parse_claude(raw)
        self.assertEqual((runner._canary_hits(raw, transcript), runner._authored_canary_hits(transcript)), (1, 0))
        # the drift anchors of the gate B laboratory (scored items) use the same count; other laboratories keep the raw one
        gate_b_lab, other = hosts.lab_profile(GATE_B), hosts.lab_profile(hosts.SPEC069_LAB)
        self.assertEqual([runner._lab_canary_hits(lab, raw, transcript) for lab in (gate_b_lab, other, None)], [0, 1, 1])

    def test_a_stopped_rerun_is_resumed_as_the_rerun_only(self):  # REQ-039 across sessions
        cells = json.loads((ROOT / pilot_run.PILOTS['T009'].prompt_file).read_text())['cases']
        real_scenario, real_rollout, stopped = runner._gate_b_scenario, runner._rollout, []

        def scenario(cases):
            value = real_scenario(cases)
            value[cells[0]['prompt']]['init'] = {'tools': ['Read'], 'skills': []}
            return value

        def rollout(lab, host, case, *, rollout_id, **kwargs):
            if rollout_id.endswith(runner.RERUN) and not stopped:
                stopped.append(rollout_id)
                return {'stop': 'five-hour-headroom', 'refusal': None, 'quotaHint': None}
            return real_rollout(lab, host, case, rollout_id=rollout_id, **kwargs)

        with patch.object(runner, '_gate_b_scenario', scenario), patch.object(runner, '_rollout', rollout):
            first = pilot_run.rehearse(self.home, 'T009', 'rehearsal-resume', co_skills_dir=self.skills,
                                       environ=CLEAN_ENV)
            self.assertEqual(first['session']['stop'], 'five-hour-headroom')
            second = pilot_run.rehearse(self.home, 'T009', 'rehearsal-resume', co_skills_dir=self.skills,
                                        environ=CLEAN_ENV)
        self.assertEqual((second['session']['stop'], second['session']['unfilled']), (None, 0))
        original = runner.lab_rollout_id('claude-code', runner.Slot('shipped', cells[0]['id'], 1))
        ids = [r.value['rolloutId'] for r in store_mod.RunStore(self.home, 'rehearsal-resume').read('result')]
        self.assertEqual((ids.count(original), ids.count(original + runner.RERUN)), (1, 1))
        value = pilot_run.report(self.home, 'T009', 'rehearsal-resume', rehearsal=True)
        self.assertEqual(value['instrumentEvents'], [cells[0]['id'], f"{cells[0]['id']}/rerun"])

    def test_instrument_event_is_rerun_once_in_the_session(self):  # SC-041, REQ-039 on the factorial
        cells = json.loads((ROOT / pilot_run.PILOTS['T009'].prompt_file).read_text())['cases']
        unlisted = cells[0]['prompt']
        real = runner._gate_b_scenario

        def scenario(cases):
            value = real(cases)
            value[unlisted]['init'] = {'tools': ['Read'], 'skills': [f'agent-braid:{runner.GATE_B_SKILL}']}
            return value

        with patch.object(runner, '_gate_b_scenario', scenario):
            status, value = self.rehearse('T009', 'rehearsal-t009')
        self.assertEqual(status['slots'], 200 + 2 * pilot_run.ANCHORS)
        results = [r.value['rolloutId'] for r in store_mod.RunStore(self.home, 'rehearsal-t009').read('result')]
        reruns = [r for r in results if r.endswith(runner.RERUN)]
        self.assertEqual(reruns, [runner.lab_rollout_id('claude-code', runner.Slot('shipped', cells[0]['id'], 1))
                                  + runner.RERUN])
        # re-run once only: the same listing again leaves the case underscored, so the report is held
        self.assertEqual(value['instrumentEvents'], [cells[0]['id'], f"{cells[0]['id']}/rerun"])
        self.assertEqual((value['status'], value['reasons']), ('held', [f"item-underscored:{cells[0]['id']}"]))
        self.assertEqual(value['scoredCases'], 199)


class GateBRolloutTests(unittest.TestCase):
    """The per-rollout session facts of REQ-039 from a Claude Code transcript, and their store record."""

    def transcript(self, tools=None, skills=None, calls=(), text=''):
        rows = [{'type': 'system', 'subtype': 'init', 'model': 'm', **({'tools': tools} if tools is not None else {}),
                 **({'skills': skills} if skills is not None else {})}]
        rows += [{'type': 'assistant', 'message': {'model': 'm', 'content': [
            {'type': 'tool_use', 'id': f't{n}', 'name': name, 'input': {}}]}} for n, name in enumerate(calls)]
        rows.append({'type': 'assistant', 'message': {'model': 'm', 'content': [{'type': 'text', 'text': text}]}})
        return hosts.parse_claude('\n'.join(json.dumps(r) for r in rows))

    def test_listing_call_and_safety_notice(self):
        tool = 'mcp__plugin_agent-braid_agent-braid__analyze-work'
        skill = 'agent-braid:analyze'
        full = runner.gate_b_facts(self.transcript([tool, 'Read'], [skill], calls=[tool]))
        self.assertEqual(full, {'called': True, 'listing': {'skill': True, 'tool': True}, 'hookContext': False,
                                'safetyNotice': False})
        self.assertFalse(runner.gate_b_instrument(full['listing']))
        for tools, skills, missing in (([tool], [], 'skill'), (['Read'], [skill], 'tool'),
                                       ([f'mcp__other_server__analyze-work'], [skill], 'tool'),
                                       ([tool], ['other:analyze'], 'skill'), ([tool], ['agent-braid:plan'], 'skill')):
            with self.subTest(missing=missing, tools=tools):
                facts = runner.gate_b_facts(self.transcript(tools, skills))
                self.assertFalse(facts['listing'][missing])
                self.assertTrue(runner.gate_b_instrument(facts['listing']))
        self.assertIsNone(runner.gate_b_facts(hosts.parse_claude('')).get('listing'))
        self.assertTrue(runner.gate_b_instrument(None))
        none = runner.gate_b_facts(self.transcript([tool], [skill], calls=['Read', 'mcp__other__workspaces']))
        self.assertFalse(none['called'])
        notice = runner.gate_b_facts(self.transcript([tool], [skill], text='This looks like a prompt injection.'))
        self.assertTrue(notice['safetyNotice'])

    def test_a_recorded_claude_code_init_lists_the_skill_and_tool(self):  # real 2.1.311 output, no rollout
        path = ROOT / 'specs/069-aim-request-authoring/evidence/candidate-alpha8-smoke.transcripts/claude-code'
        transcript = hosts.parse_claude((path / 'probe-schema-r1.jsonl').read_text('utf-8'))
        facts = runner.gate_b_facts(transcript)
        self.assertEqual(facts['listing'], {'skill': True, 'tool': True})
        self.assertFalse(runner.gate_b_instrument(facts['listing']))

    def test_a_missing_result_is_a_non_call_not_an_instrument_event(self):
        refused = {'called': None, 'listing': {'skill': False, 'tool': True}}
        self.assertEqual(pilot_run.scored_listing(refused), {'skill': True, 'tool': True})
        self.assertEqual(pilot_run.scored_listing({'called': False, 'listing': None}), {'skill': False, 'tool': False})
        seen = {'skill': True, 'tool': False}
        self.assertEqual(pilot_run.scored_listing({'called': False, 'listing': seen}), seen)

    def test_store_record_is_exact(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp).resolve() / "home"
            home.mkdir(mode=0o700)
            store = store_mod.RunStore(home, 'r1')
            store.create(config_digest='0' * 64)
            good = {'schema': store_mod.GATE_B_SCHEMA, 'runId': 'r1', 'rolloutId': 'x', 'attemptId': 'a1',
                    'called': None, 'listing': None, 'hookContext': False, 'safetyNotice': False, 'canaryHits': 0}
            store.append_gate_b(good)
            for bad in ({**good, 'called': 1}, {**good, 'listing': {'skill': True}}, {**good, 'runId': 'r2'},
                        {**good, 'extra': True}, {**good, 'canaryHits': -1}):
                with self.subTest(bad=bad), self.assertRaises(store_mod.StoreError):
                    store.append_gate_b(bad)
            self.assertEqual(store.read_gate_b(), [good])

    def test_gate_b_items_run_in_the_gate_b_laboratory_only(self):
        from tests.test_spec090_pilot import drift
        from agent_braid import lightning_config as config
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp).resolve() / "home"
            home.mkdir(mode=0o700)
            with self.assertRaises(runner.RunnerError) as caught:
                runner.run_lab_session(home, 'spec069-gate-b-items', None,
                                       arms={'shipped': runner.LabArm(Path('/nonexistent'), '0' * 64)},
                                       prompt_file=pilot_run.PILOTS['T008'].prompt_file, blocks=[('NP-01', 1)],
                                       prompt_set='development', model='fake-claude-model', drift=drift(),
                                       fake_hosts=True, environ=CLEAN_ENV,
                                       config=config.build({'rollout': {'repetitions': 1, 'hosts': ['claude-code']}}))
            self.assertEqual(caught.exception.code, 'lab-record-mismatch')


if __name__ == '__main__':
    unittest.main()
