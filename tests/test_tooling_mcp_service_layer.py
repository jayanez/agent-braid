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
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock

from agent_braid import git_adapter, plugin_mcp, tooling_mcp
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
    def many(self, count, shared):
        return units_request(*((f"unit-{index:02d}-" + "n" * 40,
                                [("write", f"src/module_{index}/file.py")] + [("write", path) for path in shared])
                               for index in range(count)))

    def test_a_large_result_stays_inline_without_the_constructed_request(self):
        envelope = self.call("units", self.many(32, ["docs/shared.md"]))
        self.assertEqual(envelope["status"], "ok", envelope["summary"])
        self.assertEqual(envelope["summary"], "analyze-work completed; pairs: 496 conflicting")
        result, reference = envelope["result"], envelope["evidenceRefs"][0]
        self.assertGreater(reference["sizeBytes"], INLINE_RESULT_BYTES)
        self.assertLessEqual(len(tooling_mcp._json_bytes(result)), INLINE_RESULT_BYTES)
        self.assertEqual(len(result["report"]["interactions"]), 496)
        self.assertEqual(result["constructedRequest"]["type"], "evidence-artifact-reference")
        self.assertEqual(result["constructedRequest"]["sha256"], reference["sha256"])
        whole = json.loads(self.service.artifacts[reference["artifactId"]].data)
        self.assertEqual(whole["report"], result["report"])
        self.assertEqual(len(whole["constructedRequest"]["operations"]), 32)

    def test_a_result_that_fits_keeps_its_three_fields(self):
        envelope = self.pair(("write", "src"), ("write", "src/a.py"))
        self.assertEqual(sorted(envelope["result"]), ["constructedRequest", "provenance", "report"])
        self.assertEqual(len(envelope["result"]["constructedRequest"]["operations"]), 2)

    def test_a_report_too_large_for_the_inline_limit_is_still_a_whole_reference(self):
        envelope = self.call("units", self.many(32, [f"docs/shared-{index}-{'p' * 60}.md" for index in range(6)]))
        self.assertEqual(envelope["status"], "ok", envelope["summary"])
        self.assertEqual(envelope["result"]["type"], "evidence-artifact-reference")
        self.assertEqual(envelope["summary"], "analyze-work completed; pairs: 496 conflicting")

    def test_the_summary_of_the_other_kinds_is_unchanged(self):
        self.assertEqual(self.call("aim", SAMPLE)["summary"], "analyze-work completed with a valid core result")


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
        self.service.artifacts[artifact_id] = _Artifact(
            artifact_id, run_id, data, "application/json", tooling_mcp._digest_bytes(data), size, operation, 0)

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
            with self.assertRaisesRegex(tooling_mcp.ToolingError, "expired.*repeat the analysis call"):
                self.service.read_resource(gone["uri"])
        with self.assertRaisesRegex(tooling_mcp.ToolingError, "missing or stale"):
            self.service.read_resource(first["uri"].replace(first["artifactId"], "ev-never-existed"))

    def test_evidence_of_a_run_is_never_evicted(self):
        """What prepare, status, verify, execute and recover stored stays, and so does anything a plan names."""
        for index, operation in enumerate(("prepare", "status", "verify", "execute", "recover")):
            self.seed(f"ev-run-{index}", operation)
        self.seed("ev-of-a-plan", "analyze", run_id="run-planned")
        self.service.plans["run-planned"] = {"planDigest": "x"}
        kept = set(self.service.artifacts)
        with mock.patch.object(tooling_mcp, "MAX_INVENTORY_ARTIFACTS", 8):
            for _ in range(20):
                self.assertEqual(self.call("aim", SAMPLE)["status"], "ok")
            self.assertLessEqual(kept, set(self.service.artifacts))
            self.assertEqual(self.service.inventory()[2], 6)
            self.seed("ev-run-6", "prepare"), self.seed("ev-run-7", "execute")
            refused = self.call("aim", SAMPLE)
        self.assertEqual(refused["status"], "refused")
        self.assertIn("inventory is full of evidence that runs refer to", refused["summary"])
        self.assertLessEqual(kept, set(self.service.artifacts))
        self.assertEqual(self.service.expired.keys() & kept, set())

    def test_bytes_are_freed_the_same_way(self):
        size = tooling_mcp.MAX_ARTIFACT_BYTES
        for index in range(4):
            self.seed(f"ev-big-{index}", "analyze-work", run_id=f"run-{index}", size=size)
        self.assertEqual(self.call("aim", SAMPLE)["status"], "ok")
        self.assertEqual(list(self.service.expired), ["ev-big-0"])
        self.assertEqual([name for name in self.service.artifacts if name.startswith("ev-big")],
                         ["ev-big-1", "ev-big-2", "ev-big-3"])

    def test_the_remembered_expired_ids_are_bounded(self):
        with mock.patch.object(tooling_mcp, "MAX_INVENTORY_ARTIFACTS", 1), \
                mock.patch.object(tooling_mcp, "MAX_EXPIRED_IDS", 3):
            for _ in range(8):
                self.call("aim", SAMPLE)
        self.assertEqual(len(self.service.expired), 3)


class BoundedInputTests(unittest.IsolatedAsyncioTestCase):
    async def lines(self, raw, **limits):
        with mock.patch.multiple(tooling_mcp, **(limits or {"MAX_FRAME_BYTES": MAX_FRAME_BYTES})):
            return [line async for line in _BoundedInput(io.BytesIO(raw))]

    def refused(self, identifier, cause):
        return json.dumps({"jsonrpc": "2.0", "id": identifier, "method": REFUSED_FRAME_METHOD + cause}) + "\n"

    async def test_a_refused_request_is_answered_for_its_id(self):
        deep = b'{"jsonrpc":"2.0","id":7,"method":"tools/call","params":{"arguments":' + b"[" * 60 + b"]" * 60 + b"}}\n"
        duplicate = b'{"jsonrpc":"2.0","id":"call-8","method":"tools/list","params":{"a":1,"a":2}}\n'
        constant = b'{"jsonrpc":"2.0","id":9,"method":"tools/list","params":{"a":NaN}}\n'
        self.assertEqual(await self.lines(deep + duplicate + constant), [
            self.refused(7, "frame-too-deep"), self.refused("call-8", "frame-duplicate-member"),
            self.refused(9, "frame-non-finite-number")])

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
                      b'{"method":"m","params":"' + filler + b'\\"id\\":5}"}\n',        # an id inside a string
                      filler + b"\n"):
            with self.subTest(frame=frame[-30:]):
                self.assertEqual(await self.lines(frame + following.encode()), ["{\n", following])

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

    def test_refused_frames_are_answered_and_the_server_survives_them(self):
        self.send({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {
            "protocolVersion": "2025-11-25", "capabilities": {}, "clientInfo": {"name": "raw", "version": "1"}}})
        self.assertEqual(self.reply()["id"], 1)
        self.send({"jsonrpc": "2.0", "method": "notifications/initialized"})
        self.send(b'{"jsonrpc":"2.0","id":7,"method":"tools/call","params":{"name":"analyze-work","arguments":'
                  b'{"kind":"aim","request":' + b"[" * 40 + b"]" * 40 + b"}}}\n")
        deep = self.reply()
        self.assertEqual((deep["id"], deep["error"]["data"]), (7, REFUSED_FRAME_METHOD + "frame-too-deep"))
        self.send(b'{"method":"tools/list","params":{"x":"' + b"a" * 1_100_000 + b'"},"jsonrpc":"2.0","id":8}\n')
        large = self.reply()
        self.assertEqual((large["id"], large["error"]["data"]), (8, REFUSED_FRAME_METHOD + "frame-too-large"))
        self.send({"jsonrpc": "2.0", "id": 9, "method": "tools/list"})
        listed = self.reply()
        self.assertEqual(listed["id"], 9)
        self.assertIn("analyze-work", {tool["name"] for tool in listed["result"]["tools"]})
        self.assertIsNone(self.server.poll())


class PreloadTests(unittest.TestCase):
    def test_units_is_imported_with_the_service_module(self):
        probe = ("import sys; import agent_braid.tooling_mcp; "
                 "print('agent_braid.units' in sys.modules, 'mcp' in sys.modules)")
        done = subprocess.run([sys.executable, "-c", probe], cwd=ROOT, capture_output=True, text=True, check=True)
        self.assertEqual(done.stdout.split(), ["True", "False"])


if __name__ == "__main__":
    unittest.main()
