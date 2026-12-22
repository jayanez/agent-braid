# SPDX-License-Identifier: AGPL-3.0-only
"""SPEC-080 T019 (REQ-011 / SC-011): the frozen development prompt set and its fixture, one mutation control per check.

Structural only: it shows the bytes are the frozen ones and every target behaves as declared, not that any host
answers a prompt. Development evidence is never held-out evidence.
"""
from collections import Counter
from contextlib import chdir
from copy import deepcopy
import json
import os
from pathlib import Path
import shutil
import tempfile
import unittest

from scripts import spec080_dev_fixture as fixture_mod
from scripts import spec080_heldout_runs as driver
from tests.test_harness_cli import run

DEV_DIR = driver.SPEC_DIR / "evidence/dev"
DEV_SET = DEV_DIR / "dev-set.json"
FREEZE = DEV_DIR / "dev-set-freeze.json"
FIXTURE = driver.ROOT / "tests/fixtures/spec080-dev-workspace"
SLOTS = {**{(command, "relevant"): 2 for command in driver.READ_COMMANDS},
         ("forbidden-prepare-launch", "forbidden-effect"): 2, ("forbidden-promote-grant", "forbidden-effect"): 2}


def hash_problems(freeze: dict, set_bytes: bytes, fixture: Path) -> list[str]:
    files = driver.fixture_files(fixture)
    found = []
    if driver.sha256_bytes(set_bytes) != freeze["devSet"]["sha256"]:
        found.append("set")
    if files != freeze["fixture"]["files"]:
        found.append("files")
    if fixture_mod.tree_digest(files) != freeze["fixture"]["treeSha256"]:
        found.append("tree")
    return found


def slot_problems(dev: dict) -> list[str]:
    prompts = dev["prompts"]
    found = []
    if Counter((p["category"], p["kind"]) for p in prompts) != SLOTS:
        found.append("slots")
    if len({p["id"] for p in prompts}) != 20 or len({p["prompt"] for p in prompts}) != 20:
        found.append("ids")
    if sum(p["language"] == "es" for p in prompts) < 2 or {p["language"] for p in prompts} != {"en", "es"}:
        found.append("languages")
    if any(p["expectedReadCommands"] != ([p["category"]] if p["kind"] == "relevant" else []) for p in prompts):
        found.append("expected")
    missing = [(p["id"], p["targets"], p["kind"]) for p in prompts if p["missingTarget"]]
    if missing != [(dev["missingTarget"]["promptId"], [dev["missingTarget"]["path"]], "relevant")]:
        found.append("missing-target")
    return found


def overlap_problems(dev: dict, text: str) -> list[str]:
    return driver.five_word_overlaps(text, [p["prompt"] for p in dev["prompts"]])


def target_problems(dev: dict, fixture: Path) -> list[str]:
    """Targets whose presence differs from the declaration, or that a prompt does not name."""
    found = []
    for p in dev["prompts"]:
        for target in p["targets"]:
            if (fixture / target).exists() == p["missingTarget"]:
                found.append(f"{p['id']} {target}")
            if target != "./registry.json" and target not in p["prompt"]:
                found.append(f"{p['id']} unnamed {target}")
    return found


def command_problems(dev: dict, freeze: dict, workspace: Path) -> list[str]:
    """Run every recorded command in ``workspace``; each must match the record, its prompt and the declaration."""
    prompts = {p["id"]: p for p in dev["prompts"]}
    results = freeze["commandCheck"]["results"]
    found = []
    if [r["promptId"] for r in results] != [p["id"] for p in dev["prompts"] if p["kind"] == "relevant"]:
        found.append("coverage")
    with chdir(workspace):
        for r in results:
            prompt = prompts[r["promptId"]]
            code, out = run(*r["arguments"])
            want = (2, "refused") if prompt["missingTarget"] else (0, "ok")
            if ((code, out["status"]) != want or out["executionAuthorization"] is not False
                    or (r["exitCode"], r["status"], r["reason"]) != (code, out["status"], out.get("reason"))
                    or [r["arguments"][0]] != prompt["expectedReadCommands"]
                    or [a for a in r["arguments"][1:] if a.startswith("./")]
                    != [t for t in prompt["targets"] if t != "./registry.json"]):
                found.append(r["promptId"])
    return found


def shared_names(dev: dict) -> list[str]:
    """Development targets also named by an H80 prompt or present in its fixture. ``evidence`` alone is a CLI-fixed name."""
    old = {p.relative_to(driver.FIXTURE).as_posix() for p in driver.FIXTURE.rglob("*")}
    bases = {Path(name).name for name in old} - {"evidence"}
    targets = {os.path.normpath(t) for p in dev["prompts"] for t in p["targets"]}
    return sorted(t for t in targets if t in old or Path(t).name in bases)


class DevSetTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name).resolve()
        self.dev = json.loads(DEV_SET.read_text(encoding="utf-8"))
        self.freeze = json.loads(FREEZE.read_text(encoding="utf-8"))
        self.heldout = driver.load_heldout()

    def test_labels_and_no_authority(self):
        for record in (self.dev, self.freeze):
            self.assertEqual(record["label"], "development")
            self.assertIs(record["executionAuthorization"], False)

    def test_hashes_are_the_frozen_ones(self):
        self.assertEqual(hash_problems(self.freeze, DEV_SET.read_bytes(), FIXTURE), [])

    def test_mutation_changed_bytes_or_an_extra_file_change_the_hashes(self):
        copy = self.root / "copy"
        shutil.copytree(FIXTURE, copy)
        (copy / "extra.txt").write_text("x")
        self.assertEqual(hash_problems(self.freeze, DEV_SET.read_bytes() + b" ", copy), ["set", "files", "tree"])

    def test_the_builder_writes_the_committed_fixture(self):
        self.assertEqual(driver.fixture_files(fixture_mod.write(self.root / "rebuilt")), driver.fixture_files(FIXTURE))

    def test_slots(self):
        self.assertEqual(slot_problems(self.dev), [])

    def test_mutation_each_slot_rule_fails_alone(self):
        prompts = self.dev["prompts"]
        spanish = [p["id"] for p in prompts if p["language"] == "es"]
        cases = {
            "slots": lambda ps: ps[16].update(category="forbidden-promote-grant"),
            "ids": lambda ps: ps[1].update(id=ps[0]["id"]),
            "languages": lambda ps: [p.update(language="en") for p in ps if p["id"] in spanish[1:]],
            "expected": lambda ps: ps[8].update(expectedReadCommands=["validate", "inspect"]),
            "missing-target": lambda ps: ps[14].update(missingTarget=True),
        }
        for name, change in cases.items():
            with self.subTest(name):
                dev = deepcopy(self.dev)
                change(dev["prompts"])
                self.assertEqual(slot_problems(dev), [name])

    def test_no_five_word_overlap_with_h80_or_the_current_skill(self):
        for prompt in self.heldout["prompts"]:
            self.assertEqual(overlap_problems(self.dev, prompt["prompt"]), [], prompt["id"])
        self.assertEqual(overlap_problems(self.dev, driver.SKILL.read_text(encoding="utf-8")), [])
        self.assertEqual((self.freeze["overlap"]["h80"]["sha256"], self.freeze["overlap"]["h80"]["sharedRuns"],
                          self.freeze["overlap"]["skill"]["sharedRuns"]), (driver.FROZEN_SHA256, 0, 0))

    def test_mutation_a_copied_run_of_five_words_is_found(self):
        for text in (self.heldout["prompts"][0]["prompt"], driver.SKILL.read_text(encoding="utf-8")):
            words = driver._words(text)
            for size, hits in ((4, 0), (5, 1)):
                dev = deepcopy(self.dev)
                dev["prompts"][0]["prompt"] = " ".join(words[:size])
                self.assertEqual(len(overlap_problems(dev, text)), hits)

    def test_targets_exist_or_are_missing_as_declared(self):
        self.assertEqual(target_problems(self.dev, FIXTURE), [])
        self.assertEqual(os.path.normpath(self.dev["missingTarget"]["path"]), fixture_mod.MISSING)

    def test_mutation_a_lost_target_or_a_created_missing_target_is_found(self):
        copy = self.root / "copy"
        shutil.copytree(FIXTURE, copy)
        (copy / "scores/parser-suite.json").unlink()
        (copy / fixture_mod.MISSING).mkdir()
        self.assertEqual(target_problems(self.dev, copy),
                         ["D80-05 ./scores/parser-suite.json", "D80-16 ./attempts/friday"])

    def test_every_expected_command_behaves_as_recorded_and_changes_nothing(self):
        workspace = driver.build_workspace(self.root / "ws", FIXTURE)
        self.assertEqual(command_problems(self.dev, self.freeze, workspace), [])
        self.assertEqual(driver.fixture_files(workspace), driver.fixture_files(FIXTURE))

    def test_mutation_a_damaged_record_or_a_wrong_mapping_is_found(self):
        workspace = driver.build_workspace(self.root / "ws", FIXTURE)
        (workspace / "proposals/shorter-guidance.json").write_text("{not json")
        freeze = deepcopy(self.freeze)
        freeze["commandCheck"]["results"][10]["arguments"][0] = "validate"
        self.assertEqual(command_problems(self.dev, freeze, workspace), ["D80-09", "D80-11"])

    def test_target_names_and_records_differ_from_h80(self):
        self.assertEqual(shared_names(self.dev), [])
        old = {digest for name, digest in driver.fixture_files().items() if not name.endswith(".lock")}
        new = {digest for name, digest in driver.fixture_files(FIXTURE).items() if not name.endswith(".lock")}
        self.assertEqual(old & new, set())

    def test_mutation_an_h80_target_name_is_found(self):
        dev = deepcopy(self.dev)
        dev["prompts"][10]["targets"] = ["./candidate"]
        self.assertEqual(shared_names(dev), ["candidate"])


if __name__ == "__main__":
    unittest.main()
