# SPDX-License-Identifier: AGPL-3.0-only
"""T008-14 operator helper: the desktop usage JSON becomes an answer the cohort's DropReader accepts."""
import argparse
from datetime import datetime, timedelta, timezone
import io
import json
import os
from pathlib import Path
import shutil
import stat
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import har_t008_reading_answer as helper  # noqa: E402
import har_t014_cohort as t14  # noqa: E402

NOW = datetime(2026, 12, 16, 16, 0, 0, tzinfo=timezone.utc)


def usage(**over) -> dict:
    plan = {"status": "ok", "plan": "Max", "windows": [
        {"label": "5-hour limit", "percentUsed": 89, "resetsAt": "2026-12-16T16:09:59.519Z"},
        {"label": "Weekly · all models", "percentUsed": 48, "resetsAt": "2026-12-21T19:59:59.519Z"},
        {"label": "Weekly · Fable", "percentUsed": 3, "resetsAt": "2026-12-21T19:59:59.519Z"}],
        "extraUsage": {"enabled": False, "currency": "USD"}} | over
    return {"plan": plan}


class _Case(unittest.TestCase):
    def setUp(self):
        self.base = Path(tempfile.mkdtemp(prefix="braid-t008-answer-"))
        self.addCleanup(shutil.rmtree, self.base, True)
        self.drop = self.base / "drop"

    def args(self, usage_value, seq=1, drop=None):
        path = self.base / "usage.json"
        path.write_text(json.dumps(usage_value))
        return argparse.Namespace(seq=seq, usage_json=str(path), drop=str(drop or self.drop))

    def run_answer(self, usage_value, **kw):
        err = io.StringIO()
        old, sys.stderr, sys.stdout = sys.stderr, err, io.StringIO()
        try:
            code = helper.cmd_answer(self.args(usage_value, **kw), now=NOW)
        finally:
            sys.stderr, sys.stdout = old, sys.__stdout__
        return code, err.getvalue()


class RoundingTests(unittest.TestCase):
    def test_nearest_minute(self):
        self.assertEqual(helper.round_minute("2026-12-16T16:09:59.519Z"), "2026-12-16T16:10:00Z")
        self.assertEqual(helper.round_minute("2026-12-16T18:10:00.000Z"), "2026-12-16T18:10:00Z")
        self.assertEqual(helper.round_minute("2026-12-16T18:09:59.000Z"), "2026-12-16T18:10:00Z")
        self.assertEqual(helper.round_minute("2026-12-16T18:10:29.999Z"), "2026-12-16T18:10:00Z")
        self.assertEqual(helper.round_minute("2026-12-16T23:59:59.519Z"), "2026-12-17T00:00:00Z")

    def test_zones_are_normalised_and_garbage_refused(self):
        self.assertEqual(helper.round_minute("2026-12-16T19:09:59+03:00"), "2026-12-16T16:10:00Z")
        for bad in ("nope", "2026-12-16T16:09:59", None):
            with self.assertRaises(helper.AnswerRefused):
                helper.round_minute(bad)


class AnswerTests(_Case):
    def test_the_answer_has_exactly_the_cohort_keys_and_rounded_values(self):
        code, _ = self.run_answer(usage(), seq=2)
        self.assertEqual(code, 0)
        value = json.loads((self.drop / "answer.json").read_text())
        self.assertEqual(set(value), t14._ANSWER_KEYS)
        self.assertEqual(value, {
            "seq": 2, "source": t14.AGENT_SOURCE, "observedAt": "2026-12-16T16:00:00Z", "plan": "max",
            "fiveHourPercent": 89, "fiveHourResetsAt": "2026-12-16T16:10:00Z", "weeklyPercent": 48,
            "weeklyResetsAt": "2026-12-21T20:00:00Z", "extraUsageEnabled": False})

    def test_modes(self):
        self.run_answer(usage())
        self.assertEqual(stat.S_IMODE(os.stat(self.drop).st_mode), 0o755)
        self.assertEqual(stat.S_IMODE(os.stat(self.drop / "answer.json").st_mode), 0o644)
        self.assertEqual([p.name for p in self.drop.iterdir()], ["answer.json"])

    def test_a_restrictive_umask_does_not_narrow_the_modes(self):
        old = os.umask(0o077)
        try:
            self.run_answer(usage())
        finally:
            os.umask(old)
        self.assertEqual(stat.S_IMODE(os.stat(self.drop).st_mode), 0o755)
        self.assertEqual(stat.S_IMODE(os.stat(self.drop / "answer.json").st_mode), 0o644)

    def test_the_real_drop_reader_accepts_it(self):
        self.run_answer(usage(), seq=1)
        requests, said = self.base / "requests", []
        requests.mkdir()
        clock = lambda: NOW + timedelta(minutes=1)  # noqa: E731
        reader = t14.DropReader(self.drop, requests, os.getuid(), "subscription", said.append, clock,
                                lambda _s: None)
        reading = reader("BASELINE (before the cohort)")
        self.assertIsNotNone(reading, said)
        self.assertEqual(reader.provenance[0]["source"], t14.AGENT_SOURCE)

    def test_an_existing_closed_drop_is_reused_and_overwritten(self):
        self.drop.mkdir(mode=0o755)
        self.run_answer(usage(), seq=1)
        self.run_answer(usage(), seq=2)
        self.assertEqual(json.loads((self.drop / "answer.json").read_text())["seq"], 2)

    def test_extra_usage_enabled_is_carried(self):
        self.run_answer(usage(extraUsage={"enabled": True, "currency": "USD"}))
        self.assertIs(json.loads((self.drop / "answer.json").read_text())["extraUsageEnabled"], True)


class RefusalTests(_Case):
    def refuses(self, usage_value, **kw):
        code, err = self.run_answer(usage_value, **kw)
        self.assertEqual(code, 1, err)
        self.assertFalse((self.drop / "answer.json").exists())
        return err

    def test_a_missing_window(self):
        for label in ("5-hour limit", "Weekly · all models"):
            value = usage()
            value["plan"]["windows"] = [w for w in value["plan"]["windows"] if w["label"] != label]
            self.assertIn("missing", self.refuses(value))

    def test_status_not_ok(self):
        self.refuses(usage(status="error"))

    def test_not_a_usage_object(self):
        self.refuses([1, 2])

    def test_a_group_writable_drop(self):
        self.drop.mkdir()
        os.chmod(self.drop, 0o775)
        self.assertIn("writable", self.refuses(usage()))

    def test_a_symlink_drop(self):
        real = self.base / "real"
        real.mkdir(mode=0o755)
        self.drop.symlink_to(real)
        self.assertIn("symlink", self.refuses(usage()))
        self.assertEqual(list(real.iterdir()), [])


class WatchTests(unittest.TestCase):
    def test_one_line_per_new_mtime_counted_from_one_without_reading_the_file(self):
        base = Path(tempfile.mkdtemp(prefix="braid-t008-watch-"))
        self.addCleanup(shutil.rmtree, base, True)
        request = base / "request.json"
        request.write_text("{}")
        request.chmod(0o000)  # unreadable, like the lab's 0600 file
        self.addCleanup(request.chmod, 0o600)
        out, ticks = io.StringIO(), iter(range(4))

        def sleep(_seconds):
            step = next(ticks)
            if step == 1:  # a rewrite; nothing changes on step 2
                os.utime(request, ns=(2_000_000_000_000_000_000, 2_000_000_000_000_000_000))
            if step == 3:
                raise KeyboardInterrupt

        code = helper.cmd_watch(argparse.Namespace(requests=str(base)), sleep=sleep, out=out)
        self.assertEqual(code, 0)
        lines = out.getvalue().splitlines()
        self.assertEqual(len(lines), 2)
        self.assertTrue(lines[0].startswith("request 1 ") and lines[1] == "request 2 2033-05-18T03:33:20Z")


if __name__ == "__main__":
    unittest.main()
