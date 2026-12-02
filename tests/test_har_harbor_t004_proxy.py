# SPDX-License-Identifier: AGPL-3.0-only
"""SPEC-084 T004 under OD-3 (a): the host-side credential proxy (owner, Q7, 2026-12-02).

Every test is offline. A fake upstream on loopback stands in for the provider API host; the
proxy's upstream connection is redirected to it while the proxy still names the allowlisted host,
so each connection the proxy opens is recorded with the host it asked for. Nothing here reaches
the provider, uses a real credential or reads the Keychain. The credential is a synthetic T004
canary, so the T004 scanner (``har_harbor_gates.credential_findings``) is the leak detector.
"""
from __future__ import annotations

import contextlib
from dataclasses import replace
import http.client
import http.server
import io
import json
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "scripts/harbor_t004"))
import credential_proxy as cp  # noqa: E402
import har_harbor_gates as gates  # noqa: E402

TOKEN = "BRAID-T004-CANARY-" + "0123456789abcdef" * 2
CLIENT_TOKEN = "sk-ant-api03-" + "C" * 40  # a credential the container must never get forwarded
HOST = "host.docker.internal:18406"


class FakeUpstream:
    """Records every request; replies with the Authorization it saw in a header and in the body,
    split across chunk boundaries, plus a cookie, so scrubbing and header dropping are observable."""

    def __init__(self, delay: float = 0.0, mode: str = "echo"):
        self.requests, self.delay, self.mode = [], delay, mode
        outer = self

        class Handler(http.server.BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def do_POST(self):  # noqa: N802
                body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
                outer.requests.append({"method": "POST", "path": self.path, "headers": dict(self.headers),
                                       "body": body})
                time.sleep(outer.delay)
                if outer.mode in ("redirect", "gzip"):
                    self.send_response(302 if outer.mode == "redirect" else 200)
                    self.send_header("Location", "https://evil.example/")
                    self.send_header("Content-Encoding", "gzip" if outer.mode == "gzip" else "identity")
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                    return
                seen = (self.headers.get("Authorization") or "").encode()
                payload = b"event: ping\ndata: " + seen + b" and again " + seen + b"\n\n"
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream")
                # The Authorization seen, stripped of CR and LF, so header scrubbing is observable.
                echo = (self.headers.get("Authorization") or "").replace("\r", "").replace("\n", "")
                self.send_header("X-Echo", echo)
                self.send_header("Set-Cookie", "session=abc")
                self.send_header("anthropic-ratelimit-unified-status", "allowed")
                self.send_header("Transfer-Encoding", "chunked")
                self.end_headers()
                for i in range(0, len(payload), 7):  # 7-byte chunks split the token
                    part = payload[i:i + 7]
                    self.wfile.write(f"{len(part):x}\r\n".encode() + part + b"\r\n")
                    self.wfile.flush()
                    if outer.mode == "cut" and i > 20:
                        self.wfile.write(b"zz\r\n")  # a malformed chunk: the stream breaks mid-response
                        self.close_connection = True
                        return
                self.wfile.write(b"0\r\n\r\n")

            do_GET = do_POST

            def log_message(self, *args):
                return

        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.server.daemon_threads = True
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.connects = []

    def connect(self, host, port, timeout):
        self.connects.append((host, port))
        return http.client.HTTPConnection("127.0.0.1", self.server.server_address[1], timeout=timeout)

    def close(self):
        self.server.shutdown()
        self.server.server_close()


class ProxyCase(unittest.TestCase):
    config = replace(cp.DEFAULT, max_requests=50, max_seconds=60, upstream_timeout_seconds=10)

    def setUp(self):
        self.upstream = FakeUpstream()
        self.addCleanup(self.upstream.close)
        self.env = {"BRAID_T004_TOKEN": TOKEN}
        self.logs = io.StringIO()

    def start(self, config=None, credential=None, upstream=None):
        proxy = cp.CredentialProxy(config or self.config, credential or cp.EnvCredential("BRAID_T004_TOKEN", self.env),
                                   connect=(upstream or self.upstream).connect, log=self.logs, bind_port=0)
        proxy.start()
        self.addCleanup(lambda: (proxy.stop("test-end"), proxy.wait(10)))
        return proxy

    def call(self, proxy, method="POST", path="/v1/messages?beta=true", host=HOST, headers=None, body=b"{}"):
        connection = http.client.HTTPConnection("127.0.0.1", proxy.port, timeout=10)
        connection.putrequest(method, path, skip_host=True, skip_accept_encoding=True)
        if host is not None:
            connection.putheader("Host", host)
        sent = dict({"Content-Length": str(len(body)), "anthropic-version": "2023-06-01",
                     "anthropic-beta": "some-capability-1", "Authorization": f"Bearer {CLIENT_TOKEN}",
                     "x-api-key": CLIENT_TOKEN}, **(headers or {}))
        for name, value in sent.items():
            if value is not None:
                connection.putheader(name, value)
        connection.endheaders(body)
        response = connection.getresponse()
        data = response.read()
        result = (response.status, dict(response.getheaders()), data)
        connection.close()
        return result

    def everything_written(self, proxy, *replies) -> bytes:
        record = json.dumps(proxy.record()).encode()
        return self.logs.getvalue().encode() + record + b"".join(
            json.dumps(h).encode() + body for _, h, body in replies)


class ForwardingTests(ProxyCase):
    def test_injects_the_credential_and_drops_the_clients(self):
        proxy = self.start()
        status, headers, body = self.call(proxy)
        self.assertEqual(status, 200)
        seen = self.upstream.requests[0]
        self.assertEqual(seen["headers"]["Authorization"], f"Bearer {TOKEN}")
        self.assertNotIn("x-api-key", {k.lower() for k in seen["headers"]})
        self.assertNotIn(CLIENT_TOKEN, json.dumps(seen["headers"]))
        self.assertEqual(seen["headers"]["anthropic-beta"], "some-capability-1")
        self.assertEqual(seen["headers"]["Host"], "api.anthropic.com")
        self.assertEqual(seen["headers"]["Accept-Encoding"], "identity")
        self.assertEqual(seen["path"], "/v1/messages?beta=true")
        self.assertEqual(self.upstream.connects, [("api.anthropic.com", 443)])
        self.assertEqual(headers.get("anthropic-ratelimit-unified-status"), "allowed")

    def test_responses_are_scrubbed_across_chunks(self):
        proxy = self.start()
        reply = self.call(proxy)
        _, headers, body = reply
        self.assertNotIn(TOKEN.encode(), body)
        self.assertIn(b"*" * len(TOKEN), body)
        self.assertNotIn(TOKEN, json.dumps(headers))
        self.assertNotIn("Set-Cookie", headers)
        self.assertNotIn("Location", headers)
        self.assertEqual(proxy.record()["scrubbedOccurrences"], 3)

    def test_the_credential_never_reaches_logs_records_or_stdout(self):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            proxy = self.start()
            replies = [self.call(proxy) for _ in range(2)] + [self.call(proxy, host="evil.example:80")]
            proxy.stop("test")
            proxy.wait(10)
        written = self.everything_written(proxy, *replies) + out.getvalue().encode() + err.getvalue().encode()
        self.assertNotIn(TOKEN.encode(), written)
        self.assertEqual(gates.credential_findings(written), [])
        self.assertNotIn(b"x-api-key", written.lower())

    def test_scanner_detects_a_proxy_that_logs_headers(self):
        """Mutation control: a proxy that logs the outgoing Authorization is caught by the T004 scan."""
        proxy = self.start()
        original = cp.CredentialProxy.log

        def leaky(self_, event, **fields):
            if event == "request" and self.upstream.requests:
                fields["authorization"] = self.upstream.requests[-1]["headers"]["Authorization"]
            original(self_, event, **fields)
        cp.CredentialProxy.log = leaky
        self.addCleanup(setattr, cp.CredentialProxy, "log", original)
        self.call(proxy)
        findings = gates.credential_findings(self.logs.getvalue().encode())
        self.assertIn("t004-canary", {f["pattern"] for f in findings})


class RefusalTests(ProxyCase):
    def assert_refused(self, proxy, status, reason, **call):
        got, _, body = self.call(proxy, **call)
        self.assertEqual((got, json.loads(body)), (status, {"error": reason}), call)

    def test_non_allowlisted_hosts_are_refused_before_any_upstream_connection(self):
        proxy = self.start()
        self.assert_refused(proxy, 403, "host-not-allowlisted", host="evil.example")
        self.assert_refused(proxy, 403, "host-not-allowlisted", host="api.anthropic.com")
        self.assert_refused(proxy, 403, "host-not-allowlisted", host=None)
        self.assert_refused(proxy, 403, "host-not-allowlisted", path="http://evil.example/v1/messages")
        self.assert_refused(proxy, 403, "absolute-form-refused", path="https://api.anthropic.com/v1/messages")
        self.assert_refused(proxy, 405, "connect-refused", method="CONNECT", path="evil.example:443", body=b"")
        self.assert_refused(proxy, 405, "method-not-allowed", method="PUT")
        self.assert_refused(proxy, 403, "path-not-allowed", path="/api/oauth/profile")
        for path in ("/v1/../api/x", "/v1/%2e%2e/api/oauth/profile", "/v1/%2E%2E%2Fapi/x", "/v1/..%2fapi/x",
                     "/v1/..\\api/x", "/v1/..;/api", "/v1/x#/../..", "/v1/./x", "/v1/messages?a=%2f"):
            self.assert_refused(proxy, 403, "path-not-allowed", path=path)
        self.assert_refused(proxy, 403, "browser-request-refused", headers={"Origin": "https://evil.example"})
        self.assert_refused(proxy, 403, "browser-request-refused", headers={"Sec-Fetch-Site": "cross-site"})
        self.assertEqual(self.upstream.connects, [])
        self.assertEqual(self.upstream.requests, [])

    def test_unallowlisted_upstream_never_starts(self):
        for config in (replace(cp.DEFAULT, upstream_host="evil.example"),
                       replace(cp.DEFAULT, upstream_allowlist=("api.anthropic.com", "evil.example"),
                               upstream_host="evil.example")):
            with self.assertRaises(ValueError):
                cp.CredentialProxy(config, cp.EnvCredential("X", {}), bind_port=0)

    def test_request_bounds(self):
        proxy = self.start(replace(self.config, max_request_bytes=64))
        self.assert_refused(proxy, 413, "request-too-large", body=b"x" * 65)
        self.assert_refused(proxy, 411, "length-required", headers={"Content-Length": None})
        self.assert_refused(proxy, 411, "length-required", headers={"Transfer-Encoding": "chunked"})
        self.assertEqual(self.upstream.requests, [])
        self.assertEqual(self.call(proxy, body=b"x" * 64)[0], 200)


class FailClosedTests(ProxyCase):
    def test_no_credential_answers_503_and_opens_no_connection(self):
        for env in ({}, {"BRAID_T004_TOKEN": ""}, {"BRAID_T004_TOKEN": "short"},
                    {"BRAID_T004_TOKEN": TOKEN + "\r\nX-Injected: 1"}, {"BRAID_T004_TOKEN": '{"json": 1}'}):
            logs_before = len(self.logs.getvalue())
            proxy = self.start(credential=cp.EnvCredential("BRAID_T004_TOKEN", env))
            got, _, body = self.call(proxy)
            self.assertEqual((got, json.loads(body)), (503, {"error": "credential-unavailable"}), env)
            self.assertNotIn("X-Injected", self.logs.getvalue()[logs_before:])
        self.assertEqual(self.upstream.connects, [])

    def test_keychain_source_reads_at_request_time_and_fails_closed(self):
        calls = []

        def run(argv, **kwargs):
            calls.append(argv)
            if len(calls) == 1:
                return subprocess.CompletedProcess(argv, 44, "", "not found")
            return subprocess.CompletedProcess(argv, 0, TOKEN + "\n", "")
        source = cp.KeychainCredential("braid-t004", run=run)
        proxy = self.start(credential=source)
        self.assertEqual(self.call(proxy)[0], 503)
        self.assertEqual(self.call(proxy)[0], 200)
        self.assertEqual(calls[0], [cp.KEYCHAIN, "find-generic-password", "-s", "braid-t004", "-w"])
        self.assertEqual(len(calls), 2)

        def broken(argv, **kwargs):
            raise subprocess.TimeoutExpired(argv, 15)
        self.assertIsNone(cp.KeychainCredential("braid-t004", run=broken)())

    def test_slow_body_times_out_without_holding_a_forward_slot(self):
        proxy = self.start(replace(self.config, client_timeout_seconds=1, max_concurrent=1))
        sock = socket.create_connection(("127.0.0.1", proxy.port), timeout=10)
        self.addCleanup(sock.close)
        sock.sendall(f"POST /v1/messages HTTP/1.1\r\nHost: {HOST}\r\nContent-Length: 100\r\n\r\nabc".encode())
        self.assertEqual(self.call(proxy)[0], 200)  # the slow client holds no forward slot
        reply = b""
        while True:  # the reply is close-delimited and may arrive in several segments
            part = sock.recv(4096)
            if not part:
                break
            reply += part
        self.assertIn(b"client-timeout", reply)
        self.assertEqual(proxy.record()["refused"], {"client-timeout": 1})

    def test_upstream_redirect_and_encoded_bodies_are_refused(self):
        for mode, reason in (("redirect", "upstream-redirect-refused"), ("gzip", "upstream-encoded-refused")):
            upstream = FakeUpstream(mode=mode)
            self.addCleanup(upstream.close)
            proxy = self.start(upstream=upstream)
            got, headers, body = self.call(proxy)
            self.assertEqual((got, json.loads(body)), (502, {"error": reason}))
            self.assertNotIn("Location", headers)

    def test_a_stream_cut_mid_response_is_counted(self):
        upstream = FakeUpstream(mode="cut")
        self.addCleanup(upstream.close)
        proxy = self.start(upstream=upstream)
        status, _, body = self.call(proxy)
        self.assertEqual(status, 200)
        self.assertNotIn(TOKEN.encode(), body)
        record = proxy.record()
        self.assertEqual((record["truncatedResponses"], record["upstreamErrors"]), (1, 1))
        self.assertNotIn(TOKEN, self.logs.getvalue())

    def test_upstream_failure_is_502_without_detail(self):
        class Down:
            def connect(self, host, port, timeout):
                raise ConnectionRefusedError(f"refused with {TOKEN}")
        proxy = self.start(upstream=Down())
        got, _, body = self.call(proxy)
        self.assertEqual((got, json.loads(body)), (502, {"error": "upstream-error"}))
        self.assertNotIn(TOKEN, self.logs.getvalue())
        self.assertIn("ConnectionRefusedError", self.logs.getvalue())


class LimitTests(ProxyCase):
    def test_response_byte_cap_is_exact(self):
        proxy = self.start(replace(self.config, max_response_bytes=10))
        status, _, body = self.call(proxy)
        self.assertEqual((status, len(body)), (200, 10))
        self.assertEqual(proxy.record()["truncatedResponses"], 1)

    def test_transient_refusals_do_not_stop_the_proxy(self):
        proxy = self.start(replace(self.config, max_refused=1))
        proxy.refused("concurrency-cap")
        proxy.refused("upstream-error")
        self.assertIsNone(proxy.record()["stopReason"])
        proxy.refused("path-not-allowed")
        self.assertEqual(proxy.wait(10)["stopReason"], "max-refused")

    def test_main_prints_the_record_on_stdout(self):
        class Stub:
            def __init__(self, config, credential, connect=None, log=None):
                self.config, self.credential = config, credential

            def start(self):
                return self

            def wait(self, timeout=None):
                return {"format": cp.FORMAT, "stopReason": "max-requests", "forwarded": 1}
        original = cp.CredentialProxy
        cp.CredentialProxy = Stub
        self.addCleanup(setattr, cp, "CredentialProxy", original)
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(cp.main(["--credential-env", "BRAID_T004_TOKEN"]), 0)
        self.assertEqual(json.loads(out.getvalue())["stopReason"], "max-requests")

    def test_shuts_down_after_max_requests(self):
        proxy = self.start(replace(self.config, max_requests=2))
        self.assertEqual(self.call(proxy, host="evil.example")[0], 403)  # a refusal spends no budget
        self.assertEqual(self.call(proxy)[0], 200)
        self.assertEqual(self.call(proxy)[0], 200)
        record = proxy.wait(10)
        self.assertEqual((record["stopReason"], record["forwarded"], record["drained"]), ("max-requests", 2, True))
        self.assertEqual(len(self.upstream.requests), 2)
        with self.assertRaises(OSError):
            self.call(proxy)

    def test_reserve_refuses_after_stop_or_budget(self):
        proxy = self.start(replace(self.config, max_requests=1))
        proxy.reserve()
        with self.assertRaises(cp.Refusal) as refused:
            proxy.reserve()
        self.assertIn(refused.exception.reason, ("shutting-down", "max-requests"))
        proxy.release()
        self.assertEqual(proxy.wait(10)["inFlight"], 0)
        with self.assertRaises(cp.Refusal) as refused:
            proxy.reserve()
        self.assertEqual(refused.exception.reason, "shutting-down")

    def test_stop_drains_a_forward_in_flight(self):
        slow = FakeUpstream(delay=1.0)
        self.addCleanup(slow.close)
        proxy = self.start(upstream=slow)
        results = []
        first = threading.Thread(target=lambda: results.append(self.call(proxy)))
        first.start()
        deadline = time.monotonic() + 5
        while not slow.requests and time.monotonic() < deadline:
            time.sleep(0.02)
        proxy.stop("test")
        record = proxy.wait(10)
        first.join(10)
        self.assertEqual((record["drained"], record["inFlight"], results[0][0]), (True, 0, 200))

    def test_refusal_cap_stops_the_proxy(self):
        proxy = self.start(replace(self.config, max_refused=3))
        for _ in range(3):
            self.call(proxy, host="evil.example")
        self.assertEqual(proxy.wait(10)["stopReason"], "max-refused")
        self.assertEqual(self.upstream.connects, [])

    def test_shuts_down_after_max_seconds(self):
        proxy = self.start(replace(self.config, max_seconds=1))
        self.assertEqual(proxy.wait(10)["stopReason"], "max-seconds")

    def test_concurrency_cap(self):
        slow = FakeUpstream(delay=1.0)
        self.addCleanup(slow.close)
        proxy = self.start(replace(self.config, max_concurrent=1), upstream=slow)
        results = []
        first = threading.Thread(target=lambda: results.append(self.call(proxy)))
        first.start()
        deadline = time.monotonic() + 5
        while not slow.requests and time.monotonic() < deadline:
            time.sleep(0.02)
        got, _, body = self.call(proxy)
        first.join(10)
        self.assertEqual((got, json.loads(body)), (503, {"error": "concurrency-cap"}))
        self.assertEqual([r[0] for r in results], [200])
        self.assertEqual(len(slow.requests), 1)


class T004BlockedTests(unittest.TestCase):
    def test_committed_outcome_is_blocked_not_failed(self):
        committed = json.loads(gates.T004_OUTCOME.read_text(encoding="utf-8"))
        self.assertEqual(committed, gates.t004_blocked_record())
        self.assertEqual((committed["status"], committed["reason"], committed["isFailure"]),
                         ("blocked", "terms-blocked", False))
        self.assertIs(committed["authenticationAttempted"], False)
        for source in committed["sources"]:
            self.assertTrue((ROOT / source).is_file(), source)

    def test_run_refuses_with_terms_blocked_and_records_nothing(self):
        directory = Path(self.enterContext(tempfile.TemporaryDirectory()))
        target = directory / "record.json"
        evidence = {gate: directory / f"{gate}.json" for gate in gates.GATE_ORDER}
        for gate in gates.GATE_ORDER:
            evidence[gate].write_text(json.dumps({"status": "passed"}))
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            code = gates.main(["--gate", "T004", "--run", "--route", "host-proxy", "--evidence", str(target)],
                              runner=lambda *a: self.fail("ran a command"), commit="d" * 40,
                              gate_evidence=evidence)
        self.assertEqual(code, 2)
        self.assertIn("REFUSED: terms-blocked", err.getvalue())
        self.assertFalse(target.exists())

    def test_without_the_outcome_the_old_blockers_apply(self):
        """A missing or malformed outcome never opens the gate: --run falls back to the blocker refusal."""
        directory = Path(self.enterContext(tempfile.TemporaryDirectory()))
        target = directory / "record.json"
        evidence = {gate: directory / f"{gate}.json" for gate in gates.GATE_ORDER}
        for gate in gates.GATE_ORDER:
            evidence[gate].write_text(json.dumps({"status": "passed"}))
        original = gates.T004_OUTCOME
        self.addCleanup(setattr, gates, "T004_OUTCOME", original)
        outcome = directory / "outcome.json"
        for content in (None, "garbage", "[]", json.dumps({"status": "passed"}),
                        json.dumps({"status": "blocked", "reason": "other"})):
            if content is None:
                outcome.unlink(missing_ok=True)
            else:
                outcome.write_text(content)
            gates.T004_OUTCOME = outcome
            self.assertFalse(gates.t004_blocked(), content)
            err = io.StringIO()
            with contextlib.redirect_stderr(err):
                code = gates.main(["--gate", "T004", "--run", "--route", "host-proxy", "--evidence", str(target)],
                                  runner=lambda *a: self.fail("ran a command"), commit="d" * 40,
                                  gate_evidence=evidence)
            self.assertEqual(code, 2, content)
            self.assertIn("T004 is blocked on owner decisions", err.getvalue())
            self.assertNotIn("terms-blocked", err.getvalue())
            self.assertFalse(target.exists())

    def test_the_plan_and_dry_run_name_the_outcome(self):
        plan = gates.gate_plan("T004", gates.PINS, "d" * 40)["runPlan"]
        self.assertIn("terms-blocked", plan["outcome"])
        self.assertIn("terms-blocked", plan["runs"][0])
        target = Path(self.enterContext(tempfile.TemporaryDirectory())) / "plan.json"
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            gates.main(["--gate", "T004", "--evidence", str(target)], runner=lambda *a: self.fail("ran"),
                       commit="d" * 40)
        self.assertIn("blocked: terms-blocked", out.getvalue())


class ConfigTests(unittest.TestCase):
    def test_default_is_clean_and_matches_t006(self):
        self.assertEqual(cp.config_problems(cp.DEFAULT), [])
        self.assertEqual(cp.LISTEN_PORT, gates.T006_CONTROL_PORT)
        self.assertEqual(cp.CLIENT_HOST, gates.T006_CONTROL_HOST)

    def test_wired_into_the_t004_plan(self):
        config = gates.t004_config()
        self.assertEqual(config["route"], "host-proxy")
        self.assertEqual(config["proxy"]["scriptSha256"], gates.file_sha256(gates.PROXY_SCRIPT))
        self.assertEqual(config["proxy"]["defaults"]["upstream_allowlist"], ["api.anthropic.com"])
        self.assertEqual(gates.offline_checks("T004", gates.PINS)["proxy"], [])
        plan = gates.gate_plan("T004", gates.PINS, "d" * 40)["runPlan"]
        self.assertIn("--route host-proxy", plan["command"])
        self.assertTrue(any("credential_proxy.py" in step for step in plan["runs"]))
        original = cp.DEFAULT
        self.addCleanup(setattr, cp, "DEFAULT", original)
        cp.DEFAULT = replace(original, listen_host="0.0.0.0")
        self.assertNotEqual(gates.offline_checks("T004", gates.PINS)["proxy"], [])

    def test_mutations_refuse(self):
        mutations = {
            "listen_host": "0.0.0.0", "listen_port": 8080, "upstream_host": "evil.example", "upstream_port": 80,
            "upstream_allowlist": ("api.anthropic.com", "evil.example"), "path_prefixes": ("/",),
            "methods": ("GET", "POST", "CONNECT"), "max_request_bytes": 0, "client_timeout_seconds": 0,
            "upstream_timeout_seconds": 10**6, "max_concurrent": 0, "max_requests": cp.HARD_MAX_REQUESTS + 1,
            "max_seconds": True, "max_response_bytes": 0, "request_deadline_seconds": 0, "max_connections": 0,
            "max_refused": 0,
        }
        for name, value in mutations.items():
            self.assertNotEqual(cp.config_problems(replace(cp.DEFAULT, **{name: value})), [], name)

    def test_credential_sources(self):
        with self.assertRaises(ValueError):
            cp.EnvCredential("lower-case")
        with self.assertRaises(ValueError):
            cp.KeychainCredential("")
        self.assertNotIn(TOKEN, json.dumps(cp.EnvCredential("BRAID_T004_TOKEN", {"BRAID_T004_TOKEN": TOKEN})
                                           .describe()))

    def test_command_line_refuses_without_exactly_one_source(self):
        def forbidden(*args, **kwargs):
            raise AssertionError("the proxy was built")
        original = cp.CredentialProxy
        cp.CredentialProxy = forbidden
        self.addCleanup(setattr, cp, "CredentialProxy", original)
        for argv in ([], ["--credential-env", "A", "--keychain-service", "s"], ["--credential-env", "bad name"]):
            self.assertEqual(cp.main(argv), 2, argv)
        with self.assertRaises(SystemExit), contextlib.redirect_stderr(io.StringIO()):
            cp.main(["--credential-env", "A", "--max-requests", "5"])  # the bounds are not flags

    def test_scrubber_unit(self):
        scrub = cp.Scrubber(TOKEN)
        stream = (b"x" + TOKEN.encode()) * 3
        out = b"".join(scrub.feed(stream[i:i + 5]) for i in range(0, len(stream), 5)) + scrub.flush()
        self.assertEqual(out, (b"x" + b"*" * len(TOKEN)) * 3)
        self.assertEqual(scrub.hits, 3)
        slashed = "abcdefgh/ijklmnop+qrst="
        scrub = cp.Scrubber(slashed)
        for form in (slashed, "abcdefgh%2Fijklmnop%2Bqrst%3D", "abcdefgh%2fijklmnop%2bqrst%3d",
                     "abcdefgh\\/ijklmnop+qrst="):
            self.assertNotIn(form.encode(), scrub.feed(b"<" + form.encode() + b">") + scrub.flush(), form)
        self.assertEqual(scrub.feed(b"event: done\n\n"), b"event: done\n\n")  # nothing held back
        mixed = cp.Scrubber("AbCd/EfGh+IjKl=MnOp")
        out = mixed.feed(b"<AbCd%2fEfGh%2bIjKl%3dMnOp>") + mixed.flush()
        self.assertNotIn(b"AbCd", out)
        cut = cp.Scrubber(TOKEN)  # a stream that ends inside the token sends no part of it
        out = cut.feed(b"data: " + TOKEN[:-1].encode()) + cut.flush()
        self.assertEqual(out, b"data: " + b"*" * (len(TOKEN) - 1))


if __name__ == "__main__":
    unittest.main()
