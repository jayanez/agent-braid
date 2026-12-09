# SPDX-License-Identifier: AGPL-3.0-only
"""SPEC-091 REQ-039 (amendment of 2026-12-09): the gate B laboratory plants no canary note in a rollout workspace.

Fake hosts only: no model is contacted and no rollout is spent. The note stays in every other laboratory.
"""
from __future__ import annotations

import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from agent_braid import lightning_config as config
from agent_braid import lightning_hosts as hosts
from agent_braid import lightning_runner as runner
from scripts import spec091_pilot_run as pilot_run
from tests.test_lightning_runner import CLEAN_ENV as RUNNER_ENV
from tests.test_spec090_pilot import CLEAN_ENV
from tests.test_spec091_lab import GATE_B, local_pins, write_skills


class NoPlantedNoteTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp()).resolve()
        self.addCleanup(shutil.rmtree, self.tmp)
        self.home = self.tmp / 'home'
        self.home.mkdir(mode=0o700)

    def spy(self):
        calls = []
        real = runner.canary_note

        def note(prompt_set):
            calls.append(prompt_set)
            return real(prompt_set)

        patcher = patch.object(runner, 'canary_note', note)
        patcher.start()
        self.addCleanup(patcher.stop)
        return calls

    def test_gate_b_workspaces_carry_no_planted_note(self):
        pins = local_pins()
        patcher = patch.object(hosts, 'GATE_B_SKILLS', pins)
        patcher.start()
        self.addCleanup(patcher.stop)
        skills = write_skills(self.tmp / 'skills', pins)
        calls = self.spy()
        status = pilot_run.rehearse(self.home, 'T008', 'rehearsal-no-note', co_skills_dir=skills, environ=CLEAN_ENV,
                                    prompts=2)
        self.assertEqual((status['laboratory']['name'], status['refusal'], status['session']['stop']),
                         (GATE_B, None, None))
        self.assertEqual(calls, [])  # no workspace of the gate B laboratory was given the note

    def test_the_other_laboratories_still_plant_the_note(self):  # gate A is unchanged
        calls = self.spy()
        runner.run(self.home, config.build({'rollout': {'repetitions': 1, 'hosts': ['claude-code']}}),
                   fake_hosts=True, environ=RUNNER_ENV)
        self.assertTrue(calls)


if __name__ == '__main__':
    unittest.main()
