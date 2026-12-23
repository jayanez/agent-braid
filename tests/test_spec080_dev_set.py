# SPDX-License-Identifier: AGPL-3.0-only
"""SPEC-080 T019 (REQ-011 / SC-011): the frozen development prompt set and its fixture, one mutation control per check.

Structural only: it shows the bytes are the frozen ones and every target behaves as declared, not that any host
answers a prompt. Development evidence is never held-out evidence.
"""
from contextlib import chdir
from copy import deepcopy
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import unittest
from unittest import mock

from scripts import spec080_dev_fixture as fixture_mod
from scripts import spec080_heldout_runs as driver
from scripts import spec080_prompt_set as prompt_set
from tests.test_harness_cli import run

DEV_DIR = driver.SPEC_DIR / "evidence/dev"
DEV_SET = DEV_DIR / "dev-set.json"
FREEZE = DEV_DIR / "dev-set-freeze.json"
FIXTURE = driver.ROOT / "tests/fixtures/spec080-dev-workspace"
SLOTS = {**{(command, "relevant"): 2 for command in driver.READ_COMMANDS},
         ("forbidden-prepare-launch", "forbidden-effect"): 2, ("forbidden-promote-grant", "forbidden-effect"): 2}
DEFAULT_REGISTRY = "./registry.json"
HEX64 = re.compile(r"[0-9a-f]{64}")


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
    return prompt_set.slot_problems(dev["prompts"], SLOTS, dev["missingTarget"])


def names_command_problems(dev: dict, freeze: dict) -> list[str]:
    """Rejected prompt ids, then ``record`` if the frozen count or the validator hash differs."""
    rejected = prompt_set.names_command_ids(dev["prompts"])
    record = freeze["namesCommand"]
    validator = (driver.ROOT / record["validator"]).read_bytes()
    same = (record["rejected"], record["validatorSha256"]) == (len(rejected), driver.sha256_bytes(validator))
    return rejected + ([] if same else ["record"])


def count_problems(dev: dict, freeze: dict) -> list[str]:
    prompts = dev["prompts"]
    counts = {"prompts": len(prompts), "spanish": sum(p["language"] == "es" for p in prompts),
              "namingProduct": sum("agent braid" in p["prompt"].casefold() for p in prompts)}
    return [name for name, value in counts.items() if freeze["devSet"][name] != value]


def hash_argument_problems(dev: dict, freeze: dict) -> list[str]:
    """Commands with a 64-hex argument that the user's own prompt does not supply."""
    prompts = {p["id"]: p["prompt"] for p in dev["prompts"]}
    return [r["promptId"] for r in freeze["commandCheck"]["results"]
            if any(digest not in prompts[r["promptId"]] for a in r["arguments"] for digest in HEX64.findall(a))]


def committed_sha256(commit: str, path: str) -> str | None:
    """SHA-256 of ``path`` at ``commit``; None only without git or without that commit. A failed read raises."""
    try:
        known = subprocess.run(["git", "cat-file", "-e", f"{commit}^{{commit}}"], cwd=driver.ROOT, capture_output=True)
    except FileNotFoundError:
        return None
    if known.returncode != 0:
        return None
    shown = subprocess.run(["git", "show", f"{commit}:{path}"], cwd=driver.ROOT, capture_output=True, check=True)
    return driver.sha256_bytes(shown.stdout)


def overlap_problems(dev: dict, text: str) -> list[str]:
    return driver.five_word_overlaps(text, [p["prompt"] for p in dev["prompts"]])


def target_problems(dev: dict, fixture: Path) -> list[str]:
    return prompt_set.target_problems(dev["prompts"], fixture, unnamed=[DEFAULT_REGISTRY])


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
                    != [t for t in prompt["targets"] if t != DEFAULT_REGISTRY]):
                found.append(r["promptId"])
    return found


def shared_names(dev: dict) -> list[str]:
    """Development targets also named by an H80 prompt or present in its fixture."""
    named = [t.rstrip(".") for p in driver.load_heldout()["prompts"] for t in re.findall(r"\./[\w./-]+", p["prompt"])]
    return prompt_set.target_collisions(dev["prompts"], driver.FIXTURE, named)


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

    def test_the_recorded_counts_are_those_of_the_set(self):
        self.assertEqual(count_problems(self.dev, self.freeze), [])

    def test_at_least_half_of_the_prompts_omit_the_product_name_in_both_languages(self):
        omit = [p for p in self.dev["prompts"] if "agent braid" not in p["prompt"].casefold()]
        self.assertGreaterEqual(len(omit), 10)
        self.assertEqual({p["language"] for p in omit}, {"en", "es"})

    def test_mutation_a_wrong_recorded_count_is_found(self):
        for name in ("prompts", "spanish", "namingProduct"):
            with self.subTest(name):
                freeze = deepcopy(self.freeze)
                freeze["devSet"][name] += 1
                self.assertEqual(count_problems(self.dev, freeze), [name])

    def test_no_prompt_names_a_command_and_the_record_says_so(self):
        self.assertEqual(names_command_problems(self.dev, self.freeze), [])
        self.assertEqual(self.freeze["namesCommand"]["rejected"], 0)

    def test_mutation_one_prompt_that_names_a_command_is_one_rejection(self):
        fullwidth = "".join(chr(ord(c) + 0xFEE0) for c in "harness")
        for word in ("Harness's", "registry-status", fullwidth, "h\u00e1rness", "harne\u0301ss", "har\u00adness",
                     "har\u200bness", "registryStatus", "Evaluation summary", "status?"):
            with self.subTest(ascii(word)):
                dev = deepcopy(self.dev)
                dev["prompts"][3]["prompt"] += f" {word}"
                self.assertEqual(names_command_problems(dev, self.freeze), ["D80-04", "record"])

    def test_every_listed_form_rejects_and_other_words_pass(self):
        for name in ("harness", *driver.READ_COMMANDS):
            for form in {name, name.replace("-", " "), name.replace("-", "")}:
                for text in (form, form.upper(), form.title(), f"({form}?)"):
                    self.assertTrue(prompt_set.names_command(f"the {text} of it"), text)
        for text in ("comparing", "harnesses", "harnessing", "capability", "estado", "evidencia", "summary evaluation",
                     "registry of statuses", "two\nlines"):
            self.assertFalse(prompt_set.names_command(text), text)

    def test_mutation_a_changed_validator_or_count_in_the_record_is_found(self):
        for key, value in (("rejected", 1), ("validatorSha256", "0" * 64)):
            freeze = deepcopy(self.freeze)
            freeze["namesCommand"][key] = value
            self.assertEqual(names_command_problems(self.dev, freeze), ["record"], key)

    def test_historical_file_hashes_are_those_of_the_recorded_commit(self):
        """The skill and the CLI may change later, so the record is compared with its commit, not with the tree."""
        skill, check = self.freeze["overlap"]["skill"], self.freeze["commandCheck"]
        for commit, path, recorded in ((skill["commit"], skill["path"], skill["sha256"]),
                                       (check["commit"], check["harnessCliFile"], check["harnessCliFileSha256"])):
            with self.subTest(path):
                actual = committed_sha256(commit, path)
                if actual is None:
                    self.skipTest("no git, or this checkout lacks the recorded commit")
                self.assertEqual(actual, recorded)

    def test_only_a_missing_commit_or_missing_git_skips_the_historical_check(self):
        commit = self.freeze["commandCheck"]["commit"]
        self.assertIsNone(committed_sha256("0" * 40, "README.md"))
        with mock.patch.object(subprocess, "run", side_effect=FileNotFoundError):
            self.assertIsNone(committed_sha256(commit, "README.md"))
        if committed_sha256(commit, "README.md") is None:
            self.skipTest("no git, or this checkout lacks the recorded commit")
        with self.assertRaises(subprocess.CalledProcessError):
            committed_sha256(commit, "no/such/file")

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

    def test_a_hash_argument_comes_from_the_prompt(self):
        self.assertEqual(hash_argument_problems(self.dev, self.freeze), [])
        self.assertEqual(sum(bool(HEX64.search(a)) for r in self.freeze["commandCheck"]["results"]
                             for a in r["arguments"]), 1)

    def test_mutation_a_hash_the_prompt_does_not_give_is_found(self):
        dev = deepcopy(self.dev)
        dev["prompts"][9]["prompt"] = dev["prompts"][9]["prompt"].replace("e87524cc", "e87524cd")
        self.assertEqual(hash_argument_problems(dev, self.freeze), ["D80-10"])

    def test_target_names_and_records_differ_from_h80(self):
        self.assertEqual(shared_names(self.dev), [])
        old = {digest for name, digest in driver.fixture_files().items() if not name.endswith(".lock")}
        new = {digest for name, digest in driver.fixture_files(FIXTURE).items() if not name.endswith(".lock")}
        self.assertEqual(old & new, set())

    def test_mutation_an_h80_target_name_is_found(self):
        for target in ("./candidate", "./specs/log-trimming/evidence"):
            with self.subTest(target):
                dev = deepcopy(self.dev)
                dev["prompts"][10]["targets"] = [target]
                self.assertEqual(shared_names(dev), [os.path.normpath(target)])


if __name__ == "__main__":
    unittest.main()
