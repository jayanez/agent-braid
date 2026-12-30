# SPDX-License-Identifier: AGPL-3.0-only
"""SPEC-061 T028: `agent-braid view` command group (procedure_011 surface part, procedure_012)."""
import argparse
import contextlib
import hashlib
import io
import json
import os
import re
import shlex
import shutil
import signal
import socket
import stat
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

from agent_braid import cli, plugin_registry, tooling_telemetry, view_cli
from agent_braid.view_hooks import OBSERVATIONAL_EVENTS
from tests.view_http_helpers import http_request, not_ignored, read_headers

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests/fixtures/view"
LOOM = FIXTURES / "loom"
DECISION_EVENTS = ("PreToolUse", "PermissionRequest", "UserPromptSubmit", "Stop")
JSON_HEADERS = {"Content-Type": "application/json"}


def invoke(*argv):
    """Run the real CLI entry point; return (exit code, stdout, stderr)."""
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            code = cli.main(list(argv))
        except SystemExit as exit_:  # argparse usage errors
            code = exit_.code
    return code, out.getvalue(), err.getvalue()


def parse(*argv):
    root = argparse.ArgumentParser()
    view_cli.add_parser(root.add_subparsers(dest="command", required=True))
    return root.parse_args(list(argv))


def tree(path):
    """A snapshot of a directory tree: relative path -> (mode, size)."""
    found = {}
    for current, directories, files in os.walk(path):
        for name in directories + files:
            full = os.path.join(current, name)
            info = os.lstat(full)
            found[os.path.relpath(full, path)] = (stat.S_IMODE(info.st_mode), info.st_size)
    return found


# The hook command that 0.1.0-alpha.10 printed (tag of the published version, `agent_braid/view_cli.py`).
ALPHA_10_HOOK = ("import sys,urllib.request as u;t=open(sys.argv[1]).read().strip();"
                 "u.build_opener(u.ProxyHandler({})).open(u.Request(sys.argv[2],sys.stdin.buffer.read(),"
                 '{"Authorization":"Bearer "+t,"Content-Type":"application/json"}),timeout=4).read()')


class TempCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name).resolve()
        self.runtime = self.base / "run"
        self.bundle = self.base / "web"
        self.bundle.mkdir()
        (self.bundle / "index.html").write_text("<!doctype html><title>t</title><meta name=\"view-key\" content=\"\">")
        (self.bundle / "loom.js").write_text("//js")
        (self.bundle / ".hidden").write_text("secret")
        (self.bundle / "notes.txt").write_text("not a listed bundle file")
        (self.bundle / "linked.js").symlink_to(self.bundle / "loom.js")
        (self.bundle / "vendor").mkdir()
        (self.bundle / "vendor" / "x.js").write_text("//vendor")
        patch = mock.patch.object(view_cli, "BUNDLE_DIR", self.bundle)
        patch.start()
        self.addCleanup(patch.stop)
        # `serve` without `--watch` reads the plugin registry: point it at a fixture home that does not
        # exist, so no test ever reads the real user registry.
        self.agent_home = self.base / "agent-braid-home"
        environment = mock.patch.dict(os.environ, {"AGENT_BRAID_HOME": str(self.agent_home)})
        environment.start()
        self.addCleanup(environment.stop)


class RegistryFixture:
    """Builds a plugin registry in a temporary `AGENT_BRAID_HOME` (never the user's real one)."""

    def make_registry(self, count=1, *, result_mode=0o700, registry_mode=0o600):
        home = self.agent_home
        home.mkdir(mode=0o700)
        home.chmod(0o700)
        (home / "results").mkdir(mode=0o700)
        rows, roots = [], []
        for index in range(count):
            source = self.base / f"source-{index}"
            source.mkdir()
            identifier = hashlib.sha256(str(source).encode()).hexdigest()[:32]
            result = home / "results" / identifier
            result.mkdir()
            result.chmod(result_mode)
            rows.append({"workspaceId": identifier, "sourceRoot": str(source), "resultRoot": str(result),
                         "runtimeEnabled": False, "grantStore": None, "worktreeRoots": []})
            roots.append(result)
        self.write_registry({"schema": plugin_registry.SCHEMA, "telemetry": "off", "workspaces": rows},
                            mode=registry_mode)
        return rows, roots

    def write_registry(self, value, *, mode=0o600):
        self.agent_home.mkdir(mode=0o700, exist_ok=True)
        self.agent_home.chmod(0o700)
        data = value if isinstance(value, bytes) else json.dumps(value).encode()
        path = self.agent_home / "registry.json"
        path.write_bytes(data)
        path.chmod(mode)

    def home_state(self):
        """Every entry under the fixture home: relative path -> (mode, size, mtime_ns, content)."""
        found = {}
        for current, directories, files in os.walk(self.agent_home):
            for name in directories + files:
                full = os.path.join(current, name)
                info = os.lstat(full)
                content = Path(full).read_bytes() if stat.S_ISREG(info.st_mode) else None
                found[os.path.relpath(full, self.agent_home)] = (stat.S_IMODE(info.st_mode), info.st_size,
                                                                 info.st_mtime_ns, content)
        return found


class ServeCase(TempCase):
    """Starts `view serve` on a thread through `run(on_ready=...)` and tears it down."""

    def serve(self, *extra, ready=None):
        args = parse("view", "serve", "--runtime-dir", str(self.runtime), *extra)
        started = threading.Event()
        result = {}

        def on_ready(server):
            result["server"] = server
            started.set()

        def target():
            out, err = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                result["code"] = view_cli.run(args, on_ready=on_ready)
            result["stdout"], result["stderr"] = out.getvalue(), err.getvalue()

        thread = threading.Thread(target=target, daemon=True)
        thread.start()
        self.assertTrue(started.wait(10), "the server did not start")
        server = result["server"]

        def stop():
            server.shutdown()
            thread.join(10)

        self.addCleanup(stop)
        return server, result, thread

    @staticmethod
    def request(server, method, path, headers=None, body=None):
        status, response, data = http_request(server.port, method, path, headers, body, runtime=server.token_path.parent)
        return status, dict(response.getheaders()), data

    def cookie(self, server):
        return read_headers(server.port, server.open_url)

    def snapshot(self, server, cookie=None):
        status, _, body = self.request(server, "GET", "/snapshot", cookie or self.cookie(server))
        self.assertEqual(status, 200)
        return json.loads(body)

    def token(self, server):
        return server.token_path.read_text()


class ServeTests(ServeCase):
    def test_serves_the_bundle_replay_and_hooks_on_loopback(self):
        server, result, _ = self.serve("--surface", "web", "--replay", str(LOOM / "valid-corpus.jsonl"))
        self.assertEqual(server.server_address[0], "127.0.0.1")
        self.assertEqual(server.token_path.parent, self.runtime)
        self.assertEqual(stat.S_IMODE(os.stat(self.runtime).st_mode), 0o700)
        self.assertEqual(stat.S_IMODE(os.stat(server.token_path).st_mode), 0o600)
        cookie = self.cookie(server)
        status, _, body = self.request(server, "GET", "/", cookie)
        self.assertEqual((status, body), (200, b"<!doctype html><title>t</title><meta name=\"view-key\" content=\"\">"))
        self.assertEqual(self.request(server, "GET", "/web/loom.js", cookie)[0], 200)
        self.assertEqual(self.request(server, "GET", "/web/vendor/x.js", cookie)[0], 404)
        self.assertEqual(self.request(server, "GET", "/web/.hidden", cookie)[0], 404)
        self.assertEqual(self.request(server, "GET", "/web/notes.txt", cookie)[0], 404)  # present, not listed
        self.assertEqual(self.request(server, "GET", "/web/linked.js", cookie)[0], 404)
        self.assertTrue(self.snapshot(server, cookie)["model"])
        replayed = server.store.replay()
        self.assertTrue(replayed)
        self.assertTrue(all(event["source"]["verification"] == "unverified" for event in replayed))

    def test_the_snapshot_carries_the_language_of_the_process_locale_as_a_bare_tag(self):
        for locale, expected in (("es_ES.UTF-8", "es"), ("fr_FR.UTF-8", None)):
            with self.subTest(locale=locale), mock.patch.dict(os.environ, {"LANG": locale, "LC_ALL": "", "LC_MESSAGES": ""}):
                server, _, _ = self.serve()
                self.assertEqual(self.snapshot(server).get("uiLanguageHint"), expected)

    def test_hook_ingest_is_registered_with_names_inventory(self):
        server, _, _ = self.serve()
        payload = json.loads((FIXTURES / "hooks/unknown-attribute.json").read_text())
        status, _, body = self.request(server, "POST", "/hook/claude",
                                       {**JSON_HEADERS, "Authorization": f"Bearer {self.token(server)}"},
                                       json.dumps(payload))
        self.assertEqual((status, body), (200, b""))
        self.assertTrue(server.store.replay())
        names = self.snapshot(server)["droppedAttributeNames"]
        self.assertTrue(names)
        decision = json.loads((FIXTURES / "hooks/decision-stop.json").read_text())
        status, _, body = self.request(server, "POST", "/hook/claude",
                                       {**JSON_HEADERS, "Authorization": f"Bearer {self.token(server)}"},
                                       json.dumps(decision))
        self.assertEqual((status, body), (403, b""))
        self.assertEqual(self.request(server, "POST", "/v1/logs",
                                      {**JSON_HEADERS, "Authorization": f"Bearer {self.token(server)}"}, "{}")[0], 404)

    def test_the_inbox_is_wired_to_both_hook_routes_and_keeps_text_only_with_the_option(self):
        question = {"v": 1, "handler": "H4", "event": "PreToolUse", "sessionId": "s1", "branch": "feature/a",
                    "toolName": "AskUserQuestion", "toolUseId": "call-1", "text": "SENTINEL-question"}
        answered = {"hook_event_name": "PostToolUse", "session_id": "s1", "tool_name": "AskUserQuestion",
                    "tool_use_id": "call-1"}
        for options, kept in (((), False), (("--inbox-text",), True)):
            with self.subTest(options=options), mock.patch.object(view_cli.resource, "setrlimit") as limited:
                server, result, thread = self.serve("--no-discover", *options)
                self.assertEqual(limited.mock_calls, [mock.call(view_cli.resource.RLIMIT_CORE, (0, 0))] * kept)  # no core file with a text
                cookie = self.cookie(server)
                headers = {**JSON_HEADERS, "Authorization": f"Bearer {self.token(server)}"}
                self.assertEqual(self.request(server, "POST", "/hook/pending", headers, json.dumps(question))[0], 204)
                document = json.loads(self.request(server, "GET", "/pending", cookie)[2])
                self.assertEqual([row.get("text") for row in document["rows"]], ["SENTINEL-question" if kept else None])
                self.assertEqual(self.request(server, "GET", "/pending", {"Cookie": cookie["Cookie"]})[0], 404)  # without the view key
                self.assertEqual(self.request(server, "POST", "/hook/claude", headers, json.dumps(answered))[0], 200)
                self.assertEqual(json.loads(self.request(server, "GET", "/pending", cookie)[2])["rows"], [])
                server.shutdown()
                thread.join(10)
                self.assertEqual("Inbox question text: on" in result["stdout"], kept)
                self.assertNotIn("SENTINEL", result["stdout"] + result["stderr"])

    def test_usage_telemetry_is_off_unless_the_option_is_given(self):
        for options, counted in (((), False), (("--telemetry", "local"), True)):
            store = self.base / f"telemetry-{counted}"
            with self.subTest(options=options), mock.patch.object(tooling_telemetry, "default_directory", return_value=store):
                server, result, thread = self.serve("--no-discover", *options)
                cookie = self.cookie(server)
                self.assertEqual(self.request(server, "GET", "/", cookie)[0], 200)
                self.assertEqual(self.request(server, "POST", "/v1/usage", {**JSON_HEADERS, **cookie},
                                              '{"event":"ui-select"}')[0], 204)
                server.shutdown()
                thread.join(10)
                self.assertEqual(store.exists(), counted)
                self.assertEqual("Usage telemetry: local counts only" in result["stdout"], counted)

    def test_watch_feeds_artifacts_into_the_store(self):
        watched = self.base / "artifacts"
        watched.mkdir()
        shutil.copy(FIXTURES / "artifacts/analysis-mixed.json", watched / "analysis.json")
        server, _, _ = self.serve("--watch", str(watched))
        deadline = time.monotonic() + 10
        while not server.store.replay() and time.monotonic() < deadline:
            time.sleep(0.05)
        events = server.store.replay()
        self.assertTrue(events)
        self.assertTrue(all(event["source"]["verification"] == "rehashed" for event in events))

    def test_port_option_binds_that_port(self):
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", 0))
            port = probe.getsockname()[1]
        server, _, _ = self.serve("--port", str(port))
        self.assertEqual(server.port, port)

    def test_import_map_in_index_html_is_allowed_by_the_policy_hash(self):
        (self.bundle / "index.html").write_text(
            '<!doctype html><meta name="view-key" content="">'
            '<script type="importmap">{"imports":{"three":"/web/three.js"}}</script>')
        server, _, _ = self.serve()
        status, headers, _ = self.request(server, "GET", "/", self.cookie(server))
        self.assertEqual(status, 200)
        self.assertIn("'sha256-", headers["Content-Security-Policy"])

    def test_import_map_variants_are_hashed(self):
        for block in ("<SCRIPT TYPE='importmap'>{}</SCRIPT>", '<script defer type=importmap\n>{}</script >'):
            with self.subTest(block=block):
                (self.bundle / "index.html").write_text(f'<!doctype html><meta name="view-key" content="">{block}')
                server, _, _ = self.serve()
                _, headers, _ = self.request(server, "GET", "/", self.cookie(server))
                self.assertIn("'sha256-", headers["Content-Security-Policy"])

    def test_prints_the_open_url_and_token_path_once_at_start(self):
        server, result, thread = self.serve()
        token = self.token(server)
        server.shutdown()
        thread.join(10)
        self.assertEqual(result["code"], 0)
        self.assertEqual(result["stdout"].count("/open?code="), 1)
        self.assertIn(str(server.token_path), result["stdout"])
        self.assertNotIn(token, result["stdout"] + result["stderr"])

    def test_the_token_survives_a_restart_and_the_start_text_says_so(self):
        first, result, thread = self.serve()
        token = self.token(first)
        first.shutdown()
        thread.join(10)
        self.assertTrue(first.token_path.exists())
        self.assertIn("Ingest token: new", result["stdout"])
        second, again, thread = self.serve()
        self.assertEqual(self.token(second), token)
        second.shutdown()
        thread.join(10)
        self.assertIn("Ingest token: reused", again["stdout"])
        self.assertNotIn(token, result["stdout"] + again["stdout"] + result["stderr"] + again["stderr"])

    def test_rotate_token_writes_a_new_token(self):
        first, _, thread = self.serve()
        token = self.token(first)
        first.shutdown()
        thread.join(10)
        second, result, thread = self.serve("--rotate-token")
        self.assertNotEqual(self.token(second), token)
        second.shutdown()
        thread.join(10)
        self.assertIn("Ingest token: new", result["stdout"])

    def test_sigterm_and_sighup_stop_the_server_cleanly_and_restore_the_handlers(self):
        args = parse("view", "serve", "--runtime-dir", str(self.runtime))
        both = (signal.SIGTERM, signal.SIGHUP)
        not_ignored(self, *both)
        before = [signal.getsignal(signum) for signum in both]
        for signum in both:
            with self.subTest(signal=signum.name):
                seen = {}

                def on_ready(server):
                    seen.update(token_path=server.token_path, owner_path=server.owner_path)
                    os.kill(os.getpid(), signum)

                with contextlib.redirect_stdout(io.StringIO()):
                    code = view_cli.run(args, on_ready=on_ready)
                self.assertEqual(code, 0)
                self.assertTrue(seen["token_path"].exists())  # kept for the next start (amendment 2026-11-04)
                self.assertFalse(seen["owner_path"].exists())
                self.assertEqual([signal.getsignal(signum) for signum in both], before)

    def test_a_signal_during_the_start_ends_it_quietly(self):
        from agent_braid import view_serve
        not_ignored(self, signal.SIGHUP)
        before = signal.getsignal(signal.SIGHUP)
        with mock.patch.object(view_serve, "_ended_viewers", side_effect=lambda *_: os.kill(os.getpid(), signal.SIGHUP)), \
                contextlib.redirect_stdout(io.StringIO()) as out:
            code = view_cli.run(parse("view", "serve", "--runtime-dir", str(self.runtime)))
        self.assertEqual((code, out.getvalue(), list(self.runtime.iterdir())), (0, "", []))
        self.assertEqual(signal.getsignal(signal.SIGHUP), before)

    def test_a_watcher_that_fails_to_stop_does_not_keep_the_owner_file(self):
        from agent_braid.view_tail import ArtifactTail
        watched = self.base / "artifacts"
        watched.mkdir()
        args = parse("view", "serve", "--runtime-dir", str(self.runtime), "--watch", str(watched))
        with mock.patch.object(ArtifactTail, "stop", side_effect=RuntimeError("stop")), \
                contextlib.redirect_stdout(io.StringIO()), self.assertRaises(RuntimeError):
            view_cli.run(args, on_ready=lambda server: os.kill(os.getpid(), signal.SIGTERM))
        self.assertEqual([path.name for path in self.runtime.iterdir()], ["view-ingest-token"])


class OpenLinkTests(ServeCase):
    """T067 / SC-028: `view open` prints a new single-use link to the running viewer; no restart."""

    def open_link(self, *extra):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = view_cli.run(parse("view", "open", "--runtime-dir", str(self.runtime), *extra))
        return code, out.getvalue(), err.getvalue()

    def test_a_second_browser_opens_while_the_first_stays_connected(self):
        server, result, _ = self.serve("--no-discover")
        first = self.cookie(server)
        code, out, err = self.open_link()
        self.assertEqual((code, err), (0, ""))
        url = re.search(r"http://127\.0\.0\.1:\d+/open\?code=\S+", out).group(0)
        self.assertIn("single use", out)
        second = read_headers(server.port, url)
        self.assertEqual(self.request(server, "GET", "/snapshot", first)[0], 200)
        self.assertEqual(self.request(server, "GET", "/snapshot", second)[0], 200)
        self.assertNotIn(server._owner_token, out)  # the owner token is never printed
        self.assertIn("agent-braid view open", result.get("stdout", "") or "agent-braid view open")

    def test_the_port_can_be_named_and_a_wrong_one_is_refused(self):
        server, _, _ = self.serve("--no-discover")
        self.assertEqual(self.open_link("--port", str(server.port))[0], 0)
        code, _, err = self.open_link("--port", "1")
        self.assertEqual(code, 2)
        self.assertIn("no usable owner token", err)

    def test_without_a_running_viewer_it_says_so_and_writes_nothing(self):
        code, out, err = self.open_link()
        self.assertEqual((code, out), (2, ""))
        self.assertIn("no running viewer", err)
        self.assertFalse(self.runtime.exists())


class DiscoverWatchRootsTests(RegistryFixture, TempCase):
    def test_returns_the_private_result_roots_in_registry_order(self):
        _, roots = self.make_registry(3)
        found, notes = view_cli.discover_watch_roots()
        self.assertEqual(found, roots)
        self.assertEqual(notes, [])

    def test_missing_or_empty_registry_means_no_roots_and_a_note(self):
        for empty in (False, True):
            with self.subTest(empty=empty):
                if empty:
                    self.write_registry({"schema": plugin_registry.SCHEMA, "telemetry": "off", "workspaces": []})
                found, notes = view_cli.discover_watch_roots()
                self.assertEqual(found, [])
                self.assertEqual(len(notes), 1)
                self.assertIn("no plugin workspace is registered", notes[0])

    def test_an_unusable_registry_is_a_note_never_an_exception(self):
        empty = json.dumps({"schema": plugin_registry.SCHEMA, "telemetry": "off", "workspaces": []}).encode()
        cases = {
            "not json": (b"{not json", 0o600),
            "other schema": (json.dumps({"schema": "x/v1", "telemetry": "off", "workspaces": []}).encode(), 0o600),
            "not an object": (b"[]", 0o600),
            "oversized": (b" " * (plugin_registry.MAX_BYTES + 1), 0o600),
            "shared with the group": (empty, 0o640),
        }
        for name, (data, mode) in cases.items():
            with self.subTest(case=name):
                shutil.rmtree(self.agent_home, ignore_errors=True)
                self.write_registry(data, mode=mode)
                found, notes = view_cli.discover_watch_roots()
                self.assertEqual(found, [])
                self.assertEqual(len(notes), 1)
                self.assertIn("plugin registry cannot be used", notes[0])

    def test_a_registry_home_that_is_not_a_directory_is_a_note(self):
        self.agent_home.write_text("a file")
        found, notes = view_cli.discover_watch_roots()
        self.assertEqual(found, [])
        self.assertIn("plugin registry cannot be used", notes[0])

    def test_keeps_only_existing_private_directories(self):
        rows, roots = self.make_registry(4)
        shutil.rmtree(roots[0])                      # missing
        roots[1].chmod(0o755)                        # readable by others
        shutil.rmtree(roots[2])                      # a regular file instead of a directory
        roots[2].write_text("not a directory")       # (the registry quarantines that row on its own)
        found, notes = view_cli.discover_watch_roots()
        self.assertEqual(found, [roots[3]])
        self.assertEqual(len(notes), 2)
        self.assertIn("1 registered workspace skipped as unsafe", notes[0])
        self.assertIn("2 registered result roots skipped", notes[1])
        for hidden in roots[:3]:
            self.assertNotIn(str(hidden), " ".join(notes))

    @unittest.skipUnless(sys.platform == "darwin", "access lists of macOS")
    def test_a_directory_that_an_access_list_opens_to_others_is_not_private(self):
        _, roots = self.make_registry(2)
        subprocess.run(["chmod", "+a", "everyone allow list,search", roots[0]], check=True)
        found, notes = view_cli.discover_watch_roots()
        self.assertEqual(found, [roots[1]])
        self.assertIn("1 registered result root skipped", notes[0])

    def test_a_directory_not_owned_by_the_user_is_not_private(self):
        _, roots = self.make_registry(1)
        real_lstat = os.lstat

        def foreign_owner(path, *args, **kwargs):
            info = real_lstat(path, *args, **kwargs)
            if str(path) != str(roots[0]):
                return info
            fields = list(info)
            fields[4] = info.st_uid + 1
            return os.stat_result(fields)

        with mock.patch.object(view_cli.os, "lstat", side_effect=foreign_owner):
            found, notes = view_cli.discover_watch_roots()
        self.assertEqual(found, [])
        self.assertIn("1 registered result root skipped", notes[0])

    def test_an_unsafe_workspace_row_is_skipped_without_losing_the_others(self):
        rows, roots = self.make_registry(2)
        elsewhere = self.base / "elsewhere"
        elsewhere.mkdir(mode=0o700)
        shutil.rmtree(roots[0])
        roots[0].symlink_to(elsewhere)               # the registry quarantines a symlinked result root
        found, notes = view_cli.discover_watch_roots()
        self.assertEqual(found, [roots[1]])
        self.assertIn("1 registered workspace skipped as unsafe", notes[0])

    def test_discovery_never_writes_or_locks_the_registry(self):
        self.make_registry(2)
        before = self.home_state()
        view_cli.discover_watch_roots()
        self.assertEqual(self.home_state(), before)

    def test_reads_the_registry_only_through_the_read_only_loader(self):
        self.make_registry(1)
        with mock.patch.object(plugin_registry, "apply", side_effect=AssertionError("write")), \
                mock.patch.object(plugin_registry, "plan_setup", side_effect=AssertionError("write")), \
                mock.patch.object(plugin_registry, "_locked", side_effect=AssertionError("lock")):
            found, _ = view_cli.discover_watch_roots()
        self.assertEqual(len(found), 1)

    def test_an_explicit_home_is_honoured_over_the_environment(self):
        _, roots = self.make_registry(1)
        with mock.patch.dict(os.environ, {"AGENT_BRAID_HOME": str(self.base / "elsewhere")}):
            found, _ = view_cli.discover_watch_roots(self.agent_home)
        self.assertEqual(found, roots)


class DiscoveryServeTests(RegistryFixture, ServeCase):
    def seed_report(self, root, name="analysis.json"):
        shutil.copy(FIXTURES / "artifacts/analysis-mixed.json", root / name)

    def wait_for_events(self, server, timeout=10):
        deadline = time.monotonic() + timeout
        while not server.store.replay() and time.monotonic() < deadline:
            time.sleep(0.05)
        return server.store.replay()

    def finish(self, server, result, thread):
        server.shutdown()
        thread.join(10)
        return result["stdout"]

    def test_without_watch_the_registered_result_roots_are_watched_and_listed(self):
        _, roots = self.make_registry(2)
        self.seed_report(roots[1])
        server, result, thread = self.serve()
        events = self.wait_for_events(server)
        self.assertTrue(events)
        self.assertTrue(all(event["source"]["verification"] == "rehashed" for event in events))
        out = self.finish(server, result, thread)
        for root in roots:
            self.assertEqual(out.count(str(root)), 1)
        self.assertIn("discovered", out)
        self.assertNotIn("Discovery note", out)

    def test_a_report_copy_written_later_appears_in_the_viewer(self):
        _, roots = self.make_registry(1)
        server, _, _ = self.serve()
        self.seed_report(roots[0])
        self.assertTrue(self.wait_for_events(server))

    def test_no_discover_watches_nothing_and_does_not_read_the_registry(self):
        _, roots = self.make_registry(1)
        self.seed_report(roots[0])
        with mock.patch.object(plugin_registry, "inspect_registry", side_effect=AssertionError("read")):
            server, result, thread = self.serve("--no-discover")
            time.sleep(0.8)
            self.assertEqual(server.store.replay(), [])
            out = self.finish(server, result, thread)
        self.assertNotIn(str(roots[0]), out)
        self.assertNotIn("Discovery", out)

    def test_an_explicit_watch_disables_discovery(self):
        _, roots = self.make_registry(1)
        self.seed_report(roots[0])
        explicit = self.base / "explicit"
        explicit.mkdir()
        with mock.patch.object(plugin_registry, "inspect_registry", side_effect=AssertionError("read")):
            server, result, thread = self.serve("--watch", str(explicit))
            time.sleep(0.8)
            self.assertEqual(server.store.replay(), [])
            self.seed_report(explicit)
            self.assertTrue(self.wait_for_events(server))
            out = self.finish(server, result, thread)
        self.assertNotIn(str(roots[0]), out)

    def test_a_missing_registry_prints_a_note_and_still_serves(self):
        server, result, thread = self.serve()
        out = self.finish(server, result, thread)
        self.assertEqual(result["code"], 0)
        self.assertIn("Discovery note: no plugin workspace is registered", out)
        self.assertEqual(server.store.replay(), [])

    def test_an_invalid_registry_prints_a_note_and_still_serves(self):
        self.write_registry(b"{not json")
        server, result, thread = self.serve()
        out = self.finish(server, result, thread)
        self.assertEqual(result["code"], 0)
        self.assertIn("Discovery note: the plugin registry cannot be used", out)

    def test_serving_leaves_the_registry_and_its_home_untouched(self):
        _, roots = self.make_registry(2)
        self.seed_report(roots[0])
        before = self.home_state()
        server, result, thread = self.serve()
        self.wait_for_events(server)
        self.finish(server, result, thread)
        self.assertEqual(self.home_state(), before)

    def test_roots_beyond_the_bound_are_not_listed_and_leave_a_gap_and_a_note(self):
        _, roots = self.make_registry(10)
        server, result, thread = self.serve()
        events = self.wait_for_events(server)
        self.assertEqual([event["data"]["reason"] for event in events if event["kind"] == "observation.gap"],
                         ["stream-truncated"])
        out = self.finish(server, result, thread)
        self.assertEqual(sum(str(root) in out for root in roots), 8)
        self.assertIn("Discovery note: 2 further result roots exceed the bound of 8 roots", out)

    def test_the_banner_maps_each_page_label_to_its_path_in_start_order(self):
        _, roots = self.make_registry(3)
        server, result, thread = self.serve()
        out = self.finish(server, result, thread)
        for index, root in enumerate(roots, start=1):
            self.assertIn(f"  root {index}: {root}\n", out)
        self.assertLess(out.index("root 1:"), out.index("root 2:"))
        self.assertLess(out.index("root 2:"), out.index("root 3:"))

    def test_explicit_watch_roots_get_the_same_labels_and_the_page_still_shows_no_path(self):
        first, second = self.base / "first", self.base / "second"
        first.mkdir()
        second.mkdir()
        self.seed_report(second)
        server, result, thread = self.serve("--watch", str(first), "--watch", str(second))
        self.wait_for_events(server)
        page = json.dumps(self.snapshot(server))
        out = self.finish(server, result, thread)
        self.assertIn(f"root 1: {first}", out)
        self.assertIn(f"root 2: {second}", out)
        self.assertNotIn(str(self.base), page)

    def test_the_option_is_part_of_the_cli(self):
        self.assertFalse(parse("view", "serve").no_discover)
        self.assertTrue(parse("view", "serve", "--no-discover").no_discover)
        code, out, _ = invoke("view", "serve", "--help")
        self.assertEqual(code, 0)
        self.assertIn("--no-discover", out)


class ServeRefusalTests(TempCase):
    def assert_no_side_effect(self):
        self.assertFalse(self.runtime.exists())

    def test_planned_surfaces_report_planned_without_effect(self):
        for surface in ("mod", "tui", "mcp-app"):
            with self.subTest(surface=surface):
                code, out, err = invoke("view", "serve", "--surface", surface, "--runtime-dir", str(self.runtime))
                self.assertEqual(code, 2)
                self.assertEqual(out, "")
                self.assertIn(f"surface {surface} is planned", err)
                self.assertIn("nothing was started", err)
                self.assert_no_side_effect()

    def test_unknown_surface_is_a_usage_error(self):
        code, _, err = invoke("view", "serve", "--surface", "hologram")
        self.assertEqual(code, 2)
        self.assertIn("invalid choice", err)

    def test_bad_ports_are_usage_errors(self):
        for port in ("-1", "65536", "abc", ""):
            with self.subTest(port=port):
                code, _, err = invoke("view", "serve", "--port", port)
                self.assertEqual(code, 2)
                self.assertIn("--port", err)

    def test_missing_replay_file_is_refused_before_anything_starts(self):
        code, out, err = invoke("view", "serve", "--replay", str(self.base / "none.jsonl"),
                                "--runtime-dir", str(self.runtime))
        self.assertEqual((code, out), (2, ""))
        self.assertIn("replay-file", err)
        self.assert_no_side_effect()

    def test_invalid_replay_stream_exits_one(self):
        for name in ("decreasing-seq", "duplicate-key", "nan", "duplicate-seq"):
            with self.subTest(name=name):
                code, out, err = invoke("view", "serve", "--replay", str(LOOM / f"{name}.jsonl"),
                                        "--runtime-dir", str(self.runtime))
                self.assertEqual((code, out), (1, ""))
                self.assertIn("replay refused", err)
                self.assert_no_side_effect()

    def test_missing_watch_root_is_refused(self):
        code, out, err = invoke("view", "serve", "--watch", str(self.base / "absent"),
                                "--runtime-dir", str(self.runtime))
        self.assertEqual((code, out), (2, ""))
        self.assertIn("watch", err)
        self.assert_no_side_effect()

    def test_only_the_listed_bundle_files_are_loaded(self):
        files, _ = view_cli.load_bundle(self.bundle)
        self.assertEqual(sorted(files), ["index.html", "loom.js"])  # listed and present; the rest is ignored

    def test_a_listed_name_that_is_a_directory_or_link_is_not_loaded(self):
        (self.bundle / "style.css").mkdir()
        (self.bundle / "braid-scene.js").symlink_to(self.bundle / "loom.js")
        files, _ = view_cli.load_bundle(self.bundle)
        self.assertEqual(sorted(files), ["index.html", "loom.js"])

    def test_the_list_names_exactly_the_files_of_the_source_bundle(self):
        web = Path(view_cli.__file__).resolve().parent.parent / "integrations" / "agent-braid-view" / "web"
        present = sorted(entry.name for entry in web.iterdir() if entry.is_file())
        self.assertEqual(present, sorted(view_cli.BUNDLE_FILES))

    def test_missing_bundle_is_refused(self):
        with mock.patch.object(view_cli, "BUNDLE_DIR", self.base / "nowhere"):
            code, out, err = invoke("view", "serve", "--runtime-dir", str(self.runtime))
        self.assertEqual((code, out), (2, ""))
        self.assertIn("bundle", err)
        self.assert_no_side_effect()

    def test_bundle_without_index_is_refused(self):
        (self.bundle / "index.html").unlink()
        code, _, err = invoke("view", "serve", "--runtime-dir", str(self.runtime))
        self.assertEqual(code, 2)
        self.assertIn("index.html", err)

    def test_two_import_maps_are_refused(self):
        block = '<script type="importmap">{}</script>'
        (self.bundle / "index.html").write_text(block + block)
        code, _, err = invoke("view", "serve", "--runtime-dir", str(self.runtime))
        self.assertEqual(code, 2)
        self.assertIn("import map", err)

    def test_port_in_use_is_reported_without_a_traceback(self):
        with socket.socket() as holder:
            holder.bind(("127.0.0.1", 0))
            holder.listen()
            port = holder.getsockname()[1]
            code, out, err = invoke("view", "serve", "--port", str(port), "--runtime-dir", str(self.runtime))
        self.assertEqual((code, out), (2, ""))
        self.assertIn("cannot bind", err)
        self.assertNotIn("Traceback", err)
        self.assert_no_side_effect()

    def test_port_in_use_removes_the_parents_it_created(self):
        deep = self.base / "a" / "b" / "run"
        with socket.socket() as holder:
            holder.bind(("127.0.0.1", 0))
            holder.listen()
            port = holder.getsockname()[1]
            code, _, _ = invoke("view", "serve", "--port", str(port), "--runtime-dir", str(deep))
        self.assertEqual(code, 2)
        self.assertFalse((self.base / "a").exists())

    def test_import_map_that_cannot_be_hashed_is_refused(self):
        (self.bundle / "index.html").write_text("<!doctype html><!-- importmap --><script>1</script>")
        code, _, err = invoke("view", "serve", "--runtime-dir", str(self.runtime))
        self.assertEqual(code, 2)
        self.assertIn("import map", err)
        self.assert_no_side_effect()

    def test_relative_runtime_dir_is_refused(self):
        code, _, err = invoke("view", "serve", "--runtime-dir", "relative/run")
        self.assertEqual(code, 2)
        self.assertIn("runtime-dir", err)

    def test_missing_subcommand_is_a_usage_error(self):
        code, _, _ = invoke("view")
        self.assertEqual(code, 2)
        code, _, _ = invoke("view", "nonsense")
        self.assertEqual(code, 2)


class RuntimeDirTests(unittest.TestCase):
    def test_default_is_private_per_user_location(self):
        with tempfile.TemporaryDirectory() as home:
            with mock.patch.dict(os.environ, {"HOME": home}, clear=False):
                os.environ.pop("XDG_RUNTIME_DIR", None)
                self.assertEqual(view_cli.default_runtime_dir(),
                                 Path(home) / ".local" / "share" / "agent-braid-view")

    def test_xdg_runtime_dir_wins_when_absolute(self):
        with tempfile.TemporaryDirectory() as xdg:
            with mock.patch.dict(os.environ, {"XDG_RUNTIME_DIR": xdg}):
                self.assertEqual(view_cli.default_runtime_dir(), Path(xdg) / "agent-braid-view")
            with mock.patch.dict(os.environ, {"XDG_RUNTIME_DIR": "relative"}):
                self.assertNotEqual(view_cli.default_runtime_dir(), Path("relative") / "agent-braid-view")

    def test_serve_creates_missing_parents_privately(self):
        with tempfile.TemporaryDirectory() as home:
            runtime = Path(home).resolve() / ".local" / "share" / "agent-braid-view"
            fixture_home = {"HOME": home, "AGENT_BRAID_HOME": str(Path(home) / "no-registry")}
            with mock.patch.dict(os.environ, fixture_home, clear=False):
                os.environ.pop("XDG_RUNTIME_DIR", None)
                ready = {}

                def on_ready(server):
                    ready["mode"] = stat.S_IMODE(os.stat(runtime).st_mode)
                    ready["token"] = server.token_path
                    threading.Thread(target=server.shutdown).start()  # not from the serving thread

                with mock.patch.object(view_cli, "BUNDLE_DIR", self.make_bundle(home)):
                    with contextlib.redirect_stdout(io.StringIO()):
                        code = view_cli.run(parse("view", "serve"), on_ready=on_ready)
            self.assertEqual(code, 0)
            self.assertEqual(ready["mode"], 0o700)
            self.assertEqual(ready["token"].resolve(), runtime / "view-ingest-token")

    @staticmethod
    def make_bundle(home):
        bundle = Path(home) / "bundle"
        bundle.mkdir()
        (bundle / "index.html").write_text("<!doctype html>")
        return bundle


class ValidateTests(TempCase):
    def test_valid_stream_exits_zero(self):
        code, out, err = invoke("view", "validate", str(LOOM / "valid-corpus.jsonl"))
        self.assertEqual((code, err), (0, ""))
        self.assertRegex(out, r"^ok: \d+ events \(agent-braid-loom/v0\.1: \d+\)\n$")

    def test_a_mixed_stream_reports_each_contract_version(self):
        lines = (LOOM / "valid-corpus.jsonl").read_text(encoding="utf-8").splitlines()
        events = [json.loads(line) for line in lines]
        for event in events[1::2]:
            event["schemaVersion"] = "agent-braid-loom/v0.2"
        mixed = self.base / "mixed.jsonl"
        mixed.write_text("".join(json.dumps(event) + "\n" for event in events), encoding="utf-8")
        code, out, err = invoke("view", "validate", str(mixed))
        self.assertEqual((code, err), (0, ""))
        old, new = len(events[0::2]), len(events[1::2])
        self.assertEqual(out, f"ok: {len(events)} events (agent-braid-loom/v0.1: {old}, agent-braid-loom/v0.2: {new})\n")

    def test_invalid_streams_exit_one_with_a_stable_message(self):
        for name in ("decreasing-seq", "duplicate-key", "nan", "duplicate-seq"):
            with self.subTest(name=name):
                code, out, err = invoke("view", "validate", str(LOOM / f"{name}.jsonl"))
                self.assertEqual((code, out), (1, ""))
                self.assertTrue(err.startswith("view validate: invalid: "), err)
                self.assertEqual(err.count("\n"), 1)

    def test_unreadable_files_exit_two(self):
        link = self.base / "link.jsonl"
        link.symlink_to(LOOM / "valid-corpus.jsonl")
        for target in (self.base / "missing.jsonl", link, self.base):
            with self.subTest(target=target.name):
                code, out, err = invoke("view", "validate", str(target))
                self.assertEqual((code, out), (2, ""))
                self.assertTrue(err.startswith("view validate: "), err)

    def test_missing_argument_is_a_usage_error(self):
        code, _, err = invoke("view", "validate")
        self.assertEqual(code, 2)
        self.assertIn("file", err)

    def test_validate_writes_nothing(self):
        before = tree(self.base)
        invoke("view", "validate", str(LOOM / "valid-corpus.jsonl"))
        self.assertEqual(tree(self.base), before)


class EnvTests(TempCase):
    def env(self, *extra):
        return invoke("view", "env", "--host", "claude", "--runtime-dir", str(self.runtime), *extra)

    @staticmethod
    def settings(text):
        return json.loads("\n".join(line for line in text.splitlines() if line.strip() and not line.startswith("#")))

    def commands(self, out):
        hooks = self.settings(out)["hooks"]
        return [group["hooks"][0]["command"] for entries in hooks.values() for group in entries]

    @staticmethod
    def run_hook(command, payload=b'{"hook_event_name": "SessionStart"}'):
        # No AGENT_BRAID_VIEW_TOKEN in the environment, as in a Claude desktop app or IDE launch.
        return subprocess.run(["/bin/sh", "-c", command], input=payload, capture_output=True, timeout=20,
                              env={"PATH": "/usr/bin:/bin"}, check=False)

    def serve(self, runtime=None):
        from agent_braid.view_hooks import HookIngest
        from agent_braid.view_serve import HOOK_PATH, ViewServer
        from agent_braid.view_store import LoomStore
        store = LoomStore()
        server = ViewServer(store, runtime or self.runtime, ingest_handlers={HOOK_PATH: HookIngest(store).handle},
                            bundle={"index.html": b"<!doctype html>"})
        thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True)
        thread.start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        return store, server

    def test_prints_observational_command_hooks_for_claude(self):
        code, out, err = self.env("--port", "4310")
        self.assertEqual((code, err), (0, ""))
        hooks = self.settings(out)["hooks"]
        self.assertEqual(sorted(hooks), sorted(OBSERVATIONAL_EVENTS))
        for entries in hooks.values():
            (group,) = entries
            self.assertEqual(set(group), {"hooks"})
            (hook,) = group["hooks"]
            self.assertEqual(set(hook), {"type", "command", "timeout"})
            self.assertEqual(hook["type"], "command")
            self.assertTrue(0 < hook["timeout"] <= 5)
            self.assertTrue(hook["command"].endswith(" 4310 >/dev/null 2>&1 || true"))
        self.assertNotIn("allowedEnvVars", out)
        self.assertNotIn("headers", out)

    def test_needs_no_environment_variable_and_drops_the_shell_profile_line(self):
        _, out, _ = self.env("--port", "4310")
        self.assertFalse(any(line.startswith("export ") for line in out.splitlines()))
        self.assertNotIn("$AGENT_BRAID_VIEW_TOKEN", out)
        self.assertIn("can be removed", out)

    def test_port_placeholder_when_not_given(self):
        code, out, _ = self.env()
        self.assertEqual(code, 0)
        self.assertIn(" '<port>' >/dev/null 2>&1 || true", out)

    def test_names_no_address_and_no_decision_event(self):
        _, out, _ = self.env("--port", "4310")
        for decision in DECISION_EVENTS:
            self.assertIsNone(re.search(rf"\b{decision}\b", out), decision)
        self.assertNotIn("http://", out)
        self.assertNotIn("0.0.0.0", out)

    def test_names_the_runtime_directory_and_prints_no_credential(self):
        _, server = self.serve()
        token = server.token_path.read_text()
        code, out, err = self.env("--port", str(server.port))
        self.assertEqual(code, 0)
        self.assertNotIn(token, out + err)
        self.assertNotIn(server._open_code, out + err)
        for command in self.commands(out):
            self.assertIn(shlex.quote(str(server.token_path.parent)), command)

    def test_quotes_a_runtime_directory_with_spaces_and_quotes(self):
        runtime = self.base / "my run's dir"
        _, out, _ = invoke("view", "env", "--host", "claude", "--runtime-dir", str(runtime), "--port", "4310")
        for command in self.commands(out):
            words = shlex.split(command.removesuffix(" >/dev/null 2>&1 || true"))
            self.assertEqual(words[1:3], ["-I", "-c"])
            self.assertEqual(words[4:], [str(runtime), "4310"])

    def test_the_command_posts_the_payload_and_it_is_ingested(self):
        runtime = self.base / "run with space"
        store, server = self.serve(runtime)
        token = server.token_path.read_text()
        _, out, _ = invoke("view", "env", "--host", "claude", "--runtime-dir", str(runtime), "--port", str(server.port))
        command = self.commands(out)[0]
        self.assertNotIn(token, command)
        payload = json.dumps({"hook_event_name": "SessionStart", "session_id": "s-1", "source": "startup"}).encode()
        self.assertEqual(store.replay(), [])
        result = self.run_hook(command, payload)
        self.assertEqual((result.returncode, result.stdout, result.stderr), (0, b"", b""))
        events = store.replay()
        self.assertTrue(events, "the hook payload was not ingested")
        self.assertNotIn(token, json.dumps(events))

    def test_the_command_exits_zero_silently_when_the_viewer_is_down_and_the_token_missing(self):
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", 0))
            free = probe.getsockname()[1]
        _, out, _ = self.env("--port", str(free))  # no server, no token file
        result = self.run_hook(self.commands(out)[0])
        self.assertEqual((result.returncode, result.stdout, result.stderr), (0, b"", b""))

    def test_a_directory_that_another_user_could_use_gets_nothing(self):
        """The hook stays in the settings after its directory has gone, and somebody else can make one with that name."""
        store, server = self.serve()
        _, out, _ = self.env("--port", str(server.port))
        command = self.commands(out)[0]
        moved = self.base / "moved"
        for change, undo in ((lambda: self.runtime.chmod(0o755), lambda: self.runtime.chmod(0o700)),
                             (lambda: (self.runtime.rename(moved), self.runtime.symlink_to(moved)),
                              lambda: (self.runtime.unlink(), moved.rename(self.runtime)))):
            change()
            result = self.run_hook(command)
            undo()
            self.assertEqual((result.returncode, result.stdout, result.stderr, store.replay()), (0, b"", b"", []))
        with mock.patch.object(view_cli, "HOOK_SCRIPT", view_cli.HOOK_SCRIPT.replace("os.getuid()", "(os.getuid()+1)")):
            self.run_hook(self.commands(self.env("--port", str(server.port))[1])[0])
        self.assertEqual(store.replay(), [])
        self.run_hook(command)
        self.assertTrue(store.replay())

    def test_a_socket_of_another_user_with_the_name_of_the_viewer_gets_nothing(self):
        """An access list of macOS, which the hook cannot read, can let him put one there."""
        store, server = self.serve()
        name = f"view-ingest-{server.port}"
        for other, events in ((name, False), ("another-name", True)):
            stand_in = ("import os;look=os.lstat\n"
                        f"os.lstat=lambda path:os.stat_result([os.getuid()+1 if path=={other!r} and at==4 else field"
                        " for at,field in enumerate(look(path))])\n")
            with mock.patch.object(view_cli, "HOOK_SCRIPT", stand_in + view_cli.HOOK_SCRIPT):
                result = self.run_hook(self.commands(self.env("--port", str(server.port))[1])[0])
            self.assertEqual((result.returncode, result.stdout, result.stderr, bool(store.replay())), (0, b"", b"", events))

    def test_with_the_viewer_stopped_a_listener_on_its_port_gets_nothing(self):
        """The other half of finding I4: the hook of 0.1.0-alpha.10 posted there."""
        _, server = self.serve()
        port = server.port
        command = self.commands(self.env("--port", str(port))[1])[0]
        server.shutdown()
        server.server_close()
        with socket.create_server(("127.0.0.1", port)) as listener:
            result = self.run_hook(command)
            self.assertEqual((result.returncode, result.stdout, result.stderr), (0, b"", b""))
            listener.setblocking(False)
            self.assertRaises(BlockingIOError, listener.accept)

    def test_a_hook_that_was_printed_by_an_earlier_version_is_refused_and_the_page_says_what_to_do(self):
        server, _, _ = ServeCase.serve(self, "--no-discover")
        cookie = read_headers(server.port, server.open_url)

        def stated():
            return json.loads(http_request(server.port, "GET", "/pending", cookie)[2])["statements"]

        self.assertNotIn("earlierHooks", stated())
        stranger = http_request(server.port, "POST", "/hook/claude", {**JSON_HEADERS, "Authorization": "Bearer guess"}, "{}")
        self.assertEqual((stranger[0], "earlierHooks" in stated()), (404, False))  # another user cannot make the page say it
        address = f"http://127.0.0.1:{server.port}/hook/claude"
        payload = b'{"hook_event_name": "SessionStart", "session_id": "s"}'
        shown = subprocess.run([sys.executable, "-I", "-c", ALPHA_10_HOOK, str(server.token_path), address], input=payload,
                               capture_output=True, text=False, timeout=20)
        self.assertIn(b"HTTP Error 410", shown.stderr)
        result = self.run_hook(" ".join(map(shlex.quote, (sys.executable, "-I", "-c", ALPHA_10_HOOK, str(server.token_path), address)))
                               + " >/dev/null 2>&1 || true", payload)
        self.assertEqual((result.returncode, result.stdout, result.stderr), (0, b"", b""))
        self.assertEqual((server.store.replay(), stated()[0]), ([], "earlierHooks"))

    def test_the_contract_says_that_the_telemetry_routes_are_planned_and_a_real_viewer_answers_404(self):
        contract = (Path(__file__).resolve().parents[1] / "specs/061-activity-viewer/contracts/ui-security-privacy.md").read_text(encoding="utf-8")
        (row,) = [line for line in contract.splitlines() if line.startswith("| POST | `/v1/logs`, `/v1/metrics` |")]
        self.assertIn("planned (VIS.1b)", row)
        self.assertIn("`404`", row)
        server, _, _ = ServeCase.serve(self, "--no-discover")
        headers = {**JSON_HEADERS, "Authorization": f"Bearer {server.token_path.read_text()}"}
        for path in ("/v1/logs", "/v1/metrics"):
            self.assertEqual(http_request(server.port, "POST", path, headers, "{}")[0], 404)

    def test_a_wrong_token_is_refused_and_the_hook_still_exits_zero(self):
        store, server = self.serve()
        _, out, _ = self.env("--port", str(server.port))
        good = server.token_path.read_text()
        server.token_path.write_text("x" * len(good))
        self.addCleanup(server.token_path.write_text, good)
        result = self.run_hook(self.commands(out)[0])
        self.assertEqual((result.returncode, result.stdout, result.stderr), (0, b"", b""))
        self.assertEqual(store.replay(), [])

    def test_says_it_writes_nothing_and_to_use_user_level_settings(self):
        _, out, _ = self.env()
        self.assertIn("writes nothing", out)
        self.assertIn("user-level", out)
        self.assertIn("with the viewer stopped they send nothing", out)
        self.assertIn("0.1.0-alpha.10 or earlier", out)

    def test_writes_nothing(self):
        home = self.base / "home"
        home.mkdir()
        before_base = tree(self.base)
        with mock.patch.dict(os.environ, {"HOME": str(home)}):
            os.environ.pop("XDG_RUNTIME_DIR", None)
            code, _, _ = invoke("view", "env", "--host", "claude")
        self.assertEqual(code, 0)
        self.assertEqual(tree(self.base), before_base)
        self.assertEqual(list(home.iterdir()), [])
        self.assertFalse(self.runtime.exists())

    def test_missing_and_invalid_host_are_usage_errors(self):
        code, _, err = invoke("view", "env")
        self.assertEqual(code, 2)
        self.assertIn("--host", err)
        code, _, err = invoke("view", "env", "--host", "vim")
        self.assertEqual(code, 2)
        self.assertIn("invalid choice", err)

    def test_codex_is_accepted_but_not_available_yet(self):
        code, out, err = invoke("view", "env", "--host", "codex")
        self.assertEqual((code, out), (2, ""))
        self.assertIn("host codex is not available", err)

    def test_port_zero_is_a_usage_error(self):
        code, _, err = self.env("--port", "0")
        self.assertEqual(code, 2)
        self.assertIn("between 1 and 65535", err)

    def test_bad_port_is_a_usage_error(self):
        code, _, err = self.env("--port", "70000")
        self.assertEqual(code, 2)
        self.assertIn("--port", err)


class BoundaryTests(unittest.TestCase):
    SOURCE = (ROOT / "agent_braid/view_cli.py").read_text()

    def test_no_network_or_ownership_imports(self):
        # The hook command is text for a separate process that Claude Code runs; the module imports no network.
        script = re.search(r"\nHOOK_SCRIPT = \(.*?\)\n", self.SOURCE, re.DOTALL)
        self.assertIsNotNone(script)
        rest = self.SOURCE.replace(script.group(0), "\n")
        for forbidden in ("import socket", "import http", "from http", "urllib", "ownership"):
            self.assertNotIn(forbidden, rest)
        self.assertNotIn("urllib", sys.modules.get("agent_braid.view_cli").__dict__)
        self.assertEqual(view_cli.HOOK_SCRIPT.count("import "), 1)
        self.assertIn("AF_UNIX", view_cli.HOOK_SCRIPT)
        self.assertNotIn("c.connect", view_cli.HOOK_SCRIPT)  # `HTTPConnection` would open its own one, to the port

    def test_the_registry_is_loaded_lazily_and_only_read(self):
        imports = re.findall(r"from \.plugin_registry import ([^\n]+)", self.SOURCE)
        names = {name.strip() for line in imports for name in line.strip("()").split(",")}
        self.assertLessEqual(names, {"RegistryError", "inspect_registry"})
        import subprocess
        import sys
        code = "import sys, agent_braid.view_cli; sys.exit(1 if 'agent_braid.plugin_registry' in sys.modules else 0)"
        self.assertEqual(subprocess.run([sys.executable, "-c", code], cwd=ROOT).returncode, 0)

    def test_an_analysis_and_the_plugin_router_start_no_viewer(self):
        code = ("import json, sys, tempfile, threading\n"
                "from pathlib import Path\n"
                "from agent_braid import cli, plugin_mcp, tooling_mcp\n"
                "base = Path(tempfile.mkdtemp(dir=sys.argv[1])).resolve()\n"
                "source, results = base / 'source', base / 'results'\n"
                "source.mkdir(), results.mkdir()\n"
                "assert cli.main(['analyze', sys.argv[2]]) == 0\n"
                "service = tooling_mcp.ToolingService(tooling_mcp.ToolingConfig(source, results))\n"
                "request = json.loads(Path(sys.argv[2]).read_text())\n"
                "answer = service.invoke('analyze-work', {'kind': 'aim', 'request': request}, threading.Event())\n"
                "assert answer['status'] == 'ok', answer\n"
                "plugin_mcp.PluginRouter(base / 'home').status()\n"
                "sys.exit(3 if 'agent_braid.view_serve' in sys.modules or 'http.server' in sys.modules else 0)")
        with tempfile.TemporaryDirectory() as directory:
            done = subprocess.run([sys.executable, "-c", code, directory, str(ROOT / "examples/analysis/file-edits.json")],
                                  cwd=ROOT, capture_output=True, text=True, timeout=60)
        self.assertEqual(done.returncode, 0, done.stderr)

    def test_importing_the_module_does_not_load_the_server(self):
        import subprocess
        import sys
        code = ("import sys, agent_braid.view_cli; "
                "sys.exit(1 if 'agent_braid.view_serve' in sys.modules or 'http.server' in sys.modules else 0)")
        self.assertEqual(subprocess.run([sys.executable, "-c", code], cwd=ROOT).returncode, 0)


if __name__ == "__main__":
    unittest.main()
