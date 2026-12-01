# SPDX-License-Identifier: AGPL-3.0-only
"""SPEC-086 T008: loopback-only OTLP/HTTP JSON export (procedure_007, procedure_015).

Every listener is a standard-library server bound to a loopback literal; nothing leaves the
machine. Listeners record span ids and counts only, never span values.
"""
from __future__ import annotations

from contextlib import redirect_stdout
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import io
import json
import os
import socket
import threading
import unittest
from unittest import mock

from agent_braid import harness_otel_export as export
from agent_braid import harness_otel_store as store
from agent_braid.cli import main
from tests.test_harness_otel_store import Base


def otel_file(n: int) -> bytes:
    from agent_braid import harness_otel as otel
    return otel.serialize([], service_version=f"0.1.{n}")


class Listener:
    """Loopback receiver; ``mode`` is ok, refuse, withhold (store body, drop the ack) or redirect."""

    def __init__(self, mode="ok", host="127.0.0.1", location=""):
        self.mode, self.location, self.ids, self.posts = mode, location, [], 0
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_POST(self):
                body = self.rfile.read(int(self.headers["Content-Length"]))
                outer.posts += 1
                for group in json.loads(body)["resourceSpans"]:
                    for scope in group["scopeSpans"]:
                        outer.ids.extend(s["spanId"] for s in scope["spans"])
                if outer.mode == "withhold":
                    self.close_connection = True
                    self.connection.shutdown(socket.SHUT_RDWR)
                    return
                code = {"ok": 200, "refuse": 503, "redirect": 307}[outer.mode]
                self.send_response(code)
                if outer.mode == "redirect":
                    self.send_header("Location", outer.location)
                self.send_header("Content-Length", "0")
                self.end_headers()

        family = socket.AF_INET6 if ":" in host else socket.AF_INET
        server_class = type("Server", (ThreadingHTTPServer,), {"address_family": family})
        self.server = server_class((host, 0), Handler)
        self.port = self.server.server_address[1]
        self.url = f"http://{'[' + host + ']' if ':' in host else host}:{self.port}/v1/traces"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def close(self):
        self.server.shutdown()
        self.server.server_close()

    def duplicates(self) -> int:
        return len(self.ids) - len(set(self.ids))


class ExportTests(Base):
    def listener(self, *args, **kwargs) -> Listener:
        item = Listener(*args, **kwargs)
        self.addCleanup(item.close)
        return item

    def export(self, url) -> tuple[int, dict]:
        out = io.StringIO()
        with redirect_stdout(out):
            code = main(["trace", "export", "--endpoint", url])
        return code, json.loads(out.getvalue())

    def test_delivery_only_by_the_export_command_and_never_resent(self):
        """procedure_007: derive sends nothing; export sends once; a second pass sends nothing."""
        receiver = self.listener()
        self.assertEqual(self.derive()[0], 0)
        self.assertEqual(receiver.posts, 0)
        code, out = self.export(receiver.url)
        self.assertEqual((code, out["export"]), (0, {"sent": 1, "pending": 0}))
        self.assertIs(out["executionAuthorization"], False)
        self.assertEqual(receiver.posts, 1)
        self.assertEqual(self.export(receiver.url)[1]["export"]["sent"], 0)
        self.assertEqual(receiver.posts, 1)
        self.assertEqual(store.SpanStore().summary()["pendingExportFiles"], 0)

    def test_resend_control_without_the_marker(self):
        """Mutation control: without the success marker the same file is sent again."""
        receiver = self.listener()
        self.derive()
        self.export(receiver.url)
        [marker] = self.spans.glob("*" + store.EXPORTED_SUFFIX)
        marker.unlink()
        self.export(receiver.url)
        self.assertEqual(receiver.posts, 2)
        self.assertEqual(receiver.duplicates(), len(set(receiver.ids)))

    def test_refusal_unreachable_and_withheld_ack_stay_pending_and_retry_same_ids(self):
        self.derive()
        withheld = self.listener("withhold")
        code, out = self.export(withheld.url)
        self.assertEqual((code, out["reason"], out["export"]), (2, "endpoint-unreachable",
                                                                 {"sent": 0, "pending": 1}))
        refused = self.listener("refuse")
        code, out = self.export(refused.url)
        self.assertEqual((code, out["reason"]), (2, "endpoint-refused"))
        closed = Listener()
        closed.close()
        self.assertEqual(self.export(closed.url)[1]["reason"], "endpoint-unreachable")
        good = self.listener()
        self.assertEqual(self.export(good.url)[0], 0)
        self.assertEqual(sorted(good.ids), sorted(withheld.ids))  # same ids on retry
        self.assertEqual(sorted(refused.ids), sorted(good.ids))
        # A receiver that stored the withheld body sees the retry as a duplicate by id.
        withheld.ids.extend(good.ids)
        self.assertEqual(withheld.duplicates(), len(good.ids))

    def test_redirect_is_not_followed_and_stays_pending(self):
        """procedure_015: the redirect destination receives no request."""
        target = self.listener()
        origin = self.listener("redirect", location=target.url)
        self.derive()
        code, out = self.export(origin.url)
        self.assertEqual((code, out["reason"], out["export"]["pending"]), (2, "redirect-refused", 1))
        self.assertEqual((origin.posts, target.posts), (1, 0))

    def test_ipv6_loopback_literal(self):
        if not socket.has_ipv6:
            self.skipTest("no IPv6")
        try:
            receiver = self.listener(host="::1")
        except OSError:
            self.skipTest("::1 unavailable")
        self.derive()
        self.assertEqual(self.export(receiver.url)[0], 0)
        self.assertEqual(receiver.posts, 1)

    def test_full_store_of_exported_files_stays_usable(self):
        """Markers do not count against the span-file cap: status, export and purge still run."""
        receiver = self.listener()
        target = store.SpanStore(self.spans)
        with mock.patch.object(store, "MAX_FILES", 3):
            for n in range(3):
                target.write(otel_file(n))
            self.assertEqual(self.export(receiver.url)[1]["export"]["sent"], 3)
            self.assertEqual(target.summary()["exportedFiles"], 3)
            self.assertEqual(self.export(receiver.url)[0], 0)
            self.assertEqual(target.purge()["removedFiles"], 3)

    def test_stopped_pass_keeps_sent_files_marked_and_retries_only_the_rest(self):
        """procedure_007 across files: one 2xx, then a refusal; the retry sends only the second."""
        target = store.SpanStore(self.spans)
        target.write(otel_file(1))
        target.write(otel_file(2))
        receiver = self.listener()
        real = receiver.mode

        def flip(*args):
            receiver.mode = "refuse" if receiver.posts >= 1 else real
        original = export._sender

        def sender(host, port, path):
            send = original(host, port, path)

            def wrapped(body):
                flip()
                send(body)
            return wrapped
        with mock.patch.object(export, "_sender", sender):
            code, out = self.export(receiver.url)
        self.assertEqual((code, out["reason"], out["export"]), (2, "endpoint-refused",
                                                                 {"sent": 1, "pending": 1}))
        self.assertEqual(len(list(self.spans.glob("*" + store.EXPORTED_SUFFIX))), 1)
        receiver.mode, posts = "ok", receiver.posts
        self.assertEqual(self.export(receiver.url)[1]["export"], {"sent": 1, "pending": 0})
        self.assertEqual(receiver.posts, posts + 1)

    def test_status_is_checked_before_the_marker(self):
        """Mutation control: a sender that ignores the status marks a refused file as sent."""
        self.derive()
        refused = self.listener("refuse")
        with mock.patch.object(export, "_sender", lambda *a: (lambda body: None)):
            self.assertEqual(self.export(refused.url)[1]["export"]["pending"], 0)

    def test_marker_write_failure_is_reported_and_the_file_stays_pending(self):
        self.derive()
        receiver = self.listener()
        real = store.os.open

        def no_marker(path, flags, *args, **kwargs):
            if str(path).endswith(store.EXPORTED_SUFFIX):
                raise OSError(28, "No space left on device")
            return real(path, flags, *args, **kwargs)
        with mock.patch.object(store.os, "open", no_marker):
            code, out = self.export(receiver.url)
        self.assertEqual((code, out["reason"], out["export"]), (2, "marker-write-failed",
                                                                 {"sent": 1, "pending": 1}))
        self.assertEqual(self.export(receiver.url)[0], 0)
        self.assertEqual(receiver.duplicates(), len(set(receiver.ids)))  # resent, same ids

    def test_otel_environment_never_redirects_export(self):
        decoy, receiver = self.listener(), self.listener()
        self.derive()
        with mock.patch.dict(os.environ, {"OTEL_EXPORTER_OTLP_ENDPOINT": decoy.url,
                                          "OTEL_EXPORTER_OTLP_TRACES_ENDPOINT": decoy.url,
                                          "http_proxy": decoy.url, "HTTP_PROXY": decoy.url}):
            self.assertEqual(self.export(receiver.url)[0], 0)
        self.assertEqual((decoy.posts, receiver.posts), (0, 1))

    def test_body_bound(self):
        receiver = self.listener()
        self.derive()
        size = store.SpanStore().summary()["bytes"]
        with mock.patch.object(export, "MAX_BODY_BYTES", size - 1):
            code, out = self.export(receiver.url)
        self.assertEqual((code, out["reason"], receiver.posts), (2, "body-too-large", 0))
        with mock.patch.object(export, "MAX_BODY_BYTES", size):
            self.assertEqual(self.export(receiver.url)[0], 0)  # at the bound: sent
        self.assertEqual(receiver.posts, 1)
        # Control: the over-bound body is refused only by the guard; without it, it is sent.
        target = store.SpanStore(self.spans)
        target.write(otel_file(9))
        big = len(otel_file(9))
        with mock.patch.object(export, "MAX_BODY_BYTES", big - 1):
            self.assertEqual(self.export(receiver.url)[1]["reason"], "body-too-large")
        self.assertEqual(self.export(receiver.url)[0], 0)
        self.assertEqual(receiver.posts, 2)


class EndpointTests(unittest.TestCase):
    DENIED = ("http://localhost:4318/v1/traces", "http://example.com/v1/traces",
              "http://10.0.0.1:4318/", "http://[::ffff:127.0.0.1]:4318/", "http://127.1:4318/",
              "http://0.0.0.0:4318/", "https://127.0.0.1:4318/", "http://user@127.0.0.1:4318/",
              "http://127.0.0.1:4318/?q=1", "http://[0:0::1]:4318/", "http://127.0.0.2:4318/",
              "ftp://127.0.0.1/", "http://127.0.0.1:99999/", "not a url", "http://127.0.0.1:0/",
              "http://127.0.0.1:4318/\u00e9", "http://127.0.0.1:4318/a b", "http://[::1%lo0]:4318/")

    def test_denied_destinations_never_reach_a_resolver_or_socket(self):
        with mock.patch.object(socket, "getaddrinfo", side_effect=AssertionError) as resolver, \
                mock.patch.object(socket, "create_connection", side_effect=AssertionError) as dial:
            for url in self.DENIED:
                with self.subTest(url=url):
                    with self.assertRaises(store.StoreError) as caught:
                        export.export(url, store.SpanStore(mock.sentinel.unused))
                    self.assertIn(caught.exception.reason, ("endpoint-invalid", "endpoint-not-loopback"))
        self.assertEqual((resolver.call_count, dial.call_count), (0, 0))

    def test_accepted_literals(self):
        self.assertEqual(export.endpoint("http://127.0.0.1:4318/v1/traces"),
                         ("127.0.0.1", 4318, "/v1/traces"))
        self.assertEqual(export.endpoint("http://[::1]:4318/v1/traces"), ("::1", 4318, "/v1/traces"))

    def test_loopback_guard_control(self):
        """Mutation control: with the allowed set widened, the dialer spy does see the call."""
        with mock.patch.object(export, "LOOPBACK", (*export.LOOPBACK,
                                                    export.ipaddress.ip_address("10.0.0.1"))), \
                mock.patch.object(socket, "create_connection", side_effect=OSError) as dial:
            send = export._sender(*export.endpoint("http://10.0.0.1:4318/"))
            with self.assertRaises(store.StoreError):
                send(b"{}")
        self.assertEqual(dial.call_count, 1)

    def test_otel_variables_are_never_read(self):
        source = (export.__file__, store.__file__)
        for path in source:
            with open(path) as handle:
                text = handle.read()
            self.assertNotIn("os.environ", text)
            self.assertNotIn("getenv", text)


if __name__ == "__main__":
    unittest.main()
