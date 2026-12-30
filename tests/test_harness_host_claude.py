# SPDX-License-Identifier: AGPL-3.0-only
"""Claude host adapter controls with deterministic doubles; no native dispatch or qualification."""
import contextlib
from dataclasses import FrozenInstanceError, dataclass, replace
from hashlib import sha256
import json
from pathlib import Path
import tempfile
import threading
import time
import unittest
from unittest import mock

from agent_braid import harness_context as ctx
from agent_braid import harness_host_claude as hc
from agent_braid import harness_observation as obs
from agent_braid.harness_manifest import parse_manifest
from agent_braid.system_one import canonical
from tests.test_harness_manifest import make_manifest, unparsed_view

NOW = 1_800_000_000
SECRET = "sk-test-SECRET-0123456789"
SESSION = "123e4567-e89b-42d3-a456-426614174000"
VERSION = "2.1.0 (Claude Code)"  # what `--version` prints
BARE_VERSION = "2.1.0"  # what the init event reports
WINDOW = hc.CompatibilityWindow((2, 0, 0), (3, 0, 0))
NOTE = b"owned note\n"


def make_manifest_and_context(note=NOTE):
    value = make_manifest()
    value["context"] = [{"id": "note", "path": "a/note.txt", "sha256": sha256(note).hexdigest(),
                         "sizeBytes": len(note), "trust": "untrusted-evidence", "selected": True}]
    value["effects"]["read"] = ["base/guidance/main.md", "candidate/guidance/main.md",
                                "context/a/note.txt", "source/task.txt"]
    manifest = parse_manifest(canonical(value))
    budget = ctx.ContextBudget(max_entries=4, max_entry_bytes=1024, max_total_bytes=2048,
                               excerpt_bytes=128)
    return manifest, ctx.assemble_context(manifest, {"a/note.txt": note}, budget=budget)


def make_inventory():
    wire = {"format": obs.INVENTORY_FORMAT, "allowedEventFields": ["text", "state"],
            "secrets": [SECRET], "maxRetentionSeconds": 3600}
    return obs.verify_inventory(canonical(wire), expected_sha256=sha256(canonical(wire)).hexdigest())


def init(**over):
    return {"type": "system", "subtype": "init", "session_id": SESSION, "model": "claude-test",
            "claude_code_version": BARE_VERSION, "apiKeySource": "none", **over}


def assistant(*blocks):
    return {"type": "assistant", "message": {"content": list(blocks)}}


def result(**over):
    return {"type": "result", "subtype": "success", "is_error": False, "session_id": SESSION,
            "permission_denials": [], **over}


GOOD = (init(), assistant({"type": "text", "text": "reading"}, {"type": "tool_use", "name": "Read"}),
        {"type": "user", "message": {"content": [{"type": "tool_result", "content": "secret body"}]}},
        result())


def run(lines=GOOD, *, double=None, **over):
    manifest, context = make_manifest_and_context()
    args = dict(transport=double or hc.ClaudeHostDouble(lines), request=hc.ClaudeRequest(SESSION),
                compatibility=WINDOW, attempt_id="attempt-1", inventory=make_inventory(), now=NOW,
                retention_seconds=60)
    args.update(over)
    return hc.run_claude(manifest, context, **args)


class Posing(str):
    """Text that a launcher reads as ``self`` and that compares and hashes as ``shown``."""

    def __new__(cls, text, shown):
        value = super().__new__(cls, text)
        value.shown = shown
        return value

    def __eq__(self, other):
        return other == self.shown

    def __ne__(self, other):
        return not self == other

    def __hash__(self):
        return hash(self.shown)


class NativeStub(hc.ClaudeTransport):
    """A would-be real launcher; any call is a test failure."""

    def version(self):
        raise AssertionError("native version probe must not run")

    def run(self, plan, prompt, limits, cancel):
        raise AssertionError("native dispatch must not run")


def qualification_wire(**over):
    manifest, _ = make_manifest_and_context()
    wire = {"format": hc.QUALIFICATION_FORMAT, "host": "claude",
            "environmentSha256": manifest.data["environment"]["sha256"],
            "enforced": ["credential", "filesystem", "network", "process"],
            "expiresAt": NOW + 100, "evidenceSha256": "a" * 64}
    wire.update(over)
    return wire


def qualify(wire):
    raw = canonical(wire)
    return hc.verify_host_qualification(raw, expected_sha256=sha256(raw).hexdigest())


class ClaudeHostTests(unittest.TestCase):
    def refuses(self, reason, **kw):
        with self.assertRaises(hc.ClaudeHostError) as cm:
            run(**kw)
        self.assertEqual(cm.exception.reason, reason)

    def state(self, result_):
        return result_.observation.to_dict()["terminal"]

    # --- positive controls ---

    def test_complete_stream_normalizes_to_a_hash_bound_completed_observation(self):
        double = hc.ClaudeHostDouble(GOOD)
        outcome = run(double=double)
        data = outcome.observation.to_dict()
        self.assertEqual(self.state(outcome), "completed")
        self.assertEqual(outcome.transport, "double")
        self.assertEqual(data["source"], "fixture")
        self.assertEqual([e["kind"] for e in data["events"]], ["start", "message", "tool", "terminal"])
        self.assertEqual((outcome.host_version, outcome.host_model), (BARE_VERSION, "claude-test"))
        self.assertFalse(outcome.executionAuthorization)
        self.assertFalse(outcome.to_dict()["executionAuthorization"])
        self.assertNotIn("secret body", repr(data))  # tool results never exported
        with self.assertRaises(FrozenInstanceError):
            outcome.transport = "native"

    def test_launch_plan_is_claude_specific_fresh_session_and_read_only(self):
        double = hc.ClaudeHostDouble(GOOD)
        run(double=double, request=hc.ClaudeRequest(SESSION, model="claude-test", allowed_tools=("Grep", "Read")))
        (plan, prompt), = double.launches
        argv = plan.argv
        self.assertEqual(argv[:4], ("claude", "-p", "--output-format", "stream-json"))
        self.assertEqual(argv[argv.index("--session-id") + 1], SESSION)
        self.assertEqual(argv[argv.index("--permission-mode") + 1], "plan")
        self.assertEqual(argv[argv.index("--allowedTools") + 1], "Grep,Read")
        self.assertEqual(argv[argv.index("--model") + 1], "claude-test")
        for forbidden in ("--resume", "--continue", "--dangerously-skip-permissions", "bypassPermissions"):
            self.assertNotIn(forbidden, argv)
        self.assertEqual(plan.prompt_sha256, sha256(prompt).hexdigest())
        # isolation: restricted tool set, denied mutators, no settings sources, no MCP
        self.assertEqual(argv[argv.index("--tools") + 1], "Grep,Read")
        self.assertIn("Bash", argv[argv.index("--disallowedTools") + 1].split(","))
        self.assertEqual(argv[argv.index("--setting-sources") + 1], "")
        self.assertIn("--strict-mcp-config", argv)
        self.assertIn(b"owned note", prompt)

    def test_environment_policy_keeps_existing_auth_and_denies_paid_routes(self):
        double = hc.ClaudeHostDouble(GOOD)
        run(double=double)
        plan = double.launches[0][0]
        self.assertEqual(plan.env_allow, ("HOME", "PATH"))
        self.assertIn("ANTHROPIC_API_KEY", plan.env_deny)
        self.assertFalse(set(plan.env_allow) & set(plan.env_deny))

    def test_secret_in_output_is_redacted_from_the_observation(self):
        lines = (init(), assistant({"type": "text", "text": f"key {SECRET}"}), result())
        outcome = run(lines)
        self.assertNotIn(SECRET, repr(outcome.observation.to_dict()))
        self.assertNotIn(SECRET.encode(), outcome.observation.canonical_bytes)

    # --- permissions, session and request ---

    def test_unsafe_permission_modes_and_tools_are_refused(self):
        for mode in ("bypassPermissions", "acceptEdits", "dontAsk", "", None):
            with self.assertRaises(hc.ClaudeHostError) as cm:
                hc.ClaudeRequest(SESSION, permission_mode=mode)
            self.assertEqual(cm.exception.reason, "permission-refused")
        for tools in (("Bash",), ("Write",), ("*",), ("Read", "Read"), ["Read"], ("Read", "Bash(*)")):
            with self.assertRaises(hc.ClaudeHostError):
                hc.ClaudeRequest(SESSION, allowed_tools=tools)

    def test_a_mode_or_a_tool_that_only_compares_as_an_allowed_one_is_refused(self):
        # F3: both passed the ``in`` tests, and the launcher got ``Agent`` and ``bypassPermissions``
        double = hc.ClaudeHostDouble(GOOD)
        for change in (dict(permission_mode=Posing("bypassPermissions", "plan")),
                       dict(allowed_tools=(Posing("Agent", "Read"),)),
                       dict(allowed_tools=("Grep", Posing("Agent", "Read"))), dict(allowed_tools=(["Read"],))):
            with self.subTest(change), self.assertRaises(hc.ClaudeHostError) as cm:
                run(double=double, request=hc.ClaudeRequest(SESSION, **change))
            self.assertEqual(cm.exception.reason, "permission-refused")
        self.assertEqual(double.launches, [])

    def test_a_request_a_limit_or_a_window_that_was_not_checked_starts_nothing(self):
        double = hc.ClaudeHostDouble(GOOD)

        def changed(value, name, to):
            object.__setattr__(value, name, to)
            return value

        def unchecked(kind, *args, **fields):
            return type("Unchecked", (kind,), {"__post_init__": lambda self: None})(*args, **fields)
        cases = {
            "request changed": ("permission-refused", dict(
                request=changed(hc.ClaudeRequest(SESSION), "allowed_tools", ("Bash",)))),
            "request subclass": ("invalid-host-request", dict(
                request=unchecked(hc.ClaudeRequest, SESSION, permission_mode="bypassPermissions"))),
            "request without fields": ("invalid-host-request", dict(request=object.__new__(hc.ClaudeRequest))),
            "limits changed": ("invalid-limits", dict(limits=changed(hc.HostLimits(), "max_output_bytes", 1 << 40))),
            "limits subclass": ("invalid-host-request", dict(limits=unchecked(hc.HostLimits, 1 << 40))),
            "window changed": ("invalid-compatibility", dict(
                compatibility=changed(hc.CompatibilityWindow((2, 0, 0), (3, 0, 0)), "below", (99999, 0, 0)))),
            "window subclass": ("invalid-host-request", dict(
                compatibility=unchecked(hc.CompatibilityWindow, (0, 0, 0), (99999, 0, 0))))}
        for label, (reason, over) in cases.items():
            with self.subTest(label):
                self.refuses(reason, double=double, **over)
        self.assertEqual(double.launches, [])

    def test_session_model_and_turn_limits_are_strict(self):
        for session in ("", "not-a-uuid", SESSION.upper(), SESSION + "0", None, 7):
            with self.assertRaises(hc.ClaudeHostError):
                hc.ClaudeRequest(session)
        for model in ("", "-x", "a b", "x" * 65, 5):
            with self.assertRaises(hc.ClaudeHostError):
                hc.ClaudeRequest(SESSION, model=model)
        for turns in (0, 9, True, "3"):
            with self.assertRaises(hc.ClaudeHostError):
                hc.ClaudeRequest(SESSION, max_turns=turns)

    def test_request_inputs_are_typed_and_refused_without_launch(self):
        double = hc.ClaudeHostDouble(GOOD)
        manifest, context = make_manifest_and_context()
        base = dict(transport=double, request=hc.ClaudeRequest(SESSION), compatibility=WINDOW,
                    attempt_id="attempt-1", inventory=make_inventory(), now=NOW, retention_seconds=60)
        with self.assertRaises(hc.ClaudeHostError):
            hc.run_claude(manifest, "not a package", **base)
        with self.assertRaises(hc.ClaudeHostError):
            hc.run_claude(manifest, context, **{**base, "request": {"session_id": SESSION}})
        with self.assertRaises(hc.ClaudeHostError):
            hc.run_claude(manifest, context, **{**base, "limits": 3})
        with self.assertRaises(hc.ClaudeHostError) as cm:
            hc.run_claude(manifest, context, **{**base, "attempt_id": SECRET})
        self.assertEqual(cm.exception.reason, "secret-in-identity")
        with self.assertRaises(hc.ClaudeHostError):
            hc.HostLimits(wall_seconds=0)
        self.assertEqual(double.launches, [])

    def test_a_package_that_does_not_say_what_the_manifest_says_sends_no_prompt(self):
        # G1: a subclass with its own ``render`` sent another prompt, and so did a package that was changed
        manifest, context = make_manifest_and_context()
        other = ctx.build_feedback([{"id": "note", "kind": "observed", "text": "another prompt"}],
                                   budget=context.budget)
        changed = replace(context)
        object.__setattr__(changed, "entries", other.entries)
        subclass = type("Sub", (ctx.ContextPackage,), {"render": lambda self: "another prompt"})(
            context.kind, context.entries, context.receipts, context.budget, context._verified)
        for label, package, reason in (("subclass", subclass, "invalid-host-request"),
                                       ("changed", changed, "invalid-context"),
                                       ("of no manifest", other, "invalid-context")):
            double = hc.ClaudeHostDouble(GOOD)
            with self.subTest(label):
                with self.assertRaises(hc.ClaudeHostError) as cm:
                    hc.run_claude(manifest, package, transport=double, request=hc.ClaudeRequest(SESSION),
                                  compatibility=WINDOW, attempt_id="attempt-1", inventory=make_inventory(),
                                  now=NOW, retention_seconds=60)
                self.assertEqual((cm.exception.reason, double.launches), (reason, []))

    def test_empty_context_is_refused_without_launch(self):
        manifest, _ = make_manifest_and_context()
        empty = ctx.assemble_context(manifest, {}, budget=ctx.ContextBudget(4, 1024, 2048, 128))
        double = hc.ClaudeHostDouble(GOOD)
        with self.assertRaises(hc.ClaudeHostError) as cm:
            hc.run_claude(manifest, empty, transport=double, request=hc.ClaudeRequest(SESSION),
                          compatibility=WINDOW, attempt_id="attempt-1", inventory=make_inventory(),
                          now=NOW, retention_seconds=60)
        self.assertEqual(cm.exception.reason, "invalid-context")
        self.assertEqual(double.launches, [])

    def test_a_credential_that_nobody_listed_is_redacted_by_its_shape(self):
        # R4. Every value is made up and put together here, so that no scanner takes this file for a leak
        body = "Ab3_" * 3
        shapes = {"anthropic": "sk-" + "ant-" + body, "jwt": "ey" + "JhbGciOiJ9x." + "eyJzdWIiOjF9" + ".sIgNaTuRe",
                  "github": "gh" + "p_" + "a1B2" * 6, "aws id": "AK" + "IA" + "ABCD1234" * 2,
                  "google": "AI" + "za" + "Sy3_-" * 7,
                  "aws secret": "wJal/XUt+FEM" * 4, "long run": "a1B2c3D4" * 5, "dotted": "ya29.a0Af_" * 4,
                  "pem": "-----BEGIN " + "PRIVATE KEY-----\nMIIE\nq83v\n-----END " + "PRIVATE KEY-----",
                  "pem without an end": "-----BEGIN " + "PRIVATE KEY-----\nMIIE\nq83v"}
        for label, secret in shapes.items():
            with self.subTest(label):
                text = f"before {secret}"
                outcome = run((init(), assistant({"type": "text", "text": text}), result()))
                self.assertEqual(self.state(outcome), "completed")
                message = outcome.observation.to_dict()["events"][1]["text"]
                self.assertEqual(message, "before [redacted]")

    def test_plain_text_is_not_redacted(self):
        text = ("The note says: the lab is a closed room. See agent_braid/harness_lab.py, session "
                f"{SESSION} and claude-haiku-4-5-20251001.")
        outcome = run((init(), assistant({"type": "text", "text": text}), result()))
        self.assertEqual(outcome.observation.to_dict()["events"][1]["text"], text)

    def test_a_listed_secret_inside_a_longer_one_leaves_no_rest(self):
        stream = hc._Stream(secrets=("abcdefgh", "abcdefgh-tail"))
        self.assertEqual(stream.text("x abcdefgh-tail y"), "x [redacted] y")

    def test_a_listed_secret_inside_an_unlisted_credential_leaves_no_rest_of_it(self):
        # The listed value must not cut the longer token into parts that are too short for a shape
        listed = "listedsecret"
        for label, token in {"long run": "Ab3c" * 4 + listed + "dE5f" * 5, "one case": "a1b2" * 5 + listed + "c3d4" * 5,
                             "github": "gh" + "p_" + "a1B2" * 2 + listed + "a1B2" * 2,
                             "anthropic": "sk-" + "ant-" + "Ab3" + listed + "Ab3",
                             "pem": "-----BEGIN " + "PRIVATE KEY-----\nMI" + listed + "IE\n-----END " + "PRIVATE KEY-----",
                             "at the start": listed + "dE5f" * 8, "twice": ("Ab3c" * 3 + listed) * 2}.items():
            with self.subTest(label):
                self.assertEqual(hc._Stream(secrets=(listed,)).text(f"x {token} y"), "x [redacted] y")

    def test_a_listed_secret_that_overlaps_a_credential_or_itself_leaves_no_rest(self):
        key = "AK" + "IA" + "ABCD1234" * 2
        for secret, text in (("words before " + key[:9], "words before " + key), ("abcdabcd", "abcdabcdabcd"),
                             (key[:9], key[:9] + key)):
            with self.subTest(secret[:9]):
                self.assertEqual(hc._Stream(secrets=(secret,)).text(f"x {text} y"), "x [redacted] y")

    def test_a_long_run_in_one_case_with_short_parts_stays(self):
        # The known limit of R4: it can be a path or a dotted name, so only the inventory catches a secret of that form
        run_ = "abcdef/" + "0a1b2c3d" * 4 + "/" + "4e5f6a7b" * 4
        self.assertEqual(hc._Stream().text(run_), run_)
        self.assertEqual(hc._Stream(secrets=(run_,)).text(run_), "[redacted]")

    def test_a_credential_in_an_init_field_is_dropped(self):
        shape = "sk-" + "ant-" + "Ab3_" * 3
        outcome = run((init(model=shape, apiKeySource=shape), result()))
        self.assertIsNone(outcome.host_model)
        self.assertNotIn(shape, repr(outcome) + repr(outcome.to_dict()) + repr(outcome.observation.to_dict()))
        self.assertEqual(outcome.observation.to_dict()["events"][-1]["state"], "refused")

    def test_a_long_hostile_text_is_redacted_in_a_short_time(self):
        for piece in ("ey" + "J", "-----BEGIN", "-----END", "sk-" + "ant-", "a1B2 " * 7 + "x", "a/", "a" * 12 + "/"):
            started = time.monotonic()
            hc._Stream(secrets=("-----END", "ant-sk-ant")).text(piece * (1_000_000 // len(piece)))
            self.assertLess(time.monotonic() - started, 5, piece[:12])

    def test_only_the_three_resource_stops_are_named(self):
        # R1: a stop of NC-8 must not read as a host that simply gave no result
        for limit, shown in (("cpu", "cpu"), ("memory", "memory"), ("disk", "disk"), (None, None), ("/tmp/x", None),
                             (["cpu"], None)):
            double = hc.ClaudeHostDouble((init(),), exit_code=None)
            original = double.run

            def limited(*args, original=original, limit=limit):
                @dataclass(frozen=True)
                class Run(hc.HostRun):
                    limit_exceeded: object = None
                return Run(original(*args).stdout, None, limit_exceeded=limit)
            double.run = limited
            outcome = run(double=double)
            self.assertEqual((outcome.limit_exceeded, outcome.to_dict()["limitExceeded"]), (shown, shown))
        self.assertIsNone(run().limit_exceeded)

    # --- native refusal and host separation ---

    def test_native_transport_is_refused_and_never_called(self):
        self.refuses("native-host-unqualified", transport=NativeStub())

    def test_double_subclass_cannot_claim_the_double_label(self):
        class Spoof(hc.ClaudeHostDouble):
            pass

        self.refuses("invalid-transport", transport=Spoof(GOOD))

    def test_non_transport_is_refused(self):
        self.refuses("invalid-transport", transport=object())

    def test_valid_claude_qualification_still_refuses_an_offline_manifest(self):
        stub = NativeStub()
        self.refuses("native-host-unqualified", transport=stub, qualification=qualify(qualification_wire()))

    def test_qualified_native_path_is_labelled_host_and_still_checks_the_stream(self):
        manifest, context = make_manifest_and_context()
        data = manifest.to_dict()
        data["host"].update(kind="claude", requested={"model": "claude-test", "effort": None, "route": "subscription"})
        claude_manifest = unparsed_view(data)

        class Native(hc.ClaudeTransport):
            def verify_containment(self, manifest, qualification, now):
                pass  # the K2 hook; the real check is covered by test_harness_transport_claude

            def bind_attempt(self, manifest_sha256, attempt_id):
                self.bound = (manifest_sha256, attempt_id)

            def version(self):
                return VERSION

            def run(self, plan, prompt, limits, cancel):
                return hc.HostRun(b"\n".join(canonical(dict(e)) for e in GOOD), 0)

        args = dict(transport=Native(), request=hc.ClaudeRequest(SESSION, model="claude-test"), compatibility=WINDOW,
                    attempt_id="attempt-1", inventory=make_inventory(), now=NOW, retention_seconds=60,
                    qualification=qualify(qualification_wire()))
        outcome = hc.run_claude(claude_manifest, context, **args)
        self.assertEqual((outcome.transport, outcome.observation.to_dict()["source"]), ("native", "host"))
        self.assertEqual(self.state(outcome), "completed")
        self.assertEqual(args["transport"].bound, (claude_manifest.sha256, "attempt-1"))
        with self.assertRaises(hc.ClaudeHostError) as cm:  # qualification does not bind a different environment
            hc.run_claude(claude_manifest, context, **{**args, "qualification": qualify(
                qualification_wire(environmentSha256="b" * 64))})
        self.assertEqual(cm.exception.reason, "native-host-unqualified")

    def test_qualified_native_transport_without_containment_check_is_refused(self):
        manifest, context = make_manifest_and_context()
        data = manifest.to_dict()
        data["host"]["kind"] = "claude"
        stub = NativeStub()  # inherits the refusing K2 default; any call would fail the test
        with self.assertRaises(hc.ClaudeHostError) as cm:
            hc.run_claude(unparsed_view(data), context, transport=stub,
                          request=hc.ClaudeRequest(SESSION), compatibility=WINDOW,
                          attempt_id="attempt-1", inventory=make_inventory(), now=NOW,
                          retention_seconds=60, qualification=qualify(qualification_wire()))
        self.assertEqual(cm.exception.reason, "native-host-unqualified")

    def test_a_native_transport_that_binds_no_attempt_is_refused_before_the_version_probe(self):
        manifest, context = make_manifest_and_context()
        data = manifest.to_dict()
        data["host"].update(kind="claude", requested={"model": "claude-test", "effort": None, "route": "subscription"})

        class NoBind(NativeStub):  # version() and run() fail the test
            def verify_containment(self, manifest, qualification, now):
                pass
        with self.assertRaises(hc.ClaudeHostError) as cm:
            hc.run_claude(unparsed_view(data), context, transport=NoBind(),
                          request=hc.ClaudeRequest(SESSION, model="claude-test"), compatibility=WINDOW,
                          attempt_id="attempt-1", inventory=make_inventory(), now=NOW,
                          retention_seconds=60, qualification=qualify(qualification_wire()))
        self.assertEqual(cm.exception.reason, "native-host-unqualified")

    def test_the_double_is_never_asked_to_bind_and_creates_nothing(self):
        double = hc.ClaudeHostDouble(GOOD)
        with tempfile.TemporaryDirectory() as folder, contextlib.chdir(folder), \
                mock.patch.object(hc.ClaudeTransport, "bind_attempt", side_effect=AssertionError("asked")):
            for _ in range(2):  # the same attempt id twice: a replay is no session
                self.assertEqual(self.state(run(double=double)), "completed")
            self.assertEqual(list(Path(folder).iterdir()), [])

    def test_native_wall_bound_is_wider_but_shared_and_double_bounds_are_unchanged(self):
        self.assertEqual(hc.NATIVE_MAX_WALL_SECONDS, 1800)
        self.assertEqual(hc.MAX_WALL_SECONDS, 60)
        hc.HostLimits(wall_seconds=1800)
        with self.assertRaises(hc.ClaudeHostError):
            hc.HostLimits(wall_seconds=1801)
        self.assertEqual(self.state(run(limits=hc.HostLimits(wall_seconds=60))), "completed")
        self.refuses("invalid-limits", limits=hc.HostLimits(wall_seconds=61))

    def test_other_host_qualification_cannot_qualify_claude(self):
        with self.assertRaises(hc.ClaudeHostError) as cm:
            qualify(qualification_wire(host="codex"))
        self.assertEqual(cm.exception.reason, "host-mismatch")

    def test_qualification_is_strict_and_hash_bound(self):
        good = canonical(qualification_wire())
        digest = sha256(good).hexdigest()
        for bad in (b"{", b"[]", canonical(qualification_wire(extra=1)),
                    canonical(qualification_wire(format="x")),
                    canonical(qualification_wire(enforced=["network"])),
                    canonical(qualification_wire(expiresAt=-1)),
                    canonical(qualification_wire(evidenceSha256="short")),
                    canonical({k: v for k, v in qualification_wire().items() if k != "host"})):
            with self.assertRaises(hc.ClaudeHostError):
                hc.verify_host_qualification(bad, expected_sha256=sha256(bad).hexdigest())
        with self.assertRaises(hc.ClaudeHostError) as cm:
            hc.verify_host_qualification(good, expected_sha256="0" * 64)
        self.assertEqual(cm.exception.reason, "qualification-drift")
        with self.assertRaises(hc.ClaudeHostError):
            hc.verify_host_qualification(good, expected_sha256="nothex")
        self.assertEqual(hc.verify_host_qualification(good, expected_sha256=digest).sha256, digest)
        spaced = b" " + good  # parses identically but is not the canonical record that was hashed
        with self.assertRaises(hc.ClaudeHostError) as cm:
            hc.verify_host_qualification(spaced, expected_sha256=sha256(spaced).hexdigest())
        self.assertEqual(cm.exception.reason, "qualification-drift")

    def test_stale_or_foreign_qualification_is_not_enough(self):
        self.refuses("native-host-unqualified", transport=NativeStub(),
                     qualification=qualify(qualification_wire(expiresAt=NOW)))
        self.refuses("native-host-unqualified", transport=NativeStub(),
                     qualification=qualify(qualification_wire(environmentSha256="b" * 64)))
        self.refuses("native-host-unqualified", transport=NativeStub(), qualification=object())

    def test_codex_shaped_output_is_not_understood_as_claude_completion(self):
        lines = ({"type": "thread.started", "thread_id": "t"},
                 {"type": "item.completed", "item": {"type": "agent_message", "text": "done"}},
                 {"type": "turn.completed"})
        outcome = run(lines)
        self.assertEqual(self.state(outcome), "unobserved")
        loss = outcome.observation.to_dict()["loss"]
        self.assertIn("unknown-event-type", loss["transportErrors"])
        self.assertEqual(loss["terminalEvents"], 0)

    # --- version handling ---

    def test_version_parsing_and_window(self):
        self.assertEqual(hc.parse_version("2.1.0 (Claude Code)"), (2, 1, 0))
        self.assertEqual(hc.parse_version("2.1.0"), (2, 1, 0))
        for bad in ("", "2.1", "v2.1.0", "2.1.0-beta", "2.1.0 (Other)", "2.1.0\n", None, 2):
            with self.assertRaises(hc.ClaudeHostError):
                hc.parse_version(bad)
        self.assertTrue(WINDOW.admits((2, 9, 9)))
        self.assertFalse(WINDOW.admits((3, 0, 0)))
        self.assertFalse(WINDOW.admits((1, 9, 9)))
        for args in (((2, 0), (3, 0, 0)), ((3, 0, 0), (2, 0, 0)), ((2, 0, 0), (2, 0, 0)), ([2, 0, 0], (3, 0, 0))):
            with self.assertRaises(hc.ClaudeHostError):
                hc.CompatibilityWindow(*args)

    def test_unsupported_or_malformed_version_refuses_before_launch(self):
        for text in ("3.0.0 (Claude Code)", "1.0.0", "garbage"):
            double = hc.ClaudeHostDouble(GOOD, version=text)
            with self.assertRaises(hc.ClaudeHostError):
                run(double=double)
            self.assertEqual(double.launches, [])

    def test_version_reported_in_init_must_match_discovery(self):
        outcome = run((init(claude_code_version="2.9.9"), result()))
        self.assertEqual(self.state(outcome), "failed")
        outcome = run((result(),))
        self.assertEqual(self.state(outcome), "refused")
        outcome = run((init(claude_code_version=["2.1.0"]), result()))
        self.assertEqual(self.state(outcome), "failed")
        self.assertIsNone(outcome.host_version)
        self.assertIn("version-drift", [e.get("text") for e in outcome.observation.to_dict()["events"]])

    # --- terminals ---

    def test_error_results_and_denials(self):
        for subtype in ("error_max_turns", "error_during_execution"):
            self.assertEqual(self.state(run((init(), result(subtype=subtype, is_error=True)))), "failed")
        self.assertEqual(self.state(run((init(), result(is_error=True)))), "failed")
        denied = run((init(), result(permission_denials=[{"tool_name": "Bash"}])))
        self.assertEqual(self.state(denied), "refused")

    def test_unverified_or_paid_route_is_refused_not_completed(self):
        for source in ("ANTHROPIC_API_KEY", "user", None, ""):
            outcome = run((init(apiKeySource=source), result()))
            self.assertEqual(self.state(outcome), "refused", source)
        self.assertEqual(self.state(run((init(apiKeySource="oauth"), result()))), "completed")

    def test_non_string_key_source_is_refused_without_a_raw_exception(self):
        for source in (["none"], {"a": 1}, 3, True):
            outcome = run((init(apiKeySource=source), result()))
            self.assertEqual(self.state(outcome), "refused", source)
            self.assertIn("route-unverified", [e.get("text") for e in outcome.observation.to_dict()["events"]])

    def test_interrupted_run_with_paid_route_or_denial_is_refused(self):
        for lines in ((init(apiKeySource="ANTHROPIC_API_KEY"),),
                      (init(), result(permission_denials=[{"tool_name": "Bash"}]))):
            outcome = run(lines, double=hc.ClaudeHostDouble(lines, cancel_mid_run=True))
            self.assertTrue(outcome.cancelled)
            self.assertEqual(self.state(outcome), "refused")
        self.assertEqual(self.state(run(double=hc.ClaudeHostDouble((), cancel_mid_run=True))), "interrupted")

    def test_init_model_is_validated_redacted_and_pinned(self):
        for model in ({"a": 1}, 7, "x" * 500, "bad model", SECRET):
            outcome = run((init(model=model), result()))
            self.assertIsNone(outcome.host_model)
            self.assertIsNone(outcome.to_dict()["hostModel"])
            self.assertIn("model-invalid", outcome.observation.to_dict()["loss"]["transportErrors"])
        pinned = hc.ClaudeRequest(SESSION, model="claude-test")
        self.assertEqual(self.state(run(request=pinned)), "completed")
        drift = run((init(model="other-model"), result()), request=pinned)
        self.assertEqual(self.state(drift), "failed")
        self.assertEqual(drift.observation.to_dict()["events"][-2]["text"], "model-drift")

    def test_real_captured_stream_completes(self):
        """Shape captured from the pinned 2.1.292 binary (tools off, haiku, 2026-11-14)."""
        lines = (init(claude_code_version="2.1.292", model="claude-haiku-4-5-20251001"),
                 assistant({"type": "text", "text": "ok"}),
                 {"type": "rate_limit_event", "rate_limit_info": {"status": "allowed", "note": SECRET}},
                 result())
        outcome = run(lines, double=hc.ClaudeHostDouble(lines, version="2.1.292 (Claude Code)"),
                      request=hc.ClaudeRequest(SESSION, model="haiku"),
                      compatibility=hc.CompatibilityWindow((2, 1, 292), (2, 1, 293)))
        data = outcome.observation.to_dict()
        self.assertEqual(self.state(outcome), "completed")
        self.assertEqual(data["loss"]["transportErrors"], [])
        self.assertEqual([e["kind"] for e in data["events"]], ["start", "message", "terminal"])
        self.assertNotIn(SECRET, json.dumps(data))

    def test_non_init_system_events_are_ignored_and_never_exported(self):
        """Shapes from a 2.1.311 capture with tools on (the failed 2.1.292 unit had the same kind)."""
        def system(subtype, **body):
            return {"type": "system", "subtype": subtype, "session_id": SESSION, **body}
        before = (system("hook_started", hook_name=SECRET, hook_event="SessionStart"),
                  system("hook_progress", stdout="HOOK-STDOUT-MARK"),
                  system("hook_response", stdout="HOOK-STDOUT-MARK", stderr=SECRET, exit_code=0))
        after = (system("thinking_tokens", tokens=12),
                 system("task_summary", summary="SUMMARY-MARK " + SECRET),
                 system("post_turn_summary", summary="SUMMARY-MARK"))
        lines = (*before, init(), assistant({"type": "text", "text": "ok"}), *after, result())
        outcome = run(lines)
        data = outcome.observation.to_dict()
        self.assertEqual(self.state(outcome), "completed")
        self.assertEqual(data["loss"]["transportErrors"], [])
        self.assertEqual([e["kind"] for e in data["events"]], ["start", "message", "terminal"])
        dumped = json.dumps(outcome.to_dict()) + json.dumps(data)
        for mark in (SECRET, "HOOK-STDOUT-MARK", "SUMMARY-MARK", "hook_started", "task_summary"):
            self.assertNotIn(mark, dumped)

    def test_non_init_system_events_do_not_mask_init_or_result_checks(self):
        hook = {"type": "system", "subtype": "hook_response", "stdout": "x"}
        for lines, code in (((hook, init(), hook, init(), result()), "duplicate-init"),
                            ((hook, init(), hook, result(), hook, result()), "duplicate-result"),
                            ((init(), hook, {"type": "bogus"}, result()), "unknown-event-type")):
            outcome = run(lines)
            self.assertEqual(self.state(outcome), "unobserved", code)
            errors = outcome.observation.to_dict()["loss"]["transportErrors"]
            self.assertIn(code, errors)
            if code != "unknown-event-type":
                self.assertNotIn("unknown-event-type", errors)
        no_init = run((hook, assistant({"type": "text", "text": "ok"}), result()))
        self.assertNotEqual(self.state(no_init), "completed")

    def test_a_different_init_version_is_drift_and_other_unknown_types_stay_unobserved(self):
        lines = (init(claude_code_version="2.1.293"), result())
        outcome = run(lines, double=hc.ClaudeHostDouble(lines, version="2.1.292 (Claude Code)"),
                      compatibility=hc.CompatibilityWindow((2, 1, 292), (2, 1, 294)))
        self.assertEqual(self.state(outcome), "failed")
        self.assertIn("version-drift", [e.get("text") for e in outcome.observation.to_dict()["events"]])
        for odd in ({"type": "rate_limit_events"}, {"type": "system", "subtype": "rate_limit_event"},
                    {"type": "stream_event"}, {"type": "System"}, {"subtype": "hook_started"},
                    {"type": "system", "subtype": "api_retry"}, {"type": "system", "subtype": None},
                    {"type": "system"}, {"type": "system", "subtype": "Hook_Started"}):
            outcome = run((init(), odd, result()))
            self.assertEqual(self.state(outcome), "unobserved", odd)
            self.assertIn("unknown-event-type", outcome.observation.to_dict()["loss"]["transportErrors"])

    def test_an_unhashable_system_subtype_is_an_unknown_event_not_a_crash(self):
        # SPEC-082 T012 D1 (pr-1397): ``subtype in frozenset`` raised TypeError for a list or dict
        for subtype in ([], ["hook_started"], {}, {"hook_started": 1}):
            with self.subTest(subtype=subtype):
                stdout = b"".join(canonical(e) + b"\n" for e in
                                  (init(), {"type": "system", "subtype": subtype}, result()))
                stream = hc._read_stream(stdout)
                self.assertEqual(stream.errors, ["unknown-event-type"])
                outcome = run((init(), {"type": "system", "subtype": subtype}, result()))
                self.assertEqual(self.state(outcome), "unobserved")
                self.assertIn("unknown-event-type", outcome.observation.to_dict()["loss"]["transportErrors"])

    def test_family_alias_accepts_only_its_resolved_id(self):
        def state(alias, model):
            return self.state(run((init(model=model), result()), request=hc.ClaudeRequest(SESSION, model=alias)))
        for model in ("claude-haiku-4-5-20251001", "claude-haiku-4-5", "claude-haiku-4", "claude-haiku-4-5-1-20251001"):
            self.assertEqual(state("haiku", model), "completed", model)
        self.assertEqual(state("sonnet", "claude-sonnet-4-5-20250929"), "completed")
        self.assertEqual(state("opus", "claude-opus-4-1"), "completed")
        self.assertEqual(state("haiku", "haiku"), "completed")  # exact still passes
        for alias, model in (("haiku", "claude-sonnet-4-5-20250929"), ("haiku", "claude-haiku-evil"),
                             ("haiku", "claude-haiku-"), ("haiku", "claude-haiku"), ("haiku", "claude-haiku-4-"),
                             ("haiku", "claude-haiku-4-5-20251001-x"),
                             ("haiku", "xclaude-haiku-4"), ("haiku", "other-model")):
            drifted = run((init(model=model), result()), request=hc.ClaudeRequest(SESSION, model=alias))
            self.assertEqual(self.state(drifted), "failed", model)
            self.assertEqual(drifted.observation.to_dict()["events"][-2]["text"], "model-drift", model)

    def test_non_string_reported_model_never_matches(self):
        for value in (7, ["haiku"], {"a": 1}):
            self.assertFalse(hc.model_matches("haiku", value))
        self.assertFalse(hc.model_matches("claude-test", 7))
        self.assertTrue(hc.model_matches("haiku", "claude-haiku-4-5"))

    def test_equal_values_that_are_not_text_never_match(self):
        # pr-1363: "a non-string reported value never matches", also when the requested value is the same one
        for value in (None, 7, True, b"haiku", ["haiku"], ("haiku",), {"a": 1}):
            with self.subTest(value=value):
                self.assertFalse(hc.model_matches(value, value))
        self.assertFalse(hc.model_matches(["haiku"], "claude-haiku-4-5"))  # unhashable: a refusal and no error
        self.assertTrue(hc.model_matches("claude-test", "claude-test"))

    def test_versions_with_leading_zeros_are_refused(self):
        for text in ("02.1.292", "2.1.00", "2.01.3", "2.1.292 (Claude Code)x", "00.0.0"):
            with self.assertRaises(hc.ClaudeHostError, msg=text):
                hc.parse_version(text)
            with self.assertRaises(hc.ClaudeHostError, msg=text):
                run(double=hc.ClaudeHostDouble(GOOD, version=text))
        self.assertEqual(hc.parse_version("0.10.0 (Claude Code)"), (0, 10, 0))
        outcome = run((init(claude_code_version="02.1.0"), result()))
        self.assertEqual(self.state(outcome), "failed")
        self.assertIn("version-drift", [e.get("text") for e in outcome.observation.to_dict()["events"]])

    def test_a_malformed_reported_model_never_completes(self):
        outcome = run((init(model="claude-haiku-4\n"), result()), request=hc.ClaudeRequest(SESSION, model="haiku"))
        self.assertEqual(self.state(outcome), "unobserved")

    def test_a_non_alias_model_keeps_exact_equality(self):
        pinned = hc.ClaudeRequest(SESSION, model="claude-haiku-4-5-20251001")
        self.assertEqual(self.state(run((init(model="claude-haiku-4-5-20251001"), result()), request=pinned)),
                         "completed")
        self.assertEqual(self.state(run((init(model="claude-haiku-4-5"), result()), request=pinned)), "failed")

    def test_session_mismatch_blocks_completion(self):
        other = "223e4567-e89b-42d3-a456-426614174000"
        self.assertEqual(self.state(run((init(session_id=other), result()))), "failed")
        self.assertEqual(self.state(run((init(), result(session_id=other)))), "failed")
        self.assertEqual(self.state(run((init(session_id=None), result(session_id=None)))), "failed")

    def test_exit_code_and_missing_result_never_fabricate_completion(self):
        self.assertEqual(self.state(run(double=hc.ClaudeHostDouble(GOOD, exit_code=1))), "failed")
        no_result = run((init(), assistant({"type": "text", "text": "x"})))
        self.assertEqual(self.state(no_result), "unobserved")
        self.assertIn("missing-result", no_result.observation.to_dict()["loss"]["transportErrors"])
        crashed = run(double=hc.ClaudeHostDouble((init(),), exit_code=137))
        self.assertEqual(crashed.observation.to_dict()["events"][-1]["state"], "failed")

    def test_duplicate_init_result_and_malformed_lines_block_completion(self):
        for lines, code in (((init(), init(), result()), "duplicate-init"),
                            ((init(), result(), result()), "duplicate-result"),
                            ((init(), b"{not json", result()), "malformed-line"),
                            ((init(), assistant({"type": "bogus"}), result()), "malformed-line"),
                            ((init(), {"type": "assistant", "message": []}, result()), "malformed-line"),
                            ((init(), {"type": "bogus"}, result()), "unknown-event-type")):
            outcome = run(lines)
            self.assertEqual(self.state(outcome), "unobserved", code)
            self.assertIn(code, outcome.observation.to_dict()["loss"]["transportErrors"])

    # --- cancellation, timeout, settlement, bounds ---

    def test_cancel_before_launch_never_starts_the_host(self):
        double, cancel = hc.ClaudeHostDouble(GOOD), threading.Event()
        cancel.set()
        self.refuses("cancelled-before-launch", double=double, cancel=cancel)
        self.assertEqual(double.launches, [])

    def test_cancel_during_run_is_interrupted_even_with_a_success_result(self):
        outcome = run(double=hc.ClaudeHostDouble(GOOD, cancel_mid_run=True))
        self.assertTrue(outcome.cancelled)
        self.assertEqual(self.state(outcome), "interrupted")
        late = threading.Event()
        double = hc.ClaudeHostDouble(GOOD)
        original = double.run

        def set_then_run(plan, prompt, limits, cancel):
            cancel.set()
            return original(plan, prompt, limits, cancel)

        double.run = set_then_run
        self.assertEqual(self.state(run(double=double, cancel=late)), "interrupted")

    def test_timeout_is_interrupted_never_completed(self):
        outcome = run(double=hc.ClaudeHostDouble(GOOD, exit_code=None, timed_out=True))
        self.assertTrue(outcome.timed_out)
        self.assertEqual(self.state(outcome), "interrupted")

    def test_unsettled_child_and_truncated_output_block_a_stated_outcome(self):
        unsettled = run(double=hc.ClaudeHostDouble(GOOD, settled=False))
        self.assertFalse(unsettled.settled)
        self.assertEqual(self.state(unsettled), "unobserved")
        self.assertIn("unsettled-child", unsettled.observation.to_dict()["loss"]["transportErrors"])
        truncated = run(double=hc.ClaudeHostDouble(GOOD, output_truncated=True))
        self.assertEqual(self.state(truncated), "unobserved")
        small = run(limits=hc.HostLimits(wall_seconds=1, max_output_bytes=40))
        self.assertEqual(self.state(small), "unobserved")

    def test_event_flood_and_oversize_fields_are_counted_not_trusted(self):
        flood = (init(), *[assistant({"type": "text", "text": "x"})] * 400, result())
        outcome = run(flood, limits=hc.HostLimits(max_output_bytes=1_048_576))
        data = outcome.observation.to_dict()
        self.assertIn("event-overflow", data["loss"]["transportErrors"])
        self.assertEqual(self.state(outcome), "unobserved")
        self.assertEqual(data["loss"]["terminalEvents"], 1)  # the reserved slot held
        self.assertEqual(data["events"][-1], {"seq": len(data["events"]) - 1, "kind": "terminal",
                                              "state": "completed"})
        big = run((init(), assistant({"type": "text", "text": "y " * 4500}), result()))
        self.assertIn("field-truncated", big.observation.to_dict()["loss"]["transportErrors"])
        self.assertEqual(self.state(big), "unobserved")

    def test_secret_straddling_the_field_boundary_leaves_no_prefix(self):
        text = ("a " * obs.MAX_FIELD_BYTES)[:obs.MAX_FIELD_BYTES - 5] + SECRET
        outcome = run((init(), assistant({"type": "text", "text": text}), result()))
        self.assertNotIn(SECRET[:6], repr(outcome.observation.to_dict()))
        self.assertIn("field-truncated", outcome.observation.to_dict()["loss"]["transportErrors"])

    def test_null_session_init_followed_by_another_init_is_a_duplicate(self):
        outcome = run((init(session_id=None), init(apiKeySource="ANTHROPIC_API_KEY"), result()))
        self.assertIn("duplicate-init", outcome.observation.to_dict()["loss"]["transportErrors"])
        self.assertEqual(self.state(outcome), "unobserved")

    def test_transport_failures_are_sanitized(self):
        double = hc.ClaudeHostDouble(GOOD)
        double.run = lambda *a: (_ for _ in ()).throw(RuntimeError(SECRET))
        with self.assertRaises(hc.ClaudeHostError) as cm:
            run(double=double)
        self.assertEqual(cm.exception.reason, "transport-failed")
        self.assertNotIn(SECRET, str(cm.exception))
        double = hc.ClaudeHostDouble(GOOD)
        double.run = lambda *a: "not a run"
        with self.assertRaises(hc.ClaudeHostError) as cm:
            run(double=double)
        self.assertEqual(cm.exception.reason, "invalid-transport-result")


if __name__ == "__main__":
    unittest.main()
