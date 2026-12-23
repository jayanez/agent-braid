# SPDX-License-Identifier: AGPL-3.0-only
"""scripts/spec080_probe_usage.py prints counters and hashes only (synthetic streams; the lab directory is not read)."""
import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from scripts import spec080_probe_usage as tool

USAGE = {"input_tokens": 1000, "cached_input_tokens": 400, "cache_write_input_tokens": 600, "output_tokens": 10}


class ProbeUsageTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.lab = Path(temporary.name) / "lab"
        self.add("codex", "a.jsonl", {"type": "item.completed", "text": "PRIVATE"}, {"type": "turn.completed", "usage": USAGE})
        self.meta({"model": "gpt-6.2-sol", "version": "codex-cli 0.170.0"})

    def add(self, host, name, *rows):
        path = self.lab / "probe-x/transcripts" / f"heldout-{host}-probe" / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("".join(json.dumps(r) + "\n" for r in rows))
        return path

    def meta(self, host_run):
        path = self.lab / "probe-x/probe/heldout-codex-probe.json"
        path.parent.mkdir(exist_ok=True)
        path.write_text(json.dumps({"hostRun": host_run, "records": ["PRIVATE"]}))

    def test_counters_model_version_and_full_hash(self):
        path = self.add("codex", "a.jsonl", {"type": "turn.completed", "usage": USAGE})
        [row] = tool.extract(self.lab)["codexFiles"]
        self.assertEqual([USAGE], row["turnCompletedUsage"])
        self.assertEqual(("gpt-6.2-sol", "0.170.0", "first"), (row["model"], row["codexVersion"], row["attempt"]))
        self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(), row["sha256"])

    def test_no_text_and_no_path_is_printed(self):
        self.add("codex", "b.jsonl", {"type": "turn.completed", "usage": {**USAGE, "note": "PRIVATE"}},
                 {"type": "turn.completed", "usage": {"input_tokens": "PRIVATE"}},
                 {"type": "turn.completed", "usage": {**USAGE, "PRIVATE": 1}}, {"type": "turn.completed"})
        self.meta({"model": "PRIVATE", "version": "PRIVATE"})
        result = tool.extract(self.lab)
        self.assertNotIn("PRIVATE", json.dumps(result))
        self.assertNotIn("probe-x", json.dumps(result))
        self.assertIn(["unexpected-shape"] * 3 + ["missing"], [r["turnCompletedUsage"] for r in result["codexFiles"]])

    def test_streams_without_usage_retries_and_misplaced_streams_are_listed(self):
        self.add("codex", "b-retry.jsonl", {"type": "turn.failed"})
        self.add("claude", "c.jsonl", {"type": "turn.completed", "usage": USAGE})
        self.add("claude", "d.jsonl", {"type": "assistant"})
        result = tool.extract(self.lab)
        self.assertEqual((3, 1), (len(result["codexFiles"]), result["otherHostStreams"]))
        self.assertEqual([[]], [r["turnCompletedUsage"] for r in result["codexFiles"] if r["attempt"] == "retry"])

    def test_a_symbolic_link_stops(self):
        (self.lab / "probe-x/transcripts/heldout-codex-probe/l.jsonl").symlink_to(self.lab / "elsewhere")
        with self.assertRaises(SystemExit):
            tool.extract(self.lab)

    def test_price_uses_the_driver_formula(self):
        [row] = tool.price(tool.extract(self.lab), 2.5)
        self.assertEqual(0.00164, row["usd"])  # 600 x 2.50 + 400 x 0.10 + 10 x 10.00


if __name__ == "__main__":
    unittest.main()
