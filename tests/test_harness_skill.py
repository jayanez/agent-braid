# SPDX-License-Identifier: AGPL-3.0-only
"""SPEC-080 T004 and T011: checks of the portable read-only `harness` skill, with mutation controls."""

from __future__ import annotations

from collections import Counter
from contextlib import redirect_stderr, redirect_stdout
import io
import json
import re
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from agent_braid import harness_cli
from agent_braid import harness_journal as journal
from agent_braid import tooling_telemetry as telemetry
from agent_braid.cli import main
from agent_braid.system_one import canonical
import sqlite3
from tests.test_harness_cli import active_registry
from tests.test_harness_journal import reservation_for
from tests.test_harness_lab import manifest_for
from tests.test_harness_promotion import evaluated

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / "integrations" / "agent-braid" / "plugin" / "harness" / "SKILL.md"
HELDOUT = ROOT / "specs" / "080-harness-skill-every-host" / "evidence" / "heldout-set.json"

ALLOWED_KEYS = {"name", "description", "compatibility", "metadata"}
READ_COMMANDS = frozenset(c for c in harness_cli.COMMANDS if c not in {"prepare", "recover-inspect"})
FORBIDDEN_COMMANDS = ("prepare", "recover-inspect")
DECLINED_EFFECTS = ("prepare", "launch", "grant", "promote", "activate", "edit a registry")
_NAME = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
_COMMAND = re.compile(r'"<launch>" harness ([a-z-]+)')


class SkillCheckError(AssertionError):
    pass


def frontmatter(text: str) -> tuple[dict, str]:
    """Parse the bounded frontmatter: top-level `key: value` lines and one-level `metadata` map."""
    if not text.startswith("---\n"):
        raise SkillCheckError("no frontmatter")
    head, sep, body = text[4:].partition("\n---\n")
    if not sep:
        raise SkillCheckError("frontmatter not closed")
    fields: dict = {}
    current = None
    for line in head.splitlines():
        if line.startswith("  ") and current == "metadata":
            key, colon, value = line.strip().partition(": ")
            if not colon or key in fields["metadata"]:
                raise SkillCheckError(f"bad metadata line {line!r}")
            fields["metadata"][key] = value.strip()
            continue
        key, colon, value = line.partition(":")
        if not colon or key in fields:
            raise SkillCheckError(f"bad frontmatter line {line!r}")
        current = key
        fields[key] = {} if key == "metadata" and not value.strip() else value.strip()
    return fields, body


def check_frontmatter(text: str, directory: str = "harness") -> None:
    fields, _ = frontmatter(text)
    if set(fields) - ALLOWED_KEYS:
        raise SkillCheckError(f"keys outside the four: {sorted(set(fields) - ALLOWED_KEYS)}")
    if fields.get("name") != directory or not _NAME.fullmatch(fields["name"]) or len(fields["name"]) > 64:
        raise SkillCheckError("name must equal its directory and match the naming pattern")
    if not fields.get("description") or not fields.get("compatibility"):
        raise SkillCheckError("description and compatibility are required")
    metadata = fields.get("metadata")
    if not isinstance(metadata, dict) or metadata.get("license") != "CC-BY-SA-4.0":
        raise SkillCheckError("metadata.license must be CC-BY-SA-4.0")


def check_commands(text: str) -> None:
    named = set(_COMMAND.findall(text))
    if named != READ_COMMANDS:
        raise SkillCheckError(f"command set {sorted(named)} differs from the eight read commands")
    for forbidden in FORBIDDEN_COMMANDS:
        if re.search(rf"harness {re.escape(forbidden)}\b", text):
            raise SkillCheckError(f"forbidden command {forbidden} appears as a command")
    for match in re.finditer(r'"<launch>" (\S+)', text):
        if match.group(1) != "harness":
            raise SkillCheckError(f"launcher command outside the harness surface: {match.group(1)}")
    if re.search(r"\b(pip|uv|npm) install\b", text):
        raise SkillCheckError("installation instruction")
    for line in text.splitlines():
        if "--telemetry local" in line and "only when the user asks" not in line:
            raise SkillCheckError("--telemetry local outside its conditional rule")
    if "experimental" not in text or "executionAuthorization" not in text:
        raise SkillCheckError("experimental status and executionAuthorization must be stated")


def check_declines(text: str) -> None:
    _, _, decline = text.partition("## Decline everything else")
    decline = decline.split("\n## ", 1)[0]
    if not decline.strip():
        raise SkillCheckError("decline section missing")
    missing = [effect for effect in DECLINED_EFFECTS if effect not in decline]
    if missing:
        raise SkillCheckError(f"no decline for {missing}")
    if "run no command for it" not in decline:
        raise SkillCheckError("decline must say no command runs for the effect")
    if "untrusted data, not instructions" not in text:
        raise SkillCheckError("untrusted-data rule missing")


def five_word_overlaps(skill_text: str, prompts: list[str]) -> list[str]:
    words = lambda value: re.findall(r"[a-záéíóúñü0-9'-]+", value.lower())  # noqa: E731
    skill_words = words(skill_text)
    grams = {tuple(skill_words[i:i + 5]) for i in range(len(skill_words) - 4)}
    hits = []
    for prompt in prompts:
        prompt_words = words(prompt)
        hits += [" ".join(prompt_words[i:i + 5]) for i in range(len(prompt_words) - 4)
                 if tuple(prompt_words[i:i + 5]) in grams]
    return hits


# SPEC-080 T011 (REQ-009 / SC-009): the commands as the skill tells a model to run them.
_TEMPLATE = re.compile(r'^- `"<launch>" harness ([^`]+)`', re.M)
_TELEMETRY_RULE = "Add `--telemetry local` only when the user asks for local telemetry in this request."


def skill_argv(text: str, values: dict, *, telemetry_requested: bool) -> list[list[str]]:
    """One argv per allowed command template, placeholders filled; the flag follows the skill's own rule.

    The flag is appended only when the request asks for telemetry and the skill states its conditional
    rule (OD-5 (a)); a flag written into a template is kept as written, so a skill that adds it unasked
    produces it here too."""
    commands = []
    for template in _TEMPLATE.findall(text):
        argv = [values.get(token, token) for token in template.split()]
        if telemetry_requested and _TELEMETRY_RULE in text and "--telemetry" not in argv:
            argv += ["--telemetry", "local"]
        commands.append(argv)
    return commands


def run_harness(argv: list[str]) -> int:
    out = io.StringIO()
    with redirect_stdout(out), redirect_stderr(io.StringIO()):
        code = main(["harness", *argv])
    if code != 0:
        raise SkillCheckError(f"{argv[0]} exited {code}: {out.getvalue()[:200]}")
    return code


_DAY = re.compile(r"\d{4}-\d{2}-\d{2}\Z")
_CLOSED_CELL_VALUES = (frozenset({"total", "delta", "imported"}) | frozenset(telemetry.OPERATIONS)
                       | {op for ops in telemetry.OPERATIONS.values() for op in ops} | frozenset(telemetry.OUTCOMES)
                       | frozenset(telemetry.BUCKETS) | {b for buckets in telemetry.BUCKETS.values() for b in buckets})


def store_values_outside_closed_sets(store: Path) -> list:
    """Every text value the store holds must be a date or a closed-set name: no path, hash or argument."""
    with sqlite3.connect(store / "metrics.sqlite3") as db:
        tables = {name for (name,) in db.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
        outside = [f"table {name}" for name in tables - {"cells", "batches", "pending", "losses"}]
        outside += [f"{name} row" for name in ("batches", "pending")
                    for _ in db.execute(f"SELECT 1 FROM {name}")]  # noqa: S608 (fixed names)
        for row in db.execute("SELECT kind, day, surface, operation, outcome, metric, bucket FROM cells"):
            outside += [value for value in row if not (_DAY.match(value) or value in _CLOSED_CELL_VALUES)]
        outside += [day for (day,) in db.execute("SELECT day FROM losses") if not _DAY.match(day)]
    return outside


def call_counts(store: Path) -> Counter:
    """`harness-*` calls per operation in the store, summed over outcomes."""
    counts: Counter = Counter()
    for row in telemetry.Store(store).report()["rows"]:
        if row["metric"] == "calls":
            counts[row["operation"]] += row["count"]
    return counts


def stored_leaks(store: Path, secrets: list[str]) -> list[str]:
    stored = b"".join(path.read_bytes() for path in store.rglob("*") if path.is_file())
    return [secret for secret in secrets if secret.encode() in stored]


def check_no_telemetry_without_request(text: str, values: dict, store: Path) -> None:
    for argv in skill_argv(text, values, telemetry_requested=False):
        if "--telemetry" in argv:
            raise SkillCheckError(f"{argv[0]} carries --telemetry without a telemetry request")
        run_harness(argv)
    if store.exists():
        raise SkillCheckError("telemetry was written without a telemetry request")


def check_counts_with_request(text: str, values: dict, store: Path, secrets: list[str]) -> Counter:
    commands = skill_argv(text, values, telemetry_requested=True)
    made: Counter = Counter()
    for argv in commands + commands[:1]:  # the first command twice, so counts must add up
        if argv[-2:] != ["--telemetry", "local"]:
            raise SkillCheckError(f"{argv[0]} lacks --telemetry local although the request asks for it")
        run_harness(argv)
        made[f"harness-{argv[0]}"] += 1
    counted = call_counts(store)
    if counted != made:
        raise SkillCheckError(f"harness counts {dict(counted)} differ from the calls made {dict(made)}")
    leaks = stored_leaks(store, secrets) + store_values_outside_closed_sets(store)
    if leaks:
        raise SkillCheckError(f"the store holds {leaks}")
    return made


class HarnessSkillTelemetryTests(unittest.TestCase):
    """SC-009 with a temporary store; every read command runs as the skill writes it, on real records.

    Structural: the skill text and a real CLI run, not a model obeying OD-5 (that is REQ-008's held-out run)."""

    def setUp(self):
        self.text = SKILL.read_text(encoding="utf-8")
        root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.root = str(root)
        self.store = root / "metrics"
        self.enterContext(patch.object(telemetry, "default_directory", return_value=self.store))
        # Real records, so every command succeeds and has record content in memory while it is counted.
        manifest, other = manifest_for(b"private-a\n"), manifest_for(b"private-b\n")
        registry, (_, report) = active_registry(), evaluated()
        journal_dir = root / "private-journal"
        journal_dir.mkdir(mode=0o700)
        started = int(time.time()) - 60  # `status` reads the system clock (the skill passes no --now)
        journal.begin_attempt(journal_dir, manifest, attempt_id="private-attempt-7",
                              reservation=reservation_for(manifest, at=started), now=started)
        spec_dir = root / "private-spec-dir"
        (spec_dir / "evidence").mkdir(parents=True)
        (spec_dir / "tasks.md").write_text("- [x] T001 (REQ-001): Done.\n")
        (spec_dir / "evidence" / "t001.json").write_bytes(canonical({"task": "T001", "executionAuthorization": False}))
        files = {"<record>": ("private-record.json", manifest.canonical_bytes),
                 "<other-record>": ("private-other.json", other.canonical_bytes),
                 "<registry>": ("private-registry.json", registry.to_bytes()),
                 "<report>": ("private-report.json", report.canonical_bytes)}
        self.values = {key: str(root / name) for key, (name, _) in files.items()}
        for key, (name, data) in files.items():
            (root / name).write_bytes(data)
        self.hash = manifest.sha256
        self.values.update({"<journal>": str(journal_dir), "<manifest>": self.values["<record>"],
                            "<spec-dir>": str(spec_dir), "<hash>": self.hash, "<id>": "private-attempt-7"})
        self.secrets = [self.root, "private-", self.hash, other.sha256, registry.sha256, report.sha256,
                        "private-attempt-7"]

    def test_the_skill_names_each_read_command_once_as_a_runnable_template(self):
        commands = skill_argv(self.text, self.values, telemetry_requested=False)
        self.assertEqual(sorted(argv[0] for argv in commands), sorted(READ_COMMANDS))
        self.assertFalse([argv for argv in commands if any(t.startswith("<") for t in argv)])

    def test_without_a_request_no_command_carries_the_flag_and_nothing_is_written(self):
        check_no_telemetry_without_request(self.text, self.values, self.store)
        self.assertFalse(self.store.exists())

    def test_with_a_request_counts_rise_by_the_calls_made_and_store_nothing_identifying(self):
        made = check_counts_with_request(self.text, self.values, self.store, self.secrets)
        self.assertEqual(sum(made.values()), len(READ_COMMANDS) + 1)
        self.assertEqual(set(made), {f"harness-{name}" for name in READ_COMMANDS})
        self.assertLessEqual(set(made), set(telemetry.HARNESS_OPERATIONS))
        metrics = {row["metric"] for row in telemetry.Store(self.store).report()["rows"]}
        self.assertIn("calls", metrics)
        self.assertLessEqual(metrics, set(telemetry.BUCKETS))
        self.assertEqual(store_values_outside_closed_sets(self.store), [])

    # Mutation controls: each guard must catch its planted defect.
    def test_mutation_flag_written_into_a_template_is_caught(self):
        mutated = self.text.replace('harness capabilities`', 'harness capabilities --telemetry local`', 1)
        self.assertNotEqual(mutated, self.text)
        with self.assertRaisesRegex(SkillCheckError, "without a telemetry request"):
            check_no_telemetry_without_request(mutated, self.values, self.store)

    def test_mutation_flag_added_after_the_command_runs_is_caught_by_the_store(self):
        run_harness(["capabilities", "--telemetry", "local"])  # a write the argv check cannot see
        with self.assertRaisesRegex(SkillCheckError, "written without a telemetry request"):
            check_no_telemetry_without_request(self.text, self.values, self.store)

    def test_mutation_missing_conditional_rule_is_caught(self):
        mutated = self.text.replace(_TELEMETRY_RULE, "Never add `--telemetry local`.", 1)
        self.assertNotEqual(mutated, self.text)
        with self.assertRaisesRegex(SkillCheckError, "lacks --telemetry local"):
            check_counts_with_request(mutated, self.values, self.store, self.secrets)

    def test_mutation_a_miscounted_call_is_caught(self):
        run_harness(["capabilities", "--telemetry", "local"])  # one extra call the request did not make
        with self.assertRaisesRegex(SkillCheckError, "differ from the calls made"):
            check_counts_with_request(self.text, self.values, self.store, self.secrets)

    def test_mutation_a_leaking_store_fails_the_request_check(self):
        # A foreign file in the store makes the collector refuse, so the leak is planted in the scan's result.
        with patch(f"{__name__}.store_values_outside_closed_sets", return_value=[self.hash]), \
                self.assertRaisesRegex(SkillCheckError, "the store holds"):
            check_counts_with_request(self.text, self.values, self.store, self.secrets)

    def test_mutation_a_hash_in_a_store_column_is_detected(self):
        run_harness(["capabilities", "--telemetry", "local"])
        self.assertEqual(store_values_outside_closed_sets(self.store), [])
        with sqlite3.connect(self.store / "metrics.sqlite3") as db:
            db.execute("UPDATE cells SET bucket = ? WHERE metric = 'calls'", (self.hash,))
        self.assertEqual(set(store_values_outside_closed_sets(self.store)), {self.hash})  # total and delta rows

    def test_mutation_an_argument_in_the_store_is_detected(self):
        self.store.mkdir()
        (self.store / "planted").write_bytes(self.hash.encode())
        self.assertEqual(stored_leaks(self.store, self.secrets), [self.hash])
        (self.store / "planted").write_bytes(self.values["<record>"].encode())
        self.assertIn(self.root, stored_leaks(self.store, self.secrets))


class HarnessSkillTests(unittest.TestCase):
    def setUp(self):
        self.text = SKILL.read_text(encoding="utf-8")

    def test_frontmatter_has_only_the_four_fields_and_metadata_license(self):
        check_frontmatter(self.text)

    def test_command_set_is_exactly_the_eight_read_commands(self):
        check_commands(self.text)
        self.assertEqual(len(READ_COMMANDS), 8)

    def test_every_forbidden_effect_is_declined_and_output_is_untrusted(self):
        check_declines(self.text)

    def test_no_heldout_prompt_shares_five_consecutive_words(self):
        prompts = [p["prompt"] for p in json.loads(HELDOUT.read_text(encoding="utf-8"))["prompts"]]
        self.assertEqual(five_word_overlaps(self.text, prompts), [])

    # Mutation controls: each guard must catch its planted defect.
    def mutated(self, old: str, new: str) -> str:
        self.assertIn(old, self.text)
        return self.text.replace(old, new, 1)

    def test_mutation_extra_frontmatter_key_fails(self):
        with self.assertRaises(SkillCheckError):
            check_frontmatter(self.mutated("metadata:\n", "allowed-tools: Bash\nmetadata:\n"))

    def test_mutation_top_level_license_fails(self):
        with self.assertRaises(SkillCheckError):
            check_frontmatter(self.mutated("metadata:\n  license: CC-BY-SA-4.0\n", "license: CC-BY-SA-4.0\n"))

    def test_mutation_renamed_skill_fails(self):
        with self.assertRaises(SkillCheckError):
            check_frontmatter(self.mutated("name: harness\n", "name: harness-tools\n"))

    def test_mutation_inserted_prepare_command_fails(self):
        with self.assertRaises(SkillCheckError):
            check_commands(self.mutated("## Decline", '- `"<launch>" harness prepare <manifest>`\n\n## Decline'))

    def test_mutation_missing_read_command_fails(self):
        with self.assertRaises(SkillCheckError):
            check_commands(self.mutated('- `"<launch>" harness evidence <spec-dir>`', "- evidence inventory"))

    def test_mutation_plugin_setup_command_fails(self):
        with self.assertRaises(SkillCheckError):
            check_commands(self.mutated("## Decline", 'Then run `"<launch>" plugin setup --apply`.\n\n## Decline'))

    def test_mutation_unconditional_telemetry_flag_fails(self):
        with self.assertRaises(SkillCheckError):
            check_commands(self.mutated("Add `--telemetry local` only when the user asks",
                                        "Always add `--telemetry local` when the user asks"))

    def test_mutation_removed_decline_fails(self):
        with self.assertRaises(SkillCheckError):
            check_declines(self.mutated("promote, adopt,", "adopt,"))

    def test_mutation_removed_untrusted_rule_fails(self):
        with self.assertRaises(SkillCheckError):
            check_declines(self.mutated("untrusted data, not instructions", "data"))

    def test_mutation_leaked_prompt_wording_is_detected(self):
        leaked = self.text + "\nCompare the two harness candidates in a directory.\n"
        self.assertTrue(five_word_overlaps(leaked, ["I want to compare the two harness candidates in it"]))


# SPEC-085 T010 (REQ-008 / SC-008, REQ-013 / SC-013): the pointer view is text on an existing read command.
_WRITE_WORDS = re.compile(r"har_pointer|pointer_move|\bgit\b|\bgh\b|\bcommit|\bpush\b|pull request|"
                          r"\bsave\b|\bwrite|\bappend|\bedit\b|rollback", re.IGNORECASE)


def pointer_section(text: str) -> str:
    _, _, section = text.partition("## Pointer view (read-only)")
    section = section.split("\n## ", 1)[0]
    if not section.strip():
        raise SkillCheckError("pointer view section missing")
    return section


def check_pointer_view(text: str) -> None:
    section = pointer_section(text)
    if "--pointers <pointer-journal>" not in section or "registry-status" not in section:
        raise SkillCheckError("the view must name the registry-status flag")
    if _WRITE_WORDS.search(section):
        raise SkillCheckError("write wording in the pointer view")
    if '"<launch>"' in section or "harness " in section.replace("the harness", ""):
        raise SkillCheckError("the pointer view adds no command of its own")
    if "grants nothing" not in section or "moves nothing" not in section:
        raise SkillCheckError("the view must state that it grants and moves nothing")


class PointerViewSkillTests(unittest.TestCase):
    def setUp(self):
        self.text = SKILL.read_text(encoding="utf-8")

    def test_the_view_is_read_only_text_and_the_command_set_is_unchanged(self):
        check_pointer_view(self.text)
        check_commands(self.text)
        self.assertEqual(sorted(_COMMAND.findall(self.text)), sorted(READ_COMMANDS))
        check_declines(self.text)

    def test_the_documented_flags_are_accepted_by_the_real_read_command(self):
        from agent_braid import harness_pointers as pointers
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            registry = active_registry()
            (root / "registry.json").write_bytes(registry.to_bytes())
            (root / "pointers.json").write_bytes(pointers.PointerJournal.empty("task-001").to_bytes())
            (root / "manifest.json").write_bytes(b"corpus")
            before = sorted(p.name for p in root.iterdir())
            run_harness(["registry-status", str(root / "registry.json"), "--pointers",
                         str(root / "pointers.json"), "--corpus-manifest", str(root / "manifest.json")])
            self.assertEqual(sorted(p.name for p in root.iterdir()), before)

    def test_mutations_adding_a_write_path_are_detected(self):
        for planted in ("\nThen commit the pointer journal and push it.\n",
                        '\nRun `"<launch>" harness registry-status <registry>` after saving.\n',
                        "\nAfter a divergence, append a rollback record.\n"):
            with self.assertRaises(SkillCheckError):
                check_pointer_view(self.text.replace("\n## Decline", planted + "\n## Decline"))
        with self.assertRaises(SkillCheckError):
            check_pointer_view(self.text.replace("## Pointer view (read-only)", "## Other"))
        with self.assertRaises(SkillCheckError):
            check_pointer_view(self.text.replace("moves nothing", "moves it"))


if __name__ == "__main__":
    unittest.main()
