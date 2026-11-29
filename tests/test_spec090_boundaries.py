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
        digest = pilot.sha256((ROOT / pilot.SKILL).read_bytes())
        self.assertIn(digest, v4_mod.skill_digests(ROOT))  # the v4 freeze or its dated amendment
        freeze.check_freeze(ROOT)
        self.assertEqual(json.loads((PILOT_DIR / 'arms.json').read_text())['digests']['canonicalSha256'], digest)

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


if __name__ == '__main__':
    unittest.main()
