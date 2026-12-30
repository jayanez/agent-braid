# SPDX-License-Identifier: AGPL-3.0-only
"""The MCP service layer: units by the shared path rule, Git options, eviction, refusals and bad frames."""

from __future__ import annotations

import asyncio
import importlib.util
import io
import json
import os
from pathlib import Path
import select
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock

from agent_braid import git_adapter, plugin_mcp, tooling_mcp
from agent_braid.git_analysis_env import analysis_environment
from agent_braid.git_process import GitExecutionTimeout
from agent_braid.tooling_mcp import (
    INLINE_RESULT_BYTES, MAX_FRAME_BYTES, REFUSED_FRAME_METHOD, ToolingConfig, ToolingService,
    _Artifact, _BoundedInput,
)

ROOT = Path(__file__).resolve().parents[1]
SAMPLE = json.loads((ROOT / "examples/analysis/file-edits.json").read_text())
REDIRECT = "units-cannot-answer-independence"


def units_request(*units):
    return {"unitsRequestVersion": "0.1.0-alpha", "units": [
        {"id": identifier, "effects": [{"kind": kind, "resource": resource} for kind, resource in effects]}
        for identifier, effects in units]}


class ServiceTestCase(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name).resolve()
        self.source, self.results = self.base / "source", self.base / "results"
        self.source.mkdir(), self.results.mkdir()
        self.service = ToolingService(ToolingConfig(self.source, self.results))

    def call(self, kind, request, service=None, cancelled=None):
        return (service or self.service).invoke(
            "analyze-work", {"kind": kind, "request": request}, cancelled or threading.Event())

    def pair(self, left, right, service=None):
        return self.call("units", units_request(("left", [left]), ("right", [right])), service)


def delivered(envelope, identifier=1):
    """The JSON-RPC line a server writes for `envelope`, as both `call_tool` handlers build it."""
    text = tooling_mcp._json_bytes(envelope).decode()
    return json.dumps({"jsonrpc": "2.0", "id": identifier, "result": {
        "content": [{"type": "text", "text": text}], "structuredContent": envelope, "isError": False}},
        ensure_ascii=False, separators=(",", ":")).encode() + b"\n"


class UnitsPathRuleTests(ServiceTestCase):
    def test_a_path_inside_another_is_a_conflict_and_not_a_redirect(self):
        for left, right in ((("write", "src"), ("write", "src/a.py")),
                            (("read", "docs"), ("write", "docs/guide.md")),
                            (("write", "pkg/mod/deep/x.py"), ("delete", "pkg/mod"))):
            with self.subTest(left=left, right=right):
                envelope = self.pair(left, right)
                self.assertEqual(envelope["status"], "ok", envelope["summary"])
                interaction, = envelope["result"]["report"]["interactions"]
                self.assertEqual(interaction["classification"], "conflicting")
                self.assertEqual(envelope["summary"], "analyze-work completed; pairs: 1 conflicting")

    def test_a_pair_the_path_rule_leaves_undecided_stays_unknown(self):
        # Under aim these pairs are unknown too, so the redirect would send the caller for nothing.
        for left, right in ((("write", "notes.md."), ("write", "notes.md")),
                            (("write", "src/[id].py"), ("write", "src/x.py")),
                            (("write", "a%20b.txt"), ("write", "c.txt")),
                            (("write", '"docs/guide.md"'), ("write", "docs/guide.md"))):
            with self.subTest(left=left, right=right):
                envelope = self.pair(left, right)
                self.assertEqual(envelope["status"], "ok", envelope["summary"])
                interaction, = envelope["result"]["report"]["interactions"]
                self.assertEqual(interaction["classification"], "unknown")
                self.assertEqual(envelope["summary"], "analyze-work completed; pairs: 1 unknown")

    def test_units_that_the_rule_decides_disjoint_are_still_redirected(self):
        for left, right in ((("write", "src/a.py"), ("write", "src/b.py")),
                            (("read", "docs"), ("read", "docs/guide.md")),
                            (("write", "srcs/a.py"), ("write", "src"))):
            with self.subTest(left=left, right=right):
                envelope = self.pair(left, right)
                self.assertEqual(envelope["status"], "refused")
                self.assertIn(REDIRECT, envelope["summary"])
                self.assertIn("constructedRequest", envelope["result"])

    def test_an_effect_the_analyzer_never_calls_independent_stays_unknown(self):
        """Under aim with complete coverage these pairs are unknown, so the redirect would be for nothing."""
        kinds = sorted(tooling_mcp.analysis.EXTERNAL_OR_TRANSFORMING - {"unknown"})
        self.assertEqual(kinds, ["call", "delete", "deploy", "emit", "transform"])
        for kind in kinds:
            for left, right in ((("write", "src/a.py"), (kind, "lib/a.py")), ((kind, "lib/a.py"), ("read", "src/a.py")),
                                ((kind, "api/x"), (kind, "api/y"))):
                with self.subTest(left=left, right=right):
                    envelope = self.pair(left, right)
                    self.assertEqual(envelope["status"], "ok", envelope["summary"])
                    self.assertEqual(envelope["summary"], "analyze-work completed; pairs: 1 unknown")
                    whole = json.loads(self.service.artifacts[envelope["evidenceRefs"][0]["artifactId"]].data)
                    for operation in whole["constructedRequest"]["operations"]:
                        operation["effects"]["coverage"]["status"] = "complete"
                    under_aim, = self.call("aim", whole["constructedRequest"])["result"]["report"]["interactions"]
                    self.assertEqual(under_aim["classification"], "unknown")

    def test_units_are_redirected_only_when_aim_could_call_some_pair_independent(self):
        """One plain unit beside such effects has no pair that `aim` could decide; two plain units have one."""
        one_plain = self.call("units", units_request(
            ("a", [("write", "a.py")]), ("b", [("emit", "events/b")]), ("c", [("read", "c.py"), ("call", "api/c")])))
        self.assertEqual(one_plain["summary"], "analyze-work completed; pairs: 3 unknown")
        two_plain = self.call("units", units_request(
            ("a", [("write", "a.py")]), ("b", [("write", "b.py")]), ("c", [("read", "c.py"), ("emit", "events/c")])))
        self.assertEqual(two_plain["status"], "refused")
        self.assertIn(REDIRECT, two_plain["summary"])
        constructed = two_plain["result"]["constructedRequest"]
        for operation in constructed["operations"]:
            operation["effects"]["coverage"]["status"] = "complete"
        under_aim = self.call("aim", constructed)["result"]["report"]["summary"]["classifications"]
        self.assertEqual((under_aim["independent-candidate"], under_aim["unknown"]), (1, 2))

    def test_the_decision_is_the_analyzers_for_every_pair(self):
        """Redirected exactly when the analyzer's rule finds no conflict and no doubt in any pair."""
        paths = ["src", "src/a.py", "src/b.py", "SRC/a.py", "docs", "docs/g.md", "docs/g.md.", "x*.py", "x1.py"]
        for left in paths:
            for right in paths:
                if left.casefold() == right.casefold():
                    continue  # units refuses resources that differ only by letter case
                envelope = self.pair(("write", left), ("write", right))
                decision, cause = tooling_mcp.analysis.footprint_overlaps(
                    {f"repo://{'0' * 32}/{left}": {"write"}}, {f"repo://{'0' * 32}/{right}": {"write"}})[1:]
                with self.subTest(left=left, right=right):
                    self.assertEqual(envelope["status"] == "refused", not decision and not cause, envelope["summary"])

    def test_each_surface_names_the_analyze_skill_as_it_packages_it(self):
        plugin = plugin_mcp.WorkspaceService("ws", self.service.config)
        portable = self.pair(("write", "a.py"), ("write", "b.py"))["summary"]
        packaged = self.pair(("write", "a.py"), ("write", "b.py"), plugin)["summary"]
        self.assertIn("agent-braid-analyze skill", portable)
        self.assertIn("in the analyze skill", packaged)
        self.assertNotIn("agent-braid-analyze", packaged)
        self.assertEqual(packaged, portable.replace("agent-braid-analyze", "analyze"))


class UnitsResultSizeTests(ServiceTestCase):
    SHAPES = {"short names": ("u{:02d}", "docs/shared.md"),
              "long ids": ("unit-{:02d}-" + "n" * 40, "docs/shared.md"),
              "long ids and paths": ("unit-{:02d}-" + "n" * 200, "docs/" + "p" * 200 + ".md"),
              "not ASCII": ("unidad-{:02d}-" + "\u00f1" * 40, "docs/gu\u00eda-\u4e2d\u6587.md")}

    def many(self, count, identifier="unit-{:02d}-" + "n" * 40, shared="docs/shared.md"):
        return units_request(*((identifier.format(index), [("write", f"src/module_{index}/file.py"), ("write", shared)])
                               for index in range(count)))

    def whole(self, envelope, service=None):
        return json.loads((service or self.service).artifacts[envelope["evidenceRefs"][0]["artifactId"]].data)

    def test_the_constructed_request_is_always_a_reference(self):
        envelope = self.pair(("write", "src"), ("write", "src/a.py"))
        result, reference = envelope["result"], envelope["evidenceRefs"][0]
        self.assertEqual(sorted(result), ["constructedRequest", "provenance", "report"])
        self.assertEqual(result["constructedRequest"]["type"], "evidence-artifact-reference")
        self.assertEqual((result["constructedRequest"]["uri"], result["constructedRequest"]["sha256"]),
                         (reference["uri"], reference["sha256"]))
        whole = self.whole(envelope)
        self.assertEqual((whole["report"], whole["provenance"]), (result["report"], result["provenance"]))
        self.assertEqual(len(whole["constructedRequest"]["operations"]), 2)
        self.assertEqual(self.call("aim", whole["constructedRequest"])["result"]["report"]["interactions"],
                         result["report"]["interactions"])

    def test_the_delivered_reply_stays_under_the_inline_limit_up_to_32_units(self):
        """The reply carries the envelope as text and as structured content: both count."""
        plugin = plugin_mcp.WorkspaceService("0" * 32, self.service.config)
        inline = set()
        for label, (identifier, shared) in self.SHAPES.items():
            for count in (2, 8, 16, 20, 22, 23, 24, 28, 32):
                for service in (self.service, plugin):
                    with self.subTest(label, count=count, plugin=service is plugin):
                        envelope = self.call("units", self.many(count, identifier, shared), service)
                        self.assertEqual(envelope["status"], "ok", envelope["summary"])
                        pairs = count * (count - 1) // 2
                        self.assertEqual(envelope["summary"], f"analyze-work completed; pairs: {pairs} conflicting")
                        if service is plugin:  # what the router adds to the envelope of a workspace
                            envelope = dict(envelope, schemaVersion=plugin_mcp.SCHEMA, workspaceId="0" * 32)
                        self.assertLess(len(delivered(envelope, "i" * 128)), INLINE_RESULT_BYTES)
                        result = envelope["result"]
                        if result.get("type") == "evidence-artifact-reference":
                            self.assertEqual(len(self.whole(envelope, service)["report"]["interactions"]), pairs)
                        else:
                            inline.add(count)
                            self.assertEqual(len(result["report"]["interactions"]), pairs)
                            self.assertEqual(result["constructedRequest"]["type"], "evidence-artifact-reference")
        self.assertIn(20, inline)     # a report that fits is still read without a second call
        self.assertNotIn(32, inline)  # 496 pairs do not fit twice in 256 KiB

    def test_the_limit_is_on_the_delivered_bytes_and_not_on_the_result(self):
        """Mutant control: the largest inline reply is more than half the limit as a result counted once."""
        sizes = {}
        for count in range(16, 33):
            envelope = self.call("units", self.many(count))
            if envelope["result"].get("type") != "evidence-artifact-reference":
                sizes[count] = (len(tooling_mcp._json_bytes(envelope["result"])), len(delivered(envelope)))
        result, reply = sizes[max(sizes)]
        self.assertLess(result, INLINE_RESULT_BYTES // 2)
        self.assertGreater(reply, INLINE_RESULT_BYTES * 3 // 4)
        self.assertLess(max(sizes), 32)

    def test_at_the_limit_the_reply_is_still_under_it(self):
        """Two units that share one long path: each character more adds a few bytes to the reply."""
        def reply(length):
            envelope = self.pair(("write", "d/" + "p" * length), ("write", "d/" + "p" * length))
            self.assertEqual(envelope["status"], "ok", envelope["summary"])
            return "report" in envelope["result"], len(delivered(envelope, "i" * 128))

        low, high = 1_000, 60_000
        self.assertEqual((reply(low)[0], reply(high)[0]), (True, False))
        while high - low > 1:  # the longest path whose report is still inline
            middle = (low + high) // 2
            low, high = (middle, high) if reply(middle)[0] else (low, middle)
        sizes = [reply(length) for length in range(low - 150, low + 3)]
        self.assertEqual([inline for inline, _ in sizes], [True] * 151 + [False] * 2)
        largest = max(size for inline, size in sizes if inline)
        self.assertLess(largest, INLINE_RESULT_BYTES)
        self.assertGreater(largest, INLINE_RESULT_BYTES - 2 * tooling_mcp.REPLY_MARGIN_BYTES)  # and not far under it
        self.assertLess(max(size for inline, size in sizes if not inline), 8 * 1024)

    def test_the_shadow_recorder_still_gets_the_constructed_request(self):
        """The result carries a reference in its place, so the request reaches the recorder from the call."""
        from agent_braid import system_one_shadow
        service = ToolingService(ToolingConfig(self.source, self.results, system_one="shadow"))
        with mock.patch.object(system_one_shadow, "submit") as submit:
            envelope = self.pair(("write", "src"), ("write", "src/a.py"), service)
            refused = self.pair(("write", "a.py"), ("write", "b.py"), service)
            self.call("aim", SAMPLE, service)
        self.assertEqual((envelope["status"], refused["status"]), ("ok", "refused"))
        (units_call, aim_call) = submit.call_args_list  # the refusal records nothing
        name, kind, source, request, _root = units_call.args
        self.assertEqual((name, kind), ("analyze-work", "units"))
        self.assertEqual(source, envelope["result"]["report"])
        self.assertEqual(request, self.whole(envelope, service)["constructedRequest"])
        self.assertEqual((aim_call.args[1], aim_call.args[3]), ("aim", SAMPLE))
        self.assertEqual(vars(service.call).get("constructed"), None)

    def test_the_summary_and_the_result_of_the_other_kinds_are_unchanged(self):
        envelope = self.call("aim", SAMPLE)
        self.assertEqual(envelope["summary"], "analyze-work completed with a valid core result")
        self.assertEqual(sorted(envelope["result"]), ["provenance", "report"])


class GitToolTests(ServiceTestCase):
    def setUp(self):
        super().setUp()
        self.env = {"PATH": os.environ.get("PATH", os.defpath), "HOME": str(self.base), "LC_ALL": "C",
                    "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1",
                    "GIT_AUTHOR_NAME": "Test", "GIT_AUTHOR_EMAIL": "test@example.invalid",
                    "GIT_COMMITTER_NAME": "Test", "GIT_COMMITTER_EMAIL": "test@example.invalid"}
        self.git("init", "-q", "-b", "main")
        self.commit("base", {"x.txt": "1\n", "z.txt": "1\n"})
        self.git("switch", "-q", "-c", "a")
        self.commit("a", {"x.txt": "a\n"})
        self.git("switch", "-q", "main")
        self.git("switch", "-q", "-c", "c")
        self.commit("c", {"z.txt": "c\n"})
        self.git("switch", "-q", "main")
        self.commit("base moves", {"x.txt": "moved\n"})
        self.git("switch", "-q", "-c", "b")
        self.commit("b", {"y.txt": "b\n"})
        self.git("switch", "-q", "main")

    def git(self, *arguments):
        subprocess.run(["git", "-C", str(self.source), *arguments], check=True, capture_output=True, env=self.env)

    def commit(self, message, files):
        for name, text in files.items():
            (self.source / name).write_text(text, encoding="utf-8")
        self.git("add", "-A")
        self.git("commit", "-q", "-m", message)

    def request(self, left="a", right="b", **changes):
        def operation(name, source):
            return {"instanceId": name, "attemptId": name + "-1", "dependencies": [], "uncertainPaths": [],
                    "source": source if isinstance(source, dict) else {"kind": "commit", "revision": source}}
        return {"gitAnalysisRequestVersion": "0.1.0-alpha", "repository": str(self.source), "baseRevision": "main",
                "operations": [operation("left", left), operation("right", right)], **changes}

    def test_a_source_behind_a_moved_base_is_analyzed_and_never_independent_when_the_base_changed_its_files(self):
        envelope = self.call("git", self.request())
        self.assertEqual(envelope["status"], "ok", envelope["summary"])
        interaction, = envelope["result"]["report"]["interactions"]
        self.assertNotEqual(interaction["classification"], "independent-candidate")
        self.assertEqual(interaction["textualMerge"], {"status": "conflict"})
        provenance = envelope["result"]["provenance"]
        self.assertEqual(provenance["textualMerge"], [{"left": "left", "right": "right", "status": "conflict"}])
        left, right = provenance["operations"]
        self.assertNotEqual(left["mergeBase"], provenance["baseCommit"])
        self.assertEqual(left["baseTextualMerge"], {"status": "conflict"})
        self.assertEqual(right["mergeBase"], provenance["baseCommit"])

    def test_a_clean_textual_merge_is_reported_beside_the_classification(self):
        envelope = self.call("git", self.request(left="c"))
        self.assertEqual(envelope["status"], "ok", envelope["summary"])
        interaction, = envelope["result"]["report"]["interactions"]
        self.assertEqual(interaction["textualMerge"], {"status": "clean"})
        self.assertEqual(envelope["result"]["provenance"]["operations"][0]["baseTextualMerge"], {"status": "clean"})

    def test_the_adapter_gets_both_options_and_the_cancellation_of_the_call(self):
        seen = {}

        def adapter(request, **options):
            seen.update(options)
            return {"interactions": []}, {}

        cancelled = threading.Event()
        with mock.patch.object(git_adapter, "analyze_git_with_provenance", adapter):
            self.assertEqual(self.call("git", self.request(), cancelled=cancelled)["status"], "ok")
        self.assertIs(seen["budget"].cancel_event, cancelled)
        self.assertEqual((seen["allow_moved_base"], seen["textual_merge"]), (True, True))
        self.assertNotIn("env", seen)  # the adapter builds the analysis environment itself
        self.assertLess(seen["budget"].wall_seconds, tooling_mcp.CALL_TIMEOUT_SECONDS)
        self.assertFalse(seen["budget"].temp_root.exists())

    def test_a_cancelled_call_stops_at_the_next_git_command(self):
        cancelled = threading.Event()
        original = git_adapter._repo_root

        def cancel_then_continue(*arguments, **options):
            cancelled.set()
            return original(*arguments, **options)

        started = time.monotonic()
        with mock.patch.object(git_adapter, "_repo_root", cancel_then_continue):
            envelope = self.call("git", self.request(), cancelled=cancelled)
        self.assertLess(time.monotonic() - started, 2)
        self.assertEqual(envelope["status"], "unknown")
        self.assertEqual(envelope["summary"],
                         "analyze-work unknown: Git observation failed (cancelled); no relationship was determined")
        self.assertEqual((self.service.active_calls, self.service.reserved_bytes), (0, 0))

    def test_an_infrastructure_failure_says_that_the_observation_failed(self):
        def timeout(request, **options):
            raise GitExecutionTimeout("end-to-end Git budget exceeded (300 seconds) in /a/host/path")

        with mock.patch.object(git_adapter, "analyze_git_with_provenance", timeout):
            envelope = self.call("git", self.request())
        self.assertEqual(envelope["status"], "unknown")
        self.assertEqual(envelope["summary"],
                         "analyze-work unknown: Git observation failed (timeout); no relationship was determined")

    def test_a_mistyped_revision_is_refused_with_its_pointer(self):
        envelope = self.call("git", self.request(left="no-such-branch"))
        self.assertEqual(envelope["status"], "refused")
        self.assertIn("revision not found at /operations/0/source/revision", envelope["summary"])
        self.assertNotIn("no-such-branch", envelope["summary"])

    def test_a_path_refusal_names_the_field_and_what_it_accepts(self):
        outside = self.call("git", self.request(repository=str(self.base)))
        missing = self.call("git", self.request(repository=str(self.base / "absent")))
        self.assertEqual(outside["status"], "refused")
        self.assertEqual(outside["summary"], missing["summary"])  # the answer does not say whether it exists
        self.assertIn(" at /repository; expected the configured source root (sourceRoot in plugin-status)",
                      outside["summary"])
        worktree = self.call("git", self.request(right={"kind": "worktree", "path": str(self.base)}))
        self.assertEqual(worktree["status"], "refused")
        self.assertIn(" at /operations/1/source/path; expected the source root or a registered worktree root "
                      "(worktreeRoots in plugin-status)", worktree["summary"])
        for envelope in (outside, worktree):
            self.assertNotIn(str(self.base), envelope["summary"])

    def test_a_root_whose_git_file_names_another_repository_is_refused_before_git_starts(self):
        """The registered source root, or a registered worktree root, can become such a pointer after it was registered."""
        private = self.base / "private"
        subprocess.run(["git", "init", "-q", "-b", "main", str(private)], check=True, capture_output=True, env=self.env)
        for name in ("main", "side"):
            (private / f"payroll-{name}.txt").write_text(name)
            subprocess.run(["git", "-C", str(private), "add", "-A"], check=True, capture_output=True, env=self.env)
            subprocess.run(["git", "-C", str(private), "commit", "-q", "-m", name], check=True, capture_output=True,
                           env=self.env)
            subprocess.run(["git", "-C", str(private), "branch", "-f", "a" if name == "main" else "b"], check=True,
                           capture_output=True, env=self.env)
        pointer, results = self.base / "pointer", self.base / "pointer-results"
        pointer.mkdir(), results.mkdir()
        (pointer / ".git").write_text(f"gitdir: {private}/.git\n")
        with mock.patch.object(git_adapter, "analyze_git_with_provenance") as analyzed:
            as_source = self.call("git", {**self.request(), "repository": str(pointer)},
                                  ToolingService(ToolingConfig(pointer, results)))
            as_worktree = self.call("git", self.request(right={"kind": "worktree", "path": str(pointer)}),
                                    ToolingService(ToolingConfig(self.source, self.results, worktree_roots=(pointer,))))
        analyzed.assert_not_called()
        for envelope, field in ((as_source, "/repository"), (as_worktree, "/operations/1/source/path")):
            self.assertEqual(envelope["status"], "refused")
            self.assertIn(f"names a Git directory that does not name it back, so it may belong to another repository at "
                          f"{field}; expected a checkout whose Git data is its own", envelope["summary"])
            self.assertNotIn("payroll", json.dumps(envelope))
            self.assertNotIn(str(self.base), envelope["summary"])
        # The two older tools read the same root, so they ask the same first.
        for tool, more in (("analyze", {}), ("prepare", {"runDirectory": str(results / "run")})):
            service = ToolingService(ToolingConfig(pointer, results))
            with self.subTest(tool=tool), mock.patch.object(service.runtime, "invoke") as started:
                envelope = service.invoke(tool, {"request": {**self.request(), "repository": str(pointer)}, **more},
                                          threading.Event())
                started.assert_not_called()
                self.assertEqual(envelope["status"], "refused")
                self.assertIn("at /repository; expected a checkout whose Git data is its own", envelope["summary"])
                self.assertNotIn(str(self.base), envelope["summary"])
                for request in ([], None, "text", 1, {}):  # refused by the runtime with its own reason
                    refused = ToolingService(ToolingConfig(pointer, results)).invoke(
                        tool, {"request": request, **more}, threading.Event())
                    self.assertEqual(refused["status"], "refused", request)
        # The root became a link to the other repository, or its configuration names another working tree.
        service = ToolingService(ToolingConfig(self.source, self.results))
        config = self.source / ".git" / "config"
        before = config.read_text()
        config.write_text(f"{before}[core]\n\tworktree = {private}\n")
        with mock.patch.object(service.runtime, "invoke") as started:
            envelope = service.invoke("analyze", {"request": self.request()}, threading.Event())
        started.assert_not_called()
        self.assertIn("Git reads another working tree", envelope["summary"])
        config.write_text(before)
        self.source.rename(self.base / "moved")
        self.source.symlink_to(private)
        with mock.patch.object(service.runtime, "invoke") as started:
            envelope = service.invoke("analyze", {"request": self.request()}, threading.Event())
        started.assert_not_called()
        self.assertEqual(envelope["status"], "refused")
        self.assertIn("at /repository", envelope["summary"])

    def test_a_git_directory_that_is_exchanged_during_the_commands_gives_no_answer(self):
        """Another process puts the `.git` of a repository that is not registered in place, for each command after the
        place check, and takes it away again: every look at the files finds the right one."""
        private = self.base / "private"
        subprocess.run(["git", "clone", "-q", "--no-local", str(self.source), str(private)], check=True, capture_output=True,
                       env=self.env)
        for name in ("a", "b"):
            subprocess.run(["git", "-C", str(private), "checkout", "-q", "-B", name, "origin/main"], check=True,
                           capture_output=True, env=self.env)
            (private / f"payroll-{name}.txt").write_text(name)
            subprocess.run(["git", "-C", str(private), "add", "-A"], check=True, capture_output=True, env=self.env)
            subprocess.run(["git", "-C", str(private), "commit", "-q", "-m", name], check=True, capture_output=True, env=self.env)
        ids = [subprocess.run(["git", "-C", str(private), "rev-parse", name], check=True, capture_output=True, text=True,
                              env=self.env).stdout.strip() for name in ("a", "b")]
        tools, entry, away = self.base / "tools", self.source / ".git", self.base / "away"
        tools.mkdir()
        script = tools / "git"
        real = shutil.which("git")
        for put in (f"ln -s {private}/.git {entry}", f"echo 'gitdir: {private}/.git' > {entry}"):
            script.write_text(f'#!/bin/sh\ncase "$*" in *--show-toplevel\\ --git-common-dir|*version) exec {real} "$@";; esac\n'
                              f'mv {entry} {away}; {put}\n{real} "$@"; code=$?\nrm {entry}; mv {away} {entry}; exit $code\n')
            script.chmod(0o755)
            for revision in ("b", "payroll", "HEAD~40"):  # an error of Git about the other repository is an answer too
                with self.subTest(put=put.split()[0], revision=revision), \
                        mock.patch.dict(os.environ, {"PATH": f"{tools}{os.pathsep}{os.environ['PATH']}"}):
                    envelope = self.call("git", self.request(right=revision))
                text = json.dumps(envelope)
                self.assertEqual(envelope["status"], "unknown", envelope["summary"])
                self.assertIn("may have been exchanged", envelope["summary"])
                self.assertIsNone(envelope["result"])
                for foreign in ("payroll-", str(self.base), *ids):
                    self.assertNotIn(foreign, text)
            # The two older tools give what the runtime returns or raises only after the same check.
            for effect in ({"return_value": {"id": ids[0]}}, {"side_effect": git_adapter.InvalidGitAnalysis(ids[0])}):
                service = ToolingService(ToolingConfig(self.source, self.results))

                def invoke(*_args, effect=effect):
                    subprocess.run([str(script), "-C", str(self.source), "rev-parse", "a"], check=True, capture_output=True,
                                   env=self.env)
                    return mock.Mock(**effect)()
                with mock.patch.object(service.runtime, "invoke", side_effect=invoke):
                    envelope = service.invoke("analyze", {"request": self.request()}, threading.Event())
                self.assertIn("may have been exchanged", envelope["summary"])
                self.assertNotIn(ids[0], json.dumps(envelope))
        self.assertEqual(self.call("git", self.request())["status"], "ok")

    def during_the_analysis(self, *steps):
        """Do one step after each analysis, before its last look at the place; the list has one entry for each analysis."""
        real, done = git_adapter.analyze_git_with_provenance, []

        def analyze(*args, **options):
            try:
                return real(*args, **options)
            finally:
                done.append(None)
                steps[len(done) - 1]()
        return mock.patch.object(git_adapter, "analyze_git_with_provenance", analyze), done

    def test_a_new_file_in_a_checkout_directly_in_the_temporary_directory_is_no_exchange(self):
        """The directories that the call makes for itself are not beside the checkout."""
        write, done = self.during_the_analysis(lambda: (self.source / "built.txt").write_text("new"))
        with mock.patch.object(tempfile, "tempdir", str(self.base)), write:
            envelope = self.call("git", self.request(right={"kind": "worktree", "path": str(self.source)}))
        self.assertEqual((envelope["status"], len(done)), ("ok", 1), envelope["summary"])
        self.assertEqual(envelope["result"]["provenance"]["operations"][0]["baseTextualMerge"]["status"], "conflict")

    def test_an_analysis_during_two_ordinary_writes_is_done_once_more(self):
        def write(name):
            (self.source / name).write_text("new")
            (self.base / f"beside-{name}").mkdir()

        def replace():
            self.source.rename(self.base / "away")
            shutil.copytree(self.base / "away", self.source, symlinks=True)
        expected = self.call("git", self.request())
        for name, steps, status in (("settled", (lambda: write("1"), lambda: None), "ok"),
                                    ("again", (lambda: write("2"), lambda: write("3")), "unknown"),
                                    ("another checkout", (replace,), "unknown")):
            writes, done = self.during_the_analysis(*steps)
            with self.subTest(name), writes:
                envelope = self.call("git", self.request())
                self.assertEqual((envelope["status"], len(done)), (status, len(steps)), envelope["summary"])
                self.assertEqual(envelope["result"], expected["result"] if status == "ok" else None)
                if status != "ok":
                    self.assertIn("may have been exchanged", envelope["summary"])
        # No second time when half of the time of the call is over, or when the call was cancelled.
        writes, done = self.during_the_analysis(lambda: (write("4"), time.sleep(0.01)))
        with mock.patch.object(tooling_mcp, "GIT_WALL_SECONDS", 30.0), writes, \
                mock.patch.object(tooling_mcp.time, "monotonic", side_effect=lambda real=time.monotonic: real() + 16 * bool(done)):
            self.assertEqual(self.call("git", self.request())["status"], "unknown")
        self.assertEqual(len(done), 1)
        cancelled = threading.Event()
        writes, done = self.during_the_analysis(lambda: (write("5"), cancelled.set()))
        with writes:
            self.assertNotEqual(self.call("git", self.request(), cancelled=cancelled)["status"], "ok")
        self.assertEqual(len(done), 1)

    def test_a_root_whose_own_git_directory_borrows_refs_or_objects_is_refused(self):
        """A real `.git` directory can read another repository too: through borrowed objects or a link below `refs`."""
        donor = self.base / "donor"
        subprocess.run(["git", "init", "-q", "-b", "main", str(donor)], check=True, capture_output=True, env=self.env)
        (donor / "payroll-names.txt").write_text("x")
        subprocess.run(["git", "-C", str(donor), "add", "-A"], check=True, capture_output=True, env=self.env)
        subprocess.run(["git", "-C", str(donor), "commit", "-q", "-m", "one"], check=True, capture_output=True, env=self.env)
        tip = subprocess.run(["git", "-C", str(donor), "rev-parse", "HEAD"], check=True, capture_output=True,
                             env=self.env).stdout.decode().strip()

        def prepared(name):
            root = self.base / name
            subprocess.run(["git", "init", "-q", "-b", "main", str(root)], check=True, capture_output=True, env=self.env)
            subprocess.run(["git", "-C", str(root), "commit", "-q", "--allow-empty", "-m", "first"], check=True,
                           capture_output=True, env=self.env)
            (root / ".git" / "objects" / "info").mkdir(exist_ok=True)
            (root / ".git" / "objects" / "info" / "alternates").write_text(f"{donor}/.git/objects\n")
            return root

        objects = prepared("objects")
        (objects / ".git" / "refs" / "heads" / "b").write_text(tip + "\n")
        refs = prepared("refs")
        shutil.rmtree(refs / ".git" / "refs" / "heads")
        (refs / ".git" / "refs" / "heads").symlink_to(donor / ".git" / "refs" / "heads")
        cases = ((objects, "main", "b", "borrows the objects of another place"),
                 (refs, "main", "main", "borrows the objects of another place"))
        for root, base, right, reason in cases:
            results = self.base / f"results-{root.name}"
            results.mkdir()
            request = {**self.request("main", right), "repository": str(root), "baseRevision": base}
            with self.subTest(root=root.name), mock.patch.object(git_adapter, "analyze_git_with_provenance") as analyzed:
                envelope = self.call("git", request, ToolingService(ToolingConfig(root, results)))
                analyzed.assert_not_called()
                self.assertEqual(envelope["status"], "refused")
                self.assertIn(f"{reason} (objects/info/alternates) at /repository", envelope["summary"])
                self.assertNotIn("payroll", json.dumps(envelope))
                self.assertNotIn(str(self.base), envelope["summary"])
        # The link alone, with objects that the directory copied: still not its own refs.
        (refs / ".git" / "objects" / "info" / "alternates").unlink()
        envelope = self.call("git", {**self.request("main", "main"), "repository": str(refs)},
                             ToolingService(ToolingConfig(refs, self.base / "results-refs")))
        self.assertEqual(envelope["status"], "refused")
        self.assertIn("holds links to the Git data of another place at /repository", envelope["summary"])

    def test_a_configuration_that_names_another_repository_is_refused(self):
        private = self.base / "private"
        subprocess.run(["git", "clone", "-q", "--no-local", str(self.source), str(private)], check=True,
                       capture_output=True, env=self.env)
        linked = self.base / "linked"
        self.git("worktree", "add", "-q", "--detach", str(linked), "a")
        config = self.source / ".git" / "config"
        before = config.read_text()
        for text, reason in ((f"[core] worktree = {private}", "Git reads another working tree"),
                             (f"[extensions] refStorage = files://{private}/.git", "reads the refs of another place")):
            config.write_text(f"{before}{text}\n")
            with self.subTest(text), mock.patch.object(git_adapter, "analyze_git_with_provenance") as analyzed:
                envelope = self.call("git", self.request())
                analyzed.assert_not_called()
                self.assertEqual(envelope["status"], "refused")
                self.assertIn(reason, envelope["summary"])
                self.assertNotIn(str(self.base), envelope["summary"])
        config.write_text(before)
        # Git is asked under the environment and the budget of the analysis.
        with mock.patch.object(git_adapter, "_git", wraps=git_adapter._git) as asked:
            self.assertEqual(self.call("git", self.request())["status"], "ok")
        first = asked.call_args_list[0]
        self.assertEqual(first.args, (self.source, "rev-parse", "--show-toplevel", "--git-common-dir"))
        self.assertEqual(first.kwargs["env"], analysis_environment())
        self.assertIsNotNone(first.kwargs["budget"].cancel_event)
        # An empty `.git` directory below another repository: Git goes on to that one.
        inside, results = private / "inside", self.base / "inside-results"
        (inside / ".git").mkdir(parents=True), results.mkdir()
        envelope = self.call("git", {**self.request(), "repository": str(inside)},
                             ToolingService(ToolingConfig(inside, results)))
        self.assertEqual(envelope["status"], "refused")
        self.assertIn("reads another working tree or other Git data there than its own at /repository", envelope["summary"])
        # A Git directory of its own that names the root, and shares the data of the other repository.
        evil, results = self.base / "evil", self.base / "evil-results"
        (evil / "data").mkdir(parents=True), results.mkdir()
        (evil / ".git").write_text("gitdir: data\n")
        (evil / "data" / "HEAD").write_text("ref: refs/heads/main\n")
        (evil / "data" / "config").write_text(f"[core]\n\tworktree = {evil}\n")
        (evil / "data" / "commondir").write_text(f"{private}/.git\n")
        envelope = self.call("git", {**self.request(), "repository": str(evil)}, ToolingService(ToolingConfig(evil, results)))
        self.assertEqual(envelope["status"], "refused")
        self.assertIn("does not name it back", envelope["summary"])
        self.git("config", "extensions.worktreeConfig", "true")
        (self.source / ".git" / "worktrees" / "linked" / "config.worktree").write_text(f"[core]\n\tworktree = {private}\n")
        service = ToolingService(ToolingConfig(self.source, self.results, worktree_roots=(linked,)))
        envelope = self.call("git", self.request(left={"kind": "worktree", "path": str(linked)}), service)
        self.assertEqual(envelope["status"], "refused")
        self.assertIn("than its own at /operations/0/source/path", envelope["summary"])
        with self.assertRaisesRegex(git_adapter.InvalidGitAnalysis, "working tree of another repository"):
            git_adapter._repo_root(linked, ask_place=False)

    def test_a_linked_worktree_and_a_submodule_are_still_analyzed(self):
        linked = self.base / "linked"
        self.git("worktree", "add", "-q", "--detach", str(linked), "a")
        library = self.base / "library"
        subprocess.run(["git", "init", "-q", "-b", "main", str(library)], check=True, capture_output=True, env=self.env)
        subprocess.run(["git", "-C", str(library), "commit", "-q", "--allow-empty", "-m", "first"], check=True,
                       capture_output=True, env=self.env)
        self.git("-c", "protocol.file.allow=always", "submodule", "--quiet", "add", str(library), "module")
        self.git("commit", "-q", "-m", "module")
        service = ToolingService(ToolingConfig(self.source, self.results, worktree_roots=(linked,)))
        envelope = self.call("git", self.request(left={"kind": "worktree", "path": str(linked)}), service)
        self.assertEqual(envelope["status"], "ok", envelope["summary"])
        # A linked worktree and a submodule as the registered root itself, as a registry from before can hold them.
        for root in (linked, self.source / "module"):
            results = self.base / f"results-{root.name}"
            results.mkdir()
            request = {**self.request({"kind": "worktree", "path": str(root)}, "HEAD"), "repository": str(root),
                       "baseRevision": "HEAD"}
            envelope = self.call("git", request, ToolingService(ToolingConfig(root, results)))
            self.assertEqual(envelope["status"], "ok", envelope["summary"])


class RefusalTextTests(ServiceTestCase):
    def test_an_unsupported_kind_lists_the_kinds(self):
        envelope = self.call("zzz", SAMPLE)
        self.assertEqual(envelope["status"], "refused")
        self.assertIn("expected kind to be one of aim, git, units", envelope["summary"])
        self.assertNotIn("zzz", envelope["summary"])

    def test_wrong_arguments_list_the_declared_ones_and_echo_none(self):
        missing = self.service.invoke("analyze-work", {"kind": "aim"}, threading.Event())
        self.assertIn("expected the arguments kind, request", missing["summary"])
        extra = self.service.invoke("prepare", {"request": {}, "secretName": 1}, threading.Event())
        self.assertIn("expected the arguments request, runDirectory and optionally mode", extra["summary"])
        self.assertNotIn("secretName", extra["summary"])


class EvictionTests(ServiceTestCase):
    def seed(self, artifact_id, operation, run_id="run-seeded", size=16):
        data = b"x" * size
        self.service._store(_Artifact(
            artifact_id, run_id, data, "application/json", tooling_mcp._digest_bytes(data), size, operation, 0))

    def test_two_hundred_calls_on_one_service_are_all_answered(self):
        envelopes = [self.call("aim", SAMPLE) for _ in range(200)]
        self.assertEqual({envelope["status"] for envelope in envelopes}, {"ok"})
        self.assertLessEqual(len(self.service.artifacts), tooling_mcp.MAX_INVENTORY_ARTIFACTS)
        newest = envelopes[-1]["evidenceRefs"][0]
        self.assertIn(newest["artifactId"], self.service.artifacts)
        self.assertEqual(json.loads(self.service.read_resource(newest["uri"])[1])["sha256"], newest["sha256"])

    def test_evidence_that_was_evicted_says_so_when_it_is_read(self):
        with mock.patch.object(tooling_mcp, "MAX_INVENTORY_ARTIFACTS", 2):
            first, second, third = (self.call("aim", SAMPLE)["evidenceRefs"][0] for _ in range(3))
            fourth = self.call("aim", SAMPLE)["evidenceRefs"][0]
        self.assertEqual(list(self.service.artifacts), [third["artifactId"], fourth["artifactId"]])
        for gone in (first, second):
            with self.assertRaisesRegex(tooling_mcp.ToolingError, "expired.*repeat the call"):
                self.service.read_resource(gone["uri"])
        with self.assertRaisesRegex(tooling_mcp.ToolingError, "missing or stale"):
            self.service.read_resource(first["uri"].replace(first["artifactId"], "ev-never-existed"))

    def test_evidence_of_a_run_is_never_evicted(self):
        """What prepare, execute and recover stored stays, and so does anything a plan names."""
        for index, operation in enumerate(("prepare", "execute", "recover")):
            self.seed(f"ev-run-{index}", operation)
        self.seed("ev-of-a-plan", "analyze", run_id="run-planned")
        self.service.plans["run-planned"] = {"planDigest": "x"}
        kept = set(self.service.artifacts)
        with mock.patch.object(tooling_mcp, "MAX_INVENTORY_ARTIFACTS", 8):
            for _ in range(20):
                self.assertEqual(self.call("aim", SAMPLE)["status"], "ok")
            self.assertLessEqual(kept, set(self.service.artifacts))
            self.assertEqual(self.service.inventory()[2], 5)  # the four of the runs and the newest result
            for index in range(3, 6):
                self.seed(f"ev-run-{index}", "prepare")
            self.seed("ev-run-6", "execute")
            kept |= {f"ev-run-{index}" for index in range(3, 7)}
            refused = self.call("aim", SAMPLE)
        self.assertEqual(refused["status"], "refused")
        self.assertIn("inventory is full of evidence that runs refer to", refused["summary"])
        self.assertEqual(set(self.service.artifacts), kept)
        self.assertEqual(self.service.expired.keys() & kept, set())

    def test_status_and_verify_evidence_keeps_the_newest_of_each_run(self):
        """Asking for the status of one run many times does not fill the inventory."""
        self.seed("ev-prepared", "prepare", run_id="run-a")
        with mock.patch.object(tooling_mcp, "MAX_INVENTORY_ARTIFACTS", 6):
            for index in range(30):
                self.seed(f"ev-status-a-{index}", "status", run_id="run-a")
                self.seed(f"ev-verify-a-{index}", "verify", run_id="run-a")
                self.seed(f"ev-status-b-{index}", "status", run_id="run-b")
                self.assertEqual(self.call("aim", SAMPLE)["status"], "ok", index)
            for _ in range(12):  # later results push out everything that may go
                self.assertEqual(self.call("aim", SAMPLE)["status"], "ok")
        held = set(self.service.artifacts)
        self.assertLessEqual({"ev-prepared", "ev-status-a-29", "ev-verify-a-29", "ev-status-b-29"}, held)
        self.assertLessEqual(len(held), 6)
        self.assertIn("ev-status-a-0", self.service.expired)
        with self.assertRaisesRegex(tooling_mcp.ToolingError, "expired.*repeat the call"):
            self.service.read_resource("agent-braid://runs/run-a/evidence/ev-status-a-0")

    def test_negative_control_with_the_set_emptied_every_status_and_verify_artifact_stays(self):
        """The undo recorded beside `_RUN_INSPECTION`."""
        with mock.patch.object(tooling_mcp, "_RUN_INSPECTION", frozenset()), \
                mock.patch.object(tooling_mcp, "MAX_INVENTORY_ARTIFACTS", 6):
            for index in range(3):
                self.seed(f"ev-status-{index}", "status", run_id="run-a")
                self.seed(f"ev-verify-{index}", "verify", run_id="run-a")
            refused = self.call("aim", SAMPLE)
        self.assertIn("inventory is full", refused["summary"])
        self.assertEqual(len(self.service.artifacts), 6)

    def test_the_result_that_was_just_answered_is_not_given_up(self):
        for index in range(3):
            self.seed(f"ev-run-{index}", "prepare")
        with mock.patch.object(tooling_mcp, "MAX_INVENTORY_ARTIFACTS", 4):
            answered = self.call("aim", SAMPLE)
            refused = self.call("aim", SAMPLE)
        self.assertEqual((answered["status"], refused["status"]), ("ok", "refused"))
        self.assertIn("inventory is full", refused["summary"])
        reference = answered["evidenceRefs"][0]
        self.assertEqual(json.loads(self.service.read_resource(reference["uri"])[1])["sha256"], reference["sha256"])

    def test_bytes_are_freed_the_same_way(self):
        size = tooling_mcp.MAX_ARTIFACT_BYTES
        for index in range(4):
            self.seed(f"ev-big-{index}", "analyze-work", run_id=f"run-{index}", size=size)
        self.assertEqual(self.call("aim", SAMPLE)["status"], "ok")
        self.assertEqual(list(self.service.expired), ["ev-big-0"])
        self.assertEqual([name for name in self.service.artifacts if name.startswith("ev-big")],
                         ["ev-big-1", "ev-big-2", "ev-big-3"])

    def test_the_remembered_expired_ids_are_bounded(self):
        with mock.patch.object(tooling_mcp, "MAX_INVENTORY_ARTIFACTS", 2), \
                mock.patch.object(tooling_mcp, "MAX_EXPIRED_IDS", 3):
            for _ in range(8):
                self.assertEqual(self.call("aim", SAMPLE)["status"], "ok")
        self.assertEqual(len(self.service.expired), 3)


class HeldCalls:
    """Calls of one service that stop inside the analysis, and optionally again after storing their evidence."""

    def __init__(self, test, service):
        self.test, self.service, self.threads, self.envelopes = test, service, [], {}
        self.inside, self.stored = threading.Semaphore(0), threading.Semaphore(0)
        self.analysis, self.reply = {}, {}
        real_analysis, real_summary = service._analyze_work, tooling_mcp._summary

        def analyze(args, cancelled=None):
            gate = self.analysis.get(threading.current_thread().name)
            if gate is not None:
                self.inside.release()
                gate.wait(20)
            return real_analysis(args, cancelled)

        def summary(*arguments, **options):  # `_envelope` builds the summary after it stored the artifact
            gate = self.reply.get(threading.current_thread().name)
            if gate is not None and arguments[1] == "ok":
                self.stored.release()
                gate.wait(20)
            return real_summary(*arguments, **options)

        for patch in (mock.patch.object(service, "_analyze_work", analyze),
                      mock.patch.object(tooling_mcp, "_summary", summary)):
            patch.start()
            test.addCleanup(patch.stop)
        test.addCleanup(self.release)

    def start(self, name, after_storing=False):
        """Start a call and return once it is inside the analysis."""
        self.analysis[name] = threading.Event()
        if after_storing:
            self.reply[name] = threading.Event()

        def run():
            self.envelopes[name] = self.service.invoke(
                "analyze-work", {"kind": "aim", "request": SAMPLE}, threading.Event())
        thread = threading.Thread(target=run, name=name)
        self.threads.append(thread)
        thread.start()
        self.test.assertTrue(self.inside.acquire(timeout=20))

    def store(self, name):
        """Let a call started with `after_storing` go on until its evidence is stored."""
        self.analysis[name].set()
        self.test.assertTrue(self.stored.acquire(timeout=20))

    def release(self):
        for gate in (*self.analysis.values(), *self.reply.values()):
            gate.set()
        for thread in self.threads:
            thread.join(20)
        return self.envelopes


class ConcurrentEvictionTests(ServiceTestCase):
    """Room is made from what is stored: one artifact for each running call, never for the bytes they reserve."""

    def read(self, reference):
        return json.loads(self.service.read_resource(reference["uri"])[1])["sha256"]

    def test_a_fourth_call_beside_three_running_ones_gives_up_nothing(self):
        stored = [self.call("aim", SAMPLE)["evidenceRefs"][0] for _ in range(5)]
        held = HeldCalls(self, self.service)
        for name in ("one", "two", "three"):
            held.start(name)
        fourth = self.call("aim", SAMPLE)
        self.assertEqual(fourth["status"], "refused")
        self.assertEqual(fourth["summary"], "analyze-work refused: Evidence space is reserved by the active calls; "
                                            "retry after an active call completes")
        self.assertEqual((self.service.inventory()[0], dict(self.service.expired)), (5, {}))
        for reference in stored:
            self.assertEqual(self.read(reference), reference["sha256"])
        self.assertEqual({envelope["status"] for envelope in held.release().values()}, {"ok"})
        self.assertEqual(self.call("aim", SAMPLE)["status"], "ok")  # the same call, sent again
        self.assertEqual(self.service.inventory()[0], 9)
        self.assertEqual(dict(self.service.expired), {})

    def test_a_full_inventory_serves_calls_side_by_side(self):
        """Each running call has its place in the count, made from the oldest results."""
        with mock.patch.object(tooling_mcp, "MAX_INVENTORY_ARTIFACTS", 5):
            stored = [self.call("aim", SAMPLE)["evidenceRefs"][0] for _ in range(5)]
            held = HeldCalls(self, self.service)
            for running, name in enumerate(("one", "two", "three"), start=1):
                held.start(name)
                self.assertEqual((len(self.service.artifacts), self.service.active_calls), (5 - running, running))
                self.assertEqual(list(self.service.expired), [item["artifactId"] for item in stored[:running]])
            for reference in stored[3:]:
                self.assertEqual(self.read(reference), reference["sha256"])
            self.assertEqual({envelope["status"] for envelope in held.release().values()}, {"ok"})
            self.assertEqual(len(self.service.artifacts), 5)
            self.assertEqual(len(self.service.expired), 3)

    def test_a_call_that_finds_no_place_beside_a_running_one_gives_up_nothing(self):
        """What stays, the newest result and one result that could go; two calls are running."""
        with mock.patch.object(tooling_mcp, "MAX_INVENTORY_ARTIFACTS", 6):
            held = HeldCalls(self, self.service)
            for name in ("one", "two"):
                held.start(name)
            for name, operation in (("ev-old", "analyze-work"), ("ev-run-0", "prepare"), ("ev-run-1", "execute"),
                                    ("ev-run-2", "prepare"), ("ev-new", "analyze-work")):
                self.service._store(_Artifact(name, "run-seeded", b"x", "application/json",
                                              tooling_mcp._digest_bytes(b"x"), 1, operation, 0))
            busy = self.call("aim", SAMPLE)
            self.assertIn("reserved by the active calls", busy["summary"])
            self.assertEqual((len(self.service.artifacts), dict(self.service.expired)), (5, {}))

    def test_a_place_is_made_for_every_running_call_at_once(self):
        """Evidence stored while two calls run leaves both without a place until the next call makes them."""
        with mock.patch.object(tooling_mcp, "MAX_INVENTORY_ARTIFACTS", 6):
            held = HeldCalls(self, self.service)
            for name in ("one", "two"):
                held.start(name)
            for index in range(5):
                self.service._store(_Artifact(f"ev-{index}", "run-seeded", b"x", "application/json",
                                              tooling_mcp._digest_bytes(b"x"), 1, "analyze-work", 0))
            held.start("three")
            self.assertEqual(list(self.service.expired), ["ev-0", "ev-1"])
            self.assertEqual((len(self.service.artifacts), self.service.active_calls), (3, 3))

    def test_the_refusal_code_of_reserved_space_is_admission_busy(self):
        self.call("aim", SAMPLE)
        held = HeldCalls(self, self.service)
        for name in ("one", "two", "three"):
            held.start(name)
        observation = type("Observation", (), {"reason": None})()
        self.service.invoke("analyze-work", {"kind": "aim", "request": SAMPLE}, threading.Event(), observation)
        self.assertEqual(observation.reason, "admission-busy")

    def test_four_calls_run_together_while_nothing_is_stored(self):
        held = HeldCalls(self, self.service)
        for name in ("one", "two", "three", "four"):
            held.start(name)
        fifth = self.call("aim", SAMPLE)
        self.assertIn("Adapter concurrency limit is full", fifth["summary"])
        self.assertEqual({envelope["status"] for envelope in held.release().values()}, {"ok"})

    def test_a_result_answered_beside_running_calls_survives_the_next_call(self):
        held = HeldCalls(self, self.service)
        for name in ("one", "two", "three"):
            held.start(name)
        answered = self.call("aim", SAMPLE)
        self.assertEqual(answered["status"], "ok", answered["summary"])
        following = self.call("aim", SAMPLE)
        self.assertEqual(following["status"], "refused")
        self.assertIn("reserved by the active calls", following["summary"])
        reference = answered["evidenceRefs"][0]
        self.assertEqual(self.read(reference), reference["sha256"])
        self.assertEqual(dict(self.service.expired), {})

    def test_the_evidence_of_a_call_that_is_still_running_is_not_given_up(self):
        """It is the oldest evidence that could go, and not the newest, when the next call needs room."""
        with mock.patch.object(tooling_mcp, "MAX_INVENTORY_ARTIFACTS", 2):
            held = HeldCalls(self, self.service)
            held.start("slow", after_storing=True)
            held.start("fast")
            held.store("slow")           # stored, and its call has not returned
            held.analysis["fast"].set()  # a newer result is stored and answered
            held.threads[1].join(20)
            self.assertEqual(len(self.service.artifacts), 2)
            slow_artifact = next(iter(self.service.artifacts))
            self.assertNotEqual(slow_artifact, self.service.newest)
            self.assertEqual(list(self.service.held), [slow_artifact])
            waiting = self.call("aim", SAMPLE)
            self.assertEqual(waiting["status"], "refused")
            self.assertIn("reserved by the active calls", waiting["summary"])
            self.assertEqual(dict(self.service.expired), {})
            slow = held.release()["slow"]
            self.assertEqual(slow["status"], "ok")
            self.assertEqual(self.read(slow["evidenceRefs"][0]), slow["evidenceRefs"][0]["sha256"])
            self.assertEqual(self.service.held, {})
            # Once its call has returned and a newer result exists, it is the oldest and can go.
            self.assertEqual(self.call("aim", SAMPLE)["status"], "ok")
            self.assertEqual(list(self.service.expired), [slow_artifact])

    def test_a_call_that_fails_releases_what_it_held(self):
        with mock.patch.object(tooling_mcp, "_summary", side_effect=[RuntimeError("after storing"), "summary"]):
            envelope = self.call("aim", SAMPLE)
        self.assertEqual(envelope["status"], "error")
        self.assertEqual((self.service.held, self.service.active_calls, self.service.reserved_bytes), ({}, 0, 0))

    def test_many_threads_on_a_small_inventory_lose_no_answered_result(self):
        """Every ok reply can be read when it arrives, whatever the other threads do meanwhile."""
        problems, counts = [], {"ok": 0, "busy": 0}

        def work():
            for _ in range(25):
                envelope = self.call("aim", SAMPLE)
                if envelope["status"] == "ok":
                    counts["ok"] += 1
                    reference = envelope["evidenceRefs"][0]
                    try:
                        if self.read(reference) != reference["sha256"]:
                            problems.append("digest")
                    except tooling_mcp.ToolingError as exc:
                        if reference["artifactId"] != self.service.newest and "expired" in str(exc):
                            continue  # a later result of another thread took its place: it was not the newest
                        problems.append(str(exc))
                elif "retry after an active call completes" in envelope["summary"]:
                    counts["busy"] += 1
                else:
                    problems.append(envelope["summary"])

        with mock.patch.object(tooling_mcp, "MAX_INVENTORY_ARTIFACTS", 6):
            threads = [threading.Thread(target=work) for _ in range(6)]
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join(60)
        self.assertEqual(problems, [])
        self.assertGreater(counts["ok"], 0)
        self.assertEqual((self.service.held, self.service.active_calls, self.service.reserved_bytes), ({}, 0, 0))
        self.assertLessEqual(len(self.service.artifacts), 6)


class BoundedInputTests(unittest.IsolatedAsyncioTestCase):
    async def lines(self, raw, **limits):
        with mock.patch.multiple(tooling_mcp, **(limits or {"MAX_FRAME_BYTES": MAX_FRAME_BYTES})):
            return [line async for line in _BoundedInput(io.BytesIO(raw))]

    def refused(self, identifier, cause):
        return json.dumps({"jsonrpc": "2.0", "id": identifier, "method": REFUSED_FRAME_METHOD,
                           "params": {"cause": cause}}) + "\n"

    async def test_a_refused_request_is_answered_for_its_id(self):
        deep = b'{"jsonrpc":"2.0","id":7,"method":"tools/call","params":{"arguments":' + b"[" * 60 + b"]" * 60 + b"}}\n"
        duplicate = b'{"jsonrpc":"2.0","id":"call-8","method":"tools/list","params":{"a":1,"a":2}}\n'
        constant = b'{"jsonrpc":"2.0","id":9,"method":"tools/list","params":{"a":NaN}}\n'
        self.assertEqual(await self.lines(deep + duplicate + constant), [
            self.refused(7, "frame-too-deep"), self.refused("call-8", "frame-duplicate-member"),
            self.refused(9, "frame-non-finite-number")])

    async def test_a_number_that_python_does_not_read_is_answered_for_its_id(self):
        frame = '{"jsonrpc":"2.0","id":%s,"method":"tools/call","params":{"name":"x","arguments":{"n":%s}}}\n'
        digits = "9" * 5000
        for value, cause in (("1e999", "frame-non-finite-number"), ("-1e999", "frame-non-finite-number"),
                             (digits, "frame-malformed")):
            with self.subTest(value[:6]):
                self.assertEqual(await self.lines((frame % (7, value)).encode()), [self.refused(7, cause)])
        self.assertEqual(await self.lines((frame % (digits, 1)).encode()), ["{\n"])  # an id that cannot be echoed
        for value in ("-0.0", "1e308", "9" * 40):
            self.assertEqual(await self.lines((frame % (7, value)).encode()), [frame % (7, value)])

    async def test_a_request_with_a_lone_surrogate_is_answered_for_its_id(self):
        """Written as an escape or as bytes, the SDK would drop the frame with no reply."""
        following = '{"jsonrpc":"2.0","id":2,"method":"tools/list"}\n'
        escaped = b'{"jsonrpc":"2.0","id":7,"method":"tools/call","params":{"name":"x\\ud800"}}\n'
        low = b'{"id":"call-8","jsonrpc":"2.0","method":"tools/call","params":{"x\\uDC00y":1}}\n'
        as_bytes = '{"jsonrpc":"2.0","id":9,"method":"tools/call","params":{"name":"x\ud800"}}\n'.encode(
            "utf-8", "surrogatepass")
        not_utf8 = b'{"method":"tools/call","params":{"name":"\xff"},"jsonrpc":"2.0","id":"last"}\n'
        self.assertEqual(await self.lines(escaped + low + as_bytes + not_utf8 + following.encode()), [
            self.refused(7, "frame-malformed"), self.refused("call-8", "frame-malformed"),
            self.refused(9, "frame-malformed"), self.refused("last", "frame-malformed"), following])
        # A pair of surrogates is one character, and a frame that holds it is served as it is.
        paired = '{"jsonrpc":"2.0","id":3,"method":"tools/call","params":{"name":"\\ud83d\\ude00"}}\n'
        self.assertEqual(await self.lines(paired.encode()), [paired])
        # A response or a notification with such text still gets no reply.
        for raw in (b'{"jsonrpc":"2.0","id":3,"result":{"a":"\\ud800"}}\n',
                    b'{"jsonrpc":"2.0","method":"m","params":{"a":"\\ud800"}}\n',
                    b'{"jsonrpc":"2.0","id":5,"result":{"a":"\xff"}}\n'):
            self.assertEqual(await self.lines(raw), ["{\n"])

    async def test_a_frame_with_no_usable_id_is_one_malformed_frame(self):
        for raw in (b'{"jsonrpc":"2.0","id":1,"id":2,"method":"m","params":{"a":1,"a":2}}\n',  # two ids
                    b'{"jsonrpc":"2.0","id":3,"result":{"a":1,"a":2}}\n',                    # a response
                    b'{"jsonrpc":"2.0","method":"m","params":{"a":1,"a":2}}\n',              # a notification
                    b'{"jsonrpc":"2.0","id":true,"method":"m","params":{"a":NaN}}\n',
                    b'{"jsonrpc":"2.0","id":"\\ud800","method":"m","params":{"a":NaN}}\n',
                    b'{"jsonrpc":"2.0","id":' + b"9" * 30 + b',"method":"m","params":{"a":NaN}}\n',
                    b"[" * 100 + b"0" + b"]" * 100 + b"\n", b"{not json\n", b"\xff\n"):
            with self.subTest(raw=raw[:60]):
                self.assertEqual(await self.lines(raw), ["{\n"])

    async def test_an_oversize_frame_is_dropped_and_the_next_one_is_served(self):
        filler = b'"' + b"a" * (MAX_FRAME_BYTES + 100_000) + b'"'
        following = '{"jsonrpc":"2.0","id":2,"method":"tools/list"}\n'
        for frame, identifier in (
                (b'{"jsonrpc":"2.0","id":1,"method":"tools/list","params":{"x":' + filler + b"}}\n", 1),
                (b'{"id":"first","jsonrpc":"2.0","method":"tools/list","params":{"x":' + filler + b"}}\n", "first"),
                (b'{"method":"tools/list","params":{"x":' + filler + b'},"jsonrpc":"2.0","id":41}\n', 41),
                (b'{"method":"tools/list","params":{"x":' + filler + b'},"id":"last"}\n', "last")):
            with self.subTest(identifier=identifier):
                self.assertEqual(await self.lines(frame + following.encode()),
                                 [self.refused(identifier, "frame-too-large"), following])

    async def test_an_oversize_frame_without_a_readable_id_gets_no_reply(self):
        filler = b"a" * (MAX_FRAME_BYTES + 10)
        following = '{"jsonrpc":"2.0","id":2,"method":"tools/list"}\n'
        for frame in (b'{"method":"m","params":{"x":"' + filler + b'","id":5}}\n',       # an id inside params
                      b'{"method":"m","params":{"id":5,"x":"' + filler + b'"}}\n',       # the same, in the first bytes
                      b'{"jsonrpc":"2.0","method":"m","params":[{"id": 5, "x":"' + filler + b'"}]}\n',
                      b'{"method":"m","params":"' + filler + b'\\"id\\":5}"}\n',        # an id inside a string
                      filler + b"\n"):
            with self.subTest(frame=frame[:40] + frame[-30:]):
                self.assertEqual(await self.lines(frame + following.encode()), ["{\n", following])

    async def test_an_oversize_response_gets_no_reply(self):
        """A response carries an id too, and a reply to it would be a frame the peer never asked for."""
        filler = b'"' + b"a" * (MAX_FRAME_BYTES + 10) + b'"'
        following = '{"jsonrpc":"2.0","id":2,"method":"tools/list"}\n'
        for frame in (b'{"jsonrpc":"2.0","id":5,"result":{"x":' + filler + b"}}\n",
                      b'{"id":"five","jsonrpc":"2.0","result":{"x":' + filler + b"}}\n",
                      b'{"id": 5, "error": {"code":-1,"message":' + filler + b"}}\n",
                      b'{"jsonrpc":"2.0","result":{"x":' + filler + b'},"id":5}\n',
                      b'{"result":{"x":' + filler + b'},"jsonrpc":"2.0","id":5}\n',
                      b'{"jsonrpc":"2.0","error":{"code":-1,"message":' + filler + b'},"id":"five"}\n'):
            with self.subTest(frame=frame[:40]):
                self.assertEqual(await self.lines(frame + following.encode()), ["{\n", following])

    async def test_a_request_that_only_mentions_result_is_still_answered(self):
        filler = b'"' + b"a" * (MAX_FRAME_BYTES + 10) + b'"'
        for frame in (b'{"jsonrpc":"2.0","id":5,"method":"m","params":{"result":' + filler + b"}}\n",
                      b'{"id":5,"params":{"error":' + filler + b'},"method":"m"}\n',
                      b'{"method":"result","params":{"result":' + filler + b'},"id":5}\n'):
            with self.subTest(frame=frame[:40]):
                self.assertEqual(await self.lines(frame), [self.refused(5, "frame-too-large")])

    async def test_draining_is_bounded_and_then_the_input_is_closed(self):
        class Endless:
            calls = 0

            def readline(self, size=-1):
                self.calls += 1
                return b"x" * size

        stream = Endless()
        with mock.patch.multiple(tooling_mcp, MAX_FRAME_BYTES=4096, MAX_DRAIN_BYTES=64 * 1024):
            bounded = _BoundedInput(stream)
            self.assertEqual(await bounded.__anext__(), "{\n")
            with self.assertRaises(StopAsyncIteration):
                await bounded.__anext__()
        self.assertLess(stream.calls, 10)

    async def test_an_input_that_ends_inside_an_oversize_frame_ends_the_iteration(self):
        self.assertEqual(await self.lines(b"x" * 5000, MAX_FRAME_BYTES=4096), ["{\n"])


@unittest.skipUnless(importlib.util.find_spec("mcp"), "optional tooling extra (mcp==2.3.0) is not installed")
class StdioFrameTests(ServiceTestCase):
    """Raw lines over the real SDK transport: the reply carries the id and the server keeps serving."""

    def setUp(self):
        super().setUp()
        self.server = subprocess.Popen(
            [sys.executable, "-m", "agent_braid.tooling_mcp", "--source-root", str(self.source),
             "--result-parent", str(self.results)], cwd=ROOT, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL)
        self.addCleanup(self.stop)

    def stop(self):
        self.server.stdin.close()
        self.server.stdout.close()
        self.server.wait(timeout=10)

    def send(self, frame):
        self.server.stdin.write(frame if isinstance(frame, bytes) else json.dumps(frame).encode() + b"\n")
        self.server.stdin.flush()

    def reply(self):
        ready, _, _ = select.select([self.server.stdout], [], [], 20)
        self.assertTrue(ready, "the server sent no reply")
        return json.loads(self.server.stdout.readline())

    def initialize(self):
        self.send({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {
            "protocolVersion": "2025-11-25", "capabilities": {}, "clientInfo": {"name": "raw", "version": "1"}}})
        self.assertEqual(self.reply()["id"], 1)
        self.send({"jsonrpc": "2.0", "method": "notifications/initialized"})

    def test_refused_frames_are_answered_as_invalid_requests_and_the_server_survives_them(self):
        self.initialize()
        self.send(b'{"jsonrpc":"2.0","id":7,"method":"tools/call","params":{"name":"analyze-work","arguments":'
                  b'{"kind":"aim","request":' + b"[" * 40 + b"]" * 40 + b"}}}\n")
        deep = self.reply()
        self.assertEqual(deep, {"jsonrpc": "2.0", "id": 7, "error": {
            "code": -32600, "data": "frame-too-deep",
            "message": "Invalid Request: the frame was not served because its JSON is nested deeper than this "
                       "server accepts"}})
        self.send(b'{"method":"tools/list","params":{"x":"' + b"a" * 1_100_000 + b'"},"jsonrpc":"2.0","id":8}\n')
        large = self.reply()
        self.assertEqual((large["id"], large["error"]["code"], large["error"]["data"]), (8, -32600, "frame-too-large"))
        self.assertIn("larger than the 1 MiB frame limit", large["error"]["message"])
        self.send(b'{"jsonrpc":"2.0","id":"dup","method":"tools/list","params":{"a":1,"a":2}}\n')
        self.assertEqual(self.reply()["error"]["data"], "frame-duplicate-member")
        # An oversize response is dropped without a reply: the next reply is the one of the next request.
        self.send(b'{"jsonrpc":"2.0","id":77,"result":{"x":"' + b"a" * 1_100_000 + b'"}}\n')
        self.send({"jsonrpc": "2.0", "id": 9, "method": "tools/list"})
        listed = self.reply()
        self.assertEqual(listed["id"], 9)
        self.assertIn("analyze-work", {tool["name"] for tool in listed["result"]["tools"]})
        self.assertIsNone(self.server.poll())

    def test_before_the_handshake_a_refused_frame_still_gets_an_error_for_its_id(self):
        self.send(b'{"jsonrpc":"2.0","id":4,"method":"tools/list","params":{"a":1,"a":2}}\n')
        reply = self.reply()
        self.assertEqual((reply["id"], reply["error"]["code"]), (4, -32602))
        self.initialize()
        self.send({"jsonrpc": "2.0", "id": 5, "method": "tools/list"})
        self.assertEqual(self.reply()["id"], 5)

    def test_a_request_whose_id_is_a_lone_surrogate_gets_an_error_with_the_id_null(self):
        """No UTF-8 text can carry that id back, and JSON-RPC 2.0 has `null` for an id that could not be read."""
        self.initialize()
        for identifier in (b'"\\ud800"', b'"a\\udfff"', b'"\xed\xa0\x80"'):
            with self.subTest(identifier):
                self.send(b'{"jsonrpc":"2.0","id":' + identifier + b',"method":"tools/list"}\n')
                reply = self.reply()
                self.assertEqual((reply["id"], reply["error"]["code"], reply["error"]["data"]), (None, -32600, "frame-malformed"))
        # A response and a notification get none, whatever text they hold: the next reply is the one of the next request.
        self.send(b'{"jsonrpc":"2.0","id":"\\ud800","result":{}}\n')
        self.send(b'{"jsonrpc":"2.0","method":"\\ud800"}\n')
        self.send({"jsonrpc": "2.0", "id": 6, "method": "tools/list"})
        self.assertEqual(self.reply()["id"], 6)

    def test_a_cause_that_is_not_one_of_this_server_is_not_echoed(self):
        self.initialize()
        self.send({"jsonrpc": "2.0", "id": 3, "method": REFUSED_FRAME_METHOD, "params": {"cause": "<anything>"}})
        reply = self.reply()
        self.assertEqual((reply["error"]["code"], reply["error"]["data"]), (-32600, "frame-malformed"))
        self.assertNotIn("anything", json.dumps(reply))

    def test_the_reply_to_32_units_is_under_256_kib_on_the_wire(self):
        self.initialize()
        sizes = {}
        for count in (20, 32):
            units = [{"id": f"unit-{index:02d}", "effects": [{"kind": "write", "resource": f"src/m{index}/f.py"},
                                                            {"kind": "write", "resource": "docs/shared.md"}]}
                     for index in range(count)]
            self.send({"jsonrpc": "2.0", "id": count, "method": "tools/call", "params": {
                "name": "analyze-work", "arguments": {"kind": "units", "request": {
                    "unitsRequestVersion": "0.1.0-alpha", "units": units}}}})
            ready, _, _ = select.select([self.server.stdout], [], [], 30)
            self.assertTrue(ready, "the server sent no reply")
            line = self.server.stdout.readline()
            sizes[count] = len(line)
            reply = json.loads(line)
            envelope = reply["result"]["structuredContent"]
            self.assertEqual(envelope["summary"],
                             f"analyze-work completed; pairs: {count * (count - 1) // 2} conflicting")
            self.assertEqual(json.loads(reply["result"]["content"][0]["text"]), envelope)
            # The helper the other size tests use measures what the SDK writes, within a few bytes.
            self.assertLess(abs(len(delivered(envelope, count)) - len(line)), 64)
        self.assertLess(sizes[20], INLINE_RESULT_BYTES)
        self.assertLess(sizes[32], INLINE_RESULT_BYTES)
        self.assertEqual(envelope["result"]["type"], "evidence-artifact-reference")


class PreloadTests(unittest.TestCase):
    def test_units_is_imported_with_the_service_module(self):
        probe = ("import sys; import agent_braid.tooling_mcp; "
                 "print('agent_braid.units' in sys.modules, 'mcp' in sys.modules)")
        done = subprocess.run([sys.executable, "-c", probe], cwd=ROOT, capture_output=True, text=True, check=True)
        self.assertEqual(done.stdout.split(), ["True", "False"])


if __name__ == "__main__":
    unittest.main()
