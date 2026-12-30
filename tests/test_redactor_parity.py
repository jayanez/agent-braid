# SPDX-License-Identifier: AGPL-3.0-only
"""One table for the redactors of the package: a credential of a named form that one of them finds, all of them find.

A row is a value of a named form, a column is what stands around it or how it is escaped. The readers are the two
redactors, ``Secrets.redact_json`` and the scan of the output of a host. A cell that a reader does not find is in
``EXCEPTIONS`` with its reason, and an exception that is found after all fails too.
"""
import json
import re
from time import perf_counter
import unittest

from agent_braid import harness_observation, lightning_hosts, lightning_redact

# Made up and put together here, so that no scanner takes this file for one that holds a credential.
MIXED = "a1B2c3D4e5F6g7H8i9J0"
HEAD, REST = "ey" + "JhbGciOiJub25lIn0", ".ey" + "JzdWIiOjF9" + ".c2lnbmF0dXJl"
KEY = "-----BEGIN RSA " + "PRIVATE KEY-----\nMIIEpAIBAAKCAQEA+x/y4Zq8\nq83vEjRWeJASNFZ4kBI0Vg==\n-----END RSA " + "PRIVATE KEY-----"
PGP = ("-----BEGIN PGP " + "PRIVATE KEY BLOCK-----\n\nlQOYBGWa1x8BCADK3vPq7+Zy/w8R\nT2mX5kLd9sBf4HjN\n=aB3d\n"
       "-----END PGP " + "PRIVATE KEY BLOCK-----")
FORMS = {
    "sk-ant-": "sk-" + "ant-api03-" + MIXED, "sk-": "sk" + "-proj-" + MIXED,
    **{f"gh{k}_": "gh" + f"{k}_" + MIXED for k in "pousr"}, "github_pat_": "github" + "_pat_" + MIXED + "_" + MIXED,
    "AIza": "AI" + "za" + MIXED, "AKIA": "AK" + "IA" + "ABCD1234" * 2, "ya29.": "ya" + "29." + MIXED,
    "glpat-": "gl" + "pat-" + MIXED, **{f"xox{k}-": "xo" + f"x{k}-" + "1234567890-" + MIXED for k in "abceprs"},
    "xoxd-": "xo" + "xd-" + "AbCd1fGh/jKl+OpQ==", "xoxd-, a / before a digit": "xo" + "xd-" + "AbCdEfGh/jKl+OpQ1==",
    "JWT": HEAD + REST, "JWT, a head of 3,000": HEAD + "aB3_" * 750 + REST,
    "Bearer": "Bea" + "rer " + "a1B2c3D4/e5F6+g7~H8_i9==", "token": "tok" + "en " + "a1B2c3D4/e5F6+g7~H8_i9==",
    "private key": KEY, "private key, cut": KEY[:KEY.index("\n-----END")],
    "PGP private key": PGP, "PGP private key, cut": PGP[:PGP.index("\n=")]}
RESERVED = re.compile(r"[^A-Za-z0-9._~\-]")


def percent(text: str) -> str:
    return RESERVED.sub(lambda m: f"%{ord(m.group()):02X}", text)


def escaped(text: str) -> str:
    """The value as a program writes it in JSON that escapes "/" and more characters than it must."""
    return re.sub(r"[+=]", lambda m: f"\\u{ord(m.group()):04X}", json.dumps(text)[1:-1]).replace("/", "\\/")


# What stands before the value and after it, and how the value is written.
COLUMNS = {
    "raw": lambda v: f"a {v} b", "at the end of a text": lambda v: f"a {v}", "alone": lambda v: v,
    "after a line break": lambda v: f"a\n{v}\nb", "after CRLF": lambda v: f"a\r\n{v}\r\nb", "after a tab": lambda v: f"a\t{v}\tb",
    **{f"after the escape {e}": lambda v, e=e: f"a{e}{v}{e}b" for e in (
        "\\n", "\\r", "\\t", "\\b", "\\f", '\\"', "\\\\", "\\/", "\\u000a", "\\u003D", "\\\\n", "\\\\u000a")},
    "after a colour code": lambda v: f"\x1b[32m{v}\x1b[0m",
    "after a hyphen": lambda v: f"a-{v}", "after an underscore": lambda v: f"a_{v}",
    "after the word token": lambda v: f"the token {v} b", "after the word Bearer": lambda v: f"Authorization: Bearer {v}",
    "after Bearer and a line break": lambda v: f"Bearer\n{v}\n",
    "percent-encoded": lambda v: "d=" + percent(v) + "; b", "percent-encoded in lower case": lambda v: "d=" + re.sub(
        "%..", lambda m: m.group().lower(), percent(v)) + "; b",
    "percent-encoded twice": lambda v: "d=" + percent(percent(v)) + "; b",
    "after a percent escape": lambda v: "d%3D" + percent(v) + "%3B", "with JSON escapes": lambda v: f'{{"a":"{escaped(v)}"}}',
    "with its hyphens, dots and underscores percent-encoded": lambda v: "d=" + percent(v).replace("-", "%2D").replace(
        ".", "%2E").replace("_", "%5F") + "; b",
    "after a letter": lambda v: f"KEY{v} b", "after a digit": lambda v: f"KEY7{v} b"}
# Each prefix with 24 letters after it, "AKIA" with its 16 capitals, and the two forms that have another shortest length.
LETTERS = {**{form: value[:value.index(MIXED)] for form, value in FORMS.items() if MIXED in value and "JWT" not in form},
           "sk-": "sk" + "-", "sk-ant-": "sk-" + "ant-", "github_pat_": "github" + "_pat_",
           **{f"xox{k}-": "xo" + f"x{k}-" for k in "abcdeprs"}, "Bearer": "Bea" + "rer ", "token": "tok" + "en "}
LOWER, UPPER = "letters of one case alone", "letters of both cases alone"
OTHERS = [*((LOWER, form, prefix + "qwhzkvxjrtnpmbdfgslcyqwz") for form, prefix in LETTERS.items()),
          *((UPPER, form, prefix + "aBcDeFgHiJkLmNoPqRsTuVwX") for form, prefix in LETTERS.items()),
          (LOWER, "AKIA", "AK" + "IA" + "QWHZKVXJRTNPMBDF"),
          ("a short one", "JWT of two parts", HEAD + REST[:REST.rindex(".")]), ("a short one", "sk-ant- and 7", "sk-" + "ant-" + "a1B2c3D")]

OBSERVE, REDACTOR, REDACT_JSON, SCAN = "harness_observation.redact", "Redactor", "Secrets.redact_json", "Secrets.scan"
ALL = (OBSERVE, REDACTOR, REDACT_JSON, SCAN)
LIGHTNING = (REDACTOR, REDACT_JSON, SCAN)
SLACK = tuple(f"xox{k}-" for k in "abcdeprs")
INSIDE = ("after a letter", "after a digit")  # directly, inside a longer word
# A value of no known form behind a name. No reader of Lightning finds it, with any value: a hit of the scan refuses a whole
# run, so this is a limit that SECURITY.md states and not a pattern. harness_observation takes it only when it is long.
NAMED = {"token=": "token={}", "token:": "token: {}", '"token":"..."': '{{"token":"{}"}}', "access_token=": "access_token={}"}
OVER = "with its hyphens, dots and underscores percent-encoded"
# (readers, column, forms, the reason). A cell of these that is found fails, so the list says what is true.
EXCEPTIONS = (
    ((OBSERVE, REDACT_JSON, SCAN), OVER, tuple(form for form in FORMS if form not in ("AIza", "AKIA", "Bearer", "token")),
     "No standard encoder escapes these three characters. Redactor decodes each word; the others look for the prefix as it is."),
    *((LIGHTNING, column, ("JWT", "JWT, a head of 3,000", "sk-ant-", "ya29.", "AIza"),
     "Ordinary names have the first three inside a word: KeyJsonStore.test.ts, task-ant-colony-notes, playa29.summer_album, and "
     "base64 has AIza by chance. Only harness_observation has a grammar of ordinary names.") for column in INSIDE),
    *((ALL, column, ("sk-", "Bearer", "token"), "Ordinary words end so: task-, forbearer, cryptotoken.") for column in INSIDE),
    *(((REDACT_JSON, SCAN), column, ("token",),
       "A hit of the scan refuses a run, and an output has 'token self.assertEqual'. So they need a digit after 'token'.")
      for column in (LOWER, UPPER)),
    ((OBSERVE,), LOWER, ("sk-", "AIza", "glpat-", "ya29.", "github_pat_", *SLACK),
     "Its grammar of ordinary names takes letters alone for a word: sk-learn-pipeline-notes, xoxb-rotation-notes. A real value "
     "of these forms is random, and almost always has a digit and both cases."),
    ((OBSERVE,), UPPER, SLACK, "The same: after a Slack prefix it needs a digit."),
    (LIGHTNING, "a short one", ("JWT of two parts", "sk-ant- and 7"),
     "They ask three parts, because 'eyJhbGciOiJ9.two' stays, and 8 characters. A signed JWT has three, and a real key is longer."),
)


def left(text: str, value: str) -> bool:
    """Whether ``text`` still has four characters in a row of the secret part of ``value``, as written or decoded."""
    for _ in range(2):
        text = lightning_redact.unquote(text)
    text = re.sub(r"\\+u([0-9A-Fa-f]{4})", lambda m: chr(int(m.group(1), 16)), text).replace("\\/", "/")
    body = re.sub(r"^(?:Bearer|token) ", "", value)
    return any(body[at:at + 4] in text for at in range(len(body) - 3))


def found(cell: str, value: str) -> dict[str, bool]:
    secrets = lightning_hosts.Secrets()
    record = {"text": cell, "list": [cell]}
    line = json.dumps(record)
    return {OBSERVE: not left(harness_observation.redact(cell, ())[0], value),
            REDACTOR: not left(lightning_redact.Redactor(bytes(16), home="/none").clean(record)["text"], value),
            REDACT_JSON: not left(secrets.redact_json(record)["text"], value),
            SCAN: bool(secrets.scan(cell) and secrets.scan(line) and secrets.scan(json.dumps(record, ensure_ascii=False)))}


class ParityTests(unittest.TestCase):
    def test_every_reader_finds_every_form_in_every_place(self):
        cells = [(column, form, place(value), value) for column, place in COLUMNS.items() for form, value in FORMS.items()]
        cells += [(column, form, f"a {value} b", value) for column, form, value in OTHERS]
        missed = {(reader, column, form) for column, form, cell, value in cells
                  for reader, ok in found(cell, value).items() if not ok}
        expected = {(reader, column, form) for readers, column, forms, _ in EXCEPTIONS for reader in readers for form in forms}
        self.assertEqual(sorted(missed - expected), [], "missed, and not in EXCEPTIONS")
        self.assertEqual(sorted(expected - missed), [], "found, so it is no exception")

    def test_a_value_of_no_known_form_behind_a_name_is_a_limit(self):
        for name, place in NAMED.items():
            for value, readers in ((MIXED, set()), (MIXED * 3, {OBSERVE})):
                with self.subTest(name, length=len(value)):
                    cell = place.format(value)
                    self.assertEqual({reader for reader, ok in found(cell, value).items() if ok}, readers)
            for form in ("ghp_", "sk-ant-", "JWT"):  # a value of a known form is found there too
                with self.subTest(name, form=form):
                    self.assertEqual(set(found(place.format(FORMS[form]), FORMS[form]).values()), {True})

    def test_the_table_has_a_value_for_each_pattern(self):
        # An edit of a pattern of lightning_redact also fails the copy in tests/test_harness_observation.py.
        for pattern in (*lightning_redact.SECRET_PATTERNS, lightning_redact.PRIVATE_KEY, lightning_redact.BEARER):
            with self.subTest(pattern.pattern[-60:]):
                self.assertTrue(any(pattern.search(value) for value in FORMS.values()))
        self.assertEqual(lightning_redact._EDGE, harness_observation._EDGE)
        self.assertEqual(lightning_redact._ESCAPE, harness_observation._ESCAPE)

    def test_ordinary_text_stays_in_every_reader(self):
        for text in ("KeyJsonStore.test.ts", "task-ant-colony-notes", "playa29.album", "highs_and_lows_of_the_year_2026",
                     "docs/xoxd-hugs/a.md", "the token is a word", "-----BEGIN CERTIFICATE REQUEST", "-----BEGIN PGP PUBLIC KEY BLOCK-----"):
            with self.subTest(text):
                record = {"text": text}
                self.assertEqual(lightning_redact.Redactor(bytes(16), home="/none").clean(record), record)
                self.assertEqual(lightning_hosts.Secrets().redact_json(record), record)
                if "BEGIN" not in text:
                    self.assertEqual(harness_observation.redact(text, ()), (text, 0))

    def test_a_word_that_begins_with_the_letter_of_an_escape_leaves_json(self):
        secrets = lightning_hosts.Secrets()
        for before in ("\t", "\b", "\\\t", "\\", "\\\\", "a\\"):  # "\t" and "oken" are "\\token" in JSON text
            for word in ("oken ", "earer ", "token ", "bearer "):
                with self.subTest(before + word):
                    after = secrets.redact_json({"a": before + word + MIXED, "b": "z"})  # it reads the result as JSON
                    self.assertEqual(after["b"], "z")
                    if word in ("token ", "bearer "):
                        self.assertFalse(left(after["a"], MIXED))
        start = "\\" * 100_000
        for pattern in (lightning_redact.BEARER, lightning_redact.SECRET_PATTERNS[-2]):
            begun = perf_counter()
            pattern.sub("", start)
            self.assertLess(perf_counter() - begun, 2)

    def test_base64_with_a_prefix_by_chance_stays(self):
        text = "iVBORw0KGgo" + "AI" + "za" + MIXED + "+/Qk0="
        self.assertEqual(lightning_hosts.Secrets().scan(text), [])

    def test_the_text_after_a_private_key_stays(self):
        record = {"a": f"x {KEY} y", "b": KEY[:60], "c": "-----BEGIN " + "PRIVATE KEY----- is its first line", "d": "z"}
        after = lightning_hosts.Secrets().redact_json(record)
        self.assertEqual((after["a"], after["c"], after["d"]), ("x [REDACTED] y", "[REDACTED] is its first line", "z"))


if __name__ == "__main__":
    unittest.main()
