# SPDX-License-Identifier: AGPL-3.0-only
"""SPEC-074 REQ-003 / SC-003 (T004): typed placeholders and a clean post-redaction scan."""
from itertools import product
import json
from time import perf_counter
import unittest
from unittest.mock import patch

from agent_braid import lightning_hosts
from agent_braid import lightning_redact as r

SALT = bytes(range(16))
HOME = '/Users/owner'
# Synthetic shapes only; none is a real credential.
SAMPLES = {
    'secret': ('the value s3cr3t-literal-value here', '[REDACTED:secret]'),
    'token': ('key sk-ant-' + 'A' * 24 + ' and ghp_' + 'b' * 30 + ' and AKIA' + 'C' * 16, '[REDACTED:token]'),
    'bearer': ('Authorization: Bearer ' + 'x' * 32, '[REDACTED:bearer]'),
    'private-key': ('-----BEGIN RSA PRIVATE KEY-----\nMIIabc\n-----END RSA PRIVATE KEY-----', '[REDACTED:private-key]'),
    'email': ('mail Owner@Example.org now', '[REDACTED:email:'),
    'home': (HOME + '/repo/file.py', '~/repo/file.py'),
}


def redactor(salt=SALT):
    return r.Redactor(salt, secrets=['s3cr3t-literal-value'], home=HOME)


class RedactTests(unittest.TestCase):
    def test_every_class_is_detected_then_replaced_by_its_placeholder(self):
        red = redactor()
        for cls, (text, placeholder) in SAMPLES.items():
            with self.subTest(cls=cls):
                self.assertIn(cls, red.scan(text))  # negative control: a disabled pattern fails here
                out = red.clean_text(text)
                self.assertIn(placeholder, out)
                self.assertEqual(red.scan(out), [])

    def test_every_form_of_a_token_goes(self):
        # Parts are joined here, so that no scanner takes this file for one that holds a credential.
        body = 'a1B2c3D4e5F6g7H8i9J0'
        jwt = 'ey' + 'JhbGciOiJub25lIn0.' + 'ey' + 'JzdWIiOjF9.' + 'c2lnbmF0dXJl'
        values = ['gh' + f'{k}_' + body for k in 'pousr'] + ['gl' + 'pat-' + body, jwt]
        values += ['xo' + f'x{k}-' + '1234567890-abc' for k in 'abcdeprs']
        red, secrets = redactor(), lightning_hosts.Secrets()
        for value in values:
            with self.subTest(value[:7]):
                self.assertEqual(red.scan(f'a {value} b'), ['token'])
                self.assertEqual(red.clean_text(f'a "{value}" b'), 'a "[REDACTED:token]" b')
                self.assertEqual(red.redact('x%20' + value.replace('-', '%2D').replace('.', '%2E').replace('_', '%5F')),
                                 '[REDACTED:encoded]')
                self.assertEqual(red.redact(f'a-{value}'), 'a-[REDACTED:token]')
                self.assertEqual(secrets.redact(f'a {value} b'), 'a [REDACTED] b')
                self.assertTrue(secrets.scan(value))
                with self.assertRaises(r.RedactionError):
                    red.clean([value[:6], value[6:]])

    def test_no_part_of_a_slack_cookie_stays(self):
        # The value is base64: raw it has "+", "/" and "=", and in a cookie or in JSON text these are escaped.
        plain = 'xo' + 'xd-' + 'AbCdEfGhIjKl+OpQrStUv/wxyz0123456789=='
        short = 'xo' + 'xd-' + 'AbCd+qrst/zz=='
        red, secrets = redactor(), lightning_hosts.Secrets()
        for value in (plain, short):
            percent = value.replace('+', '%2B').replace('/', '%2F').replace('=', '%3D')
            for form in (value, percent, percent.lower(), percent.replace('%', '%25'),
                         value.replace('+', '\\u002B').replace('/', '\\u002f').replace('=', '\\u003D'), value.replace('/', '\\/')):
                with self.subTest(form[5:]):
                    self.assertEqual(red.scan(f'a {form} b'), ['token'])
                    self.assertEqual(red.clean_text(f'Cookie: d={form}; b'), 'Cookie: d=[REDACTED:token]; b')
                    self.assertEqual(red.clean_text(f'the token {form} b'), 'the token [REDACTED:token] b')
                    self.assertEqual(secrets.redact(f'a {form} b'), 'a [REDACTED] b')
                    with self.assertRaises(r.RedactionError):
                        red.clean([form[:6], form[6:]])

    def test_ordinary_text_near_a_token_stays(self):
        for text in ('the prefix glpat- and ghr_ and xoxc-', 'eyJhbGciOiJ9 alone', 'eyJhbGciOiJ9.two', 'keyJson.parser.test',
                     'glpat-short', 'xoxe-hugs', 'xoxd-hugs', 'xoxd-a%20b', 'ghr_short'):
            with self.subTest(text):
                self.assertEqual(redactor().clean_text(text), text)

    def test_a_long_text_that_is_almost_a_token_is_read_fast(self):
        head = 'eyJ' + 'a' * 8
        for part in ('eyJ-', head, head + '-', head + '_', 'token ', 'token%20', 'bearer\\n', '-----BEGIN PRIVATE KEY-----', head + '.', head + '.a-', 'glpat-', 'ghr_', 'xoxe-', 'xoxd-', 'xoxd-a%2B ', 'xoxd-%', (head + '-') * 340 + '.'):
            with self.subTest(part[:14]):
                start = perf_counter()
                for pattern in (*r.SECRET_PATTERNS, r.BEARER, r.PRIVATE_KEY):
                    pattern.sub('', part * (100_000 // len(part)) + '!')
                self.assertLess(perf_counter() - start, 2)

    def test_email_tags_are_stable_within_a_run_and_unlinkable_across_runs(self):
        first, again, other = redactor(), redactor(), redactor(bytes(16))
        tag = first.redact('owner@example.org')
        self.assertRegex(tag, r'^\[REDACTED:email:[0-9a-f]{8}\]$')
        self.assertEqual(tag, again.redact('OWNER@example.org'))
        self.assertNotEqual(tag, other.redact('owner@example.org'))
        self.assertNotEqual(len(r.new_salt()), 0)
        self.assertNotEqual(r.new_salt(), r.new_salt())
        with self.assertRaises(r.RedactionError):
            r.Redactor(b'short')

    def test_emails_finds_what_the_pattern_finds_and_reads_a_long_run_once(self):
        for size in range(1, 7):
            for text in map(''.join, product('a.@1 ', repeat=size)):
                self.assertEqual([m.span() for m in r.emails(text)], [m.span() for m in r.EMAIL.finditer(text)], text)
        # An address directly behind another one starts inside a run, so an edge alone would lose it.
        behind = 'owner@example.org1second@example.org'
        self.assertEqual([m.group() for m in r.emails(behind)], ['owner@example.org', '1second@example.org'])
        self.assertNotIn('@', redactor().redact(behind))
        for part in ('xoxd-%2', 'a', 'a1.', '%', 'a@b.co1'):
            with self.subTest(part):
                start = perf_counter()
                redactor().redact(part * (100_000 // len(part)))
                self.assertLess(perf_counter() - start, 2)

    def test_json_values_including_keys_are_redacted(self):
        record = {'messages': [{'role': 'user', 'text': SAMPLES['bearer'][0]}],
                  'owner@example.org': {'path': HOME + '/x', 'n': 3, 'ok': True, 'none': None}}
        out = redactor().clean(record)
        dumped = json.dumps(out)
        self.assertEqual(redactor().scan(dumped), [])
        self.assertEqual(out['messages'][0]['role'], 'user')
        self.assertIn('~/x', dumped)
        self.assertNotIn('example.org', dumped)

    def test_an_unclean_result_is_refused(self):
        red = redactor()
        with patch.object(r, 'TOKENS', []), patch.object(red, 'scan', return_value=['token']):
            with self.assertRaises(r.RedactionError) as caught:
                red.clean_text(SAMPLES['token'][0])
        self.assertEqual(caught.exception.code, 'redaction-incomplete')
        self.assertNotIn('sk-ant', str(caught.exception))

    def test_home_prefix_is_not_confused_with_a_longer_name(self):
        self.assertEqual(redactor().redact(HOME + 'x/y'), HOME + 'x/y')

    def test_the_spec069_driver_uses_the_shared_patterns(self):
        self.assertIs(lightning_hosts.SECRET_PATTERNS, r.SECRET_PATTERNS)
        secrets = lightning_hosts.Secrets()
        self.assertEqual(secrets.redact('Bearer ' + 'x' * 20), '[REDACTED]')


if __name__ == '__main__':
    unittest.main()
