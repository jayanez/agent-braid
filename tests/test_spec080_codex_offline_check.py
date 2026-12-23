# SPDX-License-Identifier: AGPL-3.0-only
"""SPEC-080 T021 (S080-D2): the loopback stub that records the cache options Codex sends (no host, no model, no outside network)."""

from __future__ import annotations

import base64
import json
import os
import shutil
import socket
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from unittest import mock

from scripts import spec080_codex_offline_check as check
from scripts import spec080_cycle2 as cycle2

HAS_TOOL = sys.platform == "darwin" and shutil.which("sandbox-exec") is not None
CLEAN = {"model": "m", "stream": True, "input": [{"type": "message"}], "prompt_cache_key": "k"}


class RequestFactsTests(unittest.TestCase):
    def test_a_plain_request_shows_only_the_cache_key(self):
        row = check.describe(json.dumps(CLEAN).encode(), "https", {})
        self.assertEqual((row["cachePaths"], row["cacheWords"], row["cacheHeaders"], row["warmUp"]), (["prompt_cache_key"], [], [], False))

    def test_a_cache_lifetime_is_found_at_any_depth(self):
        for name, extra in {"request": {"prompt_cache_options": {"ttl": "12h"}},
                            "breakpoint": {"input": [{"content": [{"prompt_cache_breakpoint": {"ttl": "12h"}}]}]},
                            "older": {"prompt_cache_retention": "24h"}}.items():
            with self.subTest(name=name):
                row = check.describe(json.dumps(CLEAN | extra).encode(), "https", {"X-Cache-Mode": "a"})
                self.assertGreater(len(row["cachePaths"]), 1)
                self.assertTrue(row["cacheWords"])
                self.assertEqual(row["cacheHeaders"], ["x-cache-mode"])

    def test_the_split_search_finds_keys_values_and_the_control(self):
        text = json.dumps(check.ANSWERS[0]["usage"])
        self.assertEqual(check.split_traces(text), {"keys": list(check.SPLIT_KEYS), "values": [20693, 8307], "controlTotals": [29000]})
        self.assertEqual(check.split_traces('{"cache_write_input_tokens": 29000, "x": 120693}'),
                         {"keys": [], "values": [], "controlTotals": [29000]})

    def test_the_numbers_of_the_stub_are_distinct_and_add_up(self):
        values = check.split_values() + [d["cache_write_tokens"] for d in check.written()]
        self.assertEqual(len(values), len(set(values)))
        for details in check.written():
            self.assertEqual(sum(details["cache_write_tokens_details"].values()), details["cache_write_tokens"])


class NetworkDenialTests(unittest.TestCase):
    INSIDE = {"stub": "open", "nameLookup": "failed", **dict.fromkeys(check.DENIED, "EPERM")}
    CONTROL = {"otherLoopbackPort": "open", "unixSocket": "open"}

    def test_every_single_miss_is_a_failure(self):
        self.assertTrue(check.denial_holds(self.INSIDE, self.CONTROL))
        for name in self.INSIDE:
            for value in ("open", "failed", "ETIMEDOUT", "EHOSTUNREACH"):
                if value != self.INSIDE[name]:
                    with self.subTest(name=name, value=value):
                        self.assertFalse(check.denial_holds(self.INSIDE | {name: value}, self.CONTROL))
        self.assertFalse(check.denial_holds({}, self.CONTROL))
        self.assertFalse(check.denial_holds(self.INSIDE, {}))

    def test_the_binary_is_not_started_when_the_probe_fails(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(check, "run_process") as started, \
                mock.patch.object(check, "OfflineSandbox"), mock.patch.object(check, "probe_network", side_effect=SystemExit("STOP")), \
                mock.patch.object(check.driver.RealSession, "_run") as turn:
            with self.assertRaises(SystemExit):
                check.run_variant("base-http", Path("/nonexistent/codex"), Path(tmp), False)
            started.assert_not_called()
            turn.assert_not_called()

    @unittest.skipUnless(HAS_TOOL, "sandbox-exec is not available")
    def test_the_real_profile_reaches_the_stub_only(self):
        with tempfile.TemporaryDirectory() as tmp, socket.create_server(("127.0.0.1", 0)) as stub:
            profile, port = check.Profile(parent=Path(tmp)), stub.getsockname()[1]
            env = {"PATH": "/usr/bin:/bin", "HOME": str(profile.root)}
            sandbox = check.OfflineSandbox([], [profile.root], port)
            found = check.probe_network(sandbox, env, profile, port)
            self.assertTrue(check.denial_holds(found["insideSandbox"], found["controlOutsideSandbox"]))
            sandbox.profile = sandbox.profile.replace("(deny network-outbound)\n", "")
            with self.assertRaises(SystemExit):
                check.probe_network(sandbox, env, profile, port)


class StubTests(unittest.TestCase):
    def serve(self, websocket: bool) -> check.Stub:
        stub = check.Stub(websocket)
        threading.Thread(target=stub.serve_forever, daemon=True).start()
        self.addCleanup(stub.server_close)
        self.addCleanup(stub.shutdown)
        return stub

    def test_https_answers_follow_the_script_and_other_paths_are_refused(self):
        stub = self.serve(False)
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        url = f"http://127.0.0.1:{stub.server_address[1]}"
        texts = [opener.open(urllib.request.Request(url + "/v1/responses", json.dumps(CLEAN).encode()), timeout=10).read().decode()
                 for _ in check.ANSWERS]
        self.assertIn("custom_tool_call", texts[0])
        self.assertIn('"ttl_12h_tokens": 8307', texts[0])
        self.assertEqual([r["turn"] for r in stub.requests], ["first", "first", "resumed"])
        with self.assertRaises(urllib.error.HTTPError):
            opener.open(url + "/v1/models", timeout=10)
        self.assertEqual(stub.other, [f"GET {check.PROVIDER}/v1/models refused"])

    def test_the_websocket_serves_a_warm_up_and_a_long_masked_message(self):
        stub = self.serve(True)
        with socket.create_connection(stub.server_address, 10) as client, client.makefile("rb") as reader:
            client.sendall(b"GET /v1/responses HTTP/1.1\r\nHost: x\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Key: "
                           + base64.b64encode(b"0" * 16) + b"\r\n\r\n")
            while reader.readline() not in (b"\r\n", b""):
                pass
            kinds = []
            for body, answers in ((CLEAN | {"generate": False}, 2), (CLEAN | {"pad": "x" * 70000}, 3)):
                data, mask = json.dumps(body).encode(), os.urandom(4)
                size = bytes([128 | len(data)]) if len(data) < 126 else b"\xff" + len(data).to_bytes(8, "big")
                client.sendall(b"\x81" + size + mask + bytes(b ^ mask[i % 4] for i, b in enumerate(data)))
                for _ in range(answers):
                    head = reader.read(2)
                    length = int.from_bytes(reader.read(2), "big") if head[1] == 126 else head[1]
                    kinds.append(json.loads(reader.read(length))["type"])
        self.assertEqual(kinds, ["response.created", "response.completed", "response.created", "response.output_item.done", "response.completed"])
        self.assertEqual([r["warmUp"] for r in stub.requests], [True, False])


class DriverBoundaryTests(unittest.TestCase):
    def test_the_check_is_not_a_driver_file(self):
        self.assertNotIn("scripts/spec080_codex_offline_check.py", cycle2.DRIVER_FILES)


if __name__ == "__main__":
    unittest.main()
