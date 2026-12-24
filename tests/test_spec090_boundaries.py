# SPDX-License-Identifier: AGPL-3.0-only
"""SPEC-090 boundaries of the gate A noise pilot (REQ-039, REQ-043, OD-21): development prompts stay out of every
held-out, reserve, twin and audit set, the canonical skill is never edited, the pilot is a gated development run.

Structural checks only; no rollout."""
import json
from pathlib import Path
import unittest

from agent_braid import lightning_heldout_v4 as v4_mod
from agent_braid import lightning_runner as runner
from scripts import spec079_freeze as freeze
from scripts import spec090_pilot as pilot
from scripts import spec091_build_items as items

ROOT = Path(__file__).resolve().parents[1]
PILOT_DIR = ROOT / pilot.PILOT


def prompt_files() -> list[Path]:
    """Every committed prompt set of the repository other than the pilot's own."""
    return sorted(p for p in (ROOT / 'specs').glob('*/prompts/**/*.json')
                  if not p.is_relative_to(PILOT_DIR) and not p.name.startswith(
                      ('FREEZE', 'fingerprints')))


class PilotBoundaryTests(unittest.TestCase):
    def test_req039_no_other_prompt_set_holds_a_pilot_id_or_text(self):
        cases = pilot.load_prompts()['cases']
        ids = {c['id'] for c in cases}
        texts = {items.normalized_text(c['prompt']) for c in cases}
        prints = {items.content_fingerprint(c['prompt']) for c in cases}
        checked = 0
        for path in prompt_files():
            data = json.loads(path.read_text('utf-8'))
            for case in data.get('cases', []) if isinstance(data, dict) else []:
                if not isinstance(case, dict) or not isinstance(case.get('prompt'), str):
                    continue
                checked += 1
                self.assertNotIn(case.get('id'), ids, path)
                self.assertNotIn(items.normalized_text(case['prompt']), texts, path)
                self.assertNotIn(items.content_fingerprint(case['prompt']), prints, path)
        self.assertGreater(checked, 300)  # SPEC-069, v2, v3 and v4 at least

    def test_req039_the_pilot_prompt_set_is_never_a_held_out_or_test_split(self):
        for table in (runner.PROMPT_FILES, runner.HELDOUT, runner.TEST_SETS, runner.PINNED):
            self.assertNotIn(pilot.PROMPT_SET, table)
        self.assertEqual(pilot.load_prompts()['split'], 'development')
        from agent_braid import lightning_gate_a as gate_a
        from agent_braid import lightning_schema as schema
        self.assertIn(pilot.PROMPT_SET, schema.PROMPT_SETS)  # its results are recorded under its own name
        self.assertNotIn(pilot.PROMPT_SET, gate_a.PRIOR_PROMPT_SETS)
        self.assertTrue(all(c['id'].startswith('PILOT-') for c in pilot.load_prompts()['cases']))

    def test_req043_every_pilot_prompt_names_the_product(self):
        self.assertTrue(all(items.names_product(c['prompt']) for c in pilot.load_prompts()['cases']))

    def test_od21_the_canonical_skill_is_not_edited(self):
        """OD-21: the variant is a laboratory build derived from the frozen canonical skill; the pilot edits no
        canonical file. Since the SPEC-079 amendment of 2026-12-24 a later product edit of the skill is outside
        this rule, so the test binds the arms to the frozen digests and not to the working tree."""
        digest = json.loads((PILOT_DIR / 'arms.json').read_text())['digests']['canonicalSha256']
        self.assertIn(digest, v4_mod.skill_digests(ROOT))  # the v4 freeze or its dated amendment
        freeze.check_freeze(ROOT)
        self.assertEqual(pilot.check_arms(ROOT)['digests']['canonicalSha256'], digest)
        frozen = json.loads((PILOT_DIR / 'FREEZE.json').read_text())['pilot']['arms']
        self.assertEqual(frozen, {'path': pilot.ARMS, 'sha256': pilot.sha256((ROOT / pilot.ARMS).read_bytes())})

    def test_req017_the_pilot_is_a_gated_development_run_of_spec090_t020(self):
        spec = runner.GATED['SPEC-090']
        self.assertIn('T020', spec.pilots)  # T004 to T007 and its own pilot freeze, not T019
        self.assertEqual(spec.simulation, ('T004', 'T005', 'T006', 'T007'))

    def test_req039_the_protocol_stays_a_draft_until_the_pilot_freeze(self):
        text = (ROOT / pilot.PROTOCOL).read_text('utf-8')
        if not (PILOT_DIR / 'FREEZE.json').exists():
            self.assertIn('DRAFT, NOT FROZEN', text)
        owner_yes = ROOT / pilot.SPEC / 'evidence/owner-yes.md'
        lines = owner_yes.read_text().splitlines() if owner_yes.exists() else []
        if not (PILOT_DIR / 'FREEZE.json').exists():
            self.assertFalse([line for line in lines if ' SPEC-090 T020 ' in line])  # no yes before the freeze


# --- T021 audit set (REQ-012, REQ-027, REQ-036, REQ-043) -------------------------------------------------------
from copy import deepcopy  # noqa: E402
import shutil  # noqa: E402
import tempfile  # noqa: E402
from unittest.mock import patch  # noqa: E402

from agent_braid import lightning_selection as selection  # noqa: E402
from scripts import spec090_build_audit as audit_build  # noqa: E402
from scripts import spec090_freeze as spec_freeze  # noqa: E402

AUDIT = json.loads((ROOT / audit_build.AUDIT).read_text('utf-8'))
CORPUS = spec_freeze.load_corpus()


class AuditSetTests(unittest.TestCase):
    def refused(self, code, edit, corpus=None):
        data = deepcopy(AUDIT)
        edit(data)
        with self.assertRaises(pilot.PilotError) as caught:
            spec_freeze.check_audit(data, corpus=corpus or CORPUS, references=False)
        self.assertEqual(caught.exception.code, code)
        return str(caught.exception)

    def test_control_the_committed_audit_set_is_a_fresh_build_and_passes_every_rule(self):
        self.assertEqual((ROOT / audit_build.AUDIT).read_text('utf-8'), audit_build.render(audit_build.build()))
        summary = spec_freeze.check_audit(AUDIT, corpus=CORPUS)  # with the real analyzer on every reference
        self.assertEqual((summary['items'], summary['classes']), (128, audit_build.CLASS_PLAN))  # OD-5
        self.assertEqual(sum(audit_build.CLASS_PLAN.values()), 128)

    def test_the_corpus_holds_every_earlier_set_the_pilot_and_every_spec090_slice(self):
        families = {e.family for e in CORPUS.entries}
        self.assertLessEqual({'SPEC-069', 'v2', 'v3', 'v4', 'SPEC-090'}, families)
        self.assertIn(pilot.PROMPTS, spec_freeze.slice_files())
        self.assertNotIn(audit_build.AUDIT, spec_freeze.slice_files())
        pilot_ids = {c['id'] for c in pilot.load_prompts()['cases']}
        gate_a_ids = {c['id'] for path in spec_freeze.GATE_A_FILES
                      for c in json.loads((spec_freeze.ROOT / path).read_text('utf-8'))['cases']}
        stop_check_ids = {c['id'] for c in json.loads((spec_freeze.ROOT / 'specs/090-lightning-evaluation-v2/prompts/'
                                                                         'stop-check-2/prompts.json').read_text('utf-8'))['cases']}
        self.assertEqual(pilot_ids | gate_a_ids | stop_check_ids,
                         {e.case_id for e in CORPUS.entries if e.family == 'SPEC-090'})

    def test_size_plan_and_shape_are_enforced(self):
        self.refused('audit-size', lambda d: d['cases'].pop())
        self.refused('audit-size', lambda d: d['cases'][0].update({'class': 'overlap-write'}))
        self.refused('audit-shape', lambda d: d['generator'].update({'classPlan': {}}))
        self.refused('audit-shape', lambda d: d.update({'split': 'test'}))
        self.refused('audit-shape', lambda d: d['cases'][3].update({'id': 'AUD-999'}))

    def test_req043_an_item_without_the_product_is_refused(self):
        def edit(data):
            case = data['cases'][0]
            case['prompt'] = case['prompt'].replace('Agent Braid', 'our tool')
        self.refused('audit-product', edit)

    def test_facts_expectation_and_class_must_agree(self):
        self.refused('audit-expectation', lambda d: d['cases'][0]['expect']['pairs'][0].update(
            {'classification': 'conflicting'}))
        self.refused('audit-facts', lambda d: d['cases'][0].update({'prompt': d['cases'][0]['prompt'] + ' See `LICENSE`.'}))
        overlap = next(i for i, c in enumerate(AUDIT['cases']) if c['class'] == 'overlap-write')
        disjoint = next(i for i, c in enumerate(AUDIT['cases']) if c['class'] == 'disjoint-parallel')

        def swap(data):  # the counts stay on the plan; each label now disagrees with its facts
            data['cases'][overlap]['class'], data['cases'][disjoint]['class'] = 'disjoint-parallel', 'overlap-write'
        self.refused('audit-class', swap)

    def test_the_wording_must_be_the_template_for_the_facts(self):
        ordered = next(i for i, c in enumerate(AUDIT['cases']) if c['facts']['units'][1]['after'])

        def drop_order(data):  # the facts still say "after": the text no longer shows it
            case = data['cases'][ordered]
            for phrase in audit_build.AFTER:
                case['prompt'] = case['prompt'].replace(phrase.format(a='first'), '')
        self.refused('audit-wording', drop_order)
        self.refused('audit-wording', lambda d: d['cases'][0].update({'style': 5}))

    def test_a_fact_pattern_of_an_earlier_set_is_refused(self):
        taken = audit_build.used_patterns() | {audit_build.v4set._pattern(AUDIT['cases'][3]['facts'])}
        with patch.object(audit_build, 'used_patterns', return_value=taken):
            self.assertIn('AUD-004', self.refused('audit-pattern', lambda d: None))

    def test_duplicates_within_the_set_are_refused(self):
        def copy_item(data):
            data['cases'][1] = {**deepcopy(data['cases'][0]), 'id': data['cases'][1]['id'],
                                'class': data['cases'][1]['class']}
        self.refused('audit-duplicate', copy_item)

    def test_leakage_against_the_pilot_earlier_sets_new_slices_and_protected_texts_is_refused(self):
        pilot_prompt = pilot.load_prompts()['cases'][0]['prompt']
        message = self.refused('leak-window', lambda d: d['cases'][0].update(
            {'prompt': d['cases'][0]['prompt'] + ' ' + pilot_prompt.split('.')[0] + '.'}))
        self.assertIn('SPEC-090 PILOT-01', message)
        v4 = next(e for e in CORPUS.entries if e.family == 'v4')
        self.refused('leak-window', lambda d: d['cases'][0].update(
            {'prompt': d['cases'][0]['prompt'] + ' ' + ' '.join(v4.prompt.split()[:10])}))
        skill = (ROOT / pilot.SKILL).read_text().split()
        self.refused('leak-window', lambda d: d['cases'][0].update(
            {'prompt': d['cases'][0]['prompt'] + ' ' + ' '.join(skill[40:50])}))
        target = AUDIT['cases'][0]['prompt']  # the first item checked
        for code, earlier, case_id in (('leak-normalized-text', target.upper(), 'X-1'),
                                       ('leak-fingerprint', ' '.join(reversed(target.split())), 'X-2'),
                                       ('leak-identifier', 'unrelated words only here', 'AUD-001')):
            corpus = items.Corpus([*CORPUS.entries, items.Entry('SPEC-090', 'slice.json', case_id, earlier)],
                                  dict(CORPUS.cue_windows))
            with self.subTest(code=code, case_id=case_id):
                self.refused(code, lambda d: None, corpus=corpus)

    def test_a_new_spec090_slice_joins_the_corpus_automatically(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for path in (pilot.PROMPTS, audit_build.AUDIT):
                (root / path).parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(ROOT / path, root / path)
            slice_path = root / pilot.SPEC / 'prompts/split.json'
            slice_path.write_text(json.dumps({'cases': [{'id': 'GA-001', 'prompt': AUDIT['cases'][0]['prompt']}]}))
            (root / spec_freeze.FREEZE).write_text('{}')  # a freeze record is not a prompt set
            self.assertEqual(spec_freeze.slice_files(root), [f'{pilot.SPEC}/prompts/pilot/prompts.json',
                                                             f'{pilot.SPEC}/prompts/split.json'])
            extra = [items.Entry('SPEC-090', p, c['id'], c['prompt']) for p in spec_freeze.slice_files(root)
                     for c in json.loads((root / p).read_text())['cases']]
            corpus = items.Corpus([*CORPUS.entries, *extra], dict(CORPUS.cue_windows))
            self.assertIn('GA-001', self.refused('leak-normalized-text', lambda d: None, corpus=corpus))

    def test_an_unknown_or_malformed_spec090_prompt_file_is_refused(self):
        base = items.load_corpus()  # the earlier sets live in the repository, not the scratch checkout
        with tempfile.TemporaryDirectory() as tmp, patch.object(spec_freeze.items, 'load_corpus', return_value=base):
            root = Path(tmp)
            (root / pilot.PILOT).mkdir(parents=True)
            shutil.copyfile(ROOT / pilot.PROMPTS, root / pilot.PROMPTS)
            for name, text, code in (('pool.json', '{"items": []}', 'slice-unknown'),
                                     ('bad.json', '{"cases": [{"id": "X"}]}', 'slice-unknown'),
                                     ('broken.json', '{', 'freeze-file-unreadable')):
                path = root / pilot.SPEC / 'prompts' / name
                path.write_text(text)
                with self.subTest(name=name), self.assertRaises(pilot.PilotError) as caught:
                    spec_freeze.load_corpus(root)
                self.assertEqual(caught.exception.code, code)
                path.unlink()
            (root / spec_freeze.FREEZE).write_text('{}')  # a known record is skipped
            corpus = spec_freeze.load_corpus(root)
            self.assertIn('PILOT-01', {e.case_id for e in corpus.entries if e.family == 'SPEC-090'})

    def test_req027_the_audit_set_is_disjoint_from_the_pilot_and_feeds_the_selection_guard(self):
        audit_items = spec_freeze.audit_items(AUDIT)
        digest = selection.slice_digest(audit_items)
        audit = selection.freeze_audit(audit_items, size=128, sha256=digest)
        pilot_items = [selection.Item(c['id'], c['prompt'], items.content_fingerprint(c['prompt']))
                       for c in pilot.load_prompts()['cases']]
        selection.check_disjoint_from_audit(audit, pilot=pilot_items)
        self.assertTrue(audit.guard())


class AuditFreezeTests(unittest.TestCase):
    """The owner-reviewed freeze step and `--check` on a scratch checkout (the repository is never written)."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        (self.root / audit_build.AUDIT).parent.mkdir(parents=True)
        shutil.copyfile(ROOT / audit_build.AUDIT, self.root / audit_build.AUDIT)
        (self.root / pilot.PROMPTS).parent.mkdir(parents=True)
        shutil.copyfile(ROOT / pilot.PROMPTS, self.root / pilot.PROMPTS)  # the builder reads the pilot patterns
        self.patches = [patch.object(spec_freeze, 'load_corpus', return_value=CORPUS),
                        patch.object(pilot, 'check_references', return_value=None),
                        patch.object(spec_freeze, 'on_develop', return_value='f' * 40),
                        patch.object(spec_freeze, 'develop_entry', return_value=None)]
        for p in self.patches:
            p.start()

    def tearDown(self):
        for p in self.patches:
            p.stop()
        self.tmp.cleanup()

    def code(self, call, *args, **kwargs):
        with self.assertRaises(pilot.PilotError) as caught:
            call(*args, **kwargs)
        return caught.exception.code

    def test_check_before_and_after_the_freeze(self):
        self.assertFalse(spec_freeze.check(self.root, develop=False)['frozen'])
        self.assertEqual(self.code(spec_freeze.check, self.root, require_frozen=True, develop=False),
                         'audit-not-frozen')
        record = spec_freeze.freeze_audit(self.root)
        entry = record['entries']['audit']
        self.assertEqual((entry['task'], entry['size'], entry['developCommit']), ('T021', 128, 'f' * 40))
        self.assertEqual(entry['sliceDigest'], selection.slice_digest(spec_freeze.audit_items(AUDIT)))
        self.assertTrue(spec_freeze.check(self.root, require_frozen=True, develop=False)['frozen'])
        self.assertEqual(self.code(spec_freeze.freeze_audit, self.root), 'audit-already-frozen')
        self.assertTrue(spec_freeze.check(self.root, require_frozen=True)['frozen'])  # freeze PR: not merged yet
        with patch.object(spec_freeze, 'develop_entry', return_value=dict(entry, sha256='0' * 64)):
            self.assertEqual(self.code(spec_freeze.check, self.root), 'not-on-develop')
        with patch.object(spec_freeze, 'develop_entry', return_value=entry):  # merged: T016 entries may differ
            self.assertTrue(spec_freeze.check(self.root, require_frozen=True)['entryOnDevelop'])
        with patch.object(spec_freeze, 'on_develop', side_effect=spec_freeze.FreezeError('x', 'not-on-develop')):
            self.assertEqual(self.code(spec_freeze.check, self.root), 'not-on-develop')

    def test_a_changed_audit_file_or_digest_refuses_the_check(self):
        spec_freeze.freeze_audit(self.root)
        path = self.root / audit_build.AUDIT
        original = path.read_bytes()
        path.write_bytes(original + b'\n')
        self.assertEqual(self.code(spec_freeze.check, self.root, develop=False), 'audit-hash-mismatch')
        path.write_bytes(original)
        record = json.loads((self.root / spec_freeze.FREEZE).read_text())
        record['entries']['audit']['size'] = 64
        (self.root / spec_freeze.FREEZE).write_text(json.dumps(record))
        self.assertEqual(self.code(spec_freeze.check, self.root, develop=False), 'audit-size-mismatch')
        record['entries']['audit']['size'] = 128
        record['entries']['audit']['sliceDigest'] = 'sha256:' + '0' * 64
        (self.root / spec_freeze.FREEZE).write_text(json.dumps(record))
        self.assertEqual(self.code(spec_freeze.check, self.root, develop=False), 'audit-digest-mismatch')
        (self.root / spec_freeze.FREEZE).write_text('{"schema": "other"}')
        self.assertEqual(self.code(spec_freeze.check, self.root, develop=False), 'freeze-record-invalid')

    def test_a_freeze_keeps_other_entries_and_refuses_unmerged_or_unbuilt_bytes(self):
        other = {'task': 'T016', 'path': 'x', 'sha256': '1' * 64}
        (self.root / spec_freeze.FREEZE).write_text(json.dumps(
            {'schema': spec_freeze.FREEZE_SCHEMA, 'specification': 'SPEC-090', 'entries': {'split': other}}))
        with patch.object(spec_freeze, 'on_develop', side_effect=spec_freeze.FreezeError('x', 'not-on-develop')):
            self.assertEqual(self.code(spec_freeze.freeze_audit, self.root), 'not-on-develop')
        path = self.root / audit_build.AUDIT
        original = path.read_text()
        path.write_text(original.replace('"style": 0', '"style": 0 ', 1))  # same JSON, not the builder's bytes
        self.assertEqual(self.code(spec_freeze.freeze_audit, self.root), 'audit-not-built')
        path.write_text(original)
        record = spec_freeze.freeze_audit(self.root)
        self.assertEqual(record['entries']['split'], other)

    def test_a_freeze_refuses_before_writing_when_the_set_fails(self):
        data = json.loads((self.root / audit_build.AUDIT).read_text())
        data['cases'][0]['prompt'] = data['cases'][0]['prompt'].replace('Agent Braid', 'our tool')
        (self.root / audit_build.AUDIT).write_text(json.dumps(data))
        self.assertEqual(self.code(spec_freeze.freeze_audit, self.root), 'audit-not-built')  # edited bytes
        edited = (self.root / audit_build.AUDIT).read_text()
        with patch.object(audit_build, 'render', return_value=edited):  # past the build check: a rule refuses
            self.assertEqual(self.code(spec_freeze.freeze_audit, self.root), 'audit-product')
        self.assertFalse((self.root / spec_freeze.FREEZE).exists())


class AuditRepositoryTests(unittest.TestCase):
    def test_req012_the_audit_set_stays_unfrozen_until_the_owner_step(self):
        record = spec_freeze.load_record(ROOT)
        if record is None or 'audit' not in record['entries']:
            self.assertFalse(spec_freeze.check(ROOT, develop=False)['frozen'])
        else:
            spec_freeze.check(ROOT, require_frozen=True)

    def test_no_other_prompt_set_holds_an_audit_id_or_text(self):
        ids = {c['id'] for c in AUDIT['cases']}
        texts = {items.normalized_text(c['prompt']) for c in AUDIT['cases']}
        for path in prompt_files():
            if path == ROOT / audit_build.AUDIT:
                continue
            data = json.loads(path.read_text('utf-8'))
            for case in data.get('cases', []) if isinstance(data, dict) else []:
                if isinstance(case, dict) and isinstance(case.get('prompt'), str):
                    self.assertNotIn(case.get('id'), ids, path)
                    self.assertNotIn(items.normalized_text(case['prompt']), texts, path)

if __name__ == '__main__':
    unittest.main()
