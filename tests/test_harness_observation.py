# SPDX-License-Identifier: AGPL-3.0-only
"""Offline observation controls; no host, native or utility acceptance."""
from dataclasses import FrozenInstanceError, replace
from hashlib import sha256
import json
import re
from time import perf_counter
import unittest

from agent_braid import harness_observation as obs
from agent_braid import lightning_redact
from agent_braid.system_one import canonical, freeze, thaw

SECRET = "sk-test-SECRET-0123456789"
NOW = 1_800_000_000
MANIFEST = "a" * 64


def inventory_wire(**over) -> dict:
    wire = {"format": obs.INVENTORY_FORMAT, "allowedEventFields": ["text", "tool", "state", "effect", "path"],
            "secrets": [SECRET], "maxRetentionSeconds": 3600}
    wire.update(over)
    return wire


def make_inventory(**over) -> obs.ExportInventory:
    wire = inventory_wire(**over)
    return obs.verify_inventory(canonical(wire), expected_sha256=sha256(canonical(wire)).hexdigest())


def events(*extra, terminal="completed") -> list:
    out = [{"seq": 0, "kind": "start"}, *extra]
    if terminal:
        out.append({"seq": len(out), "kind": "terminal", "state": terminal})
    return out


def observe(evts=None, **over):
    args = dict(manifest_sha256=MANIFEST, attempt_id="attempt-1", source="fixture",
                inventory=make_inventory(), now=NOW, retention_seconds=60)
    args.update(over)
    return obs.observe(events() if evts is None else evts, **args)


class InventoryTests(unittest.TestCase):
    def test_hash_drift_refused(self):
        raw = canonical(inventory_wire())
        with self.assertRaises(obs.ObservationError) as ctx:
            obs.verify_inventory(raw, expected_sha256="0" * 64)
        self.assertEqual(ctx.exception.reason, "inventory-drift")

    def test_strict_shape(self):
        for wire in (inventory_wire(extra=1), inventory_wire(secrets=["short"]),
                     inventory_wire(maxRetentionSeconds=True), inventory_wire(format="future/v9"),
                     inventory_wire(allowedEventFields=["seq"]), inventory_wire(secrets=[SECRET, SECRET])):
            raw = canonical(wire)
            with self.assertRaises(obs.ObservationError, msg=wire):
                obs.verify_inventory(raw, expected_sha256=sha256(raw).hexdigest())


def posing(honest, data):
    """Records that say ``data`` under the bytes of ``honest``: changed, made without the constructor, of a subclass."""
    kind = type(honest)
    changed, bare = replace(honest), object.__new__(kind)
    for record in (changed, bare):
        object.__setattr__(record, "data", freeze(data))
        object.__setattr__(record, "canonical_bytes", honest.canonical_bytes)
    subclass = type("Sub", (kind,), {"__eq__": lambda self, other: True, "__hash__": None})(
        freeze(data), honest.canonical_bytes)
    return {"changed": changed, "without the constructor": bare, "subclass": subclass, "none": None}


class BytesDecideTests(unittest.TestCase):
    """A record that says something else than its bytes is refused, as a manifest view is (N1)."""

    def test_an_inventory_that_hides_a_secret_exports_nothing(self):
        honest = make_inventory()
        evts = events({"seq": 1, "kind": "message", "text": f"token {SECRET}"})
        for way, inventory in posing(honest, inventory_wire(secrets=[])).items():
            with self.subTest(way):
                with self.assertRaises(obs.ObservationError) as cm:
                    observe(evts, inventory=inventory)
                self.assertEqual(cm.exception.reason, "invalid-inventory")
        stored = observe(evts, inventory=honest)
        for way, inventory in posing(honest, inventory_wire(secrets=[])).items():
            if inventory is None:  # the check of a stored record without an inventory is allowed
                continue
            with self.subTest(way, entry="verify_observation"):
                with self.assertRaises(obs.ObservationError) as cm:
                    obs.verify_observation(stored.canonical_bytes, expected_sha256=stored.sha256, now=NOW,
                                           inventory=inventory)
                self.assertEqual(cm.exception.reason, "invalid-inventory")

    def test_an_observation_that_says_another_end_is_refused(self):
        honest = observe(events(terminal="failed"))
        self.assertEqual(obs.require_observation(honest), honest)
        kept, _ = obs.purge_expired([honest], now=NOW + 60)
        self.assertEqual(obs.require_observation(kept[0]), kept[0])
        for way, record in posing(honest, honest.to_dict() | {"terminal": "completed"}).items():
            with self.subTest(way):
                with self.assertRaises(obs.ObservationError) as cm:
                    obs.require_observation(record)
                self.assertEqual(cm.exception.reason, "invalid-observation")
                with self.assertRaises(obs.ObservationError) as cm:
                    obs.purge_expired([record], now=NOW + 60)
                self.assertEqual(cm.exception.reason, "invalid-purge")


class NormalizationTests(unittest.TestCase):
    def test_complete_trajectory_is_completed_without_authority(self):
        o = observe(events({"seq": 1, "kind": "message", "text": "hello"}))
        d = o.to_dict()
        self.assertEqual(d["terminal"], "completed")
        self.assertFalse(d["executionAuthorization"])
        self.assertEqual(d["loss"]["missingSeq"], [])
        self.assertEqual(d["retainUntil"], NOW + 60)
        self.assertEqual(d["manifestSha256"], MANIFEST)
        self.assertEqual(len(d["rawEventsSha256"]), 64)
        self.assertEqual(d["normalizedEventsSha256"], sha256(canonical(d["events"])).hexdigest())

    def test_missing_events_cannot_complete(self):
        evts = [{"seq": 0, "kind": "start"}, {"seq": 2, "kind": "terminal", "state": "completed"}]
        d = observe(evts).to_dict()
        self.assertEqual(d["loss"]["missingSeq"], [1])
        self.assertEqual(d["terminal"], "unobserved")

    def test_declared_count_exposes_lost_tail(self):
        d = observe(events(terminal=None), expected_events=5).to_dict()
        self.assertEqual(d["loss"]["missingSeq"], [1, 2, 3, 4])
        self.assertEqual(d["terminal"], "unobserved")

    def test_no_terminal_event_is_unobserved(self):
        self.assertEqual(observe(events(terminal=None)).to_dict()["terminal"], "unobserved")

    def test_transport_error_blocks_completion_and_is_recorded(self):
        d = observe(transport_errors=("stream-reset",)).to_dict()
        self.assertEqual(d["terminal"], "unobserved")
        self.assertEqual(d["loss"]["transportErrors"], ["stream-reset"])

    def test_duplicate_and_malformed_events_counted(self):
        evts = events({"seq": 1, "kind": "message", "text": "a"})
        evts.insert(2, {"seq": 1, "kind": "message", "text": "conflict"})
        evts.append({"seq": "x", "kind": "message"})
        evts.append({"seq": 9, "kind": "mystery"})
        evts.append({"seq": True, "kind": "message"})
        d = observe(evts).to_dict()
        self.assertEqual(d["loss"]["duplicateSeq"], [1])
        self.assertEqual(d["loss"]["malformedEvents"], 3)
        self.assertEqual(d["terminal"], "unobserved")

    def test_failed_attempts_are_retained_with_state(self):
        for state in ("failed", "interrupted", "refused"):
            d = observe(events(terminal=state)).to_dict()
            self.assertEqual(d["terminal"], state)
            self.assertEqual(d["state"], "retained")

    def test_bad_inputs_refused(self):
        for over in ({"manifest_sha256": "short"}, {"attempt_id": "bad id!"}, {"source": "cloud"},
                     {"now": True}, {"retention_seconds": 0}, {"retention_seconds": 3601}):
            with self.assertRaises(obs.ObservationError, msg=over):
                observe(**over)
        with self.assertRaises(obs.ObservationError):
            observe([{"seq": i, "kind": "message"} for i in range(obs.MAX_EVENTS + 1)])


class PrivacyTests(unittest.TestCase):
    def test_raw_transcript_not_exported_and_secret_redacted(self):
        evts = events({"seq": 1, "kind": "message", "text": f"the key {SECRET} ok",
                       "reasoning": "private chain", "provider_raw": {"x": 1}})
        o = observe(evts)
        text = o.canonical_bytes.decode()
        self.assertNotIn(SECRET, text)
        self.assertNotIn("private chain", text)
        d = o.to_dict()
        self.assertEqual(d["events"][1]["text"], "the key [REDACTED] ok")
        self.assertEqual(d["redaction"]["replacements"], 1)
        self.assertEqual(d["redaction"]["droppedFields"], 2)
        self.assertEqual(d["redaction"]["inventorySha256"], make_inventory().sha256)
        # raw identity still binds the unredacted stream
        self.assertEqual(d["rawEventsSha256"], sha256(canonical(evts)).hexdigest())

    def test_a_credential_that_nobody_listed_is_redacted_by_its_shape(self):
        # R4: only the listed secrets were redacted. Every value is made up and put together here
        shapes = {"anthropic": "sk-" + "ant-" + "Ab3_" * 3, "github": "gh" + "p_" + "a1B2" * 6,
                  "aws id": "AK" + "IA" + "ABCD1234" * 2, "google": "AI" + "za" + "Sy3_-" * 7,
                  "jwt": "ey" + "JhbGciOiJ9x." + "eyJzdWIiOjF9" + ".sIgNaTuRe",
                  "slack": "xo" + "xb-" + "1234567890", "gitlab": "gl" + "pat-" + "a1B2_" * 4,
                  "github, fine-grained": "github" + "_pat_" + "a1B2c3" * 4, "sk-": "sk" + "-proj-" + "a1B2" * 4,
                  "google token": "ya" + "29." + "a1B2_" * 4, "bearer": "Bea" + "rer " + "a1B2c3~4" * 3 + "=="}
        opaque = {"long run": "a1B2c3D4" * 5, "aws secret": "wJal/XUt+FEM" * 4,
                  "pem": "-----BEGIN " + "PRIVATE KEY-----\nMIIE\n-----END " + "PRIVATE KEY-----"}
        for label, secret in (shapes | opaque).items():
            with self.subTest(label):
                d = observe(events({"seq": 1, "kind": "message", "text": f"a {secret} b {secret}"})).to_dict()
                self.assertEqual(d["events"][1]["text"], "a [REDACTED] b [REDACTED]")
                self.assertEqual(d["redaction"]["replacements"], 2)
        for label, secret in shapes.items():
            with self.subTest(label, field="path"):
                d = observe(events({"seq": 1, "kind": "effect", "effect": "write", "path": f"d/{secret}"})).to_dict()
                self.assertEqual((d["events"][1]["path"], d["effects"][0]["path"]), ("d/[REDACTED]",) * 2)
                with self.assertRaises(obs.ObservationError) as cm:
                    observe(before={}, after={f"d/{secret}": b"x"})
                self.assertEqual(cm.exception.reason, "secret-in-identity")

    def test_a_listed_secret_inside_a_longer_credential_leaves_no_rest(self):
        text = "gh" + "p_" + "a1B2" * 3 + SECRET.replace("-", "") + "a1B2" * 3
        inventory = make_inventory(secrets=[SECRET.replace("-", "")])
        d = observe(events({"seq": 1, "kind": "message", "text": f"x {text} y"}), inventory=inventory).to_dict()
        self.assertEqual(d["events"][1]["text"], "x [REDACTED] y")

    def test_plain_text_and_a_long_path_stay(self):
        text = "See agent_braid/harness_lab.py and claude-haiku-4-5-20251001. " \
               "The bearer of it has a disk-usage-2026-Report."
        path = "docs/sk-learn-model-selection/UserProfile/task-management-Notes2.tsx"
        d = observe(events({"seq": 1, "kind": "message", "text": text},
                           {"seq": 2, "kind": "effect", "effect": "write", "path": path}),
                    before={}, after={path: b"x"}).to_dict()
        self.assertEqual((d["events"][1]["text"], d["events"][2]["path"], d["effects"]),
                         (text, path, [{"kind": "create", "path": path, "evidence": "observed"},
                                       {"kind": "write", "path": path, "evidence": "inferred"}]))

    def assert_name(self, name, *, text=True):
        """``name`` is accepted as the path of an artifact and of an effect and, with ``text``, stays in a message."""
        d = observe(events({"seq": 1, "kind": "effect", "effect": "write", "path": name},
                           {"seq": 2, "kind": "message", "text": f"see {name} here"}),
                    before={}, after={name: b"x"}).to_dict()
        self.assertEqual((d["artifacts"][0]["path"], d["events"][1]["path"]), (name, name))
        if text:
            self.assertEqual(d["events"][2]["text"], f"see {name} here")

    def test_a_run_id_that_starts_with_sk_is_a_name(self):  # H1
        name = "sk-test-run-2026-12-30-a"
        self.assertEqual(observe(attempt_id=name).to_dict()["attemptId"], name)
        self.assert_name(name, text=False)  # in a text, sk- and a digit still goes

    def test_a_run_id_with_xoxo_is_a_name(self):  # H1
        name = "unit-xoxo-experiment-01"
        self.assertEqual(observe(attempt_id=name).to_dict()["attemptId"], name)
        self.assert_name(name)

    def test_a_file_that_starts_with_xoxo_is_a_name(self):  # H1
        self.assert_name("xoxo-love-letters-2024.txt")

    def test_a_file_with_ya29_inside_a_word_is_a_name(self):  # H1
        self.assert_name("playa29.summer_holiday_album_2024.jpg")

    def test_other_ordinary_names_are_no_credentials(self):
        for name in ("sk-Test-Run-2026-12-30-a", "sk-learn-v2-model-selection-2026",
                     "glpat-rotation-notes-2026-12-30.md", "github_pat_rotation_schedule_2026.md",
                     "ya29.summer_holiday_album_2024.jpg", "AIzation-of-the-whole-company-2026.md",
                     "KeyJsonStoreHelper.test.ts", "src/surveyJsonExport.json",
                     "docs/task-ant-colony-notes.md", "docs/token rotation-procedure-2026.md",
                     "docs/bearer authentication-scheme.md", "sk-run-3f2a9c1d7b-second-half",
                     "sk-iPhoneX-simulator-notes", "xoxb-rotation-notes-for-december",
                     "unit-foxoxs-run-2026-12-30", "playa29.IMG_20240812T101500_edited.jpg",
                     "mygithub_pat_20260102T101500Z_log",
                     "myglpat-20260102T101500Z-log", "sk-run-20261230T101500Z",
                     "sk-run-2026-12-30T101500Z", "SK-run-20261230T101500Z", "sk-run-20261230101500-Final",
                     "glpat-rotation-20261230T101500Z.md", "github_pat_rotation_20261230T101500Z.md",
                     "ya29.album_20240812T101500_edited.jpg", "sk-learn-XGBClassifier-2026-12-30",
                     "sk-learn_RandomForestClassifier_v2", "sk-learn-StandardScalerV2-2026-12-30",
                     "docs/token internationalization-notes.md", "docs/token rotation-20261230T101500Z.md",
                     "docs/token rotation__procedure.md", "docs/bearer XGBClassifier-notes_.md",
                     "playa29.SummerHolidayAlbum2024.jpg", "playa29.3f2a9c1d7b5e4f6a7b8c.jpg",
                     "KeyJsonV2StoreHelper.test.ts"):
            with self.subTest(name):
                self.assert_name(name, text=False)
        for name in ("glpat-rotation-notes-2026-12-30.md", "github_pat_rotation_schedule_26.md",
                     "ya29.summer_holiday_album_2024", "AIzation-of-a-company-2026", "KeyJsonStore.test.ts",
                     "task-ant-colony-notes"):
            with self.subTest(name, field="text"):
                self.assert_name(name)

    def test_a_credential_after_an_escape_has_the_start_of_a_word(self):
        for secret in ("xo" + "xb-" + "1234567890", "gl" + "pat-" + "a1B2_" * 4, "sk" + "-proj-" + "a1B2" * 4):
            for escape in ("\\n", "\\b", "\\f", "\\v", "\\0", "\\075", "\\x3d", "\\u003d", "%3D", "%253D",
                           "\x1b[32m", "\x1b[m", "\x1b[01;31m\x1b[K", "\\u001b[32m"):
                with self.subTest(secret[:5], escape=escape):
                    self.assertEqual(obs.redact(f"a{escape}{secret} b", ())[0], f"a{escape}[REDACTED] b")

    def test_a_credential_inside_a_longer_word_goes_too(self):
        mixed = "a1B2c3D4e5F6g7H8i9J0"
        for secret in ("sk-" + "ant-" + mixed, "ey" + "JhbGciOiJ9x." + "eyJzdWIiOjF9" + ".sIgNaTuRe",
                       "ey" + "JhbGciOiJ9x." + "kZXktY29" + ".sIgNaTuRe",
                       "ey" + "JsonHeader." + "eyJzdWIiOjF9" + ".sIg",
                       "gh" + "p_" + mixed, "AK" + "IA" + "ABCD1234" * 2, "AI" + "za" + mixed,
                       "github" + "_pat_" + mixed, "gl" + "pat-" + mixed, "ya" + "29." + mixed,
                       "xo" + "xb-" + "123456789012-a1B2c3D4"):
            for path in (False, True):
                with self.subTest(secret[:6], path=path):
                    self.assertEqual(obs.redact(f"KEY{secret} b", (), path=path), ("KEY[REDACTED] b", 1))

    def test_a_random_value_that_reads_as_joined_words_goes_in_a_text(self):
        value = "gl" + "pat-" + "IJzwoocJ8JTTqxfrHgqg"
        self.assertEqual(obs.redact(f"a {value} b", ())[0], "a [REDACTED] b")

    def test_a_long_hostile_path_is_read_in_a_bounded_time(self):  # H2: 80,000 characters took 9 s
        for part in ("sk-", "sk-1-", "xoxb-1-", "eyJaaaaaaaa-", "glpat-a-", "glpat-AbCd", "sk-A1__",
                     "xoxd-", "xoxd-1%2B"):
            with self.subTest(part):
                start = perf_counter()
                self.assertEqual(obs.redact(part * (80_000 // len(part)), (), path=True), ("[REDACTED]", 1))
                obs.redact((part * obs.MAX_FIELD_BYTES)[:obs.MAX_FIELD_BYTES], (), path=True)
                self.assertLess(perf_counter() - start, 2)
        for part in ("token%20", "bearer\\n", "xoxd-1%2B ", "\\\\"):  # these two shapes are looked for in the whole text
            for path in (False, True):
                with self.subTest(part, path=path):
                    start = perf_counter()
                    obs.redact(part * (80_000 // len(part)), (), path=path)
                    self.assertLess(perf_counter() - start, 2)

    def test_what_lightning_redact_takes_for_a_credential_goes_here_too(self):
        # R4: two lists in one package. Each value has the shortest length that its pattern of lightning_redact takes
        mixed = "a1B2c3D4e5F6g7H8i9J0"
        shortest = ("sk-" + "ant-" + mixed[:8], "sk" + "-" + mixed[:16], *("gh" + f"{k}_" + mixed for k in "porsu"),
                    "gh" + "p_" + "a1B2_" * 4, "github" + "_pat_" + mixed, "AI" + "za" + mixed,
                    *("xo" + f"x{k}-" + "1234567890" for k in "abcdeprs"), "gl" + "pat-" + mixed,
                    "ey" + "J" + mixed[:8] + ".a.b", "AK" + "IA" + "ABCD1234" * 2,
                    "ya" + "29." + mixed, "Bea" + "rer " + mixed[:16], "tok" + "en " + mixed[:16])
        theirs = [*lightning_redact.TOKENS, lightning_redact.BEARER]
        # An edit there, also inside a pattern, fails here: then this module, the values above and the table of
        # tests/test_redactor_parity.py need a look
        escape, space = obs._ESCAPE, r"(?:\s|\\+[nrt]|%(?:25)*(?:20|0[AD]))"
        self.assertEqual([(pattern.pattern.replace(obs._EDGE, "EDGE"), pattern.flags & re.IGNORECASE) for pattern in theirs], [
            (rf"xoxd-(?:[A-Za-z0-9+/_\-]|{escape}){{10,}}={{0,2}}", 0),
            (r"github_pat_[A-Za-z0-9_]{20,}", 0), (r"EDGEAIza[0-9A-Za-z_\-]{20,}", 0),
            (r"xox[abceprs]-[A-Za-z0-9\-]{10,}", 0), (r"AKIA[0-9A-Z]{16}", 0), (r"glpat-[A-Za-z0-9_\-]{20,}", 0),
            (r"(?:EDGEgh[pousr]_|gh[pousr]_(?=[A-Za-z0-9]{20}))[A-Za-z0-9_]{20,}", 0),
            (r"EDGEsk-ant-[A-Za-z0-9_\-]{8,}", 0), (r"EDGEsk-[A-Za-z0-9_\-]{16,}", 0),
            (r"EDGEya29\.[0-9A-Za-z_\-]{20,}", 0),
            (r"EDGE(?:(?<![_\-])eyJ[A-Za-z0-9_\-]{8,}|eyJ(?:(?![_\-]eyJ)[A-Za-z0-9_\-]){8,})(?:\.[A-Za-z0-9_\-]+){2,}", 0),
            (rf"(?i)(?:(?<!\\)\\+)?EDGE(?:bearer{space}+|token{space}+)(?:[A-Za-z0-9._~+/\-]|{escape}){{16,}}=*", re.IGNORECASE)])
        for pattern in theirs:
            with self.subTest(pattern.pattern):
                self.assertTrue([v for v in shortest if pattern.fullmatch(v) and not pattern.fullmatch(v[:-1])])
        google = tuple("AI" + "za" + (mixed * 2)[:n] for n in (34, 35))
        for value in shortest + google:
            with self.subTest(value[:7], length=len(value)):
                self.assertTrue(any(pattern.fullmatch(value) for pattern in theirs))
                self.assertEqual(obs.redact(f"a {value} b", ()), ("a [REDACTED] b", 1))
                # A path asks 20 characters after "sk-", because an ordinary run id is refused there
                longer = value + "k1L2" if value.startswith("sk" + "-") else value
                self.assertEqual(obs.redact(f"d/{longer}", (), path=True), ("d/[REDACTED]", 1))
        # A JWT of two parts is taken here only
        only_here = "ey" + "JhbGciOiJ9x." + "eyJzdWIiOjF9"
        self.assertFalse(any(pattern.search(only_here) for pattern in theirs))
        self.assertEqual(obs.redact(f"a {only_here} b", ()), ("a [REDACTED] b", 1))

    def test_a_slack_cookie_goes_whole_and_a_name_with_its_prefix_stays(self):
        for value in ("AbCd1fGh/jKl+OpQ==", "AbCd1fGh%2FjKl%2BOpQ%3D%3D", "AbCdEfGhIj%252BKlOpQ", "AbCd1fGh/jKl%2bOpQ"):
            for path in (False, True):
                with self.subTest(value, path=path):
                    secret = "xo" + "xd-" + value
                    self.assertEqual(obs.redact(f"d={secret}; b", (), path=path), ("d=[REDACTED]; b", 1))
        self.assert_name("docs/xoxd-rotation/notes-for-december/2026.md", text=False)
        self.assert_name("xoxd-rotation-notes-for-december.md")

    def test_secret_in_identity_fields_refused(self):
        with self.assertRaises(obs.ObservationError) as ctx:
            observe(after={f"dir/{SECRET}.txt": b"x"}, before={})
        self.assertEqual(ctx.exception.reason, "secret-in-identity")
        with self.assertRaises(obs.ObservationError):
            observe(attempt_id=SECRET)

    def test_secret_in_artifact_content_is_never_exported(self):
        d = observe(before={}, after={"out.txt": SECRET.encode()}).to_dict()
        self.assertNotIn(SECRET, json.dumps(d))
        self.assertEqual(d["artifacts"][0]["sizeBytes"], len(SECRET))


class ArtifactAndEffectTests(unittest.TestCase):
    def test_diff_and_observed_effects(self):
        before = {"keep.txt": b"1", "edit.txt": b"old", "gone.txt": b"x"}
        after = {"keep.txt": b"1", "edit.txt": b"new", "new.txt": b"n"}
        d = observe(before=before, after=after).to_dict()
        changes = {a["path"]: a for a in d["artifacts"]}
        self.assertEqual(set(changes), {"edit.txt", "gone.txt", "new.txt"})
        self.assertEqual(changes["edit.txt"]["change"], "modified")
        self.assertEqual(changes["edit.txt"]["beforeSha256"], sha256(b"old").hexdigest())
        self.assertEqual(changes["edit.txt"]["afterSha256"], sha256(b"new").hexdigest())
        self.assertIsNone(changes["new.txt"]["beforeSha256"])
        self.assertIsNone(changes["gone.txt"]["afterSha256"])
        self.assertEqual({(e["kind"], e["path"], e["evidence"]) for e in d["effects"]},
                         {("write", "edit.txt", "observed"), ("delete", "gone.txt", "observed"),
                          ("create", "new.txt", "observed")})

    def test_uncorroborated_declared_effect_is_inferred(self):
        evts = events({"seq": 1, "kind": "effect", "effect": "write", "path": "claimed.txt"},
                      {"seq": 2, "kind": "effect", "effect": "create", "path": "real.txt"},
                      {"seq": 3, "kind": "effect", "effect": "network"})
        d = observe(evts, before={}, after={"real.txt": b"r"}).to_dict()
        got = {(e["kind"], e.get("path"), e["evidence"]) for e in d["effects"]}
        self.assertEqual(got, {("write", "claimed.txt", "inferred"), ("create", "real.txt", "observed"),
                               ("network", None, "inferred")})

    def test_effect_fields_follow_the_allow_list(self):
        evts = events({"seq": 1, "kind": "effect", "effect": "write", "path": "private/where.txt"})
        no_path = make_inventory(allowedEventFields=["effect"])
        d = observe(evts, inventory=no_path).to_dict()
        self.assertEqual(d["effects"], [{"kind": "write", "path": None, "evidence": "inferred"}])
        self.assertNotIn("private/where.txt", json.dumps(d))
        self.assertEqual(d["redaction"]["droppedFields"], 2)  # path and terminal state
        no_kind = make_inventory(allowedEventFields=["path"])
        d = observe(evts, inventory=no_kind).to_dict()
        self.assertEqual(d["effects"], [])  # no allowed kind: no effect claim at all

    def test_effect_path_secret_redacted(self):
        evts = events({"seq": 1, "kind": "effect", "effect": "write", "path": f"d/{SECRET}"})
        d = observe(evts).to_dict()
        self.assertNotIn(SECRET, json.dumps(d))
        self.assertEqual(d["effects"][0]["path"], "d/[REDACTED]")

    def test_invalid_effect_path_is_malformed_not_fatal(self):
        evts = events({"seq": 1, "kind": "effect", "effect": "write", "path": "../escape"})
        d = observe(evts).to_dict()
        self.assertEqual(d["loss"]["malformedEvents"], 1)
        self.assertEqual(d["terminal"], "unobserved")
        self.assertEqual(d["effects"], [])

    def test_non_json_raw_event_values_use_fixed_reason(self):
        for bad in (b"bytes", object(), float("nan"), {1: 1, "a": 2}):
            evts = events({"seq": 1, "kind": "message", "provider_raw": bad})
            with self.assertRaises(obs.ObservationError, msg=repr(bad)) as ctx:
                observe(evts)
            self.assertEqual(ctx.exception.reason, "invalid-events")

    def test_unobserved_artifacts_when_not_supplied(self):
        d = observe().to_dict()
        self.assertEqual(d["artifacts"], [])
        self.assertFalse(d["artifactsObserved"])
        self.assertTrue(observe(before={}, after={}).to_dict()["artifactsObserved"])

    def test_artifact_path_and_limits(self):
        for bad in ("../x", "/abs", "a\\b", "a//b", "", "a/./b"):
            with self.assertRaises(obs.ObservationError, msg=bad):
                observe(before={}, after={bad: b"x"})
        with self.assertRaises(obs.ObservationError):
            observe(before={}, after={f"f{i}": b"x" for i in range(obs.MAX_ARTIFACTS + 1)})
        with self.assertRaises(obs.ObservationError):
            observe(before={}, after={"big": b"x" * (obs.MAX_ARTIFACT_BYTES + 1)})
        with self.assertRaises(obs.ObservationError):
            observe(before={}, after={"s": "text"})
        with self.assertRaises(obs.ObservationError):  # one side only is not a diff
            observe(before={})


class RetentionAndReuseTests(unittest.TestCase):
    def test_verify_roundtrip_and_expiry(self):
        o = observe()
        again = obs.verify_observation(o.canonical_bytes, expected_sha256=o.sha256, now=NOW + 59)
        self.assertEqual(again.sha256, o.sha256)
        with self.assertRaises(obs.ObservationError) as ctx:
            obs.verify_observation(o.canonical_bytes, expected_sha256=o.sha256, now=NOW + 60)
        self.assertEqual(ctx.exception.reason, "observation-expired")

    def test_drift_future_format_and_tamper_refused(self):
        o = observe()
        with self.assertRaises(obs.ObservationError) as ctx:
            obs.verify_observation(o.canonical_bytes, expected_sha256="0" * 64, now=NOW)
        self.assertEqual(ctx.exception.reason, "observation-drift")
        for mutate in (lambda d: d.update(format="braid-harness-observation/v9"),
                       lambda d: d.update(extra=1),
                       lambda d: d.update(executionAuthorization=True),
                       lambda d: d.update(terminal="success"),
                       lambda d: d.update(retainUntil=True)):
            d = o.to_dict()
            mutate(d)
            raw = canonical(d)
            with self.assertRaises(obs.ObservationError, msg=d):
                obs.verify_observation(raw, expected_sha256=sha256(raw).hexdigest(), now=NOW)

    def test_verify_with_inventory_rejects_leaked_secret(self):
        d = observe().to_dict()
        d["events"][0]["text"] = SECRET
        d["normalizedEventsSha256"] = sha256(canonical(d["events"])).hexdigest()
        raw = canonical(d)
        with self.assertRaises(obs.ObservationError) as ctx:
            obs.verify_observation(raw, expected_sha256=sha256(raw).hexdigest(), now=NOW,
                                   inventory=make_inventory())
        self.assertEqual(ctx.exception.reason, "secret-in-export")

    def test_purged_record_is_not_reusable(self):
        purged = obs.purge_expired([observe()], now=NOW + 60)[0][0]
        with self.assertRaises(obs.ObservationError):
            obs.verify_observation(purged.canonical_bytes, expected_sha256=purged.sha256, now=NOW)


class PurgeTests(unittest.TestCase):
    def test_purge_drops_payload_but_retains_failures(self):
        ok = observe(events({"seq": 1, "kind": "message", "text": "x"}), attempt_id="ok")
        bad = observe(events({"seq": 1, "kind": "message", "text": "x"}, terminal="failed"),
                      attempt_id="bad", before={}, after={"o": b"1"})
        live = observe(attempt_id="live", retention_seconds=3600)
        kept, receipt = obs.purge_expired([ok, bad, live], now=NOW + 600)
        by_id = {o.to_dict()["attemptId"]: o.to_dict() for o in kept}
        self.assertEqual(len(kept), 3)  # nothing silently disappears
        self.assertEqual(by_id["live"]["state"], "retained")
        self.assertEqual(by_id["ok"]["state"], "purged")
        self.assertEqual(by_id["ok"]["events"], [])
        self.assertEqual(by_id["bad"]["state"], "purged")
        self.assertEqual(by_id["bad"]["terminal"], "failed")
        self.assertEqual(by_id["bad"]["artifacts"], [])
        self.assertEqual(by_id["bad"]["rawEventsSha256"], bad.to_dict()["rawEventsSha256"])
        self.assertEqual(by_id["bad"]["purgedPayloadSha256"], bad.sha256)
        self.assertEqual({r["attemptId"] for r in receipt["purged"]}, {"ok", "bad"})
        self.assertNotIn("events", json.dumps(receipt))

    def test_purge_is_idempotent(self):
        kept, _ = obs.purge_expired([observe()], now=NOW + 60)
        again, receipt = obs.purge_expired(kept, now=NOW + 120)
        self.assertEqual(again[0].sha256, kept[0].sha256)
        self.assertEqual(receipt["purged"], [])


class ImmutabilityTests(unittest.TestCase):
    def test_frozen(self):
        o = observe()
        with self.assertRaises(FrozenInstanceError):
            o.sha256_override = 1  # type: ignore[attr-defined]
        with self.assertRaises(TypeError):
            o.data["terminal"] = "completed"
        d = o.to_dict()
        d["terminal"] = "tampered"
        self.assertEqual(o.to_dict()["terminal"], "completed")
        self.assertEqual(thaw(o.data), o.to_dict())


if __name__ == "__main__":
    unittest.main()
