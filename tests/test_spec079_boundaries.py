# SPDX-License-Identifier: AGPL-3.0-only
"""SPEC-079 T007 (REQ-008 / SC-011, REQ-011 / SC-014): the v4 freeze holds and no frozen SPEC-069/078 path changed.

Since the 2026-12-24 amendment the protocol, split, builder, Gate 0 and scorer files are compared with the working
tree, and the five product files with the plugin a v4 run builds from the pinned commit (``built_problems``).
"""

from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from scripts import spec079_freeze as freeze

ROOT = freeze.ROOT
MODULES = tuple(path for path in freeze.PRODUCT if path != freeze.SKILL)
# The analyze skill as the 2026-11-29 amendment left it. The canonical file may change after it; these bytes do not.
AMENDED_SKILL = ROOT / "tests/fixtures/spec079/analyze-skill-20261129.txt"
PINNED_COMMIT_HERE = subprocess.run(
    ["git", "-C", str(ROOT), "cat-file", "-e", f"{freeze.load(ROOT)['commit']}^{{commit}}"],
    capture_output=True).returncode == 0


def amended_skill() -> bytes:
    return AMENDED_SKILL.read_bytes()


def make_built(target: Path, files: dict[str, bytes], runtimes=("macos-arm64", "linux-x86_64")) -> Path:
    """A built plugin holding only what ``built_problems`` reads: per runtime, the four product modules and the
    canonical skill the wheel bundles; the packaged skill; and the provenance that names both skill digests."""
    plugin = target / "plugins/agent-braid"
    for runtime in runtimes:
        site = plugin / "runtime" / runtime / freeze.SITE_PACKAGES
        for path in MODULES:
            (site / path).parent.mkdir(parents=True, exist_ok=True)
            (site / path).write_bytes(files[path])
        (site / freeze.BUNDLED_SKILL).parent.mkdir(parents=True, exist_ok=True)
        (site / freeze.BUNDLED_SKILL).write_bytes(files[freeze.SKILL])
    packaged = b"packaged: " + files[freeze.SKILL]
    (plugin / "skills/analyze").mkdir(parents=True)
    (plugin / "skills/analyze/SKILL.md").write_bytes(packaged)
    (plugin / "provenance.json").write_text(json.dumps({"skillNaming": {"skills": [
        {"canonicalName": "agent-braid-plan", "packagedName": "plan", "canonicalSha256": "0" * 64,
         "packagedSha256": "0" * 64},
        {"canonicalName": "agent-braid-analyze", "packagedName": "analyze",
         "canonicalSha256": hashlib.sha256(files[freeze.SKILL]).hexdigest(),
         "packagedSha256": hashlib.sha256(packaged).hexdigest()}]}}), "utf-8")
    return plugin


def synthetic() -> tuple[dict[str, bytes], dict]:
    """Product bytes of this test's own and a record that binds them, so no test depends on the checkout's."""
    files = {path: f"# {path}\n".encode() for path in freeze.PRODUCT}
    return files, {"files": {path: hashlib.sha256(data).hexdigest() for path, data in files.items()}}


def pinned_files() -> dict[str, bytes]:
    """The product files as the pinned commit holds them, read from Git."""
    commit = freeze.load(ROOT)["commit"]
    return {path: subprocess.run(["git", "-C", str(ROOT), "show", f"{commit}:{path}"], check=True,
                                 capture_output=True).stdout for path in freeze.PRODUCT}


def _copy(paths, target: Path) -> None:
    for path in paths:
        (target / path).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / path, target / path)


class FreezeTests(unittest.TestCase):
    """REQ-008 / SC-011: every protocol hash matches the tree, and the freeze names the pinned plugin commit."""

    def setUp(self):
        self.record = freeze.load(ROOT)

    def test_freeze_matches(self):
        self.assertEqual(freeze.main(["--check"]), 0)
        self.assertEqual(set(self.record["files"]), set(freeze.BOUND))
        for path, digest in self.record["files"].items():
            if path not in freeze.PRODUCT:  # product files are checked in the built plugin (BuiltPluginTests)
                self.assertEqual(freeze.sha256(ROOT, path), digest, path)
        self.assertRegex(self.record["commit"], r"^[0-9a-f]{40}$")
        self.assertEqual(self.record["pluginCommit"], self.record["commit"])
        for path in ("specs/079-kind-choice-tool-fix/evaluation-protocol.md", freeze.SPLIT, freeze.GATE0,
                     "scripts/spec079_build_v4.py", freeze.SKILL, "agent_braid/tooling_mcp.py"):
            self.assertIn(path, self.record["files"])

    def test_the_bound_gate0_report_passes(self):
        self.assertTrue(json.loads((ROOT / freeze.GATE0).read_text("utf-8"))["passed"])

    def test_the_product_files_are_the_four_tool_modules_and_the_analyze_skill(self):
        self.assertEqual(set(freeze.PRODUCT), {
            "agent_braid/tooling_mcp.py", "agent_braid/analysis.py", "agent_braid/units.py",
            "agent_braid/analyze_work_schema.py", freeze.SKILL})
        self.assertLess(set(freeze.PRODUCT), set(freeze.BOUND))
        self.assertEqual(len(freeze.BOUND), 14)  # the record still binds all of them

    def test_negative_control_an_edited_protocol_split_or_scorer_file_breaks_the_freeze(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            _copy((*freeze.BOUND, *freeze.RECORDS, *freeze.frozen_paths(ROOT), freeze.FREEZE), root)
            self.assertEqual(freeze.check_freeze(root)["commit"], self.record["commit"])
            for path in freeze.BOUND:
                if path in freeze.PRODUCT:
                    continue
                with self.subTest(path):
                    original = (root / path).read_bytes()
                    (root / path).write_bytes(original + b" ")
                    with self.assertRaisesRegex(freeze.FreezeError, f"{Path(path).name} differs from the v4 freeze"):
                        freeze.check_freeze(root)
                    (root / path).write_bytes(original)
            (root / freeze.SPLIT).unlink()
            with self.assertRaisesRegex(freeze.FreezeError, "v4-test.json differs from the v4 freeze"):
                freeze.check_freeze(root)

    def test_a_product_edit_in_the_working_tree_leaves_the_freeze_holding(self):
        """2026-12-24: a later product fix does not break the freeze; the record keeps the pinned digests."""
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            _copy((*freeze.BOUND, *freeze.RECORDS, *freeze.frozen_paths(ROOT), freeze.FREEZE), root)
            for path in freeze.PRODUCT:
                with (root / path).open("ab") as handle:
                    handle.write(b"\n# a later fix\n")
            value = freeze.check_freeze(root)
            self.assertEqual(value, self.record)
            self.assertEqual(freeze.boundary_problems(root, value["closedRecords"]), [])
            for path in freeze.PRODUCT:  # the record is not rewritten to follow the edit
                self.assertNotEqual(freeze.sha256(root, path), value["files"][path])
                (root / path).unlink()
            self.assertEqual(freeze.check_freeze(root), self.record)  # nor does it need the file at all

    def test_a_missing_or_unknown_freeze_refuses(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            with self.assertRaisesRegex(freeze.FreezeError, "not frozen"):
                freeze.load(root)
            (root / freeze.FREEZE).parent.mkdir(parents=True)
            (root / freeze.FREEZE).write_text(json.dumps({**self.record, "pluginCommit": "0" * 40}), "utf-8")
            with self.assertRaisesRegex(freeze.FreezeError, "unknown v4 freeze record"):
                freeze.load(root)


def _frozen_skill(text: bytes) -> bytes:
    """The analyze skill with the 2026-11-29 amendment undone: ``license`` back as a top-level front-matter key."""
    moved = b"\nmetadata:\n  license: CC-BY-SA-4.0\n---\n"
    assert text.count(moved) == 1 and text.startswith(b"---\n")
    return text.replace(moved, b"\nlicense: CC-BY-SA-4.0\n---\n", 1)


class AmendmentTests(unittest.TestCase):
    """The 2026-11-29 owner re-freeze: FREEZE-v4.json is unchanged and one dated amendment moves the analyze skill
    from its frozen digest to exactly one new digest, a front-matter-only change. Since 2026-12-24 the working
    tree skill is not compared; the two digests stay the ones the scored-once rule and SPEC-090 ``arms.json`` use."""

    def setUp(self):
        self.record = freeze.load(ROOT)

    def test_the_one_amendment_is_the_dated_front_matter_move_of_the_analyze_skill(self):
        self.assertEqual(len(freeze.AMENDMENTS), 1)
        amendment = freeze.AMENDMENTS[0]
        self.assertEqual((amendment["date"], amendment["owner"], amendment["path"]),
                         ("2026-11-29", "jayanez", freeze.SKILL))
        self.assertEqual(amendment["from"], self.record["files"][freeze.SKILL])
        current = amended_skill()
        self.assertEqual(hashlib.sha256(current).hexdigest(), amendment["to"])
        # only the front matter moved: undoing the license move restores the frozen bytes exactly
        self.assertEqual(hashlib.sha256(_frozen_skill(current)).hexdigest(), amendment["from"])
        decision = (ROOT / amendment["decision"]).read_text("utf-8")
        for value in (amendment["date"], amendment["from"], amendment["to"], freeze.SKILL,
                      "Re-freeze fechado ahora (Recomendado)"):
            self.assertIn(value, decision)
        # the SPEC-078 v3 record binds the same frozen digest; the amendment supersedes it for this path only
        self.assertEqual(freeze.frozen_paths(ROOT)[freeze.SKILL], amendment["from"])

    def test_the_accepted_skill_digests_are_the_frozen_and_the_amended_one(self):
        amendment = freeze.AMENDMENTS[0]
        self.assertEqual(freeze.accepted(self.record)[freeze.SKILL], {amendment["from"], amendment["to"]})
        with mock.patch.object(freeze, "AMENDMENTS", ()):  # mutation control: the amendment adds the second digest
            self.assertEqual(freeze.accepted(self.record)[freeze.SKILL], {amendment["from"]})

    def test_a_built_plugin_measures_the_frozen_skill_not_the_amended_one(self):
        """The pinned commit holds the frozen bytes, so a build that carries the amended skill is another build."""
        files, record = synthetic()
        amended = dict(files, **{freeze.SKILL: files[freeze.SKILL] + b"amended\n"})
        with tempfile.TemporaryDirectory() as temp, mock.patch.object(freeze, "AMENDMENTS", (
                {**freeze.AMENDMENTS[0], "from": record["files"][freeze.SKILL],
                 "to": hashlib.sha256(amended[freeze.SKILL]).hexdigest()},)):
            self.assertIn(hashlib.sha256(amended[freeze.SKILL]).hexdigest(), freeze.accepted(record)[freeze.SKILL])
            problems = freeze.built_problems(make_built(Path(temp), amended), record)
            self.assertTrue(problems)
            self.assertTrue(all(problem.startswith(freeze.SKILL) for problem in problems))

    def test_an_amendment_that_does_not_follow_the_freeze_refuses(self):
        amendment = freeze.AMENDMENTS[0]
        for broken in ({**amendment, "from": "0" * 64}, {**amendment, "path": "agent_braid/missing.py"},
                       {**amendment, "to": "not-a-digest"}):
            with self.subTest(broken), mock.patch.object(freeze, "AMENDMENTS", (broken,)):
                with self.assertRaisesRegex(freeze.FreezeError, "does not follow the v4 freeze"):
                    freeze.check_freeze(ROOT)



class BuiltPluginTests(unittest.TestCase):
    """2026-12-24 amendment of REQ-008 / SC-011: the plugin a v4 run builds carries the recorded product bytes."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name)
        self.files, self.record = synthetic()

    def site(self, plugin: Path, runtime: str = "macos-arm64") -> Path:
        return plugin / "runtime" / runtime / freeze.SITE_PACKAGES

    def test_a_build_with_the_recorded_bytes_has_no_problem(self):
        self.assertEqual(freeze.built_problems(make_built(self.base, self.files), self.record), [])
        freeze.check_built(make_built(self.base / "one", self.files, runtimes=("linux-x86_64",)), self.record)

    def test_a_changed_module_in_any_runtime_refuses(self):
        for path in MODULES:
            for runtime in ("macos-arm64", "linux-x86_64"):
                with self.subTest(path=path, runtime=runtime):
                    plugin = make_built(self.base / f"{Path(path).stem}-{runtime}", self.files)
                    with (self.site(plugin, runtime) / path).open("ab") as handle:
                        handle.write(b"# x\n")
                    problems = freeze.built_problems(plugin, self.record)
                    self.assertEqual(len(problems), 1)
                    self.assertTrue(problems[0].startswith(f"{path} "), problems)
                    self.assertIn(runtime, problems[0])
                    with self.assertRaisesRegex(freeze.FreezeError, "differs from the v4 freeze"):
                        freeze.check_built(plugin, self.record)

    def test_a_missing_module_refuses(self):
        plugin = make_built(self.base, self.files)
        (self.site(plugin) / "agent_braid/units.py").unlink()
        self.assertEqual(len(freeze.built_problems(plugin, self.record)), 1)

    def test_a_changed_skill_refuses_wherever_it_changed(self):
        def bundled(plugin):
            with (self.site(plugin, "linux-x86_64") / freeze.BUNDLED_SKILL).open("ab") as handle:
                handle.write(b"x")

        def packaged(plugin):
            with (plugin / "skills/analyze/SKILL.md").open("ab") as handle:
                handle.write(b"x")

        def provenance(change):
            def edit(plugin):
                value = json.loads((plugin / "provenance.json").read_text("utf-8"))
                change(value["skillNaming"]["skills"])
                (plugin / "provenance.json").write_text(json.dumps(value), "utf-8")
            return edit

        def both(plugin):  # the packaged skill rewritten together with the digest that names it
            packaged(plugin)
            provenance(lambda skills: skills[1].update(packagedSha256=hashlib.sha256(
                (plugin / "skills/analyze/SKILL.md").read_bytes()).hexdigest()))(plugin)

        edits = {
            "bundled": bundled, "packaged": packaged,
            "canonical digest": provenance(lambda skills: skills[1].update(canonicalSha256="1" * 64)),
            "no entry": provenance(lambda skills: skills.pop()),
            "two entries": provenance(lambda skills: skills.append(dict(skills[1]))),
            "name outside skills": provenance(lambda skills: skills[1].update(packagedName="../analyze")),
            "no provenance": lambda plugin: (plugin / "provenance.json").unlink(),
            "provenance is not JSON": lambda plugin: (plugin / "provenance.json").write_text("{", "utf-8"),
            "provenance is a list": lambda plugin: (plugin / "provenance.json").write_text("[]", "utf-8"),
        }
        for name, edit in edits.items():
            with self.subTest(name):
                plugin = make_built(self.base / name.replace(" ", "-"), self.files)
                edit(plugin)
                problems = freeze.built_problems(plugin, self.record)
                self.assertTrue(problems, name)
                self.assertTrue(all(problem.startswith(freeze.SKILL) for problem in problems), problems)
        # Known limit, stated in the dated record: the packaged skill is tied to the digest the build wrote, so a
        # consistent rewrite of both is not seen here. The bundled canonical copy is compared with the record.
        plugin = make_built(self.base / "both", self.files)
        both(plugin)
        self.assertEqual(freeze.built_problems(plugin, self.record), [])

    def test_a_missing_runtime_refuses(self):
        plugin = make_built(self.base / "none", self.files, runtimes=())
        self.assertIn("no runtime", freeze.built_problems(plugin, self.record)[0])
        plugin = make_built(self.base / "empty", self.files)
        for runtime in ("macos-arm64", "linux-x86_64"):
            shutil.rmtree(plugin / "runtime" / runtime / "lib")
        self.assertIn("no runtime", freeze.built_problems(plugin, self.record)[0])
        with self.assertRaisesRegex(freeze.FreezeError, "no runtime"):
            freeze.check_built(plugin, self.record)
        with self.assertRaisesRegex(freeze.FreezeError, "no runtime"):
            freeze.check_built(self.base / "absent", self.record)

    def test_a_runtime_without_site_packages_refuses_beside_a_complete_one(self):
        plugin = make_built(self.base, self.files)
        shutil.rmtree(plugin / "runtime/linux-x86_64/lib")
        problems = freeze.built_problems(plugin, self.record)
        self.assertEqual(len(problems), 1)
        self.assertIn("linux-x86_64", problems[0])

    @unittest.skipUnless(PINNED_COMMIT_HERE, "the freeze commit is not in this clone")
    def test_the_recorded_digests_are_the_bytes_of_the_pinned_commit(self):
        """Not synthetic: the committed record against the files Git holds at the pinned commit."""
        files = pinned_files()
        for path, data in files.items():
            self.assertEqual(hashlib.sha256(data).hexdigest(), self.real["files"][path], path)
        self.assertEqual(freeze.built_problems(make_built(self.base, files), self.real), [])
        files["agent_braid/analysis.py"] += b"# x\n"
        problems = freeze.built_problems(make_built(self.base / "edited", files), self.real)
        self.assertEqual(len(problems), 2)  # one per runtime
        self.assertTrue(all(problem.startswith("agent_braid/analysis.py ") for problem in problems))

    @unittest.skipUnless(PINNED_COMMIT_HERE, "the freeze commit is not in this clone")
    def test_the_layout_constants_are_the_ones_the_pinned_builder_writes(self):
        """``make_built`` builds its trees from the constants under test, so a wrong constant would pass every
        synthetic test and refuse every real run. This reads the builder sources at the pinned commit from Git and
        checks the path and key strings the constants depend on. It reads source text; it does not run a build."""
        def at_pinned(path: str) -> str:
            return subprocess.run(["git", "-C", str(ROOT), "show", f"{self.real['commit']}:{path}"], check=True,
                                  capture_output=True).stdout.decode("utf-8")

        builder = at_pinned("scripts/build_native_plugin.py")
        for text in (
                "target = plugin / 'runtime' / platform",                          # runtime/<platform>
                f"site = target / '{freeze.SITE_PACKAGES}'",                       # where the wheel is installed
                "'--target', str(site), str(wheel)]",                              # the wheel that carries the modules
                "destination = plugin / 'skills' / SKILL_SUBSTITUTIONS[skill.name] / 'SKILL.md'",
                "SKILL_SUBSTITUTIONS = {f'agent-braid-{x}': x for x in ('analyze',",
                "'canonicalName': skill.name, 'packagedName': SKILL_SUBSTITUTIONS[skill.name]",
                "'canonicalSha256': skill.sha256, 'packagedSha256': hashlib.sha256(packaged.encode()).hexdigest()",
                "'skills': skill_provenance}",
                "_json(plugin / 'provenance.json',"):
            with self.subTest(text):
                self.assertEqual(builder.count(text), 1)
        self.assertIn("'skillNaming': {", builder)
        support = at_pinned("build_support.py")  # the wheel's build step: the canonical skill as a byte copy
        for text in (
                'destination = Path(self.build_lib) / "agent_braid" / "tooling_assets"',
                'relative = Path("skills") / f"agent-braid-{name}" / "SKILL.md"',
                "mapping[str(destination / relative)] = str(source / relative)",
                'names = ["analyze",'):
            with self.subTest(text):
                self.assertEqual(support.count(text), 1)
        self.assertEqual(freeze.BUNDLED_SKILL,
                         f"agent_braid/tooling_assets/skills/{freeze.CANONICAL_SKILL_NAME}/SKILL.md")
        self.assertEqual(freeze.SKILL, f"integrations/agent-braid/skills/{freeze.CANONICAL_SKILL_NAME}/SKILL.md")
        for path in MODULES:  # the wheel installs the package under site-packages at the same relative path
            self.assertTrue(path.startswith("agent_braid/") and path.count("/") == 1, path)

    def test_the_pinned_commit_is_here_when_the_clone_is_complete(self):
        """Three tests of this track use the pinned bytes and skip without the freeze commit. A complete clone has
        it (it is an ancestor of develop), so a silent skip there would be a lost check."""
        shallow = subprocess.run(["git", "-C", str(ROOT), "rev-parse", "--is-shallow-repository"],
                                 capture_output=True, text=True)
        if shallow.returncode != 0 or shallow.stdout.strip() != "false":
            self.skipTest("not a complete Git clone")
        self.assertTrue(PINNED_COMMIT_HERE)

    @property
    def real(self) -> dict:
        return freeze.load(ROOT)


class BoundaryTests(unittest.TestCase):
    """REQ-011 / SC-014: the closed SPEC-069 and SPEC-078 freeze records and every path they bind are unchanged."""

    def setUp(self):
        self.closed = freeze.load(ROOT)["closedRecords"]

    def test_frozen_paths_untouched(self):
        self.assertEqual(freeze.boundary_problems(ROOT, self.closed), [])
        paths = freeze.frozen_paths(ROOT)
        for path in ("scripts/spec069_scoring.py", "specs/069-aim-request-authoring/prompts/held-out.json",
                     "specs/078-lightning-heldout-v2/prompts/test.json",
                     "specs/078-lightning-heldout-v2/prompts/v3-test.json", "scripts/spec078_gate0.py"):
            self.assertIn(path, paths)

    def test_only_the_v3_rebound_skill_departs_from_the_v2_freeze(self):
        """The v2 freeze's skill hash was superseded by SPEC-078 T012 and re-frozen in v3, before SPEC-079."""
        v2 = json.loads((ROOT / freeze.SPEC078_FREEZE).read_text("utf-8"))["files"]
        v3 = json.loads((ROOT / freeze.SPEC078_FREEZE_V3).read_text("utf-8"))["files"]
        departed = {path for path, digest in v2.items() if freeze.sha256(ROOT, path) != digest}
        self.assertEqual(departed, {freeze.SKILL})
        self.assertIn(freeze.SKILL, v3)

    def test_the_product_skill_is_not_compared_with_its_spec078_digest_in_the_working_tree(self):
        frozen = freeze.frozen_paths(ROOT)
        self.assertEqual(set(frozen) & set(freeze.PRODUCT), {freeze.SKILL})
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            _copy((*freeze.RECORDS, *frozen), root)
            (root / freeze.SKILL).write_bytes(b"another skill\n")
            self.assertEqual(freeze.boundary_problems(root, self.closed), [])
            (root / freeze.SKILL).unlink()
            self.assertEqual(freeze.boundary_problems(root, self.closed), [])

    def test_negative_control_an_edited_frozen_path_or_record_is_reported(self):
        frozen = freeze.frozen_paths(ROOT)
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            _copy((*freeze.RECORDS, *frozen), root)
            self.assertEqual(freeze.boundary_problems(root, self.closed), [])
            held_out = "specs/069-aim-request-authoring/prompts/held-out.json"
            with (root / held_out).open("a", encoding="utf-8") as handle:
                handle.write(" ")
            self.assertEqual(freeze.boundary_problems(root, self.closed),
                             [f"{held_out} differs from its SPEC-069/078 freeze"])
            shutil.copyfile(ROOT / held_out, root / held_out)
            with (root / freeze.SPEC078_FREEZE_V3).open("a", encoding="utf-8") as handle:
                handle.write(" ")
            self.assertIn(f"{freeze.SPEC078_FREEZE_V3} changed after the SPEC-079 freeze",
                          freeze.boundary_problems(root, self.closed))


if __name__ == "__main__":
    unittest.main()
