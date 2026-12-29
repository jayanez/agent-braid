# SPDX-License-Identifier: AGPL-3.0-only
"""The pilot kit names only commands that exist, and its example answers are what the product prints.

Documentation check only: it starts no host, installs nothing and is no evidence that a pilot took place. When the product
changes one of these answers, correct the kit in the same change.
"""
import contextlib
import functools
import io
import json
import os
import re
import shlex
import subprocess
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

from agent_braid import cli, plugin_cli, plugin_mcp, telemetry_audit
from agent_braid.analysis import render_text
from agent_braid.tooling_mcp import ToolingConfig, ToolingService
from scripts.build_native_plugin import VERSION

ROOT = Path(__file__).resolve().parents[1]
PILOT = ROOT / "docs" / "pilot"
KIT = sorted(PILOT.glob("*.md"))
NOTE = ROOT / "docs/tooling/DATA_AND_LICENSE_NOTE.md"
PRIVACY = ROOT / "docs/tooling/PLUGIN_PRIVACY.md"
RELEASE_NOTES = ROOT / "docs/tooling/RELEASE_NOTES_ALPHA10.md"
PLUGINS = ROOT / "docs/tooling/NATIVE_PLUGINS.md"
LICENSES = ROOT / "integrations/agent-braid/plugin/runtime-licenses"
INSTALLER = (ROOT / "install.sh").read_text(encoding="utf-8")
PENDING = "pending the published build"
PENDING_RUN = "pending a run on the published build"
TAG = r"agent-braid--v\d+\.\d+\.\d+-[a-z]+\.\d+"
COMMIT = r"[0-9a-f]{40}"
LINK = re.compile(r"\[[^\]]*\]\(([^)\s]+)\)")
BLOCK = re.compile(r"^```(sh|json)\n(.*?)^```$", re.S | re.M)
EXAMPLE = re.compile(r"<!-- (example|pairs): (\w+) -->\n```text\n(.*?)\n```\n", re.S)
INLINE = re.compile(r"`([^`\n]+)`")
COMPANION = re.compile(r"agent-braid-notify|\bplugin notices\b|\bnotices --|\bhook-check\b")
# An option that a sentence names without its command: the command that it belongs to.
OPTION_OF = {"--telemetry": ["plugin", "setup"], "--include": ["plugin", "delete-data"], "--dry-run": ["plugin", "delete-data"]}


def read(path):
    return path.read_text(encoding="utf-8")


def flat(text):
    return " ".join(text.replace("*", "").split())


def blocks(language):
    """(file name, text before the block, body) of every block of one language in the kit."""
    for path in KIT:
        text = read(path)
        for found in BLOCK.finditer(text):
            if found.group(1) == language:
                yield path.name, text[:found.start()], found.group(2)


def commands():
    """Every command line of the kit, as (file name, words, whole line)."""
    for name, _, body in blocks("sh"):
        for line in body.splitlines():
            for part in line.split(" && "):
                if words := shlex.split(part):
                    yield name, words, line


def product_commands():
    """Every Agent Braid command of the kit, in a block or in a sentence, as (file name, arguments)."""
    for name, words, _ in commands():
        if words[0] == "$AB":
            yield name, words[1:]
    for path in KIT:
        for code in INLINE.findall(BLOCK.sub("", read(path))):
            words = shlex.split(code) if code.startswith(('"$AB" ', "plugin ", "telemetry ", "--")) else []
            if words and words[0] in OPTION_OF:
                yield path.name, OPTION_OF[words[0]] + words
            elif words and words[0] in ("$AB", "plugin", "telemetry"):
                yield path.name, words[words[0] == "$AB":]


def refusal(argv):
    """Why the real command line does not accept these arguments, or None. Nothing is run."""
    errors = io.StringIO()
    with mock.patch("agent_braid.plugin_cli.run", return_value=0) as plugin, \
            mock.patch("agent_braid.tooling_telemetry_cli.run", return_value=0) as telemetry, \
            contextlib.redirect_stderr(errors):
        try:
            cli.main(argv)
        except SystemExit:
            return errors.getvalue()
    return None if plugin.call_count + telemetry.call_count == 1 else "it ran something else"


@functools.cache
def usage():
    return subprocess.run(["sh", str(ROOT / "install.sh"), "--help"], capture_output=True, text=True, timeout=60).stdout


def anchors(path):
    headings = re.findall(r"^#+ (.+)$", read(path), re.M)
    return {re.sub(r"[^\w\- ]", "", heading.lower()).replace(" ", "-") for heading in headings}


class PilotCommands(unittest.TestCase):
    def test_agent_braid_commands_parse(self):
        seen = set()
        for name, argv in product_commands():
            with self.subTest(file=name, command=" ".join(argv)):
                self.assertIsNone(refusal(argv))
            seen.add(tuple(argv[:2]))
        self.assertLessEqual({("plugin", "register"), ("plugin", "delete-data"), ("plugin", "doctor"), ("plugin", "workspaces"),
                              ("plugin", "setup"), ("telemetry", "report"), ("telemetry", "export")}, seen)

    def test_no_command_has_a_comment_after_it(self):
        """An interactive zsh, the default shell of macOS, takes the words after # as arguments: a pasted line then fails."""
        seen = 0
        for path in (*KIT, NOTE, RELEASE_NOTES, PLUGINS):
            for language, body in BLOCK.findall(read(path)):
                for line in body.splitlines() if language == "sh" else ():
                    seen += 1
                    with self.subTest(file=path.name, line=line):
                        # In a line of its own it is only confusing. NATIVE_PLUGINS.md, for developers, has such lines.
                        self.assertNotRegex(line, r"\S.*\s#" if path == PLUGINS else r"(^|\s)#")
        self.assertGreater(seen, 60)

    def test_the_kit_does_not_offer_the_companion(self):
        """This release does not have it. A paragraph can name it or its commands only to say so, and no block can run them."""
        for name, _, body in blocks("sh"):
            self.assertNotRegex(body, r"notices|notify|hook-check", name)
        for path in KIT:
            self.assertNotIn("--with-notices", read(path), path.name)
            for paragraph in map(flat, read(path).split("\n\n")):
                if COMPANION.search(paragraph):
                    self.assertIn("not in this release", paragraph, path.name)

    def test_the_guide_deletes_the_data_before_it_removes_the_plugin(self):
        """In a block of its own, so that somebody who pastes the whole block still has the command if the deletion is refused."""
        found = [body for name, _, body in blocks("sh") if name == "GUIDE.md"]
        delete, = (at for at, body in enumerate(found) if "delete-data" in body)
        remove = [at for at, body in enumerate(found) if re.search(r"plugin uninstall|marketplace remove|^rm ", body, re.M)]
        self.assertRegex(found[delete], r"\A\S+ plugin delete-data\n\Z")
        self.assertTrue(remove)
        self.assertLess(delete, min(remove))

    def test_installer(self):
        repository = re.search(r"^plugin_marketplace=https://github\.com/(\S+)\.git$", INSTALLER, re.M).group(1)
        text = usage()
        hosts = re.search(r"\[--host ([\w|]+)\]", text).group(1).split("|")
        address = rf"https://raw\.githubusercontent\.com/{re.escape(repository)}/(?:{COMMIT})/install\.sh"
        saved, runs = [], 0
        for name, words, line in commands():
            if words[0] == "curl":
                self.assertEqual((words[1], words[3]), ("-fsSL", "-o"), name)
                self.assertRegex(words[2], rf"^{address}$")
                saved.append(words[4])
            if words[0] == "sh":
                runs += 1
                with self.subTest(file=name, line=line):
                    self.assertIn(words[1], saved + ["~/braid.sh"])
                    self.assertIn(words[words.index("--host") + 1], hosts)
                    self.assertRegex(words[words.index("--ref") + 1], rf"^(?:{TAG})$")
                    for option in re.findall(r"(?<!\S)--[a-z][a-z-]*", line):
                        self.assertIn(f"[{option}", text)
        self.assertEqual((saved, runs), (["~/braid.sh"], 2))

    def test_scripts_exist(self):
        found = 0
        for _, words, _ in commands():
            for script in (word for word in words if word.startswith("scripts/")):
                found += 1
                source = read(ROOT / script)
                for option in (word for word in words[words.index(script):] if word.startswith("--")):
                    self.assertTrue(f"'{option}'" in source or f'"{option}"' in source, f"{script} {option}")
        self.assertEqual(found, 2)

    def test_host_commands_are_the_ones_the_product_prints(self):
        known = {part for command in plugin_cli._host_commands("claude").values() for part in command.split(" && ")}
        known.add("claude plugin disable agent-braid@agent-braid --scope user")
        found = {" ".join(words) for _, words, _ in commands() if words[0] == "claude"}
        self.assertEqual(len(found), 3)
        self.assertLessEqual(found, known)

    def test_managed_settings_name_this_marketplace(self):
        named = {re.search(r"<!-- managed: (\w+) -->\n$", before).group(1): json.loads(body) for _, before, body in blocks("json")}
        allow, install, block = (named[name] for name in ("allow", "install", "block"))
        source = allow["strictKnownMarketplaces"][0]
        self.assertEqual((source["source"], list(source)), ("git", ["source", "url", "ref"]))
        self.assertIn(f"plugin_marketplace={source['url']}\n", INSTALLER)
        self.assertRegex(source["ref"], rf"^(?:{TAG})$")
        self.assertEqual(allow, {"strictKnownMarketplaces": [source]})
        self.assertEqual(install["extraKnownMarketplaces"], {"agent-braid": {"source": source, "autoUpdate": False}})
        self.assertEqual([install["enabledPlugins"], block["enabledPlugins"]],
                         [{plugin_cli._PLUGIN: True}, {plugin_cli._PLUGIN: False}])
        # The command that the builder writes for Claude Code, at the place where Claude Code installs the plugin.
        builder = read(ROOT / "scripts/build_native_plugin.py")
        self.assertIn("args = ['plugin', 'serve', '--plugin-root']\n", builder)
        self.assertIn("'command': '${CLAUDE_PLUGIN_ROOT}/launch',", builder)
        self.assertIn("'args': args + ['${CLAUDE_PLUGIN_ROOT}']", builder)
        root = f"${{HOME}}/.claude/plugins/cache/agent-braid/agent-braid/{VERSION}"
        self.assertEqual(named["server"], {"allowedMcpServers": [
            {"serverCommand": [f"{root}/launch", "plugin", "serve", "--plugin-root", root]}]})

    def test_the_kit_names_the_published_release(self):
        """One tag, one source commit and one package commit, the ones of the release notes, and nothing that still waits for them."""
        notes = read(RELEASE_NOTES)
        tag, source, package = (re.search(rf"^- {name}[^\n]*: `([^`]+)`$", notes, re.M).group(1)
                                for name in ("Tag", "Source commit", "Package commit"))
        for path in (*KIT, NOTE):
            text = read(path)
            with self.subTest(file=path.name):
                self.assertNotRegex(text, r"<tag>|<commit>")
                self.assertNotIn(PENDING, flat(text).lower())
                self.assertNotIn(PENDING_RUN, flat(text).lower())
                self.assertLessEqual(set(re.findall(r"agent-braid--v[\w.-]*\w", text)), {tag})
                self.assertLessEqual(set(re.findall(r"(?<!/blob/)\b[0-9a-f]{40}\b", text)), {source, package})
        self.assertIn(f"must print `{package}`", read(PILOT / "ADMIN_GUIDE.md"))
        for name, _, line in commands():
            with self.subTest(file=name, line=line):
                self.assertLessEqual(set(re.findall(r"agent-braid--v[\w.-]+", line)), {tag})
                self.assertLessEqual(set(re.findall(r"\b[0-9a-f]{40}\b", line)), {source})


class PilotExamples(unittest.TestCase):
    """The scenario of the guide, on the service that answers the plugin's tool."""

    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.home = Path(temporary.name).resolve()
        self.shop = self.home / "work" / "shop"
        # No Git identity or configuration of the machine, and the usage counts in this home.
        environment = {"PATH": os.environ["PATH"], "HOME": str(self.home), "GIT_CONFIG_NOSYSTEM": "1"}
        patch = mock.patch.dict(os.environ, environment, clear=True)
        patch.start()
        self.addCleanup(patch.stop)
        self.examples = {(kind, name): text for path in KIT for kind, name, text in EXAMPLE.findall(read(path))}
        self.shop.mkdir(parents=True)
        self.git("init", "-q", "-b", "main")
        for file in ("src/cart.py", "docs/guide.md"):
            (self.shop / file).parent.mkdir()
            (self.shop / file).write_text("start\n", encoding="utf-8")
        self.git("add", ".")
        self.git("commit", "-q", "-m", "Start")
        self.start = self.git("rev-parse", "main").strip()
        for branch, file in (("add-discount", "src/cart.py"), ("add-tax", "src/cart.py"), ("write-guide", "docs/guide.md")):
            self.branch(branch, file)
        self.tax = self.home / "work" / "shop-tax"
        self.git("worktree", "add", "-q", str(self.tax), "add-tax")
        (self.tax / "docs" / "guide.md").write_text("not committed\n", encoding="utf-8")
        (self.home / "results").mkdir()
        self.service = ToolingService(ToolingConfig(self.shop, self.home / "results", worktree_roots=(self.tax,), telemetry="local"))

    def git(self, *args):
        return subprocess.run(["git", "-c", "user.name=Example", "-c", "user.email=example@example.invalid", *args],
                              cwd=self.shop, check=True, capture_output=True, text=True, timeout=60).stdout

    def branch(self, name, file):
        self.git("switch", "-q", "-c", name, "main")
        self.commit(file, name)
        self.git("switch", "-q", "main")

    def commit(self, file, text):
        (self.shop / file).write_text(text + "\n", encoding="utf-8")
        self.git("add", ".")
        self.git("commit", "-q", "-m", text)

    def ask(self, kind, request):
        return self.service.invoke("analyze-work", {"kind": kind, "request": request}, threading.Event())

    def compare(self, *names, base="main", worktree=None):
        sources = [(name, {"kind": "commit", "revision": name}) for name in names]
        if worktree:
            sources.insert(0, (worktree.name, {"kind": "worktree", "path": str(worktree)}))
        return self.ask("git", {
            "gitAnalysisRequestVersion": "0.1.0-alpha", "repository": str(self.shop), "baseRevision": base,
            "operations": [{"instanceId": name, "attemptId": name, "dependencies": [], "uncertainPaths": [], "source": source}
                           for name, source in sources]})

    def plan(self, *tasks):
        return self.ask("units", {"unitsRequestVersion": "0.1.0-alpha", "units": [
            {"id": name, "effects": [{"kind": "write", "resource": path}], "dependencies": after} for name, path, after in tasks]})

    def pairs(self, envelope):
        """The whole pair part of the text form of an answer: every pair, no line more and no line less."""
        self.assertEqual(envelope["status"], "ok", envelope["summary"])
        lines = render_text(envelope["result"]["report"]).splitlines()
        self.assertTrue(lines[1].startswith("Operations: "))
        end = next(at for at, line in enumerate(lines) if line == "Uncertainty:" or line.startswith("Execution authorization"))
        return "\n".join(lines[2:end])

    def move_main(self):
        self.commit("docs/guide.md", "main moved")

    def three_uses(self):
        return {"branches": self.compare("add-discount", "add-tax", "write-guide"),
                "worktree": self.compare("write-guide", worktree=self.tax),
                "plan": self.plan(("checkout", "src/cart.py", []), ("discounts", "src/cart.py", []),
                                  ("release-notes", "docs/notes.md", ["discounts"]))}

    def test_the_kit_has_these_examples(self):
        self.assertEqual(set(self.examples), {("pairs", "branches"), *(("example", name) for name in (
            "register", "branches", "worktree", "plan", "moved", "hidden", "counts"))})

    def test_three_first_uses(self):
        for name, envelope in self.three_uses().items():
            with self.subTest(use=name):
                self.assertEqual(self.pairs(envelope), self.examples["example", name])
        short = [line for line in self.examples["example", "branches"].splitlines() if not line.startswith(" ")]
        self.assertEqual(self.examples["pairs", "branches"].splitlines(), short)

    def test_a_base_that_moved(self):
        self.move_main()
        self.assertIn(self.examples["example", "moved"], self.pairs(self.compare("add-discount", "add-tax", "write-guide")))
        self.assertIn("the answer is `unknown`", flat(read(PILOT / "GUIDE.md")))
        # Both main and write-guide changed docs/guide.md, and with the older commit as the base this answer does not see it.
        blind = self.pairs(self.compare("add-discount", "write-guide", base=self.start))
        self.assertEqual(blind.splitlines()[0], "add-discount / write-guide: independent-candidate")
        with self.assertRaises(subprocess.CalledProcessError):
            self.git("rebase", "main", "write-guide")
        self.assertIn("docs/guide.md", self.git("diff", "--name-only", "--diff-filter=U"))
        self.git("rebase", "--abort")
        self.git("switch", "-q", "add-discount")
        self.git("merge", "-q", "--no-edit", "main")
        self.git("switch", "-q", "main")
        self.branch("late", "docs/late.md")
        self.pairs(self.compare("add-discount", "late"))

    def test_what_git_hides_in_a_worktree(self):
        self.branch("write-notes", "docs/notes.md")
        self.assertEqual(self.pairs(self.compare("write-notes", worktree=self.tax)).splitlines()[0], "shop-tax / write-notes: independent-candidate")
        exclude = Path(self.git("rev-parse", "--path-format=absolute", "--git-path", "info/exclude").strip())
        exclude.parent.mkdir(exist_ok=True)
        exclude.write_text("notes.md\n", encoding="utf-8")
        (self.tax / "docs" / "notes.md").write_text("not committed, and ignored\n", encoding="utf-8")
        self.assertEqual(self.pairs(self.compare("write-notes", worktree=self.tax)), self.examples["example", "hidden"])
        # The remedy of the page, and the answer without anything hidden.
        exclude.write_text("", encoding="utf-8")
        self.assertEqual(self.pairs(self.compare("write-notes", worktree=self.tax)).splitlines()[0], "shop-tax / write-notes: conflicting")
        # A worktree where nothing is written yet, and a branch with no commit of its own.
        empty = self.home / "work" / "shop-empty"
        self.git("worktree", "add", "-q", "--detach", str(empty), "main")
        self.git("branch", "no-commit", "main")
        service = ToolingService(ToolingConfig(self.shop, self.home / "results", worktree_roots=(self.tax, empty)))
        request = {"gitAnalysisRequestVersion": "0.1.0-alpha", "repository": str(self.shop), "baseRevision": "main", "operations": [
            {"instanceId": name, "attemptId": name, "dependencies": [], "uncertainPaths": [], "source": source} for name, source in (
                ("shop-empty", {"kind": "worktree", "path": str(empty)}), ("no-commit", {"kind": "commit", "revision": "no-commit"}),
                ("write-guide", {"kind": "commit", "revision": "write-guide"}))]}
        answer = self.pairs(service.invoke("analyze-work", {"kind": "git", "request": request}, threading.Event()))
        self.assertIn("shop-empty / write-guide: unknown\n  - A working-tree source shows no change yet", answer)
        self.assertIn("no-commit / write-guide: unknown\n  - A source is already merged into the base", answer)
        self.assertIn("nothing is written yet is `unknown`", flat(read(PILOT / "EXAMPLES.md")))

    def test_plans(self):
        """Known limits of the administrator guide."""
        self.assertIn("a / b: conflicting", self.pairs(self.plan(("a", "src", []), ("b", "src/cart.py", []))))
        self.assertEqual(self.plan(("a", "src/a.py", []), ("b", "src/b.py", []))["status"], "refused")
        self.assertIn("A plan whose tasks share no file is refused", flat(read(PILOT / "ADMIN_GUIDE.md")))

    def test_refusals_by_design_are_counted_with_the_errors(self):
        self.three_uses()
        self.move_main()
        self.compare("add-discount", "add-tax", "write-guide")
        self.compare("add-discount", "add-tax", "write-guide", base=self.start)
        self.plan(("a", "src/a.py", []), ("b", "src/b.py", []))
        self.plan(("a", "src", []), ("b", "src/b.py", []))
        self.branch("late", "src/cart.py")
        self.branch("later", "docs/later.md")
        for _ in range(2):
            self.compare("late", "later")
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            self.assertEqual(cli.main(["telemetry", "report"]), 0)
        report = {line.split(" ", 1)[1] for line in output.getvalue().splitlines() if re.match(r"\d{4}-\d\d-\d\d ", line)}
        example = [line.split(" ", 1)[1] for line in self.examples["example", "counts"].splitlines()]
        self.assertEqual([line for line in example if line not in report], [], report)
        reasons = {line for line in report if " refusal-reason " in line}
        self.assertEqual(reasons, {line for line in example if " refusal-reason " in line})
        bucket, = (line.split(" refusal-reason ")[1].split()[0] for line in reasons)
        self.assertIn(f"The usage counts put this under `{bucket}`", flat(read(PILOT / "PROTOCOL.md")))
        calls = {line.split()[2]: int(line.split()[-1]) for line in example if " calls all " in line}
        self.assertIn(f"{calls['refused']} of {sum(calls.values())} calls ({100 * calls['refused'] // sum(calls.values())} %)",
                      flat(read(PILOT / "PROTOCOL.md")))

    def test_registration_preview(self):
        errors = io.StringIO()
        with mock.patch.object(plugin_cli, "_unsupported_platform", return_value=None), \
                mock.patch("sys.stdin", io.StringIO("n\n")), contextlib.redirect_stderr(errors), \
                contextlib.redirect_stdout(io.StringIO()):
            code = cli.main(["plugin", "register", "--repository", str(self.shop),
                             "--home", str(self.home / "Library" / "Application Support" / "AgentBraid")])
        self.assertEqual(code, 1)
        self.assertEqual(errors.getvalue().replace(str(self.home), "~").strip(), self.examples["example", "register"])


class PilotText(unittest.TestCase):
    def test_numbers_come_from_the_product(self):
        guide = flat(read(PILOT / "ADMIN_GUIDE.md"))
        self.assertIn(f"pruned after {plugin_mcp.REPORT_COPY_DAYS} days, or above {plugin_mcp.REPORT_COPY_MAX_BYTES // 2 ** 20} MiB or "
                      f"{plugin_mcp.REPORT_COPY_MAX_COUNT:,} copies", guide)
        cases = json.loads(read(ROOT / "examples/analysis/false-safe-corpus.json"))["cases"]
        self.assertIn(f"on macOS and on Linux: {len(cases)} synthetic cases", guide)

    def test_the_data_note_and_the_administrator_guide_agree(self):
        note, guide = flat(read(NOTE)), flat(read(PILOT / "ADMIN_GUIDE.md"))
        sizes = [set(re.findall(r"\b(?!64 )\d+ MiB(?= for)", text)) for text in (note, guide)]
        self.assertEqual(len(sizes[0]), 2)
        self.assertEqual(*sizes)
        # Merged content is outside the reports for a moment, so the promise is about the reports only.
        self.assertIn("Contents of files are not in the stored reports.", guide)
        self.assertNotRegex(guide, r"(?i)\bcontents? (of files )?(is|are) (not|never) stored")

    def test_every_text_names_the_leftovers_of_an_analysis_and_what_the_audit_reads(self):
        leftovers = (("agent-braid-merge-", "git_textual_merge.py"), ("agent-braid-analysis-", "tooling_mcp.py"),
                     ("agent-braid-index-", "git_adapter.py"), ("agent-braid-config-", "git_analysis_env.py"))
        for name, module in leftovers:
            self.assertRegex(read(ROOT / "agent_braid" / module), rf'(TemporaryDirectory\(prefix=|temporary_directory\()"{name}"')
        for path in (NOTE, PRIVACY, PILOT / "ADMIN_GUIDE.md"):
            with self.subTest(file=path.name):
                text = " ".join(read(path).split())
                for name, _ in leftovers:
                    self.assertIn(f"`{name}*`", text)
                # The companion has directories with another name, and the command does list those.
                self.assertNotIn("`agent-braid-*`", text)
                self.assertIn(f"`{telemetry_audit.LOG_DIR_NAME}/", text)
                self.assertIn("answer goes to the model", text)

    @unittest.skipUnless((LICENSES / "crates.json").exists(), "this checkout has no list of the Rust crates")
    def test_the_note_describes_the_licence_lists_of_the_package(self):
        libraries, crates = (json.loads(read(LICENSES / name)) for name in ("libraries.json", "crates.json"))
        section = " ".join(read(NOTE).split("\n## 7. ")[1].split("\n## 8. ")[0].split())
        for library in libraries["libraries"]:
            if library["version"][0].isdigit():
                self.assertIn(library["version"], section, library["name"])
        for package in {crate["partOf"] for crate in crates["ownCrates"]}:
            self.assertIn(package, section)
        self.assertIn(f"{len(crates['crates'])} crates", section)
        without = [f"`{crate['name']}` {crate['version']}" for crate in crates["crates"] if crate.get("noLicenseFile")]
        self.assertEqual(re.findall(r"(`[\w-]+` [\d.]+) has no licence file", section), without)
        for crate in crates["crates"]:
            if "GPL" in crate["license"]:  # only as a choice, and named in the note
                self.assertRegex(crate["license"], r"^[\w.-]+( OR [\w.-]+)+$")
                self.assertIn(f"`{crate['name']}`", section)
        # What the lists leave out, in their own words: correct the note when this changes.
        self.assertEqual(len(libraries["notListed"]), 3)
        for words in ("source files of a crate", "Rust standard library", "HACL* and BLAKE2"):
            self.assertIn(words, section)

    def test_links_resolve(self):
        for path in KIT:
            for target in LINK.findall(read(path)):
                if "://" in target:
                    continue
                file, _, anchor = target.partition("#")
                resolved = path.parent / file if file else path
                self.assertTrue(resolved.exists(), f"{path.name}: {target}")
                if anchor:
                    self.assertIn(anchor, anchors(resolved), f"{path.name}: {target}")

    def test_no_local_path_and_nothing_marked_as_done(self):
        self.assertEqual(len(KIT), 7)
        for path in KIT:
            self.assertNotRegex(read(path), r"/Users/|/home/|/private/", path.name)
            self.assertNotIn("- [x]", read(path).lower(), path.name)

    def test_the_guide_stays_short(self):
        """Rendered at 10 pt on A4 and on Letter, this size was one page. Longer text goes to EXAMPLES.md, or render it again."""
        guide = read(PILOT / "GUIDE.md")
        self.assertLessEqual(len(guide.splitlines()), 67)
        self.assertLessEqual(len(guide), 3700)


if __name__ == "__main__":
    unittest.main()
