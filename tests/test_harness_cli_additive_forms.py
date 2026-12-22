# SPDX-License-Identifier: AGPL-3.0-only
"""SPEC-080 T017 (ADR 0049): the three additive read-only forms of the harness CLI."""
from hashlib import sha256
import json
import os
from pathlib import Path
from unittest.mock import patch

from agent_braid import harness_cli as cli
from agent_braid import harness_journal as journal
from agent_braid.harness_admission import Reservation
from agent_braid.system_one import canonical
from tests.test_harness_cli import EvidenceInventoryTests, Workspace, active_registry, run
from tests.test_harness_journal import NOW, reservation_for
from tests.test_harness_lab import manifest_for


class RunDirectoryStatusTests(Workspace):
    def setUp(self):
        super().setUp()
        self.manifest = manifest_for(b"print('x')\n")
        self.run_dir = self.root / "run"
        (self.run_dir / "journal").mkdir(parents=True, mode=0o700)
        (self.run_dir / "manifest.json").write_bytes(self.manifest.canonical_bytes)
        self.journal = self.run_dir / "journal"

    def start(self, attempt="attempt-1"):
        for previous in sorted(p.name[:-11] for p in self.journal.glob("*.start.json")):
            journal.reconcile_attempt(self.journal, self.manifest, attempt_id=previous, now=NOW)
        number = len(list(self.journal.glob("*.start.json")))
        reservation = Reservation(canonical({**json.loads(reservation_for(self.manifest, rid=f"case-{number}").canonical_bytes),
                                             "admissionSha256": f"{number + 1:064x}"}))
        journal.begin_attempt(self.journal, self.manifest, attempt_id=attempt,
                              reservation=reservation, now=NOW)

    def test_one_attempt_is_read_with_a_self_computed_hash(self):
        self.start()
        before = self.tree()
        code, out = run("status", self.run_dir, "--now", NOW)
        self.assertEqual((code, out["status"]), (0, "ok"), out)
        self.assertEqual(out["manifestTrust"], "self-computed")
        self.assertIs(out["executionAuthorization"], False)
        self.assertEqual((out["record"]["phase"], out["record"]["outcome"]), ("started", "pending"))
        self.assertEqual(out["record"]["manifestSha256"], sha256(self.manifest.canonical_bytes).hexdigest())
        self.assertEqual(self.tree(), before)

    def test_listed_ids_do_not_depend_on_directory_order(self):
        self.start("attempt-b")
        self.start("attempt-a")
        real = os.scandir

        class Reversed(list):
            def __enter__(self):
                return self

            def __exit__(self, *exc):
                return None

        with patch("agent_braid.harness_cli.os.scandir",
                   lambda path: Reversed(sorted(real(path), key=lambda e: e.name, reverse=True))):
            out = self.refused("status", self.run_dir, "--now", NOW, reason="attempt-ambiguous")
        self.assertEqual(out["attemptIds"], ["attempt-a", "attempt-b"])

    def test_zero_or_several_attempts_refuse_listing_the_ids(self):
        out = self.refused("status", self.run_dir, "--now", NOW, reason="attempt-ambiguous")
        self.assertEqual(out["attemptIds"], [])
        self.start("attempt-b")
        self.start("attempt-a")
        out = self.refused("status", self.run_dir, "--now", NOW, reason="attempt-ambiguous")
        self.assertEqual(out["attemptIds"], ["attempt-a", "attempt-b"])

    def test_attempt_id_selects_one(self):
        self.start("attempt-a")
        self.start("attempt-b")
        code, out = run("status", self.run_dir, "--attempt-id", "attempt-b", "--now", NOW)
        self.assertEqual((code, out["record"]["attemptId"], out["manifestTrust"]), (0, "attempt-b", "self-computed"))
        self.refused("status", self.run_dir, "--attempt-id", "attempt-z", "--now", NOW, reason="unknown-attempt")

    def test_missing_manifest_and_missing_journal(self):
        self.start()
        (self.run_dir / "manifest.json").unlink()
        self.refused("status", self.run_dir, "--now", NOW, reason="input-unreadable")
        (self.run_dir / "manifest.json").write_bytes(self.manifest.canonical_bytes)
        os.rename(self.journal, self.run_dir / "moved")
        self.refused("status", self.run_dir, "--now", NOW, reason="input-unreadable")
        self.refused("status", self.run_dir, "--attempt-id", "attempt-1", "--now", NOW, reason="input-unreadable")

    def test_links_and_files_are_never_followed(self):
        self.start()
        manifest = self.run_dir / "manifest.json"
        os.rename(manifest, self.run_dir / "real.json")
        manifest.symlink_to(self.run_dir / "real.json")
        self.refused("status", self.run_dir, "--now", NOW, reason="input-unreadable")
        manifest.unlink()
        os.rename(self.run_dir / "real.json", manifest)
        os.rename(self.journal, self.run_dir / "real-journal")
        self.journal.symlink_to(self.run_dir / "real-journal")
        self.refused("status", self.run_dir, "--now", NOW, reason="unsafe-root")
        self.refused("status", self.run_dir, "--attempt-id", "attempt-1", "--now", NOW, reason="unsafe-root")
        self.journal.unlink()
        self.journal.write_bytes(b"")
        self.refused("status", self.run_dir, "--now", NOW, reason="unsafe-root")

    def test_no_attempt_ids_are_listed_through_a_link(self):
        self.start("attempt-a")
        self.start("attempt-b")
        os.rename(self.journal, self.run_dir / "real-journal")
        self.journal.symlink_to(self.run_dir / "real-journal")
        self.refused("status", self.run_dir, "--now", NOW, reason="unsafe-root")

    def test_a_run_directory_under_a_linked_ancestor_is_read(self):
        self.start()
        (self.root / "link").symlink_to(self.root)
        code, out = run("status", self.root / "link" / "run", "--now", NOW)
        self.assertEqual((code, out["status"]), (0, "ok"))
        self.assertEqual(out["manifestTrust"], "self-computed")

    def test_a_resolver_that_names_another_directory_is_refused(self):
        import shutil
        self.start()
        copy = self.root / "copy"
        shutil.copytree(self.run_dir, copy)
        with patch("agent_braid.harness_cli._descriptor_path", lambda fd, path: str(copy)):
            self.refused("status", self.run_dir, "--now", NOW, reason="unsafe-root")

    def test_a_resolver_that_names_nothing_is_refused(self):
        self.start()
        with patch("agent_braid.harness_cli._descriptor_path", lambda fd, path: str(self.root / "gone")):
            self.refused("status", self.run_dir, "--now", NOW, reason="unsafe-root")

    def test_a_journal_that_is_not_the_one_listed_is_refused(self):
        self.start()
        real, calls = cli._identity, []

        def identity(path):
            calls.append(path)
            return (0, 0) if len(calls) == 2 else real(path)

        with patch("agent_braid.harness_cli._identity", identity):
            self.refused("status", self.run_dir, "--now", NOW, reason="unsafe-root")
        self.assertEqual(len(calls), 2)

    def test_the_manifest_is_read_through_the_checked_directory_descriptor(self):
        self.start()
        real, seen = cli._read, []

        def read(path, dir_fd=None):
            seen.append((Path(path).name, dir_fd is not None))
            return real(path, dir_fd=dir_fd)

        with patch("agent_braid.harness_cli._read", read):
            code, _ = run("status", self.run_dir, "--now", NOW)
        self.assertEqual((code, seen), (0, [("manifest.json", True)]))

    def test_a_run_directory_that_is_a_link_is_refused(self):
        self.start()
        alias = self.root / "alias"
        alias.symlink_to(self.run_dir)
        self.refused("status", alias, "--now", NOW, reason="unsafe-root")

    def test_supplied_hash_with_a_run_directory_is_a_usage_error(self):
        self.start()
        code, out = run("status", self.run_dir, "--sha256", self.manifest.sha256, "--now", NOW)
        self.assertEqual((code, out), (2, ""))

    def test_four_argument_form_is_unchanged_and_still_needs_its_flags(self):
        self.start()
        manifest = self.run_dir / "manifest.json"
        code, out = run("status", self.journal, manifest, "--sha256", self.manifest.sha256,
                        "--attempt-id", "attempt-1", "--now", NOW)
        self.assertEqual((code, out["status"]), (0, "ok"))
        self.assertNotIn("manifestTrust", out)
        for argv in (("status", self.journal, manifest, "--attempt-id", "attempt-1"),
                     ("status", self.journal, manifest, "--sha256", self.manifest.sha256)):
            self.assertEqual(run(*argv), (2, ""))
        # recover-inspect keeps all four arguments required
        self.assertEqual(run("recover-inspect", self.run_dir), (2, ""))


class EvidenceSubdirectoryTests(Workspace):
    spec = EvidenceInventoryTests.spec

    def test_evidence_directory_resolves_to_its_spec(self):
        spec = self.spec()
        before = self.tree()
        code, out = run("evidence", spec / "evidence")
        self.assertEqual((code, out["status"]), (0, "ok"), out)
        self.assertEqual(out["resolvedSpecDir"], "099-demo")
        self.assertEqual(out["specDirectory"], "099-demo")
        self.assertEqual([t["id"] for t in out["tasks"]], ["T001", "T002"])
        self.assertIs(out["executionAuthorization"], False)
        self.assertEqual(self.tree(), before)

    def test_a_normal_spec_directory_is_unchanged(self):
        code, out = run("evidence", self.spec())
        self.assertEqual(code, 0)
        self.assertNotIn("resolvedSpecDir", out)

    def test_subdirectory_without_a_parent_tasks_file_refuses(self):
        spec = self.spec()
        (spec / "tasks.md").unlink()
        self.refused("evidence", spec / "evidence", reason="input-unreadable")

    def test_only_a_directory_named_evidence_resolves(self):
        spec = self.spec()
        (spec / "evidence" / "registration").mkdir(exist_ok=True)
        self.refused("evidence", spec / "evidence" / "registration", reason="input-unreadable")

    def test_a_directory_with_another_name_never_resolves_to_its_parent(self):
        spec = self.spec()
        (spec / "other").mkdir()
        self.refused("evidence", spec / "other", reason="input-unreadable")

    def test_a_directory_named_evidence_with_its_own_tasks_is_not_resolved(self):
        outer = self.root / "outer"
        inner = outer / "evidence"
        (inner / "evidence").mkdir(parents=True)
        (outer / "tasks.md").write_text("- [ ] T009 (R): outer\n")
        (inner / "tasks.md").write_text("- [ ] T001 (R): inner\n")
        code, out = run("evidence", inner)
        self.assertEqual(code, 0)
        self.assertNotIn("resolvedSpecDir", out)
        self.assertEqual([t["id"] for t in out["tasks"]], ["T001"])

    def test_the_resolved_spec_directory_may_not_be_a_link(self):
        spec = self.spec()
        linkspec = self.root / "linkspec"
        linkspec.symlink_to(spec)
        self.refused("evidence", linkspec / "evidence", reason="unsafe-root")

    def test_ancestors_of_the_spec_directory_may_be_links_and_the_parent_is_named_as_given(self):
        spec = self.spec()
        (self.root / "up").symlink_to(self.root)
        code, out = run("evidence", self.root / "up" / "specs" / "099-demo" / "evidence")
        self.assertEqual((code, out["resolvedSpecDir"]), (0, "099-demo"))

    def test_a_parent_reference_in_the_path_is_refused(self):
        spec = self.spec()
        (self.root / "sym").symlink_to(self.root / "specs" / "099-demo" / "evidence")
        self.refused("evidence", self.root / "sym" / ".." / "evidence", reason="unsafe-root")

    def test_a_symlinked_evidence_directory_refuses(self):
        spec = self.spec()
        link = self.root / "evidence"
        link.symlink_to(spec / "evidence")
        self.refused("evidence", link, reason="input-unreadable")


class RegistryNoArgumentTests(Workspace):
    def setUp(self):
        super().setUp()
        self.cwd = self.root / "cwd"
        self.cwd.mkdir()
        previous = os.getcwd()
        os.chdir(self.cwd)
        self.addCleanup(os.chdir, previous)

    def test_none_found_names_the_searched_path(self):
        code, out = run("registry-status")
        self.assertEqual((code, out["status"]), (0, "none-found"))
        self.assertEqual(out["searched"], [str(Path.cwd() / "registry.json")])
        self.assertIs(out["executionAuthorization"], False)
        self.assertEqual(self.tree(self.cwd), [])

    def test_parent_registry_is_not_read(self):
        (self.root / "registry.json").write_bytes(active_registry().to_bytes())
        code, out = run("registry-status")
        self.assertEqual((code, out["status"]), (0, "none-found"))
        self.assertNotIn("sha256", out)

    def test_a_registry_link_in_the_current_directory_is_refused(self):
        real = self.put("real.json", active_registry().to_bytes())
        (self.cwd / "registry.json").symlink_to(real)
        self.refused("registry-status", reason="input-unreadable")

    def test_registry_in_the_current_directory_is_read(self):
        registry = active_registry()
        (self.cwd / "registry.json").write_bytes(registry.to_bytes())
        code, out = run("registry-status")
        self.assertEqual((code, out["status"], out["sha256"]), (0, "ok", registry.sha256))
        self.assertEqual(out["registryFile"], str(Path.cwd() / "registry.json"))
        self.assertIs(out["executionAuthorization"], False)

    def test_invalid_registry_in_cwd_refuses_and_explicit_path_is_unchanged(self):
        (self.cwd / "registry.json").write_bytes(b"{}")
        code, out = run("registry-status")
        self.assertEqual((code, out["status"]), (2, "refused"))
        path = self.put("other.json", active_registry().to_bytes())
        code, out = run("registry-status", path)
        self.assertEqual(code, 0)
        self.assertNotIn("registryFile", out)
        self.assertNotIn("searched", out)
